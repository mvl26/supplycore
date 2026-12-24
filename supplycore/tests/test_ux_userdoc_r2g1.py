"""Retest lượt 2 nhóm G1: phiếu cấp người bệnh từ yêu cầu cấp phát, phiếu nhập SL 0 / NSX, HĐ khung khi duyệt
yêu cầu vật tư, phiếu trả khi chưa có email, thử lại khi deadlock."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today


def _pr_source():
    return frappe.db.get_value("SC Purchase Receipt", {"docstatus": 1, "is_return": 0}, "name", order_by="creation desc")


class TestUserDocR2G1(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---- M23-06 / M23-07 ----
    def _draft_pr(self):
        src = _pr_source()
        if not src:
            self.skipTest("không có phiếu nhập")
        d = frappe.copy_doc(frappe.get_doc("SC Purchase Receipt", src))
        d.posting_date = today()
        return d

    def test_pr_zero_qty_blocked_on_save(self):
        d = self._draft_pr()
        d.items[0].qty = 0
        with self.assertRaises(frappe.ValidationError) as cm:
            d._validate_lines_on_save()
        self.assertIn("Dòng 1", str(cm.exception))

    def test_pr_mfg_after_posting_date(self):
        d = self._draft_pr()
        d.posting_date = add_days(today(), -2)
        d.items[0].qty = d.items[0].qty or 1
        d.items[0].manufacturing_date = add_days(today(), -1)
        with self.assertRaises(frappe.ValidationError) as cm:
            d._validate_lines_on_save()
        self.assertIn("sau ngày nhập", str(cm.exception))
        d.items[0].manufacturing_date = add_days(today(), -30)
        d._validate_lines_on_save()

    # ---- R2-G1-01 ----
    def test_pd_fill_from_request(self):
        dr = frappe.db.sql("""SELECT dr.name, dr.encounter_id, dr.stock_entry, se.from_warehouse
            FROM `tabSC Dispensing Request` dr JOIN `tabSC Stock Entry` se ON se.name = dr.stock_entry
            WHERE se.docstatus = 1 AND IFNULL(dr.encounter_id, '') != '' LIMIT 1""", as_dict=True)
        if not dr:
            self.skipTest("không có yêu cầu cấp phát đã xuất kho")
        dr = dr[0]
        item = frappe.db.get_value("SC Stock Entry Item", {"parent": dr.stock_entry}, "item")
        pd = frappe.new_doc("SC Patient Dispensing")
        pd.dispensing_request = dr.name
        pd.append("items", {"item": item, "qty": 1})
        pd._fill_from_request()
        self.assertEqual(pd.encounter_id, dr.encounter_id)
        self.assertEqual(pd.stock_entry, dr.stock_entry)
        self.assertEqual(pd.items[0].warehouse, dr.from_warehouse)

    def test_make_patient_dispensing_requires_issued(self):
        name = frappe.db.get_value("SC Dispensing Request", {"docstatus": 1, "status": ["!=", "Issued"],
                                                             "purpose": "Patient-Specific"}, "name")
        if not name:
            self.skipTest("không có yêu cầu phù hợp")
        dr = frappe.get_doc("SC Dispensing Request", name)
        if dr.patient_dispensing and frappe.db.get_value("SC Patient Dispensing", dr.patient_dispensing, "docstatus") == 0:
            self.skipTest("đã có phiếu nháp")
        with self.assertRaises(frappe.ValidationError):
            dr.make_patient_dispensing()

    # ---- M23-08 tiêu chí 2 ----
    def test_mr_rechecks_fc_at_each_approval_step(self):
        row = frappe.db.sql("""SELECT mr.name, i.framework_contract FROM `tabSC Material Request` mr
            JOIN `tabSC Material Request Item` i ON i.parent = mr.name
            WHERE IFNULL(i.framework_contract, '') != '' LIMIT 1""", as_dict=True)
        if not row:
            self.skipTest("không có yêu cầu vật tư theo HĐ khung")
        mr = frappe.get_doc("SC Material Request", row[0].name)
        frappe.db.set_value("Framework Contract", row[0].framework_contract,
                            {"docstatus": 1, "status": "Active", "valid_from": add_days(today(), -60),
                             "valid_to": add_days(today(), -1)}, update_modified=False)
        self.assertTrue(mr.approval_warnings())
        with self.assertRaises(frappe.ValidationError) as cm:
            mr.before_approval_step()
        self.assertIn("hết hạn", str(cm.exception))

    def test_approve_calls_step_hook(self):
        from supplycore.utils import approval
        calls = []
        doc = SimpleNamespace(before_approval_step=lambda step: calls.append(step))
        with patch.object(approval, "lock_for_approval"), \
             patch.object(approval, "check_can_approve", return_value=(True, None, None)), \
             patch.object(approval, "current_step", return_value=SimpleNamespace(step_no=1, role="X")), \
             patch.object(approval, "_log", side_effect=RuntimeError("stop")):
            with self.assertRaises(RuntimeError):
                approval.approve(doc)
        self.assertEqual(len(calls), 1)

    # ---- R2-G1-03 ----
    def test_return_notice_without_email_account(self):
        if frappe.db.exists("Email Account", {"enable_outgoing": 1}):
            self.skipTest("site có email gửi đi")
        src = frappe.db.get_value("SC Purchase Receipt", {"is_return": 1, "docstatus": 1}, "name")
        if not src:
            self.skipTest("không có phiếu trả")
        d = frappe.get_doc("SC Purchase Receipt", src)
        if not frappe.db.get_value("SC Supplier", d.supplier, "email_id"):
            self.skipTest("NCC không có email")
        with patch("frappe.sendmail") as sm:
            d._send_return_notification(force=1)
        sm.assert_not_called()

    # ---- R2-G1-04 ----
    def test_submit_doc_retries_deadlock(self):
        from supplycore.api import frontend
        good = SimpleNamespace(submit=lambda: None, as_dict=lambda: {"ok": 1})
        seq = [frappe.QueryDeadlockError("deadlock"), good]

        def fake_get_doc(*a, **k):
            x = seq.pop(0)
            if isinstance(x, Exception):
                raise x
            return x
        with patch.object(frappe, "has_permission", return_value=True), \
             patch.object(frappe, "get_doc", side_effect=fake_get_doc), \
             patch("time.sleep"):
            out = frontend.submit_doc("SC Stock Entry", "X-NOT-EXIST")
        self.assertEqual(out, {"ok": 1})
