import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.utils import approval


class TestUxV03PaymentKtt(FrappeTestCase):
    """UX-V03 / F03-BR03: đề nghị thanh toán duyệt KTT rồi GĐ — Kế toán thường không duyệt bậc 1."""

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_rule_steps(self):
        steps = frappe.get_all("SC Approval Step", filters={"parent": "Đề nghị thanh toán"}, fields=["step_no", "role"], order_by="step_no")
        self.assertEqual([(s.step_no, s.role) for s in steps],
                         [(1, "SupplyCore Chief Accountant"), (2, "SupplyCore Executive")])

    def test_ktt_has_accountant_access(self):
        self.assertTrue(frappe.db.exists("Role", "SupplyCore Chief Accountant"))
        for dt in ("SC Payment Request", "SC Purchase Invoice", "SC Payment Entry"):
            self.assertTrue(frappe.db.exists("DocPerm", {"parent": dt, "role": "SupplyCore Chief Accountant", "read": 1}), dt)
