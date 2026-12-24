"""UX-R9-G3: lỗi lượt test 9 nhóm G3 (HĐĐT nhiều đơn mua, VAT theo dòng, rút lại / trả lại chờ KTT ghi lùi, giấy báo nợ trên
lịch thanh toán, lũy kế sổ kho khi hủy, định dạng tiền, approval.info). Không phụ thuộc dữ liệu tester; mọi ghi đều rollback."""
import os
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate

KTT = "test.ktt@sc.local"
SUP = "R9G3-SUP-TEST"


def _src(*parts):
    return open(os.path.join(frappe.get_app_path("supplycore"), *parts), encoding="utf-8").read()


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


class TestUxR9G3(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---------------- R9-G3-01 / 06: HĐĐT nhiều đơn mua ----------------
    def _setup_pos(self):
        its = _stock_items(3)
        if len(its) < 3:
            self.skipTest("Thiếu vật tư")
        self.bong, self.gac, self.gang = its
        if not frappe.db.exists("SC Supplier", SUP):
            _raw("SC Supplier", SUP, supplier_name="R9G3 NCC test")
        uom = frappe.db.get_value("SC Item", self.bong, "uom")
        _raw("SC Purchase Order", "R9G3-PO-A", supplier=SUP, transaction_date=nowdate(), schedule_date=nowdate(),
             grand_total=160000, docstatus=1)
        _raw_child("SC Purchase Order Item", "R9G3-POA-1", "R9G3-PO-A", "SC Purchase Order", "items", 1,
                   item=self.bong, qty=10, uom=uom, rate=12000, amount=120000)
        _raw_child("SC Purchase Order Item", "R9G3-POA-2", "R9G3-PO-A", "SC Purchase Order", "items", 2,
                   item=self.gac, qty=5, uom=uom, rate=8000, amount=40000)
        _raw("SC Purchase Order", "R9G3-PO-B", supplier=SUP, transaction_date=nowdate(), schedule_date=nowdate(),
             grand_total=100000, docstatus=1)
        _raw_child("SC Purchase Order Item", "R9G3-POB-1", "R9G3-PO-B", "SC Purchase Order", "items", 1,
                   item=self.gang, qty=4, uom=uom, rate=25000, amount=100000)
        # hóa đơn từ HĐĐT gồm bông (PO A) + găng (PO B), đầu phiếu gắn PO A, đã ghi sổ
        _raw("SC Purchase Invoice", "R9G3-PI-X", supplier=SUP, invoice_date=nowdate(), purchase_order="R9G3-PO-A",
             subtotal=220000, grand_total=232000, vat_amount=12000, docstatus=1, status="Approved")
        _raw_child("SC PI Item", "R9G3-PIX-1", "R9G3-PI-X", "SC Purchase Invoice", "items", 1, item=self.bong, qty=10,
                   uom=uom, rate=12000, amount=120000, po_item_ref="R9G3-POA-1")
        _raw_child("SC PI Item", "R9G3-PIX-2", "R9G3-PI-X", "SC Purchase Invoice", "items", 2, item=self.gang, qty=4,
                   uom=uom, rate=25000, amount=100000, po_item_ref="R9G3-POB-1")
        self.uom = uom

    def _new_pi(self, lines):
        d = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": SUP, "invoice_date": nowdate(),
                            "purchase_order": "R9G3-PO-A", "vat_rate": 0,
                            "items": [{"item": it, "qty": q, "uom": self.uom, "rate": r, "amount": q * r, "po_item_ref": ref}
                                      for it, q, r, ref in lines]})
        d.subtotal = sum(q * r for _i, q, r, _f in lines)
        d.vat_amount = 0
        return d

    def test_01_billed_per_line(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import po_billed_subtotal
        self._setup_pos()
        self.assertEqual(po_billed_subtotal("R9G3-PO-A"), 120000)
        self.assertEqual(po_billed_subtotal("R9G3-PO-B"), 100000)
        self.assertEqual(po_billed_subtotal("R9G3-PO-A", exclude="R9G3-PI-X"), 0)

    def test_01_rest_of_first_po_not_blocked(self):
        self._setup_pos()
        d = self._new_pi([(self.gac, 5, 8000, "R9G3-POA-2")])
        d._three_way_match()  # 120.000 + 40.000 = 160.000 ≤ đơn mua → không chặn
        self.assertNotEqual(d.three_way_match_status, "Not Applicable")

    def test_01_real_overage_still_blocked_and_06_format(self):
        self._setup_pos()
        d = self._new_pi([(self.gac, 5, 16000, "R9G3-POA-2")])  # 120.000 + 80.000 = 200.000 > 168.000
        with self.assertRaises(frappe.ValidationError) as cm:
            d._three_way_match()
        msg = str(cm.exception)
        self.assertIn("đã lập hóa đơn khác 120.000 ₫", msg)
        self.assertIn("còn được lập tối đa 48.000 ₫", msg)
        self.assertNotIn(",00", msg)

    def test_01_multi_po_invoice_checks_each_po(self):
        self._setup_pos()
        # gạc (PO A, còn 40.000) + găng (PO B đã lập đủ 100.000) → PO B vượt
        d = self._new_pi([(self.gac, 5, 8000, "R9G3-POA-2"), (self.gang, 4, 25000, "R9G3-POB-1")])
        with self.assertRaises(frappe.ValidationError) as cm:
            d._three_way_match()
        self.assertIn("R9G3-PO-B", str(cm.exception))
        # chỉ phần còn lại của từng đơn mua → không chặn
        frappe.db.delete("SC PI Item", {"name": "R9G3-PIX-2"})
        d = self._new_pi([(self.gac, 5, 8000, "R9G3-POA-2"), (self.gang, 4, 25000, "R9G3-POB-1")])
        d._three_way_match()

    # ---------------- R9-G3-02: VAT theo dòng ----------------
    def test_02_line_vat_totals(self):
        its = _stock_items(2)
        if len(its) < 2:
            self.skipTest("Thiếu vật tư")
        d = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": SUP, "sc_vat_by_line": 1, "vat_rate": 0,
                            "items": [{"item": its[0], "qty": 10, "rate": 12000, "vat_rate": 10},
                                      {"item": its[1], "qty": 4, "rate": 25000, "vat_rate": 5, "vat_category": "KCT"}]})
        d._compute_totals()
        self.assertEqual(flt(d.vat_amount), 12000)
        self.assertEqual(flt(d.grand_total), 232000)
        self.assertEqual(flt(d.vat_rate), 10)
        self.assertEqual(flt(d.items[1].vat_rate), 0)
        self.assertFalse(d.vat_category)
        d.items[0].vat_rate = 7
        with self.assertRaises(frappe.ValidationError):
            d._compute_totals()
        # một thuế suất: hành vi cũ
        d2 = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": SUP, "vat_rate": 8,
                             "items": [{"item": its[0], "qty": 1, "rate": 100000}]})
        d2._compute_totals()
        self.assertEqual(flt(d2.vat_amount), 8000)

    def test_02_debit_note_takes_line_vat(self):
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import _copy_line_vat
        its = _stock_items(2)
        if len(its) < 2:
            self.skipTest("Thiếu vật tư")
        _raw("SC Purchase Invoice", "R9G3-PI-L", supplier=SUP, sc_vat_by_line=1, vat_rate=10, docstatus=1)
        _raw_child("SC PI Item", "R9G3-PIL-1", "R9G3-PI-L", "SC Purchase Invoice", "items", 1, item=its[0], vat_rate=10, qty=1, rate=1)
        _raw_child("SC PI Item", "R9G3-PIL-2", "R9G3-PI-L", "SC Purchase Invoice", "items", 2, item=its[1], vat_rate=0,
                   vat_category="KCT", qty=1, rate=1)
        dn = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": SUP, "vat_rate": 10, "is_debit_note": 1,
                             "items": [{"item": its[0], "qty": 1, "rate": 12000}, {"item": its[1], "qty": 1, "rate": 25000}]})
        _copy_line_vat(dn, "R9G3-PI-L")
        self.assertEqual(dn.sc_vat_by_line, 1)
        dn._compute_totals()
        self.assertEqual(flt(dn.vat_amount), 1200)
        # trả riêng dòng KCT → một thuế suất, đầu phiếu KCT
        dn2 = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": SUP, "vat_rate": 10, "is_debit_note": 1,
                              "items": [{"item": its[1], "qty": 1, "rate": 25000}]})
        _copy_line_vat(dn2, "R9G3-PI-L")
        self.assertEqual((dn2.sc_vat_by_line, flt(dn2.vat_rate), dn2.vat_category), (0, 0, "KCT"))

    def test_02_legacy_average_rate_uses_einvoice_lines(self):
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import _copy_line_vat
        its = _stock_items(2)
        if len(its) < 2:
            self.skipTest("Thiếu vật tư")
        _raw("SC Purchase Invoice", "R9G3-PI-OLD", supplier=SUP, vat_rate=5.454545, sc_einvoice="R9G3-EI", docstatus=1)
        _raw_child("SC E-Invoice Line", "R9G3-EIL-1", "R9G3-EI", "SC E-Invoice", "lines", 1, item=its[0], vat_pct=10)
        _raw_child("SC E-Invoice Line", "R9G3-EIL-2", "R9G3-EI", "SC E-Invoice", "lines", 2, item=its[1], vat_pct=0,
                   vat_category="KCT")
        dn = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": SUP, "vat_rate": 5.454545, "is_debit_note": 1,
                             "items": [{"item": its[0], "qty": 1, "rate": 12000}]})
        _copy_line_vat(dn, "R9G3-PI-OLD")
        self.assertEqual(flt(dn.vat_rate), 10)  # không còn 5,454545% → giấy báo nợ lập được

    def test_02_report_uses_line_vat(self):
        from supplycore.m8_accounting.api.financial_reports import period_cost_report
        its = _stock_items(2)
        if len(its) < 2:
            self.skipTest("Thiếu vật tư")
        _raw("SC Purchase Invoice", "R9G3-PI-R", supplier=SUP, invoice_date=nowdate(), sc_vat_by_line=1, vat_rate=10,
             subtotal=220000, vat_amount=12000, grand_total=232000, docstatus=1, status="Approved")
        _raw_child("SC PI Item", "R9G3-PIR-1", "R9G3-PI-R", "SC Purchase Invoice", "items", 1, item=its[0], qty=10, rate=12000,
                   amount=120000, vat_rate=10, warehouse="R9G3-WH")
        _raw_child("SC PI Item", "R9G3-PIR-2", "R9G3-PI-R", "SC Purchase Invoice", "items", 2, item=its[1], qty=4, rate=25000,
                   amount=100000, vat_rate=0, vat_category="KCT", warehouse="R9G3-WH")
        out = period_cost_report(nowdate(), nowdate(), warehouse="R9G3-WH")
        self.assertEqual(flt(out["net_total"]), 220000)
        self.assertEqual(flt(out["vat_total"]), 12000)

    def test_02_einvoice_and_auto_debit_notice(self):
        s = _src("utils", "einvoice", "__init__.py")
        self.assertIn('"sc_vat_by_line": 1 if by_line else 0', s)
        s = _src("supplycore", "doctype", "sc_purchase_receipt", "sc_purchase_receipt.py")
        self.assertIn("Chưa lập được giấy báo nợ", s)

    # ---------------- R9-G3-03: rút lại / trả lại khi chờ KTT ghi lùi ----------------
    def _pending_pe(self, name):
        from supplycore.utils.backdate_post import MARK
        if not frappe.db.exists("User", KTT):
            self.skipTest("Thiếu KTT")
        _raw("SC Payment Entry", name, supplier=frappe.db.get_value("SC Supplier", {}, "name"), payment_date=nowdate(),
             amount=495000, approval_status="Đã duyệt", current_step=0, owner="Administrator")
        frappe.get_doc({"doctype": "ToDo", "allocated_to": KTT, "reference_type": "SC Payment Entry", "reference_name": name,
                        "description": f"{MARK} test R9-G3-03", "status": "Open"}).insert(ignore_permissions=True)
        return name

    def test_03_engine_withdraw_closes_ktt_task(self):
        from supplycore.utils import approval as eng
        from supplycore.utils import backdate_post as bp
        name = self._pending_pe("R9G3-PE-W")
        with patch.object(bp, "_is_ktt", return_value=False):
            self.assertTrue(bp.backdate_status("SC Payment Entry", name)["can_withdraw"])
        eng.withdraw(frappe.get_doc("SC Payment Entry", name))
        self.assertFalse(bp.is_pending("SC Payment Entry", name))
        self.assertEqual(frappe.db.get_value("SC Payment Entry", name, "approval_status"), "Nháp")

    def test_03_backdate_withdraw_uses_engine(self):
        from supplycore.utils import backdate_post as bp
        name = self._pending_pe("R9G3-PE-B")
        out = bp.withdraw_backdate_request("SC Payment Entry", name)
        self.assertEqual(out["approval_status"], "Nháp")
        self.assertFalse(bp.is_pending("SC Payment Entry", name))

    def test_03_ktt_returns_to_owner(self):
        from supplycore.utils import backdate_post as bp
        name = self._pending_pe("R9G3-PE-R")
        with patch.object(bp, "_is_ktt", return_value=False):
            with self.assertRaises(frappe.PermissionError):
                bp.return_backdate_request("SC Payment Entry", name, "sai ngày chứng từ")
        with patch.object(bp, "_is_ktt", return_value=True):
            with self.assertRaises(frappe.ValidationError):
                bp.return_backdate_request("SC Payment Entry", name, "abc")
            bp.return_backdate_request("SC Payment Entry", name, "sai ngày chứng từ")
        self.assertFalse(bp.is_pending("SC Payment Entry", name))
        self.assertEqual(frappe.db.get_value("SC Payment Entry", name, "approval_status"), "Từ chối")
        self.assertTrue(frappe.db.exists("Comment", {"reference_name": name, "content": ["like", "%trả lại%sai ngày chứng từ%"]}))
        self.assertIn("returnBackdate", open(os.path.join(frappe.get_app_path("supplycore"), "..", "frontend", "src", "pages",
                                                          "MyApprovals.vue"), encoding="utf-8").read())

    # ---------------- R9-G3-04 ----------------
    def test_04_debit_note_skips_blocked_rows(self):
        from supplycore.utils import payment_request as pr
        rows = [frappe._dict(name="locked", supplier="S", available=222000, blockers=["thiếu CQ"]),
                frappe._dict(name="a", supplier="S", available=130000, blockers=[]),
                frappe._dict(name="b", supplier="S", available=2700000, blockers=[])]
        with patch.object(pr, "supplier_credits", return_value={"S": {"left": 10000.0, "names": ["DN"]}}):
            pr.allocate_debit_notes(rows)
        self.assertEqual([r.available for r in rows], [222000, 120000, 2700000])
        self.assertFalse(rows[0].get("credit_applied"))

    # ---------------- R9-G3-05 ----------------
    def test_05_cancel_same_timestamp_reposts(self):
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import (
            SCStockLedgerEntry, flush_cancel_reposts)
        its = _stock_items(1)
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0}, "name")
        if not its or not wh:
            self.skipTest("Thiếu dữ liệu")
        it, batch = its[0], "R9G3-BATCH-T"
        _raw("SC Batch", batch, item=it, batch_no=batch)
        SCStockLedgerEntry.post(it, wh, 10, "SC Stock Entry", "R9G3-SE-0", batch=batch, posting_date="2026-12-01",
                                posting_time="08:00:00")
        a = SCStockLedgerEntry.post(it, wh, -1, "SC Stock Entry", "R9G3-SE-A", batch=batch, posting_date="2026-12-02",
                                    posting_time="16:15:48")
        b = SCStockLedgerEntry.post(it, wh, -1, "SC Stock Entry", "R9G3-SE-B", batch=batch, posting_date="2026-12-02",
                                    posting_time="16:15:48")
        SCStockLedgerEntry.post(it, wh, 1, "SC Stock Entry", "R9G3-SE-A", batch=batch, voucher_detail_no=a + "-CANCEL")
        frappe.db.set_value("SC Stock Ledger Entry", a, "is_cancelled", 1)
        frappe.db.sql("UPDATE `tabSC Stock Ledger Entry` SET is_cancelled = 1 WHERE voucher_detail_no = %s", (a + "-CANCEL",))
        self.assertGreaterEqual(flush_cancel_reposts(), 1)
        self.assertEqual(flt(frappe.db.get_value("SC Stock Ledger Entry", b, "balance_qty")), 9)

    # ---------------- approval.info: approval_steps sai dữ liệu ----------------
    def test_approval_steps_bad_data(self):
        from supplycore.utils import approval as eng
        d = frappe._dict(approval_steps='["/private/files/x.pdf"]', current_step=0)
        self.assertIsNone(eng.current_step(d))
        self.assertEqual(eng._steps(frappe._dict(approval_steps='{"a": 1}')), [])

    def test_approval_engine_fields_not_writable_via_api(self):
        from supplycore.utils import approval as eng
        name = frappe.db.get_value("SC Dispensing Request", {"docstatus": 0}, "name")
        if not name:
            self.skipTest("Thiếu dữ liệu")
        doc = frappe.get_doc("SC Dispensing Request", name)
        doc._doc_before_save = frappe.get_doc("SC Dispensing Request", name)
        doc.approval_steps = '["/private/files/x.pdf"]'
        with patch.object(eng, "_direct_api_save", return_value=True):
            eng._keep_engine_fields(doc)
        self.assertEqual(doc.approval_steps, doc._doc_before_save.approval_steps)
