from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.utils import batch_status as bs


class TestUxB04PendingWarehouse(FrappeTestCase):
    """UX-B04: hàng NCC nhập vào kho khoa (không phải kho chính) vẫn qua kho Chờ kiểm nhập."""

    def tearDown(self):
        frappe.db.rollback()
        frappe.clear_cache(doctype="SC Warehouse")

    def test_department_warehouse_gets_pending_child(self):
        wh = frappe.get_doc({"doctype": "SC Warehouse", "warehouse_name": "UXB04 Kho khoa thử",
                             "warehouse_type": "Department",
                             "department": frappe.db.get_value("SC Department", {}, "name")}).insert(ignore_permissions=True)
        self.assertFalse(frappe.db.exists("SC Warehouse", {"sc_parent_store": wh.name}))
        pr = frappe._dict(to_warehouse=wh.name, qc_required=1, is_return=0)
        with patch.object(bs, "_pending_mode", return_value=True):
            got = bs.receiving_warehouse(pr, frappe._dict(warehouse=wh.name))
        self.assertNotEqual(got, wh.name)
        self.assertEqual(frappe.db.get_value("SC Warehouse", got, ["sc_parent_store", "sc_warehouse_role"]),
                         (wh.name, bs.PENDING))
        self.assertEqual(frappe.db.get_value("SC Warehouse", got, "sc_is_usable"), 0)

    def test_no_qc_goes_straight(self):
        pr = frappe._dict(to_warehouse="Kho Khoa Dược", qc_required=0, is_return=0)
        with patch.object(bs, "_pending_mode", return_value=True):
            self.assertEqual(bs.receiving_warehouse(pr, frappe._dict()), "Kho Khoa Dược")
