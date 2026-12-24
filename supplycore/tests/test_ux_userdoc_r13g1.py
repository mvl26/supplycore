"""Retest lượt 13 — G1: mua thêm % không ăn vào "đã dùng" hạn mức gốc (R13-G1-02), peek còn nhãn / ô 0 (R13-G1-03),
nút "Tạo mã cỡ" theo quyền tạo SC Item (R13-G1-05), phiếu nhập theo SL NCC xác nhận (R13-G1-06), thẻ tiền trang HĐ
(R13-G1-07), mẫu in Yêu cầu vật tư (C-04).
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_r13g1"""

import os
import re

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.utils import po_source as ps

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONT = os.path.join(os.path.dirname(APP), "frontend", "src")


def _read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


class TestR13G1(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.set_single_value("SupplyCore Settings", "require_supplier_docs", 0)
        self.sup = frappe.db.get_value("SC Supplier", {"sc_supplier_status": "Đã duyệt", "disabled": 0, "blacklist_flag": 0})
        if not self.sup:
            self.skipTest("Không có NCC đã duyệt")
        self.group = frappe.db.get_value("SC Item Group", {"is_group": 0}) or frappe.db.get_value("SC Item Group", {})
        self.uom = frappe.db.get_value("SC UOM", {}) or "Cái"
        self.a, self.b = (self._item(k) for k in ("A", "B"))
        fc = frappe.get_doc({"doctype": "Framework Contract", "supplier": self.sup,
                             "contract_number": "_T-R13G1-" + frappe.generate_hash(length=5),
                             "contract_date": add_days(today(), -10), "valid_from": add_days(today(), -10),
                             "valid_to": add_days(today(), 300), "contract_type": "Theo đơn giá điều chỉnh",
                             "out_of_group_reason": "_T R13G1",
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
        return frappe.get_doc({"doctype": "SC Item", "item_code": f"_T-R13G1-{k}-" + frappe.generate_hash(length=5),
                               "item_name": f"Vật tư thử R13G1 {k}", "item_group": self.group, "uom": self.uom,
                               "item_type": "Vật tư khác"}).insert().name

    def _po(self, lines, submit=True, option=False):
        po = frappe.get_doc({"doctype": "SC Purchase Order", "supplier": self.sup, "transaction_date": today(),
                             "schedule_date": add_days(today(), 5), "to_warehouse": self.wh,
                             "items": [{"item": i, "qty": q, "uom": self.uom, "rate": 1, "warehouse": self.wh,
                                        "sc_use_option": 1 if option else 0} for i, q in lines]})
        po.insert()
        if submit:
            po.submit()
        return po

    # R13-G1-02: phần mua thêm % không cộng vào "đã dùng" / không làm âm "còn lại" của hạn mức gốc
    def test_option_value_separate_from_base(self):
        self._po([(self.a, 100), (self.b, 50)])
        self._po([(self.a, 5)], option=True)
        ps.recalc_fc(self.fc.name)
        v = frappe.db.get_value("Framework Contract", self.fc.name,
                                ["total_value", "used_value", "remaining_value", "option_used_value"], as_dict=True)
        self.assertAlmostEqual(flt(v.total_value), 1070000, delta=1)
        self.assertAlmostEqual(flt(v.used_value), 1070000, delta=1)  # 100% hạn mức gốc, không 104,7%
        self.assertAlmostEqual(flt(v.option_used_value), 50000, delta=1)
        self.assertGreaterEqual(flt(v.remaining_value), -0.5)
        self.assertAlmostEqual(flt(v.remaining_value), 0, delta=1)
        # lưu lại hợp đồng (validate → _compute_totals) cũng không làm âm
        fc = frappe.get_doc("Framework Contract", self.fc.name)
        fc._compute_totals()
        self.assertAlmostEqual(flt(fc.remaining_value), 0, delta=1)
        # peek "Còn lại khả dụng" cùng số
        from supplycore.api.peek import peek
        f = {x["field"]: x["display"] for x in peek("Framework Contract", self.fc.name, 12)["fields"]}
        self.assertEqual(f.get("remaining_value"), "0 ₫")
        # còn phần tùy chọn: đơn tùy chọn thứ hai vẫn đặt được, đơn thường bị chặn như cũ
        self.assertEqual(self._po([(self.a, 5)], option=True).docstatus, 1)
        with self.assertRaises(frappe.ValidationError):
            self._po([(self.b, 1)])

    def test_base_used_without_option(self):
        self._po([(self.a, 40)])
        ps.recalc_fc(self.fc.name)
        v = frappe.db.get_value("Framework Contract", self.fc.name, ["used_value", "remaining_value", "option_used_value"], as_dict=True)
        self.assertAlmostEqual(flt(v.used_value), 400000, delta=1)
        self.assertAlmostEqual(flt(v.remaining_value), 670000, delta=1)
        self.assertEqual(flt(v.option_used_value), 0)

    # R13-G1-03: nhãn kỹ thuật / tên loại chứng từ tiếng Anh, ô số 0 vô nghĩa trong peek
    def test_peek_labels_and_zero_fields(self):
        from supplycore.api import peek as P
        self.assertEqual(frappe.get_meta("SC Stock Entry").get_label("posting_date"), "Ngày ghi sổ")
        self.assertNotIn("stock UOM", frappe.get_meta("SC Item").get_label("uom") or "")
        fcm = frappe.get_meta("Framework Contract")
        self.assertNotIn("PO submitted", fcm.get_label("used_value"))
        self.assertNotIn("RO Approved", fcm.get_label("committed_value"))
        self.assertEqual(P._DT_WORDS_RE.sub(lambda m: P._DT_WORDS_MAP[m.group(1)], "Dispensing Request SC-DR-2026-1"),
                         "Yêu cầu cấp phát SC-DR-2026-1")
        self.assertEqual(P._EN_LABEL.get("Inspected By"), "Người kiểm tra")
        r = P.peek("Framework Contract", self.fc.name, 12)
        shown = {x["field"] for x in r["fields"]}
        self.assertNotIn("committed_value", shown)  # 0 ₫, không phải trường chính
        self.assertIn("remaining_value", shown)
        labels = " ".join(x["label"] for x in r["fields"])
        self.assertNotRegex(labels, r"PO submitted|RO Approved|\(VND\)")

    # R13-G1-05: nút "Tạo mã cỡ cho dòng" theo quyền tạo SC Item
    def test_size_action_needs_item_create(self):
        js = _read(FRONT, "actions.js")
        blk = js[js.index("contract_rows.make_size_items"):][:900]
        self.assertIn("needPerm: ['SC Item', 'create']", blk)
        panel = _read(FRONT, "components", "ActionPanel.vue")
        self.assertIn("a.needPerm", panel)
        self.assertIn("permOk(a)", panel)

    # R13-G1-06: phiếu nhập từ đơn NCC xác nhận một phần → điền SL xác nhận; nhận vượt xác nhận → cảnh báo
    def test_pr_draft_follows_partial_ack(self):
        from supplycore.utils.po_dispatch import apply_ack, PARTIAL
        from supplycore.supplycore.doctype.sc_purchase_order.sc_purchase_order import build_pr_from_po
        po = self._po([(self.a, 10), (self.b, 4)])
        po.reload()
        rows = {r.item: r.name for r in po.items}
        ack = apply_ack(po, {rows[self.a]: {"confirmed_qty": 6}, rows[self.b]: {"confirmed_qty": 0}}, source="Mua hàng ghi thay")
        self.assertEqual(ack, PARTIAL)
        pr = build_pr_from_po(po.name)
        lines = {r.item: r for r in pr.items}
        self.assertEqual(set(lines), {self.a})  # dòng NCC xác nhận 0 không điền sẵn
        self.assertEqual(flt(lines[self.a].qty), 6)
        self.assertEqual(flt(lines[self.a].po_qty), 10)  # SL đơn còn được nhận giữ nguyên (quy tắc nhận vượt đơn)
        frappe.local.message_log = []
        lines[self.a].qty = 8
        pr._warn_over_confirmed()
        msgs = " ".join(str(m) for m in frappe.local.message_log)
        self.assertIn("NCC xác nhận 6", msgs)
        frappe.local.message_log = []
        lines[self.a].qty = 6
        pr._warn_over_confirmed()
        self.assertFalse(frappe.local.message_log)

    def test_pr_draft_without_ack_unchanged(self):
        from supplycore.supplycore.doctype.sc_purchase_order.sc_purchase_order import build_pr_from_po
        po = self._po([(self.a, 10)])
        pr = build_pr_from_po(po.name)
        self.assertEqual(flt(pr.items[0].qty), 10)

    # R13-G1-07: thẻ tiền trang hợp đồng — viết tắt 2 chữ số + số đủ
    def test_fc_detail_money_cards(self):
        vue = _read(FRONT, "components", "FrameworkContractDetail.vue")
        self.assertIn("UX-R13-G1-07", vue)
        self.assertIn(':title="fmtMoney(added.value)"', vue)
        self.assertIn("{{ fmtMoney(added.value) }}", vue)
        self.assertIn("hạn mức gốc", vue)
        self.assertIn("option_used_value", vue)
        self.assertIn("đã dùng mua thêm", vue)

    # C-04: mẫu in chuẩn Yêu cầu vật tư + tạo mẫu cấu hình nhanh từ nó
    def test_material_request_print_format(self):
        pf = "PF-27 Phiếu yêu cầu vật tư"
        if not frappe.db.exists("Print Format", pf):
            frappe.reload_doc("supplycore", "print_format", "pf_27_phieu_yeu_cau_vat_tu", force=True)
        self.assertEqual(frappe.db.get_value("Print Format", pf, "doc_type"), "SC Material Request")
        from supplycore.api.print import formats
        self.assertIn(pf, formats("SC Material Request")["formats"])
        mr = frappe.get_doc({"doctype": "SC Material Request", "request_type": "Purchase", "transaction_date": today(),
                             "schedule_date": add_days(today(), 7), "warehouse": self.wh, "requested_by": "Administrator",
                             "remarks": "_T R13G1",
                             "items": [{"item": self.a, "qty": 3, "uom": self.uom, "schedule_date": add_days(today(), 7),
                                        "remarks": "ghi chú dòng"}]})
        mr.flags.ignore_mandatory = True
        mr.insert()
        html = frappe.get_print("SC Material Request", mr.name, print_format=pf)
        text = re.sub(r"<[^>]+>", " ", re.sub(r"<style.*?</style>", "", html, flags=re.S))
        for s in ("PHIẾU YÊU CẦU VẬT TƯ", "SL yêu cầu", "SL đã cấp", "Người lập", "Trưởng khoa", "Thủ kho", self.a, "ghi chú dòng"):
            self.assertIn(s, text.upper() if s.isupper() else text, s)
        from supplycore.api.print_template import new_config
        cfg = new_config("SC Material Request", pf)["doc"]
        self.assertEqual(cfg["title"], "Phiếu yêu cầu vật tư")
        self.assertEqual([s["title"] for s in cfg["signers"]], ["Người lập", "Trưởng khoa", "Thủ kho"])
        self.assertIn("qty", [c["fieldname"] for c in cfg["columns"]])
