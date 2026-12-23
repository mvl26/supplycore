"""Lượt test 10 — nhóm G1 (R10-G1-01..05, RT-G1-09).
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_r10g1

Dữ liệu tự tạo trong giao dịch của test, rollback ở tearDown (không phụ thuộc dữ liệu tester)."""

import inspect
import os
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.tests import test_f39_multi_size as f39
from supplycore.utils import po_source as ps

APP = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
FRONT = os.path.join(APP, "frontend", "src")


def _read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


class TestR10G1PriceSameDay(FrappeTestCase):
    """R10-G1-01: phụ lục đổi giá hiệu lực đúng ngày bắt đầu giá cũ — trong ngày đó đơn mua lấy giá mới."""
    setUp = f39.TestF39MultiSize.setUp
    _item = f39.TestF39MultiSize._item
    _contract = f39.TestF39MultiSize._contract
    _copy = f39.TestF39MultiSize._copy

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_amendment_effective_on_start_day_uses_new_price(self):
        from supplycore.utils.contract_amendment import rate_on
        fc = self._copy("_R10G1-")
        fc.items = [x for x in fc.items if x.item_code == self.base.name]
        fc.contract_date = fc.valid_from = today()
        fc.insert()
        fc.submit()
        row = fc.items[0]
        old = flt(row.unit_price)
        po1 = frappe.get_doc({"doctype": "SC Purchase Order", "supplier": self.sup, "transaction_date": today(),
                              "schedule_date": add_days(today(), 5), "to_warehouse": self.wh,
                              "items": [{"item": self.base.name, "qty": 10, "uom": self.base.uom, "rate": 1, "warehouse": self.wh,
                                         "sc_fc_item": row.name, "sc_source_type": "Hợp đồng"}]})
        po1.insert()
        po1.submit()
        new = old - 100
        d = frappe.get_doc({"doctype": "SC Contract Amendment", "framework_contract": fc.name, "amendment_no": "PL-R10-" + self.h,
                            "amendment_type": "Đổi giá", "reason": "R10-G1-01", "effective_date": today(),
                            "lines": [{"fc_item": row.name, "new_value": new}]})
        d.insert()
        d.submit()
        self.assertEqual(rate_on(row.name, today()), new)  # ngày hiệu lực ≤ ngày đơn → giá mới (bao gồm)
        ps.recalc_fc(fc.name)
        left = flt(frappe.db.get_value("Framework Contract", fc.name, "remaining_value"))
        po = frappe.get_doc({"doctype": "SC Purchase Order", "supplier": self.sup, "transaction_date": today(),
                             "schedule_date": add_days(today(), 5), "to_warehouse": self.wh,
                             "items": [{"item": self.base.name, "qty": flt(row.contract_qty) - 10, "uom": self.base.uom, "rate": 1,
                                        "warehouse": self.wh, "sc_fc_item": row.name, "sc_source_type": "Hợp đồng"}]})
        po.insert()
        self.assertEqual(flt(po.items[0].rate), new)
        self.assertAlmostEqual(flt(po.items[0].qty) * new, left, places=0)  # giá trị còn lại cùng giá
        po.submit()
        self.assertEqual(po.docstatus, 1)

    def test_rate_on_prefers_latest_row(self):
        src = inspect.getsource(__import__("supplycore.utils.contract_amendment", fromlist=["rate_on"]).rate_on)
        self.assertIn("valid_from DESC", src)


class TestR10G1Vat(FrappeTestCase):
    """R10-G1-02: hóa đơn theo hợp đồng có dòng VAT trống — 0% xác nhận được; thuế suất ở dòng không bị bỏ qua."""

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _pi(self, **kw):
        pi = frappe.new_doc("SC Purchase Invoice")
        pi.update({"vat_rate": 0, "sc_vat_by_line": 0, **kw})
        pi.append("items", {"item": "_X1", "qty": 2, "rate": 10500, "po_item_ref": "_REF1"})
        pi.append("items", {"item": "_X2", "qty": 1, "rate": 5000})
        return pi

    def test_zero_confirmed_is_chosen(self):
        pi = self._pi()
        fv = lambda r: 0 if r.get("po_item_ref") else None
        with patch.object(type(pi), "_fc_vat", lambda self, r: fv(r)):
            self.assertEqual(len(pi._vat_unset_rows()), 1)
            self.assertIn("Xác nhận thuế suất 0%", pi._vat_unset_msg(pi._vat_unset_rows()))
            pi.sc_vat_zero_confirmed = 1
            self.assertEqual(pi._vat_unset_rows(), [])
            pi.sc_vat_zero_confirmed = 0
            pi.vat_category = "KCT"
            self.assertEqual(pi._vat_unset_rows(), [])

    def test_line_rate_adopted_not_ignored(self):
        pi = self._pi(vat_rate=10)
        pi.items[0].vat_rate = 5
        fv = lambda r: 0 if r.get("po_item_ref") else None
        with patch.object(type(pi), "_fc_vat", lambda self, r: fv(r)):
            pi._adopt_line_vat()
            self.assertEqual(pi.sc_vat_by_line, 1)
            self.assertEqual(flt(pi.items[0].vat_rate), 5)
            self.assertEqual(flt(pi.items[1].vat_rate), 10)  # dòng khác giữ thuế suất đầu phiếu như trước
            self.assertEqual(pi._vat_unset_rows(), [])

    def test_field_exists(self):
        self.assertTrue(frappe.get_meta("SC Purchase Invoice").has_field("sc_vat_zero_confirmed"))
        self.assertIn("sc_vat_zero_confirmed", _read(FRONT, "schemas.js"))


