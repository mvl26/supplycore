"""Retest lượt 5 nhóm G2: hủy chồng lệnh thu hồi theo mọi thứ tự, ký biên bản với tồn cũ không lô, đếm mù che kết quả
đếm lại qua REST, che tồn sổ trên đợt theo vai, câu báo lưu / mở đợt, quick_putaway, nhãn tiếng Việt."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, today

from supplycore.utils import stock_count as sc


def _recall_candidate(bs):
    rows = frappe.db.sql("""SELECT sle.batch, sle.item, sle.warehouse, SUM(sle.qty_change) q
        FROM `tabSC Stock Ledger Entry` sle JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        JOIN `tabSC Batch` b ON b.name = sle.batch
        WHERE sle.is_cancelled = 0 AND IFNULL(sle.batch, '') != '' AND IFNULL(b.blocked, 0) = 0
          AND IFNULL(w.sc_warehouse_role, 'Bình thường') IN ('Bình thường', '')
          AND (b.expiry_date IS NULL OR b.expiry_date > CURDATE())
          AND NOT EXISTS (SELECT 1 FROM `tabSC Recall Notice` r WHERE r.batch_no = sle.batch AND r.docstatus = 1)
        GROUP BY sle.batch, sle.item, sle.warehouse HAVING q >= 1 LIMIT 20""", as_dict=True)
    return next((x for x in rows if bs.temp_warehouse(x.warehouse, bs.QUARANTINE)), None)


def _recall(row, tag):
    rn = frappe.new_doc("SC Recall Notice")
    rn.update({"recall_date": today(), "recall_type": "Voluntary", "item": row.item, "batch_no": row.batch,
               "recall_reason": f"UX R5G2 {tag}"})
    rn.insert(ignore_permissions=True)
    rn.submit()
    return rn


class TestUxUserdocR5G2(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # --- R5-G2-01: 2 lệnh chồng — hủy theo cả hai thứ tự đều trả hàng về kho gốc, mở khóa lô ---
    def _overlap(self, first_cancel_a):
        from supplycore.utils import batch_status as bs
        row = _recall_candidate(bs)
        if not row:
            self.skipTest("không có lô / kho Biệt trữ")
        before = {s.warehouse: flt(s.qty) for s in bs.stock_by_wh(row.batch)}
        a = _recall(row, "A")
        b = _recall(row, "B")
        q = bs.temp_warehouse(row.warehouse, bs.QUARANTINE)
        self.assertGreater({s.warehouse: flt(s.qty) for s in bs.stock_by_wh(row.batch)}.get(q, 0), 0)
        order = (a, b) if first_cancel_a else (b, a)
        order[0].reload()
        order[0].cancel()
        self.assertEqual(frappe.db.get_value("SC Batch", row.batch, "blocked"), 1)  # còn lệnh kia
        order[1].reload()
        order[1].cancel()
        after = {s.warehouse: flt(s.qty) for s in bs.stock_by_wh(row.batch)}
        self.assertAlmostEqual(after.get(row.warehouse, 0), before.get(row.warehouse, 0), places=6)
        self.assertAlmostEqual(after.get(q, 0), before.get(q, 0), places=6)
        self.assertEqual(frappe.db.get_value("SC Batch", row.batch, "blocked"), 0)
        self.assertNotIn(frappe.db.get_value("SC Batch", row.batch, "sc_batch_status"), bs.LOCK_STATUSES)

    def test_01a_cancel_a_then_b(self):
        self._overlap(True)

    def test_01b_cancel_b_then_a(self):
        self._overlap(False)

    # --- R5-G2-02: ký biên bản không chặn dòng ghi giảm tồn cũ không lô ---
    def test_02_sign_minutes_uses_legacy_exception(self):
        import inspect
        src = inspect.getsource(sc.sign_minutes)
        self.assertIn("_legacy_loose_writedown", src)
        self.assertTrue(sc._legacy_loose_writedown(frappe._dict(system_qty=10, difference=-3)))
        self.assertFalse(sc._legacy_loose_writedown(frappe._dict(system_qty=10, difference=2)))

    # --- R5-G2-03: đếm mù — REST / frappe.client.get (as_dict) che kết quả đếm lại với người đếm lần 1 ---
    def test_03_as_dict_masks_recount_for_first_counter(self):
        d = frappe.new_doc("SC Inventory Count Sheet")
        d.blind_active = 1
        d.append("items", {"item": "X", "needs_recount": 1, "counted_by_1": "me@x.local"})
        d.append("items", {"item": "Y", "needs_recount": 0, "counted_by_1": "me@x.local",
                           "counted_by_2": "other@x.local", "recount_actual_qty": 7})
        d.append("items", {"item": "Z", "needs_recount": 1, "counted_by_1": "other@x.local"})
        for i, r in enumerate(d.items):
            r.name = f"row{i}"
        with patch("frappe.session", SimpleNamespace(user="me@x.local")), \
                patch("supplycore.utils.stock_count._is_manager", return_value=False):
            out = d.as_dict()
        rows = {r["item"]: r for r in out["items"]}
        self.assertEqual(rows["X"]["needs_recount"], 0)
        self.assertIsNone(rows["Y"]["counted_by_2"])
        self.assertIsNone(rows["Y"]["recount_actual_qty"])
        self.assertEqual(rows["Z"]["needs_recount"], 1)  # dòng người khác đếm — người đếm lại vẫn thấy cờ
        with patch("frappe.session", SimpleNamespace(user="me@x.local")), \
                patch("supplycore.utils.stock_count._is_manager", return_value=True):
            self.assertEqual({r["item"]: r for r in d.as_dict()["items"]}["X"]["needs_recount"], 1)

    # --- R5-G2-05: tồn sổ trên đợt — cùng quy tắc với Tồn kho (KTT / GĐ / kiểm soát nội bộ thấy) ---
    def test_05_campaign_mask_follows_book_roles(self):
        c = frappe.new_doc("SC Stock Count Campaign")
        c.blind_count, c.status = 1, "Đang đếm"
        with patch("supplycore.utils.stock_count.sees_book_during_blind", return_value=True):
            self.assertFalse(c._mask_book())
        with patch("supplycore.utils.stock_count.sees_book_during_blind", return_value=False):
            self.assertTrue(c._mask_book())
        with patch("frappe.get_roles", return_value=["SupplyCore Chief Accountant"]), \
                patch("frappe.session", SimpleNamespace(user="ktt@x.local")):
            self.assertFalse(c._mask_book())
        with patch("frappe.get_roles", return_value=["SupplyCore Storekeeper"]), \
                patch("frappe.session", SimpleNamespace(user="tk@x.local")):
            self.assertTrue(c._mask_book())

    # --- R5-G2-06: câu báo lưu nháp / mở đợt; quick_putaway thiếu tham số; vượt sức chứa ---
    def test_06a_save_vs_open_message(self):
        c = frappe._dict(name="NEW", warehouses=[frappe._dict(warehouse="WH-X")])
        with patch("supplycore.utils.stock_count.open_campaigns_on", return_value=[("DKK-1", "WH-X", "Đang đếm")]), \
                patch("supplycore.utils.stock_count._whs", return_value=["WH-X"]):
            with self.assertRaises(frappe.ValidationError) as cm:
                sc._assert_no_open_campaign(c, action="save")
            self.assertIn("Không lưu được đợt", str(cm.exception))
            self.assertIn("DKK-1", str(cm.exception))
            with self.assertRaises(frappe.ValidationError) as cm:
                sc._assert_no_open_campaign(c)
            self.assertIn("Không mở được đợt", str(cm.exception))

    def test_06b_quick_putaway_missing_params(self):
        from supplycore.m4_wms.api.quick_stock import quick_putaway, quick_picking
        for fn in (quick_putaway, quick_picking):
            with self.assertRaises(frappe.ValidationError) as cm:
                fn(item="X")
            msg = str(cm.exception)
            self.assertIn("Thiếu thông tin", msg)
            self.assertIn("Vị trí kệ", msg)

    def test_06c_bin_capacity_message(self):
        from supplycore.m4_wms.api.bin_helpers import check_bin_capacity
        b = frappe.db.get_value("Bin Location", {}, ["name", "bin_code", "current_qty"], as_dict=True)
        if not b:
            self.skipTest("không có vị trí kệ")
        frappe.db.set_value("Bin Location", b.name, {"capacity_qty": flt(b.current_qty) + 10, "capacity_uom": None})
        item = frappe.db.get_value("SC Item", {"disabled": 0}, "name")
        doc = frappe._dict(entry_type="Material Receipt", items=[frappe._dict(item=item, qty=100.0, target_bin=b.name)])
        with self.assertRaises(frappe.ValidationError) as cm:
            check_bin_capacity(doc)
        msg = str(cm.exception)
        self.assertNotIn("SC-E-BIN-CAPACITY", msg)
        self.assertNotIn("100.0", msg)
        self.assertIn(b.bin_code or b.name, msg)

    # --- R4-G2-07 phần còn lại: bằng chứng phát hiện bất thường tiếng Việt ---
    def test_07_anomaly_evidence_vietnamese(self):
        import inspect
        from supplycore.m10_traceability.api import investigation
        src = inspect.getsource(investigation.detect_anomalies)
        for eng in ("outside 06-22", "(aggregate)", "> threshold", "is_cancelled=1", "SLE âm trong period", "negative SLE"):
            self.assertNotIn(eng, src)
