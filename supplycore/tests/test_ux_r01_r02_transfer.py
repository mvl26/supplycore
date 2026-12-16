"""UX-R01 (tồn nguồn theo lô-kho, kiểm tra khi lưu) và UX-R02 (yêu cầu chuyển kho duyệt qua F03)."""
import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.api.frontend import warehouse_stock_for_item
from supplycore.tests import test_f28_transfer_receipt as f28
from supplycore.utils import approval

MANAGER = "truongphong.vattu@bv.local"


class TestUxR01R02Transfer(FrappeTestCase):
    setUp = f28.TestF28TransferReceipt.setUp

    def tearDown(self):
        frappe.local.request = None
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _tr(self, qty, to=None):
        return frappe.get_doc({"doctype": "SC Transfer Request", "request_date": today(), "required_by": add_days(today(), 2),
                               "transfer_type": "Routine", "from_warehouse": self.store, "to_warehouse": to or self.dept,
                               "items": [{"item": self.item, "uom": self.uom, "requested_qty": qty, "batch": self.batch}]})

    def _panel_qty(self):
        rows = [r for r in warehouse_stock_for_item(self.store, self.item) if r.batch == self.batch]
        return rows[0].qty if rows else 0

    def test_r01_panel_nets_issues_without_bin(self):
        self.assertEqual(self._panel_qty(), 50)
        tr = self._tr(50).insert()
        tr.submit()  # Administrator qua script → không cần duyệt
        se = frappe.get_doc("SC Stock Entry", tr.make_stock_entry())
        se.submit()
        self.assertEqual(self._panel_qty(), 0)  # trước đây vẫn hiện 50 vì phiếu xuất không ghi kệ

    def test_r01_save_blocks_over_available(self):
        with self.assertRaises(frappe.ValidationError) as cm:
            self._tr(60).insert()
        self.assertIn("còn", str(cm.exception))

    def test_r02_cross_tier_goes_through_f03(self):
        if not frappe.db.exists("User", MANAGER):
            self.skipTest("thiếu tài khoản demo")
        tr = self._tr(5)
        tr.flags.ignore_permissions = True
        frappe.set_user(MANAGER)
        tr.insert(ignore_permissions=True)
        approval.start(tr)
        tr.reload()
        self.assertEqual((tr.approval_status, tr.approval_rule), ("Chờ duyệt", "Yêu cầu chuyển kho"))
        ok, _b, reason = approval.check_can_approve(tr)
        self.assertFalse(ok)
        self.assertIn("tự duyệt", reason)

    def test_r02_admin_ui_cannot_self_approve(self):
        tr = self._tr(5).insert()
        self.assertTrue(tr.requires_manager_approval)
        frappe.local.request = object()  # như đang thao tác qua giao diện
        with self.assertRaises(frappe.ValidationError):
            tr.submit()
        self.assertEqual(frappe.db.get_value("SC Transfer Request", tr.name, "docstatus"), 0)
