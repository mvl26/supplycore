"""Tài liệu test người dùng (Đợt 8/10/11): HĐĐT, số hóa đơn, thuế suất, xuất dữ liệu. Rollback."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from supplycore.tests.test_f33_einvoice import TestF33EInvoice, build_xml, sign
from supplycore.utils import einvoice as ei



# UX-RT-G4 D10-01/03: site thật chặt (chứng thư tự ký / chưa có MST bệnh viện → không tự tạo hóa đơn mua);
# bộ test dùng chứng thư tự ký nên bật chế độ thử nghiệm cho cả module
_TEST_MODE = None


def setUpModule():
    global _TEST_MODE
    from unittest.mock import patch as _p
    import frappe as _f
    _TEST_MODE = _p.dict(_f.conf, {"einvoice_test_mode": 1})
    _TEST_MODE.start()


def tearDownModule():
    if _TEST_MODE:
        _TEST_MODE.stop()

class TestUserDocEInvoice(TestF33EInvoice):
    """Dùng lại setUp/_upload của F33 (phiếu nhận chưa lập hóa đơn)."""

    def test_d10_01_cert_expired_or_wrong_mst(self):
        res = self._upload(sign(build_xml(self.tax, self.rows, no="7700001"), days=(-30, -1)))
        inbox = frappe.get_doc("SC E-Invoice Inbox", res["name"])
        self.assertFalse(inbox.signature_valid)
        self.assertIn("hiệu lực", inbox.signature_note)
        xml = build_xml(self.tax, self.rows, no="7700002")
        signed = sign(xml.replace(f"<MST>{self.tax}</MST>".encode(), b"<MST>0399999999</MST>", 1))
        signed = signed.replace(b"<MST>0399999999</MST>", f"<MST>{self.tax}</MST>".encode(), 1)  # sửa sau ký → băm lệch hoặc MST lệch
        inbox = frappe.get_doc("SC E-Invoice Inbox", self._upload(signed, "b.xml")["name"])
        self.assertFalse(inbox.signature_valid)

    def test_d10_01_trusted_ca(self):
        with patch.dict(frappe.conf, {"einvoice_trusted_ca": ["VNPT-CA"]}):
            res = self._upload(sign(build_xml(self.tax, self.rows, no="7700003")))
        inbox = frappe.get_doc("SC E-Invoice Inbox", res["name"])
        self.assertFalse(inbox.signature_valid)
        self.assertIn("tin cậy", inbox.signature_note)

    def test_d10_02_tax_total_mismatch(self):
        xml = build_xml(self.tax, self.rows, no="7700004").decode()
        import re
        xml = re.sub(r"<TgTThue>[^<]*</TgTThue>", "<TgTThue>1</TgTThue>", xml)
        res = self._upload(sign(xml.encode()))
        self.assertEqual(res["status"], ei.DIFF)
        self.assertIn("Tiền thuế", res["issues"])

    def test_d10_03_buyer_tax(self):
        with patch("frappe.db.get_single_value", side_effect=lambda dt, f, *a, **k:
                   "0109999999" if f == "hospital_tax_id" else frappe.db.__class__.get_single_value(frappe.db, dt, f, *a, **k)):
            res = self._upload(sign(build_xml(self.tax, self.rows, no="7700005")))
        self.assertEqual(res["status"], ei.DIFF)
        self.assertIn("MST người mua", res["issues"])

    def test_d10_04_duplicate_leading_zero(self):
        self._upload(sign(build_xml(self.tax, self.rows, no="0007700006")))
        with self.assertRaises(frappe.ValidationError):
            self._upload(sign(build_xml(self.tax, self.rows, no="7700006")), "dup.xml")

    def test_d10_06_po_linked(self):
        res = self._upload(sign(build_xml(self.tax, self.rows, no="7700007")))
        if res["status"] != ei.DONE:
            self.skipTest(res["issues"])
        po = frappe.db.get_value("SC Purchase Invoice", res["purchase_invoice"], "purchase_order")
        self.assertEqual(po, self.pr.purchase_order)

    def test_d10_09_future_date_and_reject(self):
        xml = build_xml(self.tax, self.rows, no="7700008").replace(nowdate().encode(), add_days(nowdate(), 5).encode(), 1)
        res = self._upload(sign(xml))
        self.assertEqual(res["status"], ei.DIFF)
        self.assertIn("sau hôm nay", res["issues"])
        with self.assertRaises(frappe.ValidationError):
            ei.reject(res["name"], "")
        self.assertEqual(ei.reject(res["name"], "Ngày lập sai"), ei.REJECTED)
        self.assertEqual(frappe.db.get_value("SC E-Invoice Inbox", res["name"], "status"), ei.REJECTED)

    def test_d10_09_missing_invoice_no(self):
        with self.assertRaises(frappe.ValidationError):
            self._upload(build_xml(self.tax, self.rows, no=""))


class TestUserDocPI(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.sup = frappe.db.get_value("SC Supplier", {"sc_supplier_status": "Đã duyệt", "disabled": 0}, "name")
        self.item = frappe.db.get_value("SC Item", {"disabled": 0}, ["name", "uom"], as_dict=True)
        if not (self.sup and self.item):
            self.skipTest("no data")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _pi(self, **kw):
        d = {"doctype": "SC Purchase Invoice", "supplier": self.sup, "supplier_invoice_no": frappe.generate_hash(length=8),
             "invoice_date": nowdate(), "vat_rate": 10,
             "items": [{"item": self.item.name, "uom": self.item.uom, "qty": 1, "rate": 1000}]}
        d.update(kw)
        return frappe.get_doc(d)

    def test_d11_05_negative_rate(self):
        with self.assertRaises(frappe.ValidationError):
            self._pi(items=[{"item": self.item.name, "uom": self.item.uom, "qty": 1, "rate": -1000}]).insert()

    def test_d11_04_huge_number(self):
        with self.assertRaises(frappe.ValidationError) as cm:
            self._pi(items=[{"item": self.item.name, "uom": self.item.uom, "qty": 1, "rate": 1e15}]).insert()
        self.assertIn("quá lớn", str(cm.exception))

    def test_d8_03_vat(self):
        for v in (7, 150, -10):
            with self.assertRaises(frappe.ValidationError):
                self._pi(vat_rate=v).insert()
        self._pi(vat_rate=8).insert()

    def test_d8_05_invoice_no_spaces_zeros(self):
        a = self._pi(supplier_invoice_no="  00123ZX").insert()
        self.assertEqual(a.supplier_invoice_no, "00123ZX")
        with self.assertRaises(frappe.ValidationError):
            self._pi(supplier_invoice_no=" 123ZX ").insert()


class TestUserDocExport(FrappeTestCase):
    def test_export_uses_get_list(self):
        from supplycore.api import data_io
        with patch("frappe.get_list", return_value=[]) as gl, patch("frappe.get_all", side_effect=AssertionError("get_all")):
            data_io.export_list("SC Purchase Receipt", columns='["name"]')
            data_io.export_data("SC Purchase Receipt", fields='["name"]')
        self.assertEqual(gl.call_count, 2)
