"""UX vòng 14 — kết quả trúng thầu / hợp đồng (F15), mẫu in (F04), định mức (F30).
bench --site <site> run-tests --module supplycore.tests.test_ux_v14"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.tests import test_f15_award_decision as f15
from supplycore.utils import award as aw
from supplycore.utils import tender as t


class TestUxV14Award(FrappeTestCase):
    def setUp(self):
        from unittest.mock import patch
        p = patch("supplycore.m1_contract.doctype.framework_contract.framework_contract.FrameworkContract._out_of_group",
                  return_value=[])  # UX-V31-Q3 không thuộc phạm vi test này
        p.start()
        self.addCleanup(p.stop)
        f15.TestF15AwardDecision.setUp(self)

    tearDown = f15.TestF15AwardDecision.tearDown
    _decision = f15.TestF15AwardDecision._decision

    def _sign(self, fc):
        fc = frappe.get_doc("Framework Contract", fc)
        fc.contract_number, fc.contract_date = f"_T-HD-{fc.name}", fc.valid_from
        fc.attachments = '["/files/_t_hd.pdf"]'
        fc.performance_bond_amount = 10000
        fc.save()
        fc.submit()
        return fc

    def test_v14_01_cancel_contract_then_award(self):
        """Hợp đồng chưa có đơn hàng hủy được; kết quả sau đó hủy được (không khóa chéo)."""
        d = self._decision()
        d.submit()
        fcs = d.make_contracts()
        fc1 = self._sign(fcs[0])
        fc1.cancel()
        self.assertFalse(frappe.db.get_value("SC Award Decision Item", {"parent": d.name, "framework_contract": fc1.name}))
        frappe.delete_doc("Framework Contract", fcs[1])  # xóa hợp đồng nháp — không còn bị kết quả chặn
        d.reload()
        d.cancel()
        self.assertEqual(frappe.db.get_value("SC Award Decision", d.name, "docstatus"), 2)

    def test_v14_01_cancel_award_cancels_contracts(self):
        """Hủy kết quả: hợp đồng đã ký (chưa có đơn) hủy theo, hợp đồng nháp bị xóa; hộp xác nhận nêu trước."""
        d = self._decision()
        d.submit()
        fcs = d.make_contracts()
        self._sign(fcs[0])
        from supplycore.api.frontend import cancel_impact
        impact = " | ".join(cancel_impact("SC Award Decision", d.name))
        self.assertIn(f"Hủy hợp đồng {fcs[0]}", impact)
        self.assertIn(f"Xóa hợp đồng nháp {fcs[1]}", impact)
        d.reload()
        d.cancel()
        self.assertEqual(frappe.db.get_value("Framework Contract", fcs[0], "docstatus"), 2)
        self.assertFalse(frappe.db.exists("Framework Contract", fcs[1]))
        self.assertEqual(frappe.db.get_value("SC Tender Package", self.pkg.name, "status"), t.EVALUATING)

    def test_v14_02_package_must_be_evaluating(self):
        plan = frappe.get_doc({"doctype": "SC Tender Plan", "plan_name": "_T V14", "fiscal_year": 2027, "funding_source": "Quỹ BHYT",
                               "total_value": 1_000_000}).insert()
        pkg = frappe.get_doc({"doctype": "SC Tender Package", "tender_plan": plan.name, "package_code": "G9", "package_name": "Gói nháp",
                              "duration_months": 12,
                              "lots": [{"lot_no": "1", "item": self.items[0].name, "uom": self.items[0].uom, "qty": 10, "est_rate": 1000,
                                        "price_basis": "Báo giá", "price_ref": "BG"}]}).insert()
        d = frappe.get_doc({"doctype": "SC Award Decision", "tender_package": pkg.name, "decision_no": "1/QĐ", "decision_date": today(),
                            "awards": [{"lot_no": "1", "supplier": self.sups[0], "qty": 10, "rate": 900}]})
        with self.assertRaisesRegex(frappe.ValidationError, "Đang đánh giá"):
            d.insert()
        # gói Đang đánh giá: danh sách phần điền sẵn
        pre = aw.package_defaults(self.pkg.name)
        self.assertEqual(len(pre["awards"]), 3)
        self.assertEqual(pre["package_value"], self.pkg.package_value)

    def test_v14_02_signer_and_scan_required(self):
        d = self._decision()
        d.signed_by = d.attachment = None
        d.save()
        with self.assertRaisesRegex(frappe.ValidationError, "Người ký"):
            d.submit()

    def test_v14_03_contract_from_award(self):
        d = self._decision()
        d.awards[0].awarded_name, d.awards[0].brand = "Tên TM V14", "Hãng V14"
        d.save()
        d.submit()
        fc = frappe.get_doc("Framework Contract", d.make_contracts()[0])
        self.assertIsNone(fc.contract_date)  # không tự điền ngày ký
        self.assertEqual(fc.items[0].trade_name, "Tên TM V14")
        self.assertEqual(fc.items[0].option_pct, 20)
        with self.assertRaisesRegex(frappe.ValidationError, "Bảo đảm thực hiện"):
            fc.before_approval_start()
        # quy tắc: Giám đốc ký hợp đồng theo kết quả trúng thầu, bất kể giá trị
        from supplycore.utils.approval import _plan
        rule, steps = _plan(fc)
        self.assertIn("SupplyCore Executive", [s["role"] for s in steps])


class TestUxV14Print(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.db.rollback()

    def _html(self, dt, name, fmt):
        return frappe.get_print(dt, name, fmt, no_letterhead=1)

    def test_v14_05_cancelled_printable(self):
        self.assertEqual(frappe.db.get_single_value("Print Settings", "allow_print_for_cancelled"), 1)
        po = frappe.db.get_value("SC Purchase Order", {"docstatus": 2})
        if po:
            self.assertIn("ĐÃ HỦY", self._html("SC Purchase Order", po, "PF-05 Đơn đặt hàng"))

    def test_v14_06_words_and_landscape(self):
        for dt, fmt in (("SC Payment Request", "PF-10 Đề nghị thanh toán"), ("SC Tender Plan", "PF-19 Kế hoạch lựa chọn nhà thầu"),
                        ("SC Department Forecast", "PF-21 Phiếu dự trù")):
            name = frappe.db.get_value(dt, {"docstatus": ["<", 2]})
            if not name:
                continue
            html = self._html(dt, name, fmt)
            self.assertIn("viết bằng chữ", html, dt)
            self.assertNotIn("Mẫu số: PF-", html)
            if dt != "SC Payment Request":
                self.assertIn("orientation: Landscape", html)

    def test_v14_06_stock_entry_formats(self):
        from supplycore.api.print import formats
        tr = frappe.db.get_value("SC Stock Entry", {"entry_type": "Material Transfer", "docstatus": 1})
        iss = frappe.db.get_value("SC Stock Entry", {"entry_type": "Material Issue", "docstatus": 1})
        if tr:
            self.assertFalse([f for f in formats("SC Stock Entry", tr)["formats"] if f.startswith("PF-02")])
        if iss:
            self.assertFalse([f for f in formats("SC Stock Entry", iss)["formats"] if f.startswith("PF-03")])
            self.assertNotIn("Material Issue", self._html("SC Stock Entry", iss, "PF-02 Phiếu xuất kho"))

    def test_v14_07_disposal_return_rows(self):
        name = frappe.db.get_value("SC Disposal Request Item", {"return_to_supplier": 1}, "parent")
        if not name:
            return
        html = self._html("SC Disposal Request", name, "PF-16 Tờ trình đề nghị hủy")
        self.assertIn("không tính vào giá trị hủy", html)
