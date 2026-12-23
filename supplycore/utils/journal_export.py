"""F36 — Xuất bút toán cho phần mềm kế toán.

SupplyCore giữ sổ SC GL Entry nội bộ; cuối kỳ KT xuất bút toán theo hệ thống tài khoản của phần mềm kế toán (ánh xạ
SC Account Mapping theo chế độ TT 24/2024 HCSN hoặc TT 99/2025 DN). KTT xác nhận ánh xạ.
E1 thiếu / chưa xác nhận ánh xạ → không xuất, liệt kê. E2 sửa sau khi xuất (mở lại kỳ) → xuất Bổ sung: bút toán mới chưa xuất +
đảo các bút toán đã xuất mà sau đó bị hủy. BR01 Nợ = Có mỗi file. BR02 chỉ xuất kỳ đã khóa (F27), trừ xuất Tạm do KTT.
BR03 mỗi GL Entry thuộc tối đa một lần xuất chính thức (sc_journal_export). AC02 xuất lại cùng kỳ → chỉ Bản sao.
"""

import csv
import io
from collections import OrderedDict

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, flt, getdate, now

KTT_ROLES = {"SupplyCore Chief Accountant", "System Manager"}  # HDND-D-02: Kế toán trưởng, không phải Kế toán
OFFICIAL = ("Chính thức", "Bổ sung")
COLUMNS = ["Ngày CT", "Số CT", "Loại CT", "Diễn giải", "TK", "Mã chi tiết", "Đối tượng", "Bộ phận", "Nợ", "Có"]


def _is_ktt():
    return frappe.session.user == "Administrator" or bool(KTT_ROLES & set(frappe.get_roles()))


def default_regime():
    return frappe.db.get_single_value("SupplyCore Settings", "chart_of_accounts_template") or "TT 24/2024/TT-BTC"


# ---------------------------------------------------------------------------
# Ánh xạ
# ---------------------------------------------------------------------------
def validate_mapping(doc):
    doc.external_account_code = (doc.external_account_code or "").strip()
    if frappe.db.get_value("SC GL Account", doc.sc_account, "is_group"):
        frappe.throw(_("Chỉ ánh xạ tài khoản chi tiết (không phải tài khoản tổng hợp)"))
    parse_dimension_rules(doc.dimension_rules)
    before = doc.get_doc_before_save()
    if before and before.confirmed and any(str(before.get(f) or "") != str(doc.get(f) or "")
                                           for f in ("external_account_code", "external_sub_code", "dimension_rules", "sc_account", "regime")):
        doc.confirmed, doc.confirmed_by, doc.confirmed_on = 0, None, None  # sửa sau xác nhận → KTT xác nhận lại


def parse_dimension_rules(text):
    """'khoa:Khoa Nội=NOI' → {('khoa','Khoa Nội'): 'NOI'}."""
    rules = {}
    for ln in (text or "").splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        if ":" not in ln or "=" not in ln:
            frappe.throw(_("Quy tắc chiều phân tích sai dạng: '{0}' (đúng: khoa:<Khoa>=<mã>)").format(ln))
        kind, rest = ln.split(":", 1)
        key, val = rest.rsplit("=", 1)
        rules[(kind.strip().lower(), key.strip())] = val.strip()
    return rules


@frappe.whitelist(methods=["POST"])
def confirm_mappings(names):
    """KTT xác nhận ánh xạ."""
    if not _is_ktt():
        frappe.throw(_("Chỉ kế toán trưởng xác nhận ánh xạ"), frappe.PermissionError)
    names = frappe.parse_json(names) if isinstance(names, str) else names
    for n in names or []:
        frappe.db.set_value("SC Account Mapping", n, {"confirmed": 1, "confirmed_by": frappe.session.user, "confirmed_on": now()})
    return {"confirmed": len(names or [])}


@frappe.whitelist()
def mapping_overview(regime=None):
    """Tài khoản SupplyCore chi tiết + ánh xạ của chế độ — cho trang cấu hình."""
    from supplycore.utils.guards import require, FINANCE  # UX-R3-G4-07
    require(FINANCE, 'ánh xạ tài khoản')
    regime = regime or default_regime()
    accs = frappe.get_all("SC GL Account", filters={"is_group": 0}, fields=["name", "account_name", "root_type"], order_by="name")
    maps = {m.sc_account: m for m in frappe.get_all("SC Account Mapping", filters={"regime": regime},
                                                     fields=["name", "sc_account", "external_account_code", "external_sub_code",
                                                             "dimension_rules", "confirmed", "confirmed_by", "note"])}
    used = set(frappe.db.sql_list("SELECT DISTINCT account FROM `tabSC GL Entry` WHERE is_cancelled = 0"))
    return {"regime": regime, "rows": [dict(a, mapping=maps.get(a.name), used=a.name in used) for a in accs]}


