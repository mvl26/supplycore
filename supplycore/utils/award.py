"""F15 — Kết quả trúng thầu (SC Award Decision) và tạo hợp đồng (Framework Contract) từ kết quả."""

from collections import OrderedDict

import frappe
from frappe import _
from frappe.utils import add_days, add_months, cint, flt, getdate, nowdate

from supplycore.utils import settings
from supplycore.utils import tender as t


def _law():
    return cint(settings.get("apply_procurement_law"))


def _package(doc):
    return frappe.get_doc("SC Tender Package", doc.tender_package) if doc.tender_package else None


@frappe.whitelist()
def make_from_package(package):
    """(1) Mở gói Đang đánh giá → kết quả nháp, điền sẵn các phần."""
    pkg = frappe.get_doc("SC Tender Package", package)
    if pkg.status not in (t.EVALUATING,) and not (pkg.selection_method == t.CENTRAL and pkg.status != t.CANCELLED):
        frappe.throw(_("Gói {0} chưa ở bước Đang đánh giá").format(pkg.name))
    _check_plan(pkg)
    existing = frappe.db.get_value("SC Award Decision", {"tender_package": pkg.name, "docstatus": ["<", 2]})
    if existing:
        return existing
    # UX-V19-03: không điền sẵn chữ "(nhập số QĐ)" làm giá trị thật — ô để trống, bắt nhập khi ghi nhận
    doc = frappe.get_doc({"doctype": "SC Award Decision", "tender_package": pkg.name,
                          "decision_date": nowdate(), "is_central": cint(pkg.selection_method == t.CENTRAL),
                          "awards": [{"lot_no": l.lot_no, "item": l.item, "uom": l.uom, "qty": l.qty, "lot_qty": l.qty,
                                      "est_rate": l.est_rate, "awarded_name": l.item_name or l.lot_name}
                                     for l in pkg.lots if l.lot_status not in ("Hủy",)]})
    doc.flags.ignore_mandatory = True  # số QĐ nhập trên form trước khi lưu lại / ghi nhận
    doc.insert()
    return doc.name


@frappe.whitelist()
def package_defaults(package):
    """UX-V14-04: chọn gói trên form tạo mới → điền sẵn kế hoạch, giá gói và danh sách phần (như "Nhập kết quả" trên gói)."""
    pkg = frappe.get_doc("SC Tender Package", package)
    pkg.check_permission("read")
    return {"tender_plan": pkg.tender_plan, "package_name": pkg.package_name, "package_value": pkg.package_value,
            "is_central": cint(pkg.selection_method == t.CENTRAL),
            "awards": [{"lot_no": l.lot_no, "item": l.item, "uom": l.uom, "qty": l.qty, "lot_qty": l.qty, "est_rate": l.est_rate,
                        "awarded_name": l.item_name or l.lot_name,
                        "common_code": frappe.get_cached_value("SC Item", l.item, "common_code") if l.item else None}
                       for l in pkg.lots if l.lot_status not in ("Hủy",)]}


def _check_plan(pkg):
    st = t.plan_not_approved(pkg)
    if st:
        frappe.throw(_("Gói {0} thuộc kế hoạch {1} đang \"{2}\" — chỉ nhập kết quả khi kế hoạch lựa chọn nhà thầu đã được phê duyệt")
                     .format(pkg.package_code or pkg.name, pkg.tender_plan, st), title=_("Kế hoạch chưa duyệt"))


