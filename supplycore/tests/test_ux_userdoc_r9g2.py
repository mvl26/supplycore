"""Lượt test 9 — nhóm G2 (kho, kiểm kê, lô, thu hồi): R9-G2-01..08, R7-G2-03, BUG-D4-12 (hồi quy)."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry

INTEG = "test.integration@sc.local"
WAREHOUSE = "test.warehouse@sc.local"
KEEPER = "test.storekeeper@sc.local"
MANAGER = "test.manager@sc.local"


def _item_two_batches():
    """Vật tư quản lý lô, ĐVT nguyên, có ít nhất 2 lô."""
    r = frappe.db.sql("""SELECT b.item FROM `tabSC Batch` b JOIN `tabSC Item` i ON i.name = b.item
        JOIN `tabSC UOM` u ON u.name = i.uom
        WHERE i.disabled = 0 AND i.has_batch_no = 1 AND IFNULL(i.sc_is_chemical, 0) = 0 AND u.must_be_whole_number = 1
        GROUP BY b.item HAVING COUNT(*) >= 2 LIMIT 1""")
    if not r:
        return None, []
    item = r[0][0]
    return item, frappe.get_all("SC Batch", filters={"item": item}, pluck="name", limit=2, order_by="name")


class TestUserDocR9G2(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _wh(self, nbins=1):
        tag = frappe.generate_hash(length=6)
        wh = frappe.get_doc({"doctype": "SC Warehouse", "warehouse_name": f"QA R9G2 {tag}"}).insert(ignore_permissions=True)
        bins = [frappe.get_doc({"doctype": "Bin Location", "warehouse": wh.name, "bin_code": f"QA-R9G2-{tag}-{i}",
                                "capacity_qty": 500, "enabled": 1}).insert(ignore_permissions=True).name for i in range(nbins)]
        return wh.name, bins

    def _stock(self):
        """Kho thử: lô A "Đạt có điều kiện" hạn gần (5 ở ô), lô B "Đạt" hạn xa (10)."""
        item, batches = _item_two_batches()
        if not item:
            self.skipTest("không có vật tư 2 lô")
        a, b = batches
        frappe.db.set_value("SC Batch", a, {"qc_status": "Conditional", "blocked": 0, "disabled": 0,
                                            "sc_batch_status": "Khả dụng", "expiry_date": add_days(today(), 100)})
        frappe.db.set_value("SC Batch", b, {"qc_status": "Accepted", "blocked": 0, "disabled": 0,
                                            "sc_batch_status": "Khả dụng", "expiry_date": add_days(today(), 700)})
        wh, (bn,) = self._wh()
        SCStockLedgerEntry.post(item, wh, 5, "SC Stock Entry", "QA-R9G2-A", batch=a, bin_location=bn, valuation_rate=1000)
        SCStockLedgerEntry.post(item, wh, 10, "SC Stock Entry", "QA-R9G2-B", batch=b, valuation_rate=1000)
        return item, wh, a, b, bn

    # ------------------------------------------------------------------
    # R9-G2-01: "Đạt có điều kiện" dùng được ở mọi đường FEFO / chọn lô / tự điền
    # ------------------------------------------------------------------
    def test_01a_qc_usable_definition(self):
        from supplycore.utils.batch_status import USABLE_QC, qc_usable, usable_qc_sql
        self.assertTrue(qc_usable("Conditional") and qc_usable("Accepted") and qc_usable(None) and qc_usable(""))
        self.assertFalse(qc_usable("Pending") or qc_usable("Rejected"))
        self.assertIn("Conditional", USABLE_QC)
        self.assertIn("'Conditional'", usable_qc_sql("b"))

    def test_01b_conditional_lot_in_fefo_paths(self):
        from supplycore.api.frontend import fefo_pick_guide, pd_item_autofetch, usable_batches
        item, wh, a, b, _bn = self._stock()
        g = fefo_pick_guide(item, wh, 2)
        self.assertTrue(g["is_sufficient"])
        self.assertEqual(g["picks"][0]["batch"], a)  # lô hạn gần (Có điều kiện) lấy trước
        g = fefo_pick_guide(item, wh, 15)
        self.assertTrue(g["is_sufficient"])
        self.assertEqual({p["batch"] for p in g["picks"]}, {a, b})
        self.assertEqual(usable_batches(item, wh), [a, b])
        self.assertEqual(pd_item_autofetch(item, wh)["batch"], a)
        # lô không đạt → loại
        frappe.db.set_value("SC Batch", a, "qc_status", "Rejected")
        self.assertEqual(fefo_pick_guide(item, wh, 2)["picks"][0]["batch"], b)
        self.assertEqual(usable_batches(item, wh), [b])
        self.assertEqual(pd_item_autofetch(item, wh)["batch"], b)

    # ------------------------------------------------------------------
    # R9-G2-03 + BUG-D4-12: hàng rào chung cho API tồn / ô kệ
    # ------------------------------------------------------------------
    def test_03a_blind_hides_all_stock_endpoints(self):
        from supplycore.api import frontend as fe
        from supplycore.api.wms import get_bin_inventory, lookup_bin_for_item
        from supplycore.m7_dispensing.api.dispense_helpers import check_stock_availability
        item, wh, a, _b, bn = self._stock()
        self.assertTrue(get_bin_inventory(bn))  # chưa đếm mù → có
        with patch("supplycore.utils.stock_count.blind_warehouses_for", return_value=[wh]):
            g = fe.fefo_pick_guide(item, wh, 2)
            self.assertEqual(g["picks"], [])
            self.assertTrue(g.get("hidden"))
            self.assertEqual(get_bin_inventory(bn), [])
            self.assertFalse(fe.pd_item_autofetch(item, wh).get("batch"))
            self.assertEqual(fe.pd_item_autofetch(item, wh).get("available_qty"), 0)
            self.assertEqual(fe.warehouse_stock_for_item(wh, item), [])
            self.assertEqual(fe.usable_batches(item, wh), [])
            self.assertEqual(fe.items_in_warehouse(wh), [])
            self.assertIsNone(fe.check_safety_after_transfer(wh, item, 1)["current"])
            self.assertIsNone(check_stock_availability(item, 1, wh)["available_qty"])
            self.assertIsNone(lookup_bin_for_item(item, wh)["bin_location"])
            # danh sách vị trí kệ (current_qty) không hiện kho đang đếm mù
            self.assertNotIn(bn, frappe.get_list("Bin Location", filters={"warehouse": wh}, pluck="name"))
            if frappe.db.exists("User", KEEPER):
                frappe.set_user(KEEPER)
                d = frappe.get_doc("Bin Location", bn).as_dict()
                self.assertIsNone(d.get("current_qty"))
                frappe.set_user("Administrator")
        self.assertIn(bn, frappe.get_list("Bin Location", filters={"warehouse": wh}, pluck="name"))

    def test_03b_out_of_scope_warehouse_hidden(self):
        from supplycore.api import frontend as fe
        from supplycore.api.wms import get_bin_inventory
        item, wh, _a, _b, bn = self._stock()
        with patch("supplycore.utils.scope.allowed_warehouses", return_value=["QA-KHO-KHAC"]):
            self.assertEqual(fe.fefo_pick_guide(item, wh, 2)["picks"], [])
            self.assertEqual(get_bin_inventory(bn), [])
            self.assertFalse(fe.pd_item_autofetch(item, wh).get("batch"))
            self.assertEqual(fe.usable_batches(item, wh), [])

    def test_03c_integration_account_blocked(self):
        if not frappe.db.exists("User", INTEG):
            self.skipTest("thiếu tài khoản tích hợp")
        from supplycore.api import frontend as fe
        from supplycore.api.wms import get_bin_inventory, lookup_bin_for_item, scan_barcode
        from supplycore.utils.guards import technical_only
        item, wh, _a, _b, bn = self._stock()
        frappe.set_user(INTEG)
        if not technical_only():
            self.skipTest("tài khoản tích hợp có thêm vai khác")
        for fn in (lambda: fe.fefo_pick_guide(item, wh, 1), lambda: fe.pd_item_autofetch(item, wh),
                   lambda: fe.warehouse_stock_for_item(wh, item), lambda: get_bin_inventory(bn),
                   lambda: lookup_bin_for_item(item, wh), lambda: scan_barcode(item)):
            self.assertRaises(frappe.PermissionError, fn)

    # ------------------------------------------------------------------
    # R9-G2-02 + R7-G2-03: số đếm lần 1 không lộ qua reportview (trường con), bản in, câu báo SL hỏng
    # ------------------------------------------------------------------
    def _blind_row(self):
        if not (frappe.db.exists("User", WAREHOUSE) and frappe.db.exists("User", KEEPER)):
            self.skipTest("thiếu người dùng thử")
        row = frappe.db.sql("""SELECT i.name, i.parent FROM `tabSC ICS Item` i
            JOIN `tabSC Inventory Count Sheet` s ON s.name = i.parent WHERE s.docstatus = 0 LIMIT 1""", as_dict=True)
        if not row:
            self.skipTest("không có phiếu đếm nháp")
        row = row[0]
        frappe.db.set_value("SC Inventory Count Sheet", row.parent, "blind_active", 1, update_modified=False)
        frappe.db.set_value("SC ICS Item", row.name, {"counted_by_1": KEEPER, "actual_qty": 987654, "is_counted": 1,
                                                       "counted_by_2": None, "recount_actual_qty": 0,
                                                       "needs_recount": 1}, update_modified=False)
        return row

    def test_02a_reportview_child_field_hidden(self):
        from frappe.utils import cint
        from supplycore.utils.v16_compat import install, is_v16_or_later
        if not is_v16_or_later():
            self.skipTest("bản vá Engine chỉ cho v16")
        install()
        row = self._blind_row()
        from supplycore.utils.stock_count import _is_manager
        frappe.set_user(WAREHOUSE)
        if _is_manager():
            self.skipTest("người dùng thử là quản lý")

        def read():
            try:
                return frappe.get_list("SC Inventory Count Sheet", fields=["name", "`tabSC ICS Item`.actual_qty"],
                                       filters={"name": row.parent}, limit=50)
            except frappe.PermissionError:
                return []
        vals = [flt(r.get("actual_qty")) for r in read()]
        self.assertNotIn(987654, vals)
        # đối chứng: hết đếm mù thì người này (nếu có quyền đọc phiếu) thấy số
        frappe.set_user("Administrator")
        frappe.db.set_value("SC Inventory Count Sheet", row.parent, "blind_active", 0, update_modified=False)
        frappe.set_user(WAREHOUSE)
        if cint(frappe.has_permission("SC Inventory Count Sheet", "read", doc=row.parent)):
            self.assertIn(987654, [flt(r.get("actual_qty")) for r in read()])

    def test_02b_print_and_damaged_message_hidden(self):
        row = self._blind_row()
        from supplycore.utils.stock_count import _is_manager, set_damaged
        frappe.set_user(WAREHOUSE)
        if _is_manager():
            self.skipTest("người dùng thử là quản lý")
        sh = frappe.get_doc("SC Inventory Count Sheet", row.parent)
        sh.run_method("before_print", None)
        r = next(x for x in sh.items if x.name == row.name)
        self.assertIsNone(r.actual_qty)
        self.assertIsNone(sh.total_variance_qty)
        try:
            set_damaged(row.parent, row.name, 1000000)
            msg = ""
        except frappe.ValidationError as e:
            msg = str(e)
        except Exception as e:  # sheet không thuộc đợt → câu báo khác, vẫn không được lộ số
            msg = str(e)
        self.assertNotIn("987", msg)
        self.assertNotIn("987.654", msg)

    # ------------------------------------------------------------------
    # R9-G2-04: hủy có lý do không bị coi là "Sửa sau khi ghi sổ"; gộp theo chứng từ; quy đúng người
    # ------------------------------------------------------------------
    def test_04_investigation_rules(self):
        from supplycore.m10_traceability.api import investigation as inv
        base = {"voucher_type": "SC Stock Entry", "creator": KEEPER, "creation": "2026-12-23 10:00:00",
                "modified": "2026-12-23 10:05:00", "posting_date": "2026-12-23", "remarks": "", "balance_qty": 0}
        rows = [dict(base, voucher_no="QA-SE-1", qty_change=-3, is_cancelled=1, modified_by=MANAGER),
                dict(base, voucher_no="QA-SE-1", qty_change=3, is_cancelled=1, modified_by=MANAGER),
                dict(base, voucher_no="QA-SE-2", qty_change=-2, is_cancelled=0, modified_by=MANAGER),
                dict(base, voucher_no="QA-SE-2", qty_change=-4, is_cancelled=0, modified_by=MANAGER)]
        with patch.object(inv, "get_audit_trail", return_value=rows), \
                patch.object(inv, "_detect_balance_mismatch", return_value=[]), \
                patch.object(inv, "_detect_stock_rules", return_value=[]), \
                patch.object(inv, "_has_cancel_reason", return_value=True):
            f = inv.detect_anomalies(large_qty_threshold=1000)
        mod = [x for x in f if x["finding_type"] == "Modified After Submit"]
        self.assertEqual([x["voucher_no"] for x in mod], ["QA-SE-2"])  # phiếu hủy có lý do không bị báo; SE-2 chỉ 1 dòng
        self.assertEqual(mod[0]["user_suspected"], MANAGER)  # quy cho người sửa
        self.assertIn("2 dòng sổ kho", mod[0]["evidence"])
        # hủy không lý do → quy cho người hủy (không phải người lập)
        with patch.object(inv, "get_audit_trail", return_value=rows[:2]), \
                patch.object(inv, "_detect_balance_mismatch", return_value=[]), \
                patch.object(inv, "_detect_stock_rules", return_value=[]), \
                patch.object(inv, "_has_cancel_reason", return_value=False):
            f = inv.detect_anomalies(large_qty_threshold=1000)
        c = [x for x in f if x["finding_type"] == "Cancelled Without Reason"]
        self.assertEqual(len(c), 1)
        self.assertEqual(c[0]["user_suspected"], MANAGER)

    # ------------------------------------------------------------------
    # R9-G2-05: không giảm số đã hủy dưới phiếu hủy đã ghi sổ / số đã thu khi đã lập phiếu trả NCC
    # ------------------------------------------------------------------
    def test_05_recall_floor(self):
        se = frappe.db.get_value("SC Stock Entry", {"docstatus": 1}, "name")
        item, batches = _item_two_batches()
        if not (se and item and frappe.db.get_value("User", MANAGER, "enabled")):
            self.skipTest("thiếu dữ liệu nền")
        rn = frappe.get_doc({"doctype": "SC Recall Notice", "recall_date": today(), "recall_type": "Voluntary",
                             "item": item, "batch_no": batches[0], "recall_reason": "QA R9G2",
                             "affected_items": [{"location_type": "Warehouse", "qty_dispensed": 8, "destroyed_qty": 3,
                                                 "recovered_qty": 0}]})
        rn.flags.ignore_validate = rn.flags.ignore_mandatory = rn.flags.ignore_links = True
        rn.db_insert()
        for ch in rn.affected_items:
            ch.parent, ch.parenttype, ch.parentfield = rn.name, rn.doctype, "affected_items"
            ch.db_insert()
        row = rn.affected_items[0].name
        frappe.db.set_value("SC Recall Notice", rn.name, {"docstatus": 1, "write_off_entry": se,
                                                         "write_off_entries": se, "write_off_rows": frappe.as_json({row: 3})})
        frappe.db.set_value("SC Recall Affected Item", row, "docstatus", 1)
        rn = frappe.get_doc("SC Recall Notice", rn.name)
        with self.assertRaises(frappe.ValidationError) as cm:
            rn.update_recovery(row, recovered_qty=8, destroyed_qty=0, status="Recovered")
        self.assertIn("phiếu hủy", str(cm.exception))
        out = rn.update_recovery(row, recovered_qty=5, destroyed_qty=3, status="Recovered",
                                 destruction_reason="QA hủy", destruction_witnessed_by=MANAGER)
        self.assertAlmostEqual(flt(out["outstanding_qty"]), 0)

    # ------------------------------------------------------------------
    # R9-G2-06: phiếu điều chỉnh tồn "Đã gửi duyệt" không xóa được (trừ Quản trị hệ thống)
    # ------------------------------------------------------------------
    def test_06_sr_review_requested_not_deletable(self):
        from supplycore.m9_stocktake.doctype.sc_stock_reconciliation.sc_stock_reconciliation import REVIEW_STATUS
        if not frappe.db.exists("User", MANAGER):
            self.skipTest("thiếu người dùng thử")
        sr = frappe.new_doc("SC Stock Reconciliation")
        sr.name, sr.status = "QA-SR-R9G2", REVIEW_STATUS
        frappe.set_user(MANAGER)
        if "System Manager" in frappe.get_roles():
            self.skipTest("người dùng thử là quản trị")
        with self.assertRaises(frappe.ValidationError) as cm:
            sr.on_trash()
        self.assertIn("Rút lại để sửa", str(cm.exception))
        sr.status = "Draft"
        sr.on_trash()  # nháp → xóa được

    # ------------------------------------------------------------------
    # R9-G2-07: ĐVT nguyên chặn số lẻ ở xếp kệ / nhập đếm
    # ------------------------------------------------------------------
    def test_07_whole_uom(self):
        from supplycore.api.wms import confirm_putaway
        from supplycore.m4_wms.doctype.bin_location.bin_location import assert_whole_qty
        from supplycore.utils.stock_count import _assert_whole_count
        item, wh, a, _b, bn = self._stock()
        with self.assertRaises(frappe.ValidationError) as cm:
            assert_whole_qty(item, 2.5, "Số lượng xếp kệ")
        self.assertIn("2,5", str(cm.exception))
        self.assertIn("số nguyên", str(cm.exception))
        assert_whole_qty(item, 3)
        self.assertRaises(frappe.ValidationError, lambda: _assert_whole_count(item, 1.5, "Số đếm"))
        with self.assertRaises(frappe.ValidationError) as cm:
            confirm_putaway(item, wh, 2.5, bin_location=bn, batch_no=a)
        self.assertIn("số nguyên", str(cm.exception))

    # ------------------------------------------------------------------
    # R9-G2-08 + R8-G2-07: câu chữ / hiển thị
    # ------------------------------------------------------------------
    def test_08a_people_label(self):
        from supplycore.utils.labels import people_label
        with patch("frappe.utils.get_fullname", side_effect=lambda u: {"a@x": "Test (UX)", "b@x": "Test (UX)",
                                                                       "c@x": "Nguyễn Văn C"}.get(u, u)):
            self.assertEqual(people_label(["a@x", "b@x", "c@x"]), "Test (UX) (a@x), Test (UX) (b@x), Nguyễn Văn C")

    def test_08b_count_sheet_print_data(self):
        item, wh, a, b, bn = self._stock()
        sh = frappe.new_doc("SC Inventory Count Sheet")
        sh.warehouse, sh.count_date = wh, "2026-12-23"
        sh.append("items", {"item": item, "batch": a})
        sh.append("items", {"item": item, "batch": b})
        d = sh.get_count_sheet_print_data()
        self.assertEqual(d["count_date"], "23/12/2026")
        code = frappe.db.get_value("Bin Location", bn, "bin_code")
        self.assertEqual(d["items"][0]["bin_location"], code)
        self.assertEqual(d["items"][1]["bin_location"], "")  # lô B chưa xếp ô

    def test_08c_pd_message_decimal_comma(self):
        from supplycore.utils.printing import fmt_qty
        self.assertEqual(fmt_qty(15.5), "15,5")
        src = open(frappe.get_app_path("supplycore", "m7_dispensing", "doctype", "sc_patient_dispensing",
                                       "sc_patient_dispensing.py"), encoding="utf-8").read()
        self.assertIn("UX-R9-G2-08: 15,5", src)
