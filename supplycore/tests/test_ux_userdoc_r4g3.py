"""Retest lượt 4 nhóm G3 — UX-R4-G3-01..08 + xóa phiếu chi nháp. Mọi thay đổi rollback."""
import copy
import inspect
import os

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, getdate, today

PI_MOD = "supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice"


def _other_accountant(exclude=None):
    """Kế toán (không KTT / quản trị) dùng cho test — bỏ qua tài khoản người dùng thật @bv.local."""
    rows = frappe.db.sql("""SELECT DISTINCT u.name FROM `tabUser` u JOIN `tabHas Role` r ON r.parent = u.name
        WHERE u.enabled = 1 AND r.role = 'SupplyCore Accountant' AND u.name LIKE '%%@sc.local'
          AND u.name NOT IN (SELECT parent FROM `tabHas Role` WHERE role IN ('SupplyCore Chief Accountant', 'System Manager'))""",
                         pluck=True)
    rows = [u for u in rows if u != exclude]
    return rows[0] if rows else None


class TestR4G3(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---------------- R4-G3-01 ----------------
    def test_01_due_date_follows_invoice_date(self):
        from supplycore.utils.payment_request import due_date_for
        name = frappe.db.get_value("SC Purchase Invoice", {"docstatus": 1, "is_credit_note": 0, "is_debit_note": 0,
                                                          "invoice_date": ["<", add_days(today(), -3)]}, "name")
        if not name:
            self.skipTest("Không có hóa đơn mẫu")
        doc = frappe.get_doc("SC Purchase Invoice", name)
        doc.docstatus = 0
        doc.due_date = due_date_for(doc)
        before = copy.deepcopy(doc)
        doc._doc_before_save = before
        doc.invoice_date = add_days(doc.invoice_date, 1)
        doc._auto_due_date()
        self.assertEqual(getdate(doc.due_date), getdate(due_date_for(doc)))
        self.assertEqual(getdate(doc.due_date), add_days(getdate(before.due_date), 1))
        # hạn người dùng tự nhập (khác hạn tự tính) → giữ nguyên
        manual = add_days(before.due_date, 7)
        before.due_date = manual
        doc.due_date = manual
        doc.invoice_date = add_days(before.invoice_date, 1)
        doc._auto_due_date()
        self.assertEqual(getdate(doc.due_date), getdate(manual))

    # ---------------- R4-G3-02 ----------------
    def _open_cn(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import supplier_refunded
        for n in frappe.get_all("SC Purchase Invoice", filters={"docstatus": 1, "is_credit_note": 1,
                                                                "outstanding_amount": ["<", -0.5]}, pluck="name"):
            if supplier_refunded(n) < 0.5:
                return frappe.get_doc("SC Purchase Invoice", n)
        return None

    def test_02_record_supplier_refund(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice import sc_purchase_invoice as m
        from supplycore.utils.supplier_recon import balance
        cn = self._open_cn()
        if not cn:
            self.skipTest("Không có giấy báo có còn phải thu")
        amt = abs(flt(cn.outstanding_amount))
        bal0 = balance(cn.supplier, today())
        with self.assertRaises(frappe.ValidationError):
            m.record_supplier_refund(cn.name, amt + 1000, today())
        with self.assertRaises(frappe.ValidationError):
            m.record_supplier_refund(cn.name, amt, add_days(today(), 1))
        res = m.record_supplier_refund(cn.name, amt, today(), "1121", "TK 123", "NCC chuyển trả")
        self.assertAlmostEqual(flt(res["outstanding_amount"]), 0, places=2)
        self.assertAlmostEqual(m.supplier_refunded(cn.name), amt, places=2)
        # sổ 331 của NCC tăng đúng số hoàn (Có 331), bút toán cân
        self.assertAlmostEqual(balance(cn.supplier, today()) - bal0, amt, places=2)
        gl = frappe.get_all("SC GL Entry", filters={"voucher_type": "SC Purchase Invoice", "voucher_no": cn.name,
                                                    "voucher_detail_no": ["like", "REFUND-%"], "is_cancelled": 0},
                            fields=["debit", "credit"])
        self.assertAlmostEqual(sum(flt(g.debit) for g in gl), sum(flt(g.credit) for g in gl), places=2)
        # update_outstanding không trả lại số âm
        m.update_outstanding(cn.name)
        self.assertAlmostEqual(flt(frappe.db.get_value("SC Purchase Invoice", cn.name, "outstanding_amount")), 0, places=2)
        # hoàn thêm → vượt
        with self.assertRaises(frappe.ValidationError):
            m.record_supplier_refund(cn.name, 1, today())
        # đã có tiền hoàn → không hủy giấy báo có
        doc = frappe.get_doc("SC Purchase Invoice", cn.name)
        with self.assertRaises(frappe.ValidationError):
            doc.before_cancel()
        self.assertIn("D8-01", m.record_supplier_refund.__doc__)

    def test_02_refund_role(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice import sc_purchase_invoice as m
        cn = self._open_cn()
        if not cn:
            self.skipTest("Không có giấy báo có")
        user = frappe.db.sql("""SELECT u.name FROM `tabUser` u JOIN `tabHas Role` r ON r.parent = u.name
            WHERE u.enabled = 1 AND r.role = 'SupplyCore Storekeeper' AND u.name LIKE '%%@sc.local'
              AND u.name NOT IN (SELECT parent FROM `tabHas Role` WHERE role IN
                 ('SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager')) LIMIT 1""", pluck=True)
        if not user:
            self.skipTest("Không có thủ kho test")
        frappe.set_user(user[0])
        with self.assertRaises(frappe.PermissionError):
            m.record_supplier_refund(cn.name, 1, today())

    # ---------------- R4-G3-03 ----------------
    def test_03_aging_includes_credit_notes(self):
        from supplycore.m8_accounting.api.financial_reports import ap_aging_report
        from supplycore.m8_accounting.doctype.sc_purchase_invoice import sc_purchase_invoice as m
        cn = self._open_cn()
        if not cn:
            self.skipTest("Không có giấy báo có")
        rep = ap_aging_report(supplier=cn.supplier)
        row = [r for r in rep["rows"] if r["name"] == cn.name]
        self.assertTrue(row, "giấy báo có phải có trong tuổi nợ")
        self.assertLess(flt(row[0]["outstanding_amount"]), 0)
        self.assertEqual(row[0]["bucket"], "unapplied")  # UX-R6-R6-G3-07: giấy báo có chưa cấn → "Ứng trước / chưa phân bổ"
        m.record_supplier_refund(cn.name, abs(flt(cn.outstanding_amount)), today())
        rep = ap_aging_report(supplier=cn.supplier)
        self.assertFalse([r for r in rep["rows"] if r["name"] == cn.name])

    # ---------------- R4-G3-04 / 06 ----------------
    def test_04_recon_future_period_and_ktt_sign(self):
        from supplycore.utils import supplier_recon as sr
        sup = frappe.db.get_value("SC Supplier", {}, "name")
        doc = frappe.get_doc({"doctype": "SC Supplier Reconciliation", "supplier": sup,
                              "from_date": add_days(today(), -10), "to_date": add_days(today(), 5)})
        with self.assertRaises(frappe.ValidationError) as cm:
            sr.check_ready(doc)
        self.assertIn("chưa kết thúc", str(cm.exception))
        self.assertTrue(sr._can_sign("Administrator"))
        kt = _other_accountant()
        if kt:
            self.assertFalse(sr._can_sign(kt))
        src = inspect.getsource(sr.before_submit)
        self.assertIn("_can_sign", src)
        self.assertIn("check_ready", src)
        from supplycore.m8_accounting.doctype.sc_supplier_reconciliation.sc_supplier_reconciliation import \
            SCSupplierReconciliation as C
        self.assertTrue(hasattr(C, "request_sign") and hasattr(C, "before_cancel"))

    def test_04_kt_cannot_submit_recon(self):
        from supplycore.utils import supplier_recon as sr
        kt = _other_accountant()
        if not kt:
            self.skipTest("Không có kế toán test")
        sup = frappe.db.get_value("SC Supplier", {}, "name")
        doc = frappe._dict(doctype="SC Supplier Reconciliation", supplier=sup, name="x",
                           from_date=add_days(today(), -40), to_date=add_days(today(), -10), opening=0,
                           supplier_confirm_source="Bản ký scan", difference=0, difference_items=[], opening_note=None)
        frappe.set_user(kt)
        orig = sr._previous
        sr._previous = lambda d: None
        try:
            with self.assertRaises(frappe.PermissionError):
                sr.before_submit(doc)
            with self.assertRaises(frappe.PermissionError):
                sr.before_cancel(doc)
        finally:
            sr._previous = orig

    def test_06_recon_money_format(self):
        from supplycore.utils import supplier_recon as sr
        self.assertEqual(sr._vnd(-105000), "-105.000 ₫")
        src = inspect.getsource(sr)
        self.assertNotIn('"fieldtype": "Currency"', src)

    # ---------------- R4-G3-05 ----------------
    def test_05_blacklist_message(self):
        from supplycore.utils.supplier_onboarding import assert_not_blacklisted
        fc = frappe.db.get_value("Framework Contract", {"docstatus": 1}, ["name", "supplier"], as_dict=True)
        if not fc:
            self.skipTest("Không có hợp đồng khung")
        frappe.db.set_value("SC Supplier", fc.supplier, "blacklist_flag", 1, update_modified=False)
        frappe.db.set_value("Framework Contract", fc.name, "executive_override_blacklist", 0, update_modified=False)
        po = frappe.get_doc({"doctype": "SC Purchase Order", "supplier": fc.supplier, "framework_contract": fc.name,
                             "items": [{"item": "x"}]})
        with self.assertRaises(frappe.ValidationError) as cm:
            assert_not_blacklisted(po)
        msg = str(cm.exception)
        self.assertIn(fc.name, msg)
        self.assertIn("Đề nghị Giám đốc", msg)
        self.assertNotIn("Executive override", msg)
        fcd = frappe.get_doc("Framework Contract", fc.name)
        with self.assertRaises(frappe.ValidationError) as cm:
            assert_not_blacklisted(fcd)
        self.assertIn("Cho phép NCC danh sách đen", str(cm.exception))
        self.assertNotIn("Executive override", str(cm.exception))
        js = open(os.path.join(frappe.get_app_path("supplycore"), "..", "frontend", "src", "actions.js"), encoding="utf-8").read()
        self.assertIn("d.docstatus < 2 && !d.executive_override_blacklist && !!d.sc_supplier_blacklisted", js)

    # ---------------- R4-G3-07 ----------------
    def test_07_debit_note_offset_closes_return(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import update_outstanding
        rows = frappe.db.sql("""SELECT pi.name, pi.return_against_pr FROM `tabSC Purchase Invoice` pi
            JOIN `tabSC Purchase Receipt` pr ON pr.name = pi.return_against_pr
            WHERE pi.docstatus = 1 AND pi.is_debit_note = 1 AND ABS(pi.outstanding_amount) < 0.5
              AND pr.return_status IN ('Pending Supplier Response', 'Closed') LIMIT 1""", as_dict=True)
        if not rows:
            self.skipTest("Không có giấy báo nợ đã cấn hết")
        update_outstanding(rows[0].name)
        self.assertEqual(frappe.db.get_value("SC Purchase Receipt", rows[0].return_against_pr, "return_status"), "Closed")

    # ---------------- R4-G3-08 ----------------
    def test_08_duplicate_request_names_open_request(self):
        from supplycore.utils.payment_request import OPEN_EXCLUDE, create_request, schedule
        rows = frappe.db.sql("""SELECT i.purchase_invoice, r.name, r.supplier FROM `tabSC Payment Request Invoice` i
            JOIN `tabSC Payment Request` r ON r.name = i.parent JOIN `tabSC Purchase Invoice` p ON p.name = i.purchase_invoice
            WHERE r.docstatus < 2 AND r.status NOT IN %s AND IFNULL(r.approval_status, '') != 'Từ chối'
              AND i.amount_to_pay - i.paid_amount > 0 AND p.docstatus = 1 LIMIT 50""", (OPEN_EXCLUDE,), as_dict=True)
        for r in rows:
            avail = {s.name: s.available for s in schedule(r.supplier)}
            if r.purchase_invoice in avail and flt(avail[r.purchase_invoice]) <= flt(frappe.db.sql(
                    """SELECT SUM(i.amount_to_pay - i.paid_amount) FROM `tabSC Payment Request Invoice` i
                    JOIN `tabSC Payment Request` q ON q.name = i.parent WHERE i.purchase_invoice = %s AND q.docstatus < 2
                    AND q.status NOT IN %s AND IFNULL(q.approval_status, '') != 'Từ chối'""",
                    (r.purchase_invoice, OPEN_EXCLUDE))[0][0]) + 0.5:
                with self.assertRaises(frappe.ValidationError) as cm:
                    create_request(r.supplier, [r.purchase_invoice])
                self.assertIn(r.name, str(cm.exception))
                self.assertIn("₫", str(cm.exception))
                break
        else:
            self.skipTest("Không có hóa đơn nằm hết trên đề nghị đang mở")
        vue = open(os.path.join(frappe.get_app_path("supplycore"), "..", "frontend", "src", "pages", "PaymentSchedule.vue"),
                   encoding="utf-8").read()
        self.assertIn("toast.success(`Đã lập đề nghị thanh toán", vue)

    # ---------------- phiếu chi nháp: chỉ người lập xóa ----------------
    def test_pe_draft_delete_owner_only(self):
        pe = frappe.db.get_value("SC Payment Entry", {"docstatus": 0}, ["name", "owner"], as_dict=True)
        if not pe:
            self.skipTest("Không có phiếu chi nháp")
        other = _other_accountant(exclude=pe.owner)
        if not other:
            self.skipTest("Không có kế toán khác")
        doc = frappe.get_doc("SC Payment Entry", pe.name)
        frappe.set_user(other)
        with self.assertRaises(frappe.PermissionError):
            doc.on_trash()
        frappe.set_user("Administrator")
        doc.on_trash()  # quản trị xóa được
