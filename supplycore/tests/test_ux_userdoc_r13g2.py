"""Lượt test 13 — nhóm G2 (kho, kiểm kê, mẫu in, phát hiện bất thường): R13-G2-01..05 (phần không thuộc peek.py).
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_r13g2"""

from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import today

from supplycore.utils import print_template as ptl
from supplycore.utils import stock_count as sc

SLE = "SC Stock Ledger Entry"


def _user(email, roles):
    if not frappe.db.exists("User", email):
        u = frappe.get_doc({"doctype": "User", "email": email, "first_name": "R13G2", "send_welcome_email": 0,
                            "user_type": "System User", "roles": [{"role": r} for r in roles]})
        u.flags.ignore_permissions = True
        u.insert()
    return email


def _blind(wh):
    real = sc.sees_book_during_blind
    return mock.patch.object(sc, "blind_warehouses_for", side_effect=lambda user=None: [] if real(user) else [wh])


def _cfg(doctype, based_on):
    from supplycore.api import print_template as api
    return ptl.cfg_from(frappe._dict(api.new_config(doctype, based_on=based_on)["doc"]))


def _txt(cells):
    return [str(c) for c in cells]


class TestUserDocR13G2(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.local.sc_print_jenv = None

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ------------------------------------------------------------------
    # R13-G2-01: tầng quyền — người đếm không đọc số dư kho đang đếm mù qua API chung
    # ------------------------------------------------------------------
    def _sle(self):
        r = frappe.db.sql(f"""SELECT name, warehouse FROM `tab{SLE}` WHERE is_cancelled = 0 AND IFNULL(warehouse, '') != ''
            ORDER BY creation DESC LIMIT 1""")
        if not r:
            self.skipTest("chưa có sổ kho")
        return r[0]

    def test_01a_sle_client_get_blocked_for_counter(self):
        from frappe import client
        name, wh = self._sle()
        counter = _user("r13g2.counter@sc.local", ["SupplyCore Storekeeper"])
        with mock.patch.object(sc, "blind_warehouses_for", return_value=[]):
            frappe.set_user(counter)
            self.assertTrue(frappe.has_permission(SLE, "read", doc=name))  # không đếm mù → đọc được
        with _blind(wh):
            frappe.set_user(counter)
            self.assertFalse(frappe.has_permission(SLE, "read", doc=name))
            with self.assertRaises(frappe.PermissionError):
                client.get(SLE, name)
            # get_list / get_value đi qua permission_query_conditions — không trả dòng của kho đang đếm
            self.assertNotIn(name, frappe.get_list(SLE, filters={"warehouse": wh}, pluck="name", limit_page_length=0))
            v = client.get_value(SLE, ["balance_qty"], {"name": name})
            self.assertFalse(v)
            frappe.clear_messages()
            # Quản lý vẫn đọc được
            frappe.set_user("Administrator")
            self.assertTrue(frappe.has_permission(SLE, "read", doc=name))
            self.assertIn("balance_qty", client.get(SLE, name))

    def test_01b_frontend_get_doc_blocked_and_bin_masked(self):
        from supplycore.api import frontend
        name, wh = self._sle()
        counter = _user("r13g2.counter@sc.local", ["SupplyCore Storekeeper"])
        with _blind(wh):
            frappe.set_user(counter)
            with self.assertRaises(frappe.PermissionError) as e:
                frontend.get_doc(SLE, name)
            self.assertIn("đếm mù", str(e.exception))
        b = frappe.db.get_value("Bin Location", {"warehouse": ["is", "set"]}, ["name", "warehouse"])
        if b:
            with _blind(b[1]):
                frappe.set_user("Administrator")
                d = frontend.get_doc("Bin Location", b[0])
                self.assertIn("current_qty", d)
                frappe.set_user(counter)
                try:
                    d = frontend.get_doc("Bin Location", b[0])
                except frappe.PermissionError:
                    d = {}
                self.assertIsNone(d.get("current_qty"))

    def test_01c_has_permission_rules(self):
        doc = frappe._dict(doctype=SLE, warehouse="KHO-R13G2", is_new=lambda: False, get=lambda k: "KHO-R13G2")
        with _blind("KHO-R13G2"):
            frappe.set_user(_user("r13g2.counter@sc.local", ["SupplyCore Storekeeper"]))
            self.assertFalse(sc.blind_wh_has_permission(doc, "read"))
            self.assertTrue(sc.blind_wh_has_permission(doc, "create"))
            self.assertIn("NOT IN", sc.blind_wh_query(doctype="Batch Expiry Alert"))
        self.assertTrue(sc.blind_wh_has_permission(doc, "read"))  # không có đợt mù

    # ------------------------------------------------------------------
    # R13-G2-02: dòng Tổng cộng không cộng đơn giá, có cộng SL
    # ------------------------------------------------------------------
    def test_02_pf02_totals_qty_not_rate(self):
        self.assertFalse(ptl._summable("valuation_rate", frappe._dict(fieldtype="Currency")))
        self.assertFalse(ptl._summable("unit_price", frappe._dict(fieldtype="Currency")))
        self.assertTrue(ptl._summable("qty", frappe._dict(fieldtype="Float")))
        self.assertTrue(ptl._summable("amount", frappe._dict(fieldtype="Currency")))
        cfg = _cfg("SC Stock Entry", "PF-02 Phiếu xuất kho")
        cfg["show_totals"] = 1
        se = frappe.get_doc({"doctype": "SC Stock Entry", "name": "R13G2-SE", "entry_type": "Material Issue",
                             "posting_date": today(), "items": [
                                 {"item": "R13G2-A", "item_name": "A", "qty": 13, "valuation_rate": 8000, "amount": 104000},
                                 {"item": "R13G2-B", "item_name": "B", "qty": 10, "valuation_rate": 5000, "amount": 50000}]})
        t = ptl.sc_cfg_table(se, cfg)
        self.assertTrue(t.has_total)
        fns = [c["fieldname"] for c in cfg["columns"] if not c.get("hidden")]
        tot = dict(zip(fns, t.totals))
        self.assertIsNone(tot.get("valuation_rate"))
        self.assertEqual(str(tot.get("amount")), "154.000")
        self.assertEqual(str(tot.get("qty")), "23")

    # ------------------------------------------------------------------
    # R13-G2-03: Biên bản kiểm kê tự cấu hình — Thực tế = SL chốt
    # ------------------------------------------------------------------
    def test_03_pf08_actual_is_final_qty(self):
        cfg = _cfg("SC Inventory Count Sheet", "PF-08 Biên bản kiểm kê")
        fns = [c["fieldname"] for c in cfg["columns"]]
        self.assertIn("final_qty", fns)
        self.assertNotIn("actual_qty", fns)
        self.assertIn("variance_value", fns)
        ics = frappe.get_doc({"doctype": "SC Inventory Count Sheet", "name": "R13G2-ICS", "items": [
            {"item": "R13G2-A", "item_name": "A", "system_qty": 10, "actual_qty": 7, "recount_actual_qty": 10,
             "final_qty": 10, "difference": 0},
            {"item": "R13G2-B", "item_name": "B", "system_qty": 5, "actual_qty": 4, "difference": -1}]})
        t = ptl.sc_cfg_table(ics, cfg)
        i_fin, i_sys, i_diff = fns.index("final_qty"), fns.index("system_qty"), fns.index("difference")
        r1, r2 = _txt(t.rows[0]), _txt(t.rows[1])
        self.assertEqual((r1[i_sys], r1[i_fin], r1[i_diff]), ("10", "10", "0"))
        self.assertEqual(r2[i_fin], "4")  # chưa chốt → số đếm (như PF-08)

    # ------------------------------------------------------------------
    # R13-G2-04: diễn giải thẻ kho không còn mã nội bộ UC-13
    # ------------------------------------------------------------------
    def test_04_quick_picking_label(self):
        from supplycore.utils.stock_reports import _describe
        self.assertEqual(_describe(frappe._dict(purpose="Quick Picking (UC-13)", remarks="")), "Lấy hàng nhanh")
        self.assertEqual(_describe(frappe._dict(purpose="Quick Putaway (UC-13)", remarks="")), "Xếp kệ nhanh")
        src = open(frappe.get_app_path("supplycore", "m4_wms", "api", "quick_stock.py"), encoding="utf-8").read()
        self.assertNotIn('"Quick Picking (UC-13)"', src)

    # ------------------------------------------------------------------
    # R13-G2-05: ngưỡng "Lặp lại theo người dùng" cấu hình được, theo mức bình thường
    # ------------------------------------------------------------------
    def test_05_repeated_user_threshold(self):
        from supplycore.m10_traceability.api import investigation as inv
        u = "r13g2.nohistory@sc.local"
        self.assertEqual(inv.repeated_user_limit(u, frappe.utils.getdate(), 1), 20)

        def rows(n):
            return [{"qty_change": -1, "creator": u, "voucher_type": "SC Stock Entry", "voucher_no": f"R13G2-SE-{i}",
                     "posting_date": today(), "is_cancelled": 0, "remarks": "x"} for i in range(n)]

        def run(n):
            with mock.patch.object(inv, "get_audit_trail", return_value=rows(n)), \
                    mock.patch.object(inv, "_detect_balance_mismatch", return_value=[]), \
                    mock.patch.object(inv, "_detect_stock_rules", return_value=[]):
                return [f for f in inv.detect_anomalies(start_date=today(), end_date=today())
                        if f.get("finding_type") == "Repeated User Pattern"]
        self.assertFalse(run(12))  # thủ kho 12 phiếu / ngày: không báo oan
        self.assertTrue(run(25))
        with mock.patch.object(inv, "repeated_user_limit", return_value=30):
            self.assertFalse(run(25))
        meta = frappe.get_meta("SupplyCore Settings")
        self.assertTrue(meta.get_field("anomaly_repeat_min_vouchers"))
        self.assertTrue(meta.get_field("anomaly_repeat_factor"))
