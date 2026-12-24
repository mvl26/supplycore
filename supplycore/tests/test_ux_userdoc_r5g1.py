"""Retest lượt 5 nhóm G1: hướng dẫn FEFO trên phiếu cấp từ phiếu xuất, cờ "Mã BHYT có thay đổi quy định" khi cấu hình
không đổi, màn Gộp đề nghị (ghi chú khi tạo 1 đơn, nguồn dòng không có HĐ khung), câu báo thuần Việt."""

import os

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

APP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _read(rel):
    with open(os.path.join(APP, rel), encoding="utf-8") as f:
        return f.read()


class TestUserDocR5G1(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---- R5-G1-01 ----
    def test_fefo_guide_hidden_when_from_stock_entry(self):
        src = _read("frontend/src/pages/DocView.vue")
        i = src.index("<FefoPickGuide v-for")
        block = src[src.rfind("<template", 0, i):i]
        self.assertIn("!doc.stock_entry", block)

    # ---- R5-G1-02 ----
    def test_config_change_compares_configs_not_patient_rate(self):
        """Dòng trước lưu tỷ lệ đã giới hạn theo thẻ (95%) — cấu hình không đổi thì không đánh dấu thay đổi."""
        from supplycore.api.bhyt import get_active_config
        row = frappe.db.sql("""SELECT i.item, p.name FROM `tabSC PD Item` i JOIN `tabSC Patient Dispensing` p ON p.name = i.parent
            WHERE IFNULL(i.bhyt_code, '') != '' AND p.dispensing_date IS NOT NULL ORDER BY i.creation DESC LIMIT 1""", as_dict=True)
        if not row:
            self.skipTest("không có dòng cấp phát có mã BHYT")
        item = row[0].item
        cfg = get_active_config(item)
        if not cfg or not flt(cfg.get("payment_rate")):
            self.skipTest("vật tư không có cấu hình BHYT hiện hành")
        prev = frappe.db.sql("""SELECT p.dispensing_date FROM `tabSC PD Item` i JOIN `tabSC Patient Dispensing` p ON p.name = i.parent
            WHERE i.item = %s AND IFNULL(i.bhyt_code, '') != '' ORDER BY i.creation DESC LIMIT 1""", item)
        pc = get_active_config(item, on_date=str(prev[0][0]))
        if not pc or (flt(pc.get("payment_rate")), flt(pc.get("ceiling_price"))) != (flt(cfg.get("payment_rate")), flt(cfg.get("ceiling_price"))):
            self.skipTest("cấu hình thật sự đã đổi giữa hai phiếu")
        # dòng trước ghi tỷ lệ khác tỷ lệ cấu hình (giới hạn theo thẻ)
        frappe.db.sql("""UPDATE `tabSC PD Item` SET bhyt_rate = %s WHERE item = %s ORDER BY creation DESC LIMIT 1""",
                      (max(flt(cfg.get("payment_rate")) - 5, 1), item))
        pd = frappe.get_doc("SC Patient Dispensing", row[0].name)
        d = frappe.copy_doc(pd)
        d.items = [x for x in d.items if x.item == item][:1]
        d.bhyt_card_no, d.bhyt_payment_rate = "TEST-R5G1", 100
        d._calculate_bhyt()
        self.assertEqual(d.items[0].bhyt_config_changed, 0)

    def test_config_change_still_flagged_when_config_differs(self):
        from unittest.mock import patch
        from supplycore.api import bhyt
        row = frappe.db.sql("""SELECT i.item, p.name FROM `tabSC PD Item` i JOIN `tabSC Patient Dispensing` p ON p.name = i.parent
            WHERE IFNULL(i.bhyt_code, '') != '' AND p.dispensing_date IS NOT NULL ORDER BY i.creation DESC LIMIT 1""", as_dict=True)
        if not row:
            self.skipTest("không có dòng cấp phát có mã BHYT")
        item = row[0].item
        cur = bhyt.get_active_config(item)
        if not cur:
            self.skipTest("không có cấu hình hiện hành")
        older = dict(cur, payment_rate=flt(cur.get("payment_rate")) - 10)
        pd = frappe.get_doc("SC Patient Dispensing", row[0].name)
        d = frappe.copy_doc(pd)
        d.dispensing_date = "2099-01-01"
        d.items = [x for x in d.items if x.item == item][:1]
        d.bhyt_card_no, d.bhyt_payment_rate = "TEST-R5G1", 100
        with patch.object(bhyt, "get_active_config",
                          side_effect=lambda it, on_date=None: cur if str(on_date) == "2099-01-01" else older):
            d._calculate_bhyt()
        self.assertEqual(d.items[0].bhyt_config_changed, 1)

    # ---- R5-G1-03 ----
    def test_consolidation_keeps_notes_for_single_po(self):
        src = _read("frontend/src/pages/POConsolidation.vue")
        self.assertIn("notes1", src)
        self.assertIn("!notes1.length", src)

    def test_no_contract_row_not_marked_contract(self):
        src = _read("supplycore/utils/po_dispatch.py")
        self.assertIn("r.sc_source_type = ps.UNKNOWN", src)
        sch = _read("frontend/src/schemas.js")
        self.assertIn("warnWhen: (r) => (r.sc_fc_item && r.sc_remaining_before", sch)

    def test_make_one_po_unknown_source_without_fc(self):
        from supplycore.utils import po_source as ps
        from supplycore.utils.po_dispatch import _make_one_po
        if not ps._law():
            self.skipTest("không áp Luật Đấu thầu")
        it = frappe.db.sql("""SELECT i.name, i.uom FROM `tabSC Item` i WHERE i.disabled = 0
            AND NOT EXISTS (SELECT 1 FROM `tabFC Item` f WHERE f.item_code = i.name) LIMIT 1""", as_dict=True)
        sup = frappe.db.sql("""SELECT name FROM `tabSC Supplier` WHERE disabled = 0
            AND IFNULL(sc_blacklisted, 0) = 0 LIMIT 1""") if frappe.db.has_column("SC Supplier", "sc_blacklisted") else \
            frappe.db.sql("SELECT name FROM `tabSC Supplier` WHERE disabled = 0 LIMIT 1")
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0}, "name")
        if not it or not sup or not wh:
            self.skipTest("thiếu dữ liệu")
        from frappe.utils import getdate, nowdate
        g = {"dates": [getdate(nowdate())], "lines": {(it[0].name, it[0].uom): {"qty": 1, "rate": 1000, "links": [], "fc_item": None}}}
        try:
            name = _make_one_po(sup[0][0], wh, g, set())
        except frappe.ValidationError as e:
            self.skipTest(f"không tạo được đơn thử: {e}")
        row = frappe.get_doc("SC Purchase Order", name).items[0]
        self.assertEqual(row.sc_source_type, ps.UNKNOWN)

    # ---- R5-G1-04 ----
    def test_vietnamese_messages(self):
        pr = _read("supplycore/supplycore/doctype/sc_purchase_receipt/sc_purchase_receipt.py")
        self.assertNotIn("PR đổi hàng phải là PR thường (is_return=0)", pr)
        self.assertIn("phải là phiếu nhập thường, không phải phiếu trả", pr)
        po = _read("supplycore/supplycore/doctype/sc_purchase_order/sc_purchase_order.py")
        self.assertNotIn("không tạo PR mới", po)
        self.assertIn("không lập phiếu nhập mới", po)

    def test_rate_reset_message_has_no_decimals(self):
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import _vnd
        self.assertEqual(_vnd(1400), "1.400")
        self.assertEqual(_vnd(14500.0), "14.500")
