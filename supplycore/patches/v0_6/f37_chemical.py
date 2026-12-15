"""F37: hóa chất — vai An toàn hóa chất, nhóm GHS chuẩn + tương kỵ mặc định, đánh dấu vật tư hóa chất hiện có.

Danh mục kiểm soát / ngưỡng theo CAS (SC Chemical Regulation List) KHÔNG seed: ATHC nhập theo văn bản hiện hành (BR02).
"""

import frappe

GHS = [
    ("Chất nổ", "GHS01", ["Dễ cháy", "Ôxy hóa"]),
    ("Dễ cháy", "GHS02", ["Ôxy hóa"]),
    ("Ôxy hóa", "GHS03", []),
    ("Khí nén", "GHS04", []),
    ("Ăn mòn", "GHS05", []),
    ("Độc cấp tính", "GHS06", []),
    ("Gây kích ứng, có hại", "GHS07", []),
    ("Nguy hại sức khỏe lâu dài", "GHS08", []),
    ("Nguy hại môi trường", "GHS09", []),
]


def execute():
    for dt in ("sc_ghs_class_link", "sc_item_cas", "sc_item_max_storage", "sc_ghs_class", "sc_chemical_regulation_list",
               "sc_chemical_incident", "sc_item", "supplycore_settings", "sc_stock_entry", "sc_item_request"):
        frappe.reload_doc("supplycore", "doctype", dt)
    if not frappe.db.exists("Role", "Chemical Safety Officer"):
        frappe.get_doc({"doctype": "Role", "role_name": "Chemical Safety Officer", "desk_access": 1}).insert(ignore_permissions=True)
    for name, pic, _bad in GHS:
        if not frappe.db.exists("SC GHS Class", name):
            frappe.get_doc({"doctype": "SC GHS Class", "class_name": name, "pictogram": pic}).insert(ignore_permissions=True)
    for name, _pic, bad in GHS:
        d = frappe.get_doc("SC GHS Class", name)
        have = {r.ghs_class for r in d.incompatible_with}
        for b in bad:
            if b not in have:
                d.append("incompatible_with", {"ghs_class": b})
        d.save(ignore_permissions=True)
    frappe.db.sql("UPDATE `tabSC Item` SET sc_is_chemical = IF(item_type LIKE 'Hóa chất%%', 1, 0)")
    if not frappe.db.get_single_value("SupplyCore Settings", "sds_max_age_years"):
        frappe.db.set_single_value("SupplyCore Settings", "sds_max_age_years", 5)
