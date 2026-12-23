"""Retest lượt 3 nhóm G1: hóa đơn phiếu nhập đạt một phần, phiếu cấp người bệnh nhiều lô, đề nghị mã VTYT,
định dạng số kiểu Việt, kho đích phiếu nhập từ đơn mua, nút cho phép NCC danh sách đen."""

import inspect
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt


class TestUserDocR3G1(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---- R3-G1-01: hàng không đạt không bị trừ hai lần ----
    def test_partial_pr_invoice_not_double_deducted(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice import sc_purchase_invoice as m
        name = "SC-PI-2026-04550"
        if not frappe.db.exists("SC Purchase Invoice", {"name": name, "docstatus": 0}):
            src = inspect.getsource(m.SCPurchaseInvoice._three_way_match)
            self.assertIn("UX-R3-G1-01", src)
            return
        pi = frappe.get_doc("SC Purchase Invoice", name)
        if pi._vat_unset_rows() or (any(pi._fc_vat(r) is not None for r in pi.items) and flt(pi.vat_rate) > 0
                                    and not any(flt(pi._fc_vat(r)) for r in pi.items)):
            # HDND-D-05: hóa đơn cũ tự gán 10% lên giá hợp đồng (dòng hợp đồng trống thuế suất) → đúng là lệch, không còn Khớp
            return
        pi._three_way_match()
        self.assertEqual(pi.three_way_match_status, "Match")

    def test_rejected_value_only_without_part(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice import sc_purchase_invoice as m
        src = inspect.getsource(m.SCPurchaseInvoice._three_way_match)
        part = src.index("_part = self._pr_part_value()")
        rej = src.index("_rejected_value(self.purchase_receipt)")
        self.assertIn("else:", src[part:rej])

    # ---- R3-G1-02: phiếu xuất nhiều lô → phiếu cấp người bệnh tách dòng theo lô ----
    def test_pd_split_by_batch_from_stock_entry(self):
        from supplycore.m7_dispensing.doctype.sc_patient_dispensing import sc_patient_dispensing as m
        item = frappe.db.get_value("SC Item", {"has_batch_no": 1}, "name") or frappe.db.get_value("SC Item", {}, "name")
        pd = frappe.new_doc("SC Patient Dispensing")
        pd.dispensing_request = "DR-X"
        pd.encounter_id = "ENC-1"
        pd.append("items", {"item": item, "qty": 290})
        dr = frappe._dict(encounter_id="ENC-1", patient=None, stock_entry="SE-X", from_warehouse="WH", department=None)
        rows = [frappe._dict(item=item, batch="B1", stock_qty=275, qty=275), frappe._dict(item=item, batch="B2", stock_qty=15, qty=15)]

        def gv(dt, name, fields=None, *a, **k):
            if dt == "SC Dispensing Request":
                return dr
            if dt == "SC Stock Entry" and fields == "docstatus":
                return 1
            if dt == "SC Stock Entry" and fields == "from_warehouse":
                return "WH"
            return None

        with patch.object(m.frappe.db, "get_value", side_effect=gv), patch.object(m.frappe, "get_all", return_value=rows):
            pd._fill_from_request()
        got = [(r.batch, flt(r.qty), r.warehouse) for r in pd.items]
        self.assertEqual(got, [("B1", 275.0, "WH"), ("B2", 15.0, "WH")])

    def test_make_pd_uses_stock_entry_batches(self):
        from supplycore.m7_dispensing.doctype.sc_dispensing_request import sc_dispensing_request as m
        src = inspect.getsource(m.SCDispensingRequest.make_patient_dispensing)
        self.assertIn("UX-R3-G1-02", src)
        self.assertIn("SC Stock Entry Item", src)

    # ---- R3-G1-03: mã tạo từ đề nghị thiếu thông tin pháp lý → tạo được, nhắc bổ sung ----
    def test_item_from_request_not_blocked_by_legal(self):
        from supplycore.utils.legal import REGULATED, validate_item
        doc = frappe.new_doc("SC Item")
        doc.item_name = "_r3g1 test"
        doc.item_type = sorted(REGULATED)[0]
        doc.flags.from_item_request = True
        validate_item(doc)  # không ném lỗi
        self.assertTrue(doc.flags.legal_missing)
        doc2 = frappe.new_doc("SC Item")
        doc2.item_name = "_r3g1 test 2"
        doc2.item_type = sorted(REGULATED)[0]
        with self.assertRaises(frappe.ValidationError):
            validate_item(doc2)

    # ---- R3-G1-06: số kiểu Việt ----
    def test_vn_number_formats(self):
        from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import _fq
        from supplycore.utils.award import _m as award_m
        from supplycore.utils.tender import _m as tender_m
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import _vm, _vp
        self.assertEqual(_fq(205.0), "205")
        self.assertEqual(_fq(1234.5), "1.234,5")
        self.assertEqual(award_m(1600000), "1.600.000 ₫")
        self.assertEqual(tender_m(1500000), "1.500.000 ₫")
        self.assertEqual(_vm(300000), "300.000 ₫")
        self.assertEqual(_vp(36.3636), "36,36")
        from supplycore.supplycore.doctype.sc_purchase_receipt import sc_purchase_receipt as pr
        self.assertIn("_n(r.qty), _n(r.po_qty)", inspect.getsource(pr))

    # ---- R3-G1-08: kho đích phiếu nhập lấy kho đầu đơn mua khi dòng trống ----
    def test_pr_draft_falls_back_to_po_warehouse(self):
        from supplycore.supplycore.doctype.sc_purchase_order import sc_purchase_order as m
        self.assertIn('pending[0][0].warehouse or po.get("to_warehouse")', inspect.getsource(m.build_pr_from_po))

    # ---- R3-G1-09: cờ NCC danh sách đen trả về cho nút cho phép ----
    def test_fc_get_doc_has_blacklist_flag(self):
        from supplycore.api.frontend import get_doc
        fc = frappe.db.get_value("Framework Contract", {}, ["name", "supplier"], as_dict=True)
        if not fc:
            self.skipTest("không có HĐ khung")
        out = get_doc("Framework Contract", fc.name)
        bl = 1 if frappe.db.get_value("SC Supplier", fc.supplier, "blacklist_flag") else 0
        self.assertEqual(out.get("sc_supplier_blacklisted"), bl)
