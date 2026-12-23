"""F37 — Quản lý hóa chất theo Luật Hóa chất 2025.

Hóa chất = SC Item có loại "Hóa chất …" (sc_is_chemical). Thông tin GHS, SDS, CAS, danh mục kiểm soát trên SC Item.
Danh mục kiểm soát / ngưỡng lưu dạng cấu hình theo CAS (SC Chemical Regulation List, BR02); tương kỵ mặc định theo nhóm GHS
(SC GHS Class.incompatible_with) cộng tương kỵ riêng của vật tư.
BR01 không SDS không nhập kho. Putaway: không đề xuất / không cho cất vào Bin chứa hóa chất tương kỵ (AC02).
E1 vượt tồn trữ tối đa / ngưỡng kế hoạch ứng phó → alert chem_threshold (chặn nếu cấu hình). E2 SDS quá hạn → nhắc.
E3 hóa chất cấm → không tạo PO. Xuất hóa chất kiểm soát đặc biệt phải ghi mục đích, người nhận.
R-11 sổ theo dõi (dựa trên R-02 nên khớp R-02, AC03); R-12 tồn trữ so với ngưỡng.
"""

import re

import frappe
from frappe import _
from frappe.utils import add_years, cint, flt, getdate, nowdate

ATHC = "SupplyCore Chemical Safety"  # bảng 0.4 (UX-T06: trước đây "Chemical Safety Officer", lệch F24)
LEVELS = ["Không", "Có điều kiện", "Kiểm soát đặc biệt", "Cấm"]
SPECIAL, BANNED = "Kiểm soát đặc biệt", "Cấm"
CAS_RE = re.compile(r"^(\d{2,7})-(\d{2})-(\d)$")


def is_chem(item):
    return bool(item) and cint(frappe.get_cached_value("SC Item", item, "sc_is_chemical"))


def cas_valid(cas):
    """Số CAS hợp lệ: dạng NNNNNNN-NN-N, chữ số kiểm tra đúng."""
    m = CAS_RE.match((cas or "").strip())
    if not m:
        return False
    digits = (m.group(1) + m.group(2))[::-1]
    return sum((i + 1) * int(d) for i, d in enumerate(digits)) % 10 == int(m.group(3))


def _users():
    users = frappe.db.sql_list("""SELECT DISTINCT hr.parent FROM `tabHas Role` hr JOIN `tabUser` u ON u.name = hr.parent
        WHERE hr.role = %s AND hr.parenttype = 'User' AND u.enabled = 1 AND u.name NOT IN ('Guest')""", ATHC)
    if not users:
        from supplycore.utils.ven import _managers
        users = _managers()
    return users or ["Administrator"]


def _alert(alert_type, severity, ref_dt, ref_name, title, message, dedup=True):
    if dedup and frappe.db.exists("SC Alert", {"alert_type": alert_type, "reference_doctype": ref_dt, "reference_name": ref_name,
                                               "resolved": 0, "title": title}):
        return
    for u in _users():
        frappe.get_doc({"doctype": "SC Alert", "alert_type": alert_type, "severity": severity, "alert_date": frappe.utils.now(),
                        "reference_doctype": ref_dt, "reference_name": ref_name, "assigned_to": u, "title": title,
                        "message": message}).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# SC Item
# ---------------------------------------------------------------------------
def regulation_rows(cas_list):
    cas_list = [c for c in cas_list if c]
    if not cas_list or not frappe.db.table_exists("SC Chemical Regulation List"):
        return []
    return frappe.get_all("SC Chemical Regulation List", filters={"cas_no": ["in", cas_list], "disabled": 0},
                          fields=["name", "cas_no", "chemical_name", "list_type", "legal_reference", "threshold_kg", "report_required"])


