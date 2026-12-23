"""Retest lượt 5 nhóm G3 — UX-R5-G3-01..06 + R4-G3-05 phần còn lại. Mọi thay đổi rollback."""
import inspect
import os

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.tests.test_ux_userdoc_r4g3 import _other_accountant


def _test_ktt():
    """Kế toán trưởng test (@sc.local) — không dùng tài khoản người dùng thật."""
    rows = frappe.db.sql("""SELECT DISTINCT u.name FROM `tabUser` u JOIN `tabHas Role` r ON r.parent = u.name
        WHERE u.enabled = 1 AND r.role = 'SupplyCore Chief Accountant' AND u.name LIKE '%%@sc.local'""", pluck=True)
    return rows[0] if rows else None


def _src(rel):
    return open(os.path.join(frappe.get_app_path("supplycore"), "..", "frontend", "src", rel), encoding="utf-8").read()


class TestR5G3(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---------------- R5-G3-01 / 02: KT lập → Chuyển KTT ký → KTT duyệt là chốt ----------------
    def test_01_kt_request_sign_ktt_approves(self):
        from supplycore.utils import approval as eng
        kt, ktt = _other_accountant(), _test_ktt()
        if not (kt and ktt):
            self.skipTest("Thiếu tài khoản Kế toán / Kế toán trưởng test")
        sup = frappe.db.get_value("SC Supplier", {"disabled": 0, "blacklist_flag": 0}, "name")
        frappe.db.delete("SC Supplier Reconciliation", {"supplier": sup})
        start = add_days(today(), -60)
        end = add_days(today(), -1)
        frappe.set_user(kt)
        r = frappe.get_doc({"doctype": "SC Supplier Reconciliation", "supplier": sup, "from_date": start, "to_date": end}).insert()
        r.record_supplier_balance(flt(r.closing), "Bản ký scan")
        r.reload()
        out = r.request_sign()
        r.reload()
        self.assertEqual(r.approval_status, eng.PENDING, out)
        self.assertEqual(r.docstatus, 0)
        # KT (người lập) không tự duyệt được
        self.assertFalse(eng.check_can_approve(r, kt)[0])
        # việc "Ký chốt" đã giao (không giao cho chính người lập)
        todos = frappe.get_all("ToDo", filters={"reference_type": r.doctype, "reference_name": r.name, "status": "Open"},
                               pluck="allocated_to")
        self.assertTrue(todos)
        self.assertNotIn(kt, todos)
        frappe.set_user(ktt)
        r = frappe.get_doc(r.doctype, r.name)
        eng.approve(r)
        r.reload()
        self.assertEqual(r.docstatus, 1)
        self.assertEqual(r.status, "Đã chốt")
        self.assertFalse(frappe.get_all("ToDo", filters={"reference_type": r.doctype, "reference_name": r.name,
                                                         "status": "Open"}))
        # KT không hủy được — nút Hủy ẩn (cancel_block) và server chặn
        from supplycore.api.frontend import _cancel_block
        frappe.set_user(kt)
        self.assertIn("Kế toán trưởng", _cancel_block(r.doctype, r) or "")
        from supplycore.utils import supplier_recon as sr
        with self.assertRaises(frappe.PermissionError):
            sr.before_cancel(r)

    def test_01_before_approval_start_no_sign_check(self):
        from supplycore.m8_accounting.doctype.sc_supplier_reconciliation.sc_supplier_reconciliation import \
            SCSupplierReconciliation as C
        src = inspect.getsource(C.before_approval_start)
        self.assertIn("check_ready", src)
        self.assertNotIn("before_submit(self)", src)

    def test_02_frontend_hides_edit_actions_in_approval(self):
        js = _src("actions.js")
        self.assertIn("_reconInApproval", js)
        block = js[js.index("'SC Supplier Reconciliation': ["):js.index("// === F34: đề nghị thanh toán ===")]
        self.assertEqual(block.count("!_reconInApproval(d)"), 4)

    # ---------------- R5-G3-03: tạm ứng chưa khấu trừ trong tuổi nợ ----------------
    def test_03_aging_includes_unapplied_advance(self):
        from supplycore.m8_accounting.api import financial_reports as fr
        adv = frappe.db.sql("""SELECT pe.supplier FROM `tabSC Payment Entry` pe
            JOIN `tabSC Payment Request` pr ON pr.name = pe.sc_payment_request
            WHERE pe.docstatus = 1 AND pr.request_type = 'Tạm ứng'
              AND NOT EXISTS (SELECT 1 FROM `tabSC Payment Reference` ref WHERE ref.parent = pe.name) LIMIT 1""", pluck=True)
        if not adv:
            self.skipTest("Không có phiếu tạm ứng")
        rows = fr._unapplied_advances({"asof": today()}, adv[0])
        for r in rows:
            self.assertTrue(r["is_advance"])
            self.assertEqual(r["supplier"], adv[0])
        self.assertIn("_unapplied_advances", inspect.getsource(fr.ap_aging_report))

    # ---------------- R5-G3-04..06: giao diện ----------------
    def test_04_schedule_tooltip_reason(self):
        vue = _src("pages/PaymentSchedule.vue")
        self.assertIn("unavailTip(r)", vue)
        self.assertIn("Đang nằm trên đề nghị thanh toán", vue)

    def test_05_pe_delete_button_owner_only(self):
        vue = _src("pages/DocView.vue")
        self.assertIn("peDeleteOk(doc)", vue)

    def test_06_refund_button_labels(self):
        js = _src("actions.js")
        self.assertIn("Lập giấy báo có (NCC hoàn tiền)", js)
        self.assertIn("Ghi nhận tiền NCC hoàn trả", js)
        self.assertEqual(js.count("label: 'Ghi nhận NCC hoàn tiền'"), 0)
        from supplycore.m8_accounting.doctype.sc_purchase_invoice import sc_purchase_invoice as m
        self.assertIn('"message"', inspect.getsource(m.record_supplier_refund))

    # ---------------- R4-G3-05: thông báo HĐ khung ----------------
    def test_07_framework_contract_blacklist_message(self):
        from supplycore.m1_contract.doctype.framework_contract.framework_contract import FrameworkContract as FC
        src = inspect.getsource(FC._validate_supplier_active)
        self.assertNotIn("Executive override", src)
        self.assertNotIn("BLACKLIST", src)
        self.assertIn("Cho phép NCC danh sách đen", src)
