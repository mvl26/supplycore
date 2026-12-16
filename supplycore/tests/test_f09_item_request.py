"""F09 — Đề nghị và duyệt mã vật tư. bench --site <site> run-tests --module supplycore.tests.test_f09_item_request"""

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.utils import item_request as ir


def _user(email, roles):
    if not frappe.db.exists("User", email):
        frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0,
                        "user_type": "System User"}).insert(ignore_permissions=True)
    u = frappe.get_doc("User", email)
    u.set("roles", [])
    for r in roles:
        u.append("roles", {"role": r})
    u.save(ignore_permissions=True)
    return email


class TestF09ItemRequest(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.set_single_value("SupplyCore Settings", "require_item_approval", 0)
        frappe.cache.delete_value("supplycore:settings")
        self.group = frappe.db.get_value("SC Item Group", {"is_group": 0})
        self.uom = frappe.db.get_value("SC UOM", {})
        self.dept = frappe.db.get_value("SC Department", {})
        self.base = frappe.get_doc({"doctype": "SC Item", "item_code": "F09-BT5-" + frappe.generate_hash(length=4),
                                    "item_name": "Bơm tiêm 5ml B.Braun", "item_group": self.group, "uom": self.uom,
                                    "brand_name": "B.Braun"}).insert()
        self.ward = _user("f09.ward@test.local", ["SupplyCore Ward Staff"])
        self.master = _user("f09.master@test.local", ["SupplyCore Item Master"])
        self.council = _user("f09.council@test.local", ["SupplyCore Council Member"])
        self.buyer = _user("f09.buyer@test.local", ["SupplyCore Purchaser", "Purchase Officer"])

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.set_single_value("SupplyCore Settings", "require_item_approval", 0)
        frappe.cache.delete_value("supplycore:settings")
        frappe.db.rollback()

    def _req(self, name="Bom tiem 5 ml BBraun", **kw):
        frappe.set_user(self.ward)
        d = frappe.get_doc({"doctype": "SC Item Request", "request_type": "Mã mới", "requested_by_dept": self.dept,
                            "proposed_name": name, "technical_spec": "Bơm tiêm nhựa 5ml, kim 25G", "brand": "B.Braun",
                            "item_group": self.group, "uom": self.uom, "est_annual_qty": 10000, "est_price": 1500,
                            "reason": "Dùng cho khoa", **kw})
        d.insert()
        return d

    def test_ac01_similar_found(self):
        d = self._req()
        hits = {r.item: r.score for r in d.duplicate_check}
        self.assertIn(self.base.name, hits)
        self.assertGreaterEqual(hits[self.base.name], 0.8)

    def test_ac02_approved_creates_item(self):
        d = self._req("Găng tay phẫu thuật vô trùng số 7 F09", model="GT-7")
        d.send()
        frappe.set_user(self.master)
        d = frappe.get_doc("SC Item Request", d.name)
        d.standardize()
        frappe.set_user(self.council)
        d = frappe.get_doc("SC Item Request", d.name)
        d.decide("Đồng ý")
        d.reload()
        self.assertEqual(d.status, ir.APPROVED)
        it = frappe.get_doc("SC Item", d.created_item)
        self.assertEqual(it.sc_item_request, d.name)
        self.assertEqual(it.item_name, d.proposed_name)
        self.assertEqual(it.model, "GT-7")
        self.assertEqual(it.uom, self.uom)

    def test_ac03_direct_create_blocked(self):
        frappe.db.set_single_value("SupplyCore Settings", "require_item_approval", 1)
        frappe.cache.delete_value("supplycore:settings")
        frappe.set_user(self.buyer)
        it = frappe.get_doc({"doctype": "SC Item", "item_code": "F09-X-" + frappe.generate_hash(length=4), "item_name": "X F09",
                             "item_group": self.group, "uom": self.uom})
        with self.assertRaises(frappe.PermissionError):
            ir.guard_item_insert(it)

    def test_br04_requester_cannot_decide(self):
        d = self._req("Dây truyền dịch F09 test")
        d.send()
        frappe.set_user("Administrator")
        frappe.get_doc("SC Item Request", d.name).standardize()
        _user(self.ward, ["SupplyCore Ward Staff", "SupplyCore Council Member"])
        frappe.set_user(self.ward)
        with self.assertRaises(frappe.PermissionError):
            frappe.get_doc("SC Item Request", d.name).decide("Đồng ý")

    def test_e1_use_existing(self):
        d = self._req()
        d.send()
        frappe.set_user(self.master)
        d = frappe.get_doc("SC Item Request", d.name)
        d.standardize(use_existing=self.base.name)
        d.reload()
        self.assertEqual((d.status, d.created_item, d.docstatus), (ir.EXISTING, self.base.name, 1))

    def test_e2_discontinue_blocks_po(self):
        frappe.set_user("Administrator")
        d = frappe.get_doc({"doctype": "SC Item Request", "request_type": "Ngừng sử dụng", "ref_item": self.base.name,
                            "requested_by_dept": self.dept, "proposed_name": self.base.item_name, "technical_spec": "-",
                            "item_group": self.group, "uom": self.uom, "est_annual_qty": 1, "est_price": 1,
                            "reason": "Không dùng nữa", "status": ir.COUNCIL}).insert()
        d.db_set("status", ir.COUNCIL)
        d.db_set("owner", self.ward)
        d.reload()
        d.decide("Đồng ý")
        self.assertTrue(frappe.db.get_value("SC Item", self.base.name, "is_discontinued"))
        po = frappe._dict(items=[frappe._dict(idx=1, item=self.base.name)])
        frappe.clear_document_cache("SC Item", self.base.name)
        with self.assertRaises(frappe.ValidationError):
            ir.block_discontinued(po)

    def test_br01_unique(self):
        vals = {"item_group": self.group, "uom": self.uom, "brand_name": "ACME", "model": "M-1", "specification": "10ml"}
        frappe.get_doc({"doctype": "SC Item", "item_code": "F09-U1-" + frappe.generate_hash(length=4), "item_name": "U1", **vals}).insert()
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({"doctype": "SC Item", "item_code": "F09-U2-" + frappe.generate_hash(length=4), "item_name": "U2", **vals}).insert()

    def test_pf18_renders(self):
        d = self._req("Kim luồn F09 test")
        frappe.set_user("Administrator")
        html = ir.print_list(names=[d.name])
        self.assertIn("Danh sách đề nghị bổ sung danh mục", html)  # UX-V14-09: không in mã nội bộ PF-18
        self.assertNotIn("Mẫu số: PF-", html)
        self.assertIn("Kim luồn F09 test", html)
