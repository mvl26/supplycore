import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.api.frontend import cancel_doc, cancel_impact
from supplycore.supplycore.doctype.sc_purchase_order.sc_purchase_order import pr_draft_from_po


def _open_po():
    """Đơn mua còn vật tư phải nhận (bỏ đơn đã đóng phần NCC không giao — R6-G1-02)."""
    for po in frappe.get_all("SC Purchase Order", {"docstatus": 1, "status": ["not in", ["Received", "Cancelled", "Closed"]]},
                             pluck="name", order_by="modified desc", limit=50):
        try:
            pr_draft_from_po(po)
            return po
        except frappe.ValidationError:
            frappe.clear_messages()
    return None


class TestUxU10Cancel(FrappeTestCase):
    """UX-U10: hủy chứng từ đã ghi sổ bắt buộc lý do; hộp xác nhận nêu hậu quả."""

    def tearDown(self):
        frappe.db.rollback()

    def test_reason_required(self):
        po = _open_po()
        if not po:
            self.skipTest("Không có đơn mua mở")
        for r in (None, "", "  ab "):
            with self.assertRaises(frappe.ValidationError):
                cancel_doc("SC Purchase Order", po, r)
        self.assertEqual(frappe.db.get_value("SC Purchase Order", po, "docstatus"), 1)

    def test_impact_lists_consequences(self):
        po = _open_po()
        if not po:
            self.skipTest("Không có đơn mua mở")
        out = cancel_impact("SC Purchase Order", po)
        self.assertTrue(out)
        self.assertIn("Đã hủy", out[-1])


class TestUxU11PrDraft(FrappeTestCase):
    """UX-U11: Tạo phiếu nhập từ đơn mua trả dữ liệu form, không sinh phiếu nháp."""

    def tearDown(self):
        frappe.db.rollback()

    def test_draft_not_saved(self):
        po = _open_po()
        if not po:
            self.skipTest("Không có đơn mua mở")
        n = frappe.db.count("SC Purchase Receipt")
        d = pr_draft_from_po(po)
        self.assertEqual(frappe.db.count("SC Purchase Receipt"), n)
        self.assertEqual(d["purchase_order"], po)
        self.assertNotIn("name", d)
        self.assertTrue(d["items"] and all(r.get("po_item_ref") and r.get("qty") for r in d["items"]))
