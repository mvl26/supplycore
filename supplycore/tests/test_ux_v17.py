"""UX vòng 17 — xếp hàng lên kệ với hóa chất tương kỵ (F37-AC02), vị trí đang chứa, SDS cũ, diễn giải / ngưỡng.
bench --site <site> run-tests --module supplycore.tests.test_ux_v17"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_years, nowdate

from supplycore.api import frontend as fe
from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE
from supplycore.tests import test_f37_chemical as f37


class TestUxV17(FrappeTestCase):
    setUp = f37.TestF37Chemical.setUp
    tearDown = f37.TestF37Chemical.tearDown
    _set = f37.TestF37Chemical._set

    def _incoming(self, item):
        SLE.post(item=item, warehouse=self.wh, qty_change=5, voucher_type="SC Stock Entry", voucher_no="_T-V17", batch=None,
                 valuation_rate=1000)
        return frappe.db.get_value("SC Stock Ledger Entry", {"voucher_no": "_T-V17", "item": item}, "name", order_by="creation desc")

    def test_v17_01_putaway_blocks_incompatible_bin(self):
        sle = self._incoming(f37.FL)  # Dễ cháy; b_ox đang chứa chất ôxy hóa
        row = next(r for r in fe.pending_putaway(warehouse=self.wh, limit=500) if r.sle_name == sle)
        self.assertIn(self.b_ox, row.blocked_bins)
        self.assertNotIn(self.b_free, row.blocked_bins)
        with self.assertRaisesRegex(frappe.ValidationError, "tương kỵ"):
            fe.assign_bin([{"sle_name": sle, "bin_location": self.b_ox}])
        self.assertEqual(fe.assign_bin([{"sle_name": sle, "bin_location": self.b_free}])["updated"], 1)

    def test_v17_02_occupancy_and_placed_view(self):
        sle = self._incoming(f37.FL)
        fe.assign_bin([{"sle_name": sle, "bin_location": self.b_free}])
        b = frappe.db.get_value("Bin Location", self.b_free, ["current_qty", "status"], as_dict=True)
        self.assertEqual(b.current_qty, 5)
        self.assertEqual(b.status, "In Use")
        self.assertTrue(any(r.sle_name == sle and r.bin_location == self.b_free
                            for r in fe.pending_putaway(warehouse=self.wh, limit=500, placed=1)))
        # đổi vị trí → vị trí cũ về trống
        other = frappe.get_all("Bin Location", filters={"warehouse": self.wh, "enabled": 1, "name": ["not in", [self.b_ox, self.b_free]]},
                               pluck="name", limit=1)[0]
        fe.assign_bin([{"sle_name": sle, "bin_location": other}])
        self.assertEqual(frappe.db.get_value("Bin Location", self.b_free, "status"), "Empty")
        # kho không khai vị trí không hiện trong danh sách chờ xếp
        no_bin = [r for r in fe.pending_putaway(limit=500)
                  if not frappe.db.exists("Bin Location", {"warehouse": r.warehouse, "enabled": 1})]
        self.assertEqual(no_bin, [])

    def test_v17_04_sds_outdated_reminder_on_save(self):
        frappe.clear_messages()
        d = frappe.get_doc("SC Item", f37.FL)
        d.sc_sds_version_date = add_years(nowdate(), -6)
        d.save()
        self.assertTrue(any("quá" in str(m) for m in frappe.get_message_log()))
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "sds_outdated", "reference_name": f37.FL, "resolved": 0}))

    def test_v17_05_texts(self):
        from supplycore.utils.env_monitor import _bound
        from supplycore.utils.stock_reports import sr_remark
        self.assertEqual(_bound(None, 75, "%", "RH "), "RH ≤ 75%")
        self.assertEqual(_bound(2, 8, " °C"), "2–8 °C")
        self.assertEqual(_bound(15.5, None, " °C"), "≥ 15,5 °C")
        self.assertEqual(sr_remark("Counting Error"), "Điều chỉnh kiểm kê: Đếm sai")


class TestUxV18(FrappeTestCase):
    def test_v18_01_print_formats_exist(self):
        """PF-18 in được từ phiếu đề nghị mã; PF-24 và PF-15 khổ dọc."""
        from frappe.www.printview import get_html_and_style
        self.assertTrue(frappe.db.exists("Print Format", {"doc_type": "SC Item Request", "disabled": 0}))
        name = frappe.db.get_value("SC Item Request", {})
        if name:
            h = get_html_and_style("SC Item Request", name, "PF-18 Đề nghị bổ sung danh mục")["html"]
            self.assertIn(name, h)
        camp = frappe.db.get_value("SC Stock Count Campaign", {})
        if camp:
            h = get_html_and_style("SC Stock Count Campaign", camp, "PF-24 Xử lý chênh lệch kiểm kê")["html"]
            self.assertNotIn("landscape", h)
