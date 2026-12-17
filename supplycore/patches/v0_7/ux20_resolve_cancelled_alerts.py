"""UX-V20-04 (V10-07): đóng cảnh báo còn mở của chứng từ đã hủy hoặc đã xóa."""
import frappe
from frappe.utils import now


def execute():
    rows = frappe.db.sql("""SELECT name, reference_doctype, reference_name FROM `tabSC Alert`
        WHERE resolved = 0 AND IFNULL(reference_doctype, '') != '' AND IFNULL(reference_name, '') != ''""", as_dict=True)
    meta_ok = {}
    for r in rows:
        dt = r.reference_doctype
        if dt not in meta_ok:
            meta_ok[dt] = frappe.db.exists("DocType", dt) and frappe.get_meta(dt).is_submittable
        gone = not frappe.db.exists(dt, r.reference_name) if frappe.db.exists("DocType", dt) else True
        cancelled = (not gone and meta_ok[dt]
                     and frappe.db.get_value(dt, r.reference_name, "docstatus") == 2)
        if gone or cancelled:
            frappe.db.set_value("SC Alert", r.name, {
                "resolved": 1, "resolution_action": "Dismissed", "resolved_by": "Administrator", "resolved_at": now(),
                "remarks": "Tự đóng: chứng từ đã " + ("xóa" if gone else "hủy")}, update_modified=False)
    # UX-V20-07: tiêu đề cảnh báo cũ còn tên kỹ thuật
    frappe.db.sql("""UPDATE `tabSC Alert` SET title = REPLACE(title, 'Framework Contract ', 'Hợp đồng khung ')
                     WHERE title LIKE 'Framework Contract %%'""")
