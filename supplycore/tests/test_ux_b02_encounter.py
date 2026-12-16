"""UX-B02 — cấp phát theo người bệnh chỉ lưu mã lượt khám (F31-BR01)."""

import frappe
from frappe.tests.utils import FrappeTestCase


class TestUXB02(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()

    def test_fields_hidden_and_encounter_present(self):
        for dt in ("SC Dispensing Request", "SC Patient Dispensing"):
            meta = frappe.get_meta(dt)
            self.assertTrue(meta.get_field("patient").hidden, dt)
            self.assertFalse(meta.get_field("patient").reqd, dt)
            self.assertIsNotNone(meta.get_field("encounter_id"), dt)
        self.assertIsNotNone(frappe.get_meta("SC Recall Affected Item").get_field("encounter_id"))

    def test_patient_specific_requires_encounter(self):
        dept = frappe.get_all("SC Department", pluck="name", limit=1)[0]
        item = frappe.get_all("SC Item", filters={"disabled": 0, "name": ["not like", "TEST-UX%"]}, fields=["name", "uom"], limit=1)[0]
        doc = frappe.get_doc({"doctype": "SC Dispensing Request", "department": dept, "purpose": "Patient-Specific",
                              "items": [{"item": item.name, "uom": item.uom, "requested_qty": 1}]})
        with self.assertRaises(frappe.ValidationError):
            doc.insert()
        doc.encounter_id = "  LK-2026-0001 "
        doc.insert()
        self.assertEqual(doc.encounter_id, "LK-2026-0001")
        self.assertFalse(doc.patient)

    def test_patient_dispensing_requires_encounter(self):
        doc = frappe.new_doc("SC Patient Dispensing")
        doc.dispensing_date = frappe.utils.today()
        with self.assertRaises(frappe.ValidationError):
            doc.run_method("validate")

    def test_bhyt_lookup_disabled(self):
        from supplycore.m7_dispensing.doctype.sc_patient_dispensing.sc_patient_dispensing import lookup_patient_by_bhyt
        with self.assertRaises(frappe.ValidationError):
            lookup_patient_by_bhyt("HS4010012345678")
