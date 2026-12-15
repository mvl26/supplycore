"""F06: loại hàng mặc định theo nhóm hàng; đặt item_type, tình trạng, mua sắm tập trung cho vật tư hiện có."""

import frappe

GROUP_TYPES = {
    "Hóa chất sinh phẩm": "Hóa chất IVD",
    "Vật tư tiêu hao": "VTYT tiêu hao",
    "Vật tư thay thế": "VTYT tiêu hao",
    "Sát khuẩn": "Hóa chất khử khuẩn",
    "Cồn y tế": "Hóa chất khử khuẩn",
    "Dịch truyền": "Vật tư khác",
    "Vật tư phụ trợ": "Vật tư khác",
}


def execute():
    frappe.reload_doc("supplycore", "doctype", "sc_item_group")
    frappe.reload_doc("supplycore", "doctype", "sc_item")
    from supplycore.utils.legal import default_item_type

    for g, t in GROUP_TYPES.items():
        if frappe.db.exists("SC Item Group", g) and not frappe.db.get_value("SC Item Group", g, "default_item_type"):
            frappe.db.set_value("SC Item Group", g, "default_item_type", t, update_modified=False)
    cache = {}
    for it in frappe.get_all("SC Item", filters={"item_type": ["in", ["", None]]}, fields=["name", "item_group"]):
        if it.item_group not in cache:
            cache[it.item_group] = default_item_type(it.item_group) or "Vật tư khác"
        frappe.db.set_value("SC Item", it.name, "item_type", cache[it.item_group], update_modified=False)
    frappe.db.sql("UPDATE `tabSC Item` SET registration_status='Còn hiệu lực' WHERE IFNULL(registration_status,'')=''")
    frappe.db.sql("UPDATE `tabSC Item` SET is_central_procurement='Không' WHERE IFNULL(is_central_procurement,'')=''")
