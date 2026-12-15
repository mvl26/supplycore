"""F11 — Hồ sơ NCC. bench --site <site> run-tests --module supplycore.tests.test_f11_supplier_docs"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.utils import supplier_docs as sd

MANDATORY = "Công bố đủ điều kiện mua bán TBYT"


def _user_with(role, exclude=()):
    for u in frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent"):
        if u not in ("Administrator", *exclude) and frappe.db.get_value("User", u, "enabled"):
            return u


class TestF11SupplierDocs(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.sup = frappe.get_doc({"doctype": "SC Supplier", "supplier_name": "_T NCC F11 " + frappe.generate_hash(length=4),
                                   "tax_id": "01" + frappe.generate_hash(length=8).translate(str.maketrans("abcdef", "123456")),
                                   "supplier_type": "Nhà phân phối", "email_id": "f11@example.com", "mobile_no": "0900000000",
                                   "address": "Hà Nội", "sc_supplies_device": 1}).insert()
        self.mgr = _user_with("SupplyCore Manager")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _add(self, doc_type, expiry=None, uploaded_by=None):
        s = frappe.get_doc("SC Supplier", self.sup.name)
        s.append("supplier_documents", {"doc_type": doc_type, "doc_no": "GT-" + frappe.generate_hash(length=4),
                                        "issue_date": add_days(today(), -30), "expiry_date": expiry,
                                        "attachment": "/private/files/x.pdf"})
        s.save()
        row = s.supplier_documents[-1]
        if uploaded_by:
            frappe.db.set_value("SC Supplier Document", row.name, "uploaded_by", uploaded_by)
        return row

    def _verify_all(self):
        s = frappe.get_doc("SC Supplier", self.sup.name)
        for r in s.supplier_documents:
            frappe.db.set_value("SC Supplier Document", r.name, "uploaded_by", "Guest")
            sd.verify_document(s.name, r.name, sd.VERIFIED)

    def _po(self):
        src = frappe.get_last_doc("SC Purchase Order", filters={"docstatus": 1})
        return frappe.get_doc({"doctype": "SC Purchase Order", "supplier": self.sup.name, "transaction_date": today(),
                               "schedule_date": add_days(today(), 5),
                               "items": [{"item": src.items[0].item, "qty": 1, "uom": src.items[0].uom, "rate": 1000}]}).insert()

    def test_new_supplier_missing(self):
        self.assertEqual(self.sup.sc_doc_status, "Thiếu")
        self.assertIn(MANDATORY, self.sup.sc_doc_missing)

    def test_ac01_block_po_when_required(self):
        frappe.db.set_single_value("SupplyCore Settings", "require_supplier_docs", 1)
        frappe.cache.delete_value("supplycore:settings")
        po = self._po()
        with self.assertRaises(frappe.ValidationError) as cm:
            sd.check_po(po)
        self.assertIn(MANDATORY, str(cm.exception))
        # E4: tắt cấu hình → chỉ cảnh báo
        frappe.db.set_single_value("SupplyCore Settings", "require_supplier_docs", 0)
        frappe.cache.delete_value("supplycore:settings")
        sd.check_po(po)

    def test_complete_after_verification(self):
        self._add("Giấy chứng nhận đăng ký doanh nghiệp")
        self._add(MANDATORY)
        self._verify_all()
        s = frappe.get_doc("SC Supplier", self.sup.name)
        self.assertEqual((s.sc_doc_status, s.sc_is_blocked), ("Đủ", 0))

    def test_ac02_expiry_alert_no_duplicate(self):
        self._add("Chứng nhận ISO 13485", expiry=add_days(today(), 59))
        self._verify_all()
        sd.daily_check()
        n = frappe.db.count("SC Alert", {"alert_type": sd.ALERT, "reference_name": self.sup.name})
        self.assertEqual(n, 1)
        sd.daily_check()
        self.assertEqual(frappe.db.count("SC Alert", {"alert_type": sd.ALERT, "reference_name": self.sup.name}), 1)

    def test_ac03_uploader_cannot_verify(self):
        if not self.mgr:
            self.skipTest("Không có người dùng Quản lý")
        row = self._add(MANDATORY, uploaded_by=self.mgr)
        frappe.set_user(self.mgr)
        with self.assertRaises(frappe.PermissionError):
            sd.verify_document(self.sup.name, row.name, sd.VERIFIED)

    def test_non_approver_cannot_verify(self):
        pur = _user_with("SupplyCore Purchaser", exclude=[self.mgr])
        if not pur or "SupplyCore Manager" in frappe.get_roles(pur):
            self.skipTest("Không có người mua hàng thuần")
        row = self._add(MANDATORY)
        frappe.set_user(pur)
        with self.assertRaises(frappe.PermissionError):
            sd.verify_document(self.sup.name, row.name, sd.VERIFIED)

    def test_e2_reject_requires_reason(self):
        row = self._add(MANDATORY, uploaded_by="Guest")
        with self.assertRaises(frappe.ValidationError):
            sd.verify_document(self.sup.name, row.name, sd.REJECTED)
        sd.verify_document(self.sup.name, row.name, sd.REJECTED, "Tệp mờ")
        self.assertEqual(frappe.db.get_value("SC Supplier Document", row.name, "reject_reason"), "Tệp mờ")

    def test_br01_new_verified_replaces_old(self):
        a = self._add("Chứng nhận ISO 13485", expiry=add_days(today(), 10))
        b = self._add("Chứng nhận ISO 13485", expiry=add_days(today(), 400))
        self._verify_all()
        self.assertTrue(frappe.db.get_value("SC Supplier Document", a.name, "replaced"))
        self.assertFalse(frappe.db.get_value("SC Supplier Document", b.name, "replaced"))

    def test_editing_verified_doc_resets(self):
        row = self._add(MANDATORY)
        self._verify_all()
        s = frappe.get_doc("SC Supplier", self.sup.name)
        next(r for r in s.supplier_documents if r.name == row.name).doc_no = "MỚI"
        s.save()
        self.assertEqual(frappe.db.get_value("SC Supplier Document", row.name, "verify_status"), sd.PENDING)

    def test_ac04_bank_change_blocks_payment(self):
        s = frappe.get_doc("SC Supplier", self.sup.name)
        s.bank_name, s.bank_account_no = "BIDV", "123456789"
        s.save()
        frappe.db.set_value("SC Supplier", s.name, "bank_verified", 1)
        s.reload()
        s.bank_account_no = "999999999"
        s.save()
        self.assertEqual(s.bank_verified, 0)
        pe = frappe.get_doc({"doctype": "SC Payment Entry", "supplier": s.name})
        with self.assertRaises(frappe.ValidationError):
            sd.check_payment(pe)
        sd.confirm_bank(s.name)
        sd.check_payment(pe)
