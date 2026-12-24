"""UX vòng 22–23. bench --site <site> run-tests --module supplycore.tests.test_ux_v22"""

import frappe
from frappe.utils import flt
from frappe.tests.utils import FrappeTestCase

from supplycore.api import frontend
from supplycore.tests.test_ux_v20 import _mr_item
from supplycore.utils import approval as eng

ROLES = ["SupplyCore Accountant", "SupplyCore Auditor", "SupplyCore Chemical Safety", "SupplyCore Chief Accountant",
         "SupplyCore Council Member", "SupplyCore Executive", "SupplyCore Item Master", "SupplyCore Manager",
         "SupplyCore Purchaser", "SupplyCore Storekeeper", "SupplyCore Tender Officer", "SupplyCore User",
         "SupplyCore Ward Staff", "QC Officer", "Warehouse Officer", "Pharmacy Officer", "BHYT Officer", "Department Requester"]
CORE = {"DocType", "Role", "User"}  # danh mục của Frappe core — không cấp từ app


def _std_can(role, dt, ptype):
    return any(p.get(ptype) or (ptype == "read" and p.get("select"))
               for p in frappe.get_all("DocPerm", filters={"parent": dt, "permlevel": 0, "role": ["in", [role, "All", "Desk User"]]},
                                       fields=["read", "select", "create", "write"]))


