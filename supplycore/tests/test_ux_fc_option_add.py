"""FC-OPT-ADD — hiển thị SL mua thêm (tùy chọn %) của dòng hợp đồng; phụ lục "Thêm mặt hàng" ngoài hạn mức giá trị gốc.
bench --site <site> run-tests --module supplycore.tests.test_ux_fc_option_add"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.utils import po_source as ps


class TestFCOptionAdd(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.set_single_value("SupplyCore Settings", "require_supplier_docs", 0)
        self.sup = frappe.db.get_value("SC Supplier", {"sc_supplier_status": "Đã duyệt", "disabled": 0, "blacklist_flag": 0})
        if not self.sup:
            self.skipTest("Không có NCC đã duyệt")
        self.group = frappe.db.get_value("SC Item Group", {"is_group": 0}) or frappe.db.get_value("SC Item Group", {})
        self.uom = frappe.db.get_value("SC UOM", {}) or "Cái"
        self.a, self.b, self.new, self.new2 = (self._item(k) for k in ("A", "B", "N", "M"))
        fc = frappe.get_doc({"doctype": "Framework Contract", "supplier": self.sup,
                             "contract_number": "_T-FCOPT-" + frappe.generate_hash(length=5),
                             "contract_date": add_days(today(), -10), "valid_from": add_days(today(), -10),
                             "valid_to": add_days(today(), 300), "contract_type": "Theo đơn giá điều chỉnh",
                             "out_of_group_reason": "_T FC-OPT-ADD",
                             "items": [{"item_code": self.a, "uom": self.uom, "contract_qty": 100, "unit_price": 10000, "option_pct": 20},
                                       {"item_code": self.b, "uom": self.uom, "contract_qty": 100, "unit_price": 10000, "option_pct": 0}]})
        fc.insert()
        fc.submit()
        self.fc = fc
        ps.recalc_fc(fc.name)
        self.wh = frappe.get_all("SC Warehouse", filters={"is_group": 0}, pluck="name", limit=1)[0]

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _item(self, k):
        return frappe.get_doc({"doctype": "SC Item", "item_code": f"_T-FCOPT-{k}-" + frappe.generate_hash(length=5),
                               "item_name": f"Vật tư thử FC-OPT {k}", "item_group": self.group, "uom": self.uom,
                               "item_type": "Vật tư khác"}).insert().name

    def _amend(self, typ, lines, submit=True, **kw):
        if typ == "Thêm mặt hàng":  # UX-R12-G1-03 (Q3): vật tư thử có thể ngoài nhóm hàng NCC
            kw.setdefault("out_of_group_reason", "_T FC-OPT-ADD")
        d = frappe.get_doc({"doctype": "SC Contract Amendment", "framework_contract": self.fc.name,
                            "amendment_no": "PL-" + frappe.generate_hash(length=4), "amendment_type": typ, "reason": "test",
                            "lines": lines, **kw})
        d.insert()
        if submit:
            d.submit()
        return d

    def _row(self, item):
        return frappe.db.get_value("FC Item", {"parent": self.fc.name, "item_code": item}, "*", as_dict=True)

    def _po(self, lines, submit=True):
        po = frappe.get_doc({"doctype": "SC Purchase Order", "supplier": self.sup, "transaction_date": today(),
                             "schedule_date": add_days(today(), 5), "to_warehouse": self.wh,
                             "items": [{"item": i, "qty": q, "uom": self.uom, "rate": 1, "warehouse": self.wh} for i, q in lines]})
        po.insert()
        if submit:
            po.submit()
        return po

    # ---------------- Việc 1: hiển thị SL mua thêm ----------------
    def test_option_cap_fields(self):
        a, b = self._row(self.a), self._row(self.b)
        self.assertEqual((flt(a.option_cap_qty), flt(a.option_remaining_qty)), (20, 20))
        self.assertEqual((flt(b.option_cap_qty), flt(b.option_remaining_qty)), (0, 0))
        fc = frappe.get_doc("Framework Contract", self.fc.name)
        self.assertEqual(flt(fc.option_max_value), 20 * 10000)  # Σ N × đơn giá
        self.assertEqual(flt(fc.total_value), 2000000)
        rows = {r.item_code: r for r in ps.contract_execution(self.fc.name)}
        self.assertEqual(flt(rows[self.a].option_cap_qty), 20)

    def test_option_cap_after_qty_amendment_and_use(self):
        a = self._row(self.a)
        self._amend("Đổi số lượng", [{"fc_item": a.name, "new_value": 50}])
        a = self._row(self.a)
        self.assertEqual(flt(a.option_cap_qty), 10)  # 20% × 50 (SL sau phụ lục)
        self._amend("Tùy chọn mua thêm", [{"fc_item": a.name, "new_value": 4}])
        a = self._row(self.a)
        self.assertEqual((flt(a.option_cap_qty), flt(a.option_remaining_qty)), (10, 6))

    # ---------------- Việc 2: phụ lục "Thêm mặt hàng" ----------------
    def test_add_item_row_beyond_contract_value(self):
        d = self._amend("Thêm mặt hàng", [{"item_code": self.new, "qty": 500, "unit_price": 10000, "vat_pct": 5}])
        n = self._row(self.new)
        self.assertTrue(n and n.added_by_amendment)
        self.assertEqual((n.source_amendment, flt(n.contract_qty), flt(n.original_qty), flt(n.option_pct), flt(n.vat_pct)),
                         (d.name, 500, 500, 0, 5))
        self.assertTrue(n.row_key)
        self.assertEqual(frappe.db.get_value("SC Contract Amendment Line", {"parent": d.name}, "fc_item"), n.name)
        fc = frappe.get_doc("Framework Contract", self.fc.name)
        self.assertEqual((flt(fc.total_value), flt(fc.amendment_added_value)), (2000000, 5000000))
        # Đặt hết dòng thêm (5.000.000 > giá trị gốc 2.000.000) — không bị chặn bởi hạn mức gốc, không ăn vào hạn mức
        po = self._po([(self.new, 500)])
        self.assertEqual(po.items[0].sc_fc_item, n.name)
        self.assertEqual(flt(frappe.db.get_value("Framework Contract", self.fc.name, "remaining_value")), 2000000)
        # Dòng thêm vẫn bị chặn theo SL của chính nó
        with self.assertRaises(frappe.ValidationError):
            self._po([(self.new, 1)])
        # Dòng gốc vẫn đặt đủ hạn mức gốc; vượt SL dòng gốc vẫn bị chặn như cũ
        self._po([(self.a, 100), (self.b, 100)])
        with self.assertRaises(frappe.ValidationError):
            self._po([(self.b, 1)])

    def test_base_rows_still_blocked_by_original_value(self):
        self._amend("Thêm mặt hàng", [{"item_code": self.new, "qty": 500, "unit_price": 10000, "vat_choice": "5%"}])  # UX-R12-G3-07
        # hạn mức gốc nhỏ hơn đơn trên dòng gốc → vẫn chặn (giá trị bổ sung không nới hạn mức gốc)
        frappe.db.set_value("Framework Contract", self.fc.name, "total_value", 500000)
        po = self._po([(self.a, 60)], submit=False)
        with self.assertRaises(frappe.ValidationError) as cm:
            po.submit()
        self.assertIn("giá trị", str(cm.exception))

    def test_block_duplicate_item(self):
        with self.assertRaises(frappe.ValidationError) as cm:
            self._amend("Thêm mặt hàng", [{"item_code": self.a, "qty": 5, "unit_price": 1000}])
        self.assertIn("Đổi số lượng", str(cm.exception))
        with self.assertRaises(frappe.ValidationError):  # trùng trong cùng phụ lục
            self._amend("Thêm mặt hàng", [{"item_code": self.new, "qty": 5, "unit_price": 1000},
                                          {"item_code": self.new, "qty": 1, "unit_price": 1000}])

    def test_draft_incomplete_then_strict(self):
        d = self._amend("Thêm mặt hàng", [{"item_code": self.new}], submit=False)  # nháp lưu được khi chưa đủ SL / giá
        self.assertEqual(d.lines[0].uom, self.uom)
        with self.assertRaises(frappe.ValidationError):
            d.submit()

    def test_cancel_only_when_not_ordered(self):
        d = self._amend("Thêm mặt hàng", [{"item_code": self.new, "qty": 10, "unit_price": 1000, "vat_choice": "5%"},
                                          {"item_code": self.new2, "qty": 10, "unit_price": 1000, "vat_choice": "KCT"}])
        po = self._po([(self.new, 2)])
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc("SC Contract Amendment", d.name).cancel()
        po.cancel()
        frappe.get_doc("SC Contract Amendment", d.name).cancel()
        self.assertFalse(self._row(self.new))
        self.assertFalse(self._row(self.new2))
        self.assertEqual(flt(frappe.db.get_value("Framework Contract", self.fc.name, "amendment_added_value")), 0)
        # loại phụ lục khác vẫn không hủy được
        e = self._amend("Gia hạn", [], new_end_date=add_days(today(), 500))
        with self.assertRaises(frappe.ValidationError):
            e.cancel()

    def test_exhausted_base_still_orders_added_rows(self):
        self._amend("Thêm mặt hàng", [{"item_code": self.new, "qty": 10, "unit_price": 1000, "vat_choice": "0%"}])
        frappe.db.set_value("Framework Contract", self.fc.name, "status", "Exhausted")
        po = self._po([(self.new, 5)])
        self.assertEqual(po.docstatus, 1)

    def test_print_add_item_amendment(self):
        d = self._amend("Thêm mặt hàng", [{"item_code": self.new, "qty": 3, "unit_price": 1500, "vat_pct": 8}])
        html = frappe.get_print("SC Contract Amendment", d.name, print_format="PF-20 Phụ lục hợp đồng")
        self.assertIn(self.new, html)
        self.assertIn("ngoài giá trị", html)
