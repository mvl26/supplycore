"""Tài liệu test người dùng V2 — nhóm G2/D6-04: WMS, thu hồi, kiểm kê, cấu hình, cảnh báo."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today


class TestUserDocWms(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # D5-01
    def test_quick_putaway_blocked_for_ward(self):
        from supplycore.m4_wms.api.quick_stock import quick_putaway, quick_picking
        frappe.set_user("test.ward@sc.local")
        with self.assertRaises(frappe.PermissionError):
            quick_putaway("X", 1, "Cái", "X", "X")
        with self.assertRaises(frappe.PermissionError):
            quick_picking("X", 1, "Cái", "X", "X")

    # D4-01
    def test_recall_cancel_keeps_block_when_other_active(self):
        from supplycore.m10_traceability.doctype.sc_recall_notice.sc_recall_notice import other_active_recall
        r = frappe.db.get_value("SC Recall Notice", {"docstatus": 1, "status": ["!=", "Cancelled"]}, ["name", "batch_no"], as_dict=True)
        if not r:
            self.skipTest("no recall")
        self.assertEqual(other_active_recall(r.batch_no, "X-NOT"), frappe.db.get_value(
            "SC Recall Notice", {"batch_no": r.batch_no, "docstatus": 1, "status": ["!=", "Cancelled"]}, "name"))
        self.assertIsNone(other_active_recall(None))

    # D4-08
    def test_sign_minutes_rejects_free_text_reason(self):
        from supplycore.utils.stock_count import sign_minutes, TO_SIGN
        c = frappe._dict(status=TO_SIGN, council=None, sheets=[])
        with self.assertRaises(frappe.ValidationError):
            sign_minutes(c, reason="gõ tay bất kỳ")

    # D5-06
    def test_manager_cannot_edit_admin_scope(self):
        from supplycore.api.users import save_scope
        frappe.set_user("test.manager@sc.local")
        with self.assertRaises(frappe.PermissionError):
            save_scope("Administrator", {"all_warehouses": 1})

    # D5-07
    def test_settings_cross_checks(self):
        s = frappe.get_doc("SupplyCore Settings")
        for f, v in (("expiry_alert_days_critical", 120), ("abc_threshold_a", 120), ("min_inspection_members", 0),
                     ("audit_log_retention_days", 1), ("po_approval_threshold", -1)):
            d = frappe.get_doc("SupplyCore Settings")
            d.set(f, v)
            with self.assertRaises(frappe.ValidationError, msg=f):
                d._validate_ranges()
                d._validate_cross()
        s._validate_ranges()
        s._validate_cross()  # cấu hình hiện tại hợp lệ

    # D5-08
    def test_alert_rule_values(self):
        rule = frappe.new_doc("SC Alert Rule")
        for f, v in (("extra_emails", "khong-phai-email"), ("threshold_value", -5), ("recipient_roles", "Vai Không Có"),
                     ("sms_phones", "abc")):
            rule.extra_emails = rule.recipient_roles = rule.sms_phones = None
            rule.threshold_value = 0
            rule.set(f, v)
            with self.assertRaises(frappe.ValidationError, msg=f):
                rule._validate_values()

    # D5-09
    def test_alert_snooze_dismiss_assign(self):
        name = frappe.db.get_value("SC Alert", {"resolved": 0}, "name")
        if not name:
            self.skipTest("no open alert")
        a = frappe.get_doc("SC Alert", name)
        with self.assertRaises(frappe.ValidationError):
            a.snooze_alert(99999, "x")
        with self.assertRaises(frappe.ValidationError):
            a.snooze_alert(4, "")
        with self.assertRaises(frappe.ValidationError):
            a.mark_resolved("Dismissed", "")
        dis = frappe.db.get_value("User", {"enabled": 0, "name": ["not in", ["Guest"]]}, "name")
        if dis:
            with self.assertRaises(frappe.ValidationError):
                a.assign_alert(dis)
        a.db_set("resolved", 1)
        with self.assertRaises(frappe.ValidationError):
            a._ensure_open()

    # D5-10 / D5-11
    def test_item_thresholds_bhyt_registration(self):
        it = frappe.get_doc("SC Item", frappe.db.get_value("SC Item", {}, "name"))
        it.max_stock, it.safety_stock, it.reorder_level = 0, 50, 20
        with self.assertRaises(frappe.ValidationError):
            it._validate_thresholds()
        it = frappe.get_doc("SC Item", it.name)
        it.bhyt_payment_rate = 150
        with self.assertRaises(frappe.ValidationError):
            it.validate()
        it = frappe.get_doc("SC Item", it.name)
        it.registration_expiry, it.registration_status = "2025-01-01", "Còn hiệu lực"
        with self.assertRaises(frappe.ValidationError):
            it.validate()

    # D5-14
    def test_no_bin_in_transit_warehouse(self):
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "sc_warehouse_role": "Đang chuyển"}, "name")
        if not wh:
            self.skipTest("no transit wh")
        b = frappe.new_doc("Bin Location")
        b.warehouse, b.bin_code = wh, "T-UX-D514"
        with self.assertRaises(frappe.ValidationError):
            b.validate()

    # D5-05
    def test_bin_capacity(self):
        from supplycore.m4_wms.api.bin_helpers import check_bin_capacity
        b = frappe.db.get_value("Bin Location", {"capacity_qty": [">", 0], "capacity_uom": ["is", "not set"]},
                                ["name", "capacity_qty", "current_qty"], as_dict=True)
        item = frappe.db.get_value("SC Item", {}, "name")
        if not b or not item:
            self.skipTest("no bin")
        doc = frappe._dict(entry_type="Material Receipt",
                           items=[frappe._dict(item=item, target_bin=b.name, qty=b.capacity_qty + 1, stock_qty=b.capacity_qty + 1)])
        with self.assertRaises(frappe.ValidationError):
            check_bin_capacity(doc)

    # D4-10
    def test_update_recovery_validates(self):
        name = frappe.db.get_value("SC Recall Notice", {"docstatus": 1}, "name")
        if not name:
            self.skipTest("no recall")
        rn = frappe.get_doc("SC Recall Notice", name)
        if not rn.affected_items:
            self.skipTest("no rows")
        row = rn.affected_items[0]
        with self.assertRaises(frappe.ValidationError):
            rn.update_recovery(row.name, recovered_qty=-1)
        with self.assertRaises(frappe.ValidationError):
            rn.update_recovery(row.name, recovered_qty=row.qty_dispensed + 1)
        if row.qty_dispensed:
            row.destruction_witnessed_by = row.destruction_reason = None  # dữ liệu tester có thể đã ghi sẵn (site local)
            with self.assertRaises(frappe.ValidationError):
                rn.update_recovery(row.name, destroyed_qty=row.qty_dispensed)  # thiếu lý do / người chứng kiến

    # D6-04
    def test_quick_stock_balance_scoped(self):
        from supplycore.m4_wms.api.quick_stock import get_stock_balance
        from supplycore.utils.scope import allowed_warehouses
        frappe.set_user("test.ward@sc.local")
        whs = allowed_warehouses()
        rows = get_stock_balance(limit=200)
        if whs is not None:
            self.assertTrue(all(r["warehouse"] in whs for r in rows))
