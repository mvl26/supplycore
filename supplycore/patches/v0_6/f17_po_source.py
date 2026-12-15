"""F17: dò ngược nguồn cho dòng PO hiện có; tính lại dòng hợp đồng; quy tắc duyệt báo giá; bậc GĐ bắt buộc khi
PO dùng tùy chọn mua thêm / khẩn cấp."""

import frappe
from frappe.utils import flt


def execute():
    for dt in ("sc_supplier_quotation_item", "sc_supplier_quotation", "sc_quotation_comparison_row", "sc_quotation_comparison",
               "sc_purchase_order_item", "sc_purchase_order", "sc_approval_step", "supplycore_settings"):
        frappe.reload_doc("supplycore", "doctype", dt)
    frappe.reload_doc("m1_contract", "doctype", "fc_item")

    # Bậc GĐ của quy tắc PO: luôn áp dụng khi cần GĐ (tùy chọn mua thêm, khẩn cấp)
    for rule in frappe.get_all("SC Approval Rule", filters={"document_type": "SC Purchase Order"}, pluck="name"):
        for s in frappe.get_all("SC Approval Step", filters={"parent": rule, "role": "SupplyCore Executive"}, pluck="name"):
            if not frappe.db.get_value("SC Approval Step", s, "force_condition"):
                frappe.db.set_value("SC Approval Step", s, "force_condition", "doc.sc_requires_executive")
    if not frappe.db.exists("SC Approval Rule", "Báo giá"):
        threshold = flt(frappe.db.get_single_value("SupplyCore Settings", "po_approval_threshold")) or 50000000
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Báo giá", "document_type": "SC Supplier Quotation",
                        "enabled": 1, "priority": 0, "description": "F17: báo giá mua ngoài thầu",
                        "steps": [{"step_no": 1, "role": "SupplyCore Manager", "sla_hours": 24},
                                  {"step_no": 2, "role": "SupplyCore Executive", "amount_from": threshold, "sla_hours": 48}]}
                       ).insert(ignore_permissions=True)

    # Dò ngược: dòng PO khớp duy nhất (NCC, vật tư, đơn giá) với dòng hợp đồng → gán; còn lại "Chưa xác định nguồn"
    rows = frappe.db.sql("""SELECT poi.name, poi.item, poi.rate, po.supplier, po.framework_contract, po.name po
        FROM `tabSC Purchase Order Item` poi JOIN `tabSC Purchase Order` po ON po.name = poi.parent
        WHERE IFNULL(poi.sc_fc_item, '') = '' AND IFNULL(poi.sc_source_type, '') IN ('', 'Hợp đồng')""", as_dict=True)
    for r in rows:
        cands = frappe.db.sql("""SELECT fi.name, fi.parent FROM `tabFC Item` fi JOIN `tabFramework Contract` fc ON fc.name = fi.parent
            WHERE fi.item_code = %s AND fc.supplier = %s AND fc.docstatus = 1 AND ABS(fi.unit_price - %s) < 0.5""",
                              (r.item, r.supplier, flt(r.rate)), as_dict=True)
        if r.framework_contract:
            cands = [c for c in cands if c.parent == r.framework_contract] or cands
        if len(cands) == 1:
            frappe.db.set_value("SC Purchase Order Item", r.name, {"sc_source_type": "Hợp đồng", "sc_fc_item": cands[0].name,
                                                                   "sc_framework_contract": cands[0].parent,
                                                                   "sc_contract_rate": r.rate}, update_modified=False)
        else:
            frappe.db.set_value("SC Purchase Order Item", r.name, "sc_source_type", "Chưa xác định nguồn", update_modified=False)
    from supplycore.utils.po_source import recalc_fc

    for fc in frappe.get_all("Framework Contract", filters={"docstatus": 1}, pluck="name"):
        recalc_fc(fc)