def item_validate(doc, method=None):
    doc.sc_is_chemical = 1 if (doc.get("item_type") or "").startswith("Hóa chất") else 0
    if not doc.sc_is_chemical:
        return
    seen = set()
    for r in doc.get("sc_cas_nos") or []:
        r.cas_no = (r.cas_no or "").strip()
        if not cas_valid(r.cas_no):
            frappe.throw(_("Số CAS {0} không hợp lệ (dạng NNNNNNN-NN-N, chữ số kiểm tra)").format(r.cas_no), title=_("F37"))
        if r.cas_no in seen:
            frappe.throw(_("Số CAS {0} lặp").format(r.cas_no))
        seen.add(r.cas_no)
    if doc.get("sc_ghs_classes"):
        doc.is_hazardous = 1  # F24-E3 dùng cờ này
    regs = regulation_rows(list(seen))
    lists = [r.list_type for r in regs if r.list_type in LEVELS]
    if lists:
        doc.sc_control_list = max(lists, key=LEVELS.index)
    doc.sc_control_refs = "\n".join(f"{r.cas_no} {r.chemical_name}: {r.list_type} — {r.legal_reference}" for r in regs) or None
    # UX-V16-04: mã hóa chất lập thẳng trên giao diện (không qua đề nghị mã F09) phải khai CAS + GHS ngay;
    # SDS vẫn có thể bổ sung sau nhưng bị chặn khi nhập kho (BR01)
    if doc.is_new() and getattr(frappe.local, "request", None) and not doc.flags.from_item_request:
        miss = [n for n, ok in ((_("số CAS"), seen), (_("phân loại GHS"), doc.get("sc_ghs_classes"))) if not ok]
        if miss:
            frappe.throw(_("Hóa chất phải khai {0} khi lập mã (SDS bổ sung trước khi nhập kho)").format(", ".join(miss)),
                         title=_("Thiếu thông tin hóa chất"))
    if doc.sc_signal_word == "Nguy hiểm" and not doc.get("sc_ghs_classes"):
        frappe.throw(_("Từ cảnh báo 'Nguy hiểm' cần khai báo phân loại GHS"), title=_("F37"))
    # UX-V17-04 (E2): nhắc ngay khi lưu — không đợi job hằng ngày
    years = cint(frappe.db.get_single_value("SupplyCore Settings", "sds_max_age_years") or 5)
    if doc.get("sc_sds_file") and doc.get("sc_sds_version_date") and \
            getdate(doc.sc_sds_version_date) < getdate(add_years(nowdate(), -years)):
        frappe.msgprint(_("SDS của {0} ban hành {1}, đã quá {2} năm — cập nhật bản mới").format(
            doc.name or doc.item_code, frappe.utils.formatdate(doc.sc_sds_version_date, "dd/MM/yyyy"), years),
            indicator="orange", alert=True)
        if not doc.is_new():
            _alert("sds_outdated", "Warning", "SC Item", doc.name, _("SDS hóa chất {0} đã cũ — cập nhật bản mới").format(doc.name),
                   _("Cập nhật phiếu an toàn hóa chất trên danh mục vật tư"))


def receipt_sds_reminder(doc, method=None):
    """UX-V17-04: phiếu nhập nháp có hóa chất SDS cũ / thiếu → nhắc khi lưu (chặn thật ở bước ghi nhập)."""
    if doc.docstatus != 0 or doc.get("is_return"):
        return
    seen = set()
    for r in doc.get("items") or []:
        item = r.get("item") or r.get("item_code")
        if not item or item in seen or not is_chem(item):
            continue
        seen.add(item)
        p = sds_problem(item)
        if p == "outdated":
            frappe.msgprint(_("Hóa chất {0}: SDS đã quá hạn cập nhật — cập nhật bản mới trên danh mục").format(item),
                            indicator="orange", alert=True)
        elif p == "missing":
            frappe.msgprint(_("Hóa chất {0}: chưa có SDS — sẽ không ghi nhập kho được").format(item), indicator="red", alert=True)


def item_classes(item):
    return set(frappe.get_all("SC GHS Class Link", filters={"parenttype": "SC Item", "parent": item, "parentfield": "sc_ghs_classes"},
                              pluck="ghs_class"))


