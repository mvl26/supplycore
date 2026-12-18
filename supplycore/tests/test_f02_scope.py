"""F02 — Phân quyền theo kho, khoa, nhóm hàng.

Chạy: bench --site <site> run-tests --module supplycore.tests.test_f02_scope
Dữ liệu dựa trên seed demo (Kho Khoa Dược, Kho Trung chuyển, phiếu chuyển Trung chuyển → Khoa Dược).
"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.utils import scope as sc_scope

STOREKEEPER = "thukho.trungtam@bv.local"
MANAGER = "nv.muasam@bv.local"
EXECUTIVE = "test.executive@sc.local"
WARD = "dieuduong.truong@bv.local"
NEW_TK = "_t.f02.newtk@sc.local"
TOUCHED = (STOREKEEPER, MANAGER, EXECUTIVE, WARD, NEW_TK)


class TestF02Scope(FrappeTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for u in (STOREKEEPER, MANAGER, WARD):
            if not frappe.db.exists("User", u):
                raise cls.skipTest(cls, f"Thiếu user demo {u}")

    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        for u in TOUCHED:
            frappe.clear_cache(user=u)
            frappe.clear_document_cache(sc_scope.SCOPE_DT, u)
        frappe.clear_document_cache("SupplyCore Settings", "SupplyCore Settings")

    # -- helpers --
    def _scope(self, user, **kw):
        from supplycore.api.users import save_scope

        frappe.set_user("Administrator")
        data = {"all_warehouses": 0, "all_departments": 1, "warehouses": [], "departments": []}
        data.update(kw)
        res = save_scope(user, data)
        frappe.clear_cache(user=user)
        return res

    def _ups(self, user, dt):
        return set(frappe.get_all("User Permission", filters={"user": user, "allow": dt}, pluck="for_value"))

    # -- đồng bộ --
    def test_sync_creates_and_removes_user_permissions(self):
        self._scope(STOREKEEPER, warehouses=["Kho Khoa Dược"])
        self.assertEqual(self._ups(STOREKEEPER, "SC Warehouse"), {"Kho Khoa Dược"})
        self._scope(STOREKEEPER, all_warehouses=1)
        self.assertEqual(self._ups(STOREKEEPER, "SC Warehouse"), set())

    def test_br02_department_warehouses_join_scope(self):
        self._scope(WARD, all_departments=0, departments=["Khoa Nhi"])
        self.assertIn("Kho Khoa Nhi", self._ups(WARD, "SC Warehouse"))
        self.assertEqual(self._ups(WARD, "SC Department"), {"Khoa Nhi"})

    def test_storekeeper_requires_warehouse(self):
        from supplycore.api.users import save_scope

        with self.assertRaises(frappe.ValidationError):
            save_scope(STOREKEEPER, {"all_warehouses": 0, "all_departments": 1, "warehouses": []})

    def test_br05_executive_defaults_all(self):
        if not frappe.db.exists("User", EXECUTIVE):
            self.skipTest("Thiếu user executive")
        frappe.delete_doc_if_exists(sc_scope.SCOPE_DT, EXECUTIVE, force=True)
        doc = frappe.get_doc({"doctype": sc_scope.SCOPE_DT, "user": EXECUTIVE}).insert()
        self.assertTrue(doc.all_warehouses and doc.all_departments)

    # -- AC01: chỉ thấy số liệu kho được giao --
    def test_ac01_storekeeper_sees_only_own_warehouse(self):
        from supplycore.api import frontend as fe
        from supplycore.api import kpi

        self._scope(STOREKEEPER, warehouses=["Kho Khoa Dược"])
        frappe.set_user(STOREKEEPER)
        rows = fe.list_docs("SC Stock Ledger Entry", fields=["name", "warehouse"], limit=500)
        self.assertTrue(rows)
        self.assertEqual({r.warehouse for r in rows}, {"Kho Khoa Dược"})
        self.assertEqual({r.warehouse for r in fe.stock_balance()} - {"Kho Khoa Dược"}, set())
        self.assertEqual([r.name for r in fe.warehouse_summary()], ["Kho Khoa Dược"])
        mine = kpi.get_executive_dashboard(force_refresh=1)["kpis"]["stock_value"]
        frappe.set_user("Administrator")
        total = kpi.get_executive_dashboard(force_refresh=1)["kpis"]["stock_value"]
        expected = frappe.db.sql("""select coalesce(sum(qty_change*valuation_rate),0) from `tabSC Stock Ledger Entry`
                                    where is_cancelled=0 and warehouse='Kho Khoa Dược'""")[0][0]
        self.assertAlmostEqual(mine, float(expected), places=0)
        self.assertGreater(total, mine)

    # -- BR04 / AC03: chứng từ hai kho --
    def test_ac03_transfer_visible_to_receiver_but_cannot_issue(self):
        tr = frappe.get_all("SC Transfer Request", filters={"from_warehouse": "Kho Trung chuyển",
                                                           "to_warehouse": "Kho Khoa Dược"}, pluck="name", limit=1)
        if not tr:
            self.skipTest("Không có phiếu chuyển demo")
        self._scope(STOREKEEPER, warehouses=["Kho Khoa Dược"])
        frappe.set_user(STOREKEEPER)
        from supplycore.api import frontend as fe

        names = [r.name for r in fe.list_docs("SC Transfer Request", limit=500)]
        self.assertIn(tr[0], names)  # kho nhận thấy phiếu (OR, không phải AND)
        doc = frappe.get_doc("SC Transfer Request", tr[0])
        self.assertTrue(frappe.has_permission("SC Transfer Request", "read", doc=doc))
        with self.assertRaises(frappe.PermissionError):
            doc.make_stock_entry()  # không phụ trách kho xuất → không được Xuất

    def test_br04_unrelated_transfer_hidden(self):
        self._scope(STOREKEEPER, warehouses=["Kho Khoa Nhi"])
        frappe.set_user(STOREKEEPER)
        from supplycore.api import frontend as fe

        rows = fe.list_docs("SC Stock Entry", fields=["name", "from_warehouse", "to_warehouse"], limit=500)
        for r in rows:
            self.assertIn("Kho Khoa Nhi", (r.from_warehouse, r.to_warehouse))

    # -- E1 --
    def test_e1_storekeeper_without_scope_sees_nothing(self):
        user = frappe.get_doc({"doctype": "User", "email": NEW_TK, "first_name": "TK F02",
                               "send_welcome_email": 0, "roles": [{"role": "SupplyCore Storekeeper"}]}).insert()
        frappe.set_user(user.name)
        from supplycore.api import frontend as fe
        from supplycore.api.access import menu

        self.assertEqual(menu()["scope"]["missing_warehouse"], 1)
        self.assertEqual(fe.list_docs("SC Stock Ledger Entry"), [])
        self.assertEqual(fe.count_docs("SC Stock Entry"), 0)
        self.assertEqual(fe.stock_balance(), [])

    # -- E2 --
    def test_e2_expired_scope_removes_permissions(self):
        self._scope(STOREKEEPER, warehouses=["Kho Khoa Dược"], valid_from=add_days(today(), -10),
                    valid_to=add_days(today(), -1))
        self.assertEqual(self._ups(STOREKEEPER, "SC Warehouse"), set())  # hết hạn → không sinh
        self.assertEqual(sc_scope.allowed_warehouses(STOREKEEPER), [])  # và không thấy kho nào
        frappe.db.set_value(sc_scope.SCOPE_DT, STOREKEEPER, "valid_to", add_days(today(), 5))
        frappe.clear_document_cache(sc_scope.SCOPE_DT, STOREKEEPER)
        sc_scope.daily_sync_scopes()
        self.assertEqual(self._ups(STOREKEEPER, "SC Warehouse"), {"Kho Khoa Dược"})

    # -- BR01 / AC02 --
    def _po_in_review(self, owner):
        # Chọn đơn mua đã ghi sổ có dòng còn nguồn hợp đồng hiệu lực (dữ liệu thử mới có thể không còn nguồn)
        cand = frappe.db.sql("""SELECT po.name, poi.name AS row FROM `tabSC Purchase Order` po
            JOIN `tabSC Purchase Order Item` poi ON poi.parent = po.name AND poi.idx = 1
            JOIN `tabFC Item` fi ON fi.item_code = poi.item AND fi.remaining_qty >= 1
            JOIN `tabFramework Contract` fc ON fc.name = fi.parent AND fc.docstatus = 1 AND fc.status = 'Active'
                 AND fc.supplier = po.supplier
            WHERE po.docstatus = 1 ORDER BY po.creation DESC LIMIT 1""", as_dict=True)
        src = frappe.get_doc("SC Purchase Order", cand[0].name) if cand else frappe.get_last_doc("SC Purchase Order", filters={"docstatus": 1})
        row = src.items[0]
        po = frappe.get_doc({
            "doctype": "SC Purchase Order", "supplier": src.supplier,
            "transaction_date": today(), "schedule_date": add_days(today(), 7),
            "items": [{"item": row.item, "qty": 1, "uom": row.uom, "rate": row.rate}],
        }).insert()
        frappe.db.set_value("SC Purchase Order", po.name, "owner", owner)
        from supplycore.utils import approval

        approval.start(frappe.get_doc("SC Purchase Order", po.name))  # F03: trình duyệt
        return frappe.get_doc("SC Purchase Order", po.name)

    def test_ac02_creator_cannot_self_approve(self):
        po = self._po_in_review(MANAGER)
        frappe.set_user(MANAGER)
        with self.assertRaises(frappe.PermissionError) as cm:
            po.approve_as_manager()
        self.assertIn("Người lập không được tự duyệt", str(cm.exception))

    def test_br01_other_user_can_approve(self):
        po = self._po_in_review(STOREKEEPER)
        frappe.set_user(MANAGER)
        res = po.approve_as_manager()
        self.assertIn(res["stage"], ("Approved", "Executive Review"))

    def test_br01_allowlist_permits_self_approval(self):
        settings = frappe.get_doc("SupplyCore Settings")
        settings.append("self_approval_doctypes", {"document_type": "SC Purchase Order"})
        settings.save()
        po = self._po_in_review(MANAGER)
        frappe.set_user(MANAGER)
        po.approve_as_manager()

    # -- mỗi người xem phạm vi của mình --
    def test_scope_doc_visible_only_to_owner_user(self):
        self._scope(STOREKEEPER, warehouses=["Kho Khoa Dược"])
        self._scope(WARD, all_departments=0, departments=["Khoa Nhi"])
        frappe.set_user(STOREKEEPER)
        visible = frappe.get_list(sc_scope.SCOPE_DT, pluck="name")
        self.assertEqual(visible, [STOREKEEPER])
        self.assertFalse(frappe.has_permission(sc_scope.SCOPE_DT, "read", doc=WARD))
