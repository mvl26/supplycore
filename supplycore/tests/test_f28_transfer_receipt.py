"""F28 — Xác nhận nhận hàng khi chuyển kho. bench --site <site> run-tests --module supplycore.tests.test_f28_transfer_receipt"""

import frappe

from supplycore.tests._pr_source import last_pr_source
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_to_date, now_datetime, today

from supplycore.utils import transfer_receipt as trr
from supplycore.utils import batch_status as bs
from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE


class TestF28TransferReceipt(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        # F37-BR01: hóa chất cần SDS mới nhập kho được — gán SDS tạm cho fixture (rollback ở tearDown)
        frappe.db.sql("UPDATE `tabSC Item` SET sc_sds_file = IFNULL(sc_sds_file, '/private/files/_t_sds.pdf'), sc_sds_version_date = CURDATE() WHERE sc_is_chemical = 1")
        for k, v in {"receiving_mode": "Nhập kho Chờ kiểm nhập", "enforce_receipt_docs": 0, "require_supplier_docs": 0}.items():
            frappe.db.set_single_value("SupplyCore Settings", k, v)
        frappe.cache.delete_value("supplycore:settings")
        self.store = frappe.db.get_value("SC Warehouse", {"disabled": 0, "sc_warehouse_role": "Bình thường", "warehouse_type": "Sub", "is_group": 0})
        self.dept = frappe.db.get_value("SC Warehouse", {"disabled": 0, "warehouse_type": "Department", "is_group": 0, "sc_is_ward_cabinet": 0})
        src = last_pr_source()
        pr = frappe.copy_doc(src)
        pr.posting_date, pr.to_warehouse, pr.qc_required, pr.docstatus = today(), self.store, 0, 0
        pr.items = pr.items[:1]
        r = pr.items[0]
        r.qty, r.batch_no, r.target_bin, r.warehouse, r.conversion_factor = 50, None, None, self.store, 1
        r.uom = frappe.db.get_value("SC Item", r.item, "uom")
        r.supplier_batch_no = "LF28-" + frappe.generate_hash(length=5)
        r.expiry_date = add_days(today(), 600)
        pr.receipt_docs = []
        pr.insert()
        pr.submit()
        pr.reload()
        self.item, self.batch, self.uom = r.item, pr.items[0].batch_no, r.uom
        frappe.db.set_value("SC Batch", self.batch, "qc_status", "Accepted")
        bs.refresh(self.batch)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _send(self, qty=50):
        tr = frappe.get_doc({"doctype": "SC Transfer Request", "request_date": today(), "required_by": add_days(today(), 2), "transfer_type": "Routine",
                             "from_warehouse": self.store, "to_warehouse": self.dept,
                             "items": [{"item": self.item, "uom": self.uom, "requested_qty": qty, "approved_qty": qty,
                                        "batch": self.batch}]}).insert()
        self.assertEqual(tr.sc_transfer_mode, trr.TWO)
        tr.submit()
        se = frappe.get_doc("SC Stock Entry", tr.make_stock_entry())
        se.submit()
        tr.reload()
        return tr, se

    def test_ac01_goes_to_in_transit(self):
        tr, se = self._send()
        transit = bs.temp_warehouse(self.store, bs.IN_TRANSIT)
        self.assertEqual(se.to_warehouse, transit)
        self.assertEqual(SLE.get_qty(self.item, self.store, self.batch), 0)
        self.assertEqual(SLE.get_qty(self.item, transit, self.batch), 50)
        self.assertEqual(SLE.get_qty(self.item, self.dept, self.batch), 0)
        self.assertEqual(tr.sc_receive_status, trr.WAITING)
        self.assertIn(tr.name, [r.name for r in trr.waiting_list()])

    def test_ac02_received_with_damage(self):
        tr, se = self._send()
        rc = frappe.get_doc("SC Transfer Receipt", trr.make_receipt(tr.name))
        rc.items[0].qty_received, rc.items[0].qty_damaged = 48, 2
        rc.save()
        rc.submit()
        transit = bs.temp_warehouse(self.store, bs.IN_TRANSIT)
        q = bs.temp_warehouse(self.dept, bs.QUARANTINE)
        self.assertEqual(SLE.get_qty(self.item, self.dept, self.batch), 48)
        self.assertEqual(SLE.get_qty(self.item, q, self.batch), 2)
        self.assertEqual(SLE.get_qty(self.item, transit, self.batch), 0)
        self.assertEqual(frappe.db.get_value("SC Transfer Request", tr.name, "sc_receive_status"), trr.DIFF)

    def test_e1_shortage_stays_then_returned(self):
        tr, se = self._send()
        rc = frappe.get_doc("SC Transfer Receipt", trr.make_receipt(tr.name))
        rc.items[0].qty_received = 45
        rc.save()
        rc.submit()
        transit = bs.temp_warehouse(self.store, bs.IN_TRANSIT)
        self.assertEqual(SLE.get_qty(self.item, transit, self.batch), 5)
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "transfer_discrepancy", "reference_name": rc.name}))
        rc.resolve_shortage("Trả về kho xuất")
        self.assertEqual(SLE.get_qty(self.item, self.store, self.batch), 5)
        self.assertEqual(SLE.get_qty(self.item, transit, self.batch), 0)

    def test_br01_over_sent(self):
        tr, se = self._send()
        rc = frappe.get_doc("SC Transfer Receipt", trr.make_receipt(tr.name))
        rc.items[0].qty_received, rc.items[0].qty_damaged = 49, 2
        with self.assertRaises(frappe.ValidationError):
            rc.save()

    def test_ac03_alert_after_24h(self):
        tr, se = self._send()
        frappe.db.set_value("SC Stock Entry", se.name, "modified", add_to_date(now_datetime(), hours=-25), update_modified=False)
        trr.hourly_check()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "transfer_unconfirmed", "reference_name": tr.name}))

    def test_e5_same_store_one_step(self):
        self.assertEqual(trr.default_mode(self.store, bs.temp_warehouse(self.store, bs.QUARANTINE)), trr.ONE)