@frappe.whitelist(methods=["POST"])
def save_mapping(regime, sc_account, external_account_code, external_sub_code=None, dimension_rules=None, note=None):
    name = frappe.db.get_value("SC Account Mapping", {"regime": regime, "sc_account": sc_account})
    d = frappe.get_doc("SC Account Mapping", name) if name else frappe.new_doc("SC Account Mapping")
    d.update({"regime": regime, "sc_account": sc_account, "external_account_code": external_account_code,
              "external_sub_code": external_sub_code, "dimension_rules": dimension_rules, "note": note})
    d.save()
    return {"name": d.name, "confirmed": d.confirmed}


# ---------------------------------------------------------------------------
# Kiểm tra kỳ, chọn bút toán
# ---------------------------------------------------------------------------
def period_locked(from_date, to_date):
    """BR02: mọi ngày trong kỳ thuộc một kỳ khóa toàn viện (F27)."""
    from supplycore.utils import period_lock
    cs = [c for c in period_lock._closings() if not c.warehouses]
    d, t = getdate(from_date), getdate(to_date)
    while d <= t:
        if not any(getdate(c.from_date) <= d <= getdate(c.to_date) for c in cs):
            return False, d
        d = add_days(d, 1)
    return True, None


def _entries(doc):
    """[(gl_row, reverse)] theo loại xuất."""
    f, t = doc.from_date, doc.to_date
    cols = "name, posting_date, account, voucher_type, voucher_no, debit, credit, party_type, party, remarks"
    if doc.export_type == "Bản sao":
        rows = frappe.db.sql(f"SELECT {cols} FROM `tabSC GL Entry` WHERE sc_journal_export = %s ORDER BY posting_date, voucher_no, name",
                             doc.original_export, as_dict=True)
        rev = frappe.db.sql(f"SELECT {cols} FROM `tabSC GL Entry` WHERE sc_journal_reversal = %s ORDER BY posting_date, voucher_no, name",
                            doc.original_export, as_dict=True)
        return [(r, False) for r in rows] + [(r, True) for r in rev]
    new = frappe.db.sql(f"""SELECT {cols} FROM `tabSC GL Entry` WHERE is_cancelled = 0 AND IFNULL(sc_journal_export, '') = ''
        AND posting_date BETWEEN %s AND %s ORDER BY posting_date, voucher_no, name""", (f, t), as_dict=True)
    out = [(r, False) for r in new]
    if doc.export_type != "Tạm":
        # E2: đã xuất chính thức rồi bị hủy (mở lại kỳ) → xuất đảo
        gone = frappe.db.sql(f"""SELECT {cols} FROM `tabSC GL Entry` WHERE is_cancelled = 1 AND IFNULL(sc_journal_export, '') != ''
            AND IFNULL(sc_journal_reversal, '') = '' AND posting_date BETWEEN %s AND %s ORDER BY posting_date, voucher_no, name""",
                             (f, t), as_dict=True)
        out += [(r, True) for r in gone]
    return out


def _mapping(regime):
    return {m.sc_account: m for m in frappe.get_all("SC Account Mapping", filters={"regime": regime},
                                                     fields=["sc_account", "external_account_code", "external_sub_code",
                                                             "dimension_rules", "confirmed"])}


def check_mapping(regime, accounts):
    """E1: tài khoản thiếu ánh xạ / chưa được KTT xác nhận."""
    maps = _mapping(regime)
    missing = sorted(a for a in accounts if a not in maps)
    unconfirmed = sorted(a for a in accounts if a in maps and not maps[a].confirmed)
    return missing, unconfirmed


def previous_official(doc):
    return frappe.get_all("SC Journal Export", filters={"docstatus": 1, "export_type": ["in", list(OFFICIAL)], "name": ["!=", doc.name or ""],
                                                        "from_date": ["<=", doc.to_date], "to_date": [">=", doc.from_date]},
                          fields=["name", "from_date", "to_date", "export_type", "exported_on"], order_by="creation")


