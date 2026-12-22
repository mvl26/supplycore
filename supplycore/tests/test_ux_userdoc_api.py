"""Sửa theo tài liệu test người dùng (Test-Supplycore_V2): phân quyền API, kế toán, phạm vi."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today


def _user_with(role):
    return frappe.db.get_value("Has Role", {"role": role, "parenttype": "User", "parent": ["like", "test.%"]}, "parent")


class TestUserDocApi(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_d11_01_quick_approve_not_whitelisted(self):
        from supplycore.utils import supplier_onboarding as so
        self.assertNotIn(so.quick_approve_from_award, frappe.whitelisted)

    def test_d11_03_ward_blocked_from_finance_apis(self):
        u = "test.ward@sc.local" if frappe.db.exists("User", "test.ward@sc.local") else None
        if not u or set(frappe.get_roles(u)) - {"SupplyCore Ward Staff", "All", "Guest", "Desk User"}:
            self.skipTest("no ward user")
        from supplycore.api.accounting import supplier_balance
        from supplycore.utils.payment_request import schedule, supplier_bank
        from supplycore.utils.award import price_history
        sup = frappe.db.get_value("SC Supplier", {}, "name")
        frappe.set_user(u)
        for fn, args in ((supplier_balance, (sup,)), (schedule, ()), (supplier_bank, (sup,)), (price_history, ())):
            with self.assertRaises(frappe.PermissionError):
                fn(*args)

    def test_d10_07_storekeeper_no_bank(self):
        u = _user_with("SupplyCore Storekeeper")
        if not u or set(frappe.get_roles(u)) & {"SupplyCore Accountant", "SupplyCore Manager", "System Manager"}:
            self.skipTest("no plain storekeeper")
        from supplycore.utils.payment_request import supplier_bank
        frappe.set_user(u)
        with self.assertRaises(frappe.PermissionError):
            supplier_bank(frappe.db.get_value("SC Supplier", {}, "name"))

    def test_d10_08_bank_verified_not_settable_on_save(self):
        sup = frappe.db.get_value("SC Supplier", {"bank_account_no": ["is", "set"], "bank_verified": 0}, "name")
        if not sup:
            self.skipTest("no data")
        d = frappe.get_doc("SC Supplier", sup)
        d.bank_verified = 1
        d.flags.ignore_mandatory = True
        d.save(ignore_permissions=True)
        self.assertEqual(frappe.db.get_value("SC Supplier", sup, "bank_verified"), 0)

    def test_d12_03_advance_fields_not_on_submit(self):
        meta = frappe.get_meta("Framework Contract")
        for f in ("sc_advance_paid", "sc_advance_deducted"):
            self.assertFalse(meta.get_field(f).allow_on_submit)

    def test_d15_02_accountant_cannot_lock(self):
        from supplycore.utils import period_lock
        self.assertNotIn("SupplyCore Accountant", period_lock.LOCK_ROLES)
        self.assertIn("SupplyCore Chief Accountant", period_lock.LOCK_ROLES)

    def test_d16_01_manager_cannot_delegate_for_others(self):
        from supplycore.supplycore.doctype.sc_approval_delegation import sc_approval_delegation as m
        self.assertNotIn("SupplyCore Manager", m.ADMIN_ROLES)
        d = frappe.get_doc({"doctype": "SC Approval Delegation", "delegator": "Administrator", "delegate": "Guest",
                            "from_date": today(), "to_date": add_days(today(), 120)})
        with self.assertRaises(frappe.ValidationError):
            d.validate()

    def test_d9_02_manual_deduct_blocked(self):
        sup = frappe.db.get_value("SC Supplier", {}, "name")
        pe = frappe.get_doc({"doctype": "SC Payment Entry", "supplier": sup, "payment_method": "Khấu trừ tạm ứng", "amount": 1000})
        with self.assertRaises(frappe.ValidationError):
            pe._validate_against_request()
        pe.payment_method = "Bank Transfer"
        pe.amount = 0
        with self.assertRaises(frappe.ValidationError):
            pe._validate_against_request()

    def test_d6_01_expired_scope_hides(self):
        from supplycore.utils import scope
        u = frappe.db.get_value("SC User Scope", {"all_warehouses": 0}, "user")
        if not u or scope.is_unrestricted(u):
            self.skipTest("no scoped user")
        frappe.db.set_value("SC User Scope", u, "valid_to", add_days(today(), -1))
        frappe.clear_document_cache("SC User Scope", u)
        self.assertEqual(scope.expired_scope_query(u, "SC Purchase Receipt"), "1=0")

    def test_m23_03_no_invoice_before_qc(self):
        pr = frappe.db.get_value("SC Purchase Receipt", {"docstatus": 1, "qc_required": 1, "qc_status": "Pending", "is_return": 0}, "name")
        if not pr:
            self.skipTest("no pending PR")
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import make_invoice_from_pr
        with self.assertRaises(frappe.ValidationError):
            make_invoice_from_pr(pr)
