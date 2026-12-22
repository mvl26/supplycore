"""Retest V3 lượt 2 nhóm G3 — R2-G3-01..12, RT-G3-10. Mọi test rollback."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today


class _Req:
    path = "/api/method/x"


class _Base(FrappeTestCase):
    def setUp(self):
        self._req = getattr(frappe.local, "request", None)

    def tearDown(self):
        frappe.local.request = self._req
        frappe.set_user("Administrator")
        frappe.db.rollback()


def _any_supplier():
    return frappe.db.get_value("SC Supplier", {}, "name")


class TestCreditNote(_Base):
    """R2-G3-01: giấy báo có (NCC hoàn tiền) đảo bút toán mua, không tăng công nợ."""

    def _cn(self):
        pi = frappe.new_doc("SC Purchase Invoice")
        pi.supplier = _any_supplier()
        pi.is_credit_note = 1
        pi.vat_rate = 8
        pi.append("items", {"item": frappe.db.get_value("SC Item", {}, "name"), "qty": 2, "rate": 15000})
        pi.name = "_t-cn"
        return pi

    def test_outstanding_negative(self):
        pi = self._cn()
        pi._compute_totals()
        self.assertEqual(flt(pi.grand_total), 32400)
        self.assertEqual(flt(pi.outstanding_amount), -32400)

    def test_gl_reversed(self):
        pi = self._cn()
        pi._compute_totals()
        got = {}
        with patch("supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry.SCGLEntry.post_journal",
                   side_effect=lambda **k: got.update(k)), \
                patch("supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice._resolve_account",
                      side_effect=lambda c: c):
            pi._post_gl_entries()
        by = {e["account"]: e for e in got["entries"]}
        self.assertEqual(flt(by["331"].get("debit")), 32400)
        self.assertEqual(flt(by["152"].get("credit")), 30000)
        self.assertEqual(flt(by["1331"].get("credit")), 2400)

    def test_credit_note_replaces_auto_draft_debit_note(self):
        """R2-G3-02: giấy báo nợ nháp tự sinh được thay bằng giấy báo có."""
        row = frappe.db.sql("""SELECT pr.name FROM `tabSC Purchase Receipt` pr
            WHERE pr.is_return = 1 AND pr.docstatus = 1 AND IFNULL(pr.credit_note, '') = '' AND IFNULL(pr.debit_note, '') = ''
              AND pr.return_against IS NOT NULL AND EXISTS (SELECT 1 FROM `tabSC Purchase Invoice` o
                WHERE o.purchase_receipt = pr.return_against AND o.docstatus = 1 AND IFNULL(o.is_debit_note, 0) = 0
                  AND IFNULL(o.is_credit_note, 0) = 0) LIMIT 1""")
        if not row:
            self.skipTest("không có phiếu trả phù hợp")
        pr = frappe.get_doc("SC Purchase Receipt", row[0][0])
        pr.flags.auto_debit = True
        if not pr.make_debit_note():
            self.skipTest("phiếu trả không cần giấy báo nợ")
        pr.reload()
        frappe.set_user("test.accountant@sc.local") if frappe.db.exists("User", "test.accountant@sc.local") else None
        dn = pr.debit_note
        cn = pr.make_credit_note()
        self.assertFalse(frappe.db.exists("SC Purchase Invoice", dn))
        self.assertTrue(frappe.db.get_value("SC Purchase Invoice", cn, "is_credit_note"))


class TestBackdateStatusChange(_Base):
    def test_status_change_flag_skips_backdate(self):
        """R2-G3-04: phiếu kho hệ thống sinh khi đổi trạng thái lô (hủy, kiểm nhập…) không bị giới hạn lùi ngày."""
        from supplycore.utils.period_lock import _check_posting_window
        u = "test.storekeeper@sc.local"
        if not frappe.db.exists("User", u):
            self.skipTest("no storekeeper")
        doc = frappe.new_doc("SC Stock Entry")
        doc.docstatus, doc._action, doc.creation = 1, "submit", today()
        frappe.local.request = _Req()
        frappe.set_user(u)
        with patch("frappe.db.get_single_value", lambda *a, **k: 3):
            with self.assertRaises(frappe.ValidationError):
                _check_posting_window(doc, add_days(today(), -10))
            doc.flags.sc_status_change = True
            _check_posting_window(doc, add_days(today(), -10))
            with self.assertRaises(frappe.ValidationError):  # ngày tương lai vẫn chặn
                _check_posting_window(doc, add_days(today(), 2))


class TestBlacklistOverridePO(_Base):
    def test_po_under_overridden_fc_allowed(self):
        """R2-G3-05: đơn mua theo đúng HĐ khung Giám đốc đã cho phép → không chặn; HĐ không cho phép → chặn."""
        from supplycore.utils.supplier_onboarding import assert_not_blacklisted
        fc = frappe.db.get_value("Framework Contract", {"docstatus": 1}, ["name", "supplier"], as_dict=True)
        if not fc:
            self.skipTest("no FC")
        frappe.db.set_value("SC Supplier", fc.supplier, "blacklist_flag", 1)
        po = frappe.new_doc("SC Purchase Order")
        po.supplier, po.framework_contract = fc.supplier, fc.name
        po.append("items", {"item": frappe.db.get_value("SC Item", {}, "name"), "qty": 1, "rate": 1})
        frappe.db.set_value("Framework Contract", fc.name, "executive_override_blacklist", 0)
        with self.assertRaises(frappe.ValidationError):
            assert_not_blacklisted(po)
        frappe.db.set_value("Framework Contract", fc.name, "executive_override_blacklist", 1)
        assert_not_blacklisted(po)
        po.framework_contract = None  # ngoài hợp đồng → vẫn chặn
        with self.assertRaises(frappe.ValidationError):
            assert_not_blacklisted(po)


class TestBankSeparation(_Base):
    def test_editor_cannot_confirm(self):
        """R2-G3-06: người đổi tài khoản ngân hàng không tự xác nhận."""
        from supplycore.utils.supplier_docs import confirm_bank
        acc, ktt = "test.accountant@sc.local", "test.ktt@sc.local"
        if not (frappe.db.exists("User", acc) and frappe.db.exists("User", ktt)):
            self.skipTest("no accountant / ktt")
        sup = _any_supplier()
        c = frappe.get_doc({"doctype": "Comment", "comment_type": "Info", "reference_doctype": "SC Supplier",
                            "reference_name": sup, "content": "Đổi tài khoản ngân hàng: A / 1 → B / 2. Chờ kế toán xác nhận."})
        c.insert(ignore_permissions=True)
        frappe.db.set_value("Comment", c.name, "owner", acc)
        frappe.set_user(acc)
        with self.assertRaises(frappe.PermissionError):
            confirm_bank(sup)
        frappe.set_user(ktt)
        self.assertTrue(confirm_bank(sup))


class TestMessagesR2(_Base):
    def test_fc_duplicate_number(self):
        """R2-G3-08: trùng số hợp đồng báo tiếng Việt."""
        fc = frappe.db.get_value("Framework Contract", {"contract_number": ["is", "set"]}, ["name", "contract_number"], as_dict=True)
        if not fc:
            self.skipTest("no FC with number")
        d = frappe.new_doc("Framework Contract")
        d.contract_number = fc.contract_number
        with self.assertRaises(frappe.UniqueValidationError) as cm:
            d._check_contract_number_unique()
        self.assertIn("đã có ở hợp đồng khung", str(cm.exception))

    def test_unc_contract_number(self):
        """R2-G3-10: nội dung UNC tạm ứng dùng số hợp đồng."""
        from supplycore.utils.payment_request import _contract_no
        fc = frappe.db.get_value("Framework Contract", {"contract_number": ["is", "set"]}, ["name", "contract_number"], as_dict=True)
        if not fc:
            self.skipTest("no FC with number")
        self.assertEqual(_contract_no(fc.name), fc.contract_number)
        self.assertEqual(_contract_no(None), "")

    def test_blockers_vietnamese(self):
        """R2-G3-12: không còn chữ "submit"."""
        from supplycore.utils.payment_request import blockers
        self.assertEqual(blockers("__none__"), ["hóa đơn chưa ghi sổ"])

    def test_expired_scope_label_vi(self):
        """R2-G3-07: tên loại chứng từ tiếng Việt."""
        from supplycore.utils.scope import _dt_label
        self.assertNotIn("SC Purchase Receipt", _dt_label("SC Purchase Receipt"))


class TestPendingPaymentEntries(_Base):
    def test_second_pending_pe_blocked(self):
        """R2-G3-11: phiếu chi khác đang chờ duyệt cho cùng hóa đơn được trừ khi trình."""
        pi = frappe.db.get_value("SC Purchase Invoice", {"docstatus": 1, "outstanding_amount": [">", 1000],
                                                         "is_debit_note": 0, "is_credit_note": 0}, ["name", "outstanding_amount"], as_dict=True)
        if not pi:
            self.skipTest("no open PI")
        pe = frappe.new_doc("SC Payment Entry")
        pe.append("references", {"purchase_invoice": pi.name, "allocated_amount": pi.outstanding_amount})
        real = frappe.db.sql

        def fake(q, *a, **k):
            if "pe.approval_status = 'Chờ duyệt'" in str(q):
                return [frappe._dict(name="SC-PE-X", allocated_amount=pi.outstanding_amount)]
            return real(q, *a, **k)

        with patch.object(frappe.db, "sql", side_effect=fake):
            with self.assertRaises(frappe.ValidationError) as cm:
                pe._check_pending_others()
        self.assertIn("đang chờ duyệt", str(cm.exception))
        pe._check_pending_others()  # không có phiếu chờ duyệt khác → qua
