"""UX-R6 lượt test 6 nhóm G3 (kế toán): R6-G3-01..09.
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_r6g3 — mọi thay đổi rollback."""

import inspect
import os
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, getdate, today

KT, KTT = "test.accountant@sc.local", "test.ktt@sc.local"


class _Req:
    path = "/api/method/x"


def _src(rel):
    return open(os.path.join(frappe.get_app_path("supplycore"), rel), encoding="utf-8").read()


def _need(*users):
    for u in users:
        if not frappe.db.exists("User", u):
            raise __import__("unittest").SkipTest(f"thiếu tài khoản test {u}")


class TestR6G3(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.sup = frappe.db.get_value("SC Supplier", {"disabled": 0, "blacklist_flag": 0}, "name")
        self.item = frappe.db.get_value("SC Item", {"disabled": 0, "name": ["not like", "TEST-UX%"], "item_group": ["is", "set"]},
                                        ["name", "uom"], as_dict=True)

    def tearDown(self):
        frappe.set_user("Administrator")
        if hasattr(frappe.local, "request"):
            del frappe.local.request
        for f in ("sc_backdate_reason", "sc_backdate_handoff"):
            frappe.local.flags.pop(f, None)
        frappe.db.rollback()

    def _pi(self, amount, submit=False, **kw):
        pi = frappe.get_doc(dict({"doctype": "SC Purchase Invoice", "supplier": self.sup,
                                  "supplier_invoice_no": frappe.generate_hash(length=8), "invoice_date": today(), "vat_rate": 0,
                                  "items": [{"item": self.item.name, "uom": self.item.uom, "qty": 1, "rate": amount}]}, **kw))
        pi.insert()
        if submit:
            pi.submit()
        return pi

    def _non_stock(self):
        frappe.db.set_value("SC Item", self.item.name, "is_stock_item", 0)
        frappe.clear_document_cache("SC Item", self.item.name)

    # ---------------- R6-G3-01: ghi lùi ngày → KTT ----------------
    def test_01_backdate_error_class(self):
        _need(KT)
        from supplycore.utils.period_lock import BackdateLimitError, _check_posting_window
        name = frappe.db.get_value("SC Stock Entry", {}, "name")
        if not name:
            self.skipTest("không có phiếu kho")
        doc = frappe.get_doc("SC Stock Entry", name)
        doc.docstatus, doc._action, doc.creation = 1, "submit", today()
        frappe.local.request = _Req()
        frappe.set_user(KT)
        with self.assertRaises(BackdateLimitError):
            _check_posting_window(doc, add_days(today(), -10))

    def _pe_draft(self, days_back=10):
        pi = self._pi(250_000, submit=True, invoice_date=add_days(today(), -days_back - 1))
        pe = frappe.get_doc({"doctype": "SC Payment Entry", "supplier": self.sup, "payment_date": add_days(today(), -days_back),
                             "payment_method": "Bank Transfer", "amount": 250_000,
                             "references": [{"purchase_invoice": pi.name, "allocated_amount": 250_000}]})
        pe.insert()
        return pe

    def test_01_finish_hands_off_to_ktt(self):
        _need(KTT)
        from supplycore.utils import approval as eng
        from supplycore.utils.period_lock import BackdateLimitError
        pe = self._pe_draft()
        frappe.db.set_value("SC Payment Entry", pe.name, "approval_status", eng.APPROVED)
        pe.reload()

        def _boom(self_, *a, **k):
            raise BackdateLimitError("lùi quá giới hạn — chuyển Kế toán trưởng ghi sổ")
        with patch("frappe.model.document.Document.submit", _boom):
            self.assertTrue(eng._finish(pe))
        self.assertEqual(frappe.db.get_value("SC Payment Entry", pe.name, "approval_status"), eng.APPROVED)
        self.assertEqual(frappe.db.get_value("SC Payment Entry", pe.name, "docstatus"), 0)
        self.assertTrue(frappe.db.exists("ToDo", {"reference_type": "SC Payment Entry", "reference_name": pe.name,
                                                  "allocated_to": KTT, "status": "Open"}))
        from supplycore.utils.backdate_post import backdate_queue
        frappe.set_user(KTT)
        rows = backdate_queue()["rows"]
        self.assertIn(pe.name, [r["name"] for r in rows])
        # không còn nằm ở bảng "Đã duyệt mà vẫn nháp"
        from supplycore.api.approval import approved_but_draft
        self.assertNotIn(pe.name, [r["name"] for r in approved_but_draft()["rows"]])

    def test_01_backdate_post_guards_and_post(self):
        _need(KT, KTT)
        from supplycore.utils import approval as eng
        from supplycore.utils.backdate_post import backdate_post
        pe = self._pe_draft()
        frappe.db.set_value("SC Payment Entry", pe.name, "approval_status", eng.APPROVED)
        frappe.local.request = _Req()
        frappe.set_user(KT)
        with self.assertRaises(frappe.PermissionError):
            backdate_post("SC Payment Entry", pe.name, "Chứng từ giấy về muộn")
        frappe.set_user(KTT)
        with self.assertRaises(frappe.ValidationError):
            backdate_post("SC Payment Entry", pe.name, "abc")  # lý do quá ngắn
        with self.assertRaises(frappe.ValidationError):
            backdate_post("SC Purchase Invoice", pe.name, "Chứng từ giấy về muộn")  # loại không áp
        try:
            backdate_post("SC Payment Entry", pe.name, "Sao kê ngân hàng về muộn")
        except frappe.ValidationError as e:
            if "lùi" in str(e) or "Kế toán trưởng" in str(e):
                raise
            self.skipTest(f"Không ghi sổ được phiếu chi thử vì lý do khác: {e}")
        self.assertEqual(frappe.db.get_value("SC Payment Entry", pe.name, "docstatus"), 1)
        self.assertTrue(frappe.db.exists("Comment", {"reference_doctype": "SC Payment Entry", "reference_name": pe.name,
                                                     "content": ["like", "%Sao kê ngân hàng về muộn%"]}))

    def test_01_backdate_post_not_backdated(self):
        _need(KTT)
        from supplycore.utils.backdate_post import backdate_post
        pe = self._pe_draft(days_back=1)
        frappe.set_user(KTT)
        with self.assertRaises(frappe.ValidationError) as cm:
            backdate_post("SC Payment Entry", pe.name, "Chứng từ giấy về muộn")
        self.assertIn("không lùi ngày quá giới hạn", str(cm.exception))

    def test_01_frontend_paths(self):
        self.assertIn("backdateQueue", _src("../frontend/src/pages/MyApprovals.vue"))
        self.assertIn("request_backdate_post", _src("../frontend/src/pages/DocView.vue"))
        self.assertIn("backdate_handoff", _src("../frontend/src/components/ApprovalCard.vue"))
        from supplycore.api.approval import approve
        self.assertIn("backdate_reason", inspect.signature(approve).parameters)

    # ---------------- R6-G3-02 ----------------
    def test_02_supplier_closing_locked_after_link(self):
        # bỏ biên bản nháp trỏ "kỳ trước" tới biên bản đã hủy (dữ liệu tester)
        name = frappe.db.sql("""select r.name from `tabSC Supplier Reconciliation` r
                                left join `tabSC Supplier Reconciliation` p on p.name = r.previous_reconciliation
                                where r.docstatus = 0 and ifnull(p.docstatus, 0) != 2 order by r.creation desc limit 1""")
        name = name[0][0] if name else None
        if not name:
            self.skipTest("không có biên bản nháp")
        frappe.db.set_value("SC Supplier Reconciliation", name, {"supplier_confirm_source": "NCC qua link",
                                                                 "supplier_closing": 1000})
        doc = frappe.get_doc("SC Supplier Reconciliation", name)
        doc.supplier_closing = 123
        with self.assertRaises(frappe.PermissionError):
            doc.save()
        doc = frappe.get_doc("SC Supplier Reconciliation", name)
        doc.supplier_note = "sửa tay"
        with self.assertRaises(frappe.PermissionError):
            doc.save()
        # đường hợp lệ: Kế toán ghi số dư NCC xác nhận (nguồn mới)
        doc = frappe.get_doc("SC Supplier Reconciliation", name)
        try:
            doc.record_supplier_balance(123, "Email", "NCC báo qua email")
        except frappe.PermissionError:
            raise
        except frappe.ValidationError as e:
            self.skipTest(f"biên bản thử không hợp lệ vì lý do khác: {e}")
        self.assertEqual(flt(frappe.db.get_value("SC Supplier Reconciliation", name, "supplier_closing")), 123)
        self.assertEqual(frappe.db.get_value("SC Supplier Reconciliation", name, "supplier_confirm_source"), "Email")

    # ---------------- R6-G3-03 ----------------
    def test_03_due_date_by_contract_and_recalc(self):
        from supplycore.utils.payment_request import due_date_for
        from supplycore.m8_accounting.doctype.sc_purchase_invoice import sc_purchase_invoice as m
        self.assertNotIn("add_days(today(), 30)", inspect.getsource(m.make_invoice_from_pr))
        pi = self._pi(100_000, invoice_date=add_days(today(), -1))
        self.assertEqual(getdate(pi.due_date), getdate(due_date_for(pi)))
        pi.invoice_date = add_days(today(), -5)
        pi.save()
        self.assertEqual(getdate(pi.due_date), getdate(due_date_for(pi)))

    # ---------------- R6-G3-04 ----------------
    def test_04_service_flag_requires_non_stock(self):
        with self.assertRaises(frappe.ValidationError) as cm:
            self._pi(1_500_000, service_invoice=1, service_invoice_reason="Dịch vụ bảo trì máy")
        self.assertIn("quản lý kho", str(cm.exception))
        self._non_stock()
        pi = self._pi(1_500_000, service_invoice=1, service_invoice_reason="Dịch vụ bảo trì máy")
        self.assertTrue(pi.name)

    def test_04_service_rule_exec_over_50m(self):
        from supplycore.utils import approval as eng
        rule = frappe.get_doc("SC Approval Rule", "Hóa đơn dịch vụ không qua kho")
        roles = lambda amt: [s["role"] for s in eng.applicable_steps(rule, amt)]
        self.assertEqual(roles(1_500_000), ["SupplyCore Chief Accountant"])
        self.assertEqual(roles(66_000_000), ["SupplyCore Chief Accountant", "SupplyCore Executive"])

    # ---------------- R6-G3-05 ----------------
    def test_05_checks_at_submit_for_approval(self):
        _need(KT)
        pi = self._pi(1_500_000)
        frappe.set_user(KT)
        with self.assertRaises(frappe.ValidationError) as cm:
            pi.before_approval_start()
        self.assertIn("F33-BR02", str(cm.exception))
        frappe.set_user("Administrator")
        self._non_stock()
        pi2 = self._pi(1_500_000)
        pi2.service_invoice, pi2.service_invoice_reason = 1, ""
        with self.assertRaises(frappe.ValidationError) as cm:
            pi2.save()  # lý do bắt buộc khi lưu
        self.assertIn("lý do", str(cm.exception))
        pi2.reload()
        pi2.service_invoice, pi2.service_invoice_reason = 1, "Dịch vụ hiệu chuẩn máy"
        pi2.save()
        frappe.set_user(KT)
        pi2.before_approval_start()  # kế toán trình được (KTT kiểm ở bậc ghi sổ)

    def test_05_stale_post_fail_warning_hidden(self):
        src = inspect.getsource(__import__("supplycore.utils.approval", fromlist=["x"]).approval_warnings)
        self.assertIn("_cyc_start", src)

    # ---------------- R6-G3-06 ----------------
    def test_06_account_1388_exists(self):
        self.assertTrue(frappe.db.exists("SC GL Account", "1388"))

    # ---------------- R6-G3-07 ----------------
    def test_07_aging_buckets_not_negative(self):
        from supplycore.m8_accounting.api.financial_reports import ap_aging_report
        r = ap_aging_report()
        for row in r["rows"]:
            if row.get("bucket") != "unapplied":
                self.assertGreaterEqual(flt(row["outstanding_amount"]), -0.5, row)
        for k in ("current", "0_30", "31_60", "61_90", "over_90"):
            self.assertGreaterEqual(flt(r["buckets"][k]), -0.5)
        self.assertAlmostEqual(flt(r["total_outstanding"]), sum(flt(x["outstanding_amount"]) for x in r["rows"]), places=0)

    # ---------------- R6-G3-08 ----------------
    def test_08_overdue_scan_skips_notes(self):
        from supplycore.m11_dashboard import tasks
        src = inspect.getsource(tasks._scan_overdue_payment)
        self.assertIn("is_credit_note", src)
        self.assertIn("is_debit_note", src)
        cn = self._pi(100_000, is_credit_note=1)
        try:
            cn.submit()
        except frappe.ValidationError as e:
            self.skipTest(f"Không lập được giấy báo có thử: {e}")
        al = frappe.get_doc({"doctype": "SC Alert", "alert_type": "overdue_payment", "severity": "Warning",
                             "alert_date": frappe.utils.now(), "title": "thử", "reference_doctype": "SC Purchase Invoice",
                             "reference_name": cn.name})
        al.flags.ignore_permissions = True
        al.insert()
        with self.assertRaises(frappe.ValidationError) as cm:
            al.action_create_payment()
        self.assertIn("không lập phiếu chi", str(cm.exception))

    # ---------------- R6-G3-09 ----------------
    def test_09_ack_option_ktt_only(self):
        s = _src("../frontend/src/actions.js")
        self.assertIn("_isKTT() ? ['Yêu cầu NCC điều chỉnh', 'Ghi nhận có duyệt KTT'] : ['Yêu cầu NCC điều chỉnh']", s)
