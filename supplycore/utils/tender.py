"""F14 — Kế hoạch lựa chọn nhà thầu (SC Tender Plan), gói thầu (SC Tender Package), phần/lô, tiến độ."""

import json
from collections import OrderedDict, defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from supplycore.utils import settings

DRAFT_PKG, APPROVED_PKG, ISSUED, EVALUATING, AWARDED, CANCELLED = (
    "Dự kiến", "Đã phê duyệt KHLCNT", "Đã phát hành hồ sơ", "Đang đánh giá", "Có kết quả", "Hủy thầu")
CENTRAL, SHORT = "Mua sắm tập trung", "Chỉ định thầu rút gọn"
FLOW = {APPROVED_PKG: {ISSUED}, ISSUED: {EVALUATING}, EVALUATING: set()}  # Có kết quả do F15
LOCKED_FIELDS = ("selection_method", "procedure", "contract_type", "duration_months", "option_pct", "package_value")
MILESTONES = ["Phê duyệt KHLCNT", "Phát hành hồ sơ mời thầu", "Đóng thầu, mở thầu", "Đánh giá hồ sơ dự thầu",
              "Phê duyệt kết quả lựa chọn nhà thầu", "Ký hợp đồng"]


def law_on():
    return cint(settings.get("apply_procurement_law"))


def _require_law():
    if not law_on():  # E4
        frappe.throw(_("Bệnh viện không áp dụng Luật Đấu thầu (cấu hình F01) — không dùng kế hoạch lựa chọn nhà thầu"))


# ---------------------------------------------------------------------------
# Kế hoạch
# ---------------------------------------------------------------------------
def _packages(plan_name):
    return frappe.get_all("SC Tender Package", filters={"tender_plan": plan_name},
                          fields=["name", "package_name", "selection_method", "package_value", "status"], order_by="package_code")


def validate_plan(doc):
    if doc.is_new():
        _require_law()
    pk = _packages(doc.name) if not doc.is_new() else []
    doc.packages_value = sum(flt(p.package_value) for p in pk if p.status != CANCELLED)
    if flt(doc.total_value) <= 0:
        frappe.throw(_("Tổng giá trị kế hoạch phải lớn hơn 0"))
    if doc.packages_value > flt(doc.total_value) + 0.5:  # BR01
        frappe.throw(_("Tổng giá các gói ({0}) vượt giá trị kế hoạch ({1})").format(_m(doc.packages_value), _m(doc.total_value)),  # UX-R3-G1-06
                     title=_("F14-BR01"))
    doc.set("packages", [{"package": p.name, "package_name": p.package_name, "selection_method": p.selection_method,
                          "package_value": p.package_value, "status": p.status} for p in pk])
    if doc.docstatus == 0:
        doc.status = {"Chờ duyệt": "Chờ duyệt"}.get(doc.get("approval_status"), "Nháp")
        if doc.get("approval_status") == "Chờ duyệt":
            _check_ready(doc)


def _check_ready(doc):
    """AC03, BR02: mỗi phần lô phải có căn cứ giá; gói phải có phần lô."""
    pk = _packages(doc.name)
    if not pk:
        frappe.throw(_("Kế hoạch chưa có gói thầu"))
    missing = []
    for p in pk:
        pkg = frappe.get_doc("SC Tender Package", p.name)
        if not pkg.lots:
            missing.append(_("{0}: chưa có phần lô").format(pkg.package_code))
            continue
        if pkg.selection_method == CENTRAL:
            continue
        for msg in lot_basis_gaps(pkg):
            missing.append(f"{pkg.package_code} {msg}")
    if missing:
        frappe.throw(_("Chưa trình được — phần lô thiếu căn cứ giá: {0}").format("; ".join(missing[:20])), title=_("F14-BR02"))


def lot_basis_gaps(pkg) -> list:
    """UX-V21-03: nói đúng thứ còn thiếu ở từng phần lô (căn cứ giá, đơn giá dự toán, số tham chiếu / tài liệu)."""
    if pkg.selection_method == CENTRAL:
        return []
    has_docs = bool(pkg.price_basis_docs)
    out = []
    for l in pkg.lots:
        need = []
        if not l.price_basis:
            need.append(_("chọn Căn cứ giá"))
        if flt(l.est_rate) <= 0:
            need.append(_("nhập Đơn giá dự toán > 0"))
        if not (l.price_ref or has_docs):
            need.append(_("nhập Số tham chiếu hoặc đính kèm tài liệu ở mục \"Tài liệu căn cứ giá\""))
        if need:
            out.append(_("phần {0} ({1}): {2}").format(l.lot_no, l.item_name or l.item or l.lot_name or "", ", ".join(need)))
    return out


