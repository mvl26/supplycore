"""F39 — Vật tư nhiều cỡ dùng chung khối lượng hợp đồng (NT-01..NT-16).

bench --site <site> run-tests --module supplycore.tests.test_f39_multi_size

Dữ liệu tự tạo (mã vật tư, hợp đồng, đơn mua…) trong giao dịch của test, rollback ở tearDown.
Dòng găng tay phẫu thuật: 62.150 đôi, 4.500 đ đã gồm VAT 5%, bốn mã cỡ 6.5 / 7.0 / 7.5 / 8.0.
"""

import base64
import io
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.utils import contract_rows as cr
from supplycore.utils import po_source as ps

QTY, PRICE, VAT = 62150, 4500, 5
SIZES = ["6.5", "7.0", "7.5", "8.0"]


class TestF39MultiSize(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        for k, v in (("require_supplier_docs", 0), ("apply_procurement_law", 1), ("option_purchase_max_pct", 30),
                     ("fefo_strict_mode", 1), ("off_contract_annual_limit", 0)):
            frappe.db.set_single_value("SupplyCore Settings", k, v)
        frappe.local.message_log = []
        self.sup = frappe.db.sql("""SELECT name FROM `tabSC Supplier` WHERE sc_supplier_status = 'Đã duyệt' AND disabled = 0
            AND IFNULL(blacklist_flag, 0) = 0 AND IFNULL(email_id, '') != '' ORDER BY name LIMIT 1""")
        if not self.sup:
            self.skipTest("Không có NCC đã duyệt có email")
        self.sup = self.sup[0][0]
        src = frappe.db.sql("""SELECT poi.item FROM `tabSC Purchase Order Item` poi JOIN `tabSC Item` i ON i.name = poi.item
            JOIN `tabSC Purchase Order` po ON po.name = poi.parent
            WHERE po.docstatus = 1 AND i.disabled = 0 AND IFNULL(i.is_discontinued, 0) = 0
              AND IFNULL(i.is_central_procurement, 'Không') = 'Không' AND IFNULL(i.sc_is_chemical, 0) = 0
            ORDER BY po.creation DESC LIMIT 1""")
        if not src:
            self.skipTest("Không có vật tư mẫu")
        self.h = frappe.generate_hash(length=5).upper()
        self.base = self._item(src[0][0], f"_T39-GT-{self.h}", "Găng tay phẫu thuật (test F39)")
        self.other = self._item(src[0][0], f"_T39-KHAC-{self.h}", "Vật tư khác (test F39)")
        self.loose = self._item(src[0][0], f"_T39-GT-LE-{self.h}", "Găng tay không gắn dòng (test F39)")
        wh = frappe.db.sql("""SELECT w.name FROM `tabSC Warehouse` w WHERE w.is_group = 0 AND w.disabled = 0
            AND IFNULL(w.sc_is_usable, 1) = 1 AND IFNULL(w.sc_warehouse_role, 'Bình thường') = 'Bình thường'
            AND IFNULL(w.department, '') = ''
            AND IFNULL(w.sc_is_ward_cabinet, 0) = 0 ORDER BY w.name LIMIT 1""")
        if not wh:
            self.skipTest("Không có kho chính")
        self.wh = wh[0][0]
        self.fc = self._contract()
        self.row = self.fc.items[0]
        self.codes = {s.size_label: s.item_code for s in self.fc.item_sizes if s.row_key == self.row.row_key}

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ------------------------------------------------------------------ helpers
    def _item(self, src, code, name):
        d = frappe.copy_doc(frappe.get_doc("SC Item", src))
        d.item_code, d.item_name = code, name
        d.barcodes = []
        for f in ("his_code", "bhyt_code"):
            d.set(f, None)
        d.has_bhyt = 0
        d.has_batch_no = 1
        # model riêng: mã mẫu lấy từ site có thể có hãng/model/quy cách → không trùng F09-BR01 với mã gốc của site
        d.model = code
        # UX-R11-G1: vật tư mẫu của site có thể thiếu thông tin pháp lý (dữ liệu tester) → bổ sung cho mã test
        for f, v in (("registration_no", code), ("registration_type", "Số lưu hành"), ("risk_class", "A"),
                     ("device_group", "1")):
            if d.meta.has_field(f) and not d.get(f):
                d.set(f, v)
        d.insert(ignore_permissions=True)
        return d

    def _contract(self, option_pct=0, submit=True):
        fc = frappe.get_doc({"doctype": "Framework Contract", "supplier": self.sup, "contract_number": "_T39-" + self.h,
                             "contract_date": add_days(today(), -10), "valid_from": add_days(today(), -10),
                             "valid_to": add_days(today(), 300), "contract_type": "Theo đơn giá điều chỉnh",
                             "out_of_group_reason": "_T F39",
                             "items": [{"item_code": self.base.name, "uom": self.base.uom, "contract_qty": QTY,
                                        "unit_price": PRICE, "vat_pct": VAT, "option_pct": option_pct},
                                       # dòng giá trị lớn: kiểm khối lượng theo dòng không bị che bởi trần giá trị hợp đồng
                                       {"item_code": self.other.name, "uom": self.other.uom, "contract_qty": 1000,
                                        "unit_price": 1_000_000, "vat_pct": VAT}]})
        fc.insert()
        made = cr.make_size_items(fc.name, fc.items[0].name, [{"size_label": s, "mfr_code": f"MFR-{s}"} for s in SIZES])
        for m in made:
            fc.append("item_sizes", {"row_ref": "1", "item_code": m["item_code"], "size_label": m["size_label"],
                                     "mfr_code": m["mfr_code"]})
        fc.save()
        if submit:
            fc.submit()
        return fc

    def _copy(self, prefix):
        """Hợp đồng nháp mới cùng dòng (chưa khai cỡ)."""
        fc = frappe.copy_doc(self.fc)
        fc.contract_number = prefix + self.h
        fc.docstatus, fc.amended_from, fc.approval_stage, fc.approval_status = 0, None, "Draft", "Nháp"
        fc.item_sizes = []
        return fc

    def _po(self, lines, submit=False, use_option=0):
        po = frappe.get_doc({"doctype": "SC Purchase Order", "supplier": self.sup, "transaction_date": today(),
                             "schedule_date": add_days(today(), 5), "to_warehouse": self.wh,
                             "items": [{"item": self.codes.get(k, k), "qty": q, "uom": self.base.uom, "rate": 1,
                                        "warehouse": self.wh, "sc_use_option": use_option} for k, q in lines]})
        po.insert()
        if submit:
            po.submit()
        return po

    def _left(self):
        ps.recalc_fc(self.fc.name)
        return flt(frappe.db.get_value("FC Item", self.row.name, "remaining_qty"))

    def _nt02(self):
        return self._po([("6.5", 2000), ("7.0", 8000), ("7.5", 5000)], submit=True)

    def _receipt(self, item, batch, qty, expiry, rate=4285.71):
        if not frappe.db.exists("SC Batch", batch):
            frappe.get_doc({"doctype": "SC Batch", "batch_id": batch, "item": item, "expiry_date": expiry,
                            "supplier": self.sup}).insert(ignore_permissions=True)
            frappe.db.set_value("SC Batch", batch, {"qc_status": "Accepted", "sc_batch_status": "Khả dụng"})
        se = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Receipt", "to_warehouse": self.wh,
                             "posting_date": today(), "items": [{"item": item, "uom": self.base.uom, "qty": qty,
                                                                 "valuation_rate": rate, "batch": batch}]})
        se.insert(ignore_permissions=True)
        se.submit()
        return se

    # ------------------------------------------------------------------ NT
    def test_f39_nt01_row_value_not_multiplied(self):
        self.assertEqual(len(self.codes), 4)
        self.assertEqual(flt(self.row.total_amount), 279_675_000)
        self.assertEqual(flt(self.fc.total_value), 279_675_000 + 1_000_000_000)
        self.assertEqual(flt(self.row.contract_qty), QTY)
        self.assertEqual(sorted(cr.row_items(self.row.name)), sorted([self.base.name] + list(self.codes.values())))
        self.assertTrue(frappe.db.get_value("FC Item", self.row.name, "sizes_summary").startswith("4 cỡ"))
        # mã cỡ kế thừa nhóm hàng, ĐVT, hãng, xuất xứ của mã gốc
        for code in self.codes.values():
            it = frappe.db.get_value("SC Item", code, ["item_group", "uom", "manufacturer", "country_of_origin"], as_dict=True)
            self.assertEqual((it.item_group, it.uom, it.manufacturer, it.country_of_origin),
                             (self.base.item_group, self.base.uom, self.base.manufacturer, self.base.country_of_origin))

    def test_f39_nt02_order_sizes_share_qty(self):
        po = self._nt02()
        self.assertEqual(flt(po.grand_total) if po.meta.has_field("grand_total") else sum(flt(r.amount) for r in po.items),
                         67_500_000)
        self.assertEqual(sum(flt(r.amount) for r in po.items), 67_500_000)
        for r in po.items:
            self.assertEqual(r.sc_fc_item, self.row.name)
            self.assertEqual(flt(r.rate), PRICE)
            self.assertIn(r.sc_size_label, SIZES)
        self.assertEqual(self._left(), 47_150)
        self.assertEqual(flt(frappe.db.get_value("FC Item", self.row.name, "ordered_qty")), 15_000)
        # "Còn lại chung" cho giao diện
        s = cr.row_summary(item=self.codes["8.0"], supplier=self.sup)
        self.assertEqual(s.fc_item, self.row.name)
        self.assertEqual(flt(s.remaining_qty), 47_150)
        self.assertEqual(s.size_label, "8.0")
        self.assertEqual({x["item_code"]: x["ordered"] for x in s.sizes}[self.codes["7.0"]], 8000)

    def test_f39_nt03_block_over_then_exact(self):
        self._nt02()
        with self.assertRaises(frappe.ValidationError) as cm:
            self._po([("8.0", 47_151)])
        msg = str(cm.exception)
        self.assertIn("47.150", msg)
        self.assertIn(self.fc.contract_number, msg)
        po = self._po([("8.0", 47_150)], submit=True)
        self.assertEqual(po.docstatus, 1)
        self.assertEqual(self._left(), 0)

    def test_f39_nt04_one_po_total_over(self):
        with self.assertRaises(frappe.ValidationError) as cm:
            self._po([("7.0", 30_000), ("7.5", 32_151)])
        msg = str(cm.exception)
        self.assertIn("62.151", msg)
        self.assertIn("62.150", msg)
        self.assertIn("cỡ 7.0", msg)  # NT-05 thông báo: số đang đặt theo từng cỡ
        self.assertIn("cỡ 7.5", msg)

    def test_f39_nt05_concurrent_release_one_wins(self):
        a = self._po([("7.0", 40_000)])
        b = self._po([("7.5", 40_000)])
        calls = []
        real = ps.lock_fc_rows

        def spy(names):
            calls.append(sorted(names))
            return real(names)

        with patch.object(ps, "lock_fc_rows", side_effect=spy):
            a.submit()
            self.assertIn([self.row.name], calls)  # khóa dòng hợp đồng (FOR UPDATE) khi phát hành
            b.reload()
            with self.assertRaises(frappe.ValidationError) as cm:
                b.submit()
        self.assertIn("22.150", str(cm.exception))
        self.assertEqual(frappe.db.get_value("SC Purchase Order", b.name, "docstatus"), 0)
        # đọc SL đã đặt bằng locking read
        with patch.object(frappe.db, "sql", wraps=frappe.db.sql) as m:
            ps.ordered_elsewhere(self.row.name, lock=True)
            self.assertIn("LOCK IN SHARE MODE", m.call_args[0][0])

    def test_f39_nt06_close_undelivered_returns_qty(self):
        po = self._nt02()
        line = next(r for r in po.items if r.item == self.codes["7.0"])
        frappe.db.set_value("SC Purchase Order Item", line.name, "sc_closed_qty", 500)
        ps.on_po_change(frappe.get_doc("SC Purchase Order", po.name))
        self.assertEqual(self._left(), 47_650)
        self._po([("8.0", 47_650)], submit=True)
        self.assertEqual(self._left(), 0)

    def test_f39_nt07_cancel_returns_all(self):
        po = self._nt02()
        self.assertEqual(self._left(), 47_150)
        po.reload()
        po.cancel()
        self.assertEqual(self._left(), QTY)

    def test_f39_nt08_unlinked_code_no_contract_source(self):
        po = self._po([(self.loose.name, 10)])
        r = po.items[0]
        self.assertFalse(r.sc_fc_item)
        self.assertFalse(r.sc_framework_contract)
        with self.assertRaises(frappe.ValidationError) as cm:
            ps.before_submit_po(po)
        self.assertIn("Khẩn cấp", str(cm.exception))

    def test_f39_nt09_size_in_two_rows(self):
        fc = self._copy("_T39B-")
        fc.append("item_sizes", {"row_ref": "1", "item_code": self.codes["7.0"], "size_label": "7.0"})
        fc.append("item_sizes", {"row_ref": "2", "item_code": self.codes["7.0"], "size_label": "7.0"})
        with self.assertRaises(frappe.ValidationError) as cm:
            fc.insert()
        msg = str(cm.exception)
        self.assertIn(self.codes["7.0"], msg)
        self.assertIn("dòng 1", msg)
        self.assertIn("dòng 2", msg)
        # mã cỡ trùng mã gốc của dòng khác cũng bị chặn
        fc2 = self._copy("_T39C-")
        fc2.append("item_sizes", {"row_ref": "1", "item_code": self.other.name})
        with self.assertRaises(frappe.ValidationError):
            fc2.insert()

    def test_f39_nt09b_size_rules_uom_group(self):
        fc = self._copy("_T39D-")
        bad = frappe.db.get_value("SC Item", {"uom": ["!=", self.base.uom], "disabled": 0}, "name")
        if not bad:
            self.skipTest("Không có vật tư khác ĐVT")
        fc.append("item_sizes", {"row_ref": "1", "item_code": bad})
        with self.assertRaises(frappe.ValidationError) as cm:
            fc.insert()
        self.assertIn("ĐVT", str(cm.exception))

    def test_f39_nt10_fefo_per_size(self):
        b65, b70 = f"_T39-L65-{self.h}", f"_T39-L70-{self.h}"
        self._receipt(self.codes["6.5"], b65, 50, add_days(today(), 220))
        self._receipt(self.codes["7.0"], b70, 50, add_days(today(), 400))
        from supplycore.api.frontend import pd_item_autofetch
        got = pd_item_autofetch(self.codes["7.0"], self.wh)
        self.assertEqual(got.get("batch") or got.get("batch_no"), b70)
        se = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Issue", "from_warehouse": self.wh,
                             "posting_date": today(), "items": [{"item": self.codes["7.0"], "uom": self.base.uom, "qty": 5,
                                                                 "batch": b70}]})
        se.insert(ignore_permissions=True)  # không đòi bỏ qua FEFO dù lô cỡ 6.5 hạn sớm hơn
        self.assertFalse(any(r.fefo_override for r in se.items))

    def test_f39_nt11_invoice_vat_from_contract_row(self):
        pi = self._nt11_invoice()
        self.assertEqual(flt(pi.vat_rate), 5)
        self.assertEqual(flt(pi.items[0].rate), 4285.71)
        self.assertEqual(flt(pi.subtotal), 34_285_680)
        self.assertEqual(flt(pi.vat_amount), 1_714_284)
        self.assertEqual(flt(pi.grand_total), 35_999_964)
        self.assertTrue(pi._prices_include_vat())

    def test_f39_line_vat_merge_with_r9(self):
        """Gộp F39 + UX-R9-G3-02: hóa đơn tính VAT theo dòng — dòng chưa có thuế suất lấy theo dòng hợp đồng (mã cỡ dùng
        thuế suất dòng chung); dòng đã có thuế suất (HĐĐT / nhập tay) giữ nguyên thuế suất trên dòng."""
        pi = self._nt11_invoice()
        pi.sc_vat_by_line = 1
        pi.items[0].vat_rate = None
        pi.save(ignore_permissions=True)
        self.assertEqual(flt(pi.items[0].vat_rate), 5)
        self.assertEqual(flt(pi.vat_amount), round(flt(pi.items[0].amount) * 5 / 100))
        pi.items[0].vat_rate = 10
        pi.save(ignore_permissions=True)
        self.assertEqual(flt(pi.items[0].vat_rate), 10)
        self.assertEqual(flt(pi.vat_amount), round(flt(pi.items[0].amount) * 10 / 100))

    def _nt11_invoice(self):
        po = self._nt02()
        from supplycore.supplycore.doctype.sc_purchase_order.sc_purchase_order import build_pr_from_po
        pr = build_pr_from_po(po.name)
        pr.items = [r for r in pr.items if r.item == self.codes["7.0"]]
        r = pr.items[0]
        r.qty, r.batch_no, r.expiry_date = 8000, f"_T39-PR-{self.h}", add_days(today(), 500)
        frappe.get_doc({"doctype": "SC Batch", "batch_id": r.batch_no, "item": r.item, "expiry_date": r.expiry_date,
                        "supplier": self.sup}).insert(ignore_permissions=True)
        pr.qc_required = 0
        pr.flags.ignore_permissions = True
        pr.insert()
        # phiếu nhập coi như đã ghi sổ, KCS đạt (test chỉ kiểm cách lập hóa đơn)
        frappe.db.set_value("SC Purchase Receipt", pr.name, {"docstatus": 1, "qc_status": "Accepted"})
        frappe.db.sql("UPDATE `tabSC Purchase Receipt Item` SET docstatus = 1 WHERE parent = %s", pr.name)
        self.assertEqual(cr.po_line_vat(r.po_item_ref), 5)
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import make_invoice_from_pr
        return frappe.get_doc("SC Purchase Invoice", make_invoice_from_pr(pr.name))

    def _amend(self, typ, lines, **kw):
        d = frappe.get_doc({"doctype": "SC Contract Amendment", "framework_contract": self.fc.name, "amendment_no": "PL-" + self.h,
                            "amendment_type": typ, "reason": "test F39", "lines": lines, **kw})
        d.insert()
        d.submit()
        return d

    def test_f39_nt12_amend_qty_below_ordered_all_sizes(self):
        self._nt02()
        with self.assertRaises(frappe.ValidationError) as cm:
            self._amend("Đổi số lượng", [{"fc_item": self.row.name, "new_value": 14_000}])
        self.assertIn("15000", str(cm.exception).replace(".", ""))
        self._amend("Đổi số lượng", [{"fc_item": self.row.name, "new_value": 15_000}])
        self.assertEqual(flt(frappe.db.get_value("FC Item", self.row.name, "contract_qty")), 15_000)

    def test_f39_nt12b_amend_qty_cap_option(self):
        with self.assertRaises(frappe.ValidationError):  # tạm: không vượt SL gốc × (1 + tùy chọn %) — tùy chọn 0%
            self._amend("Đổi số lượng", [{"fc_item": self.row.name, "new_value": QTY + 1}])

    def test_f39_nt13_amend_price_all_sizes(self):
        old = self._nt02()
        self._amend("Đổi giá", [{"fc_item": self.row.name, "new_value": 4400}])
        new = self._po([("8.0", 100), ("6.5", 100)])
        self.assertEqual({flt(r.rate) for r in new.items}, {4400})
        self.assertEqual({flt(r.rate) for r in frappe.get_doc("SC Purchase Order", old.name).items}, {PRICE})

    def test_f39_nt14_option_shared_needs_director(self):
        frappe.db.set_value("FC Item", self.row.name, "option_pct", 30)
        self._po([("6.5", 30_000), ("7.0", 32_150)], submit=True)
        cap = QTY * 30 / 100
        self.assertEqual(cap, 18_645)
        with self.assertRaises(frappe.ValidationError):
            self._po([("8.0", 18_646)], use_option=1)
        po = self._po([("8.0", 10_000), ("7.5", 8_645)], use_option=1)
        self.assertEqual(sum(flt(r.sc_option_qty) for r in po.items), 18_645)
        self.assertEqual(po.sc_requires_executive, 1)
        po.submit()
        self.assertEqual(flt(frappe.db.get_value("FC Item", self.row.name, "option_qty_used")), 18_645)

    def test_f39_nt15_legacy_rows_unchanged(self):
        # Không so với số liệu hợp đồng có sẵn trên site (đã tính bằng code cũ / do tester tạo) — dựng dòng "cũ" ngay trong test.
        self.assertFalse(frappe.db.sql("SELECT 1 FROM `tabFC Item` WHERE IFNULL(row_key, '') = '' LIMIT 1"))
        other = next(r for r in self.fc.items if r.item_code == self.other.name)
        self.assertFalse(cr.is_multi_size(other.name))
        # dòng không khai cỡ: mã của dòng là mã duy nhất, tra cứu như cũ
        self.assertEqual(cr.row_items(other.name), [self.other.name])
        self.assertEqual(cr.find_row(self.fc.name, self.other.name), other.name)
        po = self._po([(self.other.name, 40)], submit=True)
        self.assertEqual(po.items[0].sc_fc_item, other.name)
        # đơn cũ (trước F39) không có sc_fc_item → cộng theo hợp đồng + mã của dòng
        frappe.db.set_value("SC Purchase Order Item", po.items[0].name, "sc_fc_item", None, update_modified=False)
        frappe.db.set_value("SC Purchase Order", po.name, "framework_contract", self.fc.name, update_modified=False)
        f = ["ordered_qty", "qty_received", "remaining_qty", "option_qty_used"]
        ps.recalc_fc(self.fc.name)
        before = frappe.db.get_value("FC Item", other.name, f, as_dict=True)
        self.assertEqual(flt(before.ordered_qty), 40)
        self.assertEqual(flt(before.remaining_qty), 1000 - 40)
        self.assertEqual(flt(before.qty_received), 0)
        self.assertEqual(flt(before.option_qty_used), 0)
        ps.recalc_fc(self.fc.name)  # tính lại nhiều lần không đổi số
        after = frappe.db.get_value("FC Item", other.name, f, as_dict=True)
        for k in f:
            self.assertAlmostEqual(flt(before[k]), flt(after[k]), places=6, msg=k)
        # dòng nhiều cỡ không bị cộng nhầm đơn của dòng khác
        self.assertEqual(self._left(), QTY)

    def test_f39_nt16_stocktake_sizes_separate(self):
        self._receipt(self.codes["7.0"], f"_T39-K70-{self.h}", 100, add_days(today(), 300))
        self._receipt(self.codes["7.5"], f"_T39-K75-{self.h}", 100, add_days(today(), 300))
        cs = frappe.get_doc({"doctype": "SC Inventory Count Sheet", "count_date": today(), "warehouse": self.wh,
                             "count_scope": frappe.get_meta("SC Inventory Count Sheet").get_field("count_scope").options.split("\n")[0]
                             or "Toàn bộ",
                             "items": [{"item": self.codes["7.0"], "uom": self.base.uom, "batch": f"_T39-K70-{self.h}",
                                        "actual_qty": 90, "is_counted": 1},
                                       {"item": self.codes["7.5"], "uom": self.base.uom, "batch": f"_T39-K75-{self.h}",
                                        "actual_qty": 110, "is_counted": 1}]})
        cs.insert(ignore_permissions=True)
        diffs = {r.item: flt(r.difference) for r in cs.items}
        self.assertEqual(diffs[self.codes["7.0"]], -10)
        self.assertEqual(diffs[self.codes["7.5"]], 10)
        self.assertEqual(cs.mismatched_items, 2)

    # ------------------------------------------------------------------ chức năng phụ
    def test_f39_add_size_amendment(self):
        new = cr.make_size_items(self.fc.name, self.row.name, [{"size_label": "8.5"}])[0]["item_code"]
        self._amend("Thêm cỡ", [{"fc_item": self.row.name, "new_item": new, "size_label": "8.5"}])
        self.assertIn(new, cr.row_items(self.row.name))
        self.assertEqual(flt(frappe.db.get_value("FC Item", self.row.name, "contract_qty")), QTY)  # không đổi khối lượng
        po = self._po([(new, 10)])
        self.assertEqual(po.items[0].sc_fc_item, self.row.name)
        with self.assertRaises(frappe.ValidationError):  # thêm lại mã đã có → trùng
            self._amend("Thêm cỡ", [{"fc_item": self.row.name, "new_item": self.codes["7.0"]}])

    def test_f39_make_size_items_attach_from_text(self):
        fc = self._copy("_T39F-")
        fc.insert()
        res = cr.make_size_items(fc.name, sizes="9.0 | MFR-9, 9.5", row=1, attach=1)
        self.assertEqual(res["attached"], 2)
        fc.reload()
        self.assertEqual({s.item_code for s in fc.item_sizes}, {f"{self.base.name}-9.0", f"{self.base.name}-9.5"})
        self.assertEqual({s.row_key for s in fc.item_sizes}, {fc.items[0].row_key})
        self.assertEqual(frappe.db.get_value("SC Item", f"{self.base.name}-9.0", "model"), "MFR-9")

    def test_f39_copy_reg_no(self):
        frappe.db.set_value("FC Item", self.row.name, "reg_no", "SLH-TEST-39")
        out = cr.copy_reg_no(self.fc.name, self.row.name)
        self.assertEqual(out["count"], 4)
        for c in self.codes.values():
            self.assertEqual(frappe.db.get_value("SC Item", c, "registration_no"), "SLH-TEST-39")

    def test_f39_contract_execution_tree_and_alert(self):
        self._nt02()
        rows = [r for r in ps.contract_execution(self.fc.name) if r.fc_item == self.row.name]
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r.is_multi_size, 1)
        by = {s.item_code: s for s in r.sizes}
        self.assertEqual(by[self.codes["7.0"]].ordered_qty, 8000)
        self.assertEqual(by[self.codes["8.0"]].ordered_qty, 0)
        self.assertEqual(flt(r.ordered_qty), 15000)
        # cảnh báo sắp hết tính một lần cho cả dòng
        self._po([("8.0", 40_000)], submit=True)
        frappe.db.delete("SC Alert", {"alert_type": "contract_expiry", "reference_name": self.fc.name})
        ps.contract_low_alerts()
        msg = frappe.db.get_value("SC Alert", {"alert_type": "contract_expiry", "reference_name": self.fc.name}, "message")
        self.assertIn("1 vật tư", msg)
        self.assertIn(self.base.name, msg)

    def test_f39_mr_and_dispatch_use_row(self):
        from supplycore.utils.po_dispatch import fc_remaining
        self._nt02()
        self.assertEqual(fc_remaining(self.fc.name, self.codes["8.0"]), 47_150)
        mr = frappe.get_doc({"doctype": "SC Material Request", "request_type": "Purchase", "transaction_date": today(),
                             "schedule_date": add_days(today(), 7), "warehouse": self.wh,
                             "items": [{"item": self.codes["8.0"], "uom": self.base.uom, "qty": 100,
                                        "framework_contract": self.fc.name, "schedule_date": add_days(today(), 7)}]})
        mr.insert(ignore_permissions=True)
        r = mr.items[0]
        self.assertEqual(flt(r.estimated_unit_cost), PRICE)
        self.assertEqual(r.sc_fc_item, self.row.name)
        self.assertEqual(flt(r.sc_fc_remaining), 47_150)
        self.assertEqual(r.sc_size_label, "8.0")
        from supplycore.api.frontend import contract_items, framework_contracts_for_item
        self.assertIn(self.codes["6.5"], contract_items(self.fc.name))
        self.assertIn(self.fc.name, framework_contracts_for_item(self.codes["6.5"]))
        from supplycore.utils.dept_forecast import est_rate
        self.assertEqual(est_rate(self.codes["7.5"]), PRICE)
        fc = frappe.get_doc("Framework Contract", self.fc.name)
        self.assertEqual(fc.get_item_unit_price(self.codes["7.5"]), PRICE)
        self.assertEqual(fc.get_item_remaining_qty(self.codes["7.5"]), 47_150)

    def test_f39_row_key_stable_on_reorder(self):
        fc = self._copy("_T39E-")
        for s in SIZES[:2]:
            fc.append("item_sizes", {"row_ref": "1", "item_code": self.codes[s], "size_label": s})
        fc.insert()
        key = fc.items[0].row_key
        fc.items.reverse()
        for i, r in enumerate(fc.items, 1):
            r.idx = i
        fc.save()
        fc.reload()
        row = next(r for r in fc.items if r.item_code == self.base.name)
        self.assertEqual(row.row_key, key)
        self.assertEqual({s.row_ref for s in fc.item_sizes}, {str(row.idx)})

    def test_f39_excel_round_trip(self):
        from supplycore.api import voucher_io as vio
        out = vio.export_voucher("Framework Contract", filters={"name": self.fc.name})
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(base64.b64decode(out["content_b64"])), data_only=True)
        self.assertIn("Cỡ", wb.sheetnames)
        rows = list(wb["Cỡ"].iter_rows(values_only=True))
        self.assertEqual(rows[1][:3], ("parent", "row_ref", "item_code"))
        self.assertEqual(len(rows) - 2, 4)
        self.assertIn("vat_pct", list(wb["Vật tư"].iter_rows(values_only=True))[1])
        # nhập: tạo hợp đồng mới từ file (đổi mã HĐ, số HĐ) — sheet Cỡ gắn theo STT dòng
        ws_p, ws_i, ws_s = wb["Hợp đồng"], wb["Vật tư"], wb["Cỡ"]
        hdr = [c.value for c in ws_p[2]]
        for row in ws_p.iter_rows(min_row=3):
            row[hdr.index("name")].value = "NEW1"
            row[hdr.index("contract_number")].value = "_T39X-" + self.h
        for ws in (ws_i, ws_s):
            for row in ws.iter_rows(min_row=3):
                row[0].value = "NEW1"
        buf = io.BytesIO()
        wb.save(buf)
        b64 = base64.b64encode(buf.getvalue()).decode()
        dry = vio.import_voucher("Framework Contract", b64, dry_run=1)
        self.assertEqual(dry["errors"], [])
        with patch.object(frappe.db, "commit", lambda *a, **k: None):
            res = vio.import_voucher("Framework Contract", b64, dry_run=0)
        self.assertEqual(res["errors"], [])
        name = res["preview"][0]["name"]
        new = frappe.get_doc("Framework Contract", name)
        self.assertEqual(len(new.item_sizes), 4)
        r1 = next(r for r in new.items if r.item_code == self.base.name)
        self.assertEqual({s.row_key for s in new.item_sizes}, {r1.row_key})
        self.assertEqual(flt(r1.vat_pct), VAT)

    def test_f39_award_sizes_to_contract(self):
        aw = frappe.new_doc("SC Award Decision")
        if not aw.meta.has_field("award_sizes"):
            self.skipTest("Thiếu bảng cỡ")
        aw.update({"decision_no": "_T39-QD-" + self.h, "decision_date": today(), "is_migrated": 1,
                   "signed_by": "Giám đốc", "attachment": "/private/files/_t39_qd.pdf",
                   "awards": [{"lot_no": "7", "supplier": self.sup, "item": self.base.name, "uom": self.base.uom,
                               "qty": QTY, "rate": PRICE, "vat_pct": VAT}]})
        for s in SIZES[:2]:
            aw.append("award_sizes", {"row_ref": "7", "item_code": self.codes[s], "size_label": s})
        with patch("supplycore.utils.award._law", return_value=False):
            aw.insert(ignore_permissions=True)
            self.assertEqual({s.row_key for s in aw.award_sizes}, {aw.awards[0].row_key})
            aw.submit()
            from supplycore.utils.award import make_contracts
            fcs = make_contracts(aw)
        fc = frappe.get_doc("Framework Contract", fcs[0])
        self.assertEqual(len(fc.item_sizes), 2)
        self.assertEqual({s.row_key for s in fc.item_sizes}, {fc.items[0].row_key})

    def test_f39_convert_stock_to_sizes(self):
        lot = f"_T39-CHUNG-{self.h}"
        self._receipt(self.base.name, lot, 100, add_days(today(), 365), rate=4285.71)
        from supplycore.utils.size_stock import convert_to_sizes
        res = convert_to_sizes(self.base.name, self.wh, [{"batch": lot, "target_item": self.codes["7.0"], "qty": 60},
                                                        {"batch": lot, "target_item": self.codes["7.5"], "qty": 30}])
        convert_to_sizes(self.base.name, self.wh, f"{lot} | {self.codes['7.5']} | 10")  # nhập tay trên giao diện
        q = lambda item, b: flt(frappe.db.sql("""SELECT SUM(qty_change) FROM `tabSC Stock Ledger Entry` WHERE is_cancelled = 0
            AND item = %s AND warehouse = %s AND batch = %s""", (item, self.wh, b))[0][0])
        self.assertEqual(q(self.base.name, lot), 0)
        t70 = next(l["target_batch"] for l in res["lines"] if l["target_item"] == self.codes["7.0"])
        self.assertEqual(t70, f"{lot}-7.0")
        self.assertEqual(q(self.codes["7.0"], t70), 60)
        self.assertEqual(frappe.db.get_value("SC Batch", t70, "expiry_date"), frappe.db.get_value("SC Batch", lot, "expiry_date"))
        val = lambda vt: flt(frappe.db.sql("""SELECT SUM(qty_change * valuation_rate) FROM `tabSC Stock Ledger Entry`
            WHERE voucher_no = %s AND is_cancelled = 0""", res[vt])[0][0])
        self.assertAlmostEqual(val("issue") + val("receipt"), 0, places=2)  # giữ giá trị
        frappe.set_user("Guest")
        with self.assertRaises(frappe.PermissionError):
            convert_to_sizes(self.base.name, self.wh, [{"batch": lot, "target_item": self.codes["8.0"], "qty": 1}])
