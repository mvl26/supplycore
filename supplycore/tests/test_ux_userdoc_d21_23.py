"""V3.1 — Đợt 21 (PDA, kiểm kê), Đợt 22 (ngưỡng tồn, khẩn), Đợt 23 (vị trí kho, nhật ký, KPI)."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_to_date, flt, now_datetime, today


def _item_wh_with_rate():
    """Vật tư + lô + kho có dòng sổ kho đơn giá > 0."""
    r = frappe.db.sql("""SELECT sle.item, sle.warehouse, sle.batch FROM `tabSC Stock Ledger Entry` sle
        JOIN `tabSC Item` i ON i.name = sle.item JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        WHERE sle.is_cancelled = 0 AND sle.valuation_rate > 0 AND i.disabled = 0
          AND w.is_group = 0 AND COALESCE(w.disabled, 0) = 0
        ORDER BY sle.creation DESC LIMIT 1""", as_dict=True)
    return r[0] if r else None


class TestUserDocD21to23(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---------------- Đợt 21 ----------------
    def test_d21_02_putaway_has_rate_and_dedup(self):
        from supplycore.api.wms import confirm_putaway, _putaway_rate
        x = _item_wh_with_rate()
        if not x:
            self.skipTest("không có dòng sổ kho có đơn giá")
        self.assertGreater(_putaway_rate(x.item, x.batch), 0)
        sess = "QA-D21-02-" + frappe.generate_hash(length=6)
        r1 = confirm_putaway(x.item, x.warehouse, 1, batch_no=x.batch, pda_session=sess)
        se = frappe.get_doc("SC Stock Entry", r1["stock_entry"])
        self.assertGreater(flt(se.items[0].valuation_rate), 0)
        r2 = confirm_putaway(x.item, x.warehouse, 1, batch_no=x.batch, pda_session=sess)
        self.assertEqual(r2["stock_entry"], r1["stock_entry"])
        self.assertTrue(r2.get("duplicate"))

    def test_d21_02_putaway_role_guard(self):
        from supplycore.api.wms import confirm_putaway
        x = _item_wh_with_rate()
        if not x or not frappe.db.exists("User", "test.ward@sc.local"):
            self.skipTest("no data")
        frappe.set_user("test.ward@sc.local")
        with self.assertRaises(frappe.PermissionError):
            confirm_putaway(x.item, x.warehouse, 1)

    def test_d21_03_count_qty_must_be_numeric(self):
        from supplycore.utils.stock_count import _parse_count_qty
        for bad in ("abc", "", "  ", None, "1e", "nan"):
            with self.assertRaises(frappe.ValidationError):
                _parse_count_qty(bad)
        self.assertEqual(_parse_count_qty("5"), 5.0)
        self.assertEqual(_parse_count_qty("2,5"), 2.5)
        self.assertEqual(_parse_count_qty(0), 0.0)

    # ---------------- Đợt 22 ----------------
    def test_d22_01_client_cannot_set_his_import(self):
        tr = frappe.new_doc("SC Transfer Request")
        tr.import_source = "HIS Import"
        tr._guard_import_source()
        self.assertEqual(tr.import_source, "Manual")
        tr2 = frappe.new_doc("SC Transfer Request")
        tr2.import_source = "HIS Import"
        tr2.flags.sc_his_import = True
        tr2._guard_import_source()
        self.assertEqual(tr2.import_source, "HIS Import")

    def test_d22_01_existing_doc_keeps_db_source(self):
        name = frappe.db.get_value("SC Transfer Request", {"import_source": ["in", ["Manual", "", None]], "docstatus": 0}, "name")
        if not name:
            self.skipTest("no draft TR")
        tr = frappe.get_doc("SC Transfer Request", name)
        tr.import_source = "HIS Import"
        tr._guard_import_source()
        self.assertNotEqual(tr.import_source, "HIS Import")

    def test_d22_01_submitter_not_recorded_as_approver(self):
        import inspect
        from supplycore.m6_transfer.doctype.sc_transfer_request.sc_transfer_request import SCTransferRequest
        src = inspect.getsource(SCTransferRequest.on_submit)
        self.assertNotIn("frappe.session.user", src)

    def test_d22_02_reorder_subtracts_on_order(self):
        from supplycore.m2_planning import tasks
        th = {"reorder_level": 10.0, "standard_order_qty": 0.0, "max_stock": 30.0, "safety_stock": 0.0, "lead_time_days": 0}
        with patch.object(tasks, "_get_current_qty", return_value=4.0), \
                patch("supplycore.m2_planning.reorder.on_order_qty", return_value=20.0):
            self.assertIsNone(tasks._candidate("X", "X", "W", th))
        with patch.object(tasks, "_get_current_qty", return_value=4.0), \
                patch("supplycore.m2_planning.reorder.on_order_qty", return_value=3.0):
            c = tasks._candidate("X", "X", "W", th)
            self.assertEqual(c["suggested_qty"], 23.0)  # max 30 − (4 tồn + 3 đang về)
            self.assertEqual(c["on_order_qty"], 3.0)

    def test_d22_02_on_order_qty_runs(self):
        from supplycore.m2_planning.reorder import on_order_qty
        r = frappe.db.sql("""SELECT i.item, COALESCE(NULLIF(i.warehouse, ''), po.to_warehouse) wh
            FROM `tabSC Purchase Order Item` i JOIN `tabSC Purchase Order` po ON po.name = i.parent
            WHERE po.docstatus = 1 AND po.status IN ('Approved', 'Sent to Supplier') AND i.qty > COALESCE(i.received_qty, 0)
              AND COALESCE(NULLIF(i.warehouse, ''), po.to_warehouse) IS NOT NULL
            LIMIT 1""", as_dict=True)
        if not r:
            self.assertEqual(on_order_qty("__x__", "__y__"), 0.0)
            return
        self.assertGreater(on_order_qty(r[0].item, r[0].wh), 0)

    def _urgent_dr(self, minutes_ago=60):
        wh = frappe.db.get_value("SC Warehouse", {"is_group": 0}, "name")
        dept = frappe.db.get_value("SC Department", {}, "name")
        d = frappe.get_doc({"doctype": "SC Dispensing Request", "purpose": "Urgent", "urgent_reason": "QA cấp cứu",
                            "request_date": today(), "department": dept, "from_warehouse": wh, "status": "Pending",
                            "sc_is_urgent": 1})
        d.name = "QA-D22-03-" + frappe.generate_hash(length=6)
        d.db_insert()
        frappe.db.set_value("SC Dispensing Request", d.name, "creation", add_to_date(now_datetime(), minutes=-minutes_ago),
                            update_modified=False)
        return d

    def test_d22_03_urgent_needs_reason(self):
        from supplycore.utils import urgent_request as ur
        d = frappe.new_doc("SC Dispensing Request")
        d.purpose = "Urgent"
        with self.assertRaises(frappe.ValidationError):
            ur.validate(d)
        d.urgent_reason = "Bệnh nhân cấp cứu"
        ur.validate(d)
        self.assertEqual(d.sc_is_urgent, 1)
        d.purpose = "Routine"
        ur.validate(d)
        self.assertEqual(d.sc_is_urgent, 0)

    def test_d22_03_notify_storekeepers(self):
        from supplycore.utils import urgent_request as ur
        u = "test.storekeeper@sc.local"
        if not frappe.db.exists("User", u):
            self.skipTest("no storekeeper")
        d = self._urgent_dr(0)
        before = frappe.db.count("Notification Log", {"for_user": u, "document_name": d.name})
        ur.notify_storekeepers(d)
        self.assertGreater(frappe.db.count("Notification Log", {"for_user": u, "document_name": d.name}), before)

    def test_d22_03_sla_alert_once(self):
        from supplycore.utils import urgent_request as ur
        d = self._urgent_dr(45)
        fresh = self._urgent_dr(5)
        res = ur.check_urgent_sla(30)
        self.assertIn(d.name, res["alerts_for"])
        self.assertNotIn(fresh.name, res["alerts_for"])
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "urgent_request_sla", "reference_name": d.name}))
        self.assertNotIn(d.name, ur.check_urgent_sla(30)["alerts_for"])

    def test_d22_03_sla_check_manager_only(self):
        from supplycore.utils import urgent_request as ur
        if not frappe.db.exists("User", "test.ward@sc.local"):
            self.skipTest("no ward")
        frappe.set_user("test.ward@sc.local")
        with self.assertRaises(frappe.PermissionError):
            ur.check_urgent_sla()

    def test_d22_03_queue_urgent_first(self):
        from supplycore.api.frontend import list_docs
        self._urgent_dr(1)
        rows = list_docs("SC Dispensing Request", fields=["name", "sc_is_urgent"], limit=5)
        self.assertTrue(rows and rows[0].sc_is_urgent == 1)

    def test_d22_03_sla_hook_declared(self):
        from supplycore import hooks
        self.assertIn("supplycore.utils.urgent_request.scheduled_check",
                      sum(hooks.scheduler_events.get("cron", {}).values(), []))

    # ---------------- Đợt 23 ----------------
    def test_d23_01_reconcile_bin_scope(self):
        from supplycore.m4_wms.api.quick_stock import reconcile_bin
        b = frappe.db.get_value("Bin Location", {}, ["name", "warehouse"], as_dict=True)
        if not b or not frappe.db.exists("User", "test.storekeeper@sc.local"):
            self.skipTest("no data")
        frappe.set_user("test.storekeeper@sc.local")
        with patch("supplycore.utils.scope.allowed_warehouses", return_value=["__other__"]):
            with self.assertRaises(frappe.PermissionError):
                reconcile_bin(b.name)

    def test_d23_01_ward_blocked(self):
        from supplycore.api.frontend import assign_bin
        from supplycore.m4_wms.api.quick_stock import reconcile_bin, reconcile_all_bins
        b = frappe.db.get_value("Bin Location", {}, "name")
        if not b or not frappe.db.exists("User", "test.ward@sc.local"):
            self.skipTest("no data")
        frappe.set_user("test.ward@sc.local")
        for fn in (lambda: assign_bin([{"sle_name": "x", "bin_location": b}]), lambda: reconcile_bin(b), reconcile_all_bins):
            with self.assertRaises(frappe.PermissionError):
                fn()

    def test_d23_01_assign_bin_logs_history(self):
        from supplycore.api.frontend import assign_bin
        r = frappe.db.sql("""SELECT sle.name, b.name bin FROM `tabSC Stock Ledger Entry` sle
            JOIN `tabBin Location` b ON b.warehouse = sle.warehouse
            JOIN `tabSC Item` i ON i.name = sle.item
            WHERE sle.is_cancelled = 0 AND sle.qty_change > 0 AND COALESCE(sle.bin_location, '') != b.name
              AND COALESCE(i.item_type, '') NOT LIKE 'Hóa chất%%'
            LIMIT 1""", as_dict=True)
        if not r:
            self.skipTest("no data")
        frappe.db.set_value("Bin Location", r[0].bin, "capacity_qty", 0)
        try:
            assign_bin([{"sle_name": r[0].name, "bin_location": r[0].bin}])
        except frappe.ValidationError:
            self.skipTest("vị trí không phù hợp điều kiện bảo quản")
        self.assertTrue(frappe.db.exists("Comment", {"reference_doctype": "Bin Location", "reference_name": r[0].bin,
                                                     "content": ["like", f"%{r[0].name}%"]}))

    def test_d23_02_backdated_issue_blocked(self):
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import _min_balance_from
        item = frappe.db.get_value("SC Item", {"disabled": 0, "is_stock_item": 1}, "name")
        batch = frappe.db.get_value("SC Batch", {"item": item}, "name")
        wh = frappe.db.sql("""SELECT w.name FROM `tabSC Warehouse` w WHERE w.is_group = 0 AND COALESCE(w.disabled, 0) = 0
            AND NOT EXISTS (SELECT 1 FROM `tabSC Stock Ledger Entry` s WHERE s.warehouse = w.name AND s.item = %s) LIMIT 1""", item)
        if not item or not wh:
            self.skipTest("no data")
        wh = wh[0][0]
        SCStockLedgerEntry.post(item=item, warehouse=wh, qty_change=10, valuation_rate=9500,
                                voucher_type="SC Stock Entry", voucher_no="QA-D23-02", batch=batch,
                                posting_date=today(), posting_time="08:00:00")
        low, _at = _min_balance_from(item, wh, None, add_days(today(), -10), "08:00:00")
        self.assertEqual(low, 0)
        self.assertIsNone(_min_balance_from(item, wh, None, today(), "09:00:00")[0])
        se = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Issue", "from_warehouse": wh,
                             "posting_date": add_days(today(), -10), "posting_time": "08:00:00",
                             "items": [{"item": item, "qty": 5, "uom": frappe.db.get_value("SC Item", item, "uom")}]})
        with self.assertRaises(frappe.ValidationError) as cm:
            se._enforce_no_negative_stock()
        self.assertIn("ngày ghi sổ", str(cm.exception))
        se.posting_date = today()
        se.posting_time = "09:00:00"
        se._enforce_no_negative_stock()  # sau ngày nhập → đủ tồn

    def test_d23_03_audit_integrity_needs_doc_read(self):
        from supplycore.m10_traceability.api.investigation import verify_audit_integrity
        pi = frappe.db.get_value("SC Purchase Invoice", {}, "name")
        u = next((x for x in ("test.warehouse@sc.local", "test.qc@sc.local", "test.pharmacy@sc.local")
                  if frappe.db.exists("User", x)), None)
        if not pi or not u:
            self.skipTest("no data")
        frappe.set_user(u)
        if frappe.has_permission("SC Purchase Invoice", "read", doc=pi):
            self.skipTest("user đọc được hóa đơn")
        with self.assertRaises(frappe.PermissionError):
            verify_audit_integrity("SC Purchase Invoice", pi)
        frappe.set_user("Administrator")
        self.assertIn("version_count", verify_audit_integrity("SC Purchase Invoice", pi))

    def test_d23_04_kpi_matches_drill(self):
        from supplycore.api.kpi import get_executive_dashboard
        res = get_executive_dashboard(period="this_month", force_refresh=1)
        self.assertEqual(res["kpis"]["low_stock_items"], len(res["low_stock_item_codes"]))
        dd = res["drill_down"]
        self.assertNotIn("30d", "".join(dd.values()))
        self.assertIn(res["period"]["from"], __import__("urllib.parse", fromlist=["unquote"]).unquote(dd["monthly_cost"]))
        ap = flt(frappe.db.sql("""SELECT COALESCE(SUM(outstanding_amount), 0) FROM `tabSC Purchase Invoice`
            WHERE docstatus = 1 AND status != 'Cancelled' AND outstanding_amount > 0""")[0][0])
        self.assertAlmostEqual(res["kpis"]["ap_outstanding"], ap, places=0)
