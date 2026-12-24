"""Retest lượt 5 nhóm G4: thao tác cảnh báo theo vai (hồi quy R4), Tạo PO khẩn, nút cảnh báo theo loại thật,
make_pr_from_po kiểm quyền, HĐĐT nhiều đơn mua, đề nghị song song, PF-25, câu báo."""

import os
import re

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import nowdate

ACC = "test.accountant@sc.local"
KTT = "test.ktt@sc.local"
STORE = "test.storekeeper@sc.local"
BUYER = "test.purchaser@sc.local"
AUDITOR = "test.auditor@sc.local"
BHYT = "test.bhyt@sc.local"

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACTIONS_JS = os.path.join(os.path.dirname(APP), "frontend", "src", "actions.js")


def _alert(alert_type, ref_dt=None, ref_name=None, assigned=None, title=None):
    d = frappe.get_doc({"doctype": "SC Alert", "alert_type": alert_type, "severity": "Warning", "alert_date": nowdate(),
                        "title": title or f"TEST R5G4 {alert_type} {frappe.generate_hash(length=6)}",
                        "reference_doctype": ref_dt, "reference_name": ref_name, "assigned_to": assigned})
    d.insert(ignore_permissions=True)
    return frappe.get_doc("SC Alert", d.name)


class TestUxR5G4(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _as(self, user):
        if not frappe.db.exists("User", user):
            self.skipTest(f"thiếu {user}")
        frappe.set_user(user)

    # R5-G4-01: vai nghiệp vụ xử lý được cảnh báo của mình; vai chỉ xem bị chặn
    def test_r5g4_01_business_roles_act_on_own_alerts(self):
        pi = frappe.db.get_value("SC Purchase Invoice", {"docstatus": 1}, "name")
        batch = frappe.db.get_value("SC Batch", {}, "name")
        po = frappe.db.get_value("SC Purchase Order", {"docstatus": 1}, "name")
        if not (pi and batch and po):
            self.skipTest("thiếu dữ liệu")
        a1 = _alert("overdue_payment", "SC Purchase Invoice", pi, assigned=ACC)
        self._as(ACC)
        frappe.get_doc("SC Alert", a1.name).mark_resolved("Acted Upon", "TEST R5G4")
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value("SC Alert", a1.name, "resolved"), 1)

        a2 = _alert("overdue_payment", "SC Purchase Invoice", pi)  # chưa giao — thuộc nghiệp vụ kế toán
        self._as(KTT)
        frappe.get_doc("SC Alert", a2.name).snooze_alert(4, "TEST R5G4")
        frappe.set_user("Administrator")

        a3 = _alert("expiring_batch", "SC Batch", batch)
        self._as(STORE)
        frappe.get_doc("SC Alert", a3.name).mark_resolved("Acknowledged")
        frappe.set_user("Administrator")

        a4 = _alert("po_no_response", "SC Purchase Order", po, assigned=BUYER)
        self._as(BUYER)
        frappe.get_doc("SC Alert", a4.name).assign_alert(BUYER, "TEST R5G4")
        frappe.set_user("Administrator")

        a5 = _alert("overdue_payment", "SC Purchase Invoice", pi)
        for u in (AUDITOR, BHYT):
            if not frappe.db.exists("User", u):
                continue
            frappe.set_user(u)
            with self.assertRaises(frappe.PermissionError):
                frappe.get_doc("SC Alert", a5.name).mark_resolved("Acknowledged")
            frappe.set_user("Administrator")
            frappe.clear_messages()

    # R5-G4-02: Tạo PO khẩn khi chưa có yêu cầu vật tư → tự lập yêu cầu vật tư + đơn mua; "Tạo MR" không đóng cảnh báo
    def test_r5g4_02_urgent_po_flow(self):
        from supplycore.tests._safe_data import urgent_po_item
        # không phụ thuộc dữ liệu tester: vật tư có NCC + hợp đồng (nếu gắn) còn đủ khối lượng, hợp lệ pháp lý
        item = urgent_po_item()
        if not item:
            self.skipTest("thiếu vật tư đặt được đơn mua khẩn")
        a = _alert("low_stock", "SC Item", item)
        r = a.action_create_purchase_order()
        self.assertTrue(frappe.db.exists("SC Purchase Order", r["po"]))
        st = frappe.db.get_value("SC Alert", a.name, ["resolved", "action_doctype"], as_dict=True)
        self.assertEqual((st.resolved, st.action_doctype), (1, "SC Purchase Order"))

        b = _alert("low_stock", "SC Item", item, title=f"TEST R5G4 low {frappe.generate_hash(length=6)}")
        mr = b.action_create_material_request()
        st = frappe.db.get_value("SC Alert", b.name, ["resolved", "action_doctype", "action_name"], as_dict=True)
        self.assertEqual((st.resolved, st.action_doctype, st.action_name), (0, "SC Material Request", mr))
        r2 = frappe.get_doc("SC Alert", b.name).action_create_purchase_order()
        self.assertIn(mr, frappe.db.get_value("SC Purchase Order", r2["po"], "remarks"))

    # UX-R10-FIX: PO khẩn gắn hợp đồng còn ĐỦ khối lượng (không gắn hợp đồng gần hết khi NCC còn hợp đồng khác)
    def test_r10_urgent_po_prefers_contract_with_qty(self):
        from unittest.mock import patch
        from frappe import _dict
        from supplycore.m11_dashboard.doctype.sc_alert.sc_alert import SCAlert
        rows = [_dict(fc="FC-A", fc_item="ROW-A", remaining_qty=2, valid_to="2027-01-01"),     # hết hạn sớm nhưng chỉ còn 2
                _dict(fc="FC-0", fc_item="ROW-0", remaining_qty=0, valid_to="2027-02-01"),     # đã hết khối lượng
                _dict(fc="FC-B", fc_item="ROW-B", remaining_qty=500, valid_to="2027-06-01"),
                _dict(fc="FC-C", fc_item="ROW-C", remaining_qty=9000, valid_to="2027-12-01")]
        with patch("supplycore.utils.contract_rows.contract_rows_for_item", return_value=rows):
            self.assertEqual(SCAlert._urgent_fc_row("X", "SUP", 240), "ROW-B")   # đủ SL, hết hạn sớm hơn trước
            self.assertEqual(SCAlert._urgent_fc_row("X", "SUP", 1), "ROW-A")     # HĐ hết hạn sớm đủ SL → vẫn ưu tiên
            self.assertEqual(SCAlert._urgent_fc_row("X", "SUP", 240, "FC-C"), "ROW-C")  # hợp đồng đã chọn (còn SL)
            self.assertEqual(SCAlert._urgent_fc_row("X", "SUP", 240, "FC-0"), "ROW-B")  # HĐ đã chọn hết SL → bỏ
            self.assertIsNone(SCAlert._urgent_fc_row("X", "SUP", 10 ** 6))      # không HĐ nào đủ → để prepare_po gợi ý
            self.assertIsNone(SCAlert._urgent_fc_row("X", None, 1))

    # R5-G4-03: nút cảnh báo lọc theo loại cảnh báo do hệ thống sinh
    def test_r5g4_03_alert_buttons_use_real_types(self):
        src = open(ACTIONS_JS, encoding="utf-8").read()
        block = src[src.index("'SC Alert': ["):src.index("'SC Alert Rule': [")]
        for fake in ("'expiring'", "'expiring_soon'", "'ap_overdue'", "'payment_due'", "'batch_fail'", "'po_overdue'"):
            self.assertNotIn(fake, block)
        self.assertIn("'expiring_batch'", block)
        self.assertIn("'overdue_payment'", block)
        self.assertIn("SupplyCore Purchaser", block)  # Tạo PO khẩn chỉ cho vai lập được đơn mua

    # R5-G4-04: make_pr_from_po kiểm quyền tạo phiếu nhập
    def test_r5g4_04_make_pr_from_po_guard(self):
        from supplycore.supplycore.doctype.sc_purchase_order.sc_purchase_order import make_pr_from_po
        po = frappe.db.get_value("SC Purchase Order", {"docstatus": 1, "status": ["not in", ["Received", "Cancelled"]]}, "name")
        if not po:
            self.skipTest("thiếu đơn mua")
        for u in (AUDITOR, ACC, BUYER):
            if not frappe.db.exists("User", u) or frappe.has_permission("SC Purchase Receipt", "create", user=u):
                continue
            frappe.set_user(u)
            with self.assertRaises(frappe.PermissionError):
                make_pr_from_po(po)
            frappe.set_user("Administrator")
            frappe.clear_messages()

    # R4-G4-04: hóa đơn nhiều đơn mua đối chiếu theo từng dòng
    def test_r4g4_04_multi_po_invoice_matches_per_line(self):
        rows = frappe.db.sql("""SELECT pri.name pri, pri.parent pr, pri.qty, pri.rate, poi.name poi, poi.parent po, poi.rate po_rate,
                pri.item, po.supplier FROM `tabSC Purchase Receipt Item` pri
            JOIN `tabSC Purchase Order Item` poi ON poi.name = pri.po_item_ref
            JOIN `tabSC Purchase Order` po ON po.name = poi.parent AND po.docstatus = 1
            JOIN `tabSC Purchase Receipt` p ON p.name = pri.parent AND p.docstatus = 1 AND p.is_return = 0
            WHERE pri.qty > 0 ORDER BY pri.creation DESC LIMIT 200""", as_dict=True)
        by_sup = {}
        for r in rows:
            by_sup.setdefault(r.supplier, {}).setdefault(r.po, r)
        pair = next((list(v.values())[:2] for v in by_sup.values() if len(v) >= 2), None)
        if not pair:
            self.skipTest("thiếu hai đơn mua cùng NCC")
        pi = frappe.new_doc("SC Purchase Invoice")
        pi.supplier, pi.purchase_order, pi.purchase_receipt = pair[0].supplier, pair[0].po, pair[0].pr
        for r in pair:
            pi.append("items", {"item": r.item, "qty": 1, "rate": r.po_rate, "po_item_ref": r.poi, "pr_item_ref": r.pri})
        pi.subtotal = sum(r.po_rate for r in pair)
        self.assertEqual(pi._ref_pos(), {pair[0].po, pair[1].po})
        pi._three_way_match()
        self.assertNotEqual(pi.three_way_match_status, "Not Applicable")

    # R4-G4-06: đọc đề nghị đang mở bằng khóa (request song song thấy đề nghị vừa ghi)
    def test_r4g4_06_open_request_query_locks(self):
        src = open(os.path.join(APP, "utils", "payment_request.py"), encoding="utf-8").read()
        seg = src[src.index("opens = frappe.db.sql"):src.index("if opens:")]
        self.assertIn("FOR UPDATE", seg)

    # R4-G4-11: PF-25 đầu phiếu ghi "Ngày hạch toán"
    def test_r4g4_11_pf25_header_label(self):
        name = frappe.db.get_value("SC Purchase Invoice", {"docstatus": 1, "is_credit_note": 0}, "name")
        if not name:
            self.skipTest("thiếu hóa đơn")
        html = frappe.get_print("SC Purchase Invoice", name, "PF-25 Hóa đơn mua", no_letterhead=1)
        hd = html[html.index('class="hd"'):html.index("<h1>")]
        self.assertIn("Ngày hạch toán:", hd)
        inv = frappe.db.get_value("SC Purchase Invoice", name, "invoice_date")
        self.assertIn(frappe.utils.formatdate(inv, "dd/MM/yyyy"), hd)

    # R5-G4-05: lời khuyên mở lại kỳ không lặp
    def test_r5g4_05_period_hint_not_repeated(self):
        from supplycore.utils import approval
        src = open(approval.__file__, encoding="utf-8").read()
        self.assertIn('if "mở lại kỳ" in msg', src)

    # R5-G4-06: API three_way_match dùng logic của hóa đơn
    def test_r5g4_06_api_three_way_match_uses_doc_logic(self):
        from supplycore.api.accounting import three_way_match
        name = frappe.db.get_value("SC Purchase Invoice", {"docstatus": 1, "purchase_order": ["is", "set"],
                                                           "is_credit_note": 0, "is_debit_note": 0}, "name")
        if not name:
            self.skipTest("thiếu hóa đơn")
        r = three_way_match(purchase_invoice=name)
        self.assertIn(r["status"], ("Match", "Mismatch", "Force Approved"))
        self.assertIn("variance_amount", r)

    # R5-G4-07: câu báo tiếng Việt
    def test_r5g4_07_vietnamese_messages(self):
        src = open(os.path.join(APP, "m9_stocktake", "doctype", "sc_inventory_count_sheet", "sc_inventory_count_sheet.py"),
                   encoding="utf-8").read()
        self.assertNotIn("không cần reconcile", src)
        csv = open(os.path.join(APP, "translations", "vi.csv"), encoding="utf-8").read()
        self.assertIn("Not allowed to change {1} after submission", csv)
        js = open(os.path.join(os.path.dirname(APP), "frontend", "src", "api.js"), encoding="utf-8").read()
        self.assertIn("after submission", js)
        self.assertTrue(re.search(r"Vai trò của anh/chị chỉ được xem cảnh báo",
                                  open(os.path.join(APP, "m11_dashboard", "doctype", "sc_alert", "sc_alert.py"),
                                       encoding="utf-8").read()))
