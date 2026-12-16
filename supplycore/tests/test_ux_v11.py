"""UX vòng 11 — NCC mới qua thẩm định, người tải không tự xác minh, lịch sử trạng thái NCC, cảnh báo giấy tờ, đánh giá NCC.
bench --site <site> run-tests --module supplycore.tests.test_ux_v11"""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.api.frontend import get_doc_versions
from supplycore.tests import test_f11_supplier_docs as f11
from supplycore.tests import test_f12_supplier_onboarding as f12
from supplycore.utils import approval as eng
from supplycore.utils import supplier_docs as sd
from supplycore.utils import supplier_onboarding as so


class TestUxV11Supplier(FrappeTestCase):
    setUp = f12.TestF12SupplierOnboarding.setUp
    tearDown = f12.TestF12SupplierOnboarding.tearDown

    def test_admin_via_ui_creates_proposed_supplier(self):
        with patch.object(frappe.local, "request", SimpleNamespace(method="POST"), create=True):
            s = frappe.get_doc({"doctype": "SC Supplier", "supplier_name": "_T NCC V11 " + frappe.generate_hash(length=4),
                                "tax_id": "04" + frappe.generate_hash(length=8).translate(str.maketrans("abcdef", "123456")),
                                "supplier_type": "Nhà phân phối", "email_id": "v11@example.com", "mobile_no": "0900000011",
                                "address": "Hà Nội"}).insert()
        self.assertEqual(s.sc_supplier_status, so.PROPOSED)
        self.assertFalse(s.sc_approved_on)

    def test_reopen_needs_reason_and_is_in_history(self):
        so.set_status(self.sup.name, so.APPROVED, "test", force=True)
        so.suspend(self.sup.name, "Giao hàng kém")
        with self.assertRaises(frappe.ValidationError):
            so.reopen(self.sup.name, "")
        so.reopen(self.sup.name, "Đã khắc phục")
        hist = [c["new"] for v in get_doc_versions("SC Supplier", self.sup.name) for c in v["changed"]]
        self.assertTrue(any("Giao hàng kém" in str(h) for h in hist))
        self.assertTrue(any("Đã khắc phục" in str(h) for h in hist))
        log = frappe.get_doc("SC Supplier", self.sup.name).sc_status_log
        self.assertEqual(log[-1].reason, "Đã khắc phục")

    def test_onboarding_cannot_go_to_approval_unchecked(self):
        ob = frappe.get_doc({"doctype": "SC Supplier Onboarding", "supplier": self.sup.name, "recommendation": "Đề nghị duyệt",
                             "approved_groups": [{"item_group": self.group}]}).insert()
        with self.assertRaises(frappe.ValidationError) as cm:
            eng.start(ob)
        self.assertIn("chưa kiểm", str(cm.exception))


class TestUxV11Docs(FrappeTestCase):
    setUp = f11.TestF11SupplierDocs.setUp
    tearDown = f11.TestF11SupplierDocs.tearDown
    _add = f11.TestF11SupplierDocs._add

    def test_admin_uploader_cannot_verify(self):
        row = self._add(f11.MANDATORY)  # Administrator tải lên
        with self.assertRaises(frappe.PermissionError):
            sd.verify_document(self.sup.name, row.name, sd.VERIFIED)

    def test_no_file_no_verify(self):
        row = self._add(f11.MANDATORY, uploaded_by="Guest")
        frappe.db.set_value("SC Supplier Document", row.name, "attachment", None)
        with self.assertRaises(frappe.ValidationError):
            sd.verify_document(self.sup.name, row.name, sd.VERIFIED)

    def test_expiry_alert_for_type_without_mandatory_expiry(self):
        t = frappe.db.get_value("SC Supplier Doc Type", {"has_expiry": 0}, "name")
        row = self._add(t, expiry=add_days(today(), 10), uploaded_by="Guest")
        sd.daily_check()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": sd.ALERT, "reference_name": self.sup.name,
                                                       "message": ["like", f"%[{row.name}]%"]}))

    def test_all_tab_includes_verified(self):
        row = self._add(f11.MANDATORY, uploaded_by="Guest")
        frappe.db.set_value("SC Supplier Document", row.name, "verify_status", sd.VERIFIED)
        names = [r["name"] for r in sd.expiring_report(days=0, include_pending=0, include_all=1)]
        self.assertIn(row.name, names)