def validate_export(doc):
    if getdate(doc.from_date) > getdate(doc.to_date):
        frappe.throw(_("Từ ngày phải trước đến ngày"))
    if date_diff(doc.to_date, doc.from_date) > 400:
        frappe.throw(_("Kỳ xuất tối đa khoảng một năm"))
    doc.regime = doc.regime or default_regime()
    if doc.export_type == "Bản sao":
        if not doc.original_export:
            prev = previous_official(doc)
            doc.original_export = prev[-1].name if prev else None
        if not doc.original_export:
            frappe.throw(_("Chưa có lần xuất chính thức nào cho kỳ này để sao"))
        o = frappe.db.get_value("SC Journal Export", doc.original_export, ["from_date", "to_date", "docstatus"], as_dict=True)
        if not o or o.docstatus != 1:
            frappe.throw(_("Bản xuất gốc phải đã xuất"))
        doc.from_date, doc.to_date = o.from_date, o.to_date
    else:
        doc.original_export = None
    if doc.export_type == "Tạm" and not _is_ktt():
        frappe.throw(_("Chỉ kế toán trưởng cho phép xuất tạm khi kỳ chưa khóa"), frappe.PermissionError)


def precheck(doc):
    """Kiểm tra trước khi xuất — dùng cho nút 'Kiểm tra' và before_submit."""
    msgs, block = [], False
    if doc.export_type in OFFICIAL:
        ok, day = period_locked(doc.from_date, doc.to_date)
        if not ok:
            block = True
            msgs.append(_("Kỳ chưa khóa (ngày {0} chưa thuộc kỳ khóa toàn viện). Khóa kỳ (F27) hoặc để KTT xuất Tạm.").format(
                getdate(day).strftime("%d/%m/%Y")))
    entries = _entries(doc)
    prev = previous_official(doc) if doc.export_type == "Chính thức" else []
    if prev:
        block = True
        if entries:
            msgs.append(_("Kỳ đã xuất chính thức ({0}). Có {1} bút toán mới / hủy sau lần xuất → chọn loại 'Bổ sung'.").format(
                ", ".join(p.name for p in prev), len(entries)))
        else:
            msgs.append(_("Kỳ đã xuất chính thức ({0}), không có phát sinh mới. Chỉ xuất được Bản sao.").format(
                ", ".join(p.name for p in prev)))
    if doc.export_type == "Bổ sung" and not entries:
        block = True
        msgs.append(_("Không có bút toán mới hoặc bị hủy sau lần xuất trước"))
    missing, unconfirmed = check_mapping(doc.regime, {r.account for r, _rev in entries})
    if missing:
        block = True
        # HDND-XS-29: nêu rõ từng TK thiếu (mã — tên, số bút toán) và chỗ cấu hình — đây là cấu hình, không phải lỗi sổ
        cnt = {}
        for r, _rev in entries:
            cnt[r.account] = cnt.get(r.account, 0) + 1
        names = dict(frappe.get_all("SC GL Account", filters={"name": ["in", missing]}, fields=["name", "account_name"],
                                    as_list=True))
        msgs.append(_("Thiếu ánh xạ tài khoản theo chế độ {0}: {1}. Kế toán / Kế toán trưởng mở màn \"Ánh xạ tài khoản kế toán\" "
                      "(/supplycore/account-mapping), chọn chế độ {0}, nhập mã tài khoản bên phần mềm kế toán cho từng tài khoản trên, "
                      "lưu; sau đó Kế toán trưởng bấm \"KTT xác nhận ánh xạ\" rồi kiểm tra lại.").format(
            doc.regime, "; ".join(_("TK {0}{1} ({2} bút toán)").format(a, f" — {names[a]}" if names.get(a) else "", cnt.get(a, 0))
                                  for a in missing)))
    if unconfirmed:
        # UX-V31-02: chỉ chặn bản Chính thức / Bổ sung; bản Tạm vẫn xuất được để xem trước, kèm cảnh báo
        block = block or doc.export_type in OFFICIAL
        msgs.append(_("Ánh xạ tài khoản chưa được Kế toán trưởng xác nhận: {0}. Kế toán trưởng mở màn \"Ánh xạ tài khoản "
                      "kế toán\" (/supplycore/account-mapping) và bấm \"KTT xác nhận ánh xạ\".{1}").format(
            ", ".join(unconfirmed), "" if doc.export_type in OFFICIAL else _(" Bản Tạm vẫn xuất được để xem trước.")))
    dr = sum(flt(r.credit if rev else r.debit) for r, rev in entries)
    cr = sum(flt(r.debit if rev else r.credit) for r, rev in entries)
    if abs(dr - cr) > 0.5:
        block = True
        msgs.append(_("Nợ {0:,.0f} ≠ Có {1:,.0f} — kiểm tra sổ").format(dr, cr))
    if not entries:
        block = True
        msgs.append(_("Không có bút toán trong kỳ"))
    doc.check_result = "\n".join(msgs) if msgs else _("Đủ điều kiện xuất: {0} bút toán, Nợ = Có = {1:,.0f}").format(len(entries), dr)
    return {"ok": not block, "messages": msgs, "entries": len(entries), "debit": dr, "credit": cr,
            "missing": missing, "unconfirmed": unconfirmed}


