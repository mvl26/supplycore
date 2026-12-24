"""UX-R10-G3: lỗi lượt test 10 nhóm G3 (HĐĐT gộp PO hợp đồng + PO khẩn, giấy báo nợ theo dòng hóa đơn gốc, hàng hội đồng
loại không sinh giấy báo nợ, VAT theo dòng trên giao diện, làm tròn VAT báo cáo chi phí, nhãn / nút nhỏ). Không phụ thuộc dữ
liệu tester; mọi ghi đều rollback."""
import os
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate

SUP = "R10G3-SUP-TEST"
PI_PATH = "supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice"


def _src(*parts):
    return open(os.path.join(frappe.get_app_path("supplycore"), *parts), encoding="utf-8").read()


def _front(*parts):
    return open(os.path.join(frappe.get_app_path("supplycore"), "..", "frontend", "src", *parts), encoding="utf-8").read()


def _stock_items(n):
    return frappe.get_all("SC Item", filters={"is_stock_item": 1, "disabled": 0}, pluck="name", limit=n)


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


class TestUxR10G3(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.flags.pop("sc_inv_line_vat", None)
        frappe.flags.pop("sc_dn_origin", None)
        its = _stock_items(4)
        if len(its) < 4:
            self.skipTest("Thiếu vật tư")
        self.gang, self.bong, self.mask, self.dtr = its
        self.uom = frappe.db.get_value("SC Item", self.gang, "uom")
        if not frappe.db.exists("SC Supplier", SUP):
            _raw("SC Supplier", SUP, supplier_name="R10G3 NCC test")
        for b, it in (("R10G3-B1", self.bong), ("R10G3-M1", self.mask), ("R10G3-D1", self.dtr), ("R10G3-G1", self.gang)):
            if not frappe.db.exists("SC Batch", b):
                _raw("SC Batch", b, item=it)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---------------- R10-G3-01 / R4-G4-04: HĐĐT gồm PO hợp đồng + PO khẩn ----------------
    def _setup_two_pos(self):
        _raw("SC Purchase Order", "R10G3-PO-A", supplier=SUP, transaction_date=nowdate(), schedule_date=nowdate(),
             grand_total=525000, docstatus=1)  # hợp đồng: giá đã gồm VAT 5%
        _raw_child("SC Purchase Order Item", "R10G3-POA-1", "R10G3-PO-A", "SC Purchase Order", "items", 1,
                   item=self.gang, qty=20, uom=self.uom, rate=26250, amount=525000)
        _raw("SC Purchase Order", "R10G3-PO-B", supplier=SUP, transaction_date=nowdate(), schedule_date=nowdate(),
             grand_total=220000, docstatus=1)  # khẩn: giá trước thuế
        _raw_child("SC Purchase Order Item", "R10G3-POB-1", "R10G3-PO-B", "SC Purchase Order", "items", 1,
                   item=self.bong, qty=10, uom=self.uom, rate=12000, amount=120000)
        _raw_child("SC Purchase Order Item", "R10G3-POB-2", "R10G3-PO-B", "SC Purchase Order", "items", 2,
                   item=self.mask, qty=50, uom=self.uom, rate=2000, amount=100000)
        _raw("SC Purchase Receipt", "R10G3-PR-A", supplier=SUP, purchase_order="R10G3-PO-A", docstatus=1)
        _raw_child("SC Purchase Receipt Item", "R10G3-PRA-1", "R10G3-PR-A", "SC Purchase Receipt", "items", 1,
                   item=self.gang, qty=18, uom=self.uom, rate=26250, amount=472500, po_item_ref="R10G3-POA-1")
        _raw("SC Purchase Receipt", "R10G3-PR-B", supplier=SUP, purchase_order="R10G3-PO-B", docstatus=1)
        _raw_child("SC Purchase Receipt Item", "R10G3-PRB-1", "R10G3-PR-B", "SC Purchase Receipt", "items", 1,
                   item=self.bong, qty=10, uom=self.uom, rate=12000, amount=120000, po_item_ref="R10G3-POB-1")
        _raw_child("SC Purchase Receipt Item", "R10G3-PRB-2", "R10G3-PR-B", "SC Purchase Receipt", "items", 2,
                   item=self.mask, qty=50, uom=self.uom, rate=2000, amount=100000, po_item_ref="R10G3-POB-2")

    def _einvoice_pi(self, bong_qty=10):
        d = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": SUP, "invoice_date": nowdate(),
                            "purchase_order": "R10G3-PO-A", "purchase_receipt": "R10G3-PR-A", "sc_vat_by_line": 1,
                            "vat_rate": 10, "items": [
                                {"item": self.gang, "qty": 18, "uom": self.uom, "rate": 25000, "vat_rate": 5,
                                 "po_item_ref": "R10G3-POA-1", "pr_item_ref": "R10G3-PRA-1"},
                                {"item": self.bong, "qty": bong_qty, "uom": self.uom, "rate": 12000, "vat_rate": 10,
                                 "po_item_ref": "R10G3-POB-1", "pr_item_ref": "R10G3-PRB-1"},
                                {"item": self.mask, "qty": 50, "uom": self.uom, "rate": 2000, "vat_rate": 0,
                                 "vat_category": "KCT", "po_item_ref": "R10G3-POB-2", "pr_item_ref": "R10G3-PRB-2"}]})
        for r in d.items:
            r.amount = flt(r.qty) * flt(r.rate)
        d.subtotal = sum(flt(r.amount) for r in d.items)
        d.vat_amount = 22500 + 12000 * bong_qty / 10
        return d

    @staticmethod
    def _fc_vat_stub(self, r):
        return 5.0 if r.get("po_item_ref") == "R10G3-POA-1" else None

    def test_01_multi_po_contract_plus_urgent_uses_row_vat_basis(self):
        self._setup_two_pos()
        d = self._einvoice_pi()
        with patch(PI_PATH + ".SCPurchaseInvoice._fc_vat", self._fc_vat_stub):
            d._three_way_match()  # trước: PO-B "hóa đơn này 231.328,36 ₫ … vượt đơn mua quá 5%"
            self.assertEqual(d.three_way_match_status, "Match")
            self.assertEqual(d._line_diffs(), "")  # không còn "VTTH-COTTON: hóa đơn 10, phiếu nhập 0"

    def test_01_real_overage_still_blocked_with_vnd_format(self):
        self._setup_two_pos()
        d = self._einvoice_pi()
        d.items[1].rate = 14000  # bông 140.000 + khẩu trang 100.000 = 240.000 > 231.000
        d.items[1].amount = 140000
        with patch(PI_PATH + ".SCPurchaseInvoice._fc_vat", self._fc_vat_stub):
            with self.assertRaises(frappe.ValidationError) as cm:
                d._three_way_match()
        msg = str(cm.exception)
        self.assertIn("R10G3-PO-B", msg)
        self.assertIn("hóa đơn này 240.000 ₫", msg)
        self.assertNotIn(",36", msg)

    def test_01_line_diffs_qty_per_row_receipt(self):
        self._setup_two_pos()
        d = self._einvoice_pi(bong_qty=12)
        with patch(PI_PATH + ".SCPurchaseInvoice._fc_vat", self._fc_vat_stub):
            out = d._line_diffs()
        self.assertIn("hóa đơn 12, phiếu nhập R10G3-PR-B 10", out)
        self.assertNotIn("phiếu nhập 0", out)

    # ---------------- R10-G3-02: giấy báo nợ theo dòng hóa đơn gốc ----------------
    def _setup_two_invoices(self):
        """PR-B (bông lô B1, khẩu trang lô M1) có 2 hóa đơn: PI-1 (bông 10% + dây truyền của PR-C, theo dòng) và PI-2 (khẩu
        trang KCT); cả hai ghi PR-B ở đầu phiếu."""
        _raw("SC Purchase Receipt", "R10G3-PR-B", supplier=SUP, docstatus=1)
        _raw_child("SC Purchase Receipt Item", "R10G3-PRB-1", "R10G3-PR-B", "SC Purchase Receipt", "items", 1,
                   item=self.bong, qty=10, uom=self.uom, rate=12000, batch_no="R10G3-B1")
        _raw_child("SC Purchase Receipt Item", "R10G3-PRB-2", "R10G3-PR-B", "SC Purchase Receipt", "items", 2,
                   item=self.mask, qty=50, uom=self.uom, rate=2000, batch_no="R10G3-M1")
        _raw("SC Purchase Receipt", "R10G3-PR-C", supplier=SUP, docstatus=1)
        _raw_child("SC Purchase Receipt Item", "R10G3-PRC-1", "R10G3-PR-C", "SC Purchase Receipt", "items", 1,
                   item=self.dtr, qty=4, uom=self.uom, rate=15000, batch_no="R10G3-D1")
        _raw("SC Purchase Invoice", "R10G3-PI-1", supplier=SUP, invoice_date=nowdate(), purchase_receipt="R10G3-PR-B",
             sc_vat_by_line=1, vat_rate=10, subtotal=180000, vat_amount=18000, grand_total=198000, docstatus=1,
             creation="2026-12-01 10:00:00")
        _raw_child("SC PI Item", "R10G3-PI1-1", "R10G3-PI-1", "SC Purchase Invoice", "items", 1, item=self.bong, qty=10,
                   rate=12000, amount=120000, vat_rate=10, batch_no="R10G3-B1", pr_item_ref="R10G3-PRB-1")
        _raw_child("SC PI Item", "R10G3-PI1-2", "R10G3-PI-1", "SC Purchase Invoice", "items", 2, item=self.dtr, qty=4,
                   rate=15000, amount=60000, vat_rate=10, batch_no="R10G3-D1", pr_item_ref="R10G3-PRC-1")
        _raw("SC Purchase Invoice", "R10G3-PI-2", supplier=SUP, invoice_date=nowdate(), purchase_receipt="R10G3-PR-B",
             vat_rate=0, vat_category="KCT", subtotal=100000, grand_total=100000, docstatus=1,
             creation="2026-11-30 10:00:00")  # tạo trước → cách cũ lấy nhầm hóa đơn này
        _raw_child("SC PI Item", "R10G3-PI2-1", "R10G3-PI-2", "SC Purchase Invoice", "items", 1, item=self.mask, qty=50,
                   rate=2000, amount=100000, batch_no="R10G3-M1", pr_item_ref="R10G3-PRB-2")

    def test_02_orig_invoice_by_line(self):
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import (
            _billed_by_batch, _billed_lines, _orig_invoice_of, _orig_line_vat, _pick_orig_line)
        self._setup_two_invoices()
        lines = _billed_lines("R10G3-PR-B")
        self.assertEqual({l.pi for l in lines}, {"R10G3-PI-1", "R10G3-PI-2"})
        src = _pick_orig_line(lines, self.bong, "R10G3-B1")
        self.assertEqual(src.pi, "R10G3-PI-1")
        self.assertEqual(_orig_line_vat(src), (10.0, None))
        self.assertEqual(_orig_line_vat(_pick_orig_line(lines, self.mask, "R10G3-M1")), (0.0, "KCT"))
        self.assertEqual(_orig_invoice_of("R10G3-PR-B", [(self.bong, "R10G3-B1")]).name, "R10G3-PI-1")
        self.assertEqual(_orig_invoice_of("R10G3-PR-B", [(self.mask, "R10G3-M1")]).name, "R10G3-PI-2")
        # (b) dây truyền của PR-C nằm trên PI-1 (đầu phiếu ghi PR-B) — vẫn là "đã tính tiền"
        billed, _deb = _billed_by_batch("R10G3-PR-C")
        self.assertEqual(billed.get((self.dtr, "R10G3-D1")), 4)
        self.assertEqual(_orig_invoice_of("R10G3-PR-C", [(self.dtr, "R10G3-D1")]).name, "R10G3-PI-1")

    def _return(self, name, src, item, batch, qty, rate):
        _raw("SC Purchase Receipt", name, supplier=SUP, is_return=1, return_against=src, docstatus=1,
             return_reason="R10G3 trả hàng")
        _raw_child("SC Purchase Receipt Item", name + "-1", name, "SC Purchase Receipt", "items", 1, item=item, qty=qty,
                   uom=self.uom, rate=rate, batch_no=batch)
        ret = frappe.get_doc("SC Purchase Receipt", name)
        ret.flags.auto_debit = True
        return ret

    def test_02_debit_note_takes_vat_of_matching_invoice(self):
        self._setup_two_invoices()
        dn = self._return("R10G3-RET-A", "R10G3-PR-B", self.bong, "R10G3-B1", 2, 12000).make_debit_note()
        d = frappe.get_doc("SC Purchase Invoice", dn)
        self.assertEqual(flt(d.vat_amount), 2400)
        self.assertEqual(flt(d.grand_total), 26400)  # trước: 24.000 (lấy VAT 0 của hóa đơn khẩu trang)
        self.assertIn("R10G3-PI-1", d.remarks)
        self.assertNotIn("R10G3-PI-2", d.remarks)
        from supplycore.utils.payment_request import dn_origin
        self.assertEqual(dn_origin(dn)[0], "R10G3-PI-1")

    def test_02_billed_line_of_other_receipt_makes_debit_note(self):
        self._setup_two_invoices()
        dn = self._return("R10G3-RET-B", "R10G3-PR-C", self.dtr, "R10G3-D1", 1, 15000).make_debit_note()
        self.assertTrue(dn)  # trước: "hàng trả chưa được tính tiền", không sinh giấy báo nợ
        d = frappe.get_doc("SC Purchase Invoice", dn)
        self.assertEqual(flt(d.subtotal), 15000)
        self.assertEqual(flt(d.grand_total), 16500)

    # ---------------- R10-G3-03: hàng hội đồng loại, chưa lên hóa đơn ----------------
    def test_03_rejected_goods_no_debit_note(self):
        _raw("SC Receiving Inspection Record", "R10G3-BBKN", docstatus=1)
        _raw_child("SC Inspection Record Item", "R10G3-BBKN-1", "R10G3-BBKN", "SC Receiving Inspection Record", "items", 1,
                   purchase_receipt="R10G3-PR-G", receipt_item="R10G3-PRG-1", item=self.gang, batch_no="R10G3-G1",
                   qty_accepted=18, qty_rejected=2)
        _raw("SC Purchase Receipt", "R10G3-PR-G", supplier=SUP, docstatus=1, inspection_record="R10G3-BBKN")
        _raw_child("SC Purchase Receipt Item", "R10G3-PRG-1", "R10G3-PR-G", "SC Purchase Receipt", "items", 1,
                   item=self.gang, qty=20, uom=self.uom, rate=26250, batch_no="R10G3-G1")
        _raw("SC Purchase Invoice", "R10G3-PI-G", supplier=SUP, invoice_date=nowdate(), purchase_receipt="R10G3-PR-G",
             vat_rate=5, subtotal=450000, vat_amount=22500, grand_total=472500, docstatus=1)
        _raw_child("SC PI Item", "R10G3-PIG-1", "R10G3-PI-G", "SC Purchase Invoice", "items", 1, item=self.gang, qty=18,
                   rate=25000, amount=450000, batch_no="R10G3-G1", pr_item_ref="R10G3-PRG-1")
        ret = self._return("R10G3-RET-G", "R10G3-PR-G", self.gang, "R10G3-G1", 2, 26250)
        self.assertIsNone(ret.make_debit_note())  # trước: DN 52.500 dù 2 găng chưa từng lên hóa đơn
        # trả thêm 1 găng đã tính tiền (sau 2 găng bị loại đã trả) → giấy báo nợ đúng 1
        frappe.db.set_value("SC Purchase Receipt", "R10G3-RET-G", "debit_note", None)
        ret2 = self._return("R10G3-RET-G2", "R10G3-PR-G", self.gang, "R10G3-G1", 1, 26250)
        dn = ret2.make_debit_note()
        self.assertTrue(dn)
        d = frappe.get_doc("SC Purchase Invoice", dn)
        self.assertEqual(flt(d.items[0].qty), 1)
        self.assertEqual(flt(d.grand_total), 26250)

    # ---------------- R10-G3-04: VAT theo dòng ----------------
    def test_04_supplement_invoice_vat_flag_only_lines_in_invoice(self):
        s = _src("m8_accounting", "doctype", "sc_purchase_invoice", "sc_purchase_invoice.py")
        self.assertIn("_left = pr_remaining_qty(pr_name, billed)", s)
        f = _front("schemas.js")
        self.assertIn("name: 'vat_rate', label: 'Thuế suất dòng (%)'", f)
        self.assertIn("const piLineVatCol = (d) => !!d.sc_vat_by_line", f)  # UX-R11-G1-03: + nháp có đơn mua

    # ---------------- R10-G3-05 / D20-03: làm tròn VAT ----------------
    def test_05_period_cost_vat_rounded(self):
        from supplycore.m8_accounting.api.financial_reports import period_cost_report
        # hóa đơn trọn trong bộ lọc: VAT đúng số đã ghi sổ
        _raw("SC Purchase Invoice", "R10G3-PI-R1", supplier=SUP, invoice_date=nowdate(), vat_rate=10,
             subtotal=1785725, vat_amount=178573, grand_total=1964298, docstatus=1, status="Approved")
        _raw_child("SC PI Item", "R10G3-PIR1-1", "R10G3-PI-R1", "SC Purchase Invoice", "items", 1, item=self.gang, qty=1,
                   rate=1785725, amount=1785725, warehouse="R10G3-WH")
        # hóa đơn chỉ một phần dòng trong kho lọc: round_vnd theo hóa đơn
        _raw("SC Purchase Invoice", "R10G3-PI-R2", supplier=SUP, invoice_date=nowdate(), vat_rate=8,
             subtotal=300003, vat_amount=24000, grand_total=324003, docstatus=1, status="Approved")
        _raw_child("SC PI Item", "R10G3-PIR2-1", "R10G3-PI-R2", "SC Purchase Invoice", "items", 1, item=self.bong, qty=1,
                   rate=200003, amount=200003, warehouse="R10G3-WH")
        _raw_child("SC PI Item", "R10G3-PIR2-2", "R10G3-PI-R2", "SC Purchase Invoice", "items", 2, item=self.bong, qty=1,
                   rate=100000, amount=100000, warehouse="R10G3-WH2")
        out = period_cost_report(nowdate(), nowdate(), warehouse="R10G3-WH")
        self.assertEqual(flt(out["net_total"]), 1985728)
        self.assertEqual(flt(out["vat_total"]), 178573 + 16000)  # 200.003 × 8% = 16.000,24 → 16.000
        self.assertEqual(flt(out["total_cost"]), round(flt(out["total_cost"])))

    # ---------------- R10-G3-10: số HĐ NCC không lấy số đã dùng ----------------
    def test_10_supplier_invoice_no_not_reused(self):
        s = _src("m8_accounting", "doctype", "sc_purchase_invoice", "sc_purchase_invoice.py")
        self.assertIn("UX-R10-G3-10", s)
        self.assertIn("find_duplicate_invoice(pr.supplier, _inv_no)", s)  # UX-R11-G3: so ký hiệu + số chuẩn hóa

    # ---------------- R10-G3-11: xem trước luồng duyệt ----------------
    def test_11_preview_pending_hides_temp_steps(self):
        from supplycore.utils import approval as eng
        _raw("SC Purchase Invoice", "R10G3-PI-V", supplier=SUP, invoice_date=nowdate(), vat_rate=0, subtotal=84000,
             grand_total=84000, three_way_match_status="Mismatch", docstatus=0, approval_status="Nháp")
        doc = frappe.get_doc("SC Purchase Invoice", "R10G3-PI-V")
        with patch(PI_PATH + ".SCPurchaseInvoice._vat_unset_rows", lambda self: [frappe._dict(idx=1, item="x")]):
            s = eng.summary(doc)
        self.assertEqual(s["steps"], [])
        self.assertIn("Chưa xác định thuế suất", s["preview_pending"])
        with patch(PI_PATH + ".SCPurchaseInvoice._vat_unset_rows", lambda self: []):
            self.assertIsNone(eng.summary(doc)["preview_pending"])

    # ---------------- R10-G3-12: nhãn trả lại ----------------
    def test_12_returned_flag(self):
        from supplycore.utils import approval as eng
        _raw("SC Purchase Invoice", "R10G3-PI-T", supplier=SUP, invoice_date=nowdate(), docstatus=0, approval_status="Từ chối")
        doc = frappe.get_doc("SC Purchase Invoice", "R10G3-PI-T")
        doc.append("approval_log", {"action": eng.LOG_SUBMIT, "user": "Administrator"})
        doc.append("approval_log", {"action": eng.LOG_RESET, "user": "Administrator", "comment": "KTT trả lại"})
        self.assertTrue(eng.summary(doc)["returned"])
        doc.append("approval_log", {"action": eng.LOG_REJECT, "user": "Administrator"})
        self.assertFalse(eng.summary(doc)["returned"])
        f = _front("detail-configs.js")
        self.assertIn("Đã trả lại để sửa", f)
        self.assertIn("info.returned ? 'Đã trả lại'", _front("components", "ApprovalCard.vue"))

    # ---------------- R10-G3-06..09, 13: giao diện ----------------
    def test_ui_small_fixes(self):
        dv = _front("pages", "DocView.vue")
        self.assertIn("!(apprInfo?.enabled && apprInfo?.can_withdraw && !apprInfo?.can_approve)", dv)  # 06
        self.assertIn("doctype.value === 'SC E-Invoice Inbox' && ['Đã tạo hóa đơn', 'Từ chối']", dv)  # 07
        act = _front("actions.js")
        self.assertIn("when: (d) => ['Mới', 'Chênh lệch', 'Đã khớp'].includes(d.status) && !d.__islocal", act)  # 07
        self.assertIn("module: 'm8', label: 'Khóa kỳ'", _front("modules.js"))  # 08
        self.assertIn(":disabled=\"running || missingRequired\"", _front("components", "ActionPanel.vue"))  # 08
        self.assertIn("'SC Supplier Reconciliation'])", dv)  # 09
        api = _front("api.js")
        self.assertIn("PERM_VERB", api)  # 13
        self.assertIn("if (!m && body._error_message)", api)
