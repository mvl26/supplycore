"""UX-R13-G3 — còn nợ hợp đồng gồm phần cấn giấy báo nợ, lỗi chạy thử mẫu in tiếng Việt, nhãn / giá trị peek tiếng Việt,
dropdown hóa đơn của đề nghị thanh toán, mã lỗi SC-E-* đặt cuối câu.
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_r13g3"""

import os
import re

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from supplycore.api import peek as pk
from supplycore.utils import payment_request as preq
from supplycore.utils import print_template as ptl
from supplycore.utils import supplier_recon as recon

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PI = "SC Purchase Invoice"


class TestR13G3(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---- R13-G3-01 ------------------------------------------------------------------------------------------
    def test_01_contract_paid_counts_debit_note_offset(self):
        """Hóa đơn của HĐ đã về 0 nhờ cấn giấy báo nợ (paid_amount < grand_total, outstanding 0) → HĐ còn nợ 0."""
        fc = frappe.db.sql("""SELECT DISTINCT poi.sc_framework_contract FROM `tabSC PI Item` pii
            JOIN `tabSC Purchase Invoice` pi ON pi.name = pii.parent AND pi.docstatus = 1
            JOIN `tabSC Purchase Order Item` poi ON poi.name = pii.po_item_ref
            JOIN `tabFramework Contract` fc ON fc.name = poi.sc_framework_contract AND fc.docstatus = 1
            WHERE IFNULL(pi.is_debit_note, 0) = 0 AND IFNULL(pi.is_credit_note, 0) = 0 LIMIT 1""", pluck=True)
        if not fc:
            self.skipTest("không có hóa đơn gắn hợp đồng")
        fc = fc[0]
        pis = frappe.db.sql("""SELECT DISTINCT pi.name FROM `tabSC PI Item` pii
            JOIN `tabSC Purchase Invoice` pi ON pi.name = pii.parent AND pi.docstatus = 1
            JOIN `tabSC Purchase Order Item` poi ON poi.name = pii.po_item_ref WHERE poi.sc_framework_contract = %s""",
                            fc, pluck=True)
        for n in pis:  # tiền chi chỉ 90% tổng, phần còn lại đã cấn giấy báo nợ → còn nợ 0
            g = flt(frappe.db.get_value(PI, n, "grand_total"))
            frappe.db.set_value(PI, n, {"paid_amount": round(g * 0.9), "outstanding_amount": 0}, update_modified=False)
        row = next(r for r in recon.contract_value_execution() if r.framework_contract == fc)
        self.assertGreater(flt(row.invoiced), 0)
        self.assertLessEqual(abs(flt(row.unpaid)), 1, row)
        # thanh lý hợp đồng (po_billed_by_line) cùng cách tính
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import po_billed_by_line
        pos = frappe.db.sql("""SELECT DISTINCT poi.parent FROM `tabSC Purchase Order Item` poi
            WHERE poi.sc_framework_contract = %s""", fc, pluck=True)
        for b in po_billed_by_line(pos).values():
            self.assertLessEqual(abs(b["grand_total"] - b["paid"]), 1, b)

    def test_01b_no_paid_amount_debt_formula(self):
        src = open(os.path.join(APP, "utils", "supplier_recon.py")).read()
        self.assertNotIn("pi.paid_amount / NULLIF(pi.grand_total", src)
        acc = open(os.path.join(APP, "api", "accounting.py")).read()
        self.assertNotIn("SUM(grand_total - paid_amount)", acc)

    # ---- R13-G3-02 ------------------------------------------------------------------------------------------
    def test_02_render_error_vietnamese(self):
        from jinja2 import UndefinedError
        from jinja2.exceptions import SecurityError
        e = UndefinedError("'supplycore.m8_accounting.doctype.sc_payment_entry.sc_payment_entry.SCPaymentEntry object' "
                           "has no attribute 'items'")
        m = ptl.render_error_vi(e)
        self.assertIn('"items"', m)
        self.assertNotIn("supplycore.", m)
        self.assertNotIn("&apos;", m)
        self.assertNotIn("has no attribute", m)
        self.assertIn('"x"', ptl.render_error_vi(UndefinedError("'x' is undefined")))
        s = ptl.render_error_vi(SecurityError("access to attribute '__class__' of 'Foo' object is unsafe."))
        self.assertIn("an toàn", s)
        self.assertNotIn("Foo", s)
        self.assertNotIn("unsupported", ptl.render_error_vi(TypeError("unsupported operand type(s) for +: 'int' and 'str'")))

    def test_02b_check_advanced_message(self):
        doc = ptl.sample_doc("SC Payment Entry")
        if not doc:
            self.skipTest("chưa có phiếu chi")
        html = "<p>{{ doc.name }}</p>\n<p>x</p>\n{{ doc.khong_co_bang[0].item_name }}"
        with self.assertRaises(frappe.ValidationError) as cm:
            ptl.check_advanced(html, "SC Payment Entry", doc.name)
        msg = str(cm.exception)
        self.assertIn("dòng 3", msg)
        self.assertIn('"khong_co_bang"', msg)
        for bad in ("&apos;", "&#x27;", "supplycore.", "object", "has no attribute"):
            self.assertNotIn(bad, msg)

    # ---- R13-G3-03 ------------------------------------------------------------------------------------------
    def test_03_vi_label_select(self):
        self.assertEqual(ptl.vi_select("Return", "status"), "Trả hàng")
        self.assertEqual(ptl.vi_select("Conditional", "qc_status"), "Đạt có điều kiện")
        self.assertEqual(ptl.vi_label("Batch ID", "batch_id"), "Mã lô")
        self.assertEqual(ptl.vi_label("QC status", "qc_status"), "Trạng thái KCS")
        self.assertNotIn("PO submitted", ptl.vi_label("Đã sử dụng (PO submitted)"))
        self.assertNotIn("RO Approved", ptl.vi_label("Đang gọi (RO Approved)"))
        self.assertEqual(ptl.vi_label("Trạng thái Return", "return_status"), "Trạng thái trả hàng")
        self.assertEqual(ptl.vi_label("NCC khớp"), "NCC khớp")

    def test_03b_peek_batch_vietnamese(self):
        b = frappe.get_all("SC Batch", pluck="name", limit=1)
        if not b:
            self.skipTest("chưa có lô")
        frappe.db.set_value("SC Batch", b[0], "qc_status", "Conditional", update_modified=False)
        r = pk.peek("SC Batch", b[0], limit=12)
        labels = [f["label"] for f in r["fields"]]
        self.assertNotIn("Batch ID", labels)
        self.assertNotIn("QC status", labels)
        qc = [f for f in r["fields"] if f["field"] == "qc_status"]
        if qc:
            self.assertEqual(qc[0]["display"], "Đạt có điều kiện")
            self.assertEqual(qc[0]["label"], "Trạng thái KCS")

    def test_03c_peek_status_display(self):
        meta = frappe.get_meta("SC Purchase Receipt")
        self.assertEqual(pk._status_vi(meta, "status", "Return"), "Trả hàng")
        fc = frappe.get_all("Framework Contract", filters={"docstatus": 1}, pluck="name", limit=1)
        if fc:
            labels = [f["label"] for f in pk.peek("Framework Contract", fc[0], limit=12)["fields"]]
            self.assertFalse([x for x in labels if "PO submitted" in x or "RO Approved" in x], labels)

    # ---- R13-G3-04 ------------------------------------------------------------------------------------------
    def test_04_busy_invoices(self):
        rows = frappe.db.sql("""SELECT pi.name, pi.supplier, r.name req FROM `tabSC Purchase Invoice` pi
            JOIN `tabSC Payment Request Invoice` i ON i.purchase_invoice = pi.name
            JOIN `tabSC Payment Request` r ON r.name = i.parent
            WHERE pi.docstatus = 1 AND pi.outstanding_amount > 0 AND r.docstatus < 2 AND r.status NOT IN %s
              AND IFNULL(r.approval_status, '') != 'Từ chối'
              AND i.amount_to_pay + IFNULL(i.sc_credit_applied, 0) - i.paid_amount >= pi.outstanding_amount - 0.5
            LIMIT 1""", (preq.OPEN_EXCLUDE,), as_dict=True)
        if not rows:
            self.skipTest("không có hóa đơn nằm trên đề nghị mở")
        r = rows[0]
        self.assertIn(r.name, preq.busy_invoices(r.supplier))
        # chính đề nghị đó đang sửa → hóa đơn vẫn chọn được (trừ khi còn nằm ở đề nghị mở khác)
        others = frappe.db.sql("""SELECT COUNT(*) FROM `tabSC Payment Request Invoice` i
            JOIN `tabSC Payment Request` q ON q.name = i.parent
            WHERE i.purchase_invoice = %s AND q.name != %s AND q.docstatus < 2 AND q.status NOT IN %s""",
                               (r.name, r.req, preq.OPEN_EXCLUDE))[0][0]
        if not others:
            self.assertNotIn(r.name, preq.busy_invoices(r.supplier, exclude=r.req))
        self.assertEqual(preq.busy_invoices(""), [])

    def test_04b_frontend_wiring(self):
        fe = os.path.join(os.path.dirname(APP), "frontend", "src")
        la = open(os.path.join(fe, "components", "LinkAutocomplete.vue")).read()
        self.assertIn("supplier_invoice_no", la)
        self.assertIn("Còn nợ", la)
        self.assertIn("busy_invoices", open(os.path.join(fe, "components", "FormField.vue")).read())
        self.assertIn("excludeOpenRequests", open(os.path.join(fe, "schemas.js")).read())

    # ---- R13-G3-05 ------------------------------------------------------------------------------------------
    def test_05_duplicate_code_at_end(self):
        ex = frappe.db.sql("""SELECT supplier, supplier_invoice_no, sc_invoice_series FROM `tabSC Purchase Invoice`
            WHERE docstatus = 1 AND IFNULL(supplier_invoice_no, '') != '' AND IFNULL(is_debit_note, 0) = 0
              AND IFNULL(is_credit_note, 0) = 0 LIMIT 1""", as_dict=True)
        if not ex:
            self.skipTest("chưa có hóa đơn")
        d = frappe.new_doc(PI)
        d.supplier, d.supplier_invoice_no, d.sc_invoice_series = ex[0].supplier, ex[0].supplier_invoice_no, ex[0].sc_invoice_series
        with self.assertRaises(frappe.ValidationError) as cm:
            d._validate_duplicate_invoice()
        msg = str(cm.exception)
        self.assertFalse(msg.startswith("SC-E"), msg)
        self.assertTrue(msg.endswith("(Mã: SC-E-PI-DUPLICATE)"), msg)

    def test_05b_no_leading_error_codes(self):
        pat = re.compile(r'_\(\s*"SC-E-[A-Z0-9][A-Z0-9-]*\s*:')
        bad = []
        for root, _dirs, files in os.walk(APP):
            if "/tests" in root or "/patches" in root:
                continue
            for f in files:
                if f.endswith(".py") and not re.match(r"r\d+g\d+\.py$", f):
                    s = open(os.path.join(root, f)).read()
                    if pat.search(s):
                        bad.append(f)
        self.assertEqual(bad, [])


class TestR13G2Peek(FrappeTestCase):
    """UX-R13-G2-01 / 04 (gộp vào fork R13-G3): peek ô kệ / sổ kho che tồn sổ khi đếm mù; nhãn / giá trị tiếng Việt."""

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _blind(self, whs):
        from unittest.mock import patch
        from supplycore.utils import stock_count as sc
        return (patch.object(sc, "sees_book_during_blind", lambda user=None: False),
                patch.object(sc, "blind_warehouses_for", lambda user=None: list(whs)))

    def _peek_blind(self, doctype, name, wh):
        a, b = self._blind([wh])
        with a, b:
            return pk.peek(doctype, name, limit=12)

    def test_g2_01_bin_location_masked(self):
        b = frappe.get_all("Bin Location", filters={"current_qty": [">", 0]}, fields=["name", "warehouse"], limit=1)
        if not b:
            self.skipTest("chưa có ô kệ có tồn")
        r = self._peek_blind("Bin Location", b[0].name, b[0].warehouse)
        fs = {f["field"] for f in r["fields"]}
        self.assertFalse(fs & {"current_qty", "occupancy_pct", "status"}, fs)
        self.assertNotEqual(r["status_field"], "status")
        # kho khác không đếm → vẫn thấy
        r2 = self._peek_blind("Bin Location", b[0].name, "__kho_khac__")
        self.assertIn("current_qty", {f["field"] for f in r2["fields"]})

    def test_g2_01_sle_masked(self):
        s = frappe.get_all("SC Stock Ledger Entry", filters={"is_cancelled": 0}, fields=["name", "warehouse"], limit=1)
        if not s:
            self.skipTest("chưa có sổ kho")
        r = self._peek_blind("SC Stock Ledger Entry", s[0].name, s[0].warehouse)
        fs = {f["field"] for f in r["fields"]}
        self.assertFalse(fs & pk._BOOK_FIELDS, fs)
        self.assertEqual(r["doctype_label"], "Sổ kho")
        labels = [f["label"] for f in r["fields"]]
        for bad in ("Detail row name", "Δ Qty"):
            self.assertNotIn(bad, labels)
        self.assertNotIn("voucher_detail_no", fs)
        vt = [f for f in r["fields"] if f["field"] == "voucher_type"]
        if vt:
            self.assertFalse(vt[0]["display"].startswith("SC "), vt[0])
        tm = [f for f in r["fields"] if f["field"] == "posting_time"]
        if tm:
            self.assertNotIn(".", tm[0]["display"])

    def test_g2_01_technical_only_masked(self):
        from unittest.mock import patch
        from supplycore.utils import guards
        s = frappe.get_all("SC Stock Ledger Entry", pluck="name", limit=1)
        if not s:
            self.skipTest("chưa có sổ kho")
        with patch.object(guards, "technical_only", lambda user=None: True):
            self.assertTrue(pk.book_masked(frappe.get_doc("SC Stock Ledger Entry", s[0])))

    def test_g2_04_select_values(self):
        for v, vi in (("In Progress", "Đang xử lý"), ("All Items", "Tất cả vật tư"), ("In Use", "Đang dùng"), ("Sub", "Kho phụ")):
            self.assertEqual(ptl.vi_select(v), vi)
        self.assertEqual(ptl.vi_label("Δ Qty"), "SL thay đổi")
        self.assertEqual(ptl.vi_label("Đơn vị tồn kho (stock UOM)"), "Đơn vị tồn kho")