def validate(doc):
    pkg = _package(doc)
    if _law() and not pkg and not doc.is_migrated:
        frappe.throw(_("Chọn gói thầu (hoặc đánh dấu Dữ liệu chuyển đổi)"))
    # UX-V14-02 (F15 luồng chính bước 1): chỉ nhập kết quả cho gói Đang đánh giá (mua sắm tập trung: gói chưa hủy)
    if pkg and doc.docstatus == 0 and pkg.status != t.EVALUATING \
            and not (pkg.selection_method == t.CENTRAL and pkg.status not in (t.CANCELLED, t.AWARDED)):
        frappe.throw(_("Gói {0} đang ở bước \"{1}\" — chỉ nhập kết quả cho gói Đang đánh giá (phát hành hồ sơ, đánh giá xong ở F14)")
                     .format(pkg.package_code or pkg.name, pkg.status), title=_("Gói chưa tới bước có kết quả"))
    if pkg and doc.docstatus < 2 and not doc.is_migrated:
        _check_plan(pkg)
    lots = {l.lot_no: l for l in pkg.lots if l.lot_status != "Hủy"} if pkg else {}
    doc.package_value = pkg.package_value if pkg else 0
    per_lot = {}
    total = 0
    for r in doc.awards:
        if pkg:
            lot = lots.get(r.lot_no)
            if not lot:
                frappe.throw(_("Dòng {0}: phần {1} không thuộc gói {2}").format(r.idx, r.lot_no, pkg.package_code))
            r.lot_qty, r.est_rate = lot.qty, lot.est_rate
            r.item = r.item or lot.item
            r.uom = r.uom or lot.uom
        if r.no_result:
            r.supplier, r.qty, r.rate, r.amount = None, 0, 0, 0
            continue
        if r.item and not r.uom:
            r.uom = frappe.get_cached_value("SC Item", r.item, "uom")
        if flt(r.qty) <= 0:
            frappe.throw(_("Dòng {0}: SL trúng phải lớn hơn 0").format(r.idx))
        if pkg and flt(r.qty) > flt(r.lot_qty) + 1e-9:
            frappe.throw(_("Dòng {0}: SL trúng vượt SL phần lô ({1:g})").format(r.idx, flt(r.lot_qty)))
        r.amount = flt(r.qty) * flt(r.rate)
        total += r.amount
        per_lot.setdefault(r.lot_no, set()).add(r.supplier or r.supplier_name_new)
    # BR01: một phần tối đa một nhà thầu
    if not (pkg and pkg.allow_multiple_awards):
        multi = [k for k, v in per_lot.items() if len(v) > 1]
        if multi:
            frappe.throw(_("Phần {0} có nhiều nhà thầu trúng (gói không cho phép)").format(", ".join(multi)), title=_("F15-BR01"))
    doc.total_amount = total
    # BR02: Σ giá trúng ≤ giá gói
    if pkg and total > flt(pkg.package_value) + 0.5:
        frappe.throw(_("Tổng giá trúng ({0}) vượt giá gói ({1})").format(_m(total), _m(pkg.package_value)), title=_("F15-BR02"))  # UX-R3-G1-06
    if doc.docstatus == 0:
        doc.status = "Nháp"
    # F39: cỡ của phần (mỗi cỡ một mã) — cùng ĐVT / nhóm hàng với mã của phần, một mã chỉ ở một phần
    from supplycore.utils.contract_rows import validate_sizes
    validate_sizes(doc, "awards", "award_sizes", "item")


def before_submit(doc):
    if not doc.decision_no or doc.decision_no.startswith("("):
        frappe.throw(_("Nhập số quyết định phê duyệt kết quả"))
    # UX-V14-02: quyết định phê duyệt kết quả phải có người ký và bản scan
    miss = [lbl for f, lbl in (("signed_by", _("Người ký")), ("attachment", _("Quyết định (scan)"))) if not doc.get(f)]
    if miss:
        frappe.throw(_("Quyết định phê duyệt kết quả còn thiếu: {0}").format(", ".join(miss)))
    missing = [str(r.lot_no) for r in doc.awards if not r.no_result and not (r.supplier or r.supplier_name_new)]
    if missing:
        frappe.throw(_("Phần chưa có nhà thầu: {0} (hoặc đánh dấu Không có kết quả)").format(", ".join(missing)))
    # AC02: giá trúng > dự toán phải có giải trình
    over = [str(r.lot_no) for r in doc.awards if not r.no_result and flt(r.est_rate) and flt(r.rate) > flt(r.est_rate) + 1e-6]
    if over and not (doc.price_justification or "").strip():
        frappe.throw(_("Phần {0}: giá trúng cao hơn đơn giá dự toán — nhập giải trình").format(", ".join(over)),
                     title=_("F15-AC02"))
    # F12-E1: nhà thầu chưa có → tạo nhanh, Đã duyệt cho nhóm hàng trúng
    from supplycore.utils.supplier_onboarding import quick_approve_from_award, status_of, APPROVED
    for r in doc.awards:
        if r.no_result:
            continue
        groups = [frappe.get_cached_value("SC Item", r.item, "item_group")] if r.item else []
        if not r.supplier:
            r.supplier = quick_approve_from_award(r.supplier_name_new, r.supplier_tax_id, groups, doc.doctype, doc.name)
        elif status_of(r.supplier) != APPROVED:
            quick_approve_from_award(frappe.db.get_value("SC Supplier", r.supplier, "supplier_name"),
                                     frappe.db.get_value("SC Supplier", r.supplier, "tax_id"), groups, doc.doctype, doc.name)
    no_item = [str(r.lot_no) for r in doc.awards if not r.no_result and not r.item]
    if no_item:
        frappe.throw(_("Phần {0} chưa có mã vật tư — bấm \"Tạo đề nghị mã\" (F09) và chờ duyệt").format(", ".join(no_item)))


