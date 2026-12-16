"""UX-B05: gộp cảnh báo đang mở trùng nhau (cùng loại, đối tượng, tiêu đề — mỗi bản một người nhận) thành một."""
import frappe


def execute():
    frappe.reload_doc("m11_dashboard", "doctype", "sc_alert")
    rows = frappe.db.sql("""SELECT name, alert_type, reference_doctype, reference_name, title, assigned_to, severity
        FROM `tabSC Alert` WHERE resolved = 0 AND IFNULL(original_alert, '') = ''
        ORDER BY creation""", as_dict=True)
    rank = {"Info": 0, "Warning": 1, "Critical": 2}
    groups = {}
    for r in rows:
        key = (r.alert_type, r.reference_doctype or "", r.reference_name or "", r.title or "")
        groups.setdefault(key, []).append(r)
    for key, g in groups.items():
        keep = g[0]
        users = list(dict.fromkeys(x.assigned_to for x in g if x.assigned_to))
        sev = max((x.severity for x in g), key=lambda s: rank.get(s, 0))
        frappe.db.set_value("SC Alert", keep.name, {"sc_recipients": ", ".join(users), "severity": sev,
                                                    "assigned_to": keep.assigned_to or (users[0] if users else None)},
                            update_modified=False)
        for x in g[1:]:
            frappe.db.sql("UPDATE `tabSC Alert` SET original_alert = NULL WHERE original_alert = %s", x.name)
            frappe.delete_doc("SC Alert", x.name, ignore_permissions=True, force=True)
