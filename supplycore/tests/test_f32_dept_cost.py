"""F32 — Chi phí vật tư theo khoa. bench --site <site> run-tests --module supplycore.tests.test_f32_dept_cost"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate

from supplycore.utils import dept_cost as dc

D1, D2 = "_T Khoa F32 Nội", "_T Khoa F32 Ngoại"
W1, CAB, W2 = "_T Kho F32 Nội", "_T Tủ F32 Nội", "_T Kho F32 Ngoại"


def _sle(item, wh, qty, rate, vt="SC Purchase Receipt", vn="_T-F32"):
    from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
    SCStockLedgerEntry.post(item=item, warehouse=wh, qty_change=qty, valuation_rate=rate, voucher_type=vt, voucher_no=vn,
                            voucher_detail_no=frappe.generate_hash(length=8))


class TestF32DeptCost(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.flags.sc_allow_loose_issue = True  # UX-V31-Q13: test dựng sổ kho trực tiếp, không về luật bắt buộc lô
        self.addCleanup(lambda: frappe.flags.pop("sc_allow_loose_issue", None))
        self.item = frappe.db.get_value("SC Item", {"has_batch_no": 0, "disabled": 0}, "name") or frappe.db.get_value("SC Item", {}, "name")
        self.store = frappe.db.get_value("SC Warehouse", {"disabled": 0, "warehouse_type": "Sub", "sc_warehouse_role": "Bình thường"}, "name")
        parent = frappe.db.get_value("SC Warehouse", self.store, "parent_warehouse")
        for d in (D1, D2):
            if not frappe.db.exists("SC Department", d):
                frappe.get_doc({"doctype": "SC Department", "department_name": d, "department_code": d[-5:].upper()}).insert()
        for w, d, cab in ((W1, D1, 0), (CAB, D1, 1), (W2, D2, 0)):
            if not frappe.db.exists("SC Warehouse", w):
                frappe.get_doc({"doctype": "SC Warehouse", "warehouse_name": w, "warehouse_type": "Department", "parent_warehouse": parent,
                                "department": d}).insert()
        frappe.db.set_value("SC Warehouse", CAB, {"sc_is_ward_cabinet": 1, "sc_supplying_store": self.store,
                                                  "sc_cabinet_deduct_mode": "Theo tiêu hao HIS"})
        self.m = nowdate()[:7]

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _val(self, dept):
        return sum(r["value"] for r in dc.r05(self.m, department=dept)["rows"])

    def test_ac01_issue_vs_cabinet_consumption(self):
        _sle(self.item, W1, 10, 1000)                    # cấp cho kho khoa thường → chi phí 10.000
        _sle(self.item, CAB, 20, 1000)                   # cấp vào tủ trực (ghi khi tiêu hao) → chưa tính
        _sle(self.item, CAB, -4, 1000, vt="SC Patient Dispensing")  # dùng cho người bệnh → 4.000
        _sle(self.item, W1, -3, 1000, vt="SC Patient Dispensing")   # kho thường: đã tính khi cấp, không tính lại
        self.assertAlmostEqual(self._val(D1), 14000)
        top = dc.r06(D1, self.m)
        self.assertEqual(top[0]["item"], self.item)

    def test_br02_return_reduces(self):
        _sle(self.item, W1, 10, 1000)
        se = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Transfer", "posting_date": nowdate(),
                             "from_warehouse": W1, "to_warehouse": self.store, "purpose": "Trả kho",
                             "items": [{"item": self.item, "qty": 4, "uom": frappe.db.get_value("SC Item", self.item, "uom")}]})
        se.insert()
        se.submit()
        self.assertAlmostEqual(self._val(D1), 6000, delta=1)

    def test_ac02_scope(self):
        _sle(self.item, W1, 1, 1000)
        _sle(self.item, W2, 1, 1000)
        from unittest.mock import patch
        with patch("supplycore.utils.scope.allowed_departments", return_value=[D1]):
            res = dc.r05(self.m)
            self.assertEqual({r["department"] for r in res["rows"]}, {D1})
            with self.assertRaises(frappe.PermissionError):
                dc.r05(self.m, department=D2)

    def test_br03_budget_alert(self):
        frappe.db.set_value("SC Department", D1, {"monthly_dispensing_quota": 10000, "head_user": "Administrator"})
        _sle(self.item, W1, 9, 1000)
        dc.daily_budget_check()
        a = frappe.get_all("SC Alert", filters={"alert_type": "dept_budget", "reference_name": D1}, pluck="severity")
        self.assertEqual(set(a), {"Warning"})
        _sle(self.item, W1, 2, 1000)
        dc.daily_budget_check()
        dc.daily_budget_check()  # không lặp
        a = frappe.get_all("SC Alert", filters={"alert_type": "dept_budget", "reference_name": D1}, fields=["severity", "assigned_to", "sc_recipients"])
        self.assertEqual(sum(1 for x in a if x.severity == "Critical" and "Administrator" in (x.sc_recipients or "")), 1)

    def test_r07_without_his(self):
        frappe.db.sql("DELETE FROM `tabSC Consumption Record`")  # rollback ở tearDown
        self.assertFalse(dc.r07(self.m)["available"])

    def test_r07_with_his(self):
        """F31 cấp dữ liệu BHYT theo khoa cho R-07."""
        frappe.db.sql("DELETE FROM `tabSC Consumption Record`")
        frappe.get_doc({"doctype": "SC Integration Source", "source_code": "_T-R07", "source_name": "t", "enabled": 0}).insert()
        frappe.db.sql("""INSERT INTO `tabSC Consumption Record` (name, his_source, his_record_id, encounter_id, consumed_on, qty, department,
            bhyt_amount, status, docstatus) VALUES ('_T-R07-1', '_T-R07', 'x', 'LK', %s, 1, %s, 123000, 'Đã trừ kho', 1)""",
                      (self.m + "-05 08:00:00", D1))
        r = dc.r07(self.m)
        self.assertTrue(r["available"])
        self.assertEqual(next(x["bhyt"] for x in r["rows"] if x["department"] == D1), 123000)
