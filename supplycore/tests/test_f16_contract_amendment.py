"""F16 — Phụ lục hợp đồng. bench --site <site> run-tests --module supplycore.tests.test_f16_contract_amendment"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.utils import contract_amendment as ca
from supplycore.utils import po_source


class TestF16ContractAmendment(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        items = frappe.get_all("SC Item", filters={"disabled": 0, "is_discontinued": 0, "is_central_procurement": "Không"},
                               fields=["name", "uom", "item_group"], limit=2)
        self.items = items
        self.sup = frappe.db.get_value("SC Supplier", {"sc_supplier_status": "Đã duyệt", "disabled": 0, "blacklist_flag": 0})
        fc = frappe.get_doc({"doctype": "Framework Contract", "supplier": self.sup, "contract_number": "_T-F16-" + frappe.generate_hash(length=4),
                             "contract_date": add_days(today(), -30), "valid_from": add_days(today(), -30), "valid_to": add_days(today(), 300),
                             "contract_type": "Theo đơn giá điều chỉnh",
                             "out_of_group_reason": "_T F16",  # UX-V31-Q3: vật tư lấy ngẫu nhiên có thể ngoài nhóm hàng NCC
                             "items": [{"item_code": i.name, "uom": i.uom, "contract_qty": 100, "unit_price": 10000, "option_pct": 20}
                                       for i in items]})
        fc.insert()
        fc.submit()
        self.fc = fc

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _amend(self, typ, lines=None, **kw):
        d = frappe.get_doc({"doctype": "SC Contract Amendment", "framework_contract": self.fc.name, "amendment_no": "PL-01",
                            "amendment_type": typ, "reason": "test", "lines": lines or [], **kw})
        d.insert()
        d.submit()  # Administrator bỏ qua bước duyệt
        return d

    def test_ac01_rate_by_date(self):
        row = self.fc.items[0]
        eff = add_days(today(), 10)
        self._amend("Đổi giá", [{"fc_item": row.name, "new_value": 9000}], effective_date=eff)
        self.assertEqual(ca.rate_on(row.name, add_days(eff, -1)), 10000)
        self.assertEqual(ca.rate_on(row.name, eff), 9000)
        po = frappe.new_doc("SC Purchase Order")
        po.supplier, po.transaction_date = self.sup, eff
        line = po.append("items", {"item": row.item_code, "qty": 1, "sc_source_type": po_source.CONTRACT, "sc_fc_item": row.name})
        po_source.prepare_po(po)
        self.assertEqual(line.rate, 9000)
        po.transaction_date = add_days(eff, -1)
        po_source.prepare_po(po)
        self.assertEqual(line.rate, 10000)

    def test_ac02_submitted_contract_locked(self):
        fc = frappe.get_doc("Framework Contract", self.fc.name)
        fc.items[0].unit_price = 1
        with self.assertRaises(frappe.ValidationError):
            fc.save()

    def test_ac03_liquidation(self):
        with self.assertRaises(frappe.ValidationError):  # UX-V31-Q8: thiếu biên bản thanh lý
            self._amend("Thanh lý")
        d = self._amend("Thanh lý", attachment="/private/files/bb-thanh-ly.pdf", amendment_no="PL-02")
        self.assertEqual(frappe.db.get_value("Framework Contract", self.fc.name, "status"), "Liquidated")
        self.assertIsNotNone(d.liq_outstanding)
        self.assertIsNone(po_source.suggest_fc_item(self.fc.items[0].item_code, self.sup, today(), self.fc.name))

    def test_br01_option_cap(self):
        row = self.fc.items[0]
        with self.assertRaises(frappe.ValidationError):
            self._amend("Tùy chọn mua thêm", [{"fc_item": row.name, "new_value": 25}])  # > 100 × 20%
        self._amend("Tùy chọn mua thêm", [{"fc_item": row.name, "new_value": 20}])
        r = frappe.get_doc("FC Item", row.name)
        self.assertEqual((r.contract_qty, r.original_qty, r.option_activated_qty), (120, 100, 20))

    def test_br02_effective_after_signing(self):
        with self.assertRaises(frappe.ValidationError):
            self._amend("Gia hạn", new_end_date=add_days(today(), 400), effective_date=add_days(today(), -60))

    def test_extend(self):
        self._amend("Gia hạn", new_end_date=add_days(today(), 500))
        self.assertEqual(str(frappe.db.get_value("Framework Contract", self.fc.name, "valid_to")), str(add_days(today(), 500)))

    def test_e2_fixed_price_no_increase(self):
        frappe.db.set_value("Framework Contract", self.fc.name, "contract_type", "Theo đơn giá cố định")
        with self.assertRaises(frappe.ValidationError):
            self._amend("Đổi giá", [{"fc_item": self.fc.items[0].name, "new_value": 11000}])

    def test_e3_substitute_same_group_cheaper(self):
        row = self.fc.items[0]
        sub = frappe.get_doc({"doctype": "SC Item", "item_code": "_T-F16-SUB-" + frappe.generate_hash(length=4), "item_name": "Hàng thay F16",
                              "item_group": frappe.get_cached_value("SC Item", row.item_code, "item_group"), "uom": row.uom,
                              "item_type": "Vật tư khác"}).insert()  # không phụ thuộc pháp lý của nhóm hàng (F06)
        with self.assertRaises(frappe.ValidationError):
            self._amend("Thay hàng", [{"fc_item": row.name, "new_item": sub.name, "new_value": 12000}])
        self._amend("Thay hàng", [{"fc_item": row.name, "new_item": sub.name, "new_value": 9500}])
        fc = frappe.get_doc("Framework Contract", self.fc.name)
        new = [r for r in fc.items if r.item_code == sub.name][0]
        self.assertEqual((new.contract_qty, new.unit_price), (100, 9500))
