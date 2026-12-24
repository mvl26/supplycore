"""UX-R11-G3: lỗi lượt test 11 nhóm G3 (chốt biên bản đối chiếu khi kỳ chưa hết ngày, biên bản kỳ sau kẹt khi kỳ trước được
thay thế, nút giấy báo có / nợ của phiếu trả từ phiếu nhập thứ hai trong HĐĐT nhiều PO, VAT theo dòng trên bản xem, nhãn khóa
kỳ mở lại, câu báo sửa biên bản đã chốt, số HĐ NCC trùng ký hiệu + số, nhãn "Đã trả lại để sửa" trên danh sách, người nhận
việc ký chốt). Không phụ thuộc dữ liệu tester; mọi ghi đều rollback."""
import os

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate, today

SUP = "R11G3-SUP-TEST"
RECON = "SC Supplier Reconciliation"


def _front(*parts):
    return open(os.path.join(frappe.get_app_path("supplycore"), "..", "frontend", "src", *parts), encoding="utf-8").read()


def _raw(doctype, name, **vals):
    d = frappe.get_doc(dict({"doctype": doctype}, **vals))
    d.name = name
    d.db_insert()
    return d


def _raw_child(doctype, name, parent, parenttype, parentfield, idx=1, **vals):
    d = frappe.get_doc(dict({"doctype": doctype, "parent": parent, "parenttype": parenttype, "parentfield": parentfield,
                             "idx": idx}, **vals))
    d.name = name
    d.db_insert()
    return d