def item_incompatible(item, classes=None):
    """Nhóm GHS mà vật tư không được cất chung: riêng của vật tư + mặc định của các nhóm GHS của nó."""
    classes = item_classes(item) if classes is None else classes
    out = set(frappe.get_all("SC GHS Class Link", filters={"parenttype": "SC Item", "parent": item,
                                                           "parentfield": "sc_storage_incompatible"}, pluck="ghs_class"))
    if classes:
        out |= set(frappe.get_all("SC GHS Class Link", filters={"parenttype": "SC GHS Class", "parent": ["in", list(classes)],
                                                                "parentfield": "incompatible_with"}, pluck="ghs_class"))
    # đối xứng: nhóm X khai không cất với nhóm của vật tư
    if classes:
        out |= set(frappe.get_all("SC GHS Class Link", filters={"parenttype": "SC GHS Class", "parentfield": "incompatible_with",
                                                                "ghs_class": ["in", list(classes)]}, pluck="parent"))
    return out


def bin_items(bin_location):
    # UX-R8-G2-01: vật tư còn ở ô theo tồn ô (đã trừ phần xuất không ghi ô)
    from supplycore.m4_wms.doctype.bin_location.bin_location import bin_group_qty
    return sorted({it for (it, _b), q in bin_group_qty(bin_location).items() if q > 1e-9})


def bin_conflicts(item, bin_location):
    """[(vật tư trong Bin, nhóm xung đột)] — rỗng nếu cất được."""
    if not (item and bin_location) or not is_chem(item):
        return []
    mine = item_classes(item)
    my_bad = item_incompatible(item, mine)
    out = []
    for other in bin_items(bin_location):
        if other == item or not is_chem(other):
            continue
        theirs = item_classes(other)
        clash = (mine & item_incompatible(other, theirs)) | (theirs & my_bad)
        if clash:
            out.append((other, sorted(clash)))
    return out


def bin_ok(item, bin_location):
    return not bin_conflicts(item, bin_location)


def check_target_bins(doc, method=None):
    """Chặn cất hóa chất vào Bin chứa nhóm tương kỵ (PR / Stock Entry)."""
    for r in doc.get("items") or []:
        b = r.get("target_bin")
        item = r.get("item") or r.get("item_code")
        if b and item:
            c = bin_conflicts(item, b)
            if c:
                frappe.throw(_("Dòng {0}: {1} không cất được vào {2} — tương kỵ với {3}").format(
                    r.idx, item, b, "; ".join(f"{o} ({', '.join(cls)})" for o, cls in c)), title=_("Hóa chất tương kỵ (F37)"))


# ---------------------------------------------------------------------------
# Nhập kho: SDS, tồn trữ tối đa / ngưỡng
# ---------------------------------------------------------------------------
def sds_problem(item):
    v = frappe.db.get_value("SC Item", item, ["sc_sds_file", "sc_sds_version_date"], as_dict=True) or {}
    if not v.get("sc_sds_file"):
        return "missing"
    years = cint(frappe.db.get_single_value("SupplyCore Settings", "sds_max_age_years") or 5)
    if v.get("sc_sds_version_date") and getdate(v.sc_sds_version_date) < getdate(add_years(nowdate(), -years)):
        return "outdated"
    return None


def stock_qty(item, warehouse=None):
    cond, args = "", [item]
    if warehouse:
        cond, args = " AND warehouse = %s", [item, warehouse]
    return flt(frappe.db.sql(f"SELECT COALESCE(SUM(qty_change), 0) FROM `tabSC Stock Ledger Entry` WHERE item = %s AND is_cancelled = 0{cond}",
                             args)[0][0])


def storage_issues(item, warehouse, add_qty):
    """E1: vượt tồn trữ tối đa tại kho / ngưỡng kế hoạch ứng phó toàn viện sau khi nhập thêm add_qty."""
    out = []
    mx = frappe.db.get_value("SC Item Max Storage", {"parenttype": "SC Item", "parent": item, "warehouse": warehouse}, "max_qty")
    if mx and stock_qty(item, warehouse) + flt(add_qty) > flt(mx) + 1e-9:
        out.append(_("{0} tại {1}: {2:g} + {3:g} vượt tồn trữ tối đa {4:g}").format(item, warehouse, stock_qty(item, warehouse),
                                                                                   flt(add_qty), flt(mx)))
    for t in threshold_rows(extra={(item): flt(add_qty)}):
        if t["exceeded"] and item in t["items"]:
            out.append(_("CAS {0} ({1}): tồn trữ toàn viện {2:g} kg ≥ ngưỡng {3:g} kg — phải có kế hoạch phòng ngừa, ứng phó ({4})").format(
                t["cas_no"], t["chemical_name"], t["total_kg"], t["threshold_kg"], t["legal_reference"]))
    return out


