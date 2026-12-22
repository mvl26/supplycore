"""F35 — Đối chiếu công nợ NCC. bench --site <site> run-tests --module supplycore.tests.test_f35_supplier_recon"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate

from supplycore.utils import supplier_recon as rc


class TestF35SupplierRecon(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.sup = frappe.db.get_value("SC Supplier", {"disabled": 0, "blacklist_flag": 0}, "name")
        frappe.db.set_value("SC Supplier", self.sup, {"bank_account_no": "0123456789", "bank_name": "Vietcombank", "bank_verified": 1,
                                                      "email_id": "ncc-test@example.com"})
        frappe.db.delete("SC Supplier Reconciliation", {"supplier": self.sup})
        self.item = frappe.db.get_value("SC Item", {"disabled": 0, "name": ["not like", "TEST-UX%"], "item_group": ["is", "set"]}, ["name", "uom"], as_dict=True)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _pi(self, amount, date):
        pi = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": self.sup, "supplier_invoice_no": frappe.generate_hash(length=8),
                             "invoice_date": date, "vat_rate": 0,
                             "items": [{"item": self.item.name, "uom": self.item.uom, "qty": 1, "rate": amount}]})
        pi.insert()
        pi.submit()
        return pi.name

    def _pe(self, pi, amount, date):
        pe = frappe.get_doc({"doctype": "SC Payment Entry", "supplier": self.sup, "payment_date": date, "payment_method": "Bank Transfer",
                             "amount": amount, "partial_reason": "Test F35 — chi nhiều đợt",  # UX-D4-16
                             "references": [{"purchase_invoice": pi, "allocated_amount": amount}]})
        pe.insert()
        pe.submit()
        return pe.name

    def _recon(self, f, t):
        return frappe.get_doc({"doctype": "SC Supplier Reconciliation", "supplier": self.sup, "from_date": f, "to_date": t}).insert()

    def test_ac01_closing_equals_gl(self):
        pi = self._pi(10_000_000, "2026-11-10")
        self._pe(pi, 4_000_000, "2026-12-01")
        r = self._recon("2026-10-01", "2026-12-31")
        self.assertAlmostEqual(flt(r.closing), rc.balance(self.sup, "2026-12-31"))
        self.assertGreaterEqual(flt(r.purchases), 10_000_000)
        self.assertGreaterEqual(flt(r.payments), 4_000_000)
        self.assertAlmostEqual(flt(r.closing), flt(r.opening) + flt(r.purchases) - flt(r.returns) - flt(r.payments) + flt(r.other_adjustments))

    def test_ac02_difference_needs_explanation(self):
        self._pi(10_000_000, "2026-11-10")
        r = self._recon("2026-10-01", "2026-11-30")  # UX-R4-G3-04: kỳ đã kết thúc mới chốt được
        r.record_supplier_balance(flt(r.closing) - 2_000_000, "Bản ký scan")
        r.reload()
        self.assertEqual((flt(r.difference), r.status), (2_000_000, "Có chênh lệch"))
        with self.assertRaises(frappe.ValidationError):
            r.submit()
        r.reload()
        r.append("difference_items", {"reference_no": "HD 0001234", "amount": 2_000_000, "explanation": "NCC chưa ghi nhận phiếu chi ngày 30/12"})
        r.save()
        r.submit()
        self.assertEqual(r.status, "Đã chốt")

    def test_br01_backdated_entry_blocks(self):
        q3 = self._recon("2026-07-01", "2026-09-30")
        q3.record_supplier_balance(q3.closing, "Bản ký scan")
        q3.reload()
        q3.submit()
        self._pi(3_000_000, "2026-09-15")  # ghi lùi vào kỳ đã chốt
        q4 = self._recon("2026-10-01", "2026-12-31")
        self.assertEqual(q4.previous_reconciliation, q3.name)
        self.assertTrue(q4.opening_note)
        q4.record_supplier_balance(q4.closing, "Bản ký scan")
        q4.reload()
        with self.assertRaises(frappe.ValidationError):
            q4.submit()

    def test_br02_replacement(self):
        r = self._recon("2026-07-01", "2026-09-30")
        r.record_supplier_balance(r.closing, "Bản ký scan")
        r.reload()
        r.submit()
        r.cancel()
        new = frappe.copy_doc(r)
        new.amended_from = r.name
        new.docstatus = 0
        new.insert()
        new.record_supplier_balance(new.closing, "Bản ký scan")
        new.reload()
        new.submit()
        self.assertEqual(frappe.db.get_value("SC Supplier Reconciliation", r.name, "status"), "Đã thay thế")

    def test_token_confirm(self):
        self._pi(5_000_000, "2026-11-10")
        r = self._recon("2026-10-01", "2026-12-31")
        r.send_to_supplier()
        token = frappe.db.get_value("SC Supplier Reconciliation", r.name, "confirm_token")
        frappe.set_user("Guest")
        self.assertEqual(rc.supplier_confirm(token, "1"), "NCC đã xác nhận")
        with self.assertRaises(frappe.ValidationError):
            rc.supplier_confirm("x" * 30, "1")
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value("SC Supplier Reconciliation", r.name, "supplier_confirm_source"), "NCC qua link")

    def test_batch_and_overlap(self):
        self._pi(1_000_000, "2026-11-10")
        out = rc.create_batch("2026-10-01", "2026-12-31")
        self.assertTrue(any(frappe.db.get_value("SC Supplier Reconciliation", n, "supplier") == self.sup for n in out["created"]))
        with self.assertRaises(frappe.ValidationError):
            self._recon("2026-11-01", "2026-11-30")

    def test_r08_aging_as_of(self):
        from supplycore.m8_accounting.api.financial_reports import ap_aging_report
        pi = self._pi(10_000_000, "2026-11-10")
        self._pe(pi, 4_000_000, "2026-12-01")
        before = {r["name"]: r for r in ap_aging_report(self.sup, "2026-11-20")["rows"]}
        after = {r["name"]: r for r in ap_aging_report(self.sup, nowdate())["rows"]}
        self.assertAlmostEqual(before[pi]["outstanding_amount"], 10_000_000)
        self.assertAlmostEqual(after[pi]["outstanding_amount"], 6_000_000)

    def test_r09_contract_value(self):
        rows = rc.contract_value_execution()
        self.assertTrue(all({"received", "invoiced", "paid", "remaining"} <= set(r) for r in rows))