class TestUxR11G3(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        if not frappe.db.exists("SC Supplier", SUP):
            _raw("SC Supplier", SUP, supplier_name="R11G3 NCC test")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---------------- R11-G3-01: kỳ kết thúc hôm nay chưa chốt được ----------------
    def test_01_period_ending_today_not_ready(self):
        from supplycore.utils import supplier_recon as sr
        doc = frappe._dict(doctype=RECON, supplier=SUP, name="x", from_date=add_days(today(), -10), to_date=today(), opening=0,
                           supplier_confirm_source="Bản ký scan", difference=0, difference_items=[], opening_note=None)
        with self.assertRaises(frappe.ValidationError) as cm:
            sr.check_ready(doc)
        self.assertIn("chỉ chốt được khi kỳ đã kết thúc", str(cm.exception))
        self.assertIn(frappe.utils.getdate(today()).strftime("%d/%m/%Y"), str(cm.exception))
        doc.to_date = add_days(today(), -1)
        orig = sr._previous
        sr._previous = lambda d: None
        try:
            sr.check_ready(doc)  # kỳ đã hết hôm qua → qua bước kiểm kỳ
        finally:
            sr._previous = orig

    # ---------------- R11-G3-02: biên bản kỳ trước bị hủy / thay thế ----------------
    def _recons(self):
        _raw(RECON, "R11G3-DC-A", supplier=SUP, from_date=add_days(today(), -60), to_date=add_days(today(), -31),
             closing=0, docstatus=2, status="Đã hủy")
        _raw(RECON, "R11G3-DC-B", supplier=SUP, from_date=add_days(today(), -30), to_date=add_days(today(), -1),
             docstatus=0, status="Nháp", previous_reconciliation="R11G3-DC-A", approval_status="Chờ duyệt")

    def test_02_save_with_cancelled_previous_unlinks(self):
        self._recons()
        b = frappe.get_doc(RECON, "R11G3-DC-B")
        b.save()  # trước: CancelledLinkError "Không thể liên kết tài liệu bị hủy"
        self.assertFalse(b.previous_reconciliation)
        self.assertFalse(frappe.db.get_value(RECON, "R11G3-DC-B", "previous_reconciliation"))

    def test_02_save_moves_to_amended(self):
        self._recons()
        _raw(RECON, "R11G3-DC-A-1", supplier=SUP, from_date=add_days(today(), -60), to_date=add_days(today(), -31),
             closing=0, docstatus=1, status="Đã chốt", amended_from="R11G3-DC-A")
        b = frappe.get_doc(RECON, "R11G3-DC-B")
        b.onload()  # mở biên bản: hiển thị biên bản kỳ trước còn hiệu lực
        self.assertEqual(b.previous_reconciliation, "R11G3-DC-A-1")
        b = frappe.get_doc(RECON, "R11G3-DC-B")
        b.save()
        self.assertEqual(frappe.db.get_value(RECON, "R11G3-DC-B", "previous_reconciliation"), "R11G3-DC-A-1")

    def test_02_relink_next_on_submit_cancel(self):
        from supplycore.utils import supplier_recon as sr
        self._recons()
        a1 = _raw(RECON, "R11G3-DC-A-1", supplier=SUP, from_date=add_days(today(), -60), to_date=add_days(today(), -31),
                  closing=0, docstatus=1, status="Đã chốt", amended_from="R11G3-DC-A")
        sr.relink_next(a1)
        self.assertEqual(frappe.db.get_value(RECON, "R11G3-DC-B", "previous_reconciliation"), "R11G3-DC-A-1")
        frappe.db.set_value(RECON, "R11G3-DC-A-1", "docstatus", 2)
        sr.relink_next(frappe.get_doc(RECON, "R11G3-DC-A-1"))
        self.assertFalse(frappe.db.get_value(RECON, "R11G3-DC-B", "previous_reconciliation"))

    # ---------------- R11-G3-06: câu báo sửa biên bản đã chốt ----------------
    def test_06_update_after_submit_vnd(self):
        _raw(RECON, "R11G3-DC-S", supplier=SUP, from_date=add_days(today(), -60), to_date=add_days(today(), -31),
             closing=638000, supplier_closing=638000, docstatus=1, status="Đã chốt")
        d = frappe.get_doc(RECON, "R11G3-DC-S")
        d.supplier_closing = 5000
        with self.assertRaises(frappe.UpdateAfterSubmitError) as cm:
            d.save()
        msg = str(cm.exception)
        self.assertIn("638.000 ₫", msg)
        self.assertIn("5.000 ₫", msg)
        self.assertNotIn("638000.0", msg)

    # ---------------- R11-G3-03: hàng trả đã tính tiền xét theo dòng hóa đơn ----------------
    def test_03_orig_billed_by_line(self):
        from supplycore.api.frontend import get_doc
        it = frappe.get_all("SC Item", filters={"is_stock_item": 1, "disabled": 0}, pluck="name", limit=1)
        if not it:
            self.skipTest("Thiếu vật tư")
        _raw("SC Purchase Receipt", "R11G3-PR-A", supplier=SUP, docstatus=1)
        _raw("SC Purchase Receipt", "R11G3-PR-B", supplier=SUP, docstatus=1)
        _raw_child("SC Purchase Receipt Item", "R11G3-PRB-1", "R11G3-PR-B", "SC Purchase Receipt", "items", 1,
                   item=it[0], qty=50, rate=2000)
        _raw("SC Purchase Invoice", "R11G3-PI-1", supplier=SUP, invoice_date=nowdate(), purchase_receipt="R11G3-PR-A",
             docstatus=1, grand_total=100000)
        _raw_child("SC PI Item", "R11G3-PI1-1", "R11G3-PI-1", "SC Purchase Invoice", "items", 1, item=it[0], qty=50,
                   rate=2000, amount=100000, pr_item_ref="R11G3-PRB-1")
        _raw("SC Purchase Receipt", "R11G3-RET", supplier=SUP, is_return=1, return_against="R11G3-PR-B", docstatus=1)
        out = get_doc("SC Purchase Receipt", "R11G3-RET")
        self.assertEqual(out.get("sc_orig_billed"), 1)  # trước: 0 (chỉ tra hóa đơn ghi PR-B ở đầu phiếu)

    # ---------------- R10-G3-10: số HĐ NCC — ký hiệu + số chuẩn hóa ----------------
    def test_10_duplicate_series_and_number(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import (
            find_duplicate_invoice, inv_no_parts)
        self.assertEqual(inv_no_parts("C26TRB/0002001"), ("C26TRB", "2001"))
        self.assertEqual(inv_no_parts("2001", "1C26TRB"), ("1C26TRB", "2001"))
        _raw("SC Purchase Invoice", "R11G3-PI-3001", supplier=SUP, invoice_date=nowdate(), supplier_invoice_no="3001",
             sc_invoice_series="1C26TRB", docstatus=1)
        _raw("SC Purchase Invoice", "R11G3-PI-DN", supplier=SUP, invoice_date=nowdate(),
             supplier_invoice_no="DN-R11G3-PR-04001", docstatus=1, is_debit_note=1)
        self.assertEqual(find_duplicate_invoice(SUP, "C26TRB/3001"), "R11G3-PI-3001")
        self.assertEqual(find_duplicate_invoice(SUP, " c26trb / 0003001 "), "R11G3-PI-3001")
        self.assertEqual(find_duplicate_invoice(SUP, "3001"), "R11G3-PI-3001")
        self.assertIsNone(find_duplicate_invoice(SUP, "C26TRA/3001"))  # ký hiệu khác → hóa đơn khác
        self.assertIsNone(find_duplicate_invoice(SUP, "C26TRB/3002"))
        self.assertIsNone(find_duplicate_invoice(SUP, "4001"))  # không trùng số hệ thống của giấy báo nợ
        self.assertIsNone(find_duplicate_invoice(SUP, "C26TRB/3001", exclude="R11G3-PI-3001"))
        d = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": SUP, "supplier_invoice_no": "C26TRB/3001"})
        with self.assertRaises(frappe.ValidationError) as cm:
            d._validate_duplicate_invoice()
        self.assertIn("R11G3-PI-3001", str(cm.exception))

    # ---------------- R10-G3-12: danh sách hiện "Đã trả lại để sửa" ----------------
    def test_12_list_marks_returned(self):
        from supplycore.api.frontend import _mark_returned
        from supplycore.utils import approval as eng
        for n, last in (("R11G3-PI-RT", eng.LOG_RESET), ("R11G3-PI-RJ", eng.LOG_REJECT)):
            _raw("SC Purchase Invoice", n, supplier=SUP, invoice_date=nowdate(), docstatus=0, approval_status=eng.REJECTED)
            _raw_child("SC Approval Log", n + "-1", n, "SC Purchase Invoice", "approval_log", 1, action=eng.LOG_SUBMIT,
                       user="Administrator")
            _raw_child("SC Approval Log", n + "-2", n, "SC Purchase Invoice", "approval_log", 2, action=last,
                       user="Administrator")
        rows = _mark_returned("SC Purchase Invoice", [{"name": "R11G3-PI-RT", "approval_status": eng.REJECTED},
                                                      {"name": "R11G3-PI-RJ", "approval_status": eng.REJECTED},
                                                      {"name": "x", "approval_status": eng.PENDING}])
        self.assertEqual([r.get("approval_returned") for r in rows], [1, 0, None])
        dl = _front("pages", "DocList.vue")
        self.assertIn("approval_status: 'Đã trả lại để sửa'", dl)
        self.assertIn("'Đã trả lại để sửa': 'sc-badge-warning'", _front("modules.js"))

    # ---------------- HDND-D-15: chỉ KTT được cấu hình nhận việc ký chốt ----------------
    def test_d15_ktt_recipients_configured_only(self):
        from supplycore.utils.backdate_post import ktt_recipients
        a, b = "r11g3-ktt-a@sc.local", "r11g3-ktt-b@sc.local"
        self.assertEqual(ktt_recipients([a, b]), [a, b])  # chưa ai được cấu hình → như cũ
        _raw("SC User Scope", a, user=a)
        self.assertEqual(ktt_recipients([a, b]), [a])
        frappe.db.set_value("SC User Scope", a, "valid_to", add_days(today(), -1))
        self.assertEqual(ktt_recipients([a, b]), [a, b])  # phạm vi hết hạn → không tính
        import inspect
        from supplycore.utils import supplier_recon as sr
        self.assertIn("ktt_recipients", inspect.getsource(sr.request_sign))

    # ---------------- R11-G3-04 / 05: giao diện ----------------
    def test_ui_vat_by_line_and_period_label(self):
        dc = _front("detail-configs.js")
        self.assertIn("d.sc_vat_by_line ? 'Theo từng dòng", dc)
        self.assertIn("when: (d) => !!d.sc_vat_by_line", dc)
        self.assertIn("c.when", _front("components", "DetailViewGeneric.vue"))
        dv = _front("pages", "DocView.vue")
        self.assertIn("doctype.value === 'SC Period Closing'", dv)
        self.assertIn("'Đã mở lại'", dv)
