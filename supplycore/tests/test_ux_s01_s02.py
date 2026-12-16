"""UX-S01 (thay hội đồng: lập quyết định thay thế, biên bản nạp lại thành viên) và S-02 (phiếu trả NCC giữ số lô NCC)."""
import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.tests import test_f21_inspection_record as f21
from supplycore.utils import council as cu
from supplycore.utils import inspection_record as ir


class TestUxS01S02(FrappeTestCase):
    setUp = f21.TestF21InspectionRecord.setUp
    tearDown = f21.TestF21InspectionRecord.tearDown
    _pr = f21.TestF21InspectionRecord._pr
    _record = f21.TestF21InspectionRecord._record
    _confirm = f21.TestF21InspectionRecord._confirm

    def test_s01_replacement_and_switch(self):
        pr = self._pr()
        doc = self._record(pr)
        ir.send_for_confirmation(doc.name)
        frappe.set_user(f21.TK)
        ir.confirm(doc.name)  # Thư ký xác nhận trước khi đổi hội đồng
        frappe.set_user("Administrator")
        new = frappe.get_doc("SC Council", cu.make_replacement(self.council))
        self.assertEqual(new.docstatus, 0)
        self.assertEqual({m.user for m in new.members}, {f21.MS, f21.TK, f21.DD, f21.GD})
        new.members = [m for m in new.members if m.user != f21.DD]  # thay một ủy viên
        new.decision_no, new.decision_date, new.decision_file = "03/QĐ-BV", frappe.utils.today(), "/files/qd2.pdf"
        new.save()
        new.submit()
        self.assertEqual(cu.current_of(self.council), new.name)
        ir.switch_to_current_council(doc.name)
        doc.reload()
        self.assertEqual(doc.council, new.name)
        members = {m.member: m for m in doc.members}
        self.assertNotIn(f21.DD, members)
        self.assertTrue(members[f21.TK].confirmed)  # giữ xác nhận còn hợp lệ

    def test_s02_return_keeps_supplier_batch(self):
        pr = self._pr(100)
        doc = self._record(pr, qty_accepted=90, qty_rejected=10, reject_reason="Hư hỏng")
        ir.send_for_confirmation(doc.name)
        doc = self._confirm(doc, [f21.TK, f21.DD, f21.MS])
        ret = frappe.get_doc("SC Purchase Receipt", doc.return_receipt)
        self.assertEqual(ret.items[0].supplier_batch_no, pr.items[0].supplier_batch_no)