class TestR10G1Consolidation(FrappeTestCase):
    """R10-G1-03: tổng hợp dự trù 0 dòng không trình / duyệt, không sinh kế hoạch rỗng."""

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_empty_blocked(self):
        from supplycore.utils.dept_forecast import make_procurement_plan
        cons = frappe.new_doc("SC Forecast Consolidation")
        cons.name = "_R10G1-THDT"
        with self.assertRaises(frappe.ValidationError) as cm:
            cons.before_approval_start()
        self.assertIn("chưa có dòng đề xuất", str(cm.exception))
        with self.assertRaises(frappe.ValidationError):
            cons.before_submit()
        cons.docstatus = 1
        cons.append("lines", {"item": "_X", "proposed_qty": 0})
        cons.before_submit()  # có dòng (đủ tồn) vẫn duyệt được
        with self.assertRaises(frappe.ValidationError) as cm:
            make_procurement_plan(cons)
        self.assertIn("không có vật tư nào cần mua", str(cm.exception))


class TestR10G1Messages(FrappeTestCase):
    """R10-G1-04: câu báo tiếng Việt, không ký tự HTML / từ tiếng Anh."""

    def test_messages(self):
        po = _read(APP, "supplycore", "supplycore", "doctype", "sc_purchase_order", "sc_purchase_order.py")
        fc = _read(APP, "supplycore", "m1_contract", "doctype", "framework_contract", "framework_contract.py")
        for bad in ("Một số item", "lệch FC", "PO chưa submit", "đã Cancelled"):
            self.assertNotIn(bad, po)
        self.assertIn("Một số dòng có đơn giá lệch giá hợp đồng khung quá 1%", po)
        self.assertIn("Đơn mua chưa được duyệt — chưa lập phiếu nhập được", po)
        self.assertNotIn("retroactively", fc)
        self.assertIn("không gia hạn lùi được, lập hợp đồng mới", fc)


class TestR10G1DateInput(FrappeTestCase):
    """R10-G1-05: ô ngày của hộp hành động dùng ô dd/mm/yyyy của app."""

    def test_field_input_uses_date_input(self):
        src = _read(FRONT, "components", "FieldInput.vue")
        self.assertIn("DateInput", src)
        self.assertIn("type === 'date'", src)


class TestR10G1Ceiling(FrappeTestCase):
    """RT-G1-09: trần BHYT âm / không hợp lệ xử lý an toàn."""

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_negative_ceiling(self):
        cfg = {"bhyt_code": "X", "bhyt_group": "VTYT", "payment_rate": 80, "ceiling_price": -5000}
        pd = frappe.new_doc("SC Patient Dispensing")
        pd.bhyt_card_no = "HS4010000000001"
        pd.bhyt_payment_rate = 80
        pd.append("items", {"item": "_X", "qty": 5, "unit_cost": 15000})
        with patch("supplycore.api.bhyt.get_active_config", return_value=cfg):
            pd._calculate_bhyt()
            r = pd.items[0]
            self.assertLessEqual(flt(r.ceiling_overage), flt(r.total_cost))
            self.assertGreaterEqual(flt(r.ceiling_overage), 0)
            self.assertAlmostEqual(flt(r.bhyt_amount) + flt(r.patient_pays), 75000, places=2)
            from supplycore.api.bhyt import calculate_cost
            out = calculate_cost([{"item_code": "_X", "qty": 5, "unit_cost": 15000}])
            self.assertLessEqual(flt(out["ceiling_overage"]), 75000)
            self.assertGreaterEqual(flt(out["ceiling_overage"]), 0)
