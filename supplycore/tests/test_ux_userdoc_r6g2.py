"""Lượt test 6 — nhóm G2 (kho, kiểm kê, lô, thu hồi): R6-G2-01..08."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

SK = "test.storekeeper@sc.local"
MGR = "test.manager@sc.local"


def _stock_with_bin():
    """(item, warehouse, batch, bin) có tồn > 0 ở kho thường; vị trí kệ còn đủ chỗ cho dòng nhập chưa xếp mới nhất."""
    r = frappe.db.sql("""SELECT sle.item, sle.warehouse, IFNULL(sle.batch, '') batch, b.name bin,
            (SELECT SUM(x.qty_change) FROM `tabSC Stock Ledger Entry` x WHERE x.item = sle.item AND x.warehouse = sle.warehouse
               AND IFNULL(x.batch, '') = IFNULL(sle.batch, '') AND x.is_cancelled = 0) qty
        FROM `tabSC Stock Ledger Entry` sle JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        JOIN `tabBin Location` b ON b.warehouse = sle.warehouse AND b.enabled = 1 AND IFNULL(b.is_quarantine, 0) = 0
             AND b.capacity_qty - IFNULL(b.current_qty, 0) >= sle.qty_change
        JOIN `tabSC Item` i ON i.name = sle.item AND IFNULL(i.sc_is_chemical, 0) = 0
        WHERE sle.is_cancelled = 0 AND sle.qty_change > 0 AND IFNULL(sle.bin_location, '') = ''
          AND IFNULL(w.sc_warehouse_role, 'Bình thường') = 'Bình thường'
        ORDER BY sle.creation DESC LIMIT 20""", as_dict=True)
    return next((x for x in r if flt(x.qty) > 1), None)


class TestUserDocR6G2(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # R6-G2-01: record_count là API (POST), hàm phụ _parse_count_qty không phải API
    def test_01_record_count_whitelisted(self):
        from supplycore.utils import stock_count
        self.assertIn(stock_count.record_count, frappe.whitelisted)
        self.assertNotIn(stock_count._parse_count_qty, frappe.whitelisted)
        frappe.is_whitelisted(stock_count.record_count)  # không ném lỗi

    # R6-G2-02: chặng nhận từ kho Đang chuyển → kiểm phạm vi kho nhận
    def test_02_receipt_leg_checks_destination_scope(self):
        transit = frappe.db.get_value("SC Warehouse", {"disabled": 0, "sc_warehouse_role": "Đang chuyển"}, "name")
        dest = frappe.db.get_value("SC Warehouse", {"disabled": 0, "sc_warehouse_role": ["in", ["Bình thường", "", None]], "is_group": 0}, "name")
        if not (transit and dest):
            self.skipTest("thiếu kho")
        se = frappe.new_doc("SC Stock Entry")
        se.update({"entry_type": "Material Transfer", "from_warehouse": transit, "to_warehouse": dest})
        seen = []
        with patch("supplycore.utils.scope.assert_warehouse_scope", side_effect=lambda wh, *a, **k: seen.append(wh)):
            se.before_submit()
        self.assertEqual(seen, [dest])
        se2 = frappe.new_doc("SC Stock Entry")
        se2.update({"entry_type": "Material Transfer", "from_warehouse": dest, "to_warehouse": transit})
        seen.clear()
        with patch("supplycore.utils.scope.assert_warehouse_scope", side_effect=lambda wh, *a, **k: seen.append(wh)):
            se2.before_submit()
        self.assertEqual(seen, [dest])  # chặng xuất vẫn kiểm kho xuất

    # R6-G2-03: xếp kệ PDA chỉ đổi vị trí, không lập phiếu nhập, không đổi tồn
    def test_03_confirm_putaway_only_assigns_bin(self):
        from supplycore.api.wms import confirm_putaway
        x = _stock_with_bin()
        if not x or not x.bin:
            self.skipTest("không có tồn + vị trí kệ")
        n_se = frappe.db.count("SC Stock Entry")
        before = flt(frappe.db.sql("""SELECT SUM(qty_change) FROM `tabSC Stock Ledger Entry` WHERE item=%s AND warehouse=%s
            AND IFNULL(batch,'')=%s AND is_cancelled=0""", (x.item, x.warehouse, x.batch))[0][0])
        sess = "QA-R6G2-03-" + frappe.generate_hash(length=6)
        try:
            r = confirm_putaway(x.item, x.warehouse, 1, bin_location=x.bin, batch_no=x.batch or None, pda_session=sess)
        except frappe.ValidationError as e:
            if any(k in str(e) for k in ("đã nằm ở vị trí", "sức chứa", "điều kiện bảo quản", "bảo quản")):
                self.skipTest(f"dữ liệu không phù hợp: {e}")
            raise
        self.assertEqual(frappe.db.count("SC Stock Entry"), n_se)
        self.assertNotIn("stock_entry", r)
        for s in r["stock_ledger_entries"]:
            self.assertEqual(frappe.db.get_value("SC Stock Ledger Entry", s, "bin_location"), x.bin)
        after = flt(frappe.db.sql("""SELECT SUM(qty_change) FROM `tabSC Stock Ledger Entry` WHERE item=%s AND warehouse=%s
            AND IFNULL(batch,'')=%s AND is_cancelled=0""", (x.item, x.warehouse, x.batch))[0][0])
        self.assertAlmostEqual(before, after)
        r2 = confirm_putaway(x.item, x.warehouse, 1, bin_location=x.bin, batch_no=x.batch or None, pda_session=sess)
        self.assertTrue(r2.get("duplicate"))
        frappe.cache().delete_value(f"sc_pda_putaway:{sess}:{x.item}:{x.batch}")

    def test_03_confirm_putaway_requires_stock(self):
        from supplycore.api.wms import confirm_putaway
        x = _stock_with_bin()
        if not x or not x.bin:
            self.skipTest("không có kho có vị trí kệ")
        with self.assertRaises(frappe.ValidationError) as cm:
            confirm_putaway(x.item, x.warehouse, 1, bin_location=x.bin, batch_no="KHONG-CO-LO-R6G2")
        self.assertIn("chưa có tồn", str(cm.exception))

    # R6-G2-05: get_list bảng con không trả dòng người đếm lần 1 trong đợt đếm mù
    def test_05_ics_item_list_hides_blind_rows(self):
        from supplycore.utils.stock_count import ics_item_query
        self.assertEqual(ics_item_query("Administrator"), "")
        row = frappe.db.sql("""SELECT i.name, i.parent FROM `tabSC ICS Item` i JOIN `tabSC Inventory Count Sheet` s
            ON s.name = i.parent WHERE s.docstatus = 0 LIMIT 1""", as_dict=True)
        if not row or not frappe.db.exists("User", SK):
            self.skipTest("không có phiếu đếm nháp")
        row = row[0]
        frappe.db.set_value("SC ICS Item", row.name, {"counted_by_1": SK, "counted_by_2": None, "needs_recount": 1},
                            update_modified=False)
        frappe.db.set_value("SC Inventory Count Sheet", row.parent, "blind_active", 1, update_modified=False)
        cond = ics_item_query(SK)
        self.assertTrue(cond)
        self.assertFalse(frappe.db.sql(f"SELECT name FROM `tabSC ICS Item` WHERE name = %s AND {cond}", row.name))
        frappe.set_user(SK)
        try:
            names = frappe.get_list("SC ICS Item", parent_doctype="SC Inventory Count Sheet",
                                    filters={"parent": row.parent}, fields=["name", "needs_recount"], pluck="name")
        except frappe.PermissionError:
            names = []
        self.assertNotIn(row.name, names)

    # R6-G2-06: thủ kho gửi duyệt phiếu điều chỉnh tồn → hiện ở "Chờ tôi duyệt" của Trưởng phòng
    def test_06_sr_request_review(self):
        from supplycore.api.approval import _pending_rows
        from supplycore.m9_stocktake.doctype.sc_stock_reconciliation.sc_stock_reconciliation import REVIEW_MARK
        x = _stock_with_bin()
        if not x or not frappe.db.exists("User", SK) or not frappe.db.exists("User", MGR):
            self.skipTest("no data")
        sr = frappe.new_doc("SC Stock Reconciliation")
        sr.warehouse = x.warehouse
        sr.append("items", {"item": x.item, "uom": frappe.db.get_value("SC Item", x.item, "uom"), "batch": x.batch or None,
                            "actual_qty": flt(x.qty)})
        sr.flags.ignore_permissions = True
        sr.insert()
        frappe.db.set_value("SC Stock Reconciliation", sr.name, "owner", SK, update_modified=False)
        sr.reload()
        frappe.set_user(SK)
        res = sr.request_review(note="QA R6-G2-06")
        self.assertGreaterEqual(res["assigned"], 1)
        frappe.set_user("Administrator")
        self.assertTrue(frappe.db.exists("ToDo", {"reference_name": sr.name, "allocated_to": MGR, "status": "Open",
                                                  "description": ["like", f"%{REVIEW_MARK}%"]}))
        rows = _pending_rows(MGR, "SC Stock Reconciliation")
        self.assertIn(sr.name, [r["name"] for r in rows])
        # người khác không gửi duyệt hộ
        frappe.set_user(MGR)
        with self.assertRaises(frappe.PermissionError):
            frappe.get_doc("SC Stock Reconciliation", sr.name).request_review()

    # R6-G2-08: câu chữ
    def test_08_texts(self):
        from supplycore.utils.guards import require
        frappe.set_user("test.ward@sc.local")
        with self.assertRaises(frappe.PermissionError) as cm:
            require({"System Manager"}, "xác nhận xếp kệ")
        self.assertIn("không được xác nhận xếp kệ", str(cm.exception))
        with self.assertRaises(frappe.PermissionError) as cm:
            require({"System Manager"}, "nhật ký thay đổi chứng từ")
        self.assertIn("không được xem nhật ký", str(cm.exception))
        frappe.set_user("Administrator")
        from supplycore.m4_wms.api.quick_stock import _resolve_bin
        b = frappe.db.get_value("Bin Location", {"enabled": 1}, ["name", "bin_code", "warehouse"], as_dict=True)
        if b and b.bin_code:
            self.assertEqual(_resolve_bin(b.bin_code, b.warehouse), b.name)
        with self.assertRaises(frappe.ValidationError) as cm:
            _resolve_bin("KHONG-CO-O-KE", None)
        self.assertIn("Không tìm thấy vị trí kệ", str(cm.exception))
        import inspect
        from supplycore.utils import urgent_request
        self.assertNotIn('"{0} {1} — kho {2}', inspect.getsource(urgent_request.notify_storekeepers))