def receipt_check(doc, method=None):
    """PR before_submit: BR01 SDS, E2 SDS cũ (nhắc), E1 ngưỡng, Bin tương kỵ."""
    block = cint(frappe.db.get_single_value("SupplyCore Settings", "chem_block_over_threshold"))
    need = {}
    for r in doc.get("items") or []:
        item = r.get("item") or r.get("item_code")
        if not is_chem(item):
            continue
        p = sds_problem(item)
        if p == "missing":  # BR01 / AC01
            frappe.throw(_("Dòng {0}: hóa chất {1} chưa có phiếu an toàn (SDS) — cập nhật SDS trên danh mục trước khi nhập kho").format(
                r.idx, item), title=_("Thiếu SDS (F37-BR01)"))
        if p == "outdated":
            frappe.msgprint(_("Hóa chất {0}: SDS đã cũ, cần cập nhật bản mới").format(item), indicator="orange", alert=True)
        wh = r.get("warehouse") or doc.get("to_warehouse") or doc.get("set_warehouse")
        if wh:
            need[(item, wh)] = need.get((item, wh), 0) + flt(r.get("stock_qty") or r.get("received_qty") or r.get("qty"))
    for (item, wh), q in need.items():
        issues = storage_issues(item, wh, q)
        if issues:
            _alert("chem_threshold", "Critical" if block else "Warning", "SC Item", item, _("Vượt ngưỡng tồn trữ hóa chất {0}").format(item),
                   "\n".join(issues))
            if block:
                frappe.throw("<br>".join(issues), title=_("Vượt ngưỡng tồn trữ (F37-E1)"))
            frappe.msgprint("<br>".join(issues), title=_("Vượt ngưỡng tồn trữ (F37-E1)"), indicator="orange")
    check_target_bins(doc)


def stock_entry_check(doc, method=None):
    """SE before_submit: xuất hóa chất kiểm soát đặc biệt ghi mục đích + người nhận; nhập vào kho kiểm tra ngưỡng, Bin."""
    special = [r.item for r in doc.get("items") or [] if is_chem(r.item)
               and frappe.get_cached_value("SC Item", r.item, "sc_control_list") == SPECIAL]
    if special and (doc.get("from_warehouse") or doc.entry_type in ("Material Issue", "Material Transfer")):
        if not ((doc.get("sc_chem_purpose") or "").strip() and (doc.get("sc_chem_receiver") or "").strip()):
            frappe.throw(_("Xuất hóa chất kiểm soát đặc biệt ({0}) phải ghi mục đích sử dụng và người nhận").format(", ".join(sorted(set(special)))),
                         title=_("F37"))
    if doc.get("to_warehouse") and doc.entry_type in ("Material Receipt", "Material Transfer"):
        block = cint(frappe.db.get_single_value("SupplyCore Settings", "chem_block_over_threshold"))
        need = {}
        for r in doc.items:
            if is_chem(r.item):
                need[r.item] = need.get(r.item, 0) + flt(r.get("stock_qty") or r.qty)
        for item, q in need.items():
            issues = storage_issues(item, doc.to_warehouse, q)
            if issues:
                _alert("chem_threshold", "Warning", "SC Item", item, _("Vượt ngưỡng tồn trữ hóa chất {0}").format(item), "\n".join(issues))
                if block:
                    frappe.throw("<br>".join(issues), title=_("Vượt ngưỡng tồn trữ (F37-E1)"))
    check_target_bins(doc)


def block_banned(doc, method=None):
    """E3: hóa chất cấm → không tạo PO."""
    for r in doc.get("items") or []:
        item = r.get("item") or r.get("item_code")
        if is_chem(item) and frappe.get_cached_value("SC Item", item, "sc_control_list") == BANNED:
            frappe.throw(_("Dòng {0}: {1} thuộc danh mục hóa chất cấm — không đặt mua").format(r.idx, item), title=_("F37-E3"))


