"""F23 — Trạng thái lô, kho tạm. bench --site <site> run-tests --module supplycore.tests.test_f23_batch_status"""

import frappe

from supplycore.tests._pr_source import last_pr_source
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.utils import batch_status as bs
from supplycore.api.fefo import get_suggested_batches
from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE


class TestF23BatchStatus(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        # F37-BR01: hóa chất cần SDS mới nhập kho được — gán SDS tạm cho fixture (rollback ở tearDown)
        frappe.db.sql("UPDATE `tabSC Item` SET sc_sds_file = IFNULL(sc_sds_file, '/private/files/_t_sds.pdf'), sc_sds_version_date = CURDATE() WHERE sc_is_chemical = 1")
        frappe.db.set_single_value("SupplyCore Settings", "receiving_mode", "Nhập kho Chờ kiểm nhập")
        frappe.db.set_single_value("SupplyCore Settings", "require_supplier_docs", 0)
        frappe.cache.delete_value("supplycore:settings")
        self.store = frappe.db.get_value("SC Warehouse", {"disabled": 0, "sc_warehouse_role": "Bình thường", "warehouse_type": "Sub", "is_group": 0})

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _pr(self, qty=100):
        src = last_pr_source()
        pr = frappe.copy_doc(src)
        pr.posting_date, pr.to_warehouse, pr.qc_required, pr.docstatus = today(), self.store, 1, 0
        pr.items = pr.items[:1]
        r = pr.items[0]
        r.qty, r.batch_no, r.target_bin, r.warehouse = qty, None, None, self.store
        r.supplier_batch_no = "L1-" + frappe.generate_hash(length=5)
        r.expiry_date = add_days(today(), 700)
        pr.insert()
        pr.submit()
        pr.reload()
        return pr, pr.items[0].batch_no, r.item

    def test_ac04_new_store_gets_children(self):
        w = frappe.get_doc({"doctype": "SC Warehouse", "warehouse_name": "_T Kho F23", "warehouse_type": "Sub",
                            "parent_warehouse": frappe.db.get_value("SC Warehouse", self.store, "parent_warehouse")}).insert()
        roles = sorted(frappe.get_all("SC Warehouse", filters={"sc_parent_store": w.name}, pluck="sc_warehouse_role"))
        self.assertEqual(roles, sorted(bs.TEMP_ROLES))
        self.assertFalse(frappe.db.get_value("SC Warehouse", f"_T Kho F23 - {bs.PENDING}", "sc_is_usable"))

    def test_ac01_ac02_pending_then_released(self):
        pr, batch, item = self._pr(100)
        pending = bs.temp_warehouse(self.store, bs.PENDING)
        self.assertEqual(SLE.get_qty(item, pending, batch), 100)
        self.assertEqual(SLE.get_qty(item, self.store, batch), 0)
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "sc_batch_status"), bs.PENDING)
        frappe.db.set_value("SC Batch", batch, "qc_status", "Accepted")
        se = bs.release_after_inspection(batch, True, "Biên bản đạt")
        self.assertTrue(se)
        self.assertEqual(SLE.get_qty(item, self.store, batch), 100)
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "sc_batch_status"), bs.AVAILABLE)

    def test_rejected_goes_to_quarantine(self):
        pr, batch, item = self._pr(10)
        bs.release_after_inspection(batch, False, "Không đạt")
        self.assertEqual(SLE.get_qty(item, bs.temp_warehouse(self.store, bs.QUARANTINE), batch), 10)
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "sc_batch_status"), bs.QUARANTINE)

    def test_br01_no_issue_from_temp(self):
        pr, batch, item = self._pr(10)
        pending = bs.temp_warehouse(self.store, bs.PENDING)
        se = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Issue", "posting_date": today(),
                             "from_warehouse": pending, "items": [{"item": item, "qty": 1, "batch": batch,
                                                                   "uom": frappe.db.get_value("SC Item", item, "uom")}]})
        with self.assertRaises(frappe.ValidationError):
            se.insert()

    def test_ac03_quarantined_not_in_fefo_and_change_doc(self):
        pr, batch, item = self._pr(20)
        frappe.db.set_value("SC Batch", batch, "qc_status", "Accepted")
        bs.release_after_inspection(batch, True)
        self.assertIn(batch, [b.get("batch_no") or b.get("batch") for b in get_suggested_batches(item, self.store).get("batches", [])])
        ch = frappe.get_doc({"doctype": "SC Batch Status Change", "batch": batch, "to_status": bs.LOCKED,
                             "warehouse": self.store, "reason": "Nghi ngờ nhiễm bẩn"}).insert()
        self.assertEqual(ch.from_status, bs.AVAILABLE)
        ch.submit()
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "blocked"), 1)
        self.assertEqual(SLE.get_available_qty(item, self.store, batch), 0)
        self.assertNotIn(batch, [b.get("batch_no") or b.get("batch") for b in get_suggested_batches(item, self.store).get("batches", [])])
        back = frappe.get_doc({"doctype": "SC Batch Status Change", "batch": batch, "to_status": bs.AVAILABLE,
                               "warehouse": self.store, "reason": "Đã kiểm tra lại"}).insert()
        back.submit()
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "blocked"), 0)

    def test_quarantine_moves_stock(self):
        pr, batch, item = self._pr(20)
        frappe.db.set_value("SC Batch", batch, "qc_status", "Accepted")
        bs.release_after_inspection(batch, True)
        ch = frappe.get_doc({"doctype": "SC Batch Status Change", "batch": batch, "to_status": bs.QUARANTINE,
                             "warehouse": self.store, "qty": 5, "reason": "Bao bì rách"}).insert()
        ch.submit()
        self.assertEqual(SLE.get_qty(item, bs.temp_warehouse(self.store, bs.QUARANTINE), batch), 5)
        self.assertEqual(SLE.get_qty(item, self.store, batch), 15)
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "sc_batch_status"), bs.QUARANTINE)  # xấu nhất (E1)

    def test_invalid_transition(self):
        pr, batch, item = self._pr(5)
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({"doctype": "SC Batch Status Change", "batch": batch, "to_status": bs.TO_DESTROY,
                            "warehouse": bs.temp_warehouse(self.store, bs.PENDING), "reason": "x"}).insert()

    def test_ac05_manual_edit_blocked(self):
        b = frappe.get_doc("SC Batch", frappe.db.get_value("SC Batch", {"sc_batch_status": bs.AVAILABLE}))
        b.sc_batch_status = bs.LOCKED
        with self.assertRaises(frappe.ValidationError):
            b.save()

    def test_br04_expired_locked(self):
        pr, batch, item = self._pr(5)
        frappe.db.set_value("SC Batch", batch, "expiry_date", add_days(today(), -1))
        bs.daily_check()
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "sc_batch_status"), bs.LOCKED)
