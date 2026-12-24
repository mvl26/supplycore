"""Lượt test 11 — nhóm G1 (R11-G1-01..04).
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_r11g1

Dữ liệu tự tạo trong giao dịch của test (dựng như test F39 / HDND-B), rollback ở tearDown."""

import os
from types import SimpleNamespace

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.tests import test_f39_multi_size as f39  # module (không import lớp — tránh chạy lại test F39)
from supplycore.tests import test_ux_hdnd_b as hb
from supplycore.utils import contract_rows as cr
from supplycore.utils import po_source as ps
from supplycore.utils import stock_levels as sl

APP = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
FRONT = os.path.join(APP, "frontend", "src")
PRICE = f39.PRICE


def _read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


class TestR11G1(FrappeTestCase):
    setUp = f39.TestF39MultiSize.setUp
    _item = f39.TestF39MultiSize._item
    _contract = f39.TestF39MultiSize._contract
    _copy = f39.TestF39MultiSize._copy
    _receipt = f39.TestF39MultiSize._receipt
    _single_row_fc = hb.TestHdndB._single_row_fc
    _po_fc = hb.TestHdndB._po_fc

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.local.lang = "vi"
        frappe.db.rollback()

    # ------------------------------------------------------------------ R11-G1-01
    def test_01_price_cut_contract_value_keeps_ordered_at_old_price(self):
        fc = self._single_row_fc("_R11A-")
        qty = flt(fc.items[0].contract_qty)
        done = round(qty / 2)
        self._po_fc(fc, done, submit=True)
        new = PRICE - 500
        d = frappe.get_doc({"doctype": "SC Contract Amendment", "framework_contract": fc.name, "amendment_no": "PL-R11-" + self.h,
                            "amendment_type": "Đổi giá", "reason": "R11-G1-01", "effective_date": today(),
                            "lines": [{"fc_item": fc.items[0].name, "new_value": new}]})
        d.insert()
        d.submit()
        ps.recalc_fc(fc.name)
        v = frappe.db.get_value("Framework Contract", fc.name, ["total_value", "used_value", "remaining_value"], as_dict=True)
        # giá trị HĐ sau phụ lục = đã đặt theo giá cũ + SL còn lại × giá mới
        self.assertAlmostEqual(flt(v.total_value), done * PRICE + (qty - done) * new, places=0)
        self.assertAlmostEqual(flt(v.used_value), done * PRICE, places=0)
        self.assertAlmostEqual(flt(v.remaining_value), (qty - done) * new, places=0)
        self.assertLessEqual(flt(v.used_value), flt(v.total_value))  # không vượt 100% do đổi giá
        self.assertAlmostEqual(flt(v.total_value) - flt(v.used_value), flt(v.remaining_value), places=0)
        # đường validate (lưu hợp đồng) cùng kết quả
        doc = frappe.get_doc("Framework Contract", fc.name)
        doc._compute_totals()
        self.assertAlmostEqual(flt(doc.total_value), flt(v.total_value), places=0)
        self.assertAlmostEqual(flt(doc.remaining_value), flt(v.remaining_value), places=0)
        # đặt đúng phần còn lại theo giá mới → không bị chặn sai; hết thì còn lại 0, đã dùng = 100%
        po = self._po_fc(fc, qty - done)
        self.assertEqual(flt(po.items[0].rate), new)
        po.submit()
        v = frappe.db.get_value("Framework Contract", fc.name, ["total_value", "used_value", "remaining_value"], as_dict=True)
        self.assertAlmostEqual(flt(v.remaining_value), 0, places=0)
        self.assertAlmostEqual(flt(v.used_value), flt(v.total_value), places=0)
        # đặt thêm 1 vẫn bị chặn
        with self.assertRaises(frappe.ValidationError):
            self._po_fc(fc, 1, submit=True)

    def test_01_no_amendment_total_unchanged(self):
        fc = self._single_row_fc("_R11B-")
        qty = flt(fc.items[0].contract_qty)
        self._po_fc(fc, 100, submit=True)
        ps.recalc_fc(fc.name)
        self.assertAlmostEqual(flt(frappe.db.get_value("Framework Contract", fc.name, "total_value")), qty * PRICE, places=0)

    def test_01_vue_remaining_zero_not_fallback(self):
        src = _read(FRONT, "components", "FrameworkContractDetail.vue")
        self.assertIn("UX-R11-G1-01", src)
        self.assertNotIn("Number(props.doc.remaining_value) || (total - used - committed)", src)

    # ------------------------------------------------------------------ R11-G1-02
    def test_02_size_items_do_not_copy_stock_levels(self):
        frappe.db.set_value("SC Item", self.base.name, {"safety_stock": 120, "reorder_level": 240, "max_stock": 0})
        made = cr.make_size_items(self.fc.name, self.row.name, [{"size_label": "9.5"}])
        self.assertEqual(made[0]["created"], 1)
        it = frappe.get_doc("SC Item", made[0]["item_code"])
        self.assertEqual((flt(it.safety_stock), flt(it.reorder_level), flt(it.max_stock)), (0, 0, 0))
        self.assertFalse(it.get("reorder_levels"))

    def _set_levels(self, code, ss, ro=0):
        frappe.db.sql("DELETE FROM `tabSC Item Reorder` WHERE parent = %s AND parenttype = 'SC Item'", code)
        frappe.db.set_value("SC Item", code, {"safety_stock": ss, "reorder_level": ro, "max_stock": 0, "is_stock_item": 1,
                                              "disabled": 0})

    def test_02_low_stock_grouped_by_base(self):
        self._set_levels(self.base.name, 120, 240)
        sizes = list(self.codes.values())
        for c in sizes:
            self._set_levels(c, 120, 240)  # như mã cỡ cũ đã chép mức của mã gốc
        self.assertEqual(sl.size_base_map().get(sizes[0]), self.base.name)
        for c in sizes:
            self.assertFalse(sl.below_safety_rows(item=c), c)  # không cảnh báo riêng từng cỡ
        self.assertTrue(sl.below_safety_rows(item=self.base.name))  # tồn gộp 0 < 120 → cảnh báo ở mã gốc
        # nhập 150 cho một cỡ → tồn gộp 150 ≥ 120 → mã gốc hết dưới tồn an toàn
        self._receipt(sizes[0], f"_R11-L-{self.h}", 150, add_days(today(), 400))
        self.assertFalse(sl.below_safety_rows(item=self.base.name))
        # mã cỡ có mức riêng (khác mã gốc) vẫn xét riêng
        self._set_levels(sizes[1], 50)
        self.assertTrue(sl.below_safety_rows(item=sizes[1]))

    def test_02_patch_resets_only_copied_levels(self):
        from supplycore.patches.v0_7 import ux_r11_g1_size_item_levels as patch
        self._set_levels(self.base.name, 120, 240)
        sizes = list(self.codes.values())
        self._set_levels(sizes[0], 120, 240)
        self._set_levels(sizes[1], 30, 60)  # mức riêng — giữ
        reset = patch.execute()
        self.assertIn(sizes[0], reset)
        self.assertEqual(flt(frappe.db.get_value("SC Item", sizes[0], "safety_stock")), 0)
        self.assertEqual(flt(frappe.db.get_value("SC Item", sizes[1], "safety_stock")), 30)
        self.assertEqual(flt(frappe.db.get_value("SC Item", self.base.name, "safety_stock")), 120)
        self.assertNotIn(sizes[0], patch.execute())  # idempotent

    # ------------------------------------------------------------------ R11-G1-03
    def test_03_pi_columns(self):
        src = _read(FRONT, "schemas.js")
        self.assertIn("const piLineVatCol", src)
        self.assertIn("name: 'vat_rate', label: 'Thuế suất dòng (%)', type: 'Select', width: '10%', showWhen: piLineVatCol", src)
        self.assertIn("name: 'pr_item_ref', label: 'Tham chiếu dòng phiếu nhập', type: 'Data', width: '15%', readonly: true, "
                      "showWhen: () => false", src)

    # ------------------------------------------------------------------ R11-G1-04
    def test_04_renewal_date_format(self):
        with self.assertRaises(frappe.ValidationError) as cm:
            self.fc.request_renewal(add_days(self.fc.valid_to, -30), "R11")
        msg = str(cm.exception)
        self.assertIn(frappe.utils.formatdate(self.fc.valid_to, "dd/MM/yyyy"), msg)
        self.assertIn("phải sau", msg)
        self.assertNotIn("SAU", msg)

    def test_04_codes_at_end(self):
        po = frappe.get_doc({"doctype": "SC Purchase Order", "items": [frappe._dict(idx=1, item="VT-X", rate=0)]})
        with self.assertRaises(frappe.ValidationError) as cm:
            po._validate_rates_before_submit()
        msg = str(cm.exception)
        self.assertTrue(msg.endswith("(Mã: SC-E-RATE)"), msg)
        self.assertNotIn(" PO", msg)
        sup = frappe.new_doc("SC Supplier")
        sup.tax_id = "12AB"
        with self.assertRaises(frappe.ValidationError) as cm:
            sup._validate_tax_id_format()
        self.assertTrue(str(cm.exception).endswith("(Mã: SC-E021)"))
        self.assertNotIn("INVALID_TAX_ID", str(cm.exception))
        cfg = frappe.new_doc("SC BHYT Code Config")
        cfg.item_group, cfg.payment_rate = "X", 120
        with self.assertRaises(frappe.ValidationError) as cm:
            cfg.validate()
        self.assertNotIn("[0..100]", str(cm.exception))
        self.assertIn("(Mã: SC-E-BHYT-RATE)", str(cm.exception))

    def test_04_big_qty_formatted(self):
        from supplycore.utils.stock_count import _check_count_max
        with self.assertRaises(frappe.ValidationError) as cm:
            _check_count_max(1e10, "SL")
        self.assertIn("10.000.000.000", str(cm.exception))

    def test_04_core_messages_vietnamese(self):
        frappe.local.lang = "vi"
        frappe.translate.clear_cache()
        frappe.local.lang_full_dict = None
        s = frappe._("Error: {0} Row #{1}: Value missing for: {2}").format(frappe.bold("Procurement Plan Item"), 2, "Đơn vị")
        self.assertEqual(s, 'Dòng 2: thiếu giá trị bắt buộc "Đơn vị".')
        s = frappe._('{0} {1} cannot be "{2}". It should be one of "{3}"').format(frappe._("Row #{0}:").format(2), "Lý do", "X", "A")
        self.assertNotIn("Nó nên là", s)
        self.assertTrue(s.startswith("Dòng 2:"), s)
        self.assertEqual(frappe._("Procurement Plan Item"), "Dòng kế hoạch mua sắm")

    def test_04_kb_strips_trailing_code(self):
        from supplycore.assistant import kb
        txt = "\n".join(c["text"] for c in kb.business_rules())
        self.assertIn("vượt số lượng còn lại của HĐ khung", txt)
        self.assertNotIn("(Mã: SC-E", txt)
