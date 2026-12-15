"""F19: gộp đề nghị → PO, phản hồi NCC; PO cũ đã gửi: đã xác nhận → Xác nhận đủ, còn lại → Chưa phản hồi."""

import frappe


def execute():
    frappe.reload_doc("supplycore", "doctype", "sc_po_request_link")
    for dt in ("sc_purchase_order_item", "sc_purchase_order", "sc_supplier"):
        frappe.reload_doc("supplycore", "doctype", dt)
    frappe.db.sql("""UPDATE `tabSC Purchase Order` SET sc_supplier_ack = IF(IFNULL(supplier_confirmation_received, 0) = 1
        OR status IN ('Partially Received', 'Received', 'Closed'), 'Xác nhận đủ', 'Chưa phản hồi')
        WHERE docstatus = 1 AND (IFNULL(sc_supplier_ack, '') = '' OR (sc_supplier_ack = 'Chưa phản hồi' AND sc_ack_on IS NULL))""")
    # dòng PO cũ tạo từ đề nghị (UC-08): liên kết theo vật tư để BR02 không gộp lại phần đã đặt
    for po in frappe.db.sql("""SELECT name, material_request FROM `tabSC Purchase Order`
            WHERE docstatus < 2 AND IFNULL(material_request, '') != ''""", as_dict=True):
        if frappe.db.exists("SC PO Request Link", {"parent": po.name}):
            continue
        mri = {r.item: r for r in frappe.get_all("SC Material Request Item", filters={"parent": po.material_request},
                                                 fields=["name", "item", "qty"])}
        for i, r in enumerate(frappe.get_all("SC Purchase Order Item", filters={"parent": po.name},
                                             fields=["name", "item", "qty"], order_by="idx"), 1):
            m = mri.get(r.item)
            if not m:
                continue
            frappe.get_doc({"doctype": "SC PO Request Link", "parent": po.name, "parenttype": "SC Purchase Order",
                            "parentfield": "sc_mr_links", "idx": i, "po_item": r.name, "item": r.item,
                            "material_request": po.material_request, "mr_item": m.name, "qty": r.qty}).db_insert()
