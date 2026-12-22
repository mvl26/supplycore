"""Retest lượt 3 nhóm G3 (+ phần G4 cùng file) — UX-R3-G3-… / UX-R3-G4-01..03, 08, 09."""
import inspect
import os

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt


def _src(rel):
    return open(os.path.join(frappe.get_app_path("supplycore"), "..", rel), encoding="utf-8").read()


def _qc_ok(pr):
    d = frappe.db.get_value("SC Purchase Receipt", pr, ["qc_required", "qc_status", "inspection_record"], as_dict=True)
    if d.qc_required and d.qc_status in (None, "", "Pending"):
        return False
    if d.qc_status == "Fail" and not (d.inspection_record and frappe.db.get_value(
            "SC Receiving Inspection Record", d.inspection_record, "docstatus") == 1):
        return False
    return d.qc_status != "Rejected"


def _partially_billed_pr():
    """Phiếu nhập đã có hóa đơn ghi sổ theo dòng nhưng còn SL chưa lập, không có hóa đơn nháp (dữ liệu site)."""
    from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import pr_remaining_qty
    rows = frappe.db.sql("""SELECT DISTINCT pri.parent FROM `tabSC PI Item` i
        JOIN `tabSC Purchase Invoice` p ON p.name = i.parent
        JOIN `tabSC Purchase Receipt Item` pri ON pri.name = i.pr_item_ref
        JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
        WHERE p.docstatus = 1 AND pr.docstatus = 1 AND pr.is_return = 0 AND IFNULL(p.is_debit_note, 0) = 0
          AND IFNULL(p.is_credit_note, 0) = 0 LIMIT 300""")
    for (pr,) in rows:
        if frappe.db.exists("SC Purchase Invoice", {"purchase_receipt": pr, "docstatus": 0}) or not _qc_ok(pr):
            continue
        rem = pr_remaining_qty(pr)
        if any(v > 1e-9 for v in rem.values()):
            return pr, rem
    return None, None