def plan_on_trash(doc):
    """UX-Q03: xóa kế hoạch nháp / bị từ chối kéo theo các gói còn Dự kiến (hai chứng từ trỏ nhau nên không xóa riêng được)."""
    pk = frappe.get_all("SC Tender Package", filters={"tender_plan": doc.name}, fields=["name", "status", "docstatus"])
    busy = [p.name for p in pk if p.status != "Dự kiến" or p.docstatus != 0]
    if busy:
        frappe.throw(_("Kế hoạch có gói đã triển khai, không xóa được: {0}").format(", ".join(busy)))
    frappe.db.delete("SC Tender Plan Package", {"parent": doc.name})
    for p in pk:
        frappe.delete_doc("SC Tender Package", p.name, ignore_permissions=True, delete_permanently=False)


def package_on_trash(doc):
    """UX-Q03: bỏ dòng tóm tắt của gói trên kế hoạch trước khi xóa (dòng đó chỉ là bản sao, sync_plan dựng lại)."""
    frappe.db.delete("SC Tender Plan Package", {"package": doc.name})


def before_submit_plan(doc):
    _check_ready(doc)


def on_submit_plan(doc):
    doc.db_set("status", "Đã phê duyệt")
    for p in _packages(doc.name):
        if p.status == DRAFT_PKG:
            pkg = frappe.get_doc("SC Tender Package", p.name)
            pkg.status = APPROVED_PKG
            _milestone(pkg, "Phê duyệt KHLCNT", doc.decision_date or nowdate())
            pkg.flags.sc_status_change = True
            pkg.save(ignore_permissions=True)


def before_cancel_plan(doc):
    """BR04: điều chỉnh kế hoạch = hủy + sửa (amend) + duyệt lại; không khi gói đã có kết quả."""
    done = [p.name for p in _packages(doc.name) if p.status in (AWARDED,)]
    if done:
        frappe.throw(_("Gói đã có kết quả, không hủy kế hoạch: {0}").format(", ".join(done)))


def on_cancel_plan(doc):
    doc.db_set("status", "Đã hủy")
    for p in _packages(doc.name):
        if p.status != CANCELLED:
            frappe.db.set_value("SC Tender Package", p.name, "status", DRAFT_PKG)


def add_package(plan, package_name, selection_method="Đấu thầu rộng rãi"):
    n = len(_packages(plan.name)) + 1
    pkg = frappe.get_doc({"doctype": "SC Tender Package", "tender_plan": plan.name, "package_code": f"G{n:02d}",
                          "package_name": package_name, "selection_method": selection_method, "lots": []})
    pkg.flags.allow_empty = True
    pkg.flags.ignore_mandatory = True  # UX-Q01: gói nháp chưa có phần lô — người lập mở gói để nhập phần lô
    pkg.insert()
    return pkg.name


# ---------------------------------------------------------------------------
# Gói thầu
# ---------------------------------------------------------------------------
def _milestone(pkg, name, date):
    row = next((m for m in pkg.milestones if m.milestone == name), None)
    if row:
        row.actual_date = row.actual_date or date
    else:
        pkg.append("milestones", {"milestone": name, "actual_date": date})