def on_submit(doc):
    """(3) Gói → Có kết quả; phần không có kết quả đánh dấu để lập lại (E1)."""
    doc.db_set("status", "Đã ghi nhận")
    pkg = _package(doc)
    if not pkg:
        return
    status = {r.lot_no: ("Không có kết quả" if r.no_result else "Có kết quả") for r in doc.awards}
    for l in pkg.lots:
        if l.lot_no in status:
            l.lot_status = status[l.lot_no]
    pkg.status = t.AWARDED
    t._milestone(pkg, "Phê duyệt kết quả lựa chọn nhà thầu", doc.decision_date)
    pkg.flags.sc_status_change = True
    pkg.save(ignore_permissions=True)
    if any(r.no_result for r in doc.awards):
        frappe.msgprint(_("Có phần không có kết quả — bấm \"Lập lại phần không có kết quả\" để tổ chức lại (F14)"),
                        indicator="orange", alert=True)


def _contracts(doc):
    return sorted({r.framework_contract for r in doc.awards if r.framework_contract})


def _po_on(fcs):
    if not fcs:
        return []
    return frappe.db.sql("""SELECT DISTINCT po.name FROM `tabSC Purchase Order` po
        LEFT JOIN `tabSC Purchase Order Item` i ON i.parent = po.name
        WHERE po.docstatus < 2 AND (po.framework_contract IN %(f)s OR i.sc_framework_contract IN %(f)s)""", {"f": tuple(fcs)},
                         pluck=True)


def before_cancel(doc):
    """BR04, AC03: không hủy kết quả khi hợp đồng sinh ra đã có PO."""
    fcs = _contracts(doc)
    pos = _po_on(fcs)
    if pos:
        frappe.throw(_("Hợp đồng từ kết quả này đã có đơn hàng: {0} — không hủy kết quả").format(", ".join(pos[:5])), title=_("F15-BR04"))
    # UX-V14-01: hợp đồng đã ký nhưng chưa có đơn hàng → hủy cùng kết quả (hộp xác nhận đã nêu trước — cancel_impact)
    for f in fcs:
        if frappe.db.get_value("Framework Contract", f, "docstatus") == 1:
            fc = frappe.get_doc("Framework Contract", f)
            fc.flags.ignore_permissions = True
            fc.add_comment("Info", _("Hủy theo kết quả lựa chọn nhà thầu {0}").format(doc.name))
            fc.cancel()


def on_cancel(doc):
    doc.db_set("status", "Đã hủy")
    for f in _contracts(doc):
        if frappe.db.get_value("Framework Contract", f, "docstatus") == 0:
            frappe.delete_doc("Framework Contract", f, ignore_permissions=True)
    pkg = _package(doc)
    if pkg and pkg.status == t.AWARDED:
        for l in pkg.lots:
            if l.lot_status in ("Có kết quả", "Không có kết quả"):
                l.lot_status = "Dự kiến"
        pkg.status = t.EVALUATING
        pkg.flags.sc_status_change = True
        pkg.save(ignore_permissions=True)


