"""F34 — Đề nghị thanh toán. bench --site <site> run-tests --module supplycore.tests.test_f34_payment_request"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, getdate, nowdate

from supplycore.utils import payment_request as pr


class TestF34PaymentRequest(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        # HĐ khung chưa có tạm ứng / đề nghị thanh toán nào (dữ liệu tester trên site local có thể đã tạm ứng HĐ khác)
        used = set(frappe.get_all("SC Payment Request", filters={"framework_contract": ["is", "set"]}, pluck="framework_contract"))
        self.fc = next((f for f in frappe.get_all("Framework Contract", filters={"docstatus": 1}, fields=["name", "supplier"],
                                                  order_by="creation asc") if f.name not in used), None) \
            or frappe.db.get_value("Framework Contract", {"docstatus": 1}, ["name", "supplier"], as_dict=True)
        self.sup = self.fc.supplier
        # giấy báo nợ chưa cấn trừ của dữ liệu tester (UX-V52-05) không làm lệch công nợ ròng của test — rollback ở tearDown
        frappe.db.sql("""UPDATE `tabSC Purchase Invoice` SET docstatus = 2 WHERE supplier = %s AND docstatus = 1
            AND (COALESCE(is_debit_note, 0) = 1 OR COALESCE(is_credit_note, 0) = 1)""", self.sup)
        frappe.db.set_value("SC Supplier", self.sup, {"bank_account_no": "0123456789", "bank_name": "Vietcombank",
                                                      "bank_account_holder": "CONG TY TNHH THU NGHIEM", "bank_verified": 1,
                                                      "disabled": 0, "blacklist_flag": 0})
        self.item = frappe.db.get_value("SC Item", {"disabled": 0, "name": ["not like", "TEST-UX%"], "item_group": ["is", "set"]}, ["name", "uom"], as_dict=True)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _pi(self, amount=100_000_000, hold=False, no=None):
        pi = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": self.sup, "supplier_invoice_no": no or frappe.generate_hash(length=8),
                             "invoice_date": nowdate(), "vat_rate": 0,
                             "items": [{"item": self.item.name, "uom": self.item.uom, "qty": 1, "rate": amount}]})
        pi.insert()
        pi.submit()
        if hold:
            frappe.db.set_value("SC Purchase Invoice", pi.name, "payment_hold", 1)
        return pi.name

    def _req(self, rows, **kw):
        return frappe.get_doc(dict({"doctype": "SC Payment Request", "supplier": self.sup, "request_type": "Thanh toán",
                                    "funding_source": "Nguồn thu sự nghiệp",
                                    "invoices": [{"purchase_invoice": p, "amount_to_pay": a, "advance_deduct": d} for p, a, d in rows]},
                                   **kw)).insert()

    def test_ac01_open_requests_cap(self):
        pi = self._pi()
        self._req([(pi, 60_000_000, 0)])
        with self.assertRaises(frappe.ValidationError):
            self._req([(pi, 50_000_000, 0)])
        self._req([(pi, 40_000_000, 0)])  # vừa đủ còn nợ

    def test_ac02_payment_entry_allocation_and_status(self):
        pi = self._pi()
        r = self._req([(pi, 100_000_000, 0)])
        self.assertTrue(any(d.reference_name == pi for d in r.docs_checklist))
        r.submit()
        self.assertEqual(r.status, "Đã duyệt")
        pes = r.make_payment_entry()["payment_entries"]
        pe = frappe.get_doc("SC Payment Entry", pes[0])
        self.assertEqual([(x.purchase_invoice, flt(x.allocated_amount)) for x in pe.references], [(pi, 100_000_000)])
        pe.submit()
        r.reload()
        self.assertEqual((r.status, flt(r.paid_amount)), ("Đã chi", 100_000_000))
        self.assertAlmostEqual(flt(frappe.db.get_value("SC Purchase Invoice", pi, "outstanding_amount")), 0)

    def test_e4_partial(self):
        pi = self._pi()
        r = self._req([(pi, 100_000_000, 0)])
        r.submit()
        pe = frappe.get_doc("SC Payment Entry", r.make_payment_entry()["payment_entries"][0])
        pe.amount = 30_000_000
        pe.references[0].allocated_amount = 30_000_000
        pe.save()
        pe.submit()
        r.reload()
        self.assertEqual(r.status, "Đã chi một phần")
        pe2 = frappe.get_doc("SC Payment Entry", r.make_payment_entry()["payment_entries"][0])
        self.assertEqual(flt(pe2.amount), 70_000_000)

    def test_e1_hold_blocked(self):
        pi = self._pi(hold=True)
        with self.assertRaises(frappe.ValidationError):
            self._req([(pi, 1_000_000, 0)])

    def test_e3_bank_unverified(self):
        pi = self._pi()
        frappe.db.set_value("SC Supplier", self.sup, "bank_verified", 0)
        with self.assertRaises(frappe.ValidationError):
            self._req([(pi, 1_000_000, 0)])

    def test_status_follows_approval(self):
        from supplycore.utils import approval
        pi = self._pi()
        r = self._req([(pi, 10_000_000, 0)])
        approval.start(r)
        r.reload()
        self.assertEqual(r.status, "Chờ KTT")

    def test_e2_advance_and_deduction(self):
        frappe.db.set_value("Framework Contract", self.fc.name, {"sc_advance_pct": 10, "sc_advance_paid": 0, "sc_advance_deducted": 0})
        tv = 1_000_000_000
        frappe.db.set_value("Framework Contract", self.fc.name, "total_value", tv)
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({"doctype": "SC Payment Request", "supplier": self.sup, "request_type": "Tạm ứng",
                            "framework_contract": self.fc.name, "advance_amount": tv * 0.2}).insert()
        adv = frappe.get_doc({"doctype": "SC Payment Request", "supplier": self.sup, "request_type": "Tạm ứng",
                              "framework_contract": self.fc.name, "advance_amount": 5_000_000}).insert()
        adv.submit()
        pe = frappe.get_doc("SC Payment Entry", adv.make_payment_entry()["payment_entries"][0])
        pe.submit()
        self.assertEqual(flt(frappe.db.get_value("Framework Contract", self.fc.name, "sc_advance_paid")), 5_000_000)
        pi = self._pi(20_000_000)
        from unittest.mock import patch  # UX-V102-02: hóa đơn phải thuộc hợp đồng mới khấu trừ được
        with self.assertRaises(frappe.ValidationError):
            self._req([(pi, 20_000_000, 5_000_000)], framework_contract=self.fc.name)
        with patch("supplycore.utils.payment_request.contract_of_pi", return_value=self.fc.name):
            r = self._req([(pi, 20_000_000, 5_000_000)], framework_contract=self.fc.name)
        self.assertEqual(flt(r.net_total), 15_000_000)
        r.submit()
        pes = [frappe.get_doc("SC Payment Entry", n) for n in r.make_payment_entry()["payment_entries"]]
        self.assertEqual(sorted((p.payment_method, flt(p.amount)) for p in pes),
                         [("Bank Transfer", 15_000_000), ("Khấu trừ tạm ứng", 5_000_000)])
        for p in pes:
            p.submit()
        r.reload()
        self.assertEqual(r.status, "Đã chi")
        self.assertEqual(flt(frappe.db.get_value("Framework Contract", self.fc.name, "sc_advance_deducted")), 5_000_000)
        self.assertFalse(frappe.get_all("SC GL Entry", filters={"voucher_no": [p.name for p in pes if p.payment_method == "Khấu trừ tạm ứng"][0]}))

    def test_due_date_from_contract(self):
        po = frappe.db.get_value("SC Purchase Order Item", {"sc_framework_contract": self.fc.name, "docstatus": 1}, "parent")
        if not po:
            self.skipTest("Không có PO theo hợp đồng")
        frappe.db.set_value("Framework Contract", self.fc.name, "sc_payment_terms_days", 90)
        pi = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": self.sup, "purchase_order": po, "invoice_date": "2026-01-10", "items": []})
        self.assertEqual(getdate(pr.due_date_for(pi)), getdate("2026-04-10"))

    def test_due_alert(self):
        pi = self._pi(1_000_000)
        frappe.db.set_value("SC Purchase Invoice", pi, "due_date", add_days(nowdate(), 5))
        pr.daily_due_alert()
        pr.daily_due_alert()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "invoice_due", "reference_name": pi}))
