"""UX-R12-G3 — mẫu in tự cấu hình (hóa đơn mua / phiếu chi / đối chiếu / DNTT), PF-25, PF-20, nút hóa đơn của phiếu nhập
thứ hai (HĐĐT nhiều PO), thuế suất phụ lục "Thêm mặt hàng".
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_r12g3"""

import json
import os
import re

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.api import print_template as api
from supplycore.utils import print_template as ptl
from supplycore.utils import printing as pr

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PI = "SC Purchase Invoice"


def _txt(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or ""))


def _pi(by_line=True):
    """Hóa đơn mua trong bộ nhớ (không lưu): găng 5%, bông 10%, khẩu trang KCT — như PI 08813 của G3."""
    items = [{"item_name": "Găng thử", "uom": "Đôi", "qty": 18, "rate": 25000, "amount": 450000, "vat_rate": 5,
              "vat_amount": 22500},
             {"item_name": "Bông thử", "uom": "Gói", "qty": 10, "rate": 12000, "amount": 120000, "vat_rate": 10,
              "vat_amount": 12000},
             {"item_name": "Khẩu trang thử", "uom": "Cái", "qty": 50, "rate": 2000, "amount": 100000, "vat_rate": 0,
              "vat_category": "KCT", "vat_amount": 0}]
    d = frappe.get_doc({"doctype": PI, "name": "R12G3-PI-TEST", "supplier_name": "NCC thử", "invoice_date": today(),
                        "subtotal": 670000, "vat_amount": 34500, "grand_total": 704500, "sc_vat_by_line": 1 if by_line else 0,
                        "vat_rate": 0 if by_line else 10, "items": items})
    if not by_line:
        for r in d.items:
            r.vat_rate, r.vat_category, r.vat_amount = 0, None, 0
        d.vat_amount, d.grand_total = 67000, 737000
    return d


