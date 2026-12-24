"""Retest lượt 4 nhóm G4: whitelist hàm nút bấm, kiểm quyền trong hàm, HĐĐT (phân bổ lại, nhiều PO, đơn giá, chữ ký),
ngày bình luận khóa kỳ, thông báo ủy quyền, PF-25, câu lỗi ghi sổ sau duyệt."""

import json
import os
import re

import frappe
from frappe.tests.utils import FrappeTestCase

WARD = "test.ward@sc.local"
BHYT = "test.bhyt@sc.local"
AUDITOR = "test.auditor@sc.local"
EXEC = "test.executive@sc.local"

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACTIONS_JS = os.path.join(os.path.dirname(APP), "frontend", "src", "actions.js")


def _user(u):
    return frappe.db.exists("User", u)


def _actions():
    """{doctype: {method,...}} — nút gọi hàm của chứng từ (run_doc_method) trong actions.js."""
    src = open(ACTIONS_JS, encoding="utf-8").read()
    out, cur = {}, None
    for line in src.splitlines():
        m = re.match(r"^  '([^']+)': \[", line)
        if m:
            cur = m.group(1)
            continue
        if cur:
            for meth in re.findall(r"\bmethod: '([a-z_][a-z0-9_]*)'", line):
                out.setdefault(cur, set()).add(meth)
    return out


