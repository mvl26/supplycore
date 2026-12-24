"""UX vòng 8–9 — W-01 kho tạm dùng chung, W-02 trả NCC chờ phiếu trả, W-03 duyệt phiếu đổi trạng thái lô, V8-04 phiếu bù tủ.
bench --site <site> run-tests --module supplycore.tests.test_ux_w"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from supplycore.tests import test_f24_disposal as f24
from supplycore.utils import approval
from supplycore.utils import batch_status as bs
from supplycore.utils import disposal as dp


class TestUxW01SharedTempWarehouse(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.store = frappe.db.get_value("SC Warehouse", {"disabled": 0, "sc_warehouse_role": "Bình thường", "warehouse_type": "Sub", "is_group": 0})
        w = frappe.get_doc({"doctype": "SC Warehouse", "warehouse_name": "_T Cách ly chung " + frappe.generate_hash(length=4),
                            "warehouse_type": "Quarantine", "sc_warehouse_role": bs.QUARANTINE})
        w.flags.ignore_mandatory = True
        w.insert(ignore_permissions=True)
        self.shared = w.name
        self.assertIsNone(bs.main_store(self.shared))
        # một lô có tồn ở kho thường → chuyển sang kho tạm dùng chung
        row = frappe.db.sql("""SELECT sle.batch, sle.warehouse, SUM(sle.qty_change) q FROM `tabSC Stock Ledger Entry` sle
            JOIN `tabSC Warehouse` w ON w.name = sle.warehouse JOIN `tabSC Batch` b ON b.name = sle.batch
            WHERE sle.is_cancelled = 0 AND w.sc_warehouse_role = 'Bình thường' AND IFNULL(b.sc_batch_status, 'Khả dụng') = 'Khả dụng'
              AND IFNULL(b.blocked, 0) = 0
            GROUP BY sle.batch, sle.warehouse HAVING q >= 2 LIMIT 1""", as_dict=True)[0]
        self.batch = row.batch
        bs.transfer(row.batch, row.warehouse, self.shared, 2, "test")

    def tearDown(self):
        frappe.db.rollback()

    def test_status_at_uses_location(self):
        self.assertEqual(bs.status_at(self.batch, self.shared), bs.QUARANTINE)

    def test_change_needs_target_store_and_says_so(self):
        d = frappe.get_doc({"doctype": "SC Batch Status Change", "batch": self.batch, "warehouse": self.shared,
                            "to_status": bs.AVAILABLE, "reason": "test"})
        with self.assertRaises(frappe.ValidationError) as cm:
            d.insert()
        self.assertIn("Kho chính đích", str(cm.exception))
        self.assertNotIn("None", str(cm.exception))
        d.target_store = self.store
        d.insert()
        self.assertEqual(d.from_status, bs.QUARANTINE)
        self.assertEqual(d.target_warehouse, self.store)
        self.assertEqual(flt(d.qty), 2)  # để trống = cả phần lô tại kho

    def test_disposal_from_shared_warehouse_with_chosen_store(self):
        sel = [{"item": frappe.db.get_value("SC Batch", self.batch, "item"), "batch_no": self.batch, "warehouse": self.shared, "qty": 2}]
        with self.assertRaises(frappe.ValidationError) as cm:
            dp.make_request(sel)
        self.assertIn("Kho chính đích", str(cm.exception))
        name = dp.make_request(sel, store=self.store)
        self.assertEqual(frappe.db.get_value("SC Disposal Request", name, "warehouse"), bs.temp_warehouse(self.store, bs.TO_DESTROY))


class TestUxW02ReturnWaitsForReceipt(FrappeTestCase):
    setUp = f24.TestF24Disposal.setUp
    tearDown = f24.TestF24Disposal.tearDown
    _lot = f24.TestF24Disposal._lot
    _request = f24.TestF24Disposal._request

    def test_status_waits_for_return_receipt(self):
        batch = self._lot(qty=4, rate=1000)
        doc = self._request(batch)
        doc.method = dp.RETURN
        doc.save()
        doc.submit()
        doc.reload()
        self.assertEqual(doc.status, dp.WAIT_RETURN)
        pr = frappe.get_doc("SC Purchase Receipt", doc.return_receipt)
        pr.flags.ignore_permissions = True
        dp.on_return_receipt_change(frappe._dict(name=pr.name, is_return=1))  # chưa ghi sổ → vẫn chờ
        self.assertEqual(frappe.db.get_value("SC Disposal Request", doc.name, "status"), dp.WAIT_RETURN)
        frappe.db.set_value("SC Purchase Receipt", pr.name, "docstatus", 1)
        dp.on_return_receipt_change(frappe._dict(name=pr.name, is_return=1))
        self.assertEqual(frappe.db.get_value("SC Disposal Request", doc.name, "status"), dp.RETURNED)

    def test_reuses_existing_return_draft(self):
        batch = self._lot(qty=4, rate=1000)
        doc = self._request(batch)
        supplier = frappe.db.get_value("SC Batch", batch, "supplier")
        old = frappe.get_doc({"doctype": "SC Purchase Receipt", "is_return": 1, "supplier": supplier, "to_warehouse": self.store,
                              "qc_required": 0, "items": [{"item": self.item, "qty": 4, "uom": frappe.db.get_value("SC Item", self.item, "uom"),
                                                           "rate": 1000, "warehouse": self.store, "batch_no": batch}]})
        old.flags.ignore_permissions = True
        old.flags.ignore_mandatory = True
        old.insert()
        doc.method = dp.RETURN
        doc.save()
        doc.submit()
        doc.reload()
        self.assertEqual(doc.return_receipt, old.name)
        old.reload()
        self.assertEqual(old.to_warehouse, doc.warehouse)
        self.assertEqual(len(frappe.get_all("SC Purchase Receipt Item", filters={"batch_no": batch, "docstatus": 0},
                                            fields=["parent"], distinct=True)), 1)


class TestUxW03BatchChangeApproval(FrappeTestCase):
    def test_rules_follow_f23_table(self):
        to_destroy = frappe.get_doc({"doctype": "SC Batch Status Change", "from_status": bs.QUARANTINE, "to_status": bs.TO_DESTROY})
        qc = frappe.get_doc({"doctype": "SC Batch Status Change", "from_status": bs.PENDING, "to_status": bs.AVAILABLE})
        self.assertEqual(approval.find_rule(to_destroy).name, "Đổi trạng thái lô — Trưởng phòng VT")
        self.assertEqual(approval.find_rule(qc).name, "Đổi trạng thái lô — QC")
        self.assertTrue(approval.is_registered("SC Batch Status Change"))
