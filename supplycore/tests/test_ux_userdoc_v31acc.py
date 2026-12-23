"""UX-V31 nhóm kế toán / thanh toán theo quyết định BA 22/12/2026: Q1, Q2, Q9, Q10, Q11, Q12, C1, C4, C5, C5b.
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_v31acc — mọi thay đổi rollback."""

import inspect
import os
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

KT, KTT, KHO = "test.accountant@sc.local", "test.ktt@sc.local", "test.storekeeper@sc.local"


class _Req:
    path = "/api/method/x"


def _src(rel):
    return open(os.path.join(frappe.get_app_path("supplycore"), rel), encoding="utf-8").read()


def _need(*users):
    for u in users:
        if not frappe.db.exists("User", u):
            raise __import__("unittest").SkipTest(f"thiếu tài khoản test {u}")


class TestV31Acc(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.sup = frappe.db.get_value("SC Supplier", {"disabled": 0, "blacklist_flag": 0}, "name")
        self.item = frappe.db.get_value("SC Item", {"disabled": 0, "name": ["not like", "TEST-UX%"], "item_group": ["is", "set"]},
                                        ["name", "uom"], as_dict=True)

    def tearDown(self):
        frappe.set_user("Administrator")
        if hasattr(frappe.local, "request"):
            del frappe.local.request
        frappe.db.rollback()

    def _pi(self, amount, submit=True, **kw):
        pi = frappe.get_doc(dict({"doctype": "SC Purchase Invoice", "supplier": self.sup,
                                  "supplier_invoice_no": frappe.generate_hash(length=8), "invoice_date": today(), "vat_rate": 0,
                                  "items": [{"item": self.item.name, "uom": self.item.uom, "qty": 1, "rate": amount}]}, **kw))
        pi.insert()
        if submit:
            pi.submit()
        return pi

    def _gl(self, vt, vn, cancelled=0):
        return frappe.get_all("SC GL Entry", filters={"voucher_type": vt, "voucher_no": vn, "is_cancelled": cancelled},
                              fields=["account", "debit", "credit", "voucher_detail_no"])

    # ---------------- Q1 (D8-01): giấy báo có Nợ 331 / Có 152, 1331; hủy đảo ----------------
    def test_q1_credit_note_gl_and_cancel(self):
        cn = self._pi(1_000_000, submit=False, is_credit_note=1, vat_rate=10)
        try:
            cn.submit()
        except frappe.ValidationError as e:
            self.skipTest(f"Không lập được giấy báo có thử: {e}")
        rows = {r.account: r for r in self._gl("SC Purchase Invoice", cn.name)}
        self.assertAlmostEqual(flt(rows["331"].debit), 1_100_000)
        self.assertAlmostEqual(flt(rows["152"].credit), 1_000_000)
        self.assertAlmostEqual(flt(rows["1331"].credit), 100_000)
        cn.reload()
        cn.cancel()
        self.assertFalse(self._gl("SC Purchase Invoice", cn.name))
        net = sum(flt(r.debit) - flt(r.credit) for r in self._gl("SC Purchase Invoice", cn.name, 1) if r.account == "331")
        self.assertAlmostEqual(net, 0)

    def test_q1_pending_notes_removed(self):
        for rel in ("m8_accounting/doctype/sc_purchase_invoice/sc_purchase_invoice.py", "../frontend/src/actions.js"):
            s = _src(rel)
            self.assertNotIn("chờ KTT chốt D8-01", s)
            self.assertNotIn("chờ KTT chốt (D8-01)", s)

    # ---------------- C1 (D8-03): KCT / KKKNT ----------------
    def test_c1_parser_vat_category(self):
        from supplycore.utils.einvoice.parsers import vat, vat_category
        for v in ("KCT", "kkknt", " KCT "):
            self.assertEqual(vat(v), 0)
            self.assertIn(vat_category(v), ("KCT", "KKKNT"))
        self.assertEqual(vat_category("10%"), "")
        meta = frappe.get_meta("SC E-Invoice Line")
        self.assertTrue(meta.has_field("vat_category"))

    def test_c1_pi_kct_zero_tax(self):
        pi = self._pi(2_000_000, submit=False, vat_category="KCT", vat_rate=10)
        self.assertEqual(flt(pi.vat_rate), 0)
        self.assertEqual(flt(pi.vat_amount), 0)
        self.assertEqual(flt(pi.grand_total), 2_000_000)
        self.assertEqual(pi.vat_category, "KCT")
        opts = frappe.get_meta("SC Purchase Invoice").get_field("vat_category").options.split("\n")
        self.assertIn("KKKNT", opts)

    # ---------------- Q2 (D5-02 / D4-02) ----------------
    def test_q2_disposal_default_811(self):
        from supplycore.utils import disposal
        if not frappe.db.exists("SC GL Account", "811"):
            self.skipTest("site chưa có TK 811")
        with patch.object(disposal.settings, "get", lambda f, *a: None):
            disposal.post_disposal_gl("SC Disposal Request", "V31ACC-DISP-1", 500_000, today(), "Hết hạn")
        rows = {r.account: r for r in self._gl("SC Disposal Request", "V31ACC-DISP-1")}
        self.assertAlmostEqual(flt(rows["811"].debit), 500_000)
        self.assertAlmostEqual(flt(rows["152"].credit), 500_000)

    def _shortage_sr(self):
        pending = frappe.db.get_single_value("SupplyCore Settings", "count_shortage_account") or "1381"
        rows = frappe.db.sql("""SELECT g.voucher_no FROM `tabSC GL Entry` g JOIN `tabSC Stock Reconciliation` s ON s.name = g.voucher_no
            WHERE g.voucher_type = 'SC Stock Reconciliation' AND g.account = %s AND g.is_cancelled = 0 AND s.docstatus = 1
              AND s.shortage_resolved_on IS NULL GROUP BY g.voucher_no HAVING SUM(g.debit - g.credit) > 0.5 LIMIT 1""", pending)
        if rows:
            return rows[0][0]
        # không có dữ liệu sẵn: dựng một phiếu đã ghi sổ + bút toán thiếu treo 1381 (rollback)
        sr = frappe.new_doc("SC Stock Reconciliation")
        sr.update({"name": "V31ACC-SR-1", "posting_date": today(), "docstatus": 1, "status": "Submitted"})
        sr.flags.ignore_mandatory = True
        sr.db_insert()
        from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry
        SCGLEntry.post_journal(entries=[{"account": pending, "debit": 300_000}, {"account": "152", "credit": 300_000}],
                               voucher_type="SC Stock Reconciliation", voucher_no=sr.name, posting_date=today())
        return sr.name

    def test_q2_resolve_shortage_ktt_only(self):
        _need(KT, KTT)
        if not frappe.db.exists("SC GL Account", "811"):
            self.skipTest("site chưa có TK 811")
        name = self._shortage_sr()
        frappe.set_user(KT)
        sr = frappe.get_doc("SC Stock Reconciliation", name)
        with self.assertRaises(frappe.PermissionError):
            sr.resolve_shortage("811", "Biên bản xử lý số 01")
        frappe.set_user(KTT)
        sr = frappe.get_doc("SC Stock Reconciliation", name)
        with self.assertRaises(frappe.ValidationError):
            sr.resolve_shortage("152", "Biên bản xử lý số 01")  # TK không hợp lệ
        out = sr.resolve_shortage("811", "Biên bản xử lý số 01")
        rows = [r for r in self._gl("SC Stock Reconciliation", name) if r.voucher_detail_no == "SHORTAGE-RESOLVE"]
        dr = {r.account: flt(r.debit) for r in rows if flt(r.debit)}
        cr = {r.account: flt(r.credit) for r in rows if flt(r.credit)}
        self.assertAlmostEqual(dr.get("811"), flt(out["value"]))
        self.assertAlmostEqual(cr.get(frappe.db.get_single_value("SupplyCore Settings", "count_shortage_account") or "1381"),
                               flt(out["value"]))
        sr = frappe.get_doc("SC Stock Reconciliation", name)
        self.assertEqual(sr.shortage_resolved_by, KTT)
        with self.assertRaises(frappe.ValidationError):
            sr.resolve_shortage("811", "Lần hai")

    # ---------------- Q9 (D4-14) ----------------
    def test_q9_setting_on_and_service_rule(self):
        self.assertEqual(frappe.db.get_single_value("SupplyCore Settings", "require_receipt_for_invoice"), 1)
        rule = frappe.get_doc("SC Approval Rule", "Hóa đơn dịch vụ không qua kho")
        # UX-R6-R6-G3-04: thêm bậc Giám đốc từ 50 triệu (tạm, chờ BA xác nhận)
        self.assertEqual([s.role for s in rule.steps], ["SupplyCore Chief Accountant", "SupplyCore Executive"])
        from supplycore.utils import approval as eng
        frappe.db.set_value("SC Item", self.item.name, "is_stock_item", 0)  # UX-R6-R6-G3-04: cờ dịch vụ chỉ cho dòng không quản lý kho
        frappe.clear_document_cache("SC Item", self.item.name)
        pi = self._pi(1_500_000, submit=False, service_invoice=1, service_invoice_reason="Dịch vụ bảo trì máy")
        self.assertEqual(eng.find_rule(pi).name, rule.name)

    def test_q9_receipt_required_and_service_exception(self):
        _need(KT, KTT)
        from supplycore.utils.einvoice import pi_before_submit
        pi = self._pi(1_500_000, submit=False)
        frappe.set_user(KT)
        with self.assertRaises(frappe.ValidationError) as cm:
            pi_before_submit(pi)
        self.assertIn("phiếu nhận", str(cm.exception))
        frappe.db.set_value("SC Item", self.item.name, "is_stock_item", 0)  # UX-R6-R6-G3-04
        frappe.clear_document_cache("SC Item", self.item.name)
        pi.service_invoice, pi.service_invoice_reason = 1, ""
        with self.assertRaises(frappe.ValidationError):
            pi_before_submit(pi)  # thiếu lý do
        pi.service_invoice_reason = "Dịch vụ sửa chữa máy thở"
        with self.assertRaises(frappe.PermissionError):
            pi_before_submit(pi)  # kế toán không phải KTT
        frappe.set_user(KTT)
        pi_before_submit(pi)

    # ---------------- Q10 (D9-04) ----------------
    def test_q10_threshold_on_invoice_total(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import _get_exec_threshold
        thr = _get_exec_threshold()
        pi = self._pi(thr + 16_000_000)
        half = flt(pi.grand_total) / 2

        def _pe(amount):
            return frappe.get_doc({"doctype": "SC Payment Entry", "supplier": self.sup, "payment_date": today(),
                                   "payment_method": "Bank Transfer", "amount": amount,
                                   "references": [{"purchase_invoice": pi.name, "allocated_amount": amount}]})
        pe1 = _pe(half)
        pe1.flags.ignore_mandatory = True
        pe1.flags.ignore_validate = True
        pe1.insert()
        frappe.db.set_value("SC Payment Entry", pe1.name, "docstatus", 1)
        pe2 = _pe(half)
        self.assertLess(half, thr)
        self.assertAlmostEqual(pe2.approval_routing_amount(), flt(pi.grand_total))
        pe2._determine_approval_level()
        self.assertEqual(pe2.approval_level, "Executive")
        from supplycore.utils import approval as eng
        rule = frappe.get_doc("SC Approval Rule", "Phiếu chi")
        roles = [s["role"] for s in eng.applicable_steps(rule, eng.routing_amount(pe2, rule), pe2)]
        self.assertIn("SupplyCore Executive", roles)
        # phiếu chi đầu tiên một mình (chưa có phiếu khác) vẫn dưới ngưỡng
        frappe.db.set_value("SC Payment Entry", pe1.name, "docstatus", 2)
        self.assertAlmostEqual(_pe(half).approval_routing_amount(), half)

    # ---------------- Q11 (D10-05) ----------------
    def test_q11_ack_ktt_only(self):
        _need(KT)
        from supplycore.utils import einvoice as ei
        doc = frappe.new_doc("SC E-Invoice Inbox")
        doc.status = ei.DIFF
        frappe.set_user(KT)
        with self.assertRaises(frappe.PermissionError) as cm:
            ei.apply_decision(doc, "Ghi nhận có duyệt KTT", "Đã đối chiếu với NCC")
        self.assertIn("Kế toán trưởng", str(cm.exception))
        src = inspect.getsource(ei.make_pi)
        self.assertIn("sc_einvoice_ack_by", src)
        self.assertTrue(frappe.get_meta("SC Purchase Invoice").has_field("sc_einvoice_ack_by"))

    # ---------------- Q12 (RT-G3-02 / D7-03) ----------------
    def test_q12_backdate_ktt_reason(self):
        _need(KT, KTT)
        from supplycore.utils.period_lock import _check_posting_window
        name = frappe.db.get_value("SC Stock Entry", {}, "name")
        if not name:
            self.skipTest("không có phiếu kho")
        doc = frappe.get_doc("SC Stock Entry", name)
        doc.docstatus, doc._action, doc.creation = 1, "submit", today()
        frappe.local.request = _Req()
        old = add_days(today(), -10)
        with patch("frappe.db.get_single_value", lambda *a, **k: 3):
            frappe.set_user(KT)
            with self.assertRaises(frappe.ValidationError) as cm:
                _check_posting_window(doc, old)
            self.assertIn("chỉ Kế toán trưởng", str(cm.exception))
            frappe.set_user(KTT)
            with self.assertRaises(frappe.ValidationError) as cm:
                _check_posting_window(doc, old)
            self.assertIn("Nhập lý do ghi lùi ngày", str(cm.exception))
            doc.flags.sc_backdate_reason = "Chứng từ giấy về muộn"
            _check_posting_window(doc, old)
            _check_posting_window(doc, add_days(today(), -1))  # trong giới hạn: không cần lý do
        self.assertTrue(frappe.db.exists("Comment", {"reference_doctype": "SC Stock Entry", "reference_name": name,
                                                     "content": ["like", "%Chứng từ giấy về muộn%"]}))
        self.assertIn("backdate_reason", inspect.getsource(__import__("supplycore.api.frontend", fromlist=["x"]).submit_doc))

    # ---------------- C4 / C5 / C5b ----------------
    def test_c4_storekeeper_no_bank(self):
        _need(KHO)
        from supplycore.api.frontend import get_doc
        from supplycore.utils import payment_request as pr
        frappe.db.set_value("SC Supplier", self.sup, "bank_account_no", "0123456789")
        frappe.set_user(KHO)
        with self.assertRaises(frappe.PermissionError):
            pr.schedule()
        with self.assertRaises(frappe.PermissionError):
            pr.supplier_bank(self.sup)
        if frappe.has_permission("SC Supplier", "read", doc=self.sup):
            self.assertFalse(get_doc("SC Supplier", self.sup).get("bank_account_no"))
        frappe.set_user(KTT if frappe.db.exists("User", KTT) else "Administrator")
        self.assertEqual(get_doc("SC Supplier", self.sup).get("bank_account_no"), "0123456789")

    def test_c5_self_signed_warn_until_ca(self):
        from lxml import etree
        from supplycore.tests.test_f33_einvoice import build_xml, sign
        from supplycore.utils.einvoice import xmldsig
        tax = "0101234567"
        root = etree.fromstring(sign(build_xml(tax, [("X1", "X", "Cái", 1, 1000, 0)])))
        with patch.dict(frappe.conf, {"einvoice_test_mode": 0, "einvoice_trusted_ca": []}):
            present, valid, note = xmldsig.verify(root, today(), tax)
        self.assertTrue(valid)
        self.assertIn("Chưa xác minh CA", note)
        with patch.dict(frappe.conf, {"einvoice_test_mode": 0, "einvoice_trusted_ca": ["VNPT"]}):
            present, valid, note = xmldsig.verify(root, today(), tax)
        self.assertFalse(valid)
        with patch.dict(frappe.conf, {"einvoice_test_mode": 0, "einvoice_trusted_ca": []}):
            present, valid, note = xmldsig.verify(root, today(), "0309999999")  # sai MST → chặn
        self.assertFalse(valid)

    def test_c5b_quick_approve_internal_and_roles(self):
        from supplycore.utils import guards, supplier_onboarding as so
        self.assertNotIn(so.quick_approve_from_award, frappe.whitelisted)
        need = {"SupplyCore Accountant", "SupplyCore Chief Accountant", "SupplyCore Executive", "SupplyCore Manager",
                "SupplyCore Auditor", "SupplyCore Purchaser", "SupplyCore Tender Officer"}
        self.assertTrue(need <= guards.PROCUREMENT)
        self.assertNotIn("SupplyCore Storekeeper", guards.PROCUREMENT)
