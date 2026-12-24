"""UX-P01 (F02-BR04, AC03): người chỉ có quyền ở kho nhận thấy yêu cầu chuyển kho và phiếu xác nhận gửi tới kho mình."""
import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.tests import test_f28_transfer_receipt as f28
from supplycore.utils import transfer_receipt as trr

STOREKEEPER = "thukho.trungtam@bv.local"


class TestUxP01ReceiverScope(FrappeTestCase):
    _send = f28.TestF28TransferReceipt._send

    def setUp(self):
        if not frappe.db.exists("User", STOREKEEPER):
            self.skipTest("thiếu tài khoản demo")
        f28.TestF28TransferReceipt.setUp(self)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        frappe.clear_cache(user=STOREKEEPER)

    def _scope_to(self, wh):
        from supplycore.api.users import save_scope
        save_scope(STOREKEEPER, {"all_warehouses": 0, "all_departments": 1, "warehouses": [wh], "departments": []})
        frappe.clear_cache(user=STOREKEEPER)

    def test_receiver_sees_transfer_and_confirms(self):
        tr, se = self._send()  # hai bước: có kho Đang chuyển (sc_in_transit_wh) ngoài phạm vi người nhận
        self._scope_to(self.dept)
        frappe.set_user(STOREKEEPER)
        self.assertTrue(frappe.has_permission("SC Transfer Request", "read", doc=tr.name))
        self.assertIn(tr.name, frappe.get_list("SC Transfer Request", pluck="name", limit=0))
        self.assertIn(tr.name, [r.name for r in trr.waiting_list()])
        rc = trr.make_receipt(tr.name)
        self.assertTrue(frappe.has_permission("SC Transfer Receipt", "read", doc=rc))

    def test_outsider_still_blocked(self):
        tr, se = self._send()
        other = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0, "sc_warehouse_role": "Bình thường",
                                                     "name": ["not in", [self.store, self.dept]]})
        self._scope_to(other)
        frappe.set_user(STOREKEEPER)
        self.assertFalse(frappe.has_permission("SC Transfer Request", "read", doc=tr.name))
