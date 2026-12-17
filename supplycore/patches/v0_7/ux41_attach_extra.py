"""UX-V41-01: gắn tệp riêng tư cũ ở ô nhiều tệp / bảng con vào chứng từ cha."""
import frappe


def execute():
    from supplycore.utils.private_files import attach_extra
    dts = frappe.get_all("DocField", filters={"fieldname": "attachments", "parent": ["like", "SC %"]}, pluck="parent")
    dts += ["Framework Contract"] if frappe.db.exists("DocField", {"parent": "Framework Contract", "fieldname": "attachments"}) else []
    for dt in set(dts):
        for name in frappe.get_all(dt, filters={"attachments": ["like", "%/private/files/%"]}, pluck="name"):
            attach_extra(frappe.get_doc(dt, name))
