"""F12 — Duyệt NCC mới. bench --site <site> run-tests --module supplycore.tests.test_f12_supplier_onboarding"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.utils import supplier_onboarding as so


class TestF12SupplierOnboarding(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.group = frappe.db.get_value("SC Item Group", {"is_group": 0})
        sup = frappe.get_doc({"doctype": "SC Supplier", "supplier_name": "_T NCC F12 " + frappe.generate_hash(length=4),
                              "tax_id": "03" + frappe.generate_hash(length=8).translate(str.maketrans("abcdef", "123456")),
                              "supplier_type": "Nhà phân phối", "sc_supplier_status": so.PROPOSED,
                              "email_id": "f12@example.com", "mobile_no": "0900000012", "address": "Hà Nội"})
        sup.flags.sc_status_change = True
        self.sup = sup.insert()

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _po(self, supplier):
        src = frappe.get_last_doc("SC Purchase Order", filters={"docstatus": 1})
        po = frappe.copy_doc(src)
        po.supplier, po.transaction_date, po.docstatus = supplier, today(), 0
        po.items = po.items[:1]
        return po

    def test_ac01_proposed_not_selectable(self):
        names = [r[0] for r in so.approved_supplier_query("SC Supplier", "_T NCC F12", "name", 0, 50, {})]
        self.assertNotIn(self.sup.name, names)
        with self.assertRaises(frappe.ValidationError):
            self._po(self.sup.name).insert()

    def test_onboarding_approves(self):
        ob = frappe.get_doc({"doctype": "SC Supplier Onboarding", "supplier": self.sup.name, "recommendation": "Đề nghị duyệt",
                             "approved_groups": [{"item_group": self.group}]}).insert()
        self.assertTrue(ob.checklist)
        for c in ob.checklist:
            c.result = "Đạt"
        ob.save()
        # UX-V61-02: mục "Hồ sơ giấy tờ" chỉ ghi Đạt khi hồ sơ đủ — giả lập NCC thử đã đủ giấy tờ
        from unittest.mock import patch
        with patch("supplycore.utils.supplier_docs.compute_status", return_value=("Đủ", False, [])):
            ob.submit()  # Administrator: bỏ qua quy trình duyệt
        s = frappe.get_doc("SC Supplier", self.sup.name)
        self.assertEqual(s.sc_supplier_status, so.APPROVED)
        self.assertEqual([r.item_group for r in s.supplied_item_groups], [self.group])
        self.assertEqual(str(s.sc_review_due), str(frappe.utils.add_months(today(), 12)))
        self.assertTrue(s.sc_status_log)
        names = [r[0] for r in so.approved_supplier_query("SC Supplier", s.supplier_name, "name", 0, 50, {})]
        self.assertIn(s.name, names)

    def test_checklist_must_pass(self):
        ob = frappe.get_doc({"doctype": "SC Supplier Onboarding", "supplier": self.sup.name, "recommendation": "Đề nghị duyệt",
                             "approved_groups": [{"item_group": self.group}]}).insert()
        with self.assertRaises(frappe.ValidationError):
            ob.submit()

    def test_ac02_suspended_open_po_receivable(self):
        sup = frappe.get_last_doc("SC Purchase Order", filters={"docstatus": 1}).supplier
        so.set_status(sup, so.SUSPENDED, "Giao hàng trễ nhiều lần")
        with self.assertRaises(frappe.ValidationError):  # E3: chặn PO mới
            self._po(sup).insert()
        pr = frappe._dict(docstatus=0, supplier=sup)
        so.warn_pr(pr)  # không chặn
        self.assertIn("Tạm ngừng", str(frappe.message_log[-1]))
        s = frappe.get_doc("SC Supplier", sup)
        self.assertEqual(s.sc_status_log[-1].reason, "Giao hàng trễ nhiều lần")

    def test_br03_reason_required(self):
        sup = frappe.get_last_doc("SC Purchase Order", filters={"docstatus": 1}).supplier
        with self.assertRaises(frappe.ValidationError):
            so.set_status(sup, so.SUSPENDED, "")

    def test_ac03_review_due_alert(self):
        sup = frappe.get_last_doc("SC Purchase Order", filters={"docstatus": 1}).supplier
        frappe.db.set_value("SC Supplier", sup, "sc_review_due", add_days(today(), -1))
        so.daily_check()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "supplier_review_due", "reference_name": sup}))

    def test_e1_quick_from_award(self):
        name = so.quick_approve_from_award("_T NCC trúng thầu F12", groups=[self.group], reference_name="KQ-TEST")
        s = frappe.get_doc("SC Supplier", name)
        self.assertEqual(s.sc_supplier_status, so.APPROVED)
        self.assertIn(self.group, [r.item_group for r in s.supplied_item_groups])

    def test_br02_group_check(self):
        po = self._po(frappe.get_last_doc("SC Purchase Order", filters={"docstatus": 1}).supplier)
        # UX-V29-03: vật tư trong hợp đồng của chính NCC được miễn — dùng vật tư ngoài hợp đồng
        # UX-R7-TEST: gồm cả mã cỡ (F39) — đúng tập miễn trừ của _check_groups
        from supplycore.utils.contract_rows import items_with_contract
        contracted = list(items_with_contract(None, supplier=po.supplier))
        po.items[0].item = frappe.db.get_value("SC Item", {"disabled": 0, "is_stock_item": 1, "item_group": ["is", "set"],
                                                            "name": ["not in", contracted or [""]]})
        po.framework_contract = None
        po.items[0].sc_framework_contract = None
        other = frappe.db.get_value("SC Item Group", {"is_group": 0, "name": ["!=", frappe.get_cached_value(
            "SC Item", po.items[0].item, "item_group")]})
        frappe.db.delete("SC Supplier Item Group", {"parent": po.supplier})
        frappe.get_doc("SC Supplier", po.supplier).append("supplied_item_groups", {"item_group": other}).db_insert()
        frappe.db.set_single_value("SupplyCore Settings", "supplier_group_check", "Chặn")
        frappe.cache.delete_value("supplycore:settings")
        try:
            with self.assertRaises(frappe.ValidationError):
                so.check_doc(po)
        finally:
            frappe.db.set_single_value("SupplyCore Settings", "supplier_group_check", "Cảnh báo")
            frappe.cache.delete_value("supplycore:settings")

    def test_v61_02_docs_missing_blocks_pass(self):
        ob = frappe.get_doc({"doctype": "SC Supplier Onboarding", "supplier": self.sup.name, "recommendation": "Đề nghị duyệt",
                             "approved_groups": [{"item_group": self.group}]}).insert()
        for c in ob.checklist:
            c.result = "Đạt"
        ob.save()
        from unittest.mock import patch
        with patch("supplycore.utils.supplier_docs.compute_status", return_value=("Thiếu", True, ["GCN ĐKDN"])):
            with self.assertRaises(frappe.ValidationError):
                ob.submit()
