"""UX vòng 7 — V7-01 gộp yêu cầu vật tư (gợi ý NCC đặt được, số lượng theo HĐ, đơn lỗi không chặn đơn khác), V7-04 thông báo hủy.
bench --site <site> run-tests --module supplycore.tests.test_ux_v7"""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.tests import test_f19_po_dispatch as f19
from supplycore.utils import disposal as dp
from supplycore.utils import po_dispatch as pd
from supplycore.utils import supplier_onboarding as so


class TestUxV7PODispatch(FrappeTestCase):
    setUp = f19.TestF19PODispatch.setUp
    tearDown = f19.TestF19PODispatch.tearDown
    _mr = f19.TestF19PODispatch._mr

    def _restrict(self, supplier, item):
        """NCC chỉ được cấp một nhóm khác nhóm của vật tư; cấu hình kiểm tra nhóm = Chặn."""
        other = frappe.db.get_value("SC Item Group", {"is_group": 0, "name": ["!=", frappe.get_cached_value("SC Item", item, "item_group")]})
        frappe.db.delete("SC Supplier Item Group", {"parent": supplier})
        frappe.get_doc("SC Supplier", supplier).append("supplied_item_groups", {"item_group": other}).db_insert()
        frappe.db.set_single_value("SupplyCore Settings", "supplier_group_check", "Chặn")
        frappe.cache.delete_value("supplycore:settings")
        self.addCleanup(frappe.cache.delete_value, "supplycore:settings")

    def test_block_reason_and_suggest_skips_blocked_supplier(self):
        item = self.items[0]
        self.assertIsNone(so.supplier_block_reason(self.a, item))
        self._restrict(self.a, item)
        self.assertIn("không được phép", so.supplier_block_reason(self.a, item))
        with patch.object(pd, "_fc_candidates", return_value=[frappe._dict(fc="FC-X", supplier=self.a, unit_price=1, remaining_qty=100),
                                                              frappe._dict(fc="FC-Y", supplier=self.b, unit_price=2, remaining_qty=100)]):
            self.assertEqual(pd._suggest(item, 10), (self.b, "FC-Y"))

    def test_suggest_qty_capped_by_contract_remaining(self):
        m = self._mr([(self.items[0], 10)])
        with patch.object(pd, "_suggest", return_value=(self.a, "FC-X")), patch.object(pd, "fc_remaining", return_value=3.0):
            row = next(r for r in pd.pending_lines() if r.mr_item == m.items[0].name)
        self.assertEqual(row.fc_remaining, 3)
        self.assertEqual(row.suggest_qty, 3)
        self.assertTrue(any("chỉ còn 3" in n for n in row.notes))

    def test_partial_make_pos_one_failure_does_not_block_others(self):
        i1, i2 = self.items[:2]
        m = self._mr([(i1, 5), (i2, 4)])
        self._restrict(self.a, i1)
        res = pd.make_pos([{"mr_item": m.items[0].name, "supplier": self.a}, {"mr_item": m.items[1].name, "supplier": self.b}], partial=1)
        self.assertEqual(len(res["created"]), 1)
        self.assertEqual(frappe.db.get_value("SC Purchase Order", res["created"][0], "supplier"), self.b)
        self.assertEqual(len(res["errors"]), 1)
        err = res["errors"][0]
        self.assertEqual(err["supplier"], self.a)
        self.assertEqual(err["supplier_name"], "_T F19 A")
        self.assertIn("ngoài nhóm hàng _T F19 A", err["message"])
        # đơn lỗi không để lại PO nào cho NCC A
        self.assertFalse(frappe.db.exists("SC Purchase Order", {"supplier": self.a, "remarks": ["like", f"%{m.name}%"]}))


class TestUxV7DisposalMessage(FrappeTestCase):
    def _doc(self, warehouse, item, batch=None):
        return frappe.get_doc({"doctype": "SC Disposal Request", "warehouse": warehouse, "reason_type": "Hết hạn",
                               "items": [{"item": item, "batch_no": batch, "qty": 1}]})

    def test_messages_say_what_to_do(self):
        item = frappe.db.get_value("SC Item", {"disabled": 0, "name": ["not like", "TEST-UX%"], "item_group": ["is", "set"]})
        normal = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0, "sc_warehouse_role": "Bình thường"})
        with self.assertRaises(frappe.ValidationError) as cm:
            dp.validate(self._doc(normal, item))
        self.assertIn("Đề xuất hủy", str(cm.exception))
        self.assertIn("Phiếu đổi trạng thái lô", str(cm.exception))
        bad = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0, "sc_warehouse_role": "Chờ hủy"})
        with self.assertRaises(frappe.ValidationError) as cm:
            dp.validate(self._doc(bad, item, "LOT-KHONG-CO"))
        self.assertIn("chưa nằm trong kho Chờ hủy", str(cm.exception))
        self.assertIn("Lập đề nghị hủy", str(cm.exception))