# ---------------------------------------------------------------------------
# Đề nghị mã (F09): khai báo hóa chất bắt buộc
# ---------------------------------------------------------------------------
def _parse_cas_lines(text):
    out = []
    for ln in (text or "").splitlines():
        parts = [p.strip() for p in ln.split(";")]
        if parts and parts[0]:
            out.append({"cas_no": parts[0], "component": parts[1] if len(parts) > 1 else None,
                        "concentration_pct": flt(parts[2].rstrip("%")) if len(parts) > 2 and parts[2] else 0})
    return out


def check_request(doc):
    """F37 (1): đề nghị mã hóa chất phải đủ thông tin ATHC trước khi hội đồng đồng ý."""
    if not (doc.get("item_type") or "").startswith("Hóa chất"):
        return
    miss = []
    if not doc.get("chem_sds_file"):
        miss.append(_("SDS"))
    if not doc.get("chem_signal_word"):
        miss.append(_("từ cảnh báo"))
    if doc.get("chem_signal_word") in ("Nguy hiểm", "Cảnh báo") and not doc.get("chem_ghs_classes"):
        miss.append(_("phân loại GHS"))
    cas = _parse_cas_lines(doc.get("chem_cas_nos"))
    if not cas:
        miss.append(_("số CAS"))
    bad = [c["cas_no"] for c in cas if not cas_valid(c["cas_no"])]
    if bad:
        miss.append(_("số CAS hợp lệ ({0})").format(", ".join(bad)))
    if miss:
        frappe.throw(_("Đề nghị mã hóa chất thiếu: {0} — An toàn hóa chất khai báo trước khi duyệt").format(", ".join(miss)),
                     title=_("F37 / F09"))


def item_extra(doc):
    if not (doc.get("item_type") or "").startswith("Hóa chất"):
        return {"item_type": doc.get("item_type")} if doc.get("item_type") else {}
    return {"item_type": doc.item_type, "sc_signal_word": doc.chem_signal_word, "sc_sds_file": doc.chem_sds_file,
            "sc_sds_version_date": doc.chem_sds_version_date, "sc_cas_nos": _parse_cas_lines(doc.chem_cas_nos),
            "sc_ghs_classes": [{"ghs_class": r.ghs_class} for r in doc.get("chem_ghs_classes") or []]}


# ---------------------------------------------------------------------------
# Sự cố
# ---------------------------------------------------------------------------
def validate_incident(doc):
    if not is_chem(doc.item):
        frappe.throw(_("{0} không phải hóa chất").format(doc.item))
    # UX-R3-G2-10: lượng liên quan, số người bị ảnh hưởng không âm; thời điểm sự cố không ở tương lai
    if frappe.utils.flt(doc.get("qty")) < 0:
        frappe.throw(_("Lượng liên quan không được âm"), title=_("Số liệu không hợp lệ"))
    if frappe.utils.cint(doc.get("injured_count")) < 0:
        frappe.throw(_("Số người bị ảnh hưởng không được âm"), title=_("Số liệu không hợp lệ"))
    if doc.get("incident_date") and frappe.utils.get_datetime(doc.incident_date) > frappe.utils.add_to_date(
            frappe.utils.now_datetime(), minutes=10):
        frappe.throw(_("Thời điểm sự cố {0} ở tương lai").format(
            frappe.utils.format_datetime(doc.incident_date, "dd/MM/yyyy HH:mm")), title=_("Ngày không hợp lệ"))
    if doc.disposal_request and not frappe.db.exists("SC Disposal Request", doc.disposal_request):
        frappe.throw(_("Không có phiếu hủy {0}").format(doc.disposal_request))


def alert_incident(doc):
    _alert("chem_incident", "Critical", doc.doctype, doc.name, _("Sự cố hóa chất {0}: {1}").format(doc.incident_type, doc.item),
           (doc.description or "")[:500], dedup=False)


