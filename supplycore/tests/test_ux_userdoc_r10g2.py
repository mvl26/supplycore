"""Lượt test 10 — nhóm G2 (kho, kiểm kê, lô, thu hồi): R10-G2-01..06, R9-G2-03/08 (hồi quy), HDND-D-15."""

import re
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry

INTEG = "test.integration@sc.local"


def _batch_item():
    r = frappe.db.sql("""SELECT b.item, b.name FROM `tabSC Batch` b JOIN `tabSC Item` i ON i.name = b.item
        JOIN `tabSC UOM` u ON u.name = i.uom
        WHERE i.disabled = 0 AND i.has_batch_no = 1 AND IFNULL(i.sc_is_chemical, 0) = 0 AND u.must_be_whole_number = 1
        ORDER BY b.name LIMIT 1""")
    return r[0] if r else (None, None)


class TestUserDocR10G2(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _wh(self, nbins):
        tag = frappe.generate_hash(length=6)
        wh = frappe.get_doc({"doctype": "SC Warehouse", "warehouse_name": f"QA R10G2 {tag}"}).insert(ignore_permissions=True)
        bins = [frappe.get_doc({"doctype": "Bin Location", "warehouse": wh.name, "bin_code": f"QA-R10G2-{tag}-{i}",
                                "capacity_qty": 500, "enabled": 1}).insert(ignore_permissions=True).name for i in range(nbins)]
        return wh.name, bins

    def _lot(self):
        item, batch = _batch_item()
        if not item:
            self.skipTest("không có vật tư quản lý lô")
        frappe.db.set_value("SC Batch", batch, {"qc_status": "Accepted", "blocked": 0, "disabled": 0,
                                                "sc_batch_status": "Khả dụng", "expiry_date": add_days(today(), 300)})
        return item, batch

    # ------------------------------------------------------------------
    # R10-G2-01: lô nhập lại sau khi tồn cũ đã xuất hết → ô cũ không còn tồn
    # ------------------------------------------------------------------
    def test_01_relot_old_bins_empty(self):
        from supplycore.m4_wms.doctype.bin_location.bin_location import bin_qty, lot_bin_splits
        from supplycore.api.frontend import fefo_pick_guide
        item, batch = self._lot()
        wh, (a, b, c1, c2, c3) = self._wh(5)
        old = add_days(today(), -10)
        post = lambda q, binl, d, v: SCStockLedgerEntry.post(item, wh, q, "SC Stock Entry", v, batch=batch, bin_location=binl,
                                                             valuation_rate=1000, posting_date=d)
        post(8, a, old, "QA-R10G2-1")
        post(4, b, old, "QA-R10G2-2")
        post(-12, None, add_days(today(), -5), "QA-R10G2-3")  # xuất hết, không ghi ô
        post(10, c1, today(), "QA-R10G2-4")
        post(5, c2, today(), "QA-R10G2-5")
        post(9, c3, today(), "QA-R10G2-6")
        g = lot_bin_splits(items=[item], warehouse=wh)[(item, wh, batch)]
        self.assertEqual(g["stock"], 24)
        self.assertEqual(g["bins"], {c1: 10, c2: 5, c3: 9})
        self.assertEqual(bin_qty(a), 0)
        self.assertEqual(bin_qty(b), 0)
        guide = fefo_pick_guide(item, wh, 15)
        self.assertTrue(guide["is_sufficient"])
        self.assertFalse({p.get("bin_location") for p in guide["picks"]} & {a, b})
        # xuất 12 không ghi ô → trừ lần xếp cũ nhất trước (C1 10, rồi C2 2)
        post(-12, None, today(), "QA-R10G2-7")
        g = lot_bin_splits(items=[item], warehouse=wh)[(item, wh, batch)]
        self.assertEqual(g["bins"], {c2: 3, c3: 9})
        self.assertEqual(g["unplaced"], 0)

    def test_01b_unplaced_taken_first(self):
        from supplycore.m4_wms.doctype.bin_location.bin_location import lot_bin_splits
        item, batch = self._lot()
        wh, (a,) = self._wh(1)
        SCStockLedgerEntry.post(item, wh, 6, "SC Stock Entry", "QA-R10G2-8", batch=batch, bin_location=a, valuation_rate=1000)
        SCStockLedgerEntry.post(item, wh, 4, "SC Stock Entry", "QA-R10G2-9", batch=batch, valuation_rate=1000)
        SCStockLedgerEntry.post(item, wh, -3, "SC Stock Entry", "QA-R10G2-10", batch=batch, valuation_rate=1000)
        g = lot_bin_splits(items=[item], warehouse=wh)[(item, wh, batch)]
        self.assertEqual(g["bins"], {a: 6})
        self.assertEqual(g["unplaced"], 1)

    # ------------------------------------------------------------------
    # R10-G2-02: get_suggested_batches gọi thẳng → hàng rào chung
    # ------------------------------------------------------------------
    def _fefo_stock(self):
        item, batch = self._lot()
        wh, (a,) = self._wh(1)
        SCStockLedgerEntry.post(item, wh, 9, "SC Stock Entry", "QA-R10G2-11", batch=batch, bin_location=a, valuation_rate=1000)
        return item, wh, batch, a

    def test_02a_fefo_blind_hides_suggested(self):
        from supplycore.api import fefo
        item, wh, batch, _a = self._fefo_stock()
        self.assertEqual(fefo.get_suggested_batches(item, wh, 100)["batches"][0]["suggested_qty"], 9)  # gọi nội bộ
        with patch("supplycore.api.fefo._direct_call", return_value=True), \
                patch("supplycore.utils.stock_count.blind_warehouses_for", return_value=[wh]):
            r = fefo.get_suggested_batches(item, wh, 100)
            self.assertTrue(r["hidden"])
            self.assertIsNone(r["total_available"])
            self.assertIsNone(r["shortfall"])
            self.assertTrue(all(b["available_qty"] is None and b["suggested_qty"] is None for b in r["batches"]))
            p = fefo.auto_pick_fefo(item, wh, 100)
            self.assertEqual(p["picked"], [])
            self.assertIsNone(p["shortfall"])

    def test_02b_fefo_out_of_scope_and_integration(self):
        from supplycore.api import fefo
        item, wh, _batch, _a = self._fefo_stock()
        with patch("supplycore.api.fefo._direct_call", return_value=True), \
                patch("supplycore.utils.scope.allowed_warehouses", return_value=["QA-KHO-KHAC"]):
            r = fefo.get_suggested_batches(item, wh, 5)
            self.assertEqual(r["batches"], [])
            self.assertEqual(r["shortfall"], 5)
        if frappe.db.exists("User", INTEG):
            from supplycore.utils.guards import technical_only
            frappe.set_user(INTEG)
            if technical_only():
                with patch("supplycore.api.fefo._direct_call", return_value=True):
                    self.assertRaises(frappe.PermissionError, fefo.get_suggested_batches, item, wh, 5)

    def test_02c_other_stock_endpoints_guarded(self):
        from supplycore.m4_wms.api.quick_stock import get_bin_history
        from supplycore.api.frontend import warehouse_summary
        item, wh, _batch, a = self._fefo_stock()
        self.assertTrue(get_bin_history(a))
        with patch("supplycore.utils.stock_count.blind_warehouses_for", return_value=[wh]):
            self.assertEqual(get_bin_history(a), [])
            row = next((r for r in warehouse_summary() if r.name == wh), None)
            if row:
                self.assertIsNone(row.total_qty)
            frappe.set_user("test.storekeeper@sc.local") if frappe.db.exists("User", "test.storekeeper@sc.local") else None
            if frappe.session.user != "Administrator":
                self.assertEqual(frappe.get_doc("Bin Location", a).get_current_inventory(), [])

    # ------------------------------------------------------------------
    # R9-G2-08: câu báo tiếng Việt, mã để cuối "(Mã: …)"
    # ------------------------------------------------------------------
    def test_08_messages_vietnamese_code_last(self):
        it = frappe.new_doc("SC Item")
        it.safety_stock, it.reorder_level, it.max_stock = 10, 5, 20
        with self.assertRaises(frappe.ValidationError) as cm:
            it._validate_thresholds()
        msg = str(cm.exception)
        self.assertFalse(msg.startswith("SC-E"))
        self.assertIn("(Mã: SC-E-MIN-MAX)", msg)
        import inspect
        from supplycore.m7_dispensing.doctype.sc_patient_dispensing import sc_patient_dispensing as pd
        from supplycore.supplycore.doctype.sc_stock_entry import sc_stock_entry as se
        for mod in (pd, se):
            src = inspect.getsource(mod)
            self.assertNotIn("NEGATIVE_STOCK", src)
            self.assertNotIn("recall/block", src)

    # ------------------------------------------------------------------
    # R10-G2-05: SL quá lớn ở mọi doctype SupplyCore (Par Level) → câu tiếng Việt
    # ------------------------------------------------------------------
    def test_05_qty_max_any_doctype(self):
        from supplycore import hooks
        from supplycore.utils.stock_count import check_qty_max_any
        self.assertIn("supplycore.utils.stock_count.check_qty_max_any", hooks.doc_events["*"]["validate"])
        d = frappe.new_doc("SC Cabinet Par Level")
        d.append("items", {"par_qty": 1e12, "min_qty": 1, "max_qty": 5})
        with self.assertRaises(frappe.ValidationError) as cm:
            check_qty_max_any(d)
        self.assertIn("quá lớn", str(cm.exception))
        d.items[0].par_qty = 10
        check_qty_max_any(d)  # bình thường → qua
        # doctype ngoài app (User) không bị kiểm
        check_qty_max_any(frappe.new_doc("ToDo"))

    # ------------------------------------------------------------------
    # R10-G2-04: trả NCC từ thu hồi khi chưa có hóa đơn
    # ------------------------------------------------------------------
    def test_04_recall_return_unbilled_message(self):
        from supplycore.supplycore.doctype.sc_purchase_receipt import sc_purchase_receipt as m
        ret = frappe.new_doc("SC Purchase Receipt")
        ret.name, ret.supplier, ret.is_return = "QA-R10G2-RET", None, 1
        ret.return_reason = "Thu hồi RCL-QA: lỗi"
        ret.add_comment = lambda *a, **k: None
        with patch.object(m, "return_source_receipt", return_value="QA-PR-GOC"), \
                patch.object(m, "_billed_lines", return_value=[]), patch("frappe.msgprint") as mp, \
                patch("frappe.db.sql_list", return_value=[]), \
                patch("supplycore.utils.assign.role_recipients", return_value=[]):  # R11-G4: người nhận qua role_recipients
            self.assertTrue(m._recall_return_unbilled(ret))
            msg = mp.call_args[0][0]
            self.assertIn("thu hồi", msg)
            self.assertIn("chưa có hóa đơn", msg)
            self.assertNotIn("hội đồng không chấp nhận", msg)
        with patch.object(m, "return_source_receipt", return_value="QA-PR-GOC"), \
                patch.object(m, "_billed_lines", return_value=[frappe._dict(pi="X")]):
            self.assertFalse(m._recall_return_unbilled(ret))  # đã có hóa đơn → lập giấy báo nợ như thường
        ret.return_reason = "Hàng lỗi"
        self.assertFalse(m._recall_return_unbilled(ret))

    # ------------------------------------------------------------------
    # HDND-D-15: SR gửi duyệt cho Quản lý phụ trách kho
    # ------------------------------------------------------------------
    def test_d15_sr_approvers_by_scope(self):
        from supplycore.m9_stocktake.doctype.sc_stock_reconciliation import sc_stock_reconciliation as m
        sr = frappe._dict(doctype="SC Stock Reconciliation", owner="keeper@x", warehouse="QA-KHO-1")
        sr.get = lambda k, d=None: sr[k] if k in sr else d
        with patch.object(m, "_role_users", return_value=["m1@x", "m2@x", "m3@x"]), \
                patch("supplycore.utils.batch_status.managers_of", return_value=["m2@x"]), \
                patch("frappe.get_roles", return_value=[]), \
                patch("frappe.has_permission", return_value=True):
            self.assertEqual(m.review_approvers(sr), ["m2@x"])
        with patch.object(m, "_role_users", return_value=["m1@x", "m2@x"]), \
                patch("supplycore.utils.batch_status.managers_of", return_value=["m9@x"]), \
                patch("frappe.get_roles", return_value=[]), \
                patch("frappe.has_permission", return_value=True):
            self.assertEqual(m.review_approvers(sr), ["m1@x", "m2@x"])  # người được giao không thuộc nhóm → như cũ

    def test_d15_managers_of_scoped_first(self):
        from supplycore.utils import batch_status as bs
        scopes = {"u_all@x": None, "u_k1@x": ["K1"], "u_k2@x": ["K2"]}
        with patch("supplycore.utils.urgent_request._users_with_roles", return_value=list(scopes)), \
                patch("supplycore.utils.scope.allowed_warehouses", side_effect=lambda u=None: scopes[u]), \
                patch.object(bs, "main_store", return_value=None):
            self.assertEqual(bs.managers_of("K1"), ["u_all@x", "u_k1@x"])  # HDND-C-04 giữ nguyên
            self.assertEqual(bs.managers_of("K1", scoped_first=True), ["u_k1@x"])
            self.assertEqual(bs.managers_of("K3", scoped_first=True), ["u_all@x"])

    # ------------------------------------------------------------------
    # R10-G2-03 / R10-G2-06: giao diện (mã nguồn Vue)
    # ------------------------------------------------------------------
    def test_03_06_frontend_sources(self):
        import os
        base = os.path.join(frappe.get_app_path("supplycore"), "..", "frontend", "src")
        rd = open(os.path.join(base, "components", "RelatedDocs.vue")).read()
        self.assertIn("UX-R10-G2-03", rd)
        dv = open(os.path.join(base, "pages", "DocView.vue")).read()
        self.assertTrue(re.search(r"qty\|quantity.*fmtQty", dv))
        ics = open(os.path.join(base, "components", "IcsSummaryPanel.vue")).read()
        self.assertIn("finalOf", ics)
        self.assertIn("Math.round(pct * 100) / 100", ics)

    def test_06_count_sheet_bin_codes_after_submit(self):
        from supplycore.m9_stocktake.doctype.sc_inventory_count_sheet.sc_inventory_count_sheet import SCInventoryCountSheet
        import inspect
        self.assertIn("self.docstatus < 2", inspect.getsource(SCInventoryCountSheet.as_dict))
