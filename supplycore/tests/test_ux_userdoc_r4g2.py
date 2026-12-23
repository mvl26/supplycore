"""Retest lượt 4 nhóm G2: đợt kiểm kê trùng kho, giá dòng không lô, hủy thu hồi trả hàng Biệt trữ, đếm mù theo vai,
cờ đếm lại, tiền tròn đồng, nhãn, tồn cũ không lô, bút toán hủy theo thu hồi, vai Integration."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, today

from supplycore.utils import stock_count as sc


def _free_wh():
    """Kho có tồn, không nằm trong đợt kiểm kê đang dở."""
    busy = set(frappe.db.sql("""SELECT w.warehouse FROM `tabSC User Scope Warehouse` w
        JOIN `tabSC Stock Count Campaign` c ON c.name = w.parent AND w.parenttype = 'SC Stock Count Campaign'
        WHERE c.docstatus < 2 AND c.status IN %s""", (sc.OPEN_STATUSES,), pluck=True))
    for (wh,) in frappe.db.sql("""SELECT warehouse FROM `tabSC Stock Ledger Entry` WHERE is_cancelled = 0
            GROUP BY warehouse HAVING SUM(qty_change) > 0 ORDER BY COUNT(*) DESC LIMIT 50"""):
        if wh not in busy and frappe.db.get_value("SC Warehouse", wh, "is_group") == 0:
            return wh
    return None


def _campaign(wh, **kw):
    return frappe.get_doc(dict({"doctype": "SC Stock Count Campaign", "title": "_T R4G2", "campaign_type": "Định kỳ",
                                "warehouses": [{"warehouse": wh}], "blind_count": 1, "recount_threshold_pct": 2}, **kw))


class TestUxR4G2(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # --- R4-G2-01: không mở 2 đợt cùng kho ---
    def test_01_overlapping_campaign_blocked(self):
        wh = _free_wh()
        if not wh:
            self.skipTest("không có kho rảnh")
        c1 = _campaign(wh).insert()
        c1.start()
        self.assertIn(c1.reload().status, sc.OPEN_STATUSES)
        with self.assertRaises(frappe.ValidationError) as cm:
            _campaign(wh).insert()  # tạo mới cũng chặn
        self.assertIn(c1.name, str(cm.exception))
        # đợt nháp lập trước khi đợt kia mở → chặn lúc Mở đợt
        frappe.db.set_value("SC Stock Count Campaign", c1.name, "status", "Lập kế hoạch")
        c2 = _campaign(wh).insert()
        frappe.db.set_value("SC Stock Count Campaign", c1.name, "status", sc.RECOUNT)
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc("SC Stock Count Campaign", c2.name).start()
        self.assertTrue(sc.open_campaigns_on([wh], exclude=c2.name))

    # --- R4-G2-02: dòng không lô lấy giá vốn bình quân phần đang tồn ---
    def test_02_loose_line_average_valuation(self):
        from supplycore.m9_stocktake.doctype.sc_inventory_count_sheet.sc_inventory_count_sheet import SCInventoryCountSheet as ICS
        r = frappe.db.sql("""SELECT item, warehouse, SUM(qty_change) q, SUM(qty_change * valuation_rate) v
            FROM `tabSC Stock Ledger Entry` WHERE is_cancelled = 0 AND IFNULL(batch, '') = ''
            GROUP BY item, warehouse HAVING q > 0 AND v > 0 LIMIT 1""", as_dict=True)
        if not r:
            self.skipTest("không có tồn không lô")
        r = r[0]
        self.assertAlmostEqual(ICS._get_last_valuation(r.item, r.warehouse), flt(r.v) / flt(r.q), places=4)

    # --- R4-G2-03 / D4-01: hủy lệnh thu hồi trả hàng Biệt trữ về kho gốc ---
    def test_03_cancel_recall_moves_back_from_quarantine(self):
        from supplycore.utils import batch_status as bs
        row = frappe.db.sql("""SELECT sle.batch, sle.item, sle.warehouse, SUM(sle.qty_change) q
            FROM `tabSC Stock Ledger Entry` sle JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
            JOIN `tabSC Batch` b ON b.name = sle.batch
            WHERE sle.is_cancelled = 0 AND IFNULL(sle.batch, '') != '' AND IFNULL(b.blocked, 0) = 0
              AND IFNULL(w.sc_warehouse_role, 'Bình thường') IN ('Bình thường', '')
              AND (b.expiry_date IS NULL OR b.expiry_date > CURDATE())
              AND NOT EXISTS (SELECT 1 FROM `tabSC Recall Notice` r WHERE r.batch_no = sle.batch AND r.docstatus = 1)
            GROUP BY sle.batch, sle.item, sle.warehouse HAVING q >= 1 LIMIT 20""", as_dict=True)
        row = next((x for x in row if bs.temp_warehouse(x.warehouse, bs.QUARANTINE)), None)
        if not row:
            self.skipTest("không có lô / kho Biệt trữ")
        before = {s.warehouse: flt(s.qty) for s in bs.stock_by_wh(row.batch)}
        rn = frappe.new_doc("SC Recall Notice")
        rn.update({"recall_date": today(), "recall_type": "Voluntary", "item": row.item, "batch_no": row.batch,
                   "recall_reason": "UX R4G2"})
        rn.insert(ignore_permissions=True)
        rn.submit()
        q = bs.temp_warehouse(row.warehouse, bs.QUARANTINE)
        self.assertGreater({s.warehouse: flt(s.qty) for s in bs.stock_by_wh(row.batch)}.get(q, 0), 0)
        rn.reload()
        rn.cancel()
        after = {s.warehouse: flt(s.qty) for s in bs.stock_by_wh(row.batch)}
        self.assertAlmostEqual(after.get(row.warehouse, 0), before.get(row.warehouse, 0), places=6)
        self.assertEqual(frappe.db.get_value("SC Batch", row.batch, "blocked"), 0)

    # --- R4-G2-04: đếm mù chỉ che tồn với người đếm ---
    def test_04_blind_only_for_counters(self):
        with patch("frappe.get_roles", return_value=["SupplyCore Chief Accountant"]):
            self.assertTrue(sc.sees_book_during_blind("x@y.local"))
            self.assertEqual(sc.blind_warehouses_for("x@y.local"), [])
        with patch("frappe.get_roles", return_value=["SupplyCore Executive", "SupplyCore Auditor"]):
            self.assertTrue(sc.sees_book_during_blind("x@y.local"))
        with patch("frappe.get_roles", return_value=["SupplyCore Storekeeper"]):
            self.assertFalse(sc.sees_book_during_blind("x@y.local"))
        with patch("frappe.get_roles", return_value=["SupplyCore Chief Accountant", "SupplyCore Storekeeper"]):
            self.assertFalse(sc.sees_book_during_blind("x@y.local"))  # cũng là người đếm
        import inspect
        from supplycore.m8_accounting.api import financial_reports
        self.assertIn("blind_condition", inspect.getsource(financial_reports.inventory_value_report))

    # --- R4-G2-05: SPA get_doc che cờ đếm lại như onload ---
    def test_05_spa_get_doc_masks_recount(self):
        import inspect
        from supplycore.api import frontend
        self.assertIn("SC Inventory Count Sheet", inspect.getsource(frontend.get_doc))
        from supplycore.m9_stocktake.doctype.sc_inventory_count_sheet.sc_inventory_count_sheet import SCInventoryCountSheet
        d = frappe.new_doc("SC Inventory Count Sheet")
        d.blind_active = 1
        d.append("items", {"item": "X", "needs_recount": 1, "counted_by_1": "me@x.local"})
        with patch("frappe.session", SimpleNamespace(user="me@x.local")), \
                patch("supplycore.utils.stock_count._is_manager", return_value=False):
            SCInventoryCountSheet.onload(d)
        self.assertEqual(d.items[0].needs_recount, 0)

    # --- R4-G2-06: tiền tròn đồng ---
    def test_06_vnd_rounding(self):
        sr = frappe.new_doc("SC Stock Reconciliation")
        sr.append("items", {"item": "X", "system_qty": 10, "actual_qty": 8, "valuation_rate": 45755.102040816})
        sr._compute_per_row()
        sr._compute_totals()
        self.assertEqual(sr.items[0].amount_change, round(-2 * 45755.102040816))
        self.assertEqual(flt(sr.total_difference_value), flt(sr.items[0].amount_change))

    # --- R4-G2-07: nhãn / thông báo tiếng Việt ---
    def test_07_vietnamese_messages(self):
        sr = frappe.new_doc("SC Stock Reconciliation")
        sr.docstatus = 1
        sr.append("items", {"item": "VT-X", "difference": 2, "reason": None})
        with self.assertRaises(frappe.ValidationError) as cm:
            sr._validate_reason_per_row()
        self.assertNotIn("SC-E-", str(cm.exception))
        self.assertIn("Dòng 1", str(cm.exception))
        from supplycore.m10_traceability.doctype.sc_investigation_report import sc_investigation_report as ir
        self.assertEqual(ir.SEVERITY_VI["High"], "Cao")
        self.assertIn("Missing Batch", ir.FINDING_VI)

    def test_07b_partial_destroy_not_marked_destroyed(self):
        name = frappe.db.get_value("SC Recall Notice", {"docstatus": 1}, "name")
        if not name:
            self.skipTest("no recall")
        rn = frappe.get_doc("SC Recall Notice", name)
        row = next((r for r in rn.affected_items if flt(r.qty_dispensed) >= 2), None)
        if not row:
            self.skipTest("no row")
        witness = frappe.db.get_value("User", {"enabled": 1, "name": ["not in", ["Administrator", "Guest"]],
                                               "user_type": "System User"}, "name")
        rn.return_pr = None  # UX-R9-G2-05: bỏ qua sàn "đã lập phiếu hủy / trả NCC" — ca này chỉ kiểm trạng thái hủy một phần
        with patch.object(type(rn), "_posted_destroyed", return_value={}):
            rn.update_recovery(row.name, recovered_qty=0, destroyed_qty=1, status="Destroyed", destruction_reason="Hỏng",
                               destruction_witnessed_by=witness)
        self.assertEqual(frappe.db.get_value("SC Recall Affected Item", row.name, "status"), "In Progress")

    # --- R4-G2-08: tồn cũ không lô của vật tư quản lý lô được ghi giảm ---
    def test_08_legacy_loose_writedown(self):
        from supplycore.m9_stocktake.doctype.sc_stock_reconciliation.sc_stock_reconciliation import _legacy_loose_writedown
        r = frappe._dict(system_qty=100, difference=-5)
        self.assertTrue(_legacy_loose_writedown(r))
        self.assertFalse(_legacy_loose_writedown(frappe._dict(system_qty=100, difference=3)))  # thừa → phải chọn lô
        self.assertFalse(_legacy_loose_writedown(frappe._dict(system_qty=0, difference=-1)))
        self.assertFalse(_legacy_loose_writedown(frappe._dict(system_qty=2, difference=-3)))

    # --- R4-G2-09: phiếu hủy theo thu hồi có bút toán như Đề nghị hủy ---
    def test_09_recall_write_off_posts_gl(self):
        from supplycore.utils import disposal
        calls = []
        with patch("supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry.SCGLEntry.post_journal",
                   side_effect=lambda **kw: calls.append(kw)), \
                patch.object(disposal, "_account", side_effect=lambda f, d: d):
            disposal.post_disposal_gl("SC Stock Entry", "SE-X", 1234.6, today(), "Thu hồi RCL-X")
        self.assertEqual(calls[0]["voucher_type"], "SC Stock Entry")
        self.assertEqual(calls[0]["entries"][0]["debit"], 1235)
        import inspect
        from supplycore.m10_traceability.doctype.sc_recall_notice.sc_recall_notice import SCRecallNotice
        self.assertIn("post_disposal_gl", inspect.getsource(SCRecallNotice.create_write_off))

    # --- R4-G2-10: nguồn tích hợp cho vai Integration ---
    def test_10_integration_sources(self):
        from supplycore.utils import his_consumption as hc
        with patch.object(hc, "_his_guard", return_value=True):
            self.assertIsInstance(hc.sources(), list)
        if frappe.db.exists("User", "test.accountant@sc.local"):
            frappe.set_user("test.accountant@sc.local")
            with self.assertRaises(frappe.PermissionError):
                hc.sources()