def validate_package(doc):
    _require_law()
    plan = frappe.get_doc("SC Tender Plan", doc.tender_plan)
    if plan.docstatus == 2:
        frappe.throw(_("Kế hoạch {0} đã hủy").format(plan.name))
    if not doc.lots and not doc.flags.allow_empty and not doc.is_new():
        frappe.throw(_("Gói thầu phải có ít nhất một phần lô"))
    seen = set()
    for l in doc.lots:
        if l.lot_no in seen:
            frappe.throw(_("Trùng số phần {0}").format(l.lot_no))
        seen.add(l.lot_no)
        if flt(l.qty) <= 0:
            frappe.throw(_("Phần {0}: số lượng phải lớn hơn 0").format(l.lot_no))
        l.est_amount = flt(l.qty) * flt(l.est_rate)
        if l.item and not l.uom:
            l.uom = frappe.get_cached_value("SC Item", l.item, "uom")
        l.lot_name = l.lot_name or l.item_name or (l.item and frappe.get_cached_value("SC Item", l.item, "item_name"))
    doc.package_value = sum(flt(l.est_amount) for l in doc.lots if l.lot_status != "Hủy")
    if not (0 <= flt(doc.option_pct) <= 30):
        frappe.throw(_("Tùy chọn mua thêm từ 0 đến 30%"))
    if dup := frappe.db.get_value("SC Tender Package", {"tender_plan": doc.tender_plan, "package_code": doc.package_code,
                                                        "name": ["!=", doc.name]}):
        frappe.throw(_("Mã gói {0} đã có trong kế hoạch ({1})").format(doc.package_code, dup))
    # BR01, AC01: tổng giá các gói ≤ kế hoạch
    others = frappe.db.sql("""SELECT COALESCE(SUM(package_value), 0) FROM `tabSC Tender Package`
        WHERE tender_plan = %s AND name != %s AND status != %s""", (doc.tender_plan, doc.name, CANCELLED))[0][0]
    if flt(others) + doc.package_value > flt(plan.total_value) + 0.5:
        frappe.throw(_("Tổng giá các gói ({0}) vượt giá trị kế hoạch {1} ({2})").format(
            _m(flt(others) + doc.package_value), plan.name, _m(plan.total_value)), title=_("F14-BR01"))  # UX-R3-G1-06
    # BR03: chỉ định thầu rút gọn theo hạn mức cấu hình
    if doc.selection_method == SHORT:
        limit = flt(settings.get("shortened_appointment_limit"))
        if limit and doc.package_value > limit:
            frappe.throw(_("Chỉ định thầu rút gọn chỉ cho gói ≤ {0} (cấu hình)").format(_m(limit)), title=_("F14-BR03"))
        if not limit:
            frappe.msgprint(_("Chưa cấu hình hạn mức chỉ định thầu rút gọn"), indicator="orange", alert=True)
    # E1: một vật tư ở nhiều gói của cùng kế hoạch
    items = [l.item for l in doc.lots if l.item]
    if items:
        dup = frappe.db.sql("""SELECT DISTINCT l.item, p.package_code FROM `tabSC Tender Lot` l
            JOIN `tabSC Tender Package` p ON p.name = l.parent
            WHERE p.tender_plan = %s AND p.name != %s AND p.status != %s AND l.item IN %s""",
                            (doc.tender_plan, doc.name, CANCELLED, tuple(items)))
        if dup:
            frappe.msgprint(_("Vật tư có ở gói khác cùng kế hoạch (dấu hiệu chia nhỏ gói thầu): {0}").format(
                ", ".join(f"{i} ({p})" for i, p in dup[:10])), indicator="orange", alert=True, title=_("F14-E1"))
    # BR04: khóa theo trạng thái HIỆN TẠI của kế hoạch (UX-V21-01, V21-02):
    #   kế hoạch đang trình / đã duyệt bậc nào đó → khóa (người lập rút lại kế hoạch để sửa, duyệt lại từ bậc 1);
    #   kế hoạch đã phê duyệt → khóa (điều chỉnh = hủy, sửa, duyệt lại);
    #   kế hoạch Nháp / Bị từ chối → sửa được để trình lại, bất kể trạng thái gói.
    lock = _package_lock(doc, plan)
    if lock and not doc.flags.sc_status_change:
        before = doc.get_doc_before_save() if not doc.is_new() else None
        if doc.is_new():
            frappe.throw(_("Kế hoạch {0} {1} — không thêm gói mới.").format(plan.name, lock), title=_("F14-BR04"))
        if before:
            changed = [f for f in LOCKED_FIELDS if str(before.get(f) or "") != str(doc.get(f) or "")]
            old_lots = [(l.lot_no, l.item, flt(l.qty), flt(l.est_rate)) for l in before.lots]
            new_lots = [(l.lot_no, l.item, flt(l.qty), flt(l.est_rate)) for l in doc.lots]
            if changed or old_lots != new_lots:
                frappe.throw(_("Kế hoạch {0} {1} — số lượng, đơn giá, giá gói đã khóa.").format(plan.name, lock),
                             title=_("F14-BR04"))
    # UX-V21-03: báo ngay khi lưu gói nháp (chặn ở bước trình kế hoạch)
    if doc.lots and not doc.flags.sc_status_change and getattr(frappe.local, "request", None):
        gaps = lot_basis_gaps(doc)
        if gaps:
            frappe.msgprint(_("Trước khi trình kế hoạch cần bổ sung: {0}").format("; ".join(gaps[:10])),
                            title=_("Thiếu căn cứ giá"), indicator="orange", alert=True)
    if doc.is_new() and not doc.milestones:
        for m in MILESTONES:
            doc.append("milestones", {"milestone": m})