class TestR3G3SupplementaryInvoice(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_remaining_plus_billed_not_over_received(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import pr_billed_qty, pr_remaining_qty
        pr, _r = _partially_billed_pr()
        if not pr:
            self.skipTest("Không có phiếu nhập lập hóa đơn một phần")
        billed, rem = pr_billed_qty(pr), pr_remaining_qty(pr)
        for r in frappe.get_all("SC Purchase Receipt Item", filters={"parent": pr}, fields=["name", "qty"]):
            self.assertLessEqual(rem[r.name] + billed.get(r.name, 0), flt(r.qty) + 1e-6)

    def test_make_invoice_supplementary_then_returns_draft(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import make_invoice_from_pr
        pr, rem = _partially_billed_pr()
        if not pr:
            self.skipTest("Không có phiếu nhập lập hóa đơn một phần")
        name = make_invoice_from_pr(pr)
        pi = frappe.get_doc("SC Purchase Invoice", name)
        self.assertTrue(pi.items)
        for r in pi.items:
            self.assertTrue(r.pr_item_ref)
            self.assertAlmostEqual(flt(r.qty), rem[r.pr_item_ref], places=6)
        self.assertIn("bổ sung", pi.remarks or "")
        # UX-R3-G4-02: gọi lại (vd request thứ hai) → trả hóa đơn nháp đã có, không tạo thêm
        self.assertEqual(make_invoice_from_pr(pr), name)

    def test_duplicate_check_uses_locking_reads(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice import sc_purchase_invoice as m
        src = inspect.getsource(m.make_invoice_from_pr)
        self.assertIn("ORDER BY creation LIMIT 1 FOR UPDATE", src)
        self.assertIn("pr_billed_qty(pr_name, for_update=True)", src)

    def test_fetch_upstream_row_remaining(self):
        from supplycore.api.fetch_upstream import _pr_line_remaining
        pr, rem = _partially_billed_pr()
        if not pr:
            self.skipTest("Không có phiếu nhập lập hóa đơn một phần")
        frappe.local.sc_pr_remaining = {}
        for r in frappe.get_all("SC Purchase Receipt Item", filters={"parent": pr}, fields=["name", "parent", "qty"]):
            self.assertAlmostEqual(_pr_line_remaining(r), rem[r.name], places=6)

    def test_pi_schema_uses_pr_item_ref(self):
        src = _src("frontend/src/schemas.js")
        self.assertNotIn("name: 'purchase_receipt_item'", src)
        self.assertIn("name: 'pr_item_ref', label: 'Tham chiếu dòng phiếu nhập'", src)


class TestR3PaymentFlow(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_schedule_excludes_credit_and_debit_notes(self):
        from supplycore.utils.payment_request import schedule
        names = [r.name for r in schedule()]
        if not names:
            self.skipTest("Lịch thanh toán trống")
        bad = frappe.db.sql("""SELECT name FROM `tabSC Purchase Invoice` WHERE name IN %s
            AND (IFNULL(is_credit_note, 0) = 1 OR IFNULL(is_debit_note, 0) = 1)""", (tuple(names),))
        self.assertEqual(bad, ())

    def test_debit_note_credit_waits_for_request_fully_paid(self):
        """Phiếu khấu trừ tạm ứng ghi sổ trước phiếu chuyển khoản → chưa cấn giấy báo nợ vào hóa đơn."""
        from unittest.mock import patch
        from supplycore.m8_accounting.doctype.sc_payment_entry import sc_payment_entry as mod
        pe = frappe.new_doc("SC Payment Entry")
        pe.supplier = "X"
        pe.sc_payment_request = "REQ-X"
        pe.append("references", {"purchase_invoice": "PI-X", "allocated_amount": 1_300_000})
        req = frappe._dict(invoices=[frappe._dict(purchase_invoice="PI-X", amount_to_pay=2_200_000)])
        calls = []
        real_sql = frappe.db.sql

        def fake_sql(q, *a, **k):
            if "SUM(r.allocated_amount)" in q:
                return ((1_300_000,),)
            return real_sql(q, *a, **k)

        with patch("supplycore.utils.payment_request.supplier_credits", return_value={"X": {"left": 32400, "names": ["DN-X"]}}), \
                patch.object(frappe, "get_doc", side_effect=lambda *a, **k: req), \
                patch.object(frappe.db, "get_value", return_value=-32400), \
                patch.object(frappe.db, "sql", side_effect=fake_sql), \
                patch.object(mod.SCPaymentEntry, "db_set", side_effect=lambda *a, **k: calls.append(a)):
            pe._apply_debit_note_credits()
        self.assertEqual(calls, [])

    def test_request_done_when_invoices_settled(self):
        from unittest.mock import patch
        from supplycore.utils.payment_request import sync_status
        doc = frappe._dict(docstatus=1, paid_amount=2_167_600, total=2_200_000, status="Đã chi một phần",
                           request_type="Thanh toán", invoices=[frappe._dict(purchase_invoice="PI-X")])
        with patch.object(frappe.db, "get_value", return_value=0):
            sync_status(doc)
        self.assertEqual(doc.status, "Đã chi")

    def test_recheck_open_requests_blocks_duplicate(self):
        from unittest.mock import patch
        from supplycore.utils import payment_request as pr
        doc = frappe._dict(name="DNTT-B", request_type="Thanh toán",
                           invoices=[frappe._dict(purchase_invoice="PI-X", invoice_no="HD1", amount_to_pay=18000, paid_amount=0)])
        real_sql = frappe.db.sql

        def fake_sql(q, *a, **k):
            if "outstanding_amount FROM `tabSC Purchase Invoice`" in q:
                return ((18000,),)
            if "FROM `tabSC Payment Request Invoice`" in q:
                return (("DNTT-A", 18000),)
            return real_sql(q, *a, **k)

        with patch.object(frappe.db, "sql", side_effect=fake_sql):
            with self.assertRaises(frappe.ValidationError) as cm:
                pr.recheck_open_requests(doc)
        self.assertIn("DNTT-A", str(cm.exception))

    def test_request_hooks_recheck(self):
        from supplycore.m8_accounting.doctype.sc_payment_request.sc_payment_request import SCPaymentRequest
        for m in ("before_approval_start", "before_approval_step", "before_submit"):
            self.assertIn("recheck_open_requests", inspect.getsource(getattr(SCPaymentRequest, m)))

    def test_hold_reason(self):
        from supplycore.utils.payment_request import hold_reason
        self.assertIn("HĐĐT", hold_reason({"sc_match_status": "Ghi nhận có duyệt KTT", "three_way_match_status": "Match"}))
        self.assertIn("lệch đối chiếu", hold_reason({"three_way_match_status": "Mismatch"}))

    def test_messages_format(self):
        from supplycore.m8_accounting.doctype.sc_payment_entry.sc_payment_entry import SCPaymentEntry
        self.assertIn("_vnd(pending)", inspect.getsource(SCPaymentEntry._check_pending_others))
        self.assertIn('title=_("Cảnh báo số dư")', inspect.getsource(SCPaymentEntry))


class TestR3InvoiceApproval(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_delegate_approval_counts(self):
        """UX-R3-G4-01: duyệt thay GĐ theo ủy quyền (on_behalf_of) có hiệu lực như GĐ duyệt."""
        ex = frappe.db.get_value("Has Role", {"role": "SupplyCore Executive", "parenttype": "User", "parent": ["like", "test.%"]},
                                 "parent")
        mgr = "test.manager@sc.local"
        if not ex or not frappe.db.exists("User", mgr) or {"SupplyCore Executive", "SupplyCore Chief Accountant",
                                                           "System Manager"} & set(frappe.get_roles(mgr)):
            self.skipTest("Thiếu tài khoản test")
        pi = frappe.new_doc("SC Purchase Invoice")
        pi.append("approval_log", {"action": "Duyệt", "user": mgr, "on_behalf_of": ex, "step_no": 1})
        acc = "test.accountant@sc.local"
        frappe.set_user(acc if frappe.db.exists("User", acc) else "Guest")
        self.assertTrue(pi._ktt_approved())
        pi2 = frappe.new_doc("SC Purchase Invoice")
        pi2.append("approval_log", {"action": "Duyệt", "user": mgr, "step_no": 1})
        self.assertFalse(pi2._ktt_approved())

    def test_mismatch_hint_only_for_drafter(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import SCPurchaseInvoice
        src = inspect.getsource(SCPurchaseInvoice._three_way_match)
        self.assertIn('self.docstatus == 0 and self.get("approval_status") in (None, "", "Nháp", "Từ chối")', src)

    def test_release_hold_locks_and_fullname(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice import sc_purchase_invoice as m
        src = inspect.getsource(m.release_payment_hold)
        self.assertIn("FOR UPDATE", src)
        self.assertIn("get_fullname", src)
        self.assertIn("_notify_ktt_hold", inspect.getsource(m.SCPurchaseInvoice.on_submit))


class TestR3G3Misc(FrappeTestCase):
    def test_blacklist_texts(self):
        from supplycore.supplycore.doctype.sc_purchase_order import sc_purchase_order
        from supplycore.utils import supplier_onboarding
        self.assertNotIn("trong blacklist", inspect.getsource(sc_purchase_order))
        self.assertIn('"comment_type": "Info", "content": msg', inspect.getsource(supplier_onboarding.assert_not_blacklisted))

    def test_frontend_actions_and_messages(self):
        acts, api = _src("frontend/src/actions.js"), _src("frontend/src/api.js")
        self.assertIn("label: 'Mở giấy báo có'", acts)
        self.assertIn("label: 'Lập hóa đơn bổ sung'", acts)
        self.assertIn("Bạn không được phép truy cập bản ghi", api)
        self.assertIn("không được phép xóa", api)
