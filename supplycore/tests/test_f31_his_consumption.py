"""F31 — Tiêu hao theo lượt khám từ HIS. bench --site <site> run-tests --module supplycore.tests.test_f31_his_consumption"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, now_datetime

from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE
from supplycore.utils import his_consumption as hc

TOKEN = "t0ken-f31-test"


class TestF31HisConsumption(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.src = frappe.get_doc({"doctype": "SC Integration Source", "source_code": "_T-HIS", "source_name": "HIS thử",
                                   "enabled": 1, "api_token": TOKEN}).insert().name
        row = frappe.db.sql("""SELECT s.item, s.warehouse, s.batch, SUM(s.qty_change) q FROM `tabSC Stock Ledger Entry` s
            JOIN `tabSC Batch` b ON b.name = s.batch AND IFNULL(b.blocked, 0) = 0 AND IFNULL(b.disabled, 0) = 0
                AND IFNULL(b.sc_batch_status, '') IN ('', 'Khả dụng')
                AND (b.qc_status IS NULL OR b.qc_status IN ('', 'Accepted', 'Conditional'))
                AND (b.expiry_date IS NULL OR b.expiry_date >= CURDATE())
            WHERE s.is_cancelled = 0 AND s.batch IS NOT NULL GROUP BY s.item, s.warehouse, s.batch HAVING q >= 5
            ORDER BY q DESC LIMIT 1""", as_dict=True)
        if not row:
            self.skipTest("không có lô tồn")
        self.r = row[0]
        self.avail = SLE.get_available_qty(self.r.item, self.r.warehouse, self.r.batch)
        if self.avail < 2:
            self.skipTest("tồn khả dụng thấp")
        # UX-V31-D17-06: HIS chỉ trừ kho đã ánh xạ
        if not frappe.db.exists("SC HIS Warehouse Map", {"his_warehouse_name": self.r.warehouse, "disabled": 0}):
            frappe.get_doc({"doctype": "SC HIS Warehouse Map", "his_warehouse_name": self.r.warehouse,
                            "warehouse": self.r.warehouse}).insert(ignore_permissions=True)
        frappe.local.response = frappe._dict()

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _rec(self, rid, qty=1, **kw):
        return dict({"his_record_id": rid, "encounter_id": f"LK-{rid}", "warehouse_code": self.r.warehouse, "item_code": self.r.item,
                     "batch_no": self.r.batch, "qty": qty, "consumed_on": str(now_datetime())}, **kw)

    def _send(self, recs):
        return hc.consumption(records=recs, source=self.src, token=TOKEN)

    def _avail(self):
        return SLE.get_available_qty(self.r.item, self.r.warehouse, self.r.batch)

    def test_ac01_idempotent(self):
        a = self._send([self._rec("R1")])
        b = self._send([self._rec("R1")])
        self.assertEqual(a["results"][0]["status"], hc.DONE)
        self.assertTrue(b["results"][0]["duplicate"])
        self.assertAlmostEqual(self._avail(), self.avail - 1)
        self.assertEqual(frappe.db.count("SC Consumption Record", {"his_source": self.src}), 1)

    def test_ac02_pii_rejected(self):
        out = self._send([self._rec("R2", patient_name="Nguyễn Văn A")])
        self.assertEqual(frappe.local.response.http_status_code, 422)
        self.assertFalse(out["ok"])
        self.assertFalse(frappe.db.exists("SC Consumption Record", {"his_source": self.src}))
        self.assertAlmostEqual(self._avail(), self.avail)
        nested = self._send([self._rec("R3", extra={"Ngay_Sinh": "1980-01-01"})])
        self.assertFalse(nested["ok"])

    def test_ac03_batch_trace_encounters_only(self):
        from supplycore.m10_traceability.api.trace import get_batch_trace
        self._send([self._rec("R4")])
        t = get_batch_trace(self.r.batch)
        self.assertIn("LK-R4", [e["encounter_id"] for e in t["encounters"]])
        self.assertNotIn("patient_name", frappe.as_json(t))

    def test_e1_mapping_error_then_retry(self):
        out = self._send([self._rec("R5", item_code="_T-HIS-CODE-X")])
        name = out["results"][0]["name"]
        self.assertEqual(out["results"][0]["status"], hc.MAP_ERR)
        frappe.db.set_value("SC Item", self.r.item, "his_code", "_T-HIS-CODE-X")
        d = frappe.get_doc("SC Consumption Record", name)
        d.item = None
        self.assertEqual(d.retry(), hc.DONE)
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "his_mapping_error", "reference_name": self.src}))

    def test_e2_shortage(self):
        out = self._send([self._rec("R6", qty=self.avail + 1000)])
        self.assertEqual(out["results"][0]["status"], hc.SHORT)
        self.assertAlmostEqual(self._avail(), self.avail)

    def test_e4_cancel(self):
        self._send([self._rec("R7", qty=2)])
        self.assertAlmostEqual(self._avail(), self.avail - 2)
        out = hc.consumption_cancel(records=[{"his_record_id": "R7"}], source=self.src, token=TOKEN)
        self.assertEqual(out["results"][0]["status"], hc.CANCELLED)
        self.assertAlmostEqual(self._avail(), self.avail)

    def test_bad_token(self):
        with self.assertRaises(frappe.AuthenticationError):
            hc.consumption(records=[self._rec("R8")], source=self.src, token="sai")

    def test_import_csv(self):
        csv_text = "his_record_id,encounter_id,warehouse_code,item_code,batch_no,qty\n" \
                   f"F1,LK-F1,{self.r.warehouse},{self.r.item},{self.r.batch},1\n"
        f = frappe.get_doc({"doctype": "File", "file_name": "_t_his.csv", "is_private": 1, "content": csv_text.encode()}).insert()
        out = hc.import_file(f.file_url, self.src)
        self.assertEqual(out["summary"].get(hc.DONE), 1)

    def test_pii_detector(self):
        self.assertTrue(hc.pii_keys_in([{"So_The_BHYT": "x"}]))
        self.assertTrue(hc.pii_keys_in({"records": [{"CCCD": "1"}]}))
        self.assertFalse(hc.pii_keys_in([{"encounter_id": "1", "item_code": "A", "item_name": "Bơm tiêm"}]))
