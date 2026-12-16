"""F22 — Quét GS1 / UDI. bench --site <site> run-tests --module supplycore.tests.test_f22_gs1_scan"""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.api import scan
from supplycore.utils.barcode import gs1_date, gtin_variants, parse_gs1

GTIN = "08936012345678"


class TestF22GS1(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.item = frappe.get_doc("SC Item", frappe.db.get_value("SC Item", {"disabled": 0, "has_batch_no": 1, "name": ["not like", "TEST-UX%"]}))
        for t in ("SC Item Barcode", "SC Item UOM Conversion"):
            frappe.db.sql(f"DELETE FROM `tab{t}` WHERE barcode IN %s", (tuple(gtin_variants(GTIN)) + ("VT-NOIBO-01",),))

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _link(self, uom=None):
        self.item.reload()
        self.item.append("barcodes", {"barcode": GTIN[1:], "barcode_type": "GTIN-13", "uom": uom or self.item.uom})
        self.item.save()

    def test_ac01_parse_fill(self):
        self._link()
        r = scan.parse("(01)08936012345678(17)271231(10)AB123", context="receipt")
        self.assertEqual((r.item, r.batch, r.expiry), (self.item.name, "AB123", "2027-12-31"))
        self.assertTrue(frappe.db.exists("SC Scan Log", {"item": self.item.name, "batch_no": "AB123"}))  # BR02

    def test_ac02_day_zero(self):
        self.assertEqual(str(gs1_date("270200")), "2027-02-28")
        self.assertEqual(str(gs1_date("280200")), "2028-02-29")
        self.assertEqual(str(parse_gs1("(01)08936012345678(17)270200")["expiry"]), "2027-02-28")

    def test_raw_fnc1_and_symbology(self):
        g = parse_gs1("]d2" + "01" + GTIN + "11250101" + "10LOT9" + "\x1d" + "21SER1")
        self.assertEqual((g["gtin"], g["batch"], g["serial"], str(g["mfg"])), (GTIN, "LOT9", "SER1", "2025-01-01"))

    def test_ac03_box_conversion(self):
        self.item.reload()
        box = frappe.db.get_value("SC UOM", {"name": ["!=", self.item.uom]})
        self.item.append("uom_conversions", {"uom": box, "conversion_factor": 10})
        self.item.save()
        self._link(uom=box)
        r = scan.parse("(01)" + GTIN + "(17)271231(10)AB123", context="receipt")
        self.assertEqual((r.uom, r.conversion_factor), (box, 10))

    def test_e1_unknown_and_link(self):
        r = scan.parse("(01)" + GTIN + "(10)X", context="receipt")
        self.assertTrue(r.unknown_gtin)
        self.assertTrue(r.errors)
        scan.link_gtin(self.item.name, "(01)" + GTIN + "(10)X")
        self.assertEqual(scan.parse("(01)" + GTIN + "(10)X", context="receipt").item, self.item.name)

    def test_e2_expiry_mismatch(self):
        self._link()
        b = frappe.get_doc({"doctype": "SC Batch", "batch_id": "_T-F22-B1", "item": self.item.name, "supplier_batch_no": "LOTE2",
                            "expiry_date": "2027-06-30"})
        b.flags.ignore_validate = True
        b.insert(ignore_permissions=True)
        r = scan.parse("(01)" + GTIN + "(17)271231(10)LOTE2", context="receipt")
        self.assertTrue(any("khác hạn" in e for e in r.errors))

    def test_br03_serial_duplicate(self):
        frappe.db.set_value("SC Item", self.item.name, "sc_serial_tracked", 1)
        frappe.clear_document_cache("SC Item", self.item.name)
        self._link()
        code = "(01)" + GTIN + "(10)L1(21)SN-001"
        pr = frappe.db.get_value("SC Purchase Receipt", {"docstatus": 0}) or frappe.db.get_value("SC Purchase Receipt", {})
        r1 = scan.parse(code, context="receipt", reference_doctype="SC Purchase Receipt", reference_name=pr)
        self.assertEqual(r1.result if not r1.warnings else "OK", "OK")
        r2 = scan.parse(code, context="receipt", reference_doctype="SC Purchase Receipt", reference_name=pr)
        self.assertTrue(any("SN-001" in e for e in r2.errors))

    def test_e5_internal_code(self):
        self.item.reload()
        self.item.append("barcodes", {"barcode": "VT-NOIBO-01", "barcode_type": "Mã nội bộ"})
        self.item.save()
        self.assertEqual(scan.parse("VT-NOIBO-01").item, self.item.name)
        self.assertEqual(scan.parse(self.item.name).item, self.item.name)

    def test_e4_fefo(self):
        self._link()
        b = frappe.get_doc({"doctype": "SC Batch", "batch_id": "_T-F22-B2", "item": self.item.name, "supplier_batch_no": "LATE",
                            "expiry_date": "2029-01-31"})
        b.flags.ignore_validate = True
        b.insert(ignore_permissions=True)
        with patch.object(scan, "_fefo", return_value="OTHER-BATCH"):
            with patch("supplycore.utils.settings.fefo_strict", return_value=True):
                r = scan.parse("(01)" + GTIN + "(10)LATE", context="issue", warehouse="X")
                self.assertTrue(r.fefo_violation and r.errors)
            with patch("supplycore.utils.settings.fefo_strict", return_value=False):
                r = scan.parse("(01)" + GTIN + "(10)LATE", context="issue", warehouse="X")
                self.assertTrue(r.fefo_violation and not r.errors and r.warnings)
