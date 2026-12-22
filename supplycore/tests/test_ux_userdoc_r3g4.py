"""Retest lượt 3 nhóm G4: kiểm vai API, định dạng tiền HĐĐT, mẫu in hóa đơn mua / phiếu chi, thông báo ủy quyền."""

import frappe
from frappe.tests.utils import FrappeTestCase

WARD = "test.ward@sc.local"
BHYT = "test.bhyt@sc.local"


def _user(u):
    return frappe.db.exists("User", u)


class TestUxR3G4(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _denied(self, user, fn, *a, **kw):
        if not _user(user):
            self.skipTest(f"thiếu {user}")
        frappe.set_user(user)
        try:
            with self.assertRaises(frappe.PermissionError):
                fn(*a, **kw)
        finally:
            frappe.set_user("Administrator")

    def test_r3g4_04_alert_create_mr_needs_create_perm(self):
        name = frappe.db.get_value("SC Alert", {"alert_type": "low_stock"}, "name") \
            or frappe.db.get_value("SC Alert", {"alert_type": "low_stock"}, "name")
        if not name:
            self.skipTest("không có cảnh báo tồn thấp")
        doc = frappe.get_doc("SC Alert", name)
        self._denied(BHYT, doc._need, "SC Material Request")

    def test_r3g4_05_his_retry_all_role(self):
        from supplycore.utils import his_consumption as h
        self._denied(BHYT, h._his_guard)
        # vai xử lý: quản trị luôn được, đi đường get_all
        self.assertTrue(h._his_guard())

    def test_r3g4_05_consumption_retry_needs_write(self):
        name = frappe.db.get_value("SC Consumption Record", {"docstatus": 0}, "name")
        if not name:
            self.skipTest("không có phiếu tiêu hao")
        doc = frappe.get_doc("SC Consumption Record", name)
        if frappe.has_permission("SC Consumption Record", "write", user=BHYT):
            self.skipTest("BHYT có quyền ghi trên site này")
        self._denied(BHYT, doc.retry)

    def test_r3g4_06_tender_plan_tree_blocked_for_ward(self):
        from supplycore.utils.tender import plan_tree
        plan = frappe.db.get_value("SC Tender Plan", {}, "name")
        if not plan:
            self.skipTest("không có kế hoạch thầu")
        self._denied(WARD, plan_tree, plan)
        self._denied(BHYT, plan_tree, plan)

    def test_r3g4_07_guards(self):
        from supplycore.m4_wms.api.quick_stock import reconcile_all_bins
        from supplycore.utils.journal_export import mapping_overview
        from supplycore.utils.disposal import value_report
        from supplycore.utils.inspection_record import pending_receipts
        from supplycore.m10_traceability.api.investigation import verify_audit_integrity
        for u in (WARD, BHYT):
            self._denied(u, reconcile_all_bins)
            self._denied(u, mapping_overview)
            self._denied(u, value_report)
            self._denied(u, pending_receipts)
            self._denied(u, verify_audit_integrity, "SC Item", "x")

    def test_r3g4_07_valid_roles_still_pass(self):
        from supplycore.utils.journal_export import mapping_overview
        from supplycore.utils.disposal import value_report
        acc = frappe.db.get_value("Has Role", {"role": "SupplyCore Accountant", "parenttype": "User",
                                              "parent": ["like", "test.%"]}, "parent")
        if not acc:
            self.skipTest("thiếu kế toán test")
        frappe.set_user(acc)
        mapping_overview()
        value_report()

    def test_r3g4_10_einvoice_money_no_decimals(self):
        import inspect
        from supplycore.utils import einvoice
        src = inspect.getsource(einvoice)
        self.assertIn('return f"{flt(v):,.0f}".replace(",", ".") + " ₫"', src)  # UX-R4: chuyển thành _money, dùng cả dòng đơn giá
        self.assertEqual(einvoice._money(6000), "6.000 ₫")

    def test_r3g4_11_print_formats_exist_and_render(self):
        for dt, pf in (("SC Purchase Invoice", "PF-25 Hóa đơn mua"), ("SC Payment Entry", "PF-26 Phiếu chi")):
            self.assertTrue(frappe.db.exists("Print Format", pf), pf)
            n = frappe.db.get_value(dt, {"docstatus": 1}, "name")
            if not n:
                continue
            html = frappe.get_print(dt, n, pf, no_letterhead=1)
            self.assertIn("PF-2", html)
            self.assertIn("bằng chữ", html)

    def test_r3g4_12_delegation_message_format(self):
        import inspect
        from supplycore.supplycore.doctype.sc_approval_delegation import sc_approval_delegation as m
        src = inspect.getsource(m.SCApprovalDelegation.after_insert)
        self.assertIn("formatdate(self.from_date)", src)
        self.assertIn("get_fullname(self.delegate)", src)