def sync_plan(plan_name):
    if not plan_name or not frappe.db.exists("SC Tender Plan", plan_name):
        return
    plan = frappe.get_doc("SC Tender Plan", plan_name)
    pk = _packages(plan_name)
    plan.set("packages", [{"package": p.name, "package_name": p.package_name, "selection_method": p.selection_method,
                           "package_value": p.package_value, "status": p.status} for p in pk])
    for r in plan.packages:
        r.parent, r.parenttype, r.parentfield = plan.name, plan.doctype, "packages"
    frappe.db.delete("SC Tender Plan Package", {"parent": plan_name})
    for i, r in enumerate(plan.packages, 1):
        r.idx = i
        r.db_insert()
    frappe.db.set_value("SC Tender Plan", plan_name, "packages_value",
                        sum(flt(p.package_value) for p in pk if p.status != CANCELLED), update_modified=False)


def _package_lock(pkg, plan):
    """Lý do khóa nội dung gói (None = sửa được)."""
    if pkg.selection_method == CENTRAL or not plan:
        return None if (pkg.is_new() or pkg.status == DRAFT_PKG) else _("gói đã qua bước phê duyệt")
    if plan.docstatus == 1:
        return _("đã được phê duyệt — sửa qua điều chỉnh kế hoạch (hủy, sửa, duyệt lại)")
    if plan.get("approval_status") in ("Chờ duyệt", "Đã duyệt"):
        return _("đang trình duyệt (\"{0}\") — người lập bấm \"Rút lại để sửa\" trên kế hoạch rồi trình lại từ bậc 1").format(
            plan.approval_status)
    return None


def plan_not_approved(pkg):
    """UX-V19 (V14-02): gói không phải mua sắm tập trung phải thuộc kế hoạch đã phê duyệt (đã ghi nhận).
    Trả mô tả trạng thái kế hoạch nếu CHƯA duyệt, None nếu được."""
    if pkg.selection_method == CENTRAL or not pkg.tender_plan:
        return None
    p = frappe.db.get_value("SC Tender Plan", pkg.tender_plan, ["docstatus", "status", "approval_status"], as_dict=True)
    if p and p.docstatus == 1:
        return None
    return (p.approval_status if p and p.approval_status in ("Từ chối", "Chờ duyệt") else (p.status if p else _("không tồn tại")))


def advance(pkg, status, egp_ref=None):
    """(5) Cập nhật tiến độ gói: phát hành hồ sơ → đang đánh giá. E3: mua sắm tập trung bỏ bước nội bộ."""
    _require_law()
    if pkg.selection_method == CENTRAL and status in (ISSUED, EVALUATING) and pkg.status in (DRAFT_PKG, APPROVED_PKG, ISSUED):
        pass
    elif status not in FLOW.get(pkg.status, set()):
        frappe.throw(_("Không chuyển gói từ {0} sang {1}").format(pkg.status, status))
    if status == ISSUED and pkg.selection_method != CENTRAL:
        if not (egp_ref or pkg.egp_ref):
            frappe.throw(_("Nhập số TBMT trên mạng đấu thầu"))
        if not frappe.db.get_value("SC Tender Plan", pkg.tender_plan, "decision_no"):
            frappe.throw(_("Kế hoạch chưa có số quyết định phê duyệt"))
        st = plan_not_approved(pkg)
        if st:
            frappe.throw(_("Kế hoạch {0} đang \"{1}\" — chỉ phát hành hồ sơ khi kế hoạch đã được phê duyệt").format(pkg.tender_plan, st),
                         title=_("Kế hoạch chưa duyệt"))
    if egp_ref:
        pkg.egp_ref = egp_ref
    pkg.status = status
    _milestone(pkg, {ISSUED: "Phát hành hồ sơ mời thầu", EVALUATING: "Đánh giá hồ sơ dự thầu"}[status], nowdate())
    pkg.flags.sc_status_change = True
    pkg.save()
    return pkg.status


