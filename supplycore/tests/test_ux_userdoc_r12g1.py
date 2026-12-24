"""Retest lượt 12 — G1 (FC-OPT-ADD): hủy phụ lục trên giao diện, mua thêm % khi hết hạn mức gốc, Q3 trong phụ lục,
giá trị dòng thêm sau đổi giá, đổi SL dòng thêm, trạng thái phụ lục.
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_r12g1"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.utils import po_source as ps


class TestR12G1(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.set_single_value("SupplyCore Settings", "require_supplier_docs", 0)
        self.sup = frappe.db.get_value("SC Supplier", {"sc_supplier_status": "Đã duyệt", "disabled": 0, "blacklist_flag": 0})
        if not self.sup:
            self.skipTest("Không có NCC đã duyệt")
        self.group = frappe.db.get_value("SC Item Group", {"is_group": 0}) or frappe.db.get_value("SC Item Group", {})
        self.uom = frappe.db.get_value("SC UOM", {}) or "Cái"
        self.a, self.b, self.new = (self._item(k) for k in ("A", "B", "N"))
        fc = frappe.get_doc({"doctype": "Framework Contract", "supplier": self.sup,
                             "contract_number": "_T-R12G1-" + frappe.generate_hash(length=5),
                             "contract_date": add_days(today(), -10), "valid_from": add_days(today(), -10),
                             "valid_to": add_days(today(), 300), "contract_type": "Theo đơn giá điều chỉnh",
                             "out_of_group_reason": "_T R12G1",
                             "items": [{"item_code": self.a, "uom": self.uom, "contract_qty": 100, "unit_price": 10000, "option_pct": 10},
                                       {"item_code": self.b, "uom": self.uom, "contract_qty": 50, "unit_price": 1400, "option_pct": 0}]})
        fc.insert()
        fc.submit()
        self.fc = fc
        ps.recalc_fc(fc.name)
        self.wh = frappe.get_all("SC Warehouse", filters={"is_group": 0}, pluck="name", limit=1)[0]

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _item(self, k):
        return frappe.get_doc({"doctype": "SC Item", "item_code": f"_T-R12G1-{k}-" + frappe.generate_hash(length=5),
                               "item_name": f"Vật tư thử R12G1 {k}", "item_group": self.group, "uom": self.uom,
                               "item_type": "Vật tư khác"}).insert().name

    def _amend(self, typ, lines, submit=True, **kw):
        if typ == "Thêm mặt hàng":
            kw.setdefault("out_of_group_reason", "_T R12G1")
        d = frappe.get_doc({"doctype": "SC Contract Amendment", "framework_contract": self.fc.name,
                            "amendment_no": "PL-" + frappe.generate_hash(length=4), "amendment_type": typ, "reason": "test",
                            "lines": lines, **kw})
        d.insert()
        if submit:
            d.submit()
        return d

    def _row(self, item):
        return frappe.db.get_value("FC Item", {"parent": self.fc.name, "item_code": item}, "*", as_dict=True)

    def _po(self, lines, submit=True, option=False):
        po = frappe.get_doc({"doctype": "SC Purchase Order", "supplier": self.sup, "transaction_date": today(),
                             "schedule_date": add_days(today(), 5), "to_warehouse": self.wh,
                             "items": [{"item": i, "qty": q, "uom": self.uom, "rate": 1, "warehouse": self.wh,
                                        "sc_use_option": 1 if option else 0} for i, q in lines]})
        po.insert()
        if submit:
            po.submit()
        return po

    def _fc(self):
        return frappe.get_doc("Framework Contract", self.fc.name)

    # R12-G1-01: nút Hủy cho phụ lục "Thêm mặt hàng" chưa có đơn
    def test_cancel_block_add_amendment(self):
        from supplycore.api.frontend import _cancel_block
        d = self._amend("Thêm mặt hàng", [{"item_code": self.new, "qty": 7, "unit_price": 31000, "vat_choice": "5%"}])
        self.assertIsNone(_cancel_block("SC Contract Amendment", frappe.get_doc("SC Contract Amendment", d.name)))
        po = self._po([(self.new, 2)], submit=False)  # kể cả đơn nháp
        msg = _cancel_block("SC Contract Amendment", frappe.get_doc("SC Contract Amendment", d.name))
        self.assertIn(po.name, msg or "")
        e = self._amend("Gia hạn", [], new_end_date=add_days(today(), 500))
        self.assertIn("không hủy được", _cancel_block("SC Contract Amendment", e) or "")

    # R12-G1-02: mua thêm % trực tiếp trên đơn khi hạn mức gốc đã dùng hết
    def test_option_po_after_base_value_used(self):
        self._po([(self.a, 100), (self.b, 50)])
        fc = self._fc()
        self.assertLessEqual(flt(fc.remaining_value), 0.5)
        po = self._po([(self.a, 5)], option=True)
        self.assertEqual(po.docstatus, 1)
        self.assertEqual(flt(po.items[0].sc_option_qty), 5)
        po2 = self._po([(self.a, 5)], option=True)  # dùng hết 10 (10%)
        self.assertEqual(po2.docstatus, 1)
        with self.assertRaises(frappe.ValidationError):  # vượt phần tùy chọn
            self._po([(self.a, 1)], option=True)
        with self.assertRaises(frappe.ValidationError):  # dòng không có tùy chọn vẫn bị chặn
            self._po([(self.b, 1)])

    def test_option_po_when_fc_exhausted(self):
        self._po([(self.a, 100), (self.b, 50)])
        frappe.db.set_value("Framework Contract", self.fc.name, "status", "Exhausted")
        po = self._po([(self.a, 3)], option=True)
        self.assertEqual(po.docstatus, 1)
        with self.assertRaises(frappe.ValidationError):  # không tích tùy chọn → vẫn chặn
            self._po([(self.a, 1)])

    # R12-G1-03: Q3 — phụ lục thêm mặt hàng ngoài nhóm hàng NCC
    def test_add_amendment_out_of_group(self):
        other = frappe.db.get_value("SC Item Group", {"name": ["!=", self.group], "is_group": 0})
        if not other:
            self.skipTest("Cần 2 nhóm hàng")
        frappe.db.delete("SC Supplier Item Group", {"parent": self.sup, "parenttype": "SC Supplier"})
        sup = frappe.get_doc("SC Supplier", self.sup)
        sup.append("item_groups" if sup.meta.has_field("item_groups") else
                   next(f.fieldname for f in sup.meta.get_table_fields() if f.options == "SC Supplier Item Group"),
                   {"item_group": other}).db_insert()
        d = self._amend("Thêm mặt hàng", [{"item_code": self.new, "qty": 5, "unit_price": 1000, "vat_choice": "5%"}],
                        submit=False, out_of_group_reason="")
        with self.assertRaises(frappe.ValidationError) as cm:
            d.submit()
        self.assertIn("ngoài nhóm hàng", str(cm.exception))
        d = frappe.get_doc("SC Contract Amendment", d.name)
        d.out_of_group_reason = "NCC duy nhất có hàng"
        d.save()
        w = d.approval_warnings()
        self.assertTrue(w and "NCC duy nhất có hàng" in w[0])
        d.submit()
        self.assertTrue(self._row(self.new))

    # R12-G1-04: đổi giá dòng thêm — phần đã đặt giữ giá đã đặt
    def test_added_value_after_price_change(self):
        self._amend("Thêm mặt hàng", [{"item_code": self.new, "qty": 7, "unit_price": 31000, "vat_choice": "5%"}])
        self._po([(self.new, 4)])
        n = self._row(self.new)
        self._amend("Đổi giá", [{"fc_item": n.name, "new_value": 29000}])
        fc = self._fc()
        self.assertEqual(flt(fc.amendment_added_value), 4 * 31000 + 3 * 29000)
        self.assertEqual(ps.amended_added_totals(fc.name, fc.items)[1], 4 * 31000)

    # R12-G1-06: "Đổi số lượng" tăng dòng thêm theo phụ lục
    def test_qty_amendment_increases_added_row(self):
        self._amend("Thêm mặt hàng", [{"item_code": self.new, "qty": 20, "unit_price": 45000, "vat_choice": "5%"}])
        n = self._row(self.new)
        self._amend("Đổi số lượng", [{"fc_item": n.name, "new_value": 25}])
        n = self._row(self.new)
        self.assertEqual((flt(n.contract_qty), flt(n.original_qty)), (25, 25))
        self.assertEqual(flt(self._fc().amendment_added_value), 25 * 45000)
        a = self._row(self.a)
        with self.assertRaises(frappe.ValidationError) as cm:  # dòng gốc: trần cũ
            self._amend("Đổi số lượng", [{"fc_item": a.name, "new_value": 200}])
        self.assertIn("Đổi số lượng", str(cm.exception))
        with self.assertRaises(frappe.ValidationError) as cm:  # câu chặn "Thêm mặt hàng" khớp hướng dẫn
            self._amend("Thêm mặt hàng", [{"item_code": self.new, "qty": 5, "unit_price": 1000, "vat_choice": "5%"}])
        self.assertIn("không bị trần", str(cm.exception))

    # R12-G1-05: status đồng bộ theo approval_status
    def test_status_follows_approval(self):
        d = self._amend("Thêm mặt hàng", [{"item_code": self.new, "qty": 5, "unit_price": 1000, "vat_choice": "5%"}], submit=False)
        d.db_set("approval_status", "Chờ duyệt")
        d.after_approval_set()
        self.assertEqual(frappe.db.get_value("SC Contract Amendment", d.name, "status"), "Chờ duyệt")
        d.db_set("approval_status", "Từ chối")
        d.after_approval_set()
        self.assertEqual(frappe.db.get_value("SC Contract Amendment", d.name, "status"), "Nháp")
        meta = frappe.get_meta("SC Contract Amendment")
        self.assertIn("Gia hạn", meta.get_field("new_end_date").depends_on)
        self.assertIn("Đổi giá", meta.get_field("apply_to_undelivered").depends_on)
