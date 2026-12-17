"""UX-V20-04 (V10-07): chứng từ bị hủy hoặc xóa thì đóng ngay các cảnh báo đang mở của nó — không chờ tác vụ 06:00."""
import frappe
from frappe.utils import now


def resolve_for_doc(doc, method=None):
    if not (doc.doctype.startswith("SC ") or doc.doctype == "Framework Contract") or doc.doctype == "SC Alert":
        return
    names = frappe.get_all("SC Alert", filters={"resolved": 0, "reference_doctype": doc.doctype,
                                                "reference_name": doc.name}, pluck="name")
    for n in names:
        frappe.db.set_value("SC Alert", n, {
            "resolved": 1, "resolution_action": "Dismissed", "resolved_by": frappe.session.user, "resolved_at": now(),
            "remarks": "Tự đóng: chứng từ đã " + ("hủy" if method == "on_cancel" else "xóa"),
        }, update_modified=False)