class TestUxV22(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v23_01_roles_read_required_link_targets(self):
        """Vai trò được tạo / sửa một chứng từ thì đọc được mọi danh mục mà ô liên kết bắt buộc trỏ tới (quyền chuẩn của app)."""
        mods = frappe.get_all("Module Def", filters={"app_name": "supplycore"}, pluck="name")
        dts = frappe.get_all("DocType", filters={"module": ["in", mods], "istable": 0}, pluck="name") + ["Framework Contract"]
        missing = []
        for dt in set(dts):
            meta = frappe.get_meta(dt)
            links = {f.options for f in meta.fields if f.fieldtype == "Link" and f.reqd}
            for f in meta.fields:
                if f.fieldtype == "Table" and f.options:
                    links |= {c.options for c in frappe.get_meta(f.options).fields if c.fieldtype == "Link" and c.reqd}
            links -= CORE
            for r in ROLES:
                if not (_std_can(r, dt, "create") or _std_can(r, dt, "write")):
                    continue
                missing += [f"{r} → {t} ({dt})" for t in links if t and not _std_can(r, t, "read")]
        self.assertFalse(missing, "\n".join(sorted(missing)[:40]))

    def test_v22_02_fc_search_excludes_terminated_and_filters_item(self):
        rows = frontend.search_framework_contract("", 50)
        st = {r.name: frappe.db.get_value("Framework Contract", r.name, ["status", "docstatus"]) for r in rows}
        self.assertFalse([n for n, (s, d) in st.items() if d == 2 or s == "Terminated"])
        fc = frappe.get_all("Framework Contract", filters={"docstatus": 1, "status": "Active"}, pluck="name", limit=1)
        if fc:
            item = frappe.get_all("FC Item", filters={"parent": fc[0]}, pluck="item_code", limit=1)[0]
            got = frontend.search_framework_contract("", 50, [["item", "in", [item]]])
            self.assertIn(fc[0], [r.name for r in got])
            for r in got:
                # F39: hợp đồng chứa mã là mã gốc của một dòng HOẶC mã cỡ của một dòng (FC Item Size cùng row_key)
                hit = frappe.db.exists("FC Item", {"parent": r.name, "item_code": item}) or frappe.db.sql(
                    """SELECT 1 FROM `tabFC Item Size` sz JOIN `tabFC Item` fi ON fi.parent = sz.parent AND fi.row_key = sz.row_key
                    WHERE sz.parent = %s AND sz.parenttype = 'Framework Contract' AND IFNULL(sz.row_key, '') != ''
                      AND sz.item_code = %s LIMIT 1""", (r.name, item))
                self.assertTrue(hit, f"{r.name} không chứa {item}")

    def test_v23_04_mr_withdraw_after_submit_creates_amendment(self):
        mr = frappe.get_doc({"doctype": "SC Material Request", "request_type": "Purchase",
                             "transaction_date": frappe.utils.today(), "schedule_date": frappe.utils.add_days(frappe.utils.today(), 5),
                             "items": [{"item": _mr_item()[0], "qty": 5, "estimated_unit_cost": 1000}]}).insert()
        mr.submit()
        mr.reload()
        if mr.approval_status != "Chờ duyệt":
            self.skipTest("Không có quy tắc duyệt khớp cho yêu cầu vật tư thử")
        self.assertTrue(eng.summary(mr)["can_withdraw"])
        new = eng.withdraw(mr)
        self.assertEqual(frappe.db.get_value("SC Material Request", mr.name, "docstatus"), 2)
        d = frappe.get_doc("SC Material Request", new)
        self.assertEqual((d.docstatus, d.amended_from, d.approval_status), (0, mr.name, "Nháp"))

    def test_v23_04_mr_missing_price_message(self):
        mr = frappe.get_doc({"doctype": "SC Material Request", "request_type": "Purchase",
                             "transaction_date": frappe.utils.today(), "schedule_date": frappe.utils.add_days(frappe.utils.today(), 5),
                             "items": [{"item": _mr_item()[0], "qty": 5}]}).insert()
        self.assertRaisesRegex(frappe.ValidationError, "Dòng 1.*Đơn giá ước tính", mr.submit)

    def test_v23_05_amend_cancelled(self):
        mr = frappe.get_doc({"doctype": "SC Material Request", "request_type": "Purchase",
                             "transaction_date": frappe.utils.today(), "schedule_date": frappe.utils.add_days(frappe.utils.today(), 5),
                             "items": [{"item": _mr_item()[0], "qty": 5, "estimated_unit_cost": 1000}]}).insert()
        mr.submit()
        mr.reload()
        mr.flags.in_approval = True
        mr.cancel()
        r = frontend.amend_doc("SC Material Request", mr.name)
        self.assertEqual(frappe.db.get_value("SC Material Request", r["name"], "amended_from"), mr.name)
        self.assertEqual(frontend.amend_doc("SC Material Request", mr.name)["name"], r["name"])  # không lập trùng


class TestUxV23Dispensing(FrappeTestCase):
    """V23-02/03: phiếu xuất từ yêu cầu cấp phát cập nhật Đã cấp; hủy phiếu xuất trả yêu cầu về Đã duyệt."""

    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_issue_and_cancel_sync(self):
        from supplycore.api.fefo import get_suggested_batches
        from supplycore.tests.test_ux_v20 import _dr

        # kho + vật tư có tồn theo lô
        row = frappe.db.sql("""SELECT sle.item, sle.warehouse FROM `tabSC Stock Ledger Entry` sle
            JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
            WHERE sle.is_cancelled = 0 AND sle.batch IS NOT NULL AND w.sc_is_usable = 1
            GROUP BY sle.item, sle.warehouse HAVING SUM(sle.qty_change) >= 5 LIMIT 20""", as_dict=True)
        row = next((r for r in row if get_suggested_batches(r.item, r.warehouse, 2)["fully_satisfied"]), None)
        if not row:
            self.skipTest("Không có tồn theo lô để thử")
        dr = _dr(qty=2)
        dr.from_warehouse = row.warehouse
        dr.items[0].item = row.item
        dr.items[0].uom = frappe.db.get_value("SC Item", row.item, "uom")
        dr.insert()
        dr.flags.ignore_approval = True
        dr.submit()
        se_name = dr.make_stock_entry()["stock_entry"]
        self.assertFalse(frappe.db.get_value("SC Dispensing Request", dr.name, "stock_entry"))
        self.assertEqual(dr.make_stock_entry()["stock_entry"], se_name)  # mở lại phiếu nháp
        se = frappe.get_doc("SC Stock Entry", se_name)
        se.submit()
        d = frappe.get_doc("SC Dispensing Request", dr.name)
        self.assertEqual((d.status, d.stock_entry, d.items[0].issued_qty), ("Issued", se_name, 2))
        self.assertTrue(d.items[0].batch)
        self.assertRaisesRegex(frappe.ValidationError, "Hủy phiếu xuất trước", d.cancel)
        se.reload()
        se.cancel()
        d.reload()
        self.assertEqual((d.status, d.stock_entry, d.items[0].issued_qty), ("Approved", None, 0))


class TestUxV24(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v24_01_rejected_mr_amend_and_resubmit(self):
        mr = frappe.get_doc({"doctype": "SC Material Request", "request_type": "Purchase",
                             "transaction_date": frappe.utils.today(), "schedule_date": frappe.utils.add_days(frappe.utils.today(), 5),
                             "items": [{"item": _mr_item()[0], "qty": 5, "estimated_unit_cost": 1000}]}).insert()
        mr.submit()
        mr.reload()
        if mr.approval_status != "Chờ duyệt":
            self.skipTest("Không có quy tắc duyệt khớp")
        frappe.db.set_value("SC Material Request", mr.name, "owner", "test.ward@sc.local")
        mr.reload()
        eng.reject(mr, "sai số lượng")
        mr.reload()
        self.assertEqual(mr.approval_status, "Từ chối")
        self.assertTrue(eng.summary(mr)["can_withdraw"])
        new = eng.withdraw(mr)
        self.assertEqual(frappe.db.get_value("SC Material Request", new, "amended_from"), mr.name)

    def test_v24_02_approver_sets_approved_qty(self):
        from supplycore.tests.test_ux_v20 import _dr

        dr = _dr(qty=5)
        dr.insert()
        eng.start(dr)
        dr.reload()
        # Administrator là người lập trong test → không phải người duyệt hợp lệ
        self.assertRaises(frappe.PermissionError, dr.set_approved_qty, reason="x", q_1=3)
        frappe.db.set_value("SC Dispensing Request", dr.name, "owner", "test.ward@sc.local")
        dr.reload()
        self.assertRaisesRegex(frappe.ValidationError, "từ 0 đến SL yêu cầu", dr.set_approved_qty, reason="x", q_1=9)
        dr.set_approved_qty(reason="kho thiếu", q_1=3)
        dr.reload()
        self.assertEqual((dr.items[0].approved_qty, dr.items[0].requested_qty, dr.approval_status), (3, 5, "Chờ duyệt"))

    def test_v24_03_user_search(self):
        from supplycore.api import users

        rows = users.list_users("test.", 50, 1)
        self.assertTrue(all("test." in r["name"] for r in rows))
        self.assertIn("SupplyCore Item Master", [r["role"] for r in users.list_roles()])


class TestUxV25(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v25_01_permission_message_names_roles(self):
        from supplycore.api.frontend import _roles_with

        self.assertTrue(_roles_with("SC Stock Entry", "cancel"))
        frappe.set_user("test.auditor@sc.local")
        po = frappe.get_all("SC Purchase Order", filters={"docstatus": 2}, pluck="name", limit=1)
        if not po:
            self.skipTest("Không có đơn đã hủy")
        self.assertRaisesRegex(frappe.PermissionError, "Vai trò được tạo", frontend.amend_doc, "SC Purchase Order", po[0])

    def test_v25_02_select_labels(self):
        s = frontend.form_schema("SC Code Format Rule")
        opts = [o for sec in (s.get("sections") or []) for f in sec.get("fields", []) for o in (f.get("options") or [])
                if isinstance(o, dict)]
        self.assertIn("Mã dùng chung", [o["label"] for o in opts])


class TestUxV26(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v26_01_receipt_rate_follows_po(self):
        row = frappe.db.sql("""SELECT i.parent, i.name, i.item, i.rate, i.uom FROM `tabSC Purchase Order Item` i
            JOIN `tabSC Purchase Order` p ON p.name = i.parent WHERE p.docstatus = 1 AND i.rate > 0 LIMIT 1""", as_dict=True)
        if not row:
            self.skipTest("Không có đơn mua")
        r = row[0]
        pr = frappe.new_doc("SC Purchase Receipt")
        pr.purchase_order = r.parent
        pr.append("items", {"item": r.item, "uom": r.uom, "qty": 1, "rate": flt(r.rate) + 61000, "po_item_ref": r.name})
        pr._lock_po_rates()
        self.assertEqual(flt(pr.items[0].rate), flt(r.rate))

    def test_v26_04_over_receipt_message(self):
        pr = frappe.new_doc("SC Purchase Receipt")
        pr.has_over_receipt = 1
        pr.append("items", {"item": "X", "qty": 6, "po_qty": 5, "over_received_qty": 1})
        self.assertRaisesRegex(frappe.ValidationError, "Xác nhận nhận vượt số lượng đơn", pr.before_submit)

    def test_v26_05_storekeeper_cannot_send_po(self):
        from supplycore.utils import po_dispatch

        po = frappe.get_all("SC Purchase Order", filters={"docstatus": 1, "status": ["in", ["Approved", "Sent to Supplier"]]},
                            pluck="name", limit=1)
        if not po:
            self.skipTest("Không có đơn đã duyệt")
        frappe.set_user("test.storekeeper@sc.local")
        self.assertRaises(frappe.PermissionError, po_dispatch.resend, frappe.get_doc("SC Purchase Order", po[0]))


class TestUxV27(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _approved_request(self):
        """Đề nghị đã duyệt dựng trong test: hóa đơn đã ghi sổ còn nợ, không vướng đề nghị khác."""
        from supplycore.utils.payment_request import blockers, create_request, requested_open

        for pi in frappe.get_all("SC Purchase Invoice", filters={"docstatus": 1, "outstanding_amount": [">", 1000]},
                                 fields=["name", "supplier"], limit=50):
            if requested_open(pi.name) or blockers(pi.name):
                continue
            if frappe.db.sql("""SELECT 1 FROM `tabSC Payment Reference` r JOIN `tabSC Payment Entry` p ON p.name = r.parent
                                WHERE r.purchase_invoice = %s AND p.docstatus = 0 LIMIT 1""", pi.name):
                continue  # dữ liệu tester: hóa đơn đang có phiếu chi nháp / chờ duyệt (UX-R2-G3-11 chặn trình thêm)
            try:
                name = create_request(pi.supplier, [pi.name])
            except frappe.ValidationError:
                frappe.db.rollback()
                continue  # dữ liệu tester: NCC vừa đổi tài khoản ngân hàng chờ xác nhận…
            frappe.db.set_value("SC Payment Request", name, {"docstatus": 1, "status": "Đã duyệt", "approval_status": "Đã duyệt",
                                                             "bank_account_no": "0021000234567"})
            frappe.db.sql("UPDATE `tabSC Payment Request Invoice` SET docstatus = 1 WHERE parent = %s", name)
            return frappe.get_doc("SC Payment Request", name)
        return None

    def test_v27_01_bank_account_locked_and_exempt(self):
        req = self._approved_request()
        if not req:
            self.skipTest("Không có đề nghị đã duyệt")
        from supplycore.utils.payment_request import make_payment_entry
        pe = frappe.get_doc("SC Payment Entry", make_payment_entry(req)[0])
        pe.bank_account = "9999000111222"
        pe.save()
        self.assertEqual(pe.bank_account, req.bank_account_no)
        self.assertEqual(eng.summary(pe)["steps"], [])  # V27-06: không thêm bậc duyệt

    def test_v27_02_cancel_payment_entry_reopens_request(self):
        req = self._approved_request()
        if not req:
            self.skipTest("Không có đề nghị đã duyệt")
        from supplycore.utils.payment_request import make_payment_entry
        pe = frappe.get_doc("SC Payment Entry", make_payment_entry(req)[0])
        eng.start(pe)
        pe.reload()
        if pe.docstatus != 1:
            pe.submit()
        self.assertIn(frappe.db.get_value("SC Payment Request", req.name, "status"), ("Đã chi", "Đã chi một phần"))
        pe.reload()
        pe.cancel()
        self.assertIn(frappe.db.get_value("SC Payment Request", req.name, "status"), ("Đã duyệt", "Đã chi một phần"))

    def test_v27_04_invoice_mismatch_needs_explanation_before_approval(self):
        pi = frappe.new_doc("SC Purchase Invoice")
        pi.three_way_match_status = "Mismatch"
        pi.grand_total = 100
        self.assertRaisesRegex(frappe.ValidationError, "Giải trình chênh lệch", pi.before_approval_start)


class _FakeRequest:
    pass


class TestUxV28(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.local.request = None
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v28_01_reviewer_cannot_edit_or_resubmit_rejected(self):
        from supplycore.tests.test_ux_v20 import _dr

        dr = _dr(qty=3)
        dr.insert()
        frappe.db.set_value("SC Dispensing Request", dr.name, "owner", "test.ward@sc.local")
        dr.reload()
        eng.start(dr)
        dr.reload()
        eng.reject(dr, "sai")
        frappe.set_user("test.manager@sc.local")
        frappe.local.request = _FakeRequest()
        dr = frappe.get_doc("SC Dispensing Request", dr.name)
        self.assertFalse(eng.summary(dr)["can_submit_for_approval"])
        self.assertRaises(frappe.PermissionError, eng.start, dr)
        dr.items[0].requested_qty = 30
        self.assertRaises(frappe.PermissionError, dr.save)

    def test_v28_01_submitter_cannot_approve(self):
        from supplycore.tests.test_ux_v20 import _dr

        dr = _dr(qty=3)
        dr.insert()
        frappe.db.set_value("SC Dispensing Request", dr.name, "owner", "test.ward@sc.local")
        dr.reload()
        frappe.set_user("test.manager@sc.local")
        dr.flags.in_approval = True  # bỏ qua chặn người lập để dựng tình huống người khác bấm trình
        eng.start(dr)
        dr.reload()
        frappe.local.request = _FakeRequest()
        ok, _b, reason = eng.check_can_approve(dr)
        self.assertFalse(ok)
        self.assertIn("đã trình duyệt", reason)

    def test_v28_02_council_pending_rows(self):
        from supplycore.api.approval import _council_rows
        self.assertIsInstance(_council_rows("test.quanly2@sc.local"), list)


class TestTestModeImpersonation(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_disabled_without_site_flag(self):
        from supplycore.api import test_mode

        old = frappe.local.conf.get("sc_test_impersonation")
        frappe.local.conf["sc_test_impersonation"] = 0
        try:
            self.assertFalse(test_mode.status()["enabled"])
            self.assertRaises(frappe.PermissionError, test_mode.start, "test.manager@sc.local")
        finally:
            frappe.local.conf["sc_test_impersonation"] = old

    def test_only_administrator_starts(self):
        from supplycore.api import test_mode

        old = frappe.local.conf.get("sc_test_impersonation")
        frappe.local.conf["sc_test_impersonation"] = 1
        try:
            frappe.set_user("test.manager@sc.local")
            self.assertRaises(frappe.PermissionError, test_mode.start, "test.ward@sc.local")
            self.assertRaises(frappe.ValidationError, test_mode.stop)
        finally:
            frappe.local.conf["sc_test_impersonation"] = old


class TestUxV29(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()

    def test_v29_01_invoice_status_back_to_unpaid(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import update_outstanding

        pi = frappe.get_all("SC Purchase Invoice", filters={"docstatus": 1, "paid_amount": 0, "grand_total": [">", 0],
                                                            "is_debit_note": 0, "is_credit_note": 0},
                            pluck="name", limit=1)
        if not pi:
            self.skipTest("Không có hóa đơn chưa thanh toán")
        frappe.db.set_value("SC Purchase Invoice", pi[0], "status", "Paid")
        update_outstanding(pi[0])
        self.assertIn(frappe.db.get_value("SC Purchase Invoice", pi[0], "status"), ("Approved", "Overdue"))


class TestUxV30(FrappeTestCase):
    def tearDown(self):
        frappe.local.request = None
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v30_02_ward_cannot_see_financial_kpis(self):
        from supplycore.api import kpi

        frappe.set_user("test.ward@sc.local")
        frappe.local.request = _FakeRequest()
        d = kpi.get_executive_dashboard("this_month")
        for k in ("stock_value", "monthly_cost", "ap_outstanding"):
            self.assertNotIn(k, d["kpis"])
        self.assertNotIn("SupplyCore Executive", d["role_options"])
        r = kpi.get_dashboard_for_role("SupplyCore Executive")
        self.assertNotEqual(r["role"], "SupplyCore Executive")
        self.assertEqual(kpi.get_monthly_cost_trend(), [])

    def test_v30_07_global_search_finds_new_doctypes(self):
        from supplycore.api.frontend import GLOBAL_SEARCH_DOCTYPES
        dts = [x[0] for x in GLOBAL_SEARCH_DOCTYPES]
        self.assertIn("SC Receiving Inspection Record", dts)
        self.assertIn("SC Payment Request", dts)


class TestUxV32(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v32_01_cannot_cancel_receipt_generated_stock_entry(self):
        rc = frappe.db.get_value("SC Transfer Receipt", {"docstatus": 1, "stock_entries": ["like", '%"SC-SE-%']},
                                 ["name", "stock_entries"], as_dict=True)
        if not rc:
            self.skipTest("Không có phiếu nhận chuyển kho")
        import json
        se_name = next((x for x in json.loads(rc.stock_entries) if frappe.db.get_value("SC Stock Entry", x, "docstatus") == 1), None)
        if not se_name:
            self.skipTest("Không có phiếu kho còn hiệu lực")
        se = frappe.get_doc("SC Stock Entry", se_name)
        self.assertRaisesRegex(frappe.ValidationError, "không hủy riêng", se.cancel)

    def test_v32_03_uncounted_rows_no_variance_and_block_submit(self):
        wh = frappe.db.sql("""SELECT warehouse FROM `tabSC Stock Ledger Entry` WHERE is_cancelled = 0
            GROUP BY warehouse, item HAVING SUM(qty_change) > 0 LIMIT 1""")[0][0]
        d = frappe.get_doc({"doctype": "SC Inventory Count Sheet", "warehouse": wh, "count_date": frappe.utils.today(),
                            "count_scope": "All Items"}).insert()
        d.auto_load_items()
        d.reload()
        if not d.items:
            self.skipTest("Kho không có tồn")
        d.save()
        self.assertEqual(d.mismatched_items, 0)
        self.assertRaisesRegex(frappe.ValidationError, "chưa đếm", d.submit)


class TestUxV33(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v33_06_cancel_impact_reports_block(self):
        rc = frappe.db.get_value("SC Transfer Receipt", {"docstatus": 1}, "name")
        if not rc:
            self.skipTest("Không có phiếu nhận")
        self.assertTrue(frontend.cancel_impact("SC Transfer Receipt", rc)[0].startswith("⛔"))

    def test_v33_09_owner_can_delete_own_draft(self):
        from supplycore.api.access import menu
        frappe.set_user("test.ward@sc.local")
        self.assertEqual(menu()["doctypes"]["SC Dispensing Request"]["delete_own"], 1)

    def test_v33_04_pf01_uses_inspection(self):
        from supplycore.utils.printing import sc_pr_inspection
        pr = frappe.db.get_value("SC Purchase Receipt", {"docstatus": 1, "inspection_record": ["is", "set"]}, "name")
        if not pr:
            self.skipTest("Không có phiếu nhập đã kiểm nhập")
        res = sc_pr_inspection(frappe.get_doc("SC Purchase Receipt", pr))
        self.assertIsInstance(res, dict)
