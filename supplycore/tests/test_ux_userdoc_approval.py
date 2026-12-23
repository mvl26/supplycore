"""Sửa theo tài liệu test người dùng: duyệt đồng thời (D6-11), ghi sổ lỗi sau duyệt (D15-03 / D9-06),
lỗi thao tác đồng thời (D12-05), kế hoạch mua sắm qua quy trình duyệt (D5-04)."""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, now, today

from supplycore.utils import approval as eng


class _FakeDoc(frappe._dict):
    pass


class TestUserDocApproval(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.local.flags.pop("sc_post_error", None)
        frappe.db.rollback()

    def _pending_pi(self):
        """Hóa đơn nháp đặt trạng thái Chờ duyệt 1 bậc (không qua quy tắc trên site)."""
        sup = frappe.db.get_value("SC Supplier", {"sc_supplier_status": "Đã duyệt"}, "name") or \
            frappe.db.get_value("SC Supplier", {}, "name")
        item = frappe.db.get_value("SC Item", {"disabled": 0}, ["name", "uom"], as_dict=True)
        pi = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": sup, "supplier_invoice_no": frappe.generate_hash(length=8),
                             "invoice_date": today(), "vat_rate": 0,
                             "items": [{"item": item.name, "uom": item.uom, "qty": 1, "rate": 1000}]})
        pi.insert(ignore_permissions=True)
        steps = [{"step_no": 1, "role": "SupplyCore Manager", "sla_hours": 24}]
        frappe.db.set_value("SC Purchase Invoice", pi.name, {"approval_status": eng.PENDING, "current_step": 1,
                                                            "approval_steps": json.dumps(steps), "step_started_at": now()})
        return frappe.get_doc("SC Purchase Invoice", pi.name)

    # --- D6-11 -------------------------------------------------------------
    def test_d6_11_stale_doc_blocked(self):
        pi = self._pending_pi()
        stale = frappe.get_doc("SC Purchase Invoice", pi.name)
        frappe.db.set_value("SC Purchase Invoice", pi.name, "approval_status", eng.APPROVED)  # người khác vừa duyệt
        with self.assertRaises(frappe.ValidationError) as cm:
            eng.lock_for_approval(stale)
        self.assertIn("đã được người khác duyệt", str(cm.exception))

    def test_d6_11_expected_step_mismatch(self):
        pi = self._pending_pi()
        with self.assertRaises(frappe.ValidationError) as cm:
            eng.lock_for_approval(pi, expected_step=2)
        self.assertIn("bậc 1", str(cm.exception))
        eng.lock_for_approval(pi, expected_step=1)  # đúng bậc → không báo

    # --- D15-03 / D9-06 ----------------------------------------------------
    def test_d15_03_failed_post_back_to_pending(self):
        pi = self._pending_pi()
        pi.supplier_invoice_no = "AUTO-X"  # before_submit chặn số tạm → ghi sổ lỗi
        pi.db_set("supplier_invoice_no", "AUTO-X")
        pi.reload()
        with patch.object(eng, "check_can_approve", return_value=(True, None, None)):
            status = eng.approve(pi, "ok")
        self.assertEqual(status, eng.PENDING)
        row = frappe.db.get_value("SC Purchase Invoice", pi.name, ["approval_status", "docstatus", "current_step"], as_dict=True)
        self.assertEqual((row.approval_status, row.docstatus, row.current_step), (eng.PENDING, 0, 1))
        self.assertFalse(frappe.get_all("SC Approval Log", filters={"parent": pi.name, "action": eng.LOG_APPROVE}))
        self.assertTrue(frappe.local.flags.get("sc_post_error"))
        self.assertTrue(frappe.get_all("Comment", filters={"reference_name": pi.name,
                                                           "content": ["like", eng.POST_FAIL + "%"]}))
        warn = eng.approval_warnings(frappe.get_doc("SC Purchase Invoice", pi.name))
        self.assertTrue(any(w.startswith(eng.POST_FAIL) for w in warn))

    # --- D12-05 ------------------------------------------------------------
    def test_d12_05_deadlock_message(self):
        from supplycore.api import approval as api
        pi = self._pending_pi()
        with patch.object(eng, "approve", side_effect=frappe.QueryDeadlockError("deadlock")):
            with self.assertRaises(frappe.ValidationError) as cm:
                api.approve("SC Purchase Invoice", pi.name)
        self.assertIn("người khác thao tác", str(cm.exception))

    def test_d12_05_po_overrun_message_has_billed(self):
        import inspect
        from supplycore.m8_accounting.doctype.sc_purchase_invoice import sc_purchase_invoice as m
        # UX-R9-G3-01: câu báo tách sang _throw_po_overage (dùng cho cả hóa đơn một / nhiều đơn mua)
        src = inspect.getsource(m.SCPurchaseInvoice._three_way_match) + inspect.getsource(m.SCPurchaseInvoice._throw_po_overage)
        self.assertIn("_throw_po_overage", inspect.getsource(m.SCPurchaseInvoice._three_way_match))
        self.assertIn("đã lập hóa đơn khác", src)

    def test_d12_05_batch_seq_uses_max(self):
        import inspect
        from supplycore.supplycore.doctype.sc_purchase_receipt import sc_purchase_receipt as m
        src = inspect.getsource(m.SCPurchaseReceipt._create_batches_if_needed)
        self.assertIn("MAX(CAST", src)
        self.assertIn("FOR UPDATE", src)

    # --- D5-04 -------------------------------------------------------------
    def test_d5_04_procurement_plan_registered(self):
        self.assertTrue(eng.is_registered("Procurement Plan"))
        meta = frappe.get_meta("Procurement Plan")
        for f in ("approval_status", "approval_log", "budget_override_reason"):
            self.assertTrue(meta.has_field(f), f)
        self.assertIn("supplycore.utils.approval.before_submit",
                      frappe.get_hooks("doc_events").get("Procurement Plan", {}).get("before_submit", []))

    def test_d5_04_budget_reason_required(self):
        from supplycore.m2_planning.reorder import is_purchase_warehouse  # UX-R7-G1-04: kế hoạch chỉ lập cho kho mua hàng
        wh = next((w for w in frappe.get_all("SC Warehouse", filters={"is_group": 0}, pluck="name", order_by="name")
                   if is_purchase_warehouse(w)), None)
        item = frappe.db.get_value("SC Item", {"disabled": 0}, ["name", "uom"], as_dict=True)
        pp = frappe.get_doc({"doctype": "Procurement Plan", "plan_date": today(), "from_date": today(),
                             "to_date": add_days(today(), 30), "warehouse": wh, "budget": 1000, "budget_acknowledged": 1,
                             "items": [{"item_code": item.name, "uom": item.uom, "planned_qty": 10, "estimated_unit_cost": 500}]})
        with self.assertRaises(frappe.ValidationError):
            pp.insert(ignore_permissions=True)
        pp.budget_override_reason = "Giá tăng"
        pp.insert(ignore_permissions=True)
        self.assertEqual(pp.approval_status, eng.DRAFT)