def make_contracts(doc):
    """(4) AC01: mỗi nhà thầu một Framework Contract; dòng HĐ = kết quả (BR03: award_row, đơn giá = giá trúng)."""
    if doc.docstatus != 1:
        frappe.throw(_("Submit kết quả trước khi tạo hợp đồng"))
    pkg = _package(doc)
    by_sup = OrderedDict()
    for r in doc.awards:
        if not r.no_result and r.supplier and not r.framework_contract:
            by_sup.setdefault(r.supplier, []).append(r)
    if not by_sup:
        frappe.throw(_("Không còn dòng kết quả nào chưa có hợp đồng"))
    start = getdate(doc.decision_date) if getdate(doc.decision_date) >= getdate(nowdate()) else getdate(nowdate())
    months = cint(pkg.duration_months) if pkg else 12
    created = []
    from supplycore.utils.contract_rows import ensure_row_keys
    ensure_row_keys(doc.awards)
    for sup, rows in by_sup.items():
        keys = {r.row_key: frappe.generate_hash(length=10) for r in rows}  # F39: khóa dòng hợp đồng mới cho từng phần
        sizes = [{"row_key": keys[s.row_key], "row_ref": str(i + 1), "item_code": s.item_code, "size_label": s.size_label,
                  "mfr_code": s.mfr_code, "reg_no": s.reg_no}
                 for i, r in enumerate(rows) for s in (doc.get("award_sizes") or []) if s.row_key == r.row_key]
        fc = frappe.get_doc({"doctype": "Framework Contract", "supplier": sup, "valid_from": start,
                             "valid_to": add_days(add_months(start, months or 12), -1), "award_decision": doc.name,
                             "tender_package": doc.tender_package,
                             "remarks": _("Tạo từ kết quả {0} (QĐ {1})").format(doc.name, doc.decision_no),
                             "award_decision_no": doc.decision_no, "award_decision_date": doc.decision_date,
                             "contract_type": pkg.contract_type if pkg and pkg.get("contract_type") else None,
                             "items": [{"item_code": r.item, "uom": r.uom, "contract_qty": r.qty, "unit_price": r.rate,
                                        "vat_pct": flt(r.get("vat_pct")),  # UX-V55-02: đơn giá trúng thầu đã gồm VAT
                                        "option_pct": flt(pkg.option_pct) if pkg else 0, "award_row": r.name,
                                        "trade_name": r.awarded_name, "model": r.model, "reg_no": r.reg_no,
                                        "brand": r.brand, "origin": r.origin, "row_key": keys[r.row_key]} for r in rows],
                             "item_sizes": sizes})
        fc.flags.ignore_permissions = True
        fc.flags.ignore_mandatory = True  # số hợp đồng, ngày ký nhập khi ký (bước 5)
        fc.insert()
        fc.db_set("contract_date", None, update_modified=False)  # UX-V14-03: không tự điền ngày ký = hôm nay
        for r in rows:
            frappe.db.set_value("SC Award Decision Item", r.name, "framework_contract", fc.name)
        created.append(fc.name)
    doc.db_set("contracts_created", ", ".join(filter(None, [doc.contracts_created] + created)))
    return created


def make_item_requests(doc):
    """E2: vật tư trúng chưa có mã → đề nghị mã (F09) khẩn từ dòng kết quả."""
    from supplycore.utils.item_request import COUNCIL
    out = []
    dept = frappe.db.get_value("SC Department", {}) or None
    group = frappe.db.get_value("SC Item Group", {"is_group": 0})
    for r in doc.awards:
        if r.no_result or r.item or r.item_request:
            continue
        ir = frappe.get_doc({"doctype": "SC Item Request", "request_type": "Mã mới", "requested_by_dept": dept, "is_urgent": 1,
                             "proposed_name": r.awarded_name or _("Phần {0}").format(r.lot_no), "technical_spec": r.awarded_name or "-",
                             "brand": r.brand, "model": r.model, "origin": r.origin, "reg_no": r.reg_no, "common_code": r.common_code,
                             "item_group": group, "uom": r.uom or frappe.db.get_value("SC UOM", {}), "est_annual_qty": r.qty or 1,
                             "est_price": r.rate or 1, "reason": _("Trúng thầu {0} phần {1}").format(doc.decision_no, r.lot_no)})
        ir.insert(ignore_permissions=True)
        frappe.db.set_value("SC Award Decision Item", r.name, "item_request", ir.name)
        out.append(ir.name)
    return out


def retender(doc):
    """E1: phần không có kết quả → gói mới Dự kiến (F14) để tổ chức lại."""
    pkg = _package(doc)
    if not pkg:
        frappe.throw(_("Kết quả không gắn gói thầu"))
    lots = [r.lot_no for r in doc.awards if r.no_result]
    if not lots:
        frappe.throw(_("Không có phần nào không có kết quả"))
    rows = [l for l in pkg.lots if l.lot_no in lots]
    new = frappe.get_doc({"doctype": "SC Tender Package", "tender_plan": pkg.tender_plan,
                          "package_code": f"{pkg.package_code}-R{len(frappe.get_all('SC Tender Package', filters={'tender_plan': pkg.tender_plan})) + 1}",
                          "package_name": _("{0} (tổ chức lại)").format(pkg.package_name), "item_group": pkg.item_group,
                          "selection_method": pkg.selection_method, "procedure": pkg.procedure, "contract_type": pkg.contract_type,
                          "duration_months": pkg.duration_months, "option_pct": pkg.option_pct,
                          "remarks": _("Tổ chức lại các phần không có kết quả của {0}").format(doc.name),
                          "lots": [{k: l.get(k) for k in ("lot_no", "lot_name", "item", "spec", "uom", "qty", "est_rate", "price_basis",
                                                          "price_ref")} for l in rows]})
    # phần không có kết quả không còn tính vào giá gói cũ
    for l in pkg.lots:
        if l.lot_no in lots:
            l.lot_status = "Hủy"
    pkg.flags.sc_status_change = True
    pkg.save(ignore_permissions=True)
    new.flags.sc_status_change = True
    new.insert()
    return new.name


