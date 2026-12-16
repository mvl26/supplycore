"""F05 — Hội đồng. bench --site <site> run-tests --module supplycore.tests.test_f05_council"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.utils import council as cu

TK, MS, DD, GD = "thukho.trungtam@bv.local", "nv.muasam@bv.local", "dieuduong.truong@bv.local", "test.executive@sc.local"


class TestF05Council(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.wh = frappe.get_all("SC Warehouse", filters={"is_group": 0}, pluck="name", limit=2)
        # Cô lập khỏi hội đồng demo đang hiệu lực (seed_councils) — rollback ở tearDown
        frappe.db.sql("update `tabSC Council` set status = 'Hết hiệu lực', valid_to = DATE_SUB(CURDATE(), INTERVAL 1 DAY) where docstatus = 1 and status = 'Hiệu lực'")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        for u in (TK, MS, DD, GD):  # vai trò cache trong Redis không theo rollback
            frappe.clear_cache(user=u)

    def _council(self, ctype="Kiểm nhập", chair=MS, year_end=0, warehouses=None, valid_from=None, submit=True,
                 members=None):
        doc = frappe.get_doc({
            "doctype": "SC Council", "council_type": ctype, "council_name": f"HĐ {ctype} test",
            "decision_no": "01/QĐ-BV", "decision_date": today(), "valid_from": valid_from or today(),
            "decision_file": "/files/qd.pdf", "is_year_end": year_end,
            "warehouses": [{"warehouse": w} for w in (warehouses or [])],
            "members": members or [
                {"user": chair, "position": "Trưởng khoa Dược", "council_role": "Chủ tịch"},
                {"user": TK, "position": "Thủ kho", "council_role": "Thư ký"},
                {"user": DD, "position": "Thống kê", "council_role": "Ủy viên"},
            ]}).insert()
        if submit:
            doc.submit()  # Administrator: bỏ qua bước duyệt GĐ (F03), có ghi log
        return doc

    def test_br01_exactly_one_chair_and_secretary(self):
        with self.assertRaises(frappe.ValidationError):
            self._council(members=[
                {"user": MS, "position": "A", "council_role": "Chủ tịch"},
                {"user": TK, "position": "B", "council_role": "Chủ tịch"},
                {"user": DD, "position": "C", "council_role": "Thư ký"}])
        with self.assertRaises(frappe.ValidationError):
            self._council(members=[
                {"user": MS, "position": "A", "council_role": "Chủ tịch"},
                {"user": TK, "position": "B", "council_role": "Ủy viên"},
                {"user": DD, "position": "C", "council_role": "Ủy viên"}])

    def test_min_three_members(self):
        with self.assertRaises(frappe.ValidationError):
            self._council(members=[{"user": MS, "position": "A", "council_role": "Chủ tịch"},
                                   {"user": TK, "position": "B", "council_role": "Thư ký"}])

    def test_ac02_year_end_stocktake_chair_must_be_executive(self):
        with self.assertRaises(frappe.ValidationError):
            self._council("Kiểm kê", chair=MS, year_end=1)
        if frappe.db.exists("User", GD):
            c = self._council("Kiểm kê", chair=GD, year_end=1)
            self.assertEqual(c.status, "Hiệu lực")

    def test_submit_grants_role_and_ac01_suggest(self):
        c = self._council(warehouses=self.wh[:1])
        self.assertEqual(frappe.db.get_value("SC Council", c.name, "status"), "Hiệu lực")
        self.assertIn(cu.COUNCIL_ROLE, frappe.get_roles(TK))
        s = cu.suggest("Kiểm nhập", self.wh[0])
        self.assertEqual(s["name"], c.name)
        self.assertEqual(len(s["members"]), 3)
        if len(self.wh) > 1:  # kho ngoài phạm vi → không gợi ý hội đồng này
            other = cu.suggest("Kiểm nhập", self.wh[1])
            self.assertTrue(other is None or other["name"] != c.name)
        with self.assertRaises(frappe.ValidationError):
            cu.assert_council_valid(c.name, "Kiểm kê", self.wh[0])

    def test_new_council_replaces_old_and_revokes_role(self):
        old = self._council(warehouses=self.wh[:1], valid_from=add_days(today(), -30))
        new = self._council(warehouses=self.wh[:1], members=[
            {"user": MS, "position": "Trưởng khoa Dược", "council_role": "Chủ tịch"},
            {"user": DD, "position": "Thủ kho", "council_role": "Thư ký"},
            {"user": "Administrator", "position": "Thống kê", "council_role": "Ủy viên"}])
        self.assertEqual(frappe.db.get_value("SC Council", old.name, ["status", "replaced_by"]), ("Thay thế", new.name))
        frappe.clear_cache(user=TK)
        self.assertNotIn(cu.COUNCIL_ROLE, frappe.get_roles(TK))
        # biên bản ngày trước khi thay thế vẫn dùng được hội đồng cũ
        cu.assert_council_valid(old.name, "Kiểm nhập", self.wh[0], add_days(today(), -5))

    def test_expiry_job(self):
        c = self._council(valid_from=add_days(today(), -10))
        frappe.db.set_value("SC Council", c.name, "valid_to", add_days(today(), -1))
        cu.daily_update_status()
        self.assertEqual(frappe.db.get_value("SC Council", c.name, "status"), "Hết hiệu lực")
        frappe.clear_cache(user=TK)
        self.assertNotIn(cu.COUNCIL_ROLE, frappe.get_roles(TK))

    def test_members_locked_after_submit(self):
        c = self._council()
        c.members[0].position = "Khác"
        with self.assertRaises(frappe.UpdateAfterSubmitError):
            c.save()
