"""UX vòng 19. bench --site <site> run-tests --module supplycore.tests.test_ux_v19"""

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.tests import test_f15_award_decision as f15
from supplycore.utils import award as aw
from supplycore.utils import tender as t
from supplycore.utils.private_files import make_private


class TestUxV19(FrappeTestCase):
    setUp = f15.TestF15AwardDecision.setUp
    tearDown = f15.TestF15AwardDecision.tearDown

    def test_v14_02_block_award_when_plan_not_approved(self):
        """Kế hoạch bị từ chối / chưa duyệt → không nhập kết quả cho gói thuộc kế hoạch đó."""
        plan = self.pkg.tender_plan
        frappe.db.set_value("SC Tender Plan", plan, {"docstatus": 0, "approval_status": "Từ chối"})
        self.assertRaisesRegex(frappe.ValidationError, "kế hoạch", aw.make_from_package, self.pkg.name)
        frappe.db.set_value("SC Tender Plan", plan, {"docstatus": 1, "approval_status": "Đã duyệt"})
        name = aw.make_from_package(self.pkg.name)
        frappe.db.set_value("SC Tender Plan", plan, {"docstatus": 0, "approval_status": "Từ chối"})
        d = frappe.get_doc("SC Award Decision", name)
        d.decision_no = "19/QĐ"
        self.assertRaisesRegex(frappe.ValidationError, "kế hoạch", d.save)

    def test_v19_03_no_placeholder_decision_no(self):
        d = frappe.get_doc("SC Award Decision", aw.make_from_package(self.pkg.name))
        self.assertFalse(d.decision_no)

    def test_v19_01_reupload_same_file_no_duplicate_error(self):
        """Tải lại tệp đã có bản riêng tư cùng tên → dùng lại/đặt tên mới, không báo FileExistsError."""
        fname = "_t_ux19_dup.txt"
        a = frappe.get_doc({"doctype": "File", "file_name": fname, "is_private": 1, "content": b"ux19 a"}).insert(ignore_permissions=True)
        b = frappe.get_doc({"doctype": "File", "file_name": fname, "is_private": 0, "content": b"ux19 b"}).insert(ignore_permissions=True)
        url = make_private(b.file_url)
        self.assertTrue(url.startswith("/private/files/"))
        self.assertNotEqual(url, a.file_url)  # khác nội dung → bản mới
        c = frappe.get_doc({"doctype": "File", "file_name": fname, "is_private": 0, "content": b"ux19 a"}).insert(ignore_permissions=True)
        self.assertEqual(make_private(c.file_url), a.file_url)  # cùng nội dung → dùng lại

    def test_v19_02_award_attachment_private(self):
        f = frappe.get_doc({"doctype": "File", "file_name": "_t_ux19_qd.txt", "is_private": 0, "content": b"ux19 qd"}).insert(ignore_permissions=True)
        d = frappe.get_doc("SC Award Decision", aw.make_from_package(self.pkg.name))
        d.decision_no, d.attachment = "19/QĐ", f.file_url
        d.save()
        self.assertTrue(d.attachment.startswith("/private/files/"))
