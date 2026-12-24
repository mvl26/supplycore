"""Retest lượt 3 nhóm G2: đơn giá kiểm kê / điều chỉnh tồn theo lô, phạm vi người dùng, đếm mù, HIS, hóa chất, nhãn."""

import inspect
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, now_datetime, nowdate

MANAGER = "test.manager@sc.local"
EXECUTIVE = "test.executive@sc.local"
STOREKEEPER = "test.storekeeper@sc.local"
INTEGRATION = "test.integration@sc.local"
WARD = "test.ward@sc.local"
ACCOUNTANT = "test.accountant@sc.local"


def _need(*users):
    for u in users:
        if not frappe.db.exists("User", u):
            raise SkipErr(u)


class SkipErr(Exception):
    pass


def _batch_row():
    """Một lô còn tồn có giá vốn tại một kho."""
    r = frappe.db.sql("""SELECT item, warehouse, batch FROM `tabSC Stock Ledger Entry`
        WHERE is_cancelled = 0 AND IFNULL(batch, '') != '' AND valuation_rate > 0
        GROUP BY item, warehouse, batch HAVING SUM(qty_change) > 0 LIMIT 1""", as_dict=True)
    return r[0] if r else None


class TestUxR3G2(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _as(self, user):
        try:
            _need(user)
        except SkipErr:
            self.skipTest(f"thiếu {user}")
        frappe.set_user(user)

    # --- R3-G2-01: phiếu đếm lấy giá vốn lô ---
    def test_01_count_sheet_batch_valuation(self):
        from supplycore.m9_stocktake.doctype.sc_inventory_count_sheet.sc_inventory_count_sheet import SCInventoryCountSheet as ICS
        from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import _source_valuation
        b = _batch_row()
        if not b:
            self.skipTest("không có lô còn tồn")
        exp = _source_valuation(b.item, b.warehouse, b.batch)
        self.assertAlmostEqual(ICS._get_last_valuation(b.item, b.warehouse, b.batch), exp, places=4)
        src = inspect.getsource(ICS._snapshot_system_qty_if_new)
        self.assertIn("row.batch", src)
        from supplycore.utils import stock_count
        self.assertIn("_get_last_valuation(r.item, wh, r.batch)", inspect.getsource(stock_count))

    # --- R3-G2-02: phiếu điều chỉnh lập tay tự lấy đơn giá; chặn giảm tồn giá 0 ---
    def test_02_reconciliation_auto_rate_and_block_zero(self):
        from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import _source_valuation
        b = _batch_row()
        if not b:
            self.skipTest("không có lô còn tồn")
        sr = frappe.new_doc("SC Stock Reconciliation")
        sr.warehouse = b.warehouse
        sr.append("items", {"item": b.item, "batch": b.batch, "actual_qty": 0})
        sr._auto_fill_system_qty()
        self.assertAlmostEqual(sr.items[0].valuation_rate, _source_valuation(b.item, b.warehouse, b.batch), places=4)
        self.assertGreater(sr.items[0].valuation_rate, 0)
        # dòng có chênh lệch mà đơn giá 0 → không ghi sổ
        sr.items[0].valuation_rate = 0
        sr.items[0].difference = -1
        sr.items[0].reason = "Counting Error"
        with self.assertRaises(frappe.ValidationError) as cm:
            sr.before_submit()
        self.assertIn("đơn giá", str(cm.exception))

    # --- R3-G2-03 / D5-06: SC User Scope qua /api/resource áp quy tắc như save_scope ---
    def test_03_user_scope_editor_guard(self):
        from supplycore.supplycore.doctype.sc_user_scope.sc_user_scope import SCUserScope
        self._as(MANAGER)
        fake_req = SimpleNamespace()
        with patch.object(frappe.local, "request", fake_req, create=True):
            for target in (EXECUTIVE, MANAGER, "Administrator"):
                doc = frappe.new_doc("SC User Scope")
                doc.user = target
                with self.assertRaises(frappe.PermissionError, msg=target):
                    SCUserScope._guard_editor(doc)
            doc = frappe.new_doc("SC User Scope")
            doc.user = STOREKEEPER
            SCUserScope._guard_editor(doc)  # quản lý sửa phạm vi thủ kho: được
            frappe.set_user(STOREKEEPER)
            doc = frappe.new_doc("SC User Scope")
            doc.user = WARD
            with self.assertRaises(frappe.PermissionError):
                SCUserScope._guard_editor(doc)

    # --- R3-G2-04: người đếm không thấy cờ Đếm lại khi đếm mù ---
    def test_04_blind_recount_flag_hidden(self):
        from supplycore.utils import stock_count
        self._as(STOREKEEPER)
        sh = frappe.new_doc("SC Inventory Count Sheet")
        sh.blind_active = 1
        sh.append("items", {"item": "X", "counted_by_1": STOREKEEPER, "needs_recount": 1})
        sh.onload()
        self.assertEqual(sh.items[0].needs_recount, 0)
        frappe.set_user("Administrator")
        sh.items[0].needs_recount = 1
        sh.onload()
        self.assertEqual(sh.items[0].needs_recount, 1)
        src = inspect.getsource(stock_count.record_count)
        self.assertIn('hidden += ("needs_recount",)', src)
        self.assertIn("UX-R3-G2-04", src)

    # --- R3-G2-05: lịch sử luân chuyển kho đếm mù bị che số lượng ---
    def test_05_trace_movements_hidden_in_blind(self):
        from supplycore.api import trace as t1
        from supplycore.m10_traceability.api import trace as t2
        b = _batch_row()
        if not b:
            self.skipTest("không có lô còn tồn")
        with patch("supplycore.utils.stock_count.blind_warehouses_for", return_value=[b.warehouse]):
            r1 = t1.get_batch_trace(b.batch)
            r2 = t2.get_batch_trace(b.batch)
        m1 = [m for m in r1["movements"] if m.get("warehouse") == b.warehouse]
        m2 = [m for m in r2["movements"] if m.get("warehouse") == b.warehouse]
        self.assertTrue(m1 and m2)
        self.assertTrue(all(m.get("qty_change") is None for m in m1))
        self.assertTrue(all(m.get("qty_change") is None for m in m2))

    # --- R3-G2-06: đợt đã mở không đổi đếm mù / kho ---
    def test_06_campaign_frozen_after_open(self):
        from supplycore.utils.stock_count import _freeze_opened
        name = frappe.db.get_value("SC Stock Count Campaign", {"status": ["!=", "Lập kế hoạch"], "docstatus": 0}, "name") \
            or frappe.db.get_value("SC Stock Count Campaign", {"status": ["!=", "Lập kế hoạch"]}, "name")
        if not name:
            self.skipTest("không có đợt đã mở")
        c = frappe.get_doc("SC Stock Count Campaign", name)
        c._doc_before_save = frappe.get_doc("SC Stock Count Campaign", name)
        _freeze_opened(c)  # không đổi gì: qua
        c.blind_count = 0 if c.blind_count else 1
        with self.assertRaises(frappe.ValidationError):
            _freeze_opened(c)
        c.blind_count = c._doc_before_save.blind_count
        c.append("warehouses", {"warehouse": "__khác__"})
        with self.assertRaises(frappe.ValidationError):
            _freeze_opened(c)

    # --- R3-G2-08: HIS chặn ngày tương lai, lùi quá giới hạn ghi theo ngày hiện tại ---
    def test_08_his_dates(self):
        from supplycore.utils import his_consumption as h
        src = SimpleNamespace(name="__r3g2_src__")
        fut = (now_datetime() + timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S")
        res = h.ingest(src, {"his_record_id": "R3G2-FUT", "encounter_id": "E1", "qty": 1, "consumed_on": fut})
        self.assertEqual(res["status"], "INVALID")
        self.assertIn("tương lai", res["message"])
        frappe.db.set_single_value("SupplyCore Settings", "backdate_limit_days", 7)
        self.assertEqual(h._posting_date(add_days(nowdate(), -60)), getdate(nowdate()))
        d = getdate(add_days(nowdate(), -2))
        if not __import__("supplycore.utils.period_lock", fromlist=["locked_by"]).locked_by(d):
            self.assertEqual(h._posting_date(d), d)

    # --- R3-G2-09: vai Integration ---
    def test_09_integration_role(self):
        from supplycore.api import frontend
        from supplycore.utils import his_consumption as h
        self._as(INTEGRATION)
        out = h.queue()
        self.assertIn("rows", out)
        with self.assertRaises(frappe.PermissionError):
            frontend.stock_balance()
        frappe.set_user("Administrator")
        from supplycore.utils.guards import technical_only
        self.assertFalse(technical_only())
        self.assertTrue(technical_only(INTEGRATION))

    # --- R3-G2-10: sự cố hóa chất ---
    def test_10_chemical_incident_validation(self):
        from supplycore.utils.chemical import validate_incident
        item = frappe.db.get_value("SC Item", {"sc_is_chemical": 1}, "name")
        if not item:
            self.skipTest("không có hóa chất")
        base = dict(item=item, disposal_request=None, qty=1, injured_count=0, incident_date=now_datetime())
        validate_incident(frappe._dict(base))
        for k, v in (("qty", -1), ("injured_count", -2), ("incident_date", now_datetime() + timedelta(days=2))):
            with self.assertRaises(frappe.ValidationError, msg=k):
                validate_incident(frappe._dict({**base, k: v}))

    # --- R3-G2-11: pending_putaway kiểm vai ---
    def test_11_pending_putaway_role(self):
        from supplycore.api import frontend
        self._as(WARD)
        with self.assertRaises(frappe.PermissionError):
            frontend.pending_putaway()

    # --- R3-G2-12: phiếu nhập bị từ chối toàn bộ ---
    def test_12_invoice_no_accepted_items_message(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice import sc_purchase_invoice as m
        src = inspect.getsource(m.make_invoice_from_pr)
        self.assertIn("không chấp nhận hàng nào", src)
        # R9-G5: chọn bằng điều kiện chặt (không cố định PR của tester — tester có thể đã lập hóa đơn nháp cho PR đó):
        # PR đã ghi sổ, biên bản kiểm nhập đã ký, mọi dòng của PR có SL chấp nhận = 0, chưa có hóa đơn mua nào
        rows = frappe.db.sql("""SELECT pr.name FROM `tabSC Purchase Receipt` pr
            JOIN `tabSC Receiving Inspection Record` ir ON ir.name = pr.inspection_record AND ir.docstatus = 1
            WHERE pr.docstatus = 1 AND IFNULL(pr.qc_status, '') NOT IN ('Rejected', 'Pending', '')
              AND NOT EXISTS (SELECT 1 FROM `tabSC Purchase Invoice` pi WHERE pi.purchase_receipt = pr.name AND pi.docstatus < 2)
              AND NOT EXISTS (SELECT 1 FROM `tabSC Purchase Receipt Item` pri WHERE pri.parent = pr.name
                    AND IFNULL((SELECT SUM(it.qty_accepted) FROM `tabSC Inspection Record Item` it
                                WHERE it.parent = ir.name AND it.receipt_item = pri.name), -1) <> 0)
            ORDER BY pr.creation DESC LIMIT 1""")
        if not rows:
            self.skipTest("không có phiếu nhập bị hội đồng từ chối toàn bộ")
        with self.assertRaises(frappe.ValidationError) as cm:
            m.make_invoice_from_pr(rows[0][0])
        self.assertNotIn("MandatoryError", type(cm.exception).__name__)
        self.assertIn("không chấp nhận hàng nào", str(cm.exception))

    # --- R3-G2-13: nhãn / định dạng ---
    def test_13_labels(self):
        from supplycore.utils import stock_count
        from supplycore.utils.labels import qty_label
        self.assertEqual(qty_label(100.0), "100")
        self.assertEqual(qty_label(1234.5), "1.234,5")
        with patch.object(stock_count, "blind_warehouses_for", return_value=["Kho Chính"]):
            with self.assertRaises(frappe.PermissionError) as cm:
                stock_count.assert_not_blind("Kho Chính")
        self.assertNotIn("Kho Kho", str(cm.exception))
        from supplycore.m10_traceability.doctype.sc_recall_notice import sc_recall_notice as rn
        self.assertNotIn("SC-E-RCL-NOT-ISSUED", inspect.getsource(rn))
        import os
        app = frappe.get_app_path("supplycore", "..")
        with open(os.path.join(app, "frontend/src/App.vue")) as f:
            self.assertIn("'Tin nhắn'", f.read())
        with open(os.path.join(app, "frontend/src/modules.js")) as f:
            self.assertIn("Generated: 'Đã tạo yêu cầu vật tư'", f.read())
        with open(os.path.join(app, "frontend/src/components/ActionPanel.vue")) as f:
            self.assertIn("UX-R3-G2-13", f.read())

    # --- D4-06: duyệt thay theo ủy quyền GĐ mở thanh toán ---
    def test_d4_06_delegated_approval_counts(self):
        self._as(ACCOUNTANT)
        pi = frappe.new_doc("SC Purchase Invoice")
        pi.append("approval_log", {"action": "Duyệt", "user": ACCOUNTANT, "on_behalf_of": EXECUTIVE})
        self.assertTrue(pi._ktt_approved())
        pi2 = frappe.new_doc("SC Purchase Invoice")
        pi2.append("approval_log", {"action": "Duyệt", "user": ACCOUNTANT})
        self.assertFalse(pi2._ktt_approved())
