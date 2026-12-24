"""Lượt test 8 — nhóm G2 (kho, kiểm kê, lô, thu hồi): R8-G2-01..07, R7-G2-03 phần còn."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, add_days, today

from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry

INTEG = "test.integration@sc.local"
WAREHOUSE = "test.warehouse@sc.local"
KEEPER = "test.storekeeper@sc.local"


def _whole_batch_item():
    """Vật tư quản lý lô, ĐVT nguyên (Đôi / Cái…)."""
    r = frappe.db.sql("""SELECT b.item, b.name FROM `tabSC Batch` b JOIN `tabSC Item` i ON i.name = b.item
        JOIN `tabSC UOM` u ON u.name = i.uom
        WHERE i.disabled = 0 AND i.has_batch_no = 1 AND IFNULL(i.sc_is_chemical, 0) = 0 AND u.must_be_whole_number = 1
        LIMIT 1""")
    return r[0] if r else (None, None)


class TestUserDocR8G2(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _wh_bins(self, n=2):
        tag = frappe.generate_hash(length=6)
        wh = frappe.get_doc({"doctype": "SC Warehouse", "warehouse_name": f"QA R8G2 {tag}"}).insert(ignore_permissions=True)
        bins = [frappe.get_doc({"doctype": "Bin Location", "warehouse": wh.name, "bin_code": f"QA-R8G2-{tag}-{i}",
                                "capacity_qty": 500, "enabled": 1}).insert(ignore_permissions=True).name for i in range(n)]
        return wh.name, bins

    # R8-G2-01: quy tắc chia tồn lô cho các ô — tổng không vượt tồn, ĐVT nguyên ra số nguyên
    def test_01a_split_rule(self):
        from supplycore.m4_wms.doctype.bin_location.bin_location import _split_lot
        out = _split_lot(5, {"A": 7, "B": 7.5}, True)
        self.assertEqual(sum(out.values()), 5)
        self.assertTrue(all(v == int(v) for v in out.values()))
        self.assertEqual(out, {"A": 2.0, "B": 3.0})
        out = _split_lot(5, {"A": 7, "B": 7.5}, False)
        self.assertAlmostEqual(sum(out.values()), 5, places=2)
        self.assertEqual(_split_lot(20, {"A": 7, "B": 7.5}, True), {"A": 7, "B": 7.5})  # chưa vượt tồn → giữ nguyên
        self.assertEqual(_split_lot(0, {"A": 7}, True), {})

    # R8-G2-01: FEFO, Tồn kho (cột vị trí), tra cứu nhanh, tồn ô — cùng một cách tính
    def test_01b_all_bin_views_consistent(self):
        from supplycore.api.frontend import fefo_pick_guide, stock_balance
        from supplycore.api.wms import get_bin_inventory
        from supplycore.m4_wms.api.quick_stock import get_stock_balance, query_stock_position
        from supplycore.m4_wms.doctype.bin_location.bin_location import bin_qty
        item, batch = _whole_batch_item()
        if not item:
            self.skipTest("không có vật tư lô ĐVT nguyên")
        frappe.db.set_value("SC Batch", batch, {"qc_status": "Accepted", "blocked": 0, "disabled": 0,
                                                "sc_batch_status": "Khả dụng",  # UX-R9-G2-01: FEFO dùng batch_usable chung
                                                "expiry_date": add_days(today(), 400)})
        wh, (b1, b2) = self._wh_bins()
        SCStockLedgerEntry.post(item, wh, 7, "SC Stock Entry", "QA-R8G2-01A", batch=batch, bin_location=b1, valuation_rate=1000)
        SCStockLedgerEntry.post(item, wh, 7.5, "SC Stock Entry", "QA-R8G2-01B", batch=batch, bin_location=b2, valuation_rate=1000)
        SCStockLedgerEntry.post(item, wh, 5.5, "SC Stock Entry", "QA-R8G2-01C", batch=batch, valuation_rate=1000)
        SCStockLedgerEntry.post(item, wh, -15, "SC Stock Entry", "QA-R8G2-01D", batch=batch, valuation_rate=1000)  # xuất không ghi ô
        # tồn ô: số nguyên, tổng = tồn lô 5
        q1, q2 = bin_qty(b1), bin_qty(b2)
        self.assertEqual(q1 + q2, 5)
        # UX-R10-G2-01: xuất không ghi ô trừ hàng chưa xếp (5,5) rồi lần xếp cũ nhất (ô 1: 7, ô 2: 2,5) — không chia tỷ lệ
        self.assertEqual((q1, q2), (0, 5))
        inv = get_bin_inventory(b2)
        self.assertEqual([flt(r.net_qty) for r in inv], [5])
        # FEFO: không hứa quá tồn lô, ô hiện mã ô (không phải SC-BIN-…)
        g = fefo_pick_guide(item, wh, 12)
        self.assertFalse(g["is_sufficient"])
        self.assertEqual(flt(g["total_picked"]), 5)
        self.assertIn("THIẾU 7", g["summary"])
        codes = {p["bin_location"] for p in g["picks"]}
        self.assertTrue(codes <= {frappe.db.get_value("Bin Location", b, "bin_code") for b in (b1, b2)})
        self.assertTrue(fefo_pick_guide(item, wh, 4)["is_sufficient"])
        # Trang Tồn kho: cột vị trí theo tồn ô
        rows = [r for r in stock_balance(item=item, warehouse=wh) if r.get("batch") == batch]
        self.assertEqual(flt(rows[0]["qty"]), 5)
        self.assertNotIn("(7", rows[0]["bins"])
        self.assertIn("(5)", rows[0]["bins"])
        # Tra cứu nhanh: không có dòng "chưa xếp ô" âm, tổng = 5
        qs = get_stock_balance(item=item, warehouse=wh)
        self.assertFalse([r for r in qs if flt(r.qty) < 0])
        self.assertAlmostEqual(sum(flt(r.qty) for r in qs), 5)
        self.assertAlmostEqual(sum(flt(r.value) for r in qs), 5000, places=2)
        qp = query_stock_position(item=item, warehouse=wh)
        self.assertEqual(sorted(flt(r.qty) for r in qp), [5])
        self.assertEqual([flt(r.qty) for r in query_stock_position(item=item, bin_location=b2)], [5])

    # R7-G2-03 phần còn: người đếm lần 2 không đọc số đếm lần 1 qua frappe.client.get_list / get_value
    def test_02_blind_first_count_not_via_client_api(self):
        if not (frappe.db.exists("User", WAREHOUSE) and frappe.db.exists("User", KEEPER)):
            self.skipTest("thiếu người dùng thử")
        row = frappe.db.sql("""SELECT i.name, i.parent FROM `tabSC ICS Item` i
            JOIN `tabSC Inventory Count Sheet` s ON s.name = i.parent WHERE s.docstatus = 0 LIMIT 1""", as_dict=True)
        if not row:
            self.skipTest("không có phiếu đếm nháp")
        row = row[0]
        frappe.db.set_value("SC Inventory Count Sheet", row.parent, "blind_active", 1, update_modified=False)
        frappe.db.set_value("SC ICS Item", row.name, {"counted_by_1": KEEPER, "actual_qty": 10, "is_counted": 1,
                                                       "counted_by_2": None}, update_modified=False)
        from supplycore.utils.stock_count import _is_manager
        frappe.set_user(WAREHOUSE)
        if _is_manager():
            self.skipTest("người dùng thử là quản lý")
        import frappe.client as fc
        try:
            lst = fc.get_list("SC ICS Item", fields=["name", "actual_qty"], filters={"name": row.name},
                              parent="SC Inventory Count Sheet")
        except frappe.PermissionError:
            lst = []
        self.assertEqual(lst, [])
        try:
            v = fc.get_value("SC ICS Item", ["actual_qty"], {"name": row.name}, parent="SC Inventory Count Sheet")
        except frappe.PermissionError:
            v = {}
        self.assertFalse(v)
        # quản lý vẫn đọc được
        frappe.set_user("Administrator")
        v = fc.get_value("SC ICS Item", ["actual_qty"], {"name": row.name}, parent="SC Inventory Count Sheet")
        self.assertEqual(flt(v.get("actual_qty")), 10)

    # R8-G2-03: SL quá lớn ở phiếu kho / phiếu điều chỉnh tồn → câu tiếng Việt, không lỗi tràn cột
    def test_03_qty_too_large(self):
        from supplycore.utils.stock_count import check_doc_qty_max
        item, batch = _whole_batch_item()
        if not item:
            self.skipTest("không có vật tư")
        wh, _b = self._wh_bins(1)
        se = frappe.get_doc({"doctype": "SC Stock Entry", "purpose": "Material Receipt", "to_warehouse": wh,
                             "items": [{"item": item, "qty": 1e12, "batch": batch, "valuation_rate": 1000}]})
        self.assertRaisesRegex(frappe.ValidationError, "quá lớn", check_doc_qty_max, se)
        self.assertRaisesRegex(frappe.ValidationError, "quá lớn", se.insert, ignore_permissions=True)
        sr = frappe.get_doc({"doctype": "SC Stock Reconciliation", "warehouse": wh,
                             "items": [{"item": item, "batch": batch, "actual_qty": 1e12, "valuation_rate": 1000}]})
        self.assertRaisesRegex(frappe.ValidationError, "quá lớn", sr.insert, ignore_permissions=True)
        for dt in ("SC Purchase Receipt", "SC Material Request", "SC Transfer Request", "SC Purchase Order",
                   "SC Dispensing Request"):
            tf = [f.fieldname for f in frappe.get_meta(dt).get_table_fields()]
            if "items" not in tf:
                continue
            d = frappe.new_doc(dt)
            cm = frappe.get_meta(frappe.get_meta(dt).get_field("items").options)
            qf = next(f.fieldname for f in cm.fields if f.fieldname in ("qty", "requested_qty"))
            d.append("items", {qf: 1e12})
            self.assertRaisesRegex(frappe.ValidationError, "quá lớn", check_doc_qty_max, d)
        ok = frappe.get_doc({"doctype": "SC Stock Entry", "purpose": "Material Receipt", "to_warehouse": wh,
                             "items": [{"item": item, "qty": 5, "batch": batch, "valuation_rate": 1000}]})
        check_doc_qty_max(ok)

    # R8-G2-04: tài khoản tích hợp không tra tồn qua FEFO / tra cứu nhanh
    def test_04_integration_blocked(self):
        if not frappe.db.exists("User", INTEG):
            self.skipTest("thiếu tài khoản tích hợp")
        from supplycore.api.frontend import fefo_pick_guide
        from supplycore.m4_wms.api.quick_stock import get_stock_balance, query_stock_position
        item = frappe.db.get_value("SC Item", {"disabled": 0}, "name")
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, }, "name")
        frappe.set_user(INTEG)
        self.assertRaises(frappe.PermissionError, fefo_pick_guide, item, wh, 1)
        self.assertRaises(frappe.PermissionError, get_stock_balance, item=item)
        self.assertRaises(frappe.PermissionError, query_stock_position, item=item)

    # R8-G2-05: câu báo đơn giá không còn dấu ">" (v16 escape thành "&gt;")
    def test_05_no_gt_in_rate_message(self):
        import inspect
        from supplycore.supplycore.doctype.sc_stock_entry import sc_stock_entry
        self.assertNotIn("nhập đơn giá nhập kho (> 0)", inspect.getsource(sc_stock_entry))

    # R8-G2-06: Rà soát nhật ký — ngày dd/mm/yyyy, giờ không micro giây, loại CT tiếng Việt, họ tên
    def test_06_audit_rows_format(self):
        from supplycore.m10_traceability.api.investigation import format_audit_rows
        frappe.local.lang = "vi"
        rows = format_audit_rows([frappe._dict(posting_date="2026-12-23", posting_time="14:18:8.773199",
                                               creation="2026-12-23 14:22:48.664095", modified="2026-12-23 14:22:48.664095",
                                               voucher_type="SC Stock Entry", creator="Administrator",
                                               modified_by="Administrator", is_cancelled=0)])
        r = rows[0]
        self.assertEqual(r.posting_date, "23/12/2026")
        self.assertEqual(r.posting_time, "14:18:08")
        self.assertEqual(r.creation, "23/12/2026 14:22")
        self.assertNotEqual(r.voucher_type, "SC Stock Entry")
        self.assertNotIn("@", r.creator or "")

    # R8-G2-02: bằng chứng lệch số dư tiếng Việt; không báo oan khi lọc theo kỳ (có số dư đầu kỳ)
    def test_07_balance_mismatch_evidence(self):
        from supplycore.m10_traceability.api.investigation import _detect_balance_mismatch
        item, batch = _whole_batch_item()
        if not item:
            self.skipTest("không có vật tư")
        wh, _b = self._wh_bins(1)
        SCStockLedgerEntry.post(item, wh, 10, "SC Stock Entry", "QA-R8G2-07A", batch=batch, valuation_rate=1,
                                posting_date=add_days(today(), -40))
        SCStockLedgerEntry.post(item, wh, 3, "SC Stock Entry", "QA-R8G2-07B", batch=batch, valuation_rate=1)
        self.assertEqual(_detect_balance_mismatch(item, wh, add_days(today(), -5), today()), [])
        name = frappe.db.get_value("SC Stock Ledger Entry", {"voucher_no": "QA-R8G2-07B"}, "name")
        frappe.db.set_value("SC Stock Ledger Entry", name, "balance_qty", 20, update_modified=False)
        m = _detect_balance_mismatch(item, wh, add_days(today(), -5), today())
        self.assertEqual(len(m), 1)
        self.assertIn("Số dư ghi 20 ≠ số dư tính lại 13", m[0]["evidence"])
        self.assertNotIn("expected", m[0]["evidence"])

    # R8-G2-07: hủy có lý do (comment "Lý do hủy: …") không bị báo "Hủy không ghi lý do"
    def test_08_cancel_reason_from_comment(self):
        from supplycore.m10_traceability.api.investigation import _has_cancel_reason
        se = frappe.db.get_value("SC Stock Entry", {"docstatus": 2}, "name") or frappe.db.get_value("SC Stock Entry", {}, "name")
        if not se:
            self.skipTest("không có phiếu kho")
        frappe.db.delete("Comment", {"reference_doctype": "SC Stock Entry", "reference_name": se,
                                     "content": ["like", "%Lý do hủy%"]})
        self.assertFalse(_has_cancel_reason("SC Stock Entry", se, {}))
        frappe.get_doc("SC Stock Entry", se).add_comment("Comment", "Lý do hủy: QA R8G2 nhập sai")
        self.assertTrue(_has_cancel_reason("SC Stock Entry", se, {}))

    # R8-G2-07: câu tiếng Việt / số kiểu Việt
    def test_09_vietnamese_messages(self):
        import inspect
        from supplycore.m10_traceability.doctype.sc_recall_notice import sc_recall_notice
        src = inspect.getsource(sc_recall_notice)
        self.assertNotIn("Batch không có supplier", src)
        from supplycore.supplycore.doctype.sc_item.sc_item import _q
        self.assertEqual(_q(5.0), "5")
        self.assertEqual(_q(2.5), "2,5")

    # R8-G2-07: phiếu điều chỉnh tồn đã gửi duyệt — "Diễn giải" cũng khóa
    def test_10_sr_remarks_locked_in_review(self):
        from supplycore.m9_stocktake.doctype.sc_stock_reconciliation import sc_stock_reconciliation as m
        sr = frappe.db.get_value("SC Stock Reconciliation", {"docstatus": 0, "status": "Draft"}, "name")
        if not sr:
            self.skipTest("không có phiếu nháp")
        frappe.db.set_value("SC Stock Reconciliation", sr, "status", m.REVIEW_STATUS)
        doc = frappe.get_doc("SC Stock Reconciliation", sr)
        doc.remarks = (doc.remarks or "") + " QA sửa khi khóa"
        self.assertRaisesRegex(frappe.ValidationError, "đã gửi duyệt", doc.save, ignore_permissions=True)