def cancel_tender(pkg, reason, lots=None):
    """E2: hủy thầu cả gói, hoặc từng phần → phần đó về Dự kiến để lập lại (sang gói mới)."""
    if not (reason or "").strip():
        frappe.throw(_("Nhập lý do hủy thầu"))
    if pkg.status == AWARDED and not lots:
        frappe.throw(_("Gói đã có kết quả"))
    if isinstance(lots, str):
        lots = json.loads(lots) if lots.strip().startswith("[") else [x.strip() for x in lots.split(",") if x.strip()]
    pkg.flags.sc_status_change = True
    if lots:
        rows = [l for l in pkg.lots if l.lot_no in lots or l.name in lots]
        if not rows:
            frappe.throw(_("Không thấy phần cần hủy"))
        new = frappe.get_doc({"doctype": "SC Tender Package", "tender_plan": pkg.tender_plan,
                              "package_code": f"{pkg.package_code}-L{len(frappe.get_all('SC Tender Package', filters={'tender_plan': pkg.tender_plan})) + 1}",
                              "package_name": _("{0} (lập lại)").format(pkg.package_name), "item_group": pkg.item_group,
                              "selection_method": pkg.selection_method, "procedure": pkg.procedure, "contract_type": pkg.contract_type,
                              "duration_months": pkg.duration_months, "option_pct": pkg.option_pct, "status": DRAFT_PKG,
                              "remarks": _("Lập lại từ {0}: {1}").format(pkg.name, reason),
                              "lots": [{k: l.get(k) for k in ("lot_no", "lot_name", "item", "spec", "uom", "qty", "est_rate",
                                                              "price_basis", "price_ref")} for l in rows]})
        for l in rows:
            l.lot_status = "Hủy"
        pkg.save()  # giá gói giảm trước khi lập gói mới (BR01)
        new.flags.sc_status_change = True
        new.insert()
        pkg.db_set("remarks", ((pkg.remarks or "") + "\n" + _("Hủy phần {0}: {1} → lập lại ở {2}").format(
            ", ".join(l.lot_no for l in rows), reason, new.name)).strip())
        return new.name
    pkg.status, pkg.cancel_reason = CANCELLED, reason
    pkg.save()
    return pkg.status


def suggest_prices(pkg):
    """(3) Giá dự toán từ báo giá đã duyệt (F17) hoặc giá trúng thầu kỳ trước (F15)."""
    n = 0
    for l in pkg.lots:
        if not l.item:
            continue
        q = frappe.db.sql("""SELECT q.name, i.rate FROM `tabSC Supplier Quotation Item` i JOIN `tabSC Supplier Quotation` q ON q.name = i.parent
            WHERE q.docstatus = 1 AND i.item = %s ORDER BY q.quotation_date DESC LIMIT 1""", l.item, as_dict=True)
        a = None
        if frappe.db.table_exists("SC Award Decision Item"):
            a = frappe.db.sql("""SELECT d.name, i.rate FROM `tabSC Award Decision Item` i JOIN `tabSC Award Decision` d ON d.name = i.parent
                WHERE d.docstatus = 1 AND i.item = %s ORDER BY d.decision_date DESC LIMIT 1""", l.item, as_dict=True)
        if q:
            l.est_rate, l.price_basis, l.price_ref = q[0].rate, "Báo giá", q[0].name
            n += 1
        elif a:
            l.est_rate, l.price_basis, l.price_ref = a[0].rate, "Giá trúng thầu tham khảo", a[0].name
            n += 1
    pkg.save()
    return n