# ---------------------------------------------------------------------------
# Báo cáo, công khai
# ---------------------------------------------------------------------------
@frappe.whitelist()
def price_history(item=None, limit=500):
    """So sánh giá trúng thầu qua các kỳ: chênh lệch % so với kỳ trước cùng vật tư."""
    from supplycore.utils.guards import require as _guard, PROCUREMENT as _G
    _guard(_G, _("lịch sử giá"))  # UX-D11-03
    cond, args = "", {}
    if item:
        cond, args = " AND i.item = %(item)s", {"item": item}
    rows = frappe.db.sql(f"""SELECT i.item, it.item_name, d.decision_date, d.decision_no, d.name decision, i.supplier,
            s.supplier_name, i.rate, i.qty, i.brand
        FROM `tabSC Award Decision Item` i JOIN `tabSC Award Decision` d ON d.name = i.parent
        LEFT JOIN `tabSC Item` it ON it.name = i.item LEFT JOIN `tabSC Supplier` s ON s.name = i.supplier
        WHERE d.docstatus = 1 AND i.no_result = 0{cond}
        ORDER BY i.item, d.decision_date LIMIT {cint(limit)}""", args, as_dict=True)
    prev = {}
    for r in rows:
        p = prev.get(r.item)
        r.prev_rate = p
        r.diff_pct = round((flt(r.rate) - p) / p * 100, 2) if p else None
        prev[r.item] = flt(r.rate)
    return rows


def _parse_columns(text):
    cols = []
    for line in (text or "").splitlines():
        if "|" in line:
            h, f = line.split("|", 1)
            if h.strip() and f.strip():
                cols.append((h.strip(), f.strip()))
    return cols


def _publish_columns():
    cols = _parse_columns(settings.get("award_publish_columns"))
    if not cols:
        # HDND-A-02: cấu hình để trống (site cũ không nạp giá trị mặc định) → dùng bộ cột mặc định của trường cấu hình
        df = frappe.get_meta("SupplyCore Settings").get_field("award_publish_columns")
        cols = _parse_columns(df.default if df else "")
    return cols


@frappe.whitelist()
def export_publication(decision):
    """(6) Xuất file công khai kết quả theo cột cấu hình (mẫu đổi theo quy định → sửa cấu hình, không sửa code)."""
    from frappe.utils.xlsxutils import make_xlsx
    doc = frappe.get_doc("SC Award Decision", decision)
    pkg = _package(doc)
    cols = _publish_columns()
    if not cols:  # HDND-A-02: không xuất tệp rỗng im lặng
        frappe.throw(_("Chưa cấu hình cột mẫu công khai kết quả LCNT (Cấu hình → \"Cột mẫu công khai kết quả LCNT\", "
                       "mỗi dòng: Tiêu đề cột|trường)."), title=_("Chưa cấu hình cột công khai"))
    if not any(not r.no_result for r in doc.awards):
        frappe.throw(_("Quyết định {0} không có dòng trúng thầu nào để công khai.").format(doc.decision_no or doc.name),
                     title=_("Không có dữ liệu công khai"))
    from frappe.utils import formatdate
    data = [[h for h, _f in cols]]
    for r in doc.awards:
        if r.no_result:
            continue
        ctx = dict(r.as_dict())
        ctx.update({"package_code": pkg.package_code if pkg else "", "package_name": pkg.package_name if pkg else "",
                    "item_name": frappe.db.get_value("SC Item", r.item, "item_name") if r.item else r.awarded_name,
                    # HDND-A-02: ngày dd/mm/yyyy theo cấu hình hệ thống
                    "decision_no": doc.decision_no, "decision_date": formatdate(doc.decision_date) if doc.decision_date else "",
                    "supplier_name": frappe.db.get_value("SC Supplier", r.supplier, "supplier_name") if r.supplier else r.supplier_name_new})
        data.append([ctx.get(f) for _h, f in cols])
    x = make_xlsx(data, "Cong khai")
    frappe.response["filename"] = f"cong-khai-{doc.name}.xlsx"
    frappe.response["filecontent"] = x.getvalue()
    frappe.response["type"] = "binary"


def _m(v):
    """UX-R3-G1-06: số tiền trong câu báo kiểu Việt — 1.600.000 ₫ (không 1,600,000)."""
    from supplycore.utils.printing import fmt_money
    return fmt_money(v) + " ₫"
