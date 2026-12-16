"""UX-T06: đủ vai trò bảng 0.4 — thêm SupplyCore Integration; ATHC dùng một tên SupplyCore Chemical Safety."""
import frappe


def execute():
    for r in ("SupplyCore Tender Officer", "SupplyCore Council Member", "SupplyCore Chemical Safety", "SupplyCore Integration"):
        if not frappe.db.exists("Role", r):
            frappe.get_doc({"doctype": "Role", "role_name": r, "desk_access": 0 if r == "SupplyCore Integration" else 1}
                           ).insert(ignore_permissions=True)
    # Người đã có vai trò ATHC tên cũ → thêm tên mới (giữ tên cũ để không mất quyền giữa chừng)
    for u in frappe.get_all("Has Role", filters={"role": "Chemical Safety Officer", "parenttype": "User"}, pluck="parent"):
        if not frappe.db.exists("Has Role", {"parent": u, "role": "SupplyCore Chemical Safety"}):
            frappe.get_doc("User", u).add_roles("SupplyCore Chemical Safety")
    for dt in ("sc_chemical_incident", "sc_ghs_class", "sc_chemical_regulation_list"):
        frappe.reload_doc("supplycore", "doctype", dt)