# ---------------------------------------------------------------------------
# Sinh dòng, file
# ---------------------------------------------------------------------------
def _department(voucher_type, voucher_no, cache):
    k = (voucher_type, voucher_no)
    if k not in cache:
        dept = None
        try:
            meta = frappe.get_meta(voucher_type)
            for fld in ("department", "ward", "sc_department"):
                if meta.has_field(fld):
                    dept = frappe.db.get_value(voucher_type, voucher_no, fld)
                    if dept:
                        break
        except Exception:
            dept = None
        cache[k] = dept
    return cache[k]


def build_lines(doc, entries=None):
    entries = entries if entries is not None else _entries(doc)
    maps, cache = _mapping(doc.regime), {}
    rules = {a: parse_dimension_rules(m.dimension_rules) for a, m in maps.items()}
    grouped = OrderedDict()
    for r, rev in entries:
        m = maps[r.account]
        dept = _department(r.voucher_type, r.voucher_no, cache)
        unit = rules[r.account].get(("khoa", dept or ""), "") if dept else ""
        dr, cr = (flt(r.credit), flt(r.debit)) if rev else (flt(r.debit), flt(r.credit))
        if doc.grouping == "Theo chứng từ":
            key = (str(r.posting_date), r.voucher_no, rev, m.external_account_code, m.external_sub_code, r.party, unit, dr > 0)
            head = {"Ngày CT": str(r.posting_date), "Số CT": r.voucher_no + ("-DAO" if rev else ""), "Loại CT": r.voucher_type,
                    "Diễn giải": ("Đảo: " if rev else "") + (r.remarks or r.voucher_type)[:200]}
        elif doc.grouping == "Tổng hợp theo ngày":
            key = (str(r.posting_date), m.external_account_code, m.external_sub_code, r.party, unit, dr > 0)
            head = {"Ngày CT": str(r.posting_date), "Số CT": f"{doc.name}-{str(r.posting_date).replace('-', '')}", "Loại CT": "Tổng hợp ngày",
                    "Diễn giải": _("Tổng hợp SupplyCore ngày {0}").format(getdate(r.posting_date).strftime("%d/%m/%Y"))}
        else:
            key = (m.external_account_code, m.external_sub_code, r.party, unit, dr > 0)
            head = {"Ngày CT": str(doc.to_date), "Số CT": doc.name, "Loại CT": "Tổng hợp kỳ",
                    "Diễn giải": _("Tổng hợp SupplyCore {0} – {1}").format(getdate(doc.from_date).strftime("%d/%m/%Y"),
                                                                          getdate(doc.to_date).strftime("%d/%m/%Y"))}
        if key not in grouped:
            grouped[key] = dict(head, **{"TK": m.external_account_code, "Mã chi tiết": m.external_sub_code or "", "Đối tượng": r.party or "",
                                         "Bộ phận": unit, "Nợ": 0.0, "Có": 0.0})
        grouped[key]["Nợ"] += dr
        grouped[key]["Có"] += cr
    lines = [l for l in grouped.values() if abs(l["Nợ"]) > 1e-9 or abs(l["Có"]) > 1e-9]
    for l in lines:
        l["Nợ"], l["Có"] = round(l["Nợ"]), round(l["Có"])
    return lines


