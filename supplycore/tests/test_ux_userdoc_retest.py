"""Retest G2 (Đợt 4/5): thu hồi, bin, đếm mù, giá trị tồn âm, phiếu chi một phần, truy xuất, vật tư, kế hoạch, kiểm kê."""

import json

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, today


def _two_wh_batch():
    """Lô có tồn ở >= 2 kho khả dụng (Bình thường) — để thử hủy theo kho của dòng."""
    rows = frappe.db.sql("""SELECT sle.batch, sle.item, sle.warehouse, SUM(sle.qty_change) q
        FROM `tabSC Stock Ledger Entry` sle JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        JOIN `tabSC Batch` b ON b.name = sle.batch
        WHERE sle.is_cancelled = 0 AND IFNULL(sle.batch, '') != '' AND IFNULL(w.sc_warehouse_role, 'Bình thường') = 'Bình thường'
          AND IFNULL(b.blocked, 0) = 0
          AND NOT EXISTS (SELECT 1 FROM `tabSC Recall Notice` r WHERE r.batch_no = sle.batch AND r.docstatus = 1)
        GROUP BY sle.batch, sle.item, sle.warehouse HAVING q >= 2""", as_dict=True)
    by = {}
    for r in rows:
        by.setdefault((r.batch, r.item), []).append(r)
    for (b, it), whs in by.items():
        if len(whs) >= 2:
            return b, it, whs
    return None, None, None


def _users(n=2):
    return frappe.get_all("User", filters={"enabled": 1, "name": ["not in", ["Administrator", "Guest"]],
                                           "user_type": "System User"}, pluck="name", limit=n)


