"""Retest lượt 2 nhóm G2 (Đợt 4/5): xếp kệ, audit trail, đếm mù, truy xuất lô cũ, kế hoạch mua sắm, thu hồi, thông điệp ghi sổ lỗi."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

WARD = "test.ward@sc.local"


def _sle_with_bin():
    """Dòng sổ kho nhập (chưa / đã xếp kệ) ở kho có vị trí kệ, kèm một vị trí cùng kho."""
    return frappe.db.sql("""SELECT sle.name, sle.warehouse, sle.qty_change, sle.bin_location, bl.name AS bin
        FROM `tabSC Stock Ledger Entry` sle JOIN `tabBin Location` bl ON bl.warehouse = sle.warehouse AND bl.enabled = 1
        WHERE sle.is_cancelled = 0 AND sle.qty_change > 1 AND IFNULL(sle.bin_location, '') != bl.name
        ORDER BY sle.creation DESC LIMIT 1""", as_dict=True)


class TestUserDocR2G2(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # R2-G2-01
    def test_assign_bin_role_blocked(self):
        from supplycore.api.frontend import assign_bin
        if not frappe.db.exists("User", WARD):
            self.skipTest("thiếu test.ward")
        r = _sle_with_bin()
        if not r:
            self.skipTest("không có dòng sổ kho + vị trí kệ")
        frappe.set_user(WARD)
        with self.assertRaises(frappe.PermissionError):
            assign_bin([{"sle_name": r[0].name, "bin_location": r[0].bin}])

    def test_assign_bin_capacity(self):
        from supplycore.api.frontend import assign_bin
        r = _sle_with_bin()
        if not r:
            self.skipTest("không có dòng sổ kho + vị trí kệ")
        r = r[0]
        from supplycore.m4_wms.doctype.bin_location.bin_location import bin_qty
        cur = bin_qty(r.bin)  # UX-R7-G2-01: SL thực đang ở ô (đã trừ phần xuất), không dùng current_qty lưu cũ
        frappe.db.set_value("Bin Location", r.bin, {"capacity_qty": cur + flt(r.qty_change) / 2, "capacity_uom": None})
        with self.assertRaises(frappe.ValidationError) as cm:
            assign_bin([{"sle_name": r.name, "bin_location": r.bin}])
        self.assertIn("sức chứa", str(cm.exception))  # UX-R5-G2-06: mã kỹ thuật chuyển lên tiêu đề

    # R2-G2-02
    def test_audit_trail_limit_none(self):
        from supplycore.m10_traceability.api.investigation import get_audit_trail
        item = frappe.db.get_value("SC Stock Ledger Entry", {"is_cancelled": 0}, "item")
        self.assertIsInstance(get_audit_trail(item=item, limit=None), list)

    # D4-17 / R2-G2-05
    def test_old_trace_blocks_ward(self):
        from supplycore.api.trace import get_batch_trace
        b = frappe.db.get_value("SC Batch", {}, "name")
        if not (b and frappe.db.exists("User", WARD)):
            self.skipTest("thiếu dữ liệu")
        frappe.set_user(WARD)
        with self.assertRaises(frappe.PermissionError):
            get_batch_trace(b)

    # D4-12 / R2-G2-04
    def test_blind_hides_qty(self):
        from supplycore.api.fefo import get_suggested_batches
        from supplycore.api.frontend import warehouse_stock_for_item
        from supplycore.utils.stock_count import sle_query
        row = frappe.db.sql("""SELECT item, warehouse FROM `tabSC Stock Ledger Entry` WHERE is_cancelled = 0
            AND IFNULL(batch, '') != '' GROUP BY item, warehouse HAVING SUM(qty_change) > 0 LIMIT 1""", as_dict=True)
        if not row:
            self.skipTest("không có tồn theo lô")
        item, wh = row[0].item, row[0].warehouse
        with patch("supplycore.utils.stock_count.blind_warehouses_for", return_value=[wh]):
            rows = warehouse_stock_for_item(wh, item)
            self.assertEqual(rows, [])  # UX-R9-G2-03: kho đang đếm mù → không trả dòng nào (trước: dòng lô, SL ẩn)
            f = get_suggested_batches(item, wh, 0)
            self.assertIsNone(f["total_available"])
            self.assertTrue(all(b["available_qty"] is None for b in f["batches"]))
            self.assertIn(wh, sle_query("x@sc.local"))

    # RT-G2-04a
    def test_post_error_vietnamese(self):
        from supplycore.utils.approval import _vi_post_error
        m = _vi_post_error('Row #1: Nguyên nhân chênh lệch cannot be "Hao hụt". It should be one of "", "Hư hỏng"')
        self.assertTrue(m.startswith("Dòng 1: Nguyên nhân chênh lệch không nhận"))
        self.assertIn("Thiếu trường bắt buộc", _vi_post_error("[SC Stock Entry, SC-SE-1]: posting_date"))
        self.assertEqual(_vi_post_error("Lỗi riêng"), "Lỗi riêng")

    # R2-G2-07
    def test_recall_notify_message(self):
        rn = frappe.db.get_value("SC Recall Notice", {"docstatus": 1}, "name")
        if not rn:
            self.skipTest("không có lệnh thu hồi đã ban hành")
        out = frappe.get_doc("SC Recall Notice", rn).notify_departments()
        self.assertTrue(out.get("message"))
        self.assertNotIn("Kho Kho", out["message"])

    def test_quick_stock_scope_label(self):
        from supplycore.m4_wms.api import quick_stock
        with patch("supplycore.utils.scope.allowed_warehouses", return_value=["X"]):
            with self.assertRaises(frappe.PermissionError) as cm:
                quick_stock._guard("Kho Trung chuyển")
        self.assertNotIn("Kho Kho", str(cm.exception))
