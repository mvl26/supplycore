"""F20 — Chứng từ bắt buộc khi nhận hàng. bench --site <site> run-tests --module supplycore.tests.test_f20_receipt_docs"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.utils import receipt_docs as rd
from supplycore.utils import batch_status as bs
from supplycore.api.fefo import get_suggested_batches

MSDS = "Phiếu an toàn hóa chất (MSDS/SDS)"
COA = "Phiếu kiểm nghiệm / COA"
CO = "Giấy chứng nhận xuất xứ (CO)"
INVOICE = "Hóa đơn GTGT hoặc phiếu giao hàng"


class TestF20ReceiptDocs(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        # F37-BR01: hóa chất cần SDS mới nhập kho được — gán SDS tạm cho fixture (rollback ở tearDown)
        frappe.db.sql("UPDATE `tabSC Item` SET sc_sds_file = IFNULL(sc_sds_file, '/private/files/_t_sds.pdf'), sc_sds_version_date = CURDATE() WHERE sc_is_chemical = 1")
        frappe.db.set_single_value("SupplyCore Settings", "enforce_receipt_docs", 1)
        frappe.db.set_single_value("SupplyCore Settings", "require_supplier_docs", 0)
        frappe.db.set_single_value("SupplyCore Settings", "receiving_mode", "Nhập kho Chờ kiểm nhập")
        frappe.cache.delete_value("supplycore:settings")
        self.src = frappe.get_last_doc("SC Purchase Receipt", filters={"docstatus": 1, "is_return": 0})
        self.item = self.src.items[0].item
        frappe.db.set_value("SC Item", self.item, {"item_type": "Vật tư khác", "country_of_origin": None, "risk_class": None})
        frappe.clear_document_cache("SC Item", self.item)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        frappe.clear_document_cache("SC Item", self.item)

    def _pr(self, qc=0):
        pr = frappe.copy_doc(self.src)
        pr.posting_date, pr.qc_required, pr.docstatus = today(), qc, 0
        pr.items = pr.items[:1]
        r = pr.items[0]
        r.batch_no, r.target_bin = None, None
        r.supplier_batch_no = "LF20-" + frappe.generate_hash(length=5)
        r.expiry_date = add_days(today(), 700)
        pr.receipt_docs = []
        pr.insert()
        return pr

    def _tick(self, pr, doc_type, **kw):
        for r in pr.receipt_docs:
            if r.doc_type == doc_type:
                r.received, r.doc_no = 1, kw.get("doc_no", "X1")

    def test_ac01_chemical_needs_msds(self):
        frappe.db.set_value("SC Item", self.item, "item_type", "Hóa chất khử khuẩn")
        frappe.clear_document_cache("SC Item", self.item)
        pr = self._pr()
        types = [r.doc_type for r in pr.receipt_docs]
        self.assertIn(MSDS, types)
        self.assertIn(COA, types)
        row = next(r for r in pr.receipt_docs if r.doc_type == MSDS)
        self.assertTrue(row.is_blocking)
        self.assertEqual(pr.sc_doc_complete, rd.BLOCKED)
        coa = next(r for r in pr.receipt_docs if r.doc_type == COA)
        self.assertEqual(coa.batch_no, pr.items[0].supplier_batch_no)  # theo lô
        with self.assertRaises(frappe.ValidationError):
            pr.submit()

    def test_br01_keep_ticked_and_regenerate(self):
        pr = self._pr()
        self._tick(pr, INVOICE, doc_no="HD-001")
        pr.save()
        frappe.db.set_value("SC Item", self.item, "item_type", "Hóa chất khử khuẩn")
        frappe.clear_document_cache("SC Item", self.item)
        pr.items[0].qty += 1
        pr.save()
        inv = next(r for r in pr.receipt_docs if r.doc_type == INVOICE)
        self.assertEqual((inv.received, inv.doc_no), (1, "HD-001"))
        self.assertIn(MSDS, [r.doc_type for r in pr.receipt_docs])

    def test_br02_cannot_drop_mandatory_row(self):
        pr = self._pr()
        pr.receipt_docs = []
        pr.save()
        self.assertIn(INVOICE, [r.doc_type for r in pr.receipt_docs])

    def test_ac02_later_allowed_then_alert(self):
        frappe.db.set_value("SC Item", self.item, "country_of_origin", "Germany")
        frappe.clear_document_cache("SC Item", self.item)
        pr = self._pr()
        self._tick(pr, INVOICE)
        pr.save()
        co = next(r for r in pr.receipt_docs if r.doc_type == CO)
        self.assertEqual(str(co.due_date), add_days(today(), 15))
        self.assertEqual(pr.sc_doc_complete, rd.LATER)
        pr.submit()
        self.assertEqual(pr.docstatus, 1)
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "receipt_doc_missing", "reference_name": pr.name}))
        pr.reload()
        co = next(r for r in pr.receipt_docs if r.doc_type == CO)
        self.assertEqual(co.batch_no, pr.items[0].batch_no)  # đổi sang mã lô hệ thống

    def test_ac03_overdue_locks_batch_and_supplement_unlocks(self):
        frappe.db.set_value("SC Item", self.item, "country_of_origin", "Germany")
        frappe.clear_document_cache("SC Item", self.item)
        pr = self._pr()
        self._tick(pr, INVOICE)
        pr.save()
        pr.submit()
        pr.reload()
        batch = pr.items[0].batch_no
        rd.daily_check(today=add_days(today(), 16))
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "sc_batch_status"), bs.LOCKED)
        picks = get_suggested_batches(pr.items[0].item, pr.items[0].warehouse or pr.to_warehouse).get("batches", [])
        self.assertNotIn(batch, [b.get("batch_no") or b.get("batch") for b in picks])
        row = next(r for r in pr.receipt_docs if r.doc_type == CO)
        rd.mark_received(pr.name, row.name, doc_no="CO-9", attachment="/private/files/co.pdf")
        self.assertNotEqual(frappe.db.get_value("SC Batch", batch, "sc_batch_status"), bs.LOCKED)
        self.assertEqual(frappe.db.get_value("SC Purchase Receipt", pr.name, "sc_doc_complete"), rd.LATER)  # còn GPNK, tờ khai

    def test_not_enforced_only_warns(self):
        frappe.db.set_single_value("SupplyCore Settings", "enforce_receipt_docs", 0)
        frappe.cache.delete_value("supplycore:settings")
        pr = self._pr()
        pr.submit()
        self.assertEqual(pr.docstatus, 1)

    def test_missing_report(self):
        frappe.db.set_single_value("SupplyCore Settings", "enforce_receipt_docs", 0)
        frappe.cache.delete_value("supplycore:settings")
        pr = self._pr()
        pr.submit()
        rows = rd.missing_report()
        self.assertIn(pr.name, [r.purchase_receipt for r in rows])
