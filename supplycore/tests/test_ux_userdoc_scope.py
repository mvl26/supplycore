"""Tài liệu test người dùng V2 — D6-02, D6-05, D6-10, D7-03, D7-04."""

import types

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today


class _Req:
    path = "/api/method/x"


def _scoped_user():
    """User thử chỉ phụ trách 1 kho (tạo trong transaction, rollback ở tearDown)."""
    whs = frappe.get_all("SC Warehouse", filters={"is_group": 0}, pluck="name", limit=2)
    u = "_t.scope.d6@sc.local"
    if not frappe.db.exists("User", u):
        frappe.get_doc({"doctype": "User", "email": u, "first_name": "Scope", "send_welcome_email": 0,
                        "roles": [{"role": "SupplyCore Storekeeper"}]}).insert(ignore_permissions=True)
    if not frappe.db.exists("SC User Scope", u):
        frappe.get_doc({"doctype": "SC User Scope", "user": u, "all_warehouses": 0, "all_departments": 1,
                        "warehouses": [{"warehouse": whs[0]}]}).insert(ignore_permissions=True)
    frappe.clear_cache(user=u)
    return u, whs[0], whs[1]


class TestUserDocScope(FrappeTestCase):
    def setUp(self):
        self._req = getattr(frappe.local, "request", None)

    def tearDown(self):
        frappe.local.request = self._req
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # D6-02
    def test_blacklist_blocks_po_and_fc(self):
        from supplycore.utils.supplier_onboarding import assert_not_blacklisted
        sup = frappe.db.get_value("SC Supplier", {}, "name")
        frappe.db.set_value("SC Supplier", sup, "blacklist_flag", 1)
        po = frappe.new_doc("SC Purchase Order")
        po.supplier = sup
        with self.assertRaises(frappe.ValidationError):
            assert_not_blacklisted(po)
        fc = frappe.new_doc("Framework Contract")
        fc.supplier = sup
        with self.assertRaises(frappe.ValidationError):
            assert_not_blacklisted(fc)
        fc.executive_override_blacklist = 1
        assert_not_blacklisted(fc)  # có override thì qua

    def test_override_only_executive(self):
        u = "test.accountant@sc.local"
        if not frappe.db.exists("User", u) or {"SupplyCore Executive", "System Manager"} & set(frappe.get_roles(u)):
            self.skipTest("no plain accountant")
        fc = frappe.new_doc("Framework Contract")
        fc.executive_override_blacklist = 1
        frappe.set_user(u)
        with self.assertRaises(frappe.PermissionError):
            fc._guard_blacklist_override()

    # D6-05
    def test_multi_side_out_of_scope_blocked(self):
        from supplycore.utils import scope
        u, mine, other = _scoped_user()
        self.assertEqual(scope.allowed_warehouses(u), [mine])
        se = frappe.new_doc("SC Stock Entry")
        se.from_warehouse, se.to_warehouse = other, other
        frappe.local.request = _Req()
        frappe.set_user(u)
        with self.assertRaises(frappe.PermissionError):
            scope.validate_multi_side_scope(se)
        se.to_warehouse = mine
        scope.validate_multi_side_scope(se)  # một phía trong phạm vi thì được

    def test_multi_side_skips_system_flow(self):
        from supplycore.utils import scope
        frappe.local.request = None
        se = frappe.new_doc("SC Stock Entry")
        se.from_warehouse = "X"
        scope.validate_multi_side_scope(se)

    # D6-10
    def test_po_query_uses_lines(self):
        from supplycore.utils import scope
        q = scope._po_wh_clause(["Kho A"])
        self.assertIn("EXISTS", q)
        self.assertIn("poi.warehouse", q)
        self.assertEqual(frappe.get_hooks("permission_query_conditions")["SC Purchase Order"][-1], "supplycore.utils.scope.po_query")

    def test_po_query_expired(self):
        from supplycore.utils import scope
        u, mine, _o = _scoped_user()
        self.assertIn("EXISTS", scope.po_query(u))
        frappe.db.set_value("SC User Scope", u, "valid_to", add_days(today(), -1))
        frappe.clear_document_cache("SC User Scope", u)
        self.assertEqual(scope.po_query(u), "1=0")

    # D7-03
    def _doc(self, date, creation=None):
        vals = dict(doctype="SC Stock Entry", docstatus=1, _action="submit", creation=creation or frappe.utils.now())
        d = types.SimpleNamespace(**vals)
        d.get = lambda k, default=None: vals.get(k, default)
        return d

    def test_future_date_blocked(self):
        from supplycore.utils.period_lock import _check_posting_window
        u = "test.storekeeper@sc.local"
        if not frappe.db.exists("User", u):
            self.skipTest("no user")
        frappe.local.request = _Req()
        frappe.set_user(u)
        with self.assertRaises(frappe.ValidationError):
            _check_posting_window(self._doc(add_days(today(), 2)), add_days(today(), 2))

    def test_backdate_limit(self):
        from supplycore.utils.period_lock import _check_posting_window, BACKDATE_ROLES
        limit = frappe.utils.cint(frappe.db.get_single_value("SupplyCore Settings", "backdate_limit_days"))
        u = "test.storekeeper@sc.local"
        if limit <= 0 or not frappe.db.exists("User", u) or BACKDATE_ROLES & set(frappe.get_roles(u)):
            self.skipTest("no limit / user")
        frappe.local.request = _Req()
        frappe.set_user(u)
        old = add_days(today(), -(limit + 5))
        with self.assertRaises(frappe.ValidationError):
            _check_posting_window(self._doc(old), old)
        # chứng từ lập từ lâu, chờ duyệt: ngày chứng từ = ngày lập → không coi là ghi lùi
        _check_posting_window(self._doc(old, creation=old + " 08:00:00"), old)
        frappe.local.request = None
        _check_posting_window(self._doc(old), old)  # script nhập liệu không áp

    # D7-04
    def test_backdated_sle_updates_later_balances(self):
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry, repost_balances
        item = frappe.db.get_value("SC Item", {"has_batch_no": 0}, "name")
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0}, "name")
        if not item or not wh:
            self.skipTest("no data")
        base = SCStockLedgerEntry.get_qty(item, wh)
        frappe.db.sql("DELETE FROM `tabSC Stock Ledger Entry` WHERE item=%s AND warehouse=%s AND posting_date > %s",
                      (item, wh, add_days(today(), -30)))  # rollback ở tearDown
        n1 = SCStockLedgerEntry.post(item, wh, 10, "Test", "T1", posting_date=add_days(today(), -1), posting_time="10:00:00")
        n2 = SCStockLedgerEntry.post(item, wh, 5, "Test", "T2", posting_date=add_days(today(), -5), posting_time="10:00:00")
        b1 = frappe.db.get_value("SC Stock Ledger Entry", n1, "balance_qty")
        b2 = frappe.db.get_value("SC Stock Ledger Entry", n2, "balance_qty")
        self.assertAlmostEqual(b2 + 10, b1)  # dòng sau (n1) đã cộng phần ghi lùi ngày
        res = repost_balances(item, wh)
        self.assertIn("changed", res)
        self.assertAlmostEqual(frappe.db.get_value("SC Stock Ledger Entry", n1, "balance_qty"), b1)  # đã đúng thứ tự
        self.assertTrue(base is not None)
