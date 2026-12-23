"""F33 — Hóa đơn điện tử XML, đối chiếu ba chiều. bench --site <site> run-tests --module supplycore.tests.test_f33_einvoice"""

import base64
import datetime
import hashlib
import os
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate
from lxml import etree

from supplycore.utils import einvoice as ei
from supplycore.utils.einvoice import xmldsig

DS = "http://www.w3.org/2000/09/xmldsig#"


def build_xml(tax_id, lines, no="0000123", series="C26TYY", kind=None, orig=None):
    rows = "".join(f"""<HHDVu><TChat>1</TChat><STT>{i}</STT><MHHDVu>{c}</MHHDVu><THHDVu>{n}</THHDVu><DVTinh>{u}</DVTinh>
<SLuong>{q:g}</SLuong><DGia>{r:g}</DGia><ThTien>{q * r:g}</ThTien><TSuat>{v:g}%</TSuat></HHDVu>"""
                   for i, (c, n, u, q, r, v) in enumerate(lines, 1))
    sub = sum(q * r for _c, _n, _u, q, r, _v in lines)
    tax = sum(q * r * v / 100 for _c, _n, _u, q, r, v in lines)
    lq = f"<TTHDLQuan><TCHDon>{kind}</TCHDon><KHMSHDCLQuan>1</KHMSHDCLQuan><KHHDCLQuan>{orig[0]}</KHHDCLQuan><SHDCLQuan>{orig[1]}</SHDCLQuan></TTHDLQuan>" if kind else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?><HDon><DLHDon Id="data"><TTChung><PBan>2.1.0</PBan><THDon>Hóa đơn giá trị gia tăng</THDon>
<KHMSHDon>1</KHMSHDon><KHHDon>{series}</KHHDon><SHDon>{no}</SHDon><NLap>{nowdate()}</NLap><DVTTe>VND</DVTTe>{lq}</TTChung>
<NDHDon><NBan><Ten>Công ty thử nghiệm</Ten><MST>{tax_id}</MST></NBan><NMua><Ten>Bệnh viện</Ten><MST>0100000000</MST></NMua>
<DSHHDVu>{rows}</DSHHDVu><TToan><TgTCThue>{sub:g}</TgTCThue><TgTThue>{tax:g}</TgTThue><TgTTTBSo>{sub + tax:g}</TgTTTBSo></TToan></NDHDon>
</DLHDon><MCCQT>00ABCDEF0123456789</MCCQT><DSCKS><NBan/></DSCKS></HDon>""".encode()


def sign(xml: bytes, tamper=False, days=(0, 1)):
    """Ký enveloped tham chiếu #data, RSA-SHA256, C14N 1.0 — độc lập với bộ kiểm tra."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    mst = etree.fromstring(xml).findtext("DLHDon/NDHDon/NBan/MST") or "0316123456"  # UX-D10-01: MST chứng thư = MST người bán
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"NCC thu nghiem MST:{mst}")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now + datetime.timedelta(days=days[0]) - datetime.timedelta(minutes=5))
            .not_valid_after(now + datetime.timedelta(days=days[1])).sign(key, hashes.SHA256()))
    root = etree.fromstring(xml)
    data = root.find("DLHDon")
    digest = base64.b64encode(hashlib.sha256(etree.tostring(data, method="c14n")).digest()).decode()
    c14n = "http://www.w3.org/TR/2001/REC-xml-c14n-20010315"
    sig = etree.SubElement(root.find("DSCKS/NBan"), f"{{{DS}}}Signature", nsmap={None: DS})
    si = etree.SubElement(sig, f"{{{DS}}}SignedInfo")
    etree.SubElement(si, f"{{{DS}}}CanonicalizationMethod", Algorithm=c14n)
    etree.SubElement(si, f"{{{DS}}}SignatureMethod", Algorithm="http://www.w3.org/2001/04/xmldsig-more#rsa-sha256")
    ref = etree.SubElement(si, f"{{{DS}}}Reference", URI="#data")
    tr = etree.SubElement(ref, f"{{{DS}}}Transforms")
    etree.SubElement(tr, f"{{{DS}}}Transform", Algorithm=c14n)
    etree.SubElement(ref, f"{{{DS}}}DigestMethod", Algorithm="http://www.w3.org/2001/04/xmlenc#sha256")
    etree.SubElement(ref, f"{{{DS}}}DigestValue").text = digest
    sv = key.sign(etree.tostring(si, method="c14n"), padding.PKCS1v15(), hashes.SHA256())
    etree.SubElement(sig, f"{{{DS}}}SignatureValue").text = base64.b64encode(sv).decode()
    ki = etree.SubElement(etree.SubElement(sig, f"{{{DS}}}KeyInfo"), f"{{{DS}}}X509Data")
    etree.SubElement(ki, f"{{{DS}}}X509Certificate").text = base64.b64encode(cert.public_bytes(serialization.Encoding.DER)).decode()
    if tamper:
        root.find("DLHDon/NDHDon/TToan/TgTTTBSo").text = "1"
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")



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

