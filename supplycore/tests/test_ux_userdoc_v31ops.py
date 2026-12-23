"""BA 22/12/2026 (sau V3.1) — nhóm kho/mua: Q3–Q8, Q13, D9-06, D4-15. Mọi test rollback.

bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_v31ops
"""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, today

from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE


def _user(email, roles):
    if not frappe.db.exists("User", email):
        frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0,
                        "user_type": "System User", "roles": [{"role": r} for r in roles]}).insert(ignore_permissions=True)
    return email


def _batch_item():
    return frappe.db.get_value("SC Item", {"has_batch_no": 1, "disabled": 0}, "name")


def _wh():
    return frappe.get_all("SC Warehouse", filters={"is_group": 0, "sc_is_usable": 1}, pluck="name", limit=1)[0]


def _new_batch(item, code):
    b = frappe.get_doc({"doctype": "SC Batch", "batch_id": code, "item": item,
                        "expiry_date": frappe.utils.add_days(today(), 700),
                        "manufacturing_date": frappe.utils.add_days(today(), -30)})
    b.flags.ignore_permissions = True
    b.insert()
    return b.name


class _Base(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.flags.ignore_period_lock = True

    def tearDown(self):
        frappe.flags.ignore_period_lock = False
        frappe.set_user("Administrator")
        frappe.db.rollback()


class TestQ3OutOfGroup(_Base):
    def _fc(self, reason=None):
        fc = frappe.new_doc("Framework Contract")
        fc.supplier, fc.supplier_name, fc.out_of_group_reason = "_T SUP", "_T NCC", reason
        fc.append("items", {"item_code": "_T-ITEM"})
        return fc

    def test_block_without_reason_and_warn_approver(self):
        with patch("supplycore.utils.supplier_onboarding.out_of_group_items", lambda s, codes: ["_T-ITEM (Thuốc)"]):
            with self.assertRaises(frappe.ValidationError):
                self._fc()._check_out_of_group()
            fc = self._fc("NCC độc quyền phân phối mã này")
            fc._check_out_of_group()  # có lý do → không chặn
            w = fc.approval_warnings()
            self.assertTrue(w and "_T-ITEM" in w[0] and "độc quyền" in w[0])

    def test_in_group_no_warning(self):
        with patch("supplycore.utils.supplier_onboarding.out_of_group_items", lambda s, codes: []):
            self._fc()._check_out_of_group()
            self.assertEqual(self._fc().approval_warnings(), [])

    def test_out_of_group_items_real_groups(self):
        from supplycore.utils.supplier_onboarding import out_of_group_items
        row = frappe.db.get_value("SC Supplier Item Group", {"parenttype": "SC Supplier"}, ["parent", "item_group"], as_dict=True)
        if not row:
            self.skipTest("chưa có NCC khai nhóm hàng")
        inside = frappe.db.get_value("SC Item", {"item_group": row.item_group}, "name")
        if inside:
            self.assertEqual(out_of_group_items(row.parent, [inside]), [])
        self.assertEqual(out_of_group_items(None, [inside]), [])


class TestQ4PartialIssue(_Base):
    @staticmethod
    def _fefo_first_row(min_qty=4):
        """R9-G5: (item, kho, lô) mà lô là lô FEFO đầu tiên dùng được tại kho (không còn lô hạn sớm hơn — kể cả lô
        KCS 'Conditional', UX-R9-G2-01) và đủ tồn — phiếu xuất không bị chặn FEFO, không phụ thuộc lô tester nhập."""
        from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import batch_usable
        from supplycore.utils.batch_status import usable_qc_sql
        rows = frappe.db.sql(f"""
            SELECT sle.item, sle.warehouse, sle.batch, b.expiry_date, SUM(sle.qty_change) AS q
            FROM `tabSC Stock Ledger Entry` sle
            JOIN `tabSC Batch` b ON b.name = sle.batch
            JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
            WHERE sle.is_cancelled = 0 AND COALESCE(b.blocked, 0) = 0 AND b.disabled = 0 AND {usable_qc_sql("b")}
              AND b.expiry_date >= CURDATE() AND COALESCE(w.sc_is_usable, 1) = 1 AND w.is_group = 0
            GROUP BY sle.item, sle.warehouse, sle.batch, b.expiry_date
            HAVING q > 0
            ORDER BY sle.item, sle.warehouse, b.expiry_date ASC""", as_dict=True)
        seen = set()
        for r in rows:
            key = (r.item, r.warehouse)
            if key in seen or not batch_usable(r.batch, r.warehouse):
                continue
            seen.add(key)  # lô dùng được có hạn sớm nhất của (mã, kho)
            if frappe.utils.getdate(r.expiry_date) > frappe.utils.getdate(frappe.utils.add_days(today(), 30)) and SLE.get_available_qty(r.item, r.warehouse, r.batch) >= min_qty:
                return r
        return None

    def _setup(self):
        r = self._fefo_first_row(4)
        if not r:
            self.skipTest("không có lô đủ tồn")
        dept = frappe.get_all("SC Department", pluck="name", limit=1)[0]
        dr = frappe.get_doc({"doctype": "SC Dispensing Request", "department": dept, "from_warehouse": r.warehouse,
                             "purpose": "Routine", "request_date": today(),
                             "items": [{"item": r.item, "uom": frappe.db.get_value("SC Item", r.item, "uom"),
                                        "requested_qty": 4, "approved_qty": 4, "batch": r.batch}]})
        dr.flags.ignore_permissions = True
        dr.insert()
        dr.submit()
        return dr

    def _se(self, dr, qty):
        se = frappe.get_doc("SC Stock Entry", dr.make_stock_entry()["stock_entry"])
        se.items[0].qty = qty
        for r in se.items[1:]:
            se.remove(r)
        se.save()
        return se

    def test_multi_issue_until_full(self):
        dr = self._setup()
        se1 = self._se(dr, 1)
        # phiếu nháp đang mở → bấm lại chỉ trả phiếu đó (chống tạo trùng)
        self.assertEqual(dr.make_stock_entry()["stock_entry"], se1.name)
        se1.submit()
        self.assertEqual(frappe.db.get_value("SC Dispensing Request", dr.name, "status"), "Partially Issued")
        dr.reload()
        se2 = frappe.get_doc("SC Stock Entry", dr.make_stock_entry()["stock_entry"])
        self.assertNotEqual(se2.name, se1.name)
        self.assertAlmostEqual(sum(flt(r.qty) for r in se2.items), 3)  # phần còn lại
        se2.items[0].qty = 4
        with self.assertRaises(frappe.ValidationError):  # vượt phần còn lại
            se2.save()
        se2.reload()
        se2.submit()
        self.assertEqual(frappe.db.get_value("SC Dispensing Request", dr.name, "status"), "Issued")
        self.assertAlmostEqual(flt(frappe.db.get_value("SC DR Item", {"parent": dr.name}, "issued_qty")), 4)
        dr.reload()
        with self.assertRaises(frappe.ValidationError):
            dr.make_stock_entry()
        se2.cancel()  # hủy phiếu sau → về cấp một phần
        self.assertEqual(frappe.db.get_value("SC Dispensing Request", dr.name, "status"), "Partially Issued")


class TestQ5StockCountSeparation(_Base):
    def test_storekeeper_can_create_not_submit(self):
        u = _user("_t_v31_tk@example.com", ["SupplyCore Storekeeper"])
        self.assertTrue(frappe.has_permission("SC Stock Reconciliation", "create", user=u))
        self.assertFalse(frappe.has_permission("SC Stock Reconciliation", "submit", user=u))

    def test_preparer_cannot_self_approve(self):
        u = _user("_t_v31_ql@example.com", ["SupplyCore Manager"])
        sr = frappe.new_doc("SC Stock Reconciliation")
        sr.owner = u
        frappe.set_user(u)
        with self.assertRaises(frappe.ValidationError) as e:
            sr.before_submit()
        self.assertIn("không tự ghi sổ", str(e.exception))


class TestQ6ProcurementPlanRule(_Base):
    def test_rule_steps(self):
        from supplycore.utils import approval as eng
        rule = frappe.get_doc("SC Approval Rule", "Kế hoạch mua sắm")
        doc = frappe._dict(budget=1_000_000_000, total_estimated_cost=100_000_000)
        self.assertEqual([s["role"] for s in eng.applicable_steps(rule, 100_000_000, doc)], ["SupplyCore Manager"])
        doc.total_estimated_cost = 600_000_000
        self.assertEqual(len(eng.applicable_steps(rule, 600_000_000, doc)), 2)
        over = frappe._dict(budget=50_000_000, total_estimated_cost=100_000_000)  # vượt ngân sách → thêm GĐ
        self.assertEqual([s["role"] for s in eng.applicable_steps(rule, 100_000_000, over)][-1], "SupplyCore Executive")

    def test_storekeeper_no_submit(self):
        u = _user("_t_v31_tk2@example.com", ["SupplyCore Storekeeper"])
        self.assertFalse(frappe.has_permission("Procurement Plan", "submit", user=u))
        self.assertTrue(frappe.has_permission("Procurement Plan", "create", user=u))


class TestQ7LeadTime(_Base):
    def test_zero_lead_time_blocked_on_new(self):
        src = frappe.db.get_value("SC Item", {"disabled": 0}, "name")
        it = frappe.copy_doc(frappe.get_doc("SC Item", src))
        it.item_code = it.name = "_T-V31-LT0"
        it.lead_time_days = 0
        with self.assertRaises(frappe.ValidationError):
            it.insert(ignore_permissions=True)


class TestQ8TerminationMinutes(_Base):
    def test_terminate_requires_minutes(self):
        fc = frappe.new_doc("Framework Contract")
        fc.docstatus, fc.status = 1, "Active"
        with self.assertRaises(frappe.ValidationError) as e:
            fc.terminate_contract("NCC vi phạm")
        self.assertIn("biên bản thanh lý", str(e.exception))

    def test_amendment_liquidation_requires_attachment(self):
        from supplycore.utils.contract_amendment import _require_liquidation_minutes
        with self.assertRaises(frappe.ValidationError):
            _require_liquidation_minutes(frappe._dict(amendment_type="Thanh lý", attachment=None))
        _require_liquidation_minutes(frappe._dict(amendment_type="Thanh lý", attachment="/private/files/bb.pdf"))
        _require_liquidation_minutes(frappe._dict(amendment_type="Gia hạn", attachment=None))


class TestQ13BatchRequired(_Base):
    def test_loose_issue_blocked_but_cancel_and_count_allowed(self):
        item, wh = _batch_item(), _wh()
        if not item:
            self.skipTest("không có vật tư quản lý lô")
        with patch("supplycore.utils.period_lock.check", lambda *a, **k: None):
            with self.assertRaises(frappe.ValidationError):
                SLE.post(item, wh, -1, "SC Stock Entry", "_T-V31-A")
            SLE.post(item, wh, 2, "SC Stock Entry", "_T-V31-B", voucher_detail_no="_T1")  # nhập/đối ứng dương không chặn
            SLE.post(item, wh, -2, "SC Stock Entry", "_T-V31-B", voucher_detail_no="_T1-CANCEL")
            SLE.post(item, wh, 0.5, "SC Stock Reconciliation", "_T-V31-C")
            SLE.post(item, wh, -0.5, "SC Stock Reconciliation", "_T-V31-C")  # kiểm kê ghi giảm tồn cũ không lô

    def test_assign_batch_tool(self):
        from supplycore.utils import loose_stock as ls
        item, wh = _batch_item(), _wh()
        if not item:
            self.skipTest("không có vật tư quản lý lô")
        before = ls.loose_qty(item, wh)
        with patch("supplycore.utils.period_lock.check", lambda *a, **k: None):
            SLE.post(item, wh, 5, "SC Stock Entry", "_T-V31-L", voucher_detail_no="_TL")
        batch = _new_batch(item, "_T-V31-LOT-001")
        out = ls.make_assign_batch_adjustment(item, wh, batch, qty=5)
        sr = frappe.get_doc("SC Stock Reconciliation", out["stock_reconciliation"])
        self.assertEqual(sr.docstatus, 0)
        rows = {(r.batch or ""): flt(r.difference) for r in sr.items}
        self.assertAlmostEqual(rows[""], -5)
        self.assertAlmostEqual(rows[batch], 5)
        self.assertAlmostEqual(flt(sr.total_difference_value), 0, places=0)
        with self.assertRaises(frappe.ValidationError):
            ls.make_assign_batch_adjustment(item, wh, batch, qty=before + 6)
        frappe.set_user(_user("_t_v31_tk3@example.com", ["SupplyCore Storekeeper"]))
        with self.assertRaises(frappe.PermissionError):
            ls.make_assign_batch_adjustment(item, wh, batch, qty=1)


class TestD906ApprovedButDraft(_Base):
    def test_list_and_permission(self):
        from supplycore.api.approval import approved_but_draft
        from supplycore.tests.test_ux_v20 import _dr
        dr = _dr(qty=1, approved=1)
        dr.flags.ignore_permissions = True
        dr.insert()
        frappe.db.set_value("SC Dispensing Request", dr.name, "approval_status", "Đã duyệt")
        names = [(r["doctype"], r["name"]) for r in approved_but_draft()["rows"]]
        self.assertIn(("SC Dispensing Request", dr.name), names)
        frappe.set_user(_user("_t_v31_tk4@example.com", ["SupplyCore Storekeeper"]))
        with self.assertRaises(frappe.PermissionError):
            approved_but_draft()


class TestD415AuditorClose(_Base):
    def test_auditor_can_close_not_self(self):
        u = _user("_t_v31_ksnb@example.com", ["SupplyCore Auditor"])
        self.assertTrue(frappe.has_permission("SC Investigation Report", "submit", user=u))
        ir = frappe.new_doc("SC Investigation Report")
        ir.conclusion, ir.recommendation, ir.owner = "Kết luận", "Khuyến nghị", "Administrator"
        frappe.set_user(u)
        ir.before_submit()  # KSNB khác người lập → được kết thúc
        ir.owner = u
        with self.assertRaises(frappe.ValidationError):
            ir.before_submit()