# ---------------------------------------------------------------------------
# Báo cáo R-11, R-12; job hằng ngày
# ---------------------------------------------------------------------------
def _chem_meta():
    items = {r.name: r for r in frappe.get_all("SC Item", filters={"sc_is_chemical": 1},
                                               fields=["name", "item_name", "sc_control_list", "sc_signal_word", "sc_kg_per_uom", "uom"])}
    cas = {}
    for r in frappe.get_all("SC Item CAS", filters={"parenttype": "SC Item", "parent": ["in", list(items) or [""]]},
                            fields=["parent", "cas_no", "component"], order_by="idx"):
        cas.setdefault(r.parent, []).append(r.cas_no)
    ghs = {}
    for r in frappe.get_all("SC GHS Class Link", filters={"parenttype": "SC Item", "parentfield": "sc_ghs_classes",
                                                          "parent": ["in", list(items) or [""]]}, fields=["parent", "ghs_class"]):
        ghs.setdefault(r.parent, []).append(r.ghs_class)
    return items, cas, ghs


@frappe.whitelist()
def register(from_date, to_date, warehouse=None, cas_no=None):
    """R-11 Sổ theo dõi hóa chất: nhập, xuất, tồn theo hóa chất, CAS, kho (dựa trên R-02 stock_movement)."""
    from supplycore.utils.stock_reports import stock_movement
    # UX-V76-05: vai An toàn hóa chất chạy sổ này mà KHÔNG cần quyền xem toàn bộ sổ kho (không lộ giá trị vật tư khác);
    # kết quả chỉ gồm hóa chất và chỉ số lượng
    if not (frappe.has_permission("SC Stock Ledger Entry", "read") or "SupplyCore Chemical Safety" in frappe.get_roles()):
        frappe.throw(_("Vai trò của anh/chị không được xem sổ theo dõi hóa chất."), frappe.PermissionError)
    items, cas, ghs = _chem_meta()
    frappe.flags.sc_chem_report = True
    try:
        rows = [r for r in stock_movement(from_date, to_date, warehouse=warehouse) if r.item in items]
    finally:
        frappe.flags.sc_chem_report = False
    out = []
    for r in rows:
        cs = cas.get(r.item, [])
        if cas_no and cas_no not in cs:
            continue
        out.append({"item": r.item, "item_name": r.item_name, "uom": r.uom, "warehouse": r.warehouse, "cas": ", ".join(cs),
                    "ghs": ", ".join(ghs.get(r.item, [])), "control_list": items[r.item].sc_control_list,
                    "opening_qty": flt(r.opening_qty), "in_qty": flt(r.in_qty), "out_qty": flt(r.out_qty), "closing_qty": flt(r.closing_qty),
                    "transfer_in_qty": flt(r.get("in_transfer_qty")), "transfer_out_qty": flt(r.get("out_transfer_qty"))})
    # UX-V16-02: sổ toàn viện theo CAS chỉ tính nhập / xuất ra khỏi bệnh viện; chuyển giữa các kho tách riêng
    # (lọc một kho thì chuyển kho là nhập / xuất thật của kho đó nên giữ nguyên)
    by_cas = {}
    for r in out:
        for c in (r["cas"].split(", ") if r["cas"] else ["(chưa khai CAS)"]):
            b = by_cas.setdefault(c, {"cas_no": c, "items": set(), "opening_qty": 0, "in_qty": 0, "out_qty": 0, "closing_qty": 0,
                                      "transfer_in_qty": 0, "transfer_out_qty": 0})
            b["items"].add(r["item"])
            for k in ("opening_qty", "in_qty", "out_qty", "closing_qty", "transfer_in_qty", "transfer_out_qty"):
                b[k] += r[k]
    if not warehouse:
        for b in by_cas.values():
            b["in_qty"] -= b["transfer_in_qty"]
            b["out_qty"] -= b["transfer_out_qty"]
    cas_rows = [dict(v, items=sorted(v["items"])) for v in sorted(by_cas.values(), key=lambda x: x["cas_no"])]
    return {"rows": out, "by_cas": cas_rows}


