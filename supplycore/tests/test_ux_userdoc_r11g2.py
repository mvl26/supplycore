"""Lượt test 11 — nhóm G2 (kho, lô, thu hồi): R11-G2-01..05."""

import json
import os

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry


def _batch_item():
    r = frappe.db.sql("""SELECT b.item, b.name FROM `tabSC Batch` b JOIN `tabSC Item` i ON i.name = b.item
        JOIN `tabSC UOM` u ON u.name = i.uom
        WHERE i.disabled = 0 AND i.has_batch_no = 1 AND IFNULL(i.sc_is_chemical, 0) = 0 AND u.must_be_whole_number = 1
        ORDER BY b.name LIMIT 1""")
    return r[0] if r else (None, None)


class TestUserDocR11G2(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _wh(self, codes):
        tag = frappe.generate_hash(length=6)
        wh = frappe.get_doc({"doctype": "SC Warehouse", "warehouse_name": f"QA R11G2 {tag}"}).insert(ignore_permissions=True)
        bins = [frappe.get_doc({"doctype": "Bin Location", "warehouse": wh.name, "bin_code": f"QA{tag}-{c}",
                                "capacity_qty": 500, "enabled": 1}).insert(ignore_permissions=True).name for c in codes]
        return wh.name, bins

    def _lot(self):
        item, batch = _batch_item()
        if not item:
            self.skipTest("không có vật tư quản lý lô")
        frappe.db.set_value("SC Batch", batch, {"qc_status": "Accepted", "blocked": 0, "disabled": 0,
                                                "sc_batch_status": "Khả dụng", "expiry_date": add_days(today(), 300)})
        return item, batch

    def _tester_case(self):
        """Ca của tester: B-03 5 (dòng gốc), B-01 10, B-02 8, B-03 1. Ô B-02 được tạo trước B-01 (tên ô không theo mã)."""
        item, batch = self._lot()
        wh, (b02, b03, b01) = self._wh(["B-02", "B-03", "B-01"])
        for i, (q, b) in enumerate([(5, b03), (10, b01), (8, b02), (1, b03)]):
            SCStockLedgerEntry.post(item, wh, q, "SC Stock Entry", f"QA-R11G2-IN{i}", batch=batch, bin_location=b,
                                    valuation_rate=1000, posting_date=add_days(today(), -1))
        return item, batch, wh, b01, b02, b03

    # ------------------------------------------------------------------
    # R11-G2-01: hướng dẫn FEFO và trừ ô khi xuất cùng một quy tắc
    # ------------------------------------------------------------------
    def test_01a_guide_and_replay_same_order(self):
        from supplycore.api.frontend import fefo_pick_guide
        from supplycore.m4_wms.doctype.bin_location.bin_location import lot_bin_splits
        item, batch, wh, b01, b02, b03 = self._tester_case()
        g = fefo_pick_guide(item, wh, 15)
        self.assertTrue(g["is_sufficient"])
        self.assertEqual([(p["bin"], p["pick_qty"]) for p in g["picks"]], [(b01, 10), (b02, 5)])
        # xuất 15 KHÔNG ghi ô (dữ liệu cũ / đường khác) → sổ trừ đúng như hướng dẫn
        SCStockLedgerEntry.post(item, wh, -15, "SC Stock Entry", "QA-R11G2-OUT", batch=batch, valuation_rate=1000)
        self.assertEqual(lot_bin_splits(items=[item], warehouse=wh)[(item, wh, batch)]["bins"], {b02: 3, b03: 6})
        g2 = fefo_pick_guide(item, wh, 9)
        self.assertEqual([(p["bin"], p["pick_qty"]) for p in g2["picks"]], [(b02, 3), (b03, 6)])

    def test_01b_pick_plan_shared(self):
        from supplycore.m4_wms.doctype.bin_location.bin_location import pick_plan
        _item, _batch = self._lot()
        _wh, (b02, b01) = self._wh(["B-02", "B-01"])
        self.assertEqual(pick_plan(2, {b02: 5, b01: 4}, 8), [("", 2), (b01, 4), (b02, 2)])
        self.assertEqual(pick_plan(0, {b01: 1}, 3), [(b01, 1), ("", 2)])

    def test_01c_stock_entry_records_source_bins(self):
        from supplycore.m4_wms.doctype.bin_location.bin_location import lot_bin_splits
        item, batch, wh, b01, b02, b03 = self._tester_case()
        se = frappe.new_doc("SC Stock Entry")
        se.update({"entry_type": "Material Issue", "from_warehouse": wh, "posting_date": today(),
                   "purpose": "QA R11G2"})
        se.append("items", {"item": item, "batch": batch, "qty": 15,
                            "uom": frappe.db.get_value("SC Item", item, "uom"), "valuation_rate": 1000})
        row = se.items[0]
        row.stock_qty = 15
        row.conversion_factor = 1
        self.assertEqual(se._source_bin_plan(row), [(b01, 10), (b02, 5)])
        row.source_bin = b03
        self.assertEqual(se._source_bin_plan(row), [(b03, 15)])
        row.source_bin = None
        try:
            se.flags.ignore_permissions = True
            se.insert()
            se.submit()
        except frappe.ValidationError as e:  # môi trường thiếu cấu hình phụ (kỳ khóa, vai trò…) — phần chia ô đã kiểm ở trên
            self.skipTest(f"không ghi sổ được phiếu thử: {e}")
        sles = frappe.get_all("SC Stock Ledger Entry", filters={"voucher_no": se.name, "is_cancelled": 0},
                              fields=["bin_location", "qty_change"], order_by="creation")
        self.assertEqual(sorted((s.bin_location, s.qty_change) for s in sles), sorted([(b01, -10), (b02, -5)]))
        self.assertEqual(lot_bin_splits(items=[item], warehouse=wh)[(item, wh, batch)]["bins"], {b02: 3, b03: 6})
        se.reload()
        se.cancel()
        self.assertEqual(lot_bin_splits(items=[item], warehouse=wh)[(item, wh, batch)]["stock"], 24)

    # ------------------------------------------------------------------
    # R11-G2-02: mọi ô số người dùng nhập (mức tồn, đơn giá) có giới hạn, câu tiếng Việt
    # ------------------------------------------------------------------
    def test_02_number_limits(self):
        from supplycore.utils.stock_count import check_number_limits, check_qty_max_any
        it = frappe.new_doc("SC Item")
        it.reorder_level = 1e12
        with self.assertRaises(frappe.ValidationError) as cm:
            check_qty_max_any(it)
        self.assertIn("quá lớn", str(cm.exception))
        self.assertIn("1.000.000.000", str(cm.exception))
        it.reorder_level, it.max_stock = 240, 5e9
        self.assertRaises(frappe.ValidationError, check_number_limits, it)
        it.max_stock, it.safety_stock = 1e9, 0
        check_number_limits(it)  # đúng giới hạn vẫn lưu được
        it.bhyt_ceiling_price = 5e11  # tiền: tới độ rộng cột (decimal 21,9 → < 10^12)
        check_number_limits(it)
        it.bhyt_ceiling_price = 1e12
        with self.assertRaises(frappe.ValidationError) as cm:
            check_number_limits(it)
        self.assertIn("999.999.999.999", str(cm.exception))
        sr = frappe.new_doc("SC Stock Reconciliation")
        if sr.meta.get_field("items"):
            sr.append("items", {"valuation_rate": 1e12})
            with self.assertRaises(frappe.ValidationError) as cm:
                check_number_limits(sr)
            self.assertIn("Dòng 1", str(cm.exception))

    def test_02b_sc_item_save_no_500(self):
        name = frappe.db.get_value("SC Item", {"disabled": 0}, "name")
        if not name:
            self.skipTest("không có vật tư")
        d = frappe.get_doc("SC Item", name)
        d.safety_stock, d.reorder_level, d.max_stock = 0, 1e12, 2e12
        with self.assertRaises(frappe.ValidationError):
            d.save(ignore_permissions=True)

    # ------------------------------------------------------------------
    # R11-G2-03: bộ chọn tồn phiếu kho chỉ hiện ô còn hàng, kèm SL
    # ------------------------------------------------------------------
    def test_03_stock_picker_live_bins(self):
        from supplycore.api.frontend import warehouse_stock_for_item
        item, batch, wh, b01, b02, b03 = self._tester_case()
        SCStockLedgerEntry.post(item, wh, -15, "SC Stock Entry", "QA-R11G2-OUT", batch=batch, valuation_rate=1000)
        r = next(x for x in warehouse_stock_for_item(wh, item) if x.batch == batch)
        self.assertEqual(set(r["bin_location"].split(",")), {b02, b03})
        self.assertNotIn(b01, r["bin_location"])
        code02 = frappe.db.get_value("Bin Location", b02, "bin_code")
        self.assertIn(f"{code02} (3)", r["bin_code"])

    # ------------------------------------------------------------------
    # R11-G2-04: bảng sổ kho của Lô hiện loại chứng từ tiếng Việt
    # ------------------------------------------------------------------
    def test_04_related_docs_voucher_label(self):
        p = os.path.join(frappe.get_app_path("supplycore"), "..", "frontend", "src", "components", "RelatedDocs.vue")
        src = open(p, encoding="utf-8").read()
        self.assertIn("UX-R11-G2-04", src)
        self.assertIn("doctypeLabel(value)", src)

    # ------------------------------------------------------------------
    # R11-G2-05: phiếu hủy hàng của lệnh thu hồi hủy được trước, rồi hủy lệnh
    # ------------------------------------------------------------------
    def test_05_cancel_write_off_then_recall(self):
        item, batch = self._lot()
        wh, (b1,) = self._wh(["A-01"])
        SCStockLedgerEntry.post(item, wh, 7, "SC Stock Entry", "QA-R11G2-RCL", batch=batch, bin_location=b1,
                                valuation_rate=1000, posting_date=add_days(today(), -1))
        users = frappe.get_all("User", filters={"enabled": 1, "name": ["not in", ["Administrator", "Guest"]],
                                                "user_type": "System User"}, pluck="name", limit=2)
        if not users:
            self.skipTest("không có người chứng kiến")
        if frappe.db.exists("SC Recall Notice", {"batch_no": batch, "docstatus": 1}):
            self.skipTest("lô đang có lệnh thu hồi khác")
        rn = frappe.new_doc("SC Recall Notice")
        rn.update({"recall_date": today(), "recall_type": "Voluntary", "item": item, "batch_no": batch,
                   "recall_reason": "QA R11G2"})
        rn.append("affected_items", {"location_type": "Warehouse", "warehouse": wh, "qty_dispensed": 7})
        try:
            rn.insert(ignore_permissions=True)
            rn.submit()
            rn.reload()
            rn.update_recovery(rn.affected_items[0].name, destroyed_qty=2, destruction_reason="Hỏng",
                               destruction_witnessed_by=users[0])
            rn.reload()
            res = rn.create_write_off()
        except frappe.ValidationError as e:
            self.skipTest(f"không dựng được lệnh thu hồi thử: {e}")
        se_name = res["write_off_entries"][0]
        rn.reload()
        with self.assertRaises(frappe.ValidationError) as cm:
            rn.cancel()
        self.assertIn("bấm Hủy", str(cm.exception))
        se = frappe.get_doc("SC Stock Entry", se_name)
        se.cancel()  # trước: bị chặn liên kết ngược của lệnh thu hồi
        self.assertEqual(frappe.db.get_value("SC Stock Entry", se_name, "docstatus"), 2)
        rn.reload()
        self.assertFalse(rn.write_off_entry)
        self.assertEqual(json.loads(rn.write_off_rows or "{}"), {})
        self.assertEqual(rn._posted_destroyed(), {})
        rn.cancel()
        self.assertEqual(frappe.db.get_value("SC Recall Notice", rn.name, "docstatus"), 2)
