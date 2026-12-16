"""UX-R07 (hủy phiếu xuất chuyển báo tiếng Việt), UX-T02 (ô gắn GTIN chỉ cho người có quyền), UX-T06 (đủ vai trò bảng 0.4)."""
import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.tests import test_f28_transfer_receipt as f28
from supplycore.utils import transfer_receipt as trr

TABLE_04_NEW = ("SupplyCore Chief Accountant", "SupplyCore Tender Officer", "SupplyCore Council Member",
                "SupplyCore Chemical Safety", "SupplyCore Integration")


class TestUxR07CancelMessage(FrappeTestCase):
    setUp = f28.TestF28TransferReceipt.setUp
    _send = f28.TestF28TransferReceipt._send

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_cancel_after_receipt_vietnamese(self):
        tr, se = self._send()
        rc = frappe.get_doc("SC Transfer Receipt", trr.make_receipt(tr.name))
        rc.save()
        rc.submit()
        se.reload()
        with self.assertRaises(frappe.ValidationError) as cm:
            se.cancel()
        msg = str(cm.exception)
        self.assertIn("kho nhận đã xác nhận nhận hàng", msg)
        self.assertNotIn("Cannot delete", msg)


class TestUxT02T06(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_unknown_gtin_says_if_user_can_link(self):
        from supplycore.api import scan
        res = scan.parse("(01)08936012345678(17)270200(10)AB123", log=0)
        if not res.get("unknown_gtin"):
            self.skipTest("GTIN thử đã gắn vật tư")
        self.assertTrue(res.can_link)  # Administrator có quyền
        frappe.set_user("thukho.trungtam@bv.local") if frappe.db.exists("User", "thukho.trungtam@bv.local") else self.skipTest("thiếu user")
        self.assertFalse(scan.parse("(01)08936012345678(17)270200(10)AB123", log=0).can_link)

    def test_table_04_roles_present_and_listed(self):
        from supplycore.api.users import ROLE_GUIDE
        for r in TABLE_04_NEW:
            self.assertTrue(frappe.db.exists("Role", r), r)
            self.assertIn(r, ROLE_GUIDE, r)
        self.assertTrue(frappe.db.exists("DocPerm", {"parent": "SC Chemical Incident", "role": "SupplyCore Chemical Safety"}))
