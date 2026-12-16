"""UX vòng 10 — giấy tờ NCC trước khi duyệt, trả về chứng từ đã duyệt, nhật ký mở lại kỳ, cảnh báo đơn đã hủy, tệp giấy tờ NCC.
bench --site <site> run-tests --module supplycore.tests.test_ux_v10"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.tests import test_f11_supplier_docs as f11
from supplycore.utils import approval as eng
from supplycore.utils import period_lock as pl
from supplycore.utils import po_dispatch as pd


def _setting(k, v):
    frappe.db.set_single_value("SupplyCore Settings", k, v)
    frappe.cache.delete_value("supplycore:settings")


class TestUxV10SupplierDocsBeforeApproval(FrappeTestCase):
    setUp = f11.TestF11SupplierDocs.setUp
    tearDown = f11.TestF11SupplierDocs.tearDown
    _po = f11.TestF11SupplierDocs._po

    def test_block_on_submit_for_approval_and_warn_reviewer(self):
        po = self._po()
        _setting("require_supplier_docs", 1)
        self.addCleanup(_setting, "require_supplier_docs", 0)
        w = po.approval_warnings()
        self.assertTrue(w and self.sup.supplier_name in w[0] and f11.MANDATORY in w[0])
        self.assertNotIn(self.sup.name, w[0])  # tên NCC, không phải mã
        with self.assertRaises(frappe.ValidationError):
            eng.start(po)
        _setting("require_supplier_docs", 0)
        self.assertIn("vẫn phát hành được", po.approval_warnings()[0])
        self.assertIn("warnings", eng.summary(po))

    def test_return_approved_po_to_owner(self):
        po = self._po()
        po.db_set({"approval_status": eng.APPROVED})
        po.reload()
        s = eng.summary(po)
        self.assertTrue(s["can_return"])
        with self.assertRaises(frappe.ValidationError):
            eng.return_to_owner(po, "")
        eng.return_to_owner(po, "NCC thiếu giấy tờ — đổi NCC")
        po.reload()
        self.assertEqual(po.approval_status, eng.REJECTED)
        self.assertIn("Trả về sau duyệt", po.approval_log[-1].comment)

    def test_new_supplier_document_needs_file(self):
        s = frappe.get_doc("SC Supplier", self.sup.name)
        s.append("supplier_documents", {"doc_type": f11.MANDATORY, "doc_no": "X1", "issue_date": add_days(today(), -10)})
        with self.assertRaises(frappe.ValidationError) as cm:
            s.save()
        self.assertIn("đính kèm tệp", str(cm.exception))


class TestUxV10PeriodReopenLog(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        pl.clear_cache()

    def test_reopen_records_who_and_when(self):
        c = frappe.get_doc({"doctype": "SC Period Closing", "period_type": "Tháng", "from_date": "2019-10-01",
                            "to_date": "2019-10-31"}).insert()
        c.submit()
        c.reopen("Sai đơn giá")
        c.reload()
        self.assertEqual(c.reopened_by, "Administrator")
        self.assertTrue(c.reopened_on)
        c.relock()
        log = frappe.db.get_value("SC Period Closing", c.name, "lock_log").splitlines()
        self.assertEqual(len(log), 3)
        self.assertIn("Mở lại — Sai đơn giá", log[1])


class TestUxV10CancelledPoAlerts(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()

    def test_cancel_closes_po_alerts(self):
        po = frappe.get_last_doc("SC Purchase Order", filters={"docstatus": 1})
        a = frappe.get_doc({"doctype": "SC Alert", "alert_type": "po_send_failed", "severity": "Critical", "title": "t",
                            "message": "t", "reference_doctype": "SC Purchase Order", "reference_name": po.name})
        a.flags.ignore_mandatory = True
        a.insert(ignore_permissions=True)
        pd.on_po_cancel(po)
        self.assertEqual(frappe.db.get_value("SC Alert", a.name, "resolved"), 1)