def render(doc, lines):
    stamp = {"Bản sao": "BẢN SAO", "Tạm": "XUẤT TẠM — CHƯA KHÓA KỲ"}.get(doc.export_type)
    title = f"{doc.name} {doc.regime} {doc.from_date}..{doc.to_date}" + (f" [{stamp}]" if stamp else "")
    base = f"{doc.name}{'-BAN-SAO' if doc.export_type == 'Bản sao' else ''}{'-TAM' if doc.export_type == 'Tạm' else ''}"
    if doc.format == "CSV":
        buf = io.StringIO()
        from supplycore.utils.safe_export import writer as _safe_writer
        w = _safe_writer(buf)  # UX-V31-D19-01
        if stamp:
            w.writerow([stamp])
        w.writerow(COLUMNS)
        for l in lines:
            w.writerow([l[c] for c in COLUMNS])
        return base + ".csv", buf.getvalue().encode("utf-8-sig")
    if doc.format == "XML":
        from xml.sax.saxutils import escape, quoteattr
        tags = ["ngay", "so_ct", "loai_ct", "dien_giai", "tk", "ma_chi_tiet", "doi_tuong", "bo_phan", "no", "co"]
        out = ['<?xml version="1.0" encoding="UTF-8"?>',
               f'<but_toan nguon="SupplyCore" so_xuat={quoteattr(doc.name)} che_do={quoteattr(doc.regime)} tu_ngay="{doc.from_date}" '
               f'den_ngay="{doc.to_date}" loai={quoteattr(doc.export_type)}' + (f" dau={quoteattr(stamp)}" if stamp else "") + ">"]
        for l in lines:
            out.append("  <dong>" + "".join(f"<{t}>{escape(str(l[c]))}</{t}>" for t, c in zip(tags, COLUMNS)) + "</dong>")
        out.append("</but_toan>")
        return base + ".xml", "\n".join(out).encode("utf-8")
    from frappe.utils.xlsxutils import make_xlsx
    data = ([[title]] if stamp else []) + [COLUMNS] + [[l[c] for c in COLUMNS] for l in lines]
    return base + ".xlsx", make_xlsx(data, "Bút toán").getvalue()


def before_submit(doc):
    res = precheck(doc)
    if not res["ok"]:
        frappe.throw("<br>".join(res["messages"]), title=_("Chưa xuất được (F36)"))


def on_submit(doc):
    entries = _entries(doc)
    lines = build_lines(doc, entries)
    dr, cr = sum(l["Nợ"] for l in lines), sum(l["Có"] for l in lines)
    if abs(dr - cr) > 0.5:  # BR01 (sau làm tròn)
        frappe.throw(_("File không cân: Nợ {0:,.0f} ≠ Có {1:,.0f}").format(dr, cr), title=_("F36-BR01"))
    fname, content = render(doc, lines)
    f = frappe.get_doc({"doctype": "File", "file_name": fname, "is_private": 1, "content": content,
                        "attached_to_doctype": doc.doctype, "attached_to_name": doc.name})
    f.save(ignore_permissions=True)
    if doc.export_type in OFFICIAL:  # BR03
        fwd = [r.name for r, rev in entries if not rev]
        back = [r.name for r, rev in entries if rev]
        if fwd:
            frappe.db.sql("UPDATE `tabSC GL Entry` SET sc_journal_export = %s WHERE name IN %s AND IFNULL(sc_journal_export, '') = ''",
                          (doc.name, tuple(fwd)))
        if back:
            frappe.db.sql("UPDATE `tabSC GL Entry` SET sc_journal_reversal = %s WHERE name IN %s", (doc.name, tuple(back)))
    doc.db_set({"status": "Đã xuất", "exported_by": frappe.session.user, "exported_on": now(), "file": f.file_url,
                "entry_count": len(entries), "line_count": len(lines), "total_debit": dr, "total_credit": cr})


def on_cancel(doc):
    """Hủy lần xuất (chưa nhập vào phần mềm kế toán) → bỏ đánh dấu để xuất lại."""
    if doc.export_type in OFFICIAL:
        later = frappe.get_all("SC Journal Export", filters={"docstatus": 1, "export_type": "Bổ sung", "creation": [">", doc.creation],
                                                            "from_date": ["<=", doc.to_date], "to_date": [">=", doc.from_date]}, pluck="name")
        if later:
            frappe.throw(_("Hủy các lần xuất bổ sung sau trước: {0}").format(", ".join(later)))
        frappe.db.sql("UPDATE `tabSC GL Entry` SET sc_journal_export = NULL WHERE sc_journal_export = %s", doc.name)
        frappe.db.sql("UPDATE `tabSC GL Entry` SET sc_journal_reversal = NULL WHERE sc_journal_reversal = %s", doc.name)
    doc.db_set("status", "Đã hủy")


@frappe.whitelist()
def preview(name, limit=200):
    doc = frappe.get_doc("SC Journal Export", name)
    doc.check_permission("read")
    res = precheck(doc) if doc.docstatus == 0 else {"ok": True}
    lines = build_lines(doc) if (doc.docstatus == 0 and res["ok"]) else []
    return {"check": res, "lines": lines[:cint(limit)], "line_count": len(lines),
            "debit": sum(l["Nợ"] for l in lines), "credit": sum(l["Có"] for l in lines)}
