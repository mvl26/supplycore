"""F03 — Bộ máy phê duyệt dùng chung.

Chạy: bench --site <site> run-tests --module supplycore.tests.test_f03_approval
Dữ liệu: dựa trên seed demo (PO đã submit để lấy NCC/vật tư, quy tắc mặc định của patch f03).
"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_to_date, flt, now, today

from supplycore.utils import approval as eng

OWNER = "thukho.trungtam@bv.local"
MANAGER = "nv.muasam@bv.local"
EXEC = "_t.f03.exec@sc.local"
BOTH = "_t.f03.both@sc.local"
DELEGATE = "_t.f03.delegate@sc.local"


def _user(email, roles):
    if frappe.db.exists("User", email):
        return email
    frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0,
                    "roles": [{"role": r} for r in roles]}).insert(ignore_permissions=True)
    return email


class TestF03Approval(FrappeTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not frappe.db.exists("SC Approval Rule", "Đơn mua hàng"):
            raise cls.skipTest(cls, "Thiếu quy tắc mặc định (chạy bench migrate)")
        rule = frappe.get_doc("SC Approval Rule", "Đơn mua hàng")
        cls.threshold = flt(next(s.amount_from for s in rule.steps if s.role == eng.EXECUTIVE))

    def setUp(self):
        frappe.set_user("Administrator")
        _user(EXEC, ["SupplyCore Executive", "SupplyCore User"])
        _user(BOTH, ["SupplyCore Manager", "SupplyCore Executive", "SupplyCore User"])
        _user(DELEGATE, ["SupplyCore Purchaser"])  # đọc được PO, không có vai trò QL
        self.assertIn("SupplyCore Manager", frappe.get_roles(MANAGER))

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        frappe.clear_document_cache("SC Approval Rule", "Đơn mua hàng")
        for u in (OWNER, MANAGER, EXEC, BOTH, DELEGATE):
            frappe.clear_cache(user=u)

    # -- helpers --
    def _po(self, amount, owner=OWNER):
        # dữ liệu tester có thể đưa NCC vào danh sách đen / ngừng dùng → chọn PO của NCC còn dùng được
        name = frappe.db.sql("""select po.name from `tabSC Purchase Order` po join `tabSC Supplier` s on s.name = po.supplier
                                where po.docstatus = 1 and ifnull(s.blacklist_flag, 0) = 0 and ifnull(s.disabled, 0) = 0
                                order by po.creation desc limit 1""")[0][0]
        src = frappe.get_doc("SC Purchase Order", name)
        row = src.items[0]
        # F17: đơn giá khóa theo nguồn → dùng báo giá đã duyệt với đúng đơn giá cần thử ngưỡng
        q = frappe.get_doc({"doctype": "SC Supplier Quotation", "supplier": src.supplier, "quotation_date": today(),
                            "valid_till": add_days(today(), 30), "purchase_method": "Mua lẻ",
                            "attachment": "/private/files/bg.pdf",
                            "items": [{"item": row.item, "uom": row.uom, "qty": 1, "rate": amount}]}).insert()
        q.submit()
        po = frappe.get_doc({
            "doctype": "SC Purchase Order", "supplier": src.supplier, "to_warehouse": src.to_warehouse,
            "transaction_date": today(), "schedule_date": add_days(today(), 7),
            "items": [{"item": row.item, "qty": 1, "uom": row.uom, "rate": amount,
                       "sc_source_type": "Báo giá", "sc_supplier_quotation": q.name}],
        }).insert()
        frappe.db.set_value("SC Purchase Order", po.name, "owner", owner, update_modified=False)
        return frappe.get_doc("SC Purchase Order", po.name)

    def _reload(self, doc):
        return frappe.get_doc(doc.doctype, doc.name)

    def _as(self, user, fn, *a):
        frappe.set_user(user)
        try:
            return fn(*a)
        finally:
            frappe.set_user("Administrator")

    # -- AC01: ngưỡng → số bậc --
    def test_ac01_steps_by_threshold(self):
        big = self._po(self.threshold * 1.2)
        self.assertEqual(eng.start(big), eng.PENDING)
        big = self._reload(big)
        self.assertEqual([s["role"] for s in eng._steps(big)], [eng.MANAGER, eng.EXECUTIVE])
        self.assertEqual(big.approval_stage, "Manager Review")  # đồng bộ trường cũ

        small = self._po(self.threshold * 0.8)
        eng.start(small)
        self.assertEqual([s["role"] for s in eng._steps(self._reload(small))], [eng.MANAGER])

    def test_full_flow_two_steps_then_auto_submit(self):
        po = self._po(self.threshold * 1.2)
        eng.start(po)
        self.assertEqual(self._as(MANAGER, eng.approve, self._reload(po), "ok QL"), eng.PENDING)
        po = self._reload(po)
        self.assertEqual((po.current_step, po.approval_stage, po.manager_approved_by), (2, "Executive Review", MANAGER))
        with self.assertRaises(frappe.PermissionError):  # QL không duyệt được bậc GĐ
            self._as(MANAGER, eng.approve, po)
        self.assertEqual(self._as(EXEC, eng.approve, po, "ok GĐ"), eng.APPROVED)
        po = self._reload(po)
        self.assertEqual((po.approval_status, po.docstatus, po.approval_stage), (eng.APPROVED, 1, "Approved"))
        self.assertEqual([r.action for r in po.approval_log], ["Trình duyệt", "Duyệt", "Duyệt"])

    # -- BR02 --
    def test_br02_same_user_cannot_approve_consecutive_steps(self):
        po = self._po(self.threshold * 1.2)
        eng.start(po)
        self._as(BOTH, eng.approve, self._reload(po))
        ok, _b, reason = eng.check_can_approve(self._reload(po), BOTH)
        self.assertFalse(ok)
        self.assertIn("bậc trước", reason)

    def test_br02_owner_cannot_approve(self):
        po = self._po(self.threshold * 0.8, owner=MANAGER)
        eng.start(po)
        with self.assertRaises(frappe.PermissionError):
            self._as(MANAGER, eng.approve, self._reload(po))

    def test_ux_b01_administrator_cannot_approve_own(self):
        # Báo cáo UX B-01: Administrator lập rồi tự duyệt — BA không miễn Administrator
        po = self._po(self.threshold * 0.8, owner="Administrator")
        eng.start(po)
        ok, _b, reason = eng.check_can_approve(self._reload(po), "Administrator")
        self.assertFalse(ok)
        self.assertIn("tự duyệt", reason)
        with self.assertRaises(frappe.PermissionError):
            eng.approve(self._reload(po))
        # Administrator vẫn duyệt được chứng từ người khác lập (xử lý sự cố)
        po2 = self._po(self.threshold * 0.8)
        eng.start(po2)
        self.assertTrue(eng.check_can_approve(self._reload(po2), "Administrator")[0])

    # -- BR01: submit --
    def test_br01_submit_blocked_until_approved(self):
        po = self._po(self.threshold * 1.2)
        frappe.set_user(OWNER)
        with self.assertRaises(frappe.ValidationError):
            eng.before_submit(po)

    def test_br01_last_step_approver_can_submit_directly(self):
        po = self._po(self.threshold * 0.8)
        frappe.set_user(MANAGER)
        eng.before_submit(po)  # một bậc QL, người bấm Submit là QL → coi như duyệt
        self.assertEqual(po.approval_status, eng.APPROVED)
        self.assertEqual([r.action for r in po.approval_log], ["Trình duyệt", "Duyệt"])

    # -- E1 --
    def test_e1_no_rule_means_approved(self):
        frappe.db.set_value("SC Approval Rule", "Đơn mua hàng", "enabled", 0)
        frappe.clear_document_cache("SC Approval Rule", "Đơn mua hàng")
        po = self._po(self.threshold * 1.2)
        frappe.set_user(OWNER)
        eng.before_submit(po)
        self.assertEqual(po.approval_status, eng.APPROVED)

    # -- AC02 / E4 --
    def test_ac02_edit_after_approval_returns_to_step_1(self):
        po = self._po(self.threshold * 1.2)
        eng.start(po)
        self._as(MANAGER, eng.approve, self._reload(po))
        po = self._reload(po)
        self.assertEqual(po.current_step, 2)
        po.items[0].qty = 2
        po.save()
        po = self._reload(po)
        self.assertEqual((po.approval_status, po.current_step), (eng.PENDING, 1))
        self.assertEqual(po.approval_log[-1].action, "Trả lại")
        self.assertIn("bị sửa", po.approval_log[-1].comment)
        # sửa trường không ảnh hưởng tiền/dòng hàng → không quay lại
        self._as(MANAGER, eng.approve, po)
        po = self._reload(po)
        po.payment_terms = "Thanh toán 30 ngày"
        po.save()
        self.assertEqual(self._reload(po).current_step, 2)

    # -- AC03 / E2 --
    def test_ac03_overdue_alert_and_resolve(self):
        po = self._po(self.threshold * 0.8)
        eng.start(po)
        frappe.db.set_value("SC Purchase Order", po.name, "step_started_at", add_to_date(now(), hours=-25))
        self.assertGreater(eng.check_overdue_approvals(), 0)
        flt_ = {"alert_type": "approval_overdue", "reference_name": po.name, "resolved": 0}
        n = frappe.db.count("SC Alert", flt_)
        self.assertGreater(n, 0)
        # UX-B05: một cảnh báo, người nhận ghi trong sc_recipients
        self.assertIn(MANAGER, ",".join(frappe.get_all("SC Alert", filters=flt_, pluck="sc_recipients")))
        eng.check_overdue_approvals()
        self.assertEqual(frappe.db.count("SC Alert", flt_), n)  # không sinh trùng
        self._as(MANAGER, eng.approve, self._reload(po))
        self.assertEqual(frappe.db.count("SC Alert", flt_), 0)

    # -- từ chối / trình lại --
    def test_reject_requires_comment_then_resubmit(self):
        po = self._po(self.threshold * 0.8)
        eng.start(po)
        with self.assertRaises(frappe.ValidationError):
            self._as(MANAGER, eng.reject, self._reload(po), "")
        self._as(MANAGER, eng.reject, self._reload(po), "Giá cao")
        po = self._reload(po)
        self.assertEqual((po.approval_status, po.approval_stage, po.rejection_reason), (eng.REJECTED, "Rejected", "Giá cao"))
        self.assertEqual(eng.start(po), eng.PENDING)

    # -- BR04 --
    def test_br04_rule_change_does_not_affect_pending(self):
        po = self._po(self.threshold * 1.2)
        eng.start(po)
        rule = frappe.get_doc("SC Approval Rule", "Đơn mua hàng")
        rule.steps = [s for s in rule.steps if s.role == eng.MANAGER]
        rule.save()
        self.assertEqual(self._as(MANAGER, eng.approve, self._reload(po)), eng.PENDING)
        self.assertEqual(self._reload(po).current_step, 2)

    # -- E3 --
    def test_e3_delegation(self):
        po = self._po(self.threshold * 0.8)
        eng.start(po)
        self.assertFalse(eng.check_can_approve(self._reload(po), DELEGATE)[0])
        # UX-R10-G4-10: kiểm người nhận (phải xem được đủ loại chứng từ) có test riêng — ở đây chỉ thử bộ máy duyệt thay
        from unittest import mock
        from supplycore.supplycore.doctype.sc_approval_delegation.sc_approval_delegation import SCApprovalDelegation
        with mock.patch.object(SCApprovalDelegation, "_check_delegate"):
            frappe.get_doc({"doctype": "SC Approval Delegation", "delegator": MANAGER, "delegate": DELEGATE,
                            "from_date": today(), "to_date": add_days(today(), 3), "role": eng.MANAGER}).insert()
        ok, behalf, _r = eng.check_can_approve(self._reload(po), DELEGATE)
        self.assertTrue(ok, _r)
        self.assertEqual(behalf, MANAGER)
        self._as(DELEGATE, eng.approve, self._reload(po))
        log = self._reload(po).approval_log[-1]
        self.assertEqual((log.user, log.on_behalf_of), (DELEGATE, MANAGER))
        self.assertIn("ủy quyền", log.comment)

    # -- MR: duyệt sau submit --
    def test_material_request_post_submit_approval(self):
        # MR không gắn HĐ khung (dữ liệu tester trên site local có thể gắn HĐ đã hết hạn — UX-RT-G1-08 chặn khi trình)
        name = [x[0] for x in frappe.db.sql("""SELECT mr.name FROM `tabSC Material Request` mr WHERE mr.docstatus = 1
            AND NOT EXISTS (SELECT 1 FROM `tabSC Material Request Item` i WHERE i.parent = mr.name
                            AND IFNULL(i.framework_contract, '') != '') LIMIT 1""")]
        if not name:
            self.skipTest("Không có MR demo")
        frappe.db.set_value("SC Material Request", name[0], {"status": "Pending", "approval_status": "Nháp",
                                                              "owner": OWNER}, update_modified=False)
        mr = frappe.get_doc("SC Material Request", name[0])
        self.assertEqual(eng.start(mr), eng.PENDING)
        frappe.set_user(MANAGER)
        res = frappe.get_doc("SC Material Request", name[0]).approve()
        frappe.set_user("Administrator")
        self.assertEqual(res["status"], "Approved")
        self.assertEqual(frappe.db.get_value("SC Material Request", name[0], "approval_status"), eng.APPROVED)

    # -- Chờ tôi duyệt --
    def test_my_pending_lists_only_actionable(self):
        from supplycore.api.approval import my_pending, my_pending_count

        po = self._po(self.threshold * 0.8)
        eng.start(po)
        frappe.set_user(MANAGER)
        self.assertIn(po.name, [r["name"] for r in my_pending()["rows"]])
        self.assertGreaterEqual(my_pending_count()["count"], 1)
        frappe.set_user(OWNER)
        self.assertNotIn(po.name, [r["name"] for r in my_pending()["rows"]])

    def test_new_copy_resets_approval(self):
        po = self._po(self.threshold * 0.8)
        eng.start(po)
        copy = frappe.copy_doc(self._reload(po))
        copy.insert()
        self.assertEqual((copy.approval_status, len(copy.approval_log)), (eng.DRAFT, 0))

    def test_rule_validation(self):
        rule = frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "_t bad", "document_type": "SC Item",
                               "priority": 1, "steps": [{"step_no": 1, "role": eng.MANAGER}]})
        with self.assertRaises(frappe.ValidationError):
            rule.insert()