class TestUxR4G4(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _denied(self, user, fn, *a, **kw):
        if not _user(user):
            self.skipTest(f"thiếu {user}")
        frappe.set_user(user)
        try:
            with self.assertRaises(frappe.PermissionError) as cm:
                fn(*a, **kw)
            self.assertTrue(str(cm.exception).strip() or frappe.local.message_log, "lỗi quyền phải có câu báo")
        finally:
            frappe.set_user("Administrator")
            frappe.clear_messages()

    # R4-G4-01 + hồi quy: mọi nút gọi hàm của chứng từ phải là hàm whitelisted
    def test_r4g4_01_action_methods_whitelisted(self):
        from frappe.model.base_document import get_controller
        missing = []
        for dt, methods in _actions().items():
            if not frappe.db.exists("DocType", dt):
                continue
            cls = get_controller(dt)
            for m in methods:
                fn = getattr(cls, m, None)
                if fn is None:
                    continue  # nút gọi apiMethod / hàm của doctype khác — không thuộc phạm vi
                if fn not in frappe.whitelisted and getattr(fn, "__func__", fn) not in frappe.whitelisted:
                    missing.append(f"{dt}.{m}")
        self.assertEqual(missing, [], "hàm nút bấm chưa whitelist")

    def test_r4g4_01_alert_actions_whitelisted_and_need_private(self):
        from supplycore.m11_dashboard.doctype.sc_alert.sc_alert import SCAlert
        for name, fn in vars(SCAlert).items():
            if name.startswith("action_"):
                self.assertIn(fn, frappe.whitelisted, name)
        self.assertNotIn(SCAlert._need, frappe.whitelisted)

    # R4-G4-02: vai chỉ đọc không lập phiếu xuất từ yêu cầu cấp phát
    def test_r4g4_02_dr_make_stock_entry_needs_create(self):
        name = frappe.db.get_value("SC Dispensing Request", {"docstatus": 1, "stock_entry": ["is", "not set"]}, "name")
        if not name:
            self.skipTest("không có yêu cầu cấp phát đã duyệt")
        dr = frappe.get_doc("SC Dispensing Request", name)
        for u in (BHYT, WARD, AUDITOR):
            if frappe.has_permission("SC Stock Entry", "create", user=u):
                continue
            self._denied(u, dr.make_stock_entry)

    def test_r4g4_02_other_make_guards(self):
        cases = [
            ("SC Transfer Request", {"docstatus": 1}, "make_stock_entry", ()),
            ("SC Purchase Order", {"docstatus": 1}, "make_purchase_receipt", ()),
            ("SC Purchase Order", {"docstatus": 1}, "record_supplier_ack", ()),
            ("SC Purchase Receipt", {"docstatus": 1}, "make_quality_inspection", ()),
            ("SC Purchase Receipt", {"docstatus": 1, "is_return": 1}, "make_debit_note", ()),
            ("SC Purchase Receipt", {"docstatus": 1, "is_return": 1}, "send_return_notification", ()),
            ("SC Inventory Count Sheet", {"docstatus": 1}, "make_stock_reconciliation", ()),
            ("SC Alert", {"resolved": 0}, "mark_resolved", ("Acknowledged", "x")),
            ("SC Alert", {"resolved": 0}, "snooze_alert", (2, "x")),
            ("SC Alert", {"resolved": 0}, "assign_alert", ("Administrator",)),
        ]
        ran = 0
        for dt, flt, meth, args in cases:
            name = frappe.db.get_value(dt, flt, "name")
            if not name:
                continue
            doc = frappe.get_doc(dt, name)
            self._denied(AUDITOR, getattr(doc, meth), *args)
            ran += 1
        self.assertGreater(ran, 3)

    def test_r4g4_auditor_lock_user(self):
        name = frappe.db.get_value("SC Investigation Report", {}, "name")
        if not name:
            self.skipTest("không có báo cáo điều tra")
        doc = frappe.get_doc("SC Investigation Report", name)
        self._denied(AUDITOR, doc.lock_user, WARD, "x")
        self.assertTrue(frappe.db.get_value("User", WARD, "enabled"))

    def test_r4g4_12b_alert_need_vietnamese(self):
        name = frappe.db.get_value("SC Alert", {"resolved": 0}, "name")
        if not name or not _user(BHYT):
            self.skipTest("thiếu dữ liệu")
        doc = frappe.get_doc("SC Alert", name)
        frappe.set_user(BHYT)
        try:
            with self.assertRaises(frappe.PermissionError) as cm:
                doc._need(None)
            self.assertIn("Vai trò của anh/chị", str(cm.exception))
        finally:
            frappe.set_user("Administrator")

    def test_r4g4_fc_recalc_internal_still_works(self):
        from supplycore.utils.guards import called_directly
        self.assertFalse(called_directly("recalculate_used_value"))  # gọi nội bộ (không có request)
        name = frappe.db.get_value("Framework Contract", {"docstatus": 1}, "name")
        if not name:
            self.skipTest("không có HĐ khung")
        frappe.get_doc("Framework Contract", name).recalculate_used_value()

    # R3-G4-10: đơn giá HĐĐT không ",00"
    def test_r3g4_10_unit_price_format(self):
        from supplycore.utils.einvoice import _money
        self.assertEqual(_money(3600), "3.600 ₫")
        src = open(os.path.join(APP, "utils", "einvoice", "__init__.py"), encoding="utf-8").read()
        self.assertNotIn('frappe.format(ln.rate, {"fieldtype": "Currency"})', src)

    # R4-G4-03: phân bổ cũ bị hóa đơn khác lấy → phát hiện và đối chiếu lại
    def test_r4g4_03_stale_allocation_detected(self):
        from supplycore.utils import einvoice as e
        row = frappe.db.sql("""SELECT pri.name, pr.supplier FROM `tabSC Purchase Receipt Item` pri
            JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent WHERE pr.docstatus = 1 AND IFNULL(pr.is_return,0)=0
            LIMIT 1""", as_dict=True)
        if not row:
            self.skipTest("không có phiếu nhập")
        pool = {r.name: r.remaining for r in e._open_receipt_items(row[0].supplier)}
        doc = frappe._dict(matched_supplier=row[0].supplier, purchase_invoice=None,
                           lines=[frappe._dict(allocations=json.dumps([{"pr_item": row[0].name,
                                                                        "qty": pool.get(row[0].name, 0) + 1}]))])
        self.assertTrue(e._stale_alloc(doc))
        ok_alloc = [{"pr_item": k, "qty": v} for k, v in list(pool.items())[:1]]
        doc.lines = [frappe._dict(allocations=json.dumps(ok_alloc))]
        self.assertFalse(e._stale_alloc(doc))

    # R4-G4-04: nhiều PO → Chênh lệch, câu "nhiều đơn mua"
    def test_r4g4_04_multi_po_message(self):
        src = open(os.path.join(APP, "utils", "einvoice", "__init__.py"), encoding="utf-8").read()
        self.assertIn("nhiều đơn mua", src)
        self.assertIn("multi_po", src)

    # R4-G4-08: bình luận khóa kỳ dd/mm/yyyy
    def test_r4g4_08_period_comment_date(self):
        from supplycore.utils.period_lock import _d
        self.assertEqual(_d("2026-11-01"), "01/11/2026")
        src = open(os.path.join(APP, "utils", "period_lock.py"), encoding="utf-8").read()
        self.assertNotIn(".format(doc.from_date, doc.to_date)", src)

    # R4-G4-10: ủy quyền vai mình không có → họ tên + tên vai tiếng Việt
    def test_r4g4_10_delegation_message(self):
        if not _user(EXEC) or "SupplyCore Chief Accountant" in frappe.get_roles(EXEC):
            self.skipTest("thiếu GĐ test")
        frappe.set_user(EXEC)
        try:
            d = frappe.get_doc({"doctype": "SC Approval Delegation", "delegator": EXEC, "delegate": "test.ktt@sc.local",
                                "role": "SupplyCore Chief Accountant", "from_date": frappe.utils.today(),
                                "to_date": frappe.utils.add_days(frappe.utils.today(), 3), "reason": "TEST V3-R4"})
            with self.assertRaises(frappe.ValidationError) as cm:
                d.validate()
            msg = str(cm.exception)
            self.assertIn("Kế toán trưởng", msg)
            self.assertNotIn("@sc.local", msg)
        finally:
            frappe.set_user("Administrator")

    # R4-G4-11: PF-25 ký theo ngày hạch toán, có nhãn
    def test_r4g4_11_pf25_dates(self):
        src = open(os.path.join(APP, "templates", "sc_print", "pf25_purchase_invoice.html"), encoding="utf-8").read()
        self.assertIn("Ngày hạch toán", src)
        self.assertIn("doc.posting_date or doc.invoice_date) }}", src)

    # R4-G4-07: câu lỗi ghi sổ sau duyệt một lần, kỳ khóa gợi ý KTT mở kỳ
    def test_r4g4_07_post_error_single_message(self):
        from supplycore.api import approval as api
        frappe.local.flags.sc_post_error = "Kỳ 01/11/2026 – 30/11/2026 đã khóa (KY-1) — không ghi."
        frappe.local.flags.sc_post_error_text = "Chưa ghi sổ được: ... — đề nghị Kế toán trưởng mở lại kỳ"
        frappe.local.message_log = [
            {"message": "Kỳ 01/11/2026 – 30/11/2026 đã khóa (KY-1) — không ghi.", "raise_exception": 1},
            {"message": "Chưa ghi sổ được: ...", "title": "Ghi sổ không được", "indicator": "red"},
            {"message": "Lời nhắc khác"},
        ]
        name = frappe.db.get_value("SC Purchase Invoice", {}, "name")
        try:
            out = api._out("SC Purchase Invoice", name)
            self.assertIn("mở lại kỳ", out["post_error_text"])
            self.assertEqual([m["message"] for m in frappe.local.message_log], ["Lời nhắc khác"])
        finally:
            frappe.local.flags.sc_post_error = None
            frappe.local.flags.sc_post_error_text = None
            frappe.clear_messages()

    # R4-G4-09 / R4-G4-12 / R4-G4-07 (giao diện)
    def test_r4g4_frontend(self):
        root = os.path.join(os.path.dirname(APP), "frontend", "src")
        rd = lambda p: open(os.path.join(root, p), encoding="utf-8").read()
        self.assertIn("chưa xác minh CA", rd("pages/EInvoiceInbox.vue"))
        r = rd("router.js")
        self.assertIn("requireRoles", r)
        self.assertRegex(r, r"payment-schedule[^\n]*\n[^\n]*\n\s*requireRoles")
        self.assertIn("_recent", rd("stores/toast.js"))
        self.assertIn("post_error_text", rd("components/ApprovalCard.vue"))