# ---------------------------------------------------------------------------
# Từ dự trù tổng hợp (1)(2)
# ---------------------------------------------------------------------------
@frappe.whitelist()
def make_from_procurement_plan(procurement_plan, items=None, plan_name=None, group_by="item_group"):
    """AC02: lập kế hoạch từ Procurement Plan đã duyệt; gợi ý gom gói theo nhóm hàng, mỗi vật tư một phần."""
    _require_law()
    pp = frappe.get_doc("Procurement Plan", procurement_plan)
    if pp.docstatus != 1:
        frappe.throw(_("Dự trù {0} chưa được duyệt").format(pp.name))
    if pp.get("tender_plan") and frappe.db.get_value("SC Tender Plan", pp.tender_plan, "docstatus") != 2:
        frappe.throw(_("Dự trù đã lập kế hoạch {0}").format(pp.tender_plan))
    items = json.loads(items) if isinstance(items, str) else items
    rows = [r for r in pp.items if flt(r.planned_qty) > 0 and (not items or r.item_code in items or r.name in items)]
    if not rows:
        frappe.throw(_("Không có dòng dự trù nào để lập kế hoạch"))
    groups = OrderedDict()
    for r in rows:
        key = frappe.get_cached_value("SC Item", r.item_code, "item_group") if group_by == "item_group" else _("Gói chung")
        groups.setdefault(key or _("Khác"), []).append(r)
    total = sum(flt(r.planned_qty) * flt(r.estimated_unit_cost) for r in rows)
    year = getdate(pp.to_date or pp.plan_date or nowdate()).year
    plan = frappe.get_doc({"doctype": "SC Tender Plan", "plan_name": plan_name or _("KHLCNT năm {0} — {1}").format(year, pp.name),
                           "fiscal_year": year, "total_value": total or 1, "procurement_plan": pp.name}).insert()
    for i, (g, rs) in enumerate(groups.items(), 1):
        pkg = frappe.get_doc({"doctype": "SC Tender Package", "tender_plan": plan.name, "package_code": f"G{i:02d}",
                              "package_name": _("Gói {0}: {1}").format(i, g), "item_group": g if frappe.db.exists("SC Item Group", g) else None,
                              "lots": [{"lot_no": str(j), "item": r.item_code, "uom": r.uom, "qty": r.planned_qty,
                                        "est_rate": r.estimated_unit_cost, "pp_item": r.name} for j, r in enumerate(rs, 1)]})
        pkg.insert()
    plan.reload()
    plan.save()
    pp.db_set("tender_plan", plan.name)
    return plan.name


# ---------------------------------------------------------------------------
# PF-19, xuất Excel phần lô
# ---------------------------------------------------------------------------
@frappe.whitelist()
def plan_tree(plan):
    """Cây Kế hoạch → Gói → Phần, kèm tiến độ."""
    from supplycore.utils.guards import require, PROCUREMENT  # UX-R3-G4-07
    require(PROCUREMENT | {"SupplyCore Council Member", "SupplyCore Executive", "SupplyCore Auditor"}, 'kế hoạch lựa chọn nhà thầu')
    p = frappe.get_doc("SC Tender Plan", plan)
    out = []
    for r in _packages(plan):
        pkg = frappe.get_doc("SC Tender Package", r.name)
        out.append({"name": pkg.name, "package_code": pkg.package_code, "package_name": pkg.package_name,
                    "selection_method": pkg.selection_method, "package_value": pkg.package_value, "status": pkg.status,
                    "egp_ref": pkg.egp_ref, "lots": [l.as_dict() for l in pkg.lots],
                    "milestones": [m.as_dict() for m in pkg.milestones]})
    return {"plan": p.as_dict(), "packages": out}


@frappe.whitelist()
def export_lots(package=None, plan=None):
    """Xuất Excel danh mục phần lô (nhập lên mạng đấu thầu)."""
    from supplycore.utils.guards import require, PROCUREMENT  # UX-R3-G4-07
    require(PROCUREMENT | {"SupplyCore Council Member", "SupplyCore Executive", "SupplyCore Auditor"}, 'danh mục phần lô')
    from frappe.utils.xlsxutils import make_xlsx
    names = [package] if package else [p.name for p in _packages(plan)]
    data = [["Mã gói", "Tên gói", "Phần số", "Tên phần", "Mã vật tư", "Tên vật tư", "Thông số kỹ thuật", "ĐVT", "Số lượng",
             "Đơn giá dự toán", "Thành tiền", "Căn cứ giá"]]
    for n in names:
        pkg = frappe.get_doc("SC Tender Package", n)
        for l in pkg.lots:
            if l.lot_status == "Hủy":
                continue
            data.append([pkg.package_code, pkg.package_name, l.lot_no, l.lot_name, l.item, l.item_name, l.spec, l.uom, l.qty,
                         l.est_rate, l.est_amount, l.price_basis])
    x = make_xlsx(data, "Phan lo")
    frappe.response["filename"] = f"phan-lo-{package or plan}.xlsx"
    frappe.response["filecontent"] = x.getvalue()
    frappe.response["type"] = "binary"


def _m(v):
    """UX-R3-G1-06: số tiền trong câu báo kiểu Việt — 1.600.000 ₫ (không 1,600,000)."""
    from supplycore.utils.printing import fmt_money
    return fmt_money(v) + " ₫"
