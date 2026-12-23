"""HDND-D: lỗi kịch bản BV Phụ sản Nam Định nhóm D (HT, KK). Không phụ thuộc dữ liệu tester; mọi ghi đều rollback."""
import json
import os
import re

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate, add_days

SUP = "HDNDD-SUP-TEST"


def _src(*parts):
    return open(os.path.join(frappe.get_app_path("supplycore"), *parts), encoding="utf-8").read()


def _stock_items(n):
    return frappe.get_all("SC Item", filters={"is_stock_item": 1, "disabled": 0, "has_batch_no": 0}, pluck="name", limit=n) or \
        frappe.get_all("SC Item", filters={"is_stock_item": 1, "disabled": 0}, pluck="name", limit=n)


def _raw(doctype, name, **vals):
    d = frappe.get_doc(dict({"doctype": doctype}, **vals))
    d.name = name
    d.db_insert()
    return d


def _raw_child(doctype, name, parent, parenttype, parentfield, idx=1, **vals):
    d = frappe.get_doc(dict({"doctype": doctype, "parent": parent, "parenttype": parenttype, "parentfield": parentfield,
                             "idx": idx}, **vals))
    d.name = name
    d.db_insert()
    return d


class TestUxHdndD(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        from supplycore.utils import period_lock
        period_lock._delete_cache()

    # ---------------- chung: NCC, hợp đồng, đơn mua theo hợp đồng ----------------
    def _base(self, vats=(5, 8), rates=(4600, 10800)):
        its = _stock_items(len(vats))
        if len(its) < len(vats):
            self.skipTest("Thiếu vật tư")
        self.its = its
        if not frappe.db.exists("SC Supplier", SUP):
            _raw("SC Supplier", SUP, supplier_name="HDNDD NCC test", tax_id="9990007771001")
        self.uom = frappe.db.get_value("SC Item", its[0], "uom")
        _raw("Framework Contract", "HDNDD-FC", docstatus=1)
        total = 0
        for i, (it, v, r) in enumerate(zip(its, vats, rates), 1):
            _raw_child("FC Item", f"HDNDD-FCI-{i}", "HDNDD-FC", "Framework Contract", "items", i, item_code=it, vat_pct=v,
                       unit_price=r, contract_qty=100000)
            total += r * 1000
        _raw("SC Purchase Order", "HDNDD-PO", supplier=SUP, transaction_date=nowdate(), schedule_date=nowdate(),
             grand_total=total, docstatus=1)
        for i, (it, r) in enumerate(zip(its, rates), 1):
            _raw_child("SC Purchase Order Item", f"HDNDD-POI-{i}", "HDNDD-PO", "SC Purchase Order", "items", i, item=it, qty=1000,
                       uom=self.uom, rate=r, amount=r * 1000, sc_fc_item=f"HDNDD-FCI-{i}")

    def _pi(self, lines, **kw):
        d = frappe.get_doc(dict({"doctype": "SC Purchase Invoice", "supplier": SUP, "invoice_date": nowdate(),
                                 "purchase_order": "HDNDD-PO", "vat_rate": 0,
                                 "items": [dict({"item": self.its[i - 1], "qty": q, "uom": self.uom, "rate": r,
                                                 "po_item_ref": f"HDNDD-POI-{i}"}, **(x or {})) for i, q, r, x in lines]}, **kw))
        return d

    # ---------------- D-01: khóa kỳ có hiệu lực ngay ----------------
    def test_d01_lock_effective_immediately_despite_stale_cache(self):
        from supplycore.utils import period_lock as pl
        frappe.cache.set_value("sc_period_locks", [])  # bộ đệm cũ: chưa có kỳ khóa
        _raw("SC Period Closing", "HDNDD-KY-1", period_type="Tháng", from_date="2001-01-01", to_date="2001-01-31",
             docstatus=1, status=pl.LOCKED)
        self.assertIsNone(pl.locked_by("2001-01-15"))  # đường hiển thị vẫn dùng bộ đệm
        with self.assertRaises(frappe.ValidationError):
            pl.check("2001-01-15")  # chặn ghi / hủy đọc DB
        self.assertTrue(pl.locked_by("2001-01-15", fresh=True))
        pl._delete_cache()

    def test_d01_clear_cache_after_commit(self):
        from supplycore.utils import period_lock as pl
        pl.clear_cache()
        self.assertIn("_delete_cache", _src("utils", "period_lock.py").split("def clear_cache")[1].split("def ")[0])
        self.assertIn("after_commit.add(_delete_cache)", _src("utils", "period_lock.py"))

    # ---------------- D-02: KTT xuất tạm / xác nhận ánh xạ ----------------
    def test_d02_ktt_roles(self):
        from supplycore.utils import journal_export as je
        self.assertIn("SupplyCore Chief Accountant", je.KTT_ROLES)
        self.assertNotIn("SupplyCore Accountant", je.KTT_ROLES)
        for user, ok in (("test.ktt@sc.local", True), ("test.accountant@sc.local", False)):
            if not frappe.db.exists("User", user):
                continue
            frappe.set_user(user)
            self.assertEqual(je._is_ktt(), ok, user)
            frappe.set_user("Administrator")

    # ---------------- D-07: so giá theo thuế suất từng dòng ----------------
    def test_d07_line_vat_price_compare(self):
        self._base()
        # găng 5%: 4.600 / 1,05 = 4.380,95; giấy 8%: 10.800 / 1,08 = 10.000
        d = self._pi([(1, 1000, 4380.95, {"vat_rate": 5}), (2, 100, 10000, {"vat_rate": 8})], sc_vat_by_line=1)
        d._compute_totals()
        self.assertEqual(d._line_price_mismatch(1.0), [])
        self.assertEqual(d._line_diffs(), "")
        # lệch thật vẫn báo
        d.items[0].rate = 4000
        self.assertEqual(d._line_price_mismatch(1.0), [1])

    # ---------------- D-08: VAT làm tròn nửa lên ----------------
    def test_d08_vat_half_up(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import round_vnd
        self.assertEqual(round_vnd(178572.5), 178573)
        self.assertEqual(round_vnd(2.5), 3)
        self.assertEqual(round_vnd(178572.4999), 178572)
        its = _stock_items(1)
        if not its:
            self.skipTest("Thiếu vật tư")
        d = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": SUP, "vat_rate": 5,
                            "items": [{"item": its[0], "qty": 1, "rate": 3571450}]})
        d._compute_totals()
        self.assertEqual(flt(d.vat_amount), 178573)
        self.assertEqual(flt(d.grand_total), 3750023)
        d2 = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": SUP, "sc_vat_by_line": 1, "vat_rate": 0,
                             "items": [{"item": its[0], "qty": 1, "rate": 3571450, "vat_rate": 5}]})
        d2._compute_totals()
        self.assertEqual(flt(d2.vat_amount), 178573)

    # ---------------- D-05: dòng hợp đồng trống VAT ----------------
    def test_d05_blank_contract_vat_not_matched(self):
        self._base(vats=(0,), rates=(1000000,))
        d = self._pi([(1, 4.5, 1000000, None)])
        d._compute_totals()
        self.assertEqual(flt(d.vat_amount), 0)  # không tự cộng 10% lên giá đã gồm thuế
        rows = d._vat_unset_rows()
        self.assertEqual(len(rows), 1)
        d.three_way_match_status = "Match"
        d._flag_vat_unset()
        self.assertEqual(d.three_way_match_status, "Mismatch")
        with self.assertRaises(frappe.ValidationError) as cm:
            d._check_vat_set()
        self.assertIn("Dòng hợp đồng chưa có thuế suất — kiểm tra VAT", str(cm.exception))
        # kế toán chọn 5% → tách đơn giá chưa VAT từ giá hợp đồng; tổng giữ 4.500.000
        d.vat_rate = 5
        d._compute_totals()
        self.assertEqual(flt(d.items[0].rate), 952380.95)
        self.assertAlmostEqual(flt(d.grand_total), 4500000, delta=2)
        self.assertEqual(d._vat_unset_rows(), [])
        d._check_vat_set()
        # chọn KCT (0%) cũng là đã xác định
        d2 = self._pi([(1, 1, 1000000, None)], vat_category="KCT")
        d2._compute_totals()
        self.assertEqual(d2._vat_unset_rows(), [])

    def test_d05_make_invoice_no_default_10(self):
        src = _src("m8_accounting", "doctype", "sc_purchase_invoice", "sc_purchase_invoice.py")
        self.assertIn("vat_unset.add(r.name)", src)
        self.assertIn("pi.vat_rate = 0", src)

    # ---------------- D-04 / HT-06: SL hóa đơn ≤ SL được chấp nhận ----------------
    def test_d04_qty_vs_accepted(self):
        self._base(vats=(5,), rates=(4500,))
        _raw("SC Receiving Inspection Record", "HDNDD-BBKN", docstatus=1)
        _raw("SC Purchase Receipt", "HDNDD-PR", supplier=SUP, purchase_order="HDNDD-PO", posting_date=nowdate(), docstatus=1,
             inspection_record="HDNDD-BBKN")
        _raw_child("SC Purchase Receipt Item", "HDNDD-PRI-1", "HDNDD-PR", "SC Purchase Receipt", "items", 1, item=self.its[0],
                   qty=15000, uom=self.uom, rate=4500, po_item_ref="HDNDD-POI-1")
        _raw_child("SC Inspection Record Item", "HDNDD-BBKNI-1", "HDNDD-BBKN", "SC Receiving Inspection Record", "items", 1,
                   receipt_item="HDNDD-PRI-1", purchase_receipt="HDNDD-PR", item=self.its[0], qty_accepted=14500, qty_rejected=500)
        _raw("SC Purchase Invoice", "HDNDD-PI-1", supplier=SUP, invoice_date=nowdate(), purchase_order="HDNDD-PO", docstatus=1)
        _raw_child("SC PI Item", "HDNDD-PI1-1", "HDNDD-PI-1", "SC Purchase Invoice", "items", 1, item=self.its[0], qty=14500,
                   uom=self.uom, rate=4285.71, pr_item_ref="HDNDD-PRI-1", po_item_ref="HDNDD-POI-1")
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import accepted_qty
        self.assertEqual(accepted_qty("HDNDD-PRI-1"), 14500)
        d = self._pi([(1, 500, 4285.71, {"pr_item_ref": "HDNDD-PRI-1"})])
        with self.assertRaises(frappe.ValidationError) as cm:
            d._validate_qty_vs_received()
        self.assertIn("chấp nhận", str(cm.exception))
        # hóa đơn từ HĐĐT: phần còn được lập = SL chấp nhận − đã lập = 0
        from supplycore.utils.einvoice import _open_receipt_items
        self.assertFalse([r for r in _open_receipt_items(SUP) if r.name == "HDNDD-PRI-1"])

    # ---------------- D-03 / D-17: HĐĐT so giá cùng cơ sở, phân bổ đúng phiếu nhận ----------------
    def _inbox(self, lines, invoice_no="0000777"):
        return frappe.get_doc({"doctype": "SC E-Invoice Inbox", "status": "Mới", "matched_supplier": SUP,
                               "seller_tax_id": "9990007771001", "invoice_series": "C26TAA", "invoice_template": "1",
                               "invoice_no": invoice_no, "invoice_date": nowdate(), "signature_present": 1, "signature_valid": 1,
                               "signature_note": "ok", "tax_authority_code": "M1",
                               "lines": [dict({"line_no": i, "item_name": n, "qty": q, "rate": r, "amount": round(q * r),
                                               "vat_pct": v}, item=it) for i, (it, n, q, r, v) in enumerate(lines, 1)]})

    def test_d03_einvoice_price_with_line_vat(self):
        self._base()
        _raw("SC Purchase Receipt", "HDNDD-PR-OWN", supplier=SUP, purchase_order="HDNDD-PO", posting_date=nowdate(), docstatus=1)
        _raw_child("SC Purchase Receipt Item", "HDNDD-PRO-1", "HDNDD-PR-OWN", "SC Purchase Receipt", "items", 1, item=self.its[0],
                   qty=1000, uom=self.uom, rate=4600, po_item_ref="HDNDD-POI-1")
        _raw_child("SC Purchase Receipt Item", "HDNDD-PRO-2", "HDNDD-PR-OWN", "SC Purchase Receipt", "items", 2, item=self.its[1],
                   qty=100, uom=self.uom, rate=10800, po_item_ref="HDNDD-POI-2")
        from supplycore.utils.einvoice import match
        doc = self._inbox([(self.its[0], "Gang", 1000, 4380.95, 5), (self.its[1], "Giay", 100, 10000, 8)])
        match(doc)
        self.assertEqual([ln.match_status for ln in doc.lines], ["Khớp", "Khớp"], doc.issues)
        # giá trước thuế sai thật → vẫn Chênh lệch, câu báo nêu giá gồm VAT
        doc2 = self._inbox([(self.its[0], "Gang", 1000, 4500, 5)], invoice_no="0000778")
        match(doc2)
        self.assertEqual(doc2.lines[0].match_status, "Chênh lệch")
        self.assertIn("gồm VAT 5%", doc2.lines[0].match_note)

    def test_d17_allocation_stays_in_own_receipts(self):
        self._base()
        # phiếu nhận của nhóm khác (cũ hơn, cùng NCC, đơn mua khác giá khác)
        _raw("SC Purchase Order", "HDNDD-PO-OTHER", supplier=SUP, transaction_date=add_days(nowdate(), -30),
             schedule_date=nowdate(), grand_total=1, docstatus=1)
        _raw_child("SC Purchase Order Item", "HDNDD-POX-1", "HDNDD-PO-OTHER", "SC Purchase Order", "items", 1, item=self.its[0],
                   qty=1000, uom=self.uom, rate=4900, amount=4900000)
        _raw("SC Purchase Receipt", "HDNDD-PR-OTHER", supplier=SUP, purchase_order="HDNDD-PO-OTHER",
             posting_date=add_days(nowdate(), -30), docstatus=1)
        _raw_child("SC Purchase Receipt Item", "HDNDD-PRX-1", "HDNDD-PR-OTHER", "SC Purchase Receipt", "items", 1, item=self.its[0],
                   qty=1000, uom=self.uom, rate=4900, po_item_ref="HDNDD-POX-1")
        _raw("SC Purchase Receipt", "HDNDD-PR-OWN", supplier=SUP, purchase_order="HDNDD-PO", posting_date=nowdate(), docstatus=1)
        _raw_child("SC Purchase Receipt Item", "HDNDD-PRO-1", "HDNDD-PR-OWN", "SC Purchase Receipt", "items", 1, item=self.its[0],
                   qty=1000, uom=self.uom, rate=4600, po_item_ref="HDNDD-POI-1")
        from supplycore.utils.einvoice import match
        doc = self._inbox([(self.its[0], "Gang", 1000, 4380.95, 5)])
        match(doc)
        alloc = json.loads(doc.lines[0].allocations)
        self.assertEqual({a["pr"] for a in alloc}, {"HDNDD-PR-OWN"})
        self.assertEqual(doc.lines[0].match_status, "Khớp")
        # phiếu nhận đã ghi số hóa đơn này → chỉ phân bổ trong đơn mua của phiếu đó (dù giá phiếu khác khớp)
        _raw_child("SC Receipt Doc Checklist", "HDNDD-RD-1", "HDNDD-PR-OTHER", "SC Purchase Receipt", "receipt_docs", 1,
                   doc_type="Hóa đơn GTGT hoặc phiếu giao hàng", doc_no="C26TAA/777")
        doc2 = self._inbox([(self.its[0], "Gang", 1000, 4380.95, 5)])
        match(doc2)
        self.assertEqual({a["pr"] for a in json.loads(doc2.lines[0].allocations)}, {"HDNDD-PR-OTHER"})

    # ---------------- D-06: savepoint tường minh ----------------
    def test_d06_no_savepoint_context_manager(self):
        root = frappe.get_app_path("supplycore")
        bad = []
        for dp, _dn, fns in os.walk(root):
            if "/tests" in dp or "node_modules" in dp:
                continue
            for fn in fns:
                if fn.endswith(".py"):
                    s = open(os.path.join(dp, fn), encoding="utf-8").read()
                    if re.search(r"with\s+frappe\.db\.savepoint\(", s):
                        bad.append(fn)
        self.assertEqual(bad, [])
        # frappe.db.savepoint không trả context manager (v15 / v16)
        self.assertIsNone(frappe.db.savepoint("hdndd_sp"))
        frappe.db.rollback(save_point="hdndd_sp")

    # ---------------- D-09: đợt Cuối năm bắt buộc hội đồng cuối năm ----------------
    def test_d09_year_end_campaign_council(self):
        from supplycore.utils.stock_count import _assert_year_end_council
        c = frappe._dict(campaign_type="Cuối năm", council=None)
        with self.assertRaises(frappe.ValidationError):
            _assert_year_end_council(c)
        _raw("SC Council", "HDNDD-HD-THUONG", council_type="Kiểm kê", is_year_end=0, council_name="HĐ thường", docstatus=1)
        _raw_child("SC Council Member", "HDNDD-HDM-1", "HDNDD-HD-THUONG", "SC Council", "members", 1, user="Administrator",
                   council_role="Chủ tịch")
        with self.assertRaises(frappe.ValidationError) as cm:
            _assert_year_end_council(frappe._dict(campaign_type="Cuối năm", council="HDNDD-HD-THUONG"))
        self.assertIn("cuối năm", str(cm.exception))
        exe = frappe.db.sql("""SELECT u.name FROM `tabUser` u JOIN `tabHas Role` r ON r.parent = u.name
            WHERE r.role = 'SupplyCore Executive' AND u.enabled = 1 LIMIT 1""", pluck=True)
        non = "Guest"
        _raw("SC Council", "HDNDD-HD-CN", council_type="Kiểm kê", is_year_end=1, council_name="HĐ cuối năm", docstatus=1)
        _raw_child("SC Council Member", "HDNDD-HDM-2", "HDNDD-HD-CN", "SC Council", "members", 1, user=non, council_role="Chủ tịch")
        with self.assertRaises(frappe.ValidationError):
            _assert_year_end_council(frappe._dict(campaign_type="Cuối năm", council="HDNDD-HD-CN"))
        if exe:
            frappe.db.set_value("SC Council Member", "HDNDD-HDM-2", "user", exe[0])
            _assert_year_end_council(frappe._dict(campaign_type="Cuối năm", council="HDNDD-HD-CN"))

    # ---------------- D-14: API hủy đợt bắt lý do ----------------
    def test_d14_cancel_campaign_requires_reason(self):
        from supplycore.utils.stock_count import cancel_campaign
        c = frappe._dict(docstatus=0, status="Đang đếm", sheets=[], remarks="")
        for r in (None, "", "   "):
            with self.assertRaises(frappe.ValidationError):
                cancel_campaign(c, r)

    # ---------------- D-13: MST có gạch ngang ----------------
    def test_d13_tax_id_normalized_for_lookup(self):
        src = _src("utils", "supplier_onboarding.py")
        self.assertIn('.replace("-", "")', src.split("def quick_approve_from_award")[1].split("def ")[0])
        if not frappe.db.exists("SC Supplier", SUP):
            _raw("SC Supplier", SUP, supplier_name="HDNDD NCC test", tax_id="9990007771001")
        self.assertEqual(frappe.db.get_value("SC Supplier", {"tax_id": "9990007771-001".replace("-", "")}), SUP)

    # ---------------- D-11 / D-12 ----------------
    def test_d11_mail_failure_saved_vietnamese(self):
        src = _src("utils", "einvoice", "__init__.py")
        self.assertIn("chưa gửi được email cho NCC", src)

    def test_d12_cancel_invoice_with_payment_vietnamese(self):
        self._base(vats=(5,), rates=(4600,))
        _raw("SC Purchase Invoice", "HDNDD-PI-P", supplier=SUP, invoice_date=nowdate(), docstatus=1)
        _raw("SC Payment Entry", "HDNDD-PE", supplier=SUP, docstatus=1)
        _raw_child("SC Payment Reference", "HDNDD-PER-1", "HDNDD-PE", "SC Payment Entry", "references", 1,
                   purchase_invoice="HDNDD-PI-P", allocated_amount=1)
        pi = frappe.get_doc("SC Purchase Invoice", "HDNDD-PI-P")
        with self.assertRaises(frappe.ValidationError) as cm:
            pi.before_cancel()
        self.assertIn("hủy phiếu chi trước", str(cm.exception))

    # ---------------- HT-24: phụ lục đổi thuế suất ----------------
    def test_ht24_vat_change_amendment(self):
        self._base(vats=(8,), rates=(10800,))
        from supplycore.utils.contract_amendment import LINE_TYPES, VAT_TYPE, vat_on
        from supplycore.utils.contract_rows import po_line_vat
        self.assertIn(VAT_TYPE, LINE_TYPES)
        opts = frappe.get_meta("SC Contract Amendment").get_field("amendment_type").options
        self.assertIn(VAT_TYPE, opts)
        eff = add_days(nowdate(), -10)
        _raw("SC Contract Amendment", "HDNDD-PL", framework_contract="HDNDD-FC", amendment_type=VAT_TYPE, effective_date=eff,
             docstatus=1, amendment_no="PL-T")
        _raw_child("SC Contract Amendment Line", "HDNDD-PLL-1", "HDNDD-PL", "SC Contract Amendment", "lines", 1,
                   fc_item="HDNDD-FCI-1", item_code=self.its[0], field_changed="Thuế suất", old_value=8, new_value=10)
        self.assertEqual(vat_on("HDNDD-FCI-1", add_days(eff, -1)), 8)
        self.assertEqual(vat_on("HDNDD-FCI-1", eff), 10)
        self.assertEqual(po_line_vat("HDNDD-POI-1", self.its[0], nowdate()), 10)
        self.assertEqual(po_line_vat("HDNDD-POI-1", self.its[0], add_days(eff, -5)), 8)
        # hóa đơn sau ngày hiệu lực: 10%, giữ giá gồm thuế 10.800 → 9.818,18 khớp đơn mua
        d = self._pi([(1, 100, 9818.18, None)], vat_rate=10)
        d._compute_totals()
        self.assertEqual(flt(d.grand_total), 1080000)
        self.assertEqual(d._line_price_mismatch(1.0), [])
        # validate dòng phụ lục: thuế suất không hợp lệ bị chặn
        from supplycore.utils.contract_amendment import _validate_line
        fc_row = frappe._dict(name="HDNDD-FCI-1", vat_pct=8, unit_price=10800, contract_qty=1)
        line = frappe._dict(idx=1, new_value=7)
        with self.assertRaises(frappe.ValidationError):
            _validate_line(frappe._dict(amendment_type=VAT_TYPE), frappe._dict(contract_type=None), fc_row, line)
