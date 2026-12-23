"""Kịch bản BV Phụ sản Nam Định — nhóm B (HDND-B-01..14; HD-04, HD-11, HD-18, DH-20, NT-14).
bench --site <site> run-tests --module supplycore.tests.test_ux_hdnd_b

Dữ liệu tự tạo trong giao dịch của test (dựng như test F39), rollback ở tearDown."""

import base64
import io
import os
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, date_diff, flt, getdate, today

from supplycore.tests import test_f39_multi_size as f39  # module (không import lớp — tránh chạy lại test F39)
from supplycore.utils import contract_rows as cr
from supplycore.utils import po_source as ps

APP = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
FRONT = os.path.join(APP, "frontend", "src")
QTY, PRICE = 62150, 4500


def _read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


class TestHdndB(FrappeTestCase):
    # dựng dữ liệu như F39: mã gốc + 4 mã cỡ, hợp đồng 62.150 × 4.500 (dòng 1) + dòng lớn (dòng 2)
    setUp = f39.TestF39MultiSize.setUp
    _item = f39.TestF39MultiSize._item
    _contract = f39.TestF39MultiSize._contract
    _copy = f39.TestF39MultiSize._copy
    _po = f39.TestF39MultiSize._po
    _amend = f39.TestF39MultiSize._amend

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _single_row_fc(self, prefix="_HB1-", option_pct=0, **kw):
        """Hợp đồng một dòng (trần giá trị = giá trị dòng) để kiểm giá trị còn lại."""
        fc = self._copy(prefix)
        fc.items = [x for x in fc.items if x.item_code == self.base.name]
        fc.items[0].option_pct = option_pct
        fc.update(kw)
        fc.insert()
        fc.submit()
        return fc

    def _po_fc(self, fc, qty, submit=False, use_option=0, **kw):
        po = frappe.get_doc({"doctype": "SC Purchase Order", "supplier": self.sup, "transaction_date": today(),
                             "schedule_date": add_days(today(), 5), "to_warehouse": self.wh, **kw,
                             "items": [{"item": self.base.name, "qty": qty, "uom": self.base.uom, "rate": 1,
                                        "warehouse": self.wh, "sc_use_option": use_option,
                                        "sc_fc_item": fc.items[0].name, "sc_source_type": "Hợp đồng"}]})
        po.insert()
        if submit:
            po.submit()
        return po

    # ------------------------------------------------------------------ B-01 / NT-14
    def test_b01_remaining_value_same_basis_after_price_cut(self):
        fc = self._single_row_fc()
        self._po_fc(fc, 54_500, submit=True)
        d = frappe.get_doc({"doctype": "SC Contract Amendment", "framework_contract": fc.name, "amendment_no": "PL-B01-" + self.h,
                            "amendment_type": "Đổi giá", "reason": "HDND-B-01", "lines": [{"fc_item": fc.items[0].name, "new_value": 4400}]})
        d.insert()
        d.submit()
        ps.recalc_fc(fc.name)
        # còn lại = SL còn lại × giá mới (trước: total theo giá mới − đã dùng theo giá cũ = 29.230.000 → chặn)
        self.assertAlmostEqual(flt(frappe.db.get_value("Framework Contract", fc.name, "remaining_value")), 7_650 * 4400, places=0)
        cur, at_order = ps.used_at_current_price(fc.name)
        self.assertAlmostEqual(cur, 54_500 * 4400, places=0)
        self.assertAlmostEqual(at_order, 54_500 * PRICE, places=0)
        po = self._po_fc(fc, 7_650)
        self.assertEqual(flt(po.items[0].rate), 4400)
        po.submit()  # đặt được đúng phần còn lại theo giá mới
        self.assertEqual(po.docstatus, 1)
        self.assertAlmostEqual(flt(frappe.db.get_value("Framework Contract", fc.name, "remaining_value")), 0, places=0)

    # ------------------------------------------------------------------ B-02 / HD-11
    def test_b02_renewal_amendment_blocked_after_90_days(self):
        frappe.db.set_value("Framework Contract", self.fc.name, {"valid_to": add_days(today(), -176), "status": "Expired"})
        d = frappe.get_doc({"doctype": "SC Contract Amendment", "framework_contract": self.fc.name, "amendment_no": "PL-B02-" + self.h,
                            "amendment_type": "Gia hạn", "reason": "HDND-B-02", "effective_date": today(),
                            "new_end_date": add_days(today(), 190)})
        with self.assertRaises(frappe.ValidationError) as cm:
            d.insert()
        self.assertIn("quá 90 ngày", str(cm.exception))
        self.assertIn(getdate(add_days(today(), -176)).strftime("%d/%m/%Y"), str(cm.exception))  # B-14: dd/mm/yyyy
        # hết hạn 30 ngày (≤ 90): vẫn gia hạn được (chỉ cảnh báo)
        frappe.db.set_value("Framework Contract", self.fc.name, "valid_to", add_days(today(), -30))
        d2 = frappe.get_doc({"doctype": "SC Contract Amendment", "framework_contract": self.fc.name, "amendment_no": "PL-B02b-" + self.h,
                             "amendment_type": "Gia hạn", "reason": "HDND-B-02", "effective_date": today(),
                             "new_end_date": add_days(today(), 190)})
        d2.insert()
        self.assertTrue(d2.name)

    def test_b14_renewal_date_message_ddmmyyyy(self):
        vt = frappe.db.get_value("Framework Contract", self.fc.name, "valid_to")
        d = frappe.get_doc({"doctype": "SC Contract Amendment", "framework_contract": self.fc.name, "amendment_no": "PL-B14-" + self.h,
                            "amendment_type": "Gia hạn", "reason": "HDND-B-14", "effective_date": today(),
                            "new_end_date": add_days(vt, -1)})
        with self.assertRaises(frappe.ValidationError) as cm:
            d.insert()
        self.assertIn(getdate(vt).strftime("%d/%m/%Y"), str(cm.exception))

    # ------------------------------------------------------------------ B-03 / HD-04
    def test_b03_import_dry_run_collects_all_row_errors(self):
        from supplycore.api import voucher_io as vio
        from openpyxl import load_workbook
        if not frappe.db.exists("SC UOM", "_HB Thùng"):
            frappe.get_doc({"doctype": "SC UOM", "uom_name": "_HB Thùng"}).insert(ignore_permissions=True)
        out = vio.export_voucher("Framework Contract", filters={"name": self.fc.name})

        def book(contract_number, broken):
            wb = load_workbook(io.BytesIO(base64.b64decode(out["content_b64"])), data_only=True)
            ws_p, ws_i = wb["Hợp đồng"], wb["Vật tư"]
            if "Cỡ" in wb.sheetnames:
                del wb["Cỡ"]
            hp = [c.value for c in ws_p[2]]
            for row in ws_p.iter_rows(min_row=3):
                row[hp.index("name")].value = "NEWB"
                row[hp.index("contract_number")].value = contract_number
            hi = [c.value for c in ws_i[2]]
            rows = list(ws_i.iter_rows(min_row=3))
            for row in rows:
                row[0].value = "NEWB"
            if broken:
                rows[0][hi.index("contract_qty")].value = 0  # SL 0
                rows[1][hi.index("uom")].value = "_HB Thùng"  # ĐVT không thuộc vật tư
                dup = [c.value for c in rows[1]]
                dup[hi.index("uom")] = self.other.uom
                ws_i.append(dup)  # trùng dòng
                bad = list(dup)
                bad[hi.index("item_code")] = "_HB-KHONG-CO-" + self.h
                ws_i.append(bad)  # mã không tồn tại
            buf = io.BytesIO()
            wb.save(buf)
            return base64.b64encode(buf.getvalue()).decode()

        dry = vio.import_voucher("Framework Contract", book("_HB3-" + self.h, True), dry_run=1)
        text = "\n".join(dry["errors"])
        self.assertIn("không tồn tại", text)
        self.assertIn("số lượng hợp đồng phải lớn hơn 0", text)
        self.assertIn("trùng vật tư", text)
        self.assertIn("ĐVT _HB Thùng", text)  # bốn lỗi báo cùng một lần
        self.assertEqual(dry["summary"]["would_create"], 0)
        # trùng số hợp đồng: dry-run chạy đủ validate (trước chỉ báo "Sẽ tạo")
        dry2 = vio.import_voucher("Framework Contract", book(self.fc.contract_number, False), dry_run=1)
        self.assertEqual(dry2["summary"]["would_create"], 0)
        self.assertTrue(any(self.fc.contract_number in e for e in dry2["errors"]), dry2["errors"])
        self.assertFalse(frappe.db.exists("Framework Contract", {"contract_number": "_HB3-" + self.h}))
        # tệp đúng: dry-run hoàn tác, không để lại hợp đồng
        n = frappe.db.count("Framework Contract")
        dry3 = vio.import_voucher("Framework Contract", book("_HB3OK-" + self.h, False), dry_run=1)
        self.assertEqual(dry3["errors"], [])
        self.assertEqual(dry3["summary"]["would_create"], 1)
        self.assertEqual(frappe.db.count("Framework Contract"), n)

    # ------------------------------------------------------------------ B-04
    def test_b04_concurrent_autosubmit_vietnamese_not_500(self):
        from supplycore.utils import approval as eng
        po = self._po([("6.5", 10)])

        class Fresh:
            flags = frappe._dict()

            def submit(self):
                raise frappe.QueryDeadlockError("Deadlock found when trying to get lock")

        with patch.object(eng, "cfg", return_value={"auto_submit": True}), patch.object(eng, "_call_hook"), \
                patch.object(frappe, "get_doc", return_value=Fresh()), patch.object(frappe.db, "rollback"):
            with self.assertRaises(frappe.ValidationError) as cm:
                eng._finish(po)
        self.assertIn("tải lại", str(cm.exception))

        class Fresh2(Fresh):
            def submit(self):
                raise frappe.ValidationError("x")

        def rb(*a, **k):  # savepoint đã mất (giao dịch bị CSDL hoàn tác)
            if k.get("save_point"):
                raise Exception("SAVEPOINT f03_autosubmit does not exist")

        with patch.object(eng, "cfg", return_value={"auto_submit": True}), patch.object(eng, "_call_hook"), \
                patch.object(frappe, "get_doc", return_value=Fresh2()), patch.object(frappe.db, "rollback", side_effect=rb):
            with self.assertRaises(frappe.ValidationError) as cm:
                eng._finish(po)
        self.assertNotIn("SAVEPOINT", str(cm.exception))

    # ------------------------------------------------------------------ B-05 / B-11
    def test_b05_b11_size_items_no_mfr_code_inherit_ven(self):
        frappe.db.set_value("SC Item", self.base.name, {"sc_ven_class": "E", "specification": "Cỡ chuẩn _HB",
                                                         "brand_name": "Hãng _HB", "model": "MD-_HB-" + self.h})
        made = cr.make_size_items(self.fc.name, self.row.name, "9.5, 10.0")
        self.assertEqual([m["created"] for m in made], [1, 1])
        for m in made:
            it = frappe.get_doc("SC Item", m["item_code"])
            self.assertEqual(it.sc_ven_class, "E")  # B-11: kế thừa VEN
            self.assertEqual(it.item_group, self.base.item_group)
            self.assertIn("cỡ", it.specification)  # B-05: cỡ vào quy cách → không trùng F09-BR01

    # ------------------------------------------------------------------ B-06 / DH-20
    def test_b06_pf05_and_email_print_terms_and_sizes(self):
        po = self._po([("6.5", 2000), ("7.0", 8000)])
        frappe.db.set_value("SC Purchase Order", po.name, {"delivery_terms": "Giao cỡ 6.5: 2.000 đôi", "remarks": "Ghi chú _HB cỡ 7.0"})
        po.reload()
        html = frappe.get_print("SC Purchase Order", po.name, "PF-05 Đơn đặt hàng", doc=po)
        self.assertIn("Điều khoản giao hàng", html)
        self.assertIn("Giao cỡ 6.5: 2.000 đôi", html)
        self.assertIn("Ghi chú _HB cỡ 7.0", html)
        self.assertIn("cỡ 6.5", html)  # cỡ từng dòng (sc_size_label)
        from supplycore.utils.po_dispatch import _terms
        t = _terms(po)
        self.assertIn("Giao cỡ 6.5", t)
        self.assertIn("Ghi chú _HB", t)

    # ------------------------------------------------------------------ B-07 / HD-18
    def test_b07_contract_picker_only_active_valid(self):
        from supplycore.api.frontend import search_framework_contract
        q = "_T39-" + self.h
        f = [["docstatus", "=", 1], ["status", "=", "Active"], ["valid_today", "=", 1]]
        self.assertIn(self.fc.name, [r.name for r in search_framework_contract(q, filters=f)])
        frappe.db.set_value("Framework Contract", self.fc.name, "valid_to", add_days(today(), -1))
        self.assertNotIn(self.fc.name, [r.name for r in search_framework_contract(q, filters=f)])
        frappe.db.set_value("Framework Contract", self.fc.name, {"valid_to": add_days(today(), 30), "status": "Liquidated"})
        self.assertNotIn(self.fc.name, [r.name for r in search_framework_contract(q)])  # mặc định bỏ hợp đồng thanh lý
        why = ps.fc_inactive_reason(self.fc.name)
        self.assertIn("đã thanh lý", why)
        self.assertIn("F17-E2", why)
        frappe.db.set_value("Framework Contract", self.fc.name, {"valid_to": add_days(today(), -5), "status": "Active"})
        self.assertIn(getdate(add_days(today(), -5)).strftime("%d/%m/%Y"), ps.fc_inactive_reason(self.fc.name))
        js = _read(FRONT, "schemas.js")
        self.assertIn("valid_today: 1 },  // HDND-B-07: chỉ hợp đồng Active còn hiệu lực", js)

    # ------------------------------------------------------------------ B-08
    def test_b08_option_cap_after_qty_cut_same_as_report(self):
        fc = self._single_row_fc("_HB8-", option_pct=30)
        d = frappe.get_doc({"doctype": "SC Contract Amendment", "framework_contract": fc.name, "amendment_no": "PL-B08-" + self.h,
                            "amendment_type": "Đổi số lượng", "reason": "HDND-B-08",
                            "lines": [{"fc_item": fc.items[0].name, "new_value": 50_000}]})
        d.insert()
        d.submit()
        row = ps.fc_row(fc.items[0].name)
        self.assertEqual(ps.option_cap_total(row), 15_000)  # 30% × 50.000 (SL sau phụ lục)
        rep = [r for r in ps.contract_execution(fc.name) if r.fc_item == fc.items[0].name][0]
        self.assertEqual(flt(rep.option_cap), 15_000)
        with self.assertRaises(frappe.ValidationError):
            self._po_fc(fc, 65_001, use_option=1)
        po = self._po_fc(fc, 65_000, use_option=1)
        self.assertEqual(flt(po.items[0].sc_option_qty), 15_000)

    # ------------------------------------------------------------------ B-09
    def test_b09_po_from_mr_keeps_row_contract(self):
        other = frappe.db.sql("""SELECT name FROM `tabSC Supplier` WHERE sc_supplier_status = 'Đã duyệt' AND disabled = 0
            AND IFNULL(blacklist_flag, 0) = 0 AND name != %s ORDER BY name LIMIT 1""", self.sup)
        if not other:
            self.skipTest("Cần NCC thứ hai")
        cheap = self._copy("_HB9-")
        cheap.supplier = other[0][0]
        cheap.items = [x for x in cheap.items if x.item_code == self.base.name]
        cheap.items[0].unit_price = 4000  # hợp đồng NCC khác rẻ hơn
        cheap.insert()
        cheap.submit()
        from supplycore.m2_planning.api import po_suggest
        row = SimpleNamespace(name="x", idx=1, item=self.base.name, qty=100, uom=self.base.uom, framework_contract=None,
                              estimated_unit_cost=PRICE, schedule_date=today(), sc_fc_item=self.row.name,
                              get=lambda k, d=None: {"sc_fc_item": self.row.name}.get(k, d))
        mr = SimpleNamespace(name="MR-HB9", docstatus=1, items=[row], warehouse=self.wh, schedule_date=today(),
                             check_permission=lambda *a: None, db_set=lambda *a, **k: None)
        with patch.object(frappe, "get_doc", return_value=mr):
            res = po_suggest.suggest_po_from_mr("MR-HB9", auto_create=0)
        g = res["groups"][0]
        self.assertEqual(g["framework_contract"], self.fc.name)
        self.assertEqual(g["supplier"], self.sup)
        self.assertEqual(g["items"][0]["sc_fc_item"], self.row.name)

    # ------------------------------------------------------------------ B-10 (HDND-A-01)
    def test_b10_award_decision_excel_import_button(self):
        js = _read(FRONT, "api.js")
        block = js[js.index("export const VOUCHER_IO_DOCTYPES"):]
        self.assertIn("'SC Award Decision'", block[:block.index("]")])
        from supplycore.api.voucher_io import list_voucher_doctypes
        self.assertIn("SC Award Decision", list_voucher_doctypes())

    # ------------------------------------------------------------------ B-12
    def test_b12_size_button_role_and_state(self):
        js = _read(FRONT, "actions.js")
        blk = js[js.index("const FC_SIZE_ACTIONS"):js.index("export const ACTIONS")]
        first = blk[:blk.index("copy_reg_no")]
        self.assertNotIn("SupplyCore Purchaser", first)
        self.assertIn("'Chờ duyệt', 'Đã duyệt'", first)
        fc = self._copy("_HB12-")
        fc.insert()
        frappe.db.set_value("Framework Contract", fc.name, "approval_status", "Chờ duyệt")
        with self.assertRaises(frappe.ValidationError) as cm:
            cr.make_size_items(fc.name, row=1, sizes="9.0", attach=1)
        self.assertIn("đang trình duyệt", str(cm.exception))

    # ------------------------------------------------------------------ B-13
    def test_b13_make_plan_button_hidden_without_plan_perm(self):
        js = _read(FRONT, "actions.js")
        i = js.index("method: 'make_procurement_plan'")
        blk = js[i:i + 600]
        self.assertIn("roles:", blk)
        self.assertNotIn("SupplyCore Purchaser", blk)
        self.assertIn("key: 'warehouse'", blk)  # chọn kho khi tạo
        perms = {p.role for p in frappe.get_meta("Procurement Plan").permissions if p.read}
        self.assertNotIn("SupplyCore Purchaser", perms)  # DocPerm giữ nguyên (cần BA)

    # ------------------------------------------------------------------ B-14
    def test_b14_days_left_and_money_format(self):
        frappe.db.set_value("Framework Contract", self.fc.name, "valid_to", add_days(today(), 18))
        r = [x for x in ps.contract_execution(self.fc.name) if x.fc_item == self.row.name][0]
        self.assertEqual(r.days_left, date_diff(add_days(today(), 18), today()))
        self.assertEqual(r.days_left, 18)
        vue = _read(FRONT, "components", "FrameworkContractDetail.vue")
        self.assertIn("HDND-B-14", vue)
        src = _read(APP, "supplycore", "utils", "po_source.py")
        self.assertNotIn("{1:,.0f} ₫) không phải giá thấp nhất", src)
