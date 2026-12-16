"""UX-P03: chứng từ đã trình duyệt — người duyệt không sửa / xóa hộ; người lập vẫn sửa (trình lại từ bậc 1)."""
import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.tests import test_f28_transfer_receipt as f28
from supplycore.utils import approval

OWNER = "thukho.trungtam@bv.local"
REVIEWER = "truongphong.vattu@bv.local"


class TestUxP03PendingLock(FrappeTestCase):
    def setUp(self):
        if not (frappe.db.exists("User", OWNER) and frappe.db.exists("User", REVIEWER)):
            self.skipTest("thiếu tài khoản demo")
        f28.TestF28TransferReceipt.setUp(self)
        tr = frappe.get_doc({"doctype": "SC Transfer Request", "request_date": today(), "required_by": add_days(today(), 2),
                             "transfer_type": "Routine", "from_warehouse": self.store, "to_warehouse": self.dept,
                             "items": [{"item": self.item, "uom": self.uom, "requested_qty": 5, "batch": self.batch}]})
        frappe.set_user(OWNER)
        tr.insert(ignore_permissions=True)
        approval.start(tr)
        frappe.set_user("Administrator")
        self.tr = tr.name

    def tearDown(self):
        frappe.local.request = None
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_reviewer_cannot_edit_or_delete(self):
        frappe.local.request = object()
        frappe.set_user(REVIEWER)
        d = frappe.get_doc("SC Transfer Request", self.tr)
        self.assertEqual(d.approval_status, "Chờ duyệt")
        d.remarks = "người duyệt sửa hộ"
        with self.assertRaises(frappe.PermissionError):
            d.save(ignore_permissions=True)
        with self.assertRaises(frappe.PermissionError):
            frappe.delete_doc("SC Transfer Request", self.tr, ignore_permissions=True)

    def test_owner_can_still_edit(self):
        frappe.local.request = object()
        frappe.set_user(OWNER)
        d = frappe.get_doc("SC Transfer Request", self.tr)
        d.remarks = "người lập bổ sung"
        d.save(ignore_permissions=True)