class TestR12G3Print(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.local.sc_print_jenv = None

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---------------- R12-G3-01 (đã sửa ở R12-G4): ca của G3 ----------------
    def test_01_advanced_db_write_blocked_on_save_and_preview(self):
        sup = frappe.get_all("SC Supplier", pluck="name", limit=1)
        pe = frappe.get_all("SC Payment Entry", pluck="name", limit=1)
        if not sup or not pe:
            self.skipTest("Chưa có NCC / phiếu chi")
        sup = sup[0]
        before = frappe.db.get_value("SC Supplier", sup, "supplier_name")
        bad = [
            "{{ frappe.db.set_value('SC Supplier','%s','supplier_name','R12G3-INJ') }}" % sup,
            "{{ frappe.db.sql(\"update `tabSC Supplier` set supplier_name='R12G3-INJ' where name='%s'\") }}" % sup,
            "{{ frappe.db.sql('select name from tabUser') }}",
            "{{ frappe.session.user }}",
        ]
        for html in bad:
            d = api.new_config("SC Payment Entry", mode=ptl.MODE_ADV)["doc"]
            d.update(template_name="R12G3 nâng cao thử", html="<p>" + html + "</p>")
            with self.assertRaises(frappe.ValidationError, msg=html):
                api.save_template(json.dumps(d))
            with self.assertRaises(frappe.ValidationError, msg=html):
                api.preview("SC Payment Entry", pe[0], data=json.dumps(d))
            self.assertEqual(frappe.db.get_value("SC Supplier", sup, "supplier_name"), before)
        self.assertFalse(frappe.db.exists(ptl.DT, {"template_name": "R12G3 nâng cao thử"}))

    # ---------------- R12-G3-02 ----------------
    def test_02_pi_quick_default_totals_and_words(self):
        cfg = ptl.default_config(PI)
        self.assertEqual(cfg["money_field"], "grand_total")
        fns = [c["fieldname"] for c in cfg["columns"]]
        self.assertIn("vat_rate", fns)
        self.assertNotIn("UOM", [c["label"] for c in cfg["columns"]])
        t = _txt(ptl.render_quick(_pi(), ptl.cfg_from(frappe._dict(cfg))))
        self.assertIn("Cộng tiền hàng 670.000", t)
        self.assertIn("Thuế GTGT: theo từng dòng", t)
        self.assertIn("34.500", t)
        self.assertIn("Thuế suất 5%: tiền hàng 450.000, thuế 22.500", t)
        self.assertIn("Thuế suất KCT", t)
        self.assertIn("Tổng thanh toán 704.500", t)
        self.assertIn(pr.money_in_words_vi(704500), t)
        self.assertNotIn("Tổng cộng 670.000", t)
        self.assertIn(" KCT ", t)  # cột thuế suất dòng

    def test_02_pi_header_vat_hides_line_rate_column(self):
        cfg = ptl.default_config(PI)
        t = _txt(ptl.render_quick(_pi(by_line=False), ptl.cfg_from(frappe._dict(cfg))))
        self.assertIn("Thuế GTGT 10% 67.000", t)
        self.assertIn("Tổng thanh toán 737.000", t)
        self.assertNotIn("Thuế suất GTGT (%)", t)

    # ---------------- R12-G3-03 ----------------
    def test_03_payment_entry_default_words_and_vi_labels(self):
        cfg = ptl.default_config("SC Payment Entry")
        self.assertEqual(cfg["money_field"], "amount")
        self.assertTrue(cfg["show_money_words"])
        self.assertIn("payment_method", [h["fieldname"] for h in cfg["header_fields"]])
        labels = [c["label"] for c in cfg["columns"]]
        self.assertNotIn("PI", labels)
        self.assertIn("Hóa đơn mua", labels)
        df = frappe.get_meta("SC Payment Entry").get_field("payment_method")
        self.assertEqual(ptl._fmt(df, "Bank Transfer"), "Chuyển khoản")
        self.assertEqual(ptl._fmt(df, "Cash"), "Tiền mặt")
        doc = frappe.get_doc({"doctype": "SC Payment Entry", "name": "R12G3-PE", "payment_method": "Bank Transfer",
                              "amount": 3712500, "payment_date": today()})
        t = _txt(ptl.render_quick(doc, ptl.cfg_from(frappe._dict(cfg))))
        self.assertIn("Chuyển khoản", t)
        self.assertNotIn("Bank Transfer", t)
        self.assertIn(pr.money_in_words_vi(3712500), t)

    # ---------------- R12-G3-04 / 06b ----------------
    def test_04_reconciliation_default_balances_and_signers(self):
        cfg = ptl.default_config("SC Supplier Reconciliation")
        heads = [h["fieldname"] for h in cfg["header_fields"]]
        for fn in ("opening", "purchases", "returns", "payments", "closing", "supplier_closing", "difference"):
            self.assertIn(fn, heads)
        signers = [s["title"] for s in cfg["signers"]]
        self.assertEqual(signers, ["Kế toán", "Kế toán trưởng", "Đại diện nhà cung cấp"])
        self.assertEqual(cfg["money_field"], "closing")
        doc = frappe.get_doc({"doctype": "SC Supplier Reconciliation", "name": "R12G3-DC", "from_date": today(),
                              "to_date": today(), "opening": 0, "purchases": 8685500, "returns": 102650,
                              "payments": 7944850, "closing": 638000, "supplier_closing": 638000, "difference": 0})
        t = _txt(ptl.render_quick(doc, ptl.cfg_from(frappe._dict(cfg))))
        for s in ("Số dư đầu kỳ (theo BV): 0", "Phát sinh tăng (mua trong kỳ): 8.685.500", "Giảm do đã thanh toán: 7.944.850",
                  "Số dư cuối kỳ (theo BV): 638.000", "Số dư cuối kỳ (theo NCC): 638.000", "Kế toán trưởng",
                  "Đại diện nhà cung cấp"):
            self.assertIn(s, t)
        self.assertIn("Kế toán trưởng", [s["title"] for s in ptl.default_config("SC Payment Request")["signers"]])

    # ---------------- R12-G3-06 ----------------
    def test_06_pf25_vat_by_line_label(self):
        lab = pr.pi_vat_summary(_pi())
        self.assertTrue(lab["vat_label"].startswith("Thuế GTGT: theo từng dòng"))
        self.assertEqual([g["rate"] for g in lab["vat_lines"]], ["5%", "10%", "KCT"])
        self.assertEqual(pr.pi_vat_summary(_pi(by_line=False))["vat_label"], "Thuế GTGT 10%")
        with open(os.path.join(APP, "templates", "sc_print", "pf25_purchase_invoice.html"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("_lk.vat_label", src)
        t = _txt(frappe.render_template(src, {"doc": _pi()}))
        self.assertIn("Thuế GTGT: theo từng dòng", t)
        self.assertNotIn("Thuế GTGT 0%", t)
        self.assertIn("Thuế suất 10%: tiền hàng 120.000, thuế", t)

    def test_06_vue_decodes_apos(self):
        with open(os.path.join(os.path.dirname(APP), "frontend", "src", "i18n.js"), encoding="utf-8") as fh:
            self.assertIn("'&apos;': \"'\"", fh.read())


class TestR12G3Amendment(FrappeTestCase):
    """R12-G3-07: phụ lục "Thêm mặt hàng" — thuế suất bắt buộc chọn, PF-20 có dòng tổng."""

    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.set_single_value("SupplyCore Settings", "require_supplier_docs", 0)
        self.sup = frappe.db.get_value("SC Supplier", {"sc_supplier_status": "Đã duyệt", "disabled": 0, "blacklist_flag": 0})
        if not self.sup:
            self.skipTest("Không có NCC đã duyệt")
        self.group = frappe.db.get_value("SC Item Group", {"is_group": 0}) or frappe.db.get_value("SC Item Group", {})
        self.uom = frappe.db.get_value("SC UOM", {}) or "Cái"
        self.a, self.new, self.new2 = (self._item(k) for k in ("A", "N", "M"))
        fc = frappe.get_doc({"doctype": "Framework Contract", "supplier": self.sup,
                             "contract_number": "_T-R12G3-" + frappe.generate_hash(length=5),
                             "contract_date": add_days(today(), -10), "valid_from": add_days(today(), -10),
                             "valid_to": add_days(today(), 300), "contract_type": "Theo đơn giá điều chỉnh",
                             "out_of_group_reason": "_T R12G3",
                             "items": [{"item_code": self.a, "uom": self.uom, "contract_qty": 100, "unit_price": 10000}]})
        fc.insert()
        fc.submit()
        self.fc = fc

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _item(self, k):
        return frappe.get_doc({"doctype": "SC Item", "item_code": f"_T-R12G3-{k}-" + frappe.generate_hash(length=5),
                               "item_name": f"Vật tư thử R12G3 {k}", "item_group": self.group, "uom": self.uom,
                               "item_type": "Vật tư khác"}).insert().name

    def _amend(self, lines):
        return frappe.get_doc({"doctype": "SC Contract Amendment", "framework_contract": self.fc.name,
                               "amendment_no": "PL-" + frappe.generate_hash(length=4), "amendment_type": "Thêm mặt hàng",
                               "reason": "test", "lines": lines}).insert()

    def test_07_blank_vat_blocked_on_submit(self):
        d = self._amend([{"item_code": self.new, "qty": 10, "unit_price": 21000}])  # nháp: lưu được
        self.assertFalse(d.lines[0].vat_choice)
        with self.assertRaises(frappe.ValidationError) as cm:
            d.submit()
        self.assertIn("chưa chọn thuế suất", str(cm.exception))

    def test_07_kct_choice_and_pf20_total(self):
        d = self._amend([{"item_code": self.new, "qty": 10, "unit_price": 21000, "vat_choice": "KCT"},
                         {"item_code": self.new2, "qty": 20, "unit_price": 33000, "vat_choice": "10%"}])
        self.assertEqual([(l.vat_choice, flt(l.vat_pct)) for l in d.lines], [("KCT", 0), ("10%", 10)])
        d.submit()
        self.assertEqual(flt(frappe.db.get_value("FC Item", {"parent": self.fc.name, "item_code": self.new2}, "vat_pct")), 10)
        with self.assertRaises(frappe.ValidationError):
            self._amend([{"item_code": self._item("X"), "qty": 1, "unit_price": 1, "vat_choice": "7%"}])
        with open(os.path.join(APP, "templates", "sc_print", "pf20_contract_amendment.html"), encoding="utf-8") as fh:
            src = fh.read()
        t = _txt(frappe.render_template(src, {"doc": frappe.get_doc("SC Contract Amendment", d.name)}))
        self.assertIn(" KCT ", t)
        self.assertIn("Tổng giá trị bổ sung (đã gồm thuế GTGT) 870.000", t)
        self.assertIn(pr.money_in_words_vi(870000), t)

    def test_07_old_api_vat_positive_inferred(self):
        d = self._amend([{"item_code": self.new, "qty": 1, "unit_price": 1000, "vat_pct": 8}])
        self.assertEqual(d.lines[0].vat_choice, "8%")


class TestR12G3SecondReceipt(FrappeTestCase):
    """R12-G3-05: phiếu nhập thứ hai của HĐĐT gộp nhiều PO (hóa đơn chỉ ghi phiếu nhập đầu ở đầu phiếu) → sc_invoice."""

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_05_second_receipt_has_invoice(self):
        frappe.set_user("Administrator")
        hit = frappe.db.sql("""SELECT pri.parent AS pr, pi.name AS pi FROM `tabSC PI Item` pii
            JOIN `tabSC Purchase Invoice` pi ON pi.name = pii.parent
            JOIN `tabSC Purchase Receipt Item` pri ON pri.name = pii.pr_item_ref
            JOIN `tabSC Purchase Receipt` p ON p.name = pri.parent
            WHERE pi.docstatus = 1 AND IFNULL(pi.purchase_receipt, '') != pri.parent AND p.docstatus = 1
              AND COALESCE(p.is_return, 0) = 0 AND COALESCE(pi.is_debit_note, 0) = 0 AND COALESCE(pi.is_credit_note, 0) = 0
              AND NOT EXISTS (SELECT 1 FROM `tabSC Purchase Invoice` x WHERE x.purchase_receipt = pri.parent
                              AND x.docstatus < 2 AND COALESCE(x.is_debit_note, 0) = 0 AND COALESCE(x.is_credit_note, 0) = 0)
            LIMIT 1""", as_dict=True)
        if not hit:
            self.skipTest("Chưa có hóa đơn HĐĐT gộp nhiều phiếu nhập")
        from supplycore.api.frontend import get_doc
        out = get_doc("SC Purchase Receipt", hit[0].pr)
        self.assertTrue(out.get("sc_invoice"))