def threshold_rows(extra=None):
    """Tồn trữ toàn viện (kg) theo CAS so với ngưỡng kế hoạch ứng phó; extra={item: qty thêm} để kiểm tra trước khi nhập."""
    regs = frappe.get_all("SC Chemical Regulation List", filters={"disabled": 0, "threshold_kg": [">", 0]},
                          fields=["name", "cas_no", "chemical_name", "list_type", "legal_reference", "threshold_kg", "report_required"])
    if not regs:
        return []
    links = frappe.get_all("SC Item CAS", filters={"parenttype": "SC Item", "cas_no": ["in", [r.cas_no for r in regs]]},
                           fields=["parent", "cas_no", "concentration_pct"])
    out = []
    for g in regs:
        total, missing, its = 0.0, [], []
        for l in links:
            if l.cas_no != g.cas_no:
                continue
            its.append(l.parent)
            kg = flt(frappe.get_cached_value("SC Item", l.parent, "sc_kg_per_uom"))
            q = stock_qty(l.parent) + flt((extra or {}).get(l.parent))
            if not kg:
                if q > 0:
                    missing.append(l.parent)
                continue
            share = flt(l.concentration_pct) / 100 if flt(l.concentration_pct) else 1
            total += q * kg * share
        out.append({"cas_no": g.cas_no, "chemical_name": g.chemical_name, "legal_reference": g.legal_reference, "list_type": g.list_type,
                    "threshold_kg": flt(g.threshold_kg), "total_kg": round(total, 3), "exceeded": total >= flt(g.threshold_kg),
                    "pct": round(total / flt(g.threshold_kg) * 100, 1) if g.threshold_kg else None, "items": its,
                    "missing_conversion": missing, "report_required": g.report_required})
    return out


@frappe.whitelist()
def thresholds():
    """R-12 Tồn trữ so với ngưỡng: theo kho (tồn trữ tối đa) và toàn viện theo CAS (ngưỡng kế hoạch ứng phó)."""
    per_wh = []
    for m in frappe.get_all("SC Item Max Storage", filters={"parenttype": "SC Item"}, fields=["parent", "warehouse", "max_qty"]):
        q = stock_qty(m.parent, m.warehouse)
        per_wh.append({"item": m.parent, "item_name": frappe.get_cached_value("SC Item", m.parent, "item_name"), "warehouse": m.warehouse,
                       "qty": q, "max_qty": flt(m.max_qty), "pct": round(q / flt(m.max_qty) * 100, 1) if m.max_qty else None,
                       "exceeded": q > flt(m.max_qty) + 1e-9})
    return {"per_warehouse": sorted(per_wh, key=lambda r: -(r["pct"] or 0)), "per_cas": threshold_rows()}


def daily_check():
    """E2 SDS quá hạn / thiếu; E1 tồn trữ vượt ngưỡng (phát sinh do chuyển kho, điều chỉnh)."""
    for it in frappe.get_all("SC Item", filters={"sc_is_chemical": 1, "disabled": 0}, pluck="name"):
        p = sds_problem(it)
        if p:
            _alert("sds_outdated", "Warning", "SC Item", it,
                   _("SDS hóa chất {0} {1}").format(it, _("chưa có") if p == "missing" else _("đã cũ — cập nhật bản mới")),
                   _("Cập nhật phiếu an toàn hóa chất trên danh mục vật tư"))
    t = thresholds()
    for r in t["per_warehouse"]:
        if r["exceeded"]:
            _alert("chem_threshold", "Warning", "SC Item", r["item"], _("Vượt ngưỡng tồn trữ hóa chất {0}").format(r["item"]),
                   _("{0} tại {1}: {2:g} > tối đa {3:g}").format(r["item"], r["warehouse"], r["qty"], r["max_qty"]))
    for r in t["per_cas"]:
        if r["exceeded"]:
            _alert("chem_threshold", "Critical", "SC Chemical Regulation List",
                   frappe.db.get_value("SC Chemical Regulation List", {"cas_no": r["cas_no"], "disabled": 0}),
                   _("Tồn trữ CAS {0} vượt ngưỡng kế hoạch ứng phó").format(r["cas_no"]),
                   _("{0:g} kg ≥ {1:g} kg ({2})").format(r["total_kg"], r["threshold_kg"], r["legal_reference"]))


@frappe.whitelist()
def label_pictograms(item):
    """PF-14: hình đồ GHS của vật tư (cho nhãn lô)."""
    cls = item_classes(item)
    if not cls:
        return []
    return [{"class": c, "pictogram": frappe.get_cached_value("SC GHS Class", c, "pictogram")} for c in sorted(cls)]