class TestUserDocRetest(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _recall(self, batch, item):
        rn = frappe.new_doc("SC Recall Notice")
        rn.update({"recall_date": today(), "recall_type": "Voluntary", "item": item, "batch_no": batch,
                   "recall_reason": "UX retest"})
        rn.insert(ignore_permissions=True)
        return rn

    # RT-G2-01 / RT-G2-07
    def test_bin_in_main_transit_store_allowed(self):
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "warehouse_type": "Transit",
                                                  "sc_warehouse_role": ["in", ["Bình thường", "", None]]}, "name")
        if wh:
            b = frappe.new_doc("Bin Location")
            b.warehouse, b.bin_code = wh, "T-UX-RTG201"
            b.validate()  # kho chính loại Transit vẫn có bin
        virt = frappe.db.get_value("SC Warehouse", {"disabled": 0, "sc_warehouse_role": "Đang chuyển"}, "name")
        if virt:
            b = frappe.new_doc("Bin Location")
            b.warehouse, b.bin_code = virt, "T-UX-RTG207"
            with self.assertRaises(frappe.ValidationError) as cm:
                b.validate()
            self.assertTrue(str(cm.exception).startswith(virt))  # không lặp chữ "Kho"

    # RT-G2-02
    def test_witness_must_be_active_user(self):
        name = frappe.db.get_value("SC Recall Notice", {"docstatus": 1, "status": ["!=", "Cancelled"]}, "name")
        if not name:
            self.skipTest("no recall")
        rn = frappe.get_doc("SC Recall Notice", name)
        row = next((r for r in rn.affected_items if flt(r.qty_dispensed) >= 1), None)
        if not row:
            self.skipTest("no row")
        from unittest.mock import patch
        rn.return_pr = None  # UX-R9-G2-05: bỏ qua sàn "đã lập phiếu hủy / trả NCC" — ca này kiểm người chứng kiến
        with self.assertRaises(frappe.ValidationError) as cm, \
                patch.object(type(rn), "_posted_destroyed", return_value={}):
            rn.update_recovery(row.name, recovered_qty=0, destroyed_qty=1, destruction_reason="Hỏng",
                               destruction_witnessed_by="khongco-ux@x.local")
        self.assertIn("không phải tài khoản", str(cm.exception))

    # D4-01 tiêu chí 2
    def test_cancel_recall_restores_previous_lock(self):
        from supplycore.utils.batch_status import set_status, LOCKED, stock_by_wh
        b = frappe.db.sql("""SELECT b.name, b.item FROM `tabSC Batch` b WHERE IFNULL(b.blocked, 0) = 0
            AND NOT EXISTS (SELECT 1 FROM `tabSC Recall Notice` r WHERE r.batch_no = b.name AND r.docstatus = 1)
            LIMIT 50""", as_dict=True)
        b = next((x for x in b if stock_by_wh(x.name)), None)
        if not b:
            self.skipTest("no batch")
        set_status(b.name, LOCKED, "QC không đạt")
        rn = self._recall(b.name, b.item)
        rn.submit()
        self.assertEqual(frappe.db.get_value("SC Batch", b.name, "blocked"), 1)
        rn.reload()
        rn.cancel()
        st, blk, why = frappe.db.get_value("SC Batch", b.name, ["sc_batch_status", "blocked", "block_reason"])
        self.assertEqual(st, LOCKED)
        self.assertEqual(blk, 1)
        self.assertEqual(why, "QC không đạt")

    # D4-02 tiêu chí 2 và 3, RT-G2-04b
    def test_write_off_per_row_warehouse(self):
        from supplycore.utils.batch_status import main_store, stock_by_wh
        batch, item, whs = _two_wh_batch()
        users = [u for u in _users(5) if u != frappe.session.user]
        if not batch or not users:
            self.skipTest("no batch in 2 warehouses")
        rn = self._recall(batch, item)
        for w in whs[:2]:
            rn.append("affected_items", {"location_type": "Warehouse", "warehouse": w.warehouse, "qty_dispensed": flt(w.q)})
        rn.save(ignore_permissions=True)
        rn.submit()
        rn.reload()
        r1, r2 = rn.affected_items[0], rn.affected_items[1]
        rn.update_recovery(r1.name, destroyed_qty=1, destruction_reason="Hỏng", destruction_witnessed_by=users[0])
        rn.reload()
        res = rn.create_write_off()
        self.assertEqual(len(res["write_off_entries"]), 1)
        se = frappe.get_doc("SC Stock Entry", res["write_off_entries"][0])
        self.assertEqual(main_store(se.from_warehouse), main_store(r1.warehouse))  # trừ đúng kho của dòng
        # ghi thêm số hủy ở dòng 2 → lập tiếp phiếu cho kho thứ hai
        rn.reload()
        rn.update_recovery(r2.name, destroyed_qty=1, destruction_reason="Hỏng", destruction_witnessed_by=users[0])
        rn.reload()
        res2 = rn.create_write_off()
        se2 = frappe.get_doc("SC Stock Entry", res2["write_off_entries"][0])
        self.assertEqual(main_store(se2.from_warehouse), main_store(r2.warehouse))
        rn.reload()
        self.assertEqual(len(rn._write_off_list()), 2)
        self.assertEqual(json.loads(rn.write_off_rows), {r1.name: 1, r2.name: 1})
        with self.assertRaises(frappe.ValidationError):
            rn.create_write_off()  # không còn số hủy chưa lập phiếu
        with self.assertRaises(frappe.ValidationError) as cm:
            rn.cancel()
        self.assertIn("phiếu hủy", str(cm.exception))
        self.assertTrue(stock_by_wh(batch) is not None)

    # D4-12
    def test_blind_count_hides_book_qty(self):
        from supplycore.utils import stock_count as sc
        frappe.set_user("test.ward@sc.local")
        orig = sc.blind_warehouses_for
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "sc_warehouse_role": ["in", ["Bình thường", ""]]}, "name")
        try:
            sc.blind_warehouses_for = lambda user=None: [wh]
            cond = sc.blind_condition("sle.warehouse")
            self.assertIn("NOT IN", cond)
            with self.assertRaises(frappe.PermissionError):
                sc.assert_not_blind(wh)
            from supplycore.m4_wms.api import quick_stock
            import inspect
            self.assertIn("blind_condition", inspect.getsource(quick_stock.query_stock_position))
            from supplycore.utils import stock_reports
            self.assertIn("blind_condition", inspect.getsource(stock_reports.stock_card))
            from supplycore.api import frontend
            self.assertIn("blind_condition", inspect.getsource(frontend.stock_balance))
        finally:
            sc.blind_warehouses_for = orig
        c = frappe.new_doc("SC Stock Count Campaign")
        c.blind_count, c.status = 1, "Đang đếm"
        c.append("book_lines", {"item": frappe.db.get_value("SC Item", {}, "name"), "book_qty": 7})
        self.assertIsNone(c.as_dict()["book_lines"][0]["book_qty"])
        frappe.set_user("Administrator")
        self.assertEqual(c.as_dict()["book_lines"][0]["book_qty"], 7)

    # D5-13
    def test_negative_rows_valued(self):
        from supplycore.utils.stock_reports import value_negative
        r = frappe.db.sql("""SELECT item, batch FROM `tabSC Stock Ledger Entry` WHERE is_cancelled = 0 AND qty_change > 0
            AND valuation_rate > 0 AND IFNULL(batch, '') != '' LIMIT 1""", as_dict=True)
        if not r:
            self.skipTest("no sle")
        rows = value_negative([{"item": r[0].item, "batch": r[0].batch, "qty": -5, "value": 0}])
        self.assertLess(rows[0]["value"], 0)
        self.assertEqual(rows[0]["value_estimated"], 1)
        rows = value_negative([{"item": r[0].item, "batch": r[0].batch, "qty": -5, "value": -123}])
        self.assertEqual(rows[0]["value"], -123)  # sổ đã có giá trị → giữ
        from supplycore.m4_wms.api.quick_stock import get_stock_balance
        self.assertIsInstance(get_stock_balance(limit=50), list)

    # D4-16
    def test_partial_payment_needs_reason(self):
        pi = frappe.db.get_value("SC Purchase Invoice", {"docstatus": 1, "outstanding_amount": [">", 1000],
                                                         "payment_hold": 0}, ["name", "supplier", "outstanding_amount"], as_dict=True)
        if not pi:
            self.skipTest("no PI")
        pe = frappe.new_doc("SC Payment Entry")
        pe.update({"supplier": pi.supplier, "payment_date": today(), "amount": 100, "payment_method": "Cash"})
        pe.append("references", {"purchase_invoice": pi.name, "allocated_amount": 100})
        try:
            pe._validate_references()
        except frappe.ValidationError as e:
            if "Thiếu lý do" not in str(e) and "một phần" not in str(e):
                self.skipTest(f"PI not payable: {e}")
            pe.partial_reason = "Trả trước một phần theo thỏa thuận"
            pe._validate_references()
            return
        self.fail("partial payment without reason accepted")

    # D4-17
    def test_trace_blocked_for_ward_and_bhyt(self):
        from supplycore.m10_traceability.api.trace import get_batch_trace, list_batches_for_item
        for u in ("test.ward@sc.local", "test.bhyt@sc.local"):
            if not frappe.db.exists("User", u):
                continue
            frappe.set_user(u)
            with self.assertRaises(frappe.PermissionError):
                get_batch_trace("X")
            with self.assertRaises(frappe.PermissionError):
                list_batches_for_item("X")
            frappe.set_user("Administrator")
        self.assertEqual(get_batch_trace("UX-NONEXIST")["exists"], False)

    # D5-11
    def test_expired_registration_blocks_any_save(self):
        it = frappe.get_doc("SC Item", frappe.db.get_value("SC Item", {"registration_type": ["!=", "Cấp khẩn cấp"]}, "name"))
        frappe.db.set_value("SC Item", it.name, {"registration_expiry": "2025-01-01", "registration_status": "Còn hiệu lực"})
        it = frappe.get_doc("SC Item", it.name)
        it.description = (it.description or "") + " x"
        with self.assertRaises(frappe.ValidationError):
            it.validate()
        it.flags.sc_system_update = True
        it.validate()

    # RT-G2-03
    def test_reorder_load_negative_stock(self):
        import inspect
        from supplycore.m2_planning.doctype.procurement_plan.procurement_plan import ProcurementPlan
        src = inspect.getsource(ProcurementPlan.auto_load_reorder_items)
        self.assertIn("max(current, 0)", src)
        self.assertIn("math.ceil", src)
        pp = frappe.new_doc("Procurement Plan")
        pp.warehouse = frappe.db.get_value("SC Warehouse", {"disabled": 0, }, "name")
        pp._get_current_stock = lambda item, wh: -62
        pp.append("items", {})  # nạp controller dòng trước khi giả lập frappe.db.sql
        pp.items = []
        # Frappe v16: db.get_value dựng Meta (qua frappe.db.sql) để kiểm field lọc → nạp sẵn trước khi giả lập frappe.db.sql
        frappe.get_meta("SC UOM")
        from unittest.mock import patch
        with patch("supplycore.m2_planning.reorder.get_reorder_thresholds",
                   return_value={"reorder_level": 100, "standard_order_qty": 0, "max_stock": 0, "safety_stock": 0}), \
                patch.object(ProcurementPlan, "save", lambda self, **k: None), \
                patch("supplycore.m2_planning.reorder.on_order_qty", return_value=0.0), \
                patch("supplycore.m2_planning.reorder.purchase_warehouse_issue", return_value=None), \
                patch.object(ProcurementPlan, "_compute_amounts", lambda self: None), \
                patch.object(ProcurementPlan, "_get_last_purchase_rate", lambda self, i: 0), \
                patch.object(ProcurementPlan, "_get_preferred_supplier", lambda self, i: None), \
                patch("frappe.db.sql", return_value=[frappe._dict(item_code="UX-I", item_name="UX", stock_uom="Cái",
                                                                   lead_time_days=30)]):
            pp.total_estimated_cost = 0
            res = pp.auto_load_reorder_items()
        self.assertEqual(flt(pp.items[0].planned_qty), 200)
        self.assertTrue(res["negative_stock"])

    # RT-G2-04c
    def test_quick_stock_out_of_scope_vietnamese(self):
        from unittest.mock import patch
        from supplycore.m4_wms.api import quick_stock
        with patch("supplycore.utils.scope.allowed_warehouses", return_value=["Kho A"]):
            with self.assertRaises(frappe.PermissionError) as cm:
                quick_stock._guard("Kho B")
        self.assertIn("ngoài phạm vi", str(cm.exception))

    # RT-G2-05
    def test_investigation_message_matches_permission(self):
        import inspect
        from supplycore.m10_traceability.doctype.sc_investigation_report import sc_investigation_report as m
        src = inspect.getsource(m)
        self.assertNotIn("Trưởng phòng VT hoặc Kiểm soát nội bộ duyệt", src)

    # RT-G2-06
    def test_sign_reason_labels_vietnamese(self):
        from supplycore.utils.stock_count import sign_minutes, reason_labels, TO_SIGN
        valid = [o for o in frappe.get_meta("SC ICS Item").get_field("reason").options.split("\n") if o]
        labels = reason_labels(valid)
        for en in ("Theft", "Damage", "System Error", "Counting Error", "Other"):
            self.assertNotIn(en, labels)
        self.assertEqual(labels["Đếm sai"], "Counting Error")
        c = frappe._dict(status=TO_SIGN, council=None, sheets=[])
        with self.assertRaises(frappe.ValidationError) as cm:
            sign_minutes(c, reason="Hao hụt")
        self.assertNotIn("Theft", str(cm.exception))

    # RT-G1-05 / D3-06
    def test_batch_item_variance_needs_batch(self):
        item = frappe.db.get_value("SC Item", {"has_batch_no": 1}, "name")
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "sc_warehouse_role": ["in", ["Bình thường", ""]]}, "name")
        if not item or not wh:
            self.skipTest("no batch item")
        sr = frappe.new_doc("SC Stock Reconciliation")
        sr.update({"posting_date": today(), "warehouse": wh})
        sr.append("items", {"item": item, "system_qty": 0, "actual_qty": 5, "valuation_rate": 1})
        sr.flags.ignore_permissions = True
        with self.assertRaises(frappe.ValidationError) as cm:
            sr.validate()
        self.assertIn("lô", str(cm.exception))
        sh = frappe.new_doc("SC Inventory Count Sheet")
        sh.warehouse = wh
        sh.append("items", {"item": item, "system_qty": 0, "actual_qty": 5, "is_counted": 1})
        sh._compute_variances()
        with self.assertRaises(frappe.ValidationError):
            sh._check_batch_on_variance()

    # RT-G3-01
    def test_campaign_sr_skips_backdate(self):
        import inspect
        from supplycore.utils import stock_count
        self.assertIn("sc_skip_backdate = True", inspect.getsource(stock_count))
