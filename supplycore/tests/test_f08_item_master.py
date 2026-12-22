"""F08 — Chuẩn hóa dữ liệu vật tư. bench --site <site> run-tests --module supplycore.tests.test_f08_item_master"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.utils import item_master as im
from supplycore.utils.printing import qty_with_conversion


def _uom(name):
    if not frappe.db.exists("SC UOM", name):
        frappe.get_doc({"doctype": "SC UOM", "uom_name": name}).insert()
    return name


class TestF08ItemMaster(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        for u in ("_T Cái", "_T Hộp", "_T Thùng"):
            _uom(u)
        self.wh = frappe.get_all("SC Warehouse", filters={"is_group": 0, "disabled": 0, "sc_is_ward_cabinet": 0,
                                                    "sc_warehouse_role": ["!=", "Đang chuyển"]}, pluck="name", limit=1)[0]

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _item(self, **kw):
        code = "_T-F08-" + frappe.generate_hash(length=5)
        d = {"doctype": "SC Item", "item_code": code, "item_name": code, "uom": "_T Cái", "item_type": "Vật tư khác",
             "item_group": frappe.db.get_value("SC Item", {}, "item_group"),
             "uom_conversions": [{"uom": "_T Cái", "conversion_factor": 1, "is_default_issue": 1},
                                 {"uom": "_T Hộp", "conversion_factor": 100},
                                 {"uom": "_T Thùng", "conversion_factor": 1000, "is_default_purchase": 1}]}
        d.update(kw)
        return frappe.get_doc(d).insert()

    def _receipt(self, item, qty, uom, target_bin=None, submit=True):
        se = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Receipt", "posting_date": today(),
                             "to_warehouse": self.wh, "items": [{"item": item, "qty": qty, "uom": uom,
                                                                  "valuation_rate": 50, "target_bin": target_bin}]})
        se.insert()
        if submit:
            se.submit()
        return se

    def test_conversion_text_and_legacy_sync(self):
        it = self._item()
        self.assertEqual(it.uom_conversion_text, "1 _T Thùng = 10 _T Hộp = 1.000 _T Cái")
        self.assertEqual((it.buy_uom, it.uom_conversion_factor, it.use_uom), ("_T Thùng", 1000, "_T Cái"))

    def test_ac01_receive_two_cartons(self):
        it = self._item()
        se = self._receipt(it.name, 2, "_T Thùng")
        self.assertEqual(se.items[0].stock_qty, 2000)
        q = frappe.db.sql("SELECT SUM(qty_change) FROM `tabSC Stock Ledger Entry` WHERE item=%s AND is_cancelled=0", it.name)[0][0]
        self.assertEqual(q, 2000)
        self.assertEqual(qty_with_conversion(se.items[0]), "2 _T Thùng (2.000 _T Cái)")

    def test_ac03_cannot_change_factor_after_transactions(self):
        it = self._item()
        self._receipt(it.name, 1, "_T Cái")
        it.reload()
        next(r for r in it.uom_conversions if r.uom == "_T Hộp").conversion_factor = 50
        with self.assertRaises(frappe.ValidationError):
            it.save()
        it.reload()
        it.append("uom_conversions", {"uom": _uom("_T Vỉ"), "conversion_factor": 10})
        it.save()  # thêm ĐVT mới vẫn được

    def test_base_factor_and_duplicates(self):
        with self.assertRaises(frappe.ValidationError):
            self._item(uom_conversions=[{"uom": "_T Cái", "conversion_factor": 2}])
        with self.assertRaises(frappe.ValidationError):
            self._item(uom_conversions=[{"uom": "_T Cái", "conversion_factor": 1}, {"uom": "_T Hộp", "conversion_factor": 10},
                                        {"uom": "_T Hộp", "conversion_factor": 20}])

    def test_barcode_unique(self):
        self._item(uom_conversions=[{"uom": "_T Cái", "conversion_factor": 1, "barcode": "8930000000017"}])
        with self.assertRaises(frappe.ValidationError):
            self._item(uom_conversions=[{"uom": "_T Cái", "conversion_factor": 1, "barcode": "8930000000017"}])

    def test_br01_batch_required_and_exception(self):
        it = self._item(item_type="Hóa chất khử khuẩn", has_batch_no=0)
        self.assertEqual(it.has_batch_no, 1)
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({"doctype": "SC Batch", "item": it.name, "batch_id": "_T-" + it.name}).insert()
        # Ngoại lệ: chỉ Quản lý
        user = frappe.get_all("Has Role", filters={"role": "SupplyCore Storekeeper", "parenttype": "User"},
                              pluck="parent", limit=1)
        if user and "SupplyCore Manager" not in frappe.get_roles(user[0]):
            it2 = self._item(item_type="Hóa chất khử khuẩn")
            frappe.set_user(user[0])
            it2.reload()
            it2.no_batch_exception, it2.no_batch_reason, it2.has_batch_no = 1, "Hàng rời", 0
            with self.assertRaises(frappe.PermissionError):
                it2.save()
            frappe.set_user("Administrator")
        it3 = self._item(item_type="Hóa chất khử khuẩn", no_batch_exception=1, no_batch_reason="Pha chế tại chỗ", has_batch_no=0)
        self.assertEqual(it3.has_batch_no, 0)

    def test_ac02_cold_chain_into_room_temperature_blocked(self):
        cold = frappe.db.get_value("SC Storage Condition", {"cold_chain": 1, "temp_min": 2})
        room = frappe.db.get_value("SC Storage Condition", {"cold_chain": 0, "temp_min": 15})
        if not (cold and room):
            self.skipTest("Thiếu điều kiện bảo quản mặc định")
        it = self._item(storage_condition=cold)
        b = frappe.get_doc({"doctype": "Bin Location", "warehouse": self.wh, "bin_code": "_T-F08-" + frappe.generate_hash(length=4),
                            "storage_condition": room, "enabled": 1}).insert()
        with self.assertRaises(frappe.ValidationError) as cm:
            self._receipt(it.name, 1, "_T Cái", target_bin=b.name, submit=False)
        self.assertIn(cold, str(cm.exception))
        self.assertEqual(b.min_temperature, 15)  # đồng bộ từ điều kiện

    def test_review_lists(self):
        it = self._item(item_type="Hóa chất khử khuẩn")
        frappe.db.set_value("SC Item", it.name, "has_batch_no", 0)
        r = im.review()
        self.assertIn(it.name, [x["item"] for x in r["no_batch"]])
        self.assertIn(it.name, [x["item"] for x in r["no_storage"]])