class TestF33EInvoice(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.files = []
        r = frappe.db.sql("""SELECT pr.name, pr.supplier, s.tax_id FROM `tabSC Purchase Receipt` pr JOIN `tabSC Supplier` s ON s.name = pr.supplier
            WHERE pr.docstatus = 1 AND IFNULL(pr.is_return, 0) = 0 AND IFNULL(s.tax_id, '') != '' AND NOT EXISTS (
              SELECT 1 FROM `tabSC PI Item` x JOIN `tabSC Purchase Invoice` pi ON pi.name = x.parent
              JOIN `tabSC Purchase Receipt Item` pri ON pri.name = x.pr_item_ref WHERE pri.parent = pr.name AND pi.docstatus < 2)
            ORDER BY pr.creation LIMIT 1""", as_dict=True)
        if not r:
            self.skipTest("Không có phiếu nhận chưa lập hóa đơn")
        self.pr = frappe.get_doc("SC Purchase Receipt", r[0].name)
        self.tax = r[0].tax_id
        self.rows = [(it.item, frappe.db.get_value("SC Item", it.item, "item_name"), it.uom, flt(it.qty), flt(it.rate), 10)
                     for it in self.pr.items]

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        for p in self.files:
            if os.path.exists(p):
                os.remove(p)

    def _upload(self, content, name="hd.xml"):
        f = frappe.get_doc({"doctype": "File", "file_name": name, "content": content, "is_private": 1}).insert(ignore_permissions=True)
        self.files.append(f.get_full_path())
        return ei.import_file(f.file_url)

    def test_ac01_match_creates_pi(self):
        res = self._upload(sign(build_xml(self.tax, self.rows)))
        self.assertEqual(res["status"], ei.DONE, res["issues"])
        pi = frappe.get_doc("SC Purchase Invoice", res["purchase_invoice"])
        self.assertEqual((pi.docstatus, pi.supplier, pi.supplier_invoice_no, pi.sc_match_status), (0, self.pr.supplier, "0000123", "Khớp"))
        self.assertEqual(flt(pi.vat_rate), 10)
        self.assertEqual({r.pr_item_ref for r in pi.items}, {r.name for r in self.pr.items})
        inbox = frappe.get_doc("SC E-Invoice Inbox", res["name"])
        self.assertTrue(inbox.signature_valid, inbox.signature_note)
        self.assertEqual(inbox.matched_receipts[0].purchase_receipt, self.pr.name)

    def test_ac02_duplicate(self):
        xml = build_xml(self.tax, self.rows)
        self._upload(xml)
        with self.assertRaises(frappe.ValidationError):
            self._upload(xml, "hd2.xml")

    def test_ac03_price_diff_then_ktt(self):
        rows = [(c, n, u, q, r + 5000 if i == 0 else r, v) for i, (c, n, u, q, r, v) in enumerate(self.rows)]
        res = self._upload(build_xml(self.tax, rows, no="0000124"))
        self.assertEqual(res["status"], ei.DIFF)
        self.assertFalse(res["purchase_invoice"])
        self.assertIn("Đơn giá", res["issues"])
        inbox = frappe.get_doc("SC E-Invoice Inbox", res["name"])
        pi = inbox.apply_decision("Ghi nhận có duyệt KTT", "NCC tăng giá theo phụ lục, KTT đồng ý")
        self.assertEqual(frappe.db.get_value("SC Purchase Invoice", pi, "sc_match_status"), "Ghi nhận có duyệt KTT")

    def test_qty_over_received(self):
        rows = [(c, n, u, q + 1, r, v) for c, n, u, q, r, v in self.rows]
        res = self._upload(build_xml(self.tax, rows, no="0000125"))
        self.assertEqual(res["status"], ei.DIFF)
        self.assertIn("SL hóa đơn", res["issues"])

    def test_signature_tampered(self):
        res = self._upload(sign(build_xml(self.tax, self.rows, no="0000126"), tamper=True))
        inbox = frappe.get_doc("SC E-Invoice Inbox", res["name"])
        self.assertTrue(inbox.signature_present)
        self.assertFalse(inbox.signature_valid)
        self.assertEqual(inbox.status, ei.DIFF)  # E2: cảnh báo — KT quyết định

    def test_learning_alias(self):
        c, n, u, q, r, v = self.rows[0]
        res = self._upload(sign(build_xml(self.tax, [("", "Tên hàng lạ của NCC ZX-01", u, q, r, v)], no="0000127")))
        self.assertEqual(res["status"], ei.DIFF)
        inbox = frappe.get_doc("SC E-Invoice Inbox", res["name"])
        self.assertEqual(inbox.lines[0].match_status, "Chưa khớp vật tư")
        inbox.lines[0].item = c
        self.assertEqual(inbox.rematch(), ei.OK)
        self.assertTrue(frappe.db.exists("SC Supplier Item Alias", {"item": c, "seller_item_name": ei.norm_name("Tên hàng lạ của NCC ZX-01")}))

    def test_br02_require_receipt(self):
        frappe.db.set_single_value("SupplyCore Settings", "require_receipt_for_invoice", 1)
        pi = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": self.pr.supplier, "supplier_invoice_no": "_T-F33-BR02",
                             "invoice_date": nowdate(), "vat_rate": 0, "items": [{"item": self.rows[0][0], "qty": 1, "rate": 1000, "uom": self.rows[0][2]}]})
        pi.insert()
        # UX-V31-Q9: Administrator (script / nhập liệu) được miễn — kiểm bằng tài khoản kế toán test
        acc = "test.accountant@sc.local"
        if frappe.db.exists("User", acc):
            frappe.set_user(acc)
        try:
            with self.assertRaises(frappe.ValidationError):
                ei.pi_before_submit(pi)
        finally:
            frappe.set_user("Administrator")

    def test_br01_no_delete(self):
        res = self._upload(build_xml(self.tax, self.rows, no="0000128"))
        with self.assertRaises(frappe.ValidationError):
            frappe.delete_doc("SC E-Invoice Inbox", res["name"])

    def test_e4_replacement(self):
        a = self._upload(sign(build_xml(self.tax, self.rows, no="0000129")))
        self.assertTrue(a["purchase_invoice"])
        b = self._upload(sign(build_xml(self.tax, self.rows, no="0000130", kind=1, orig=("C26TYY", "0000129"))))
        self.assertEqual(frappe.db.get_value("SC E-Invoice Inbox", a["name"], "status"), ei.REJECTED)
        self.assertFalse(frappe.db.exists("SC Purchase Invoice", a["purchase_invoice"]))
        self.assertEqual(b["status"], ei.DONE)
