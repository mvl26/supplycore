"""UX-B03 — Giám đốc duyệt hội đồng thì hội đồng có hiệu lực (gán vai trò thành viên không cần quyền sửa User)."""

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.setup import seed_councils as sc
from supplycore.utils import approval as eng


class TestUXB03(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_executive_approval_activates_council(self):
        if not (frappe.db.exists("User", sc.CREATOR) and frappe.db.exists("User", sc.APPROVER)):
            self.skipTest("thiếu người dùng demo")
        url = sc._decision_file()
        frappe.set_user(sc.CREATOR)
        d = frappe.get_doc({"doctype": "SC Council", "council_type": "Kiểm kê", "council_name": "Test UX-B03",
                            "decision_no": "T/UX", "decision_date": "2026-01-02", "valid_from": "2026-01-02",
                            "decision_file": url,
                            "members": [{"user": u, "position": p, "council_role": r, "required_signature": 1}
                                        for u, p, r in sc.MEMBERS if frappe.db.exists("User", u)]}).insert()
        eng.start(d)
        frappe.set_user(sc.APPROVER)
        eng.approve(frappe.get_doc("SC Council", d.name))
        frappe.set_user("Administrator")
        d.reload()
        self.assertEqual(d.docstatus, 1)
        self.assertEqual(d.status, "Hiệu lực")
        self.assertIn("SupplyCore Council Member", frappe.get_roles(sc.MEMBERS[1][0]))
