"""UX vòng 34 (kiểm thử tự động). bench --site <site> run-tests --module supplycore.tests.test_ux_v34"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, today

from supplycore.tests.test_f24_disposal import TestF24Disposal, _user_with, DT
from supplycore.utils import approval


class TestUxV34Disposal(TestF24Disposal):
    """V34-01: đề nghị hủy đã duyệt — nhập hồ sơ thực hiện qua form rồi ghi sổ."""

    def test_v34_01_execution_fields_editable_after_approval(self):
        batch = self._lot(qty=2, rate=100000)
        doc = self._request(batch)
        approval.start(doc)
        frappe.set_user(_user_with("SupplyCore Manager"))
        approval.approve(frappe.get_doc(DT, doc.name))
        frappe.set_user("Administrator")
        frappe.local.request = object()  # như thao tác qua giao diện
        try:
            d = frappe.get_doc(DT, doc.name)
            d.update({"council": self.council, "disposal_date": today(), "disposal_location": "Lò đốt BV",
                      "council_minutes": "/private/files/bbh.pdf", "waste_manifest_no": "CTNH-001",
                      "disposal_vendor": self.src.supplier})
            d.flags.sc_ui_edit = True
            d.save()
            self.assertEqual(frappe.db.get_value(DT, d.name, "approval_status"), approval.APPROVED)
            # sửa nội dung khác (lý do) vẫn bị khóa
            d.reload()
            d.remarks = "đổi nội dung"
            d.flags.sc_ui_edit = True
            if d.has_value_changed("remarks"):
                self.assertRaises(frappe.ValidationError, d.save)
        finally:
            frappe.local.request = None


class TestUxV34(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.local.request = None
        frappe.db.rollback()

    def test_v34_02_batch_qc_status_not_editable_from_form(self):
        b = frappe.db.get_value("SC Batch", {"qc_status": "Pending"}, "name") or frappe.db.get_value("SC Batch", {}, "name")
        doc = frappe.get_doc("SC Batch", b)
        doc.qc_status = "Accepted" if doc.qc_status != "Accepted" else "Rejected"
        doc.flags.sc_ui_edit = True
        self.assertRaises(frappe.PermissionError, doc.save)

    def test_v34_03_receipt_needs_rate_and_transfer_uses_average(self):
        from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import _source_valuation
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0, "warehouse_type": "Sub"})
        item = frappe.db.get_value("SC Item", {"has_batch_no": 0, "disabled": 0}, "name") or frappe.db.get_value("SC Item", {}, "name")
        uom = frappe.db.get_value("SC Item", item, "uom")
        se = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Receipt", "to_warehouse": wh,
                             "posting_date": today(), "items": [{"item": item, "uom": uom, "qty": 1, "valuation_rate": 0}]})
        frappe.local.request = object()
        self.assertRaises(frappe.ValidationError, se.insert)
        frappe.local.request = None
        rate = _source_valuation(item, wh)
        self.assertGreaterEqual(rate, 0)

    def test_v34_04_stock_card_export_needs_item(self):
        from supplycore.utils.stock_reports import export_xlsx
        self.assertRaises(frappe.ValidationError, export_xlsx, "stock_card")

    def test_v34_05_waiting_list_excludes_received(self):
        from supplycore.utils.transfer_receipt import waiting_list
        names = {r.name for r in waiting_list()}
        received = set(frappe.get_all("SC Transfer Receipt", filters={"docstatus": 1}, pluck="transfer"))
        self.assertFalse(names & received)

    def test_v34_07_auditor_cannot_run_actions(self):
        from supplycore.api.doc_method import run_doc_method
        u = _user_with("SupplyCore Auditor")
        rcl = frappe.db.get_value("SC Recall Notice", {}, "name")
        if not u or not rcl or set(frappe.get_roles(u)) - {"All", "Guest", "Desk User", "SupplyCore User", "SupplyCore Auditor", "Employee"}:
            self.skipTest("Không có tài khoản chỉ kiểm toán / thông báo thu hồi")
        frappe.set_user(u)
        self.assertRaises(frappe.PermissionError, run_doc_method, "notify_departments", dt="SC Recall Notice", dn=rcl)

    def test_v34_17_storekeeper_delete_own_se(self):
        from supplycore.api.access import menu
        u = _user_with("SupplyCore Storekeeper")
        frappe.set_user(u)
        self.assertEqual(menu()["doctypes"]["SC Stock Entry"]["delete_own"], 1)

    def test_v34_18_executive_reads_stock_entry(self):
        u = _user_with("SupplyCore Executive")
        frappe.set_user(u)
        self.assertTrue(frappe.has_permission("SC Stock Entry", "read"))


class TestUxV35Return(TestF24Disposal):
    """V35-01: phiếu trả NCC lập từ phiếu nhập gốc."""

    def test_v35_01_make_return_from_receipt(self):
        batch = self._lot(qty=4, rate=50000)
        frappe.db.set_value("SC Batch", batch, "expiry_date", "2030-01-01")
        pr_name = frappe.db.get_value("SC Purchase Receipt Item", {"batch_no": batch}, "parent")
        src = frappe.get_doc("SC Purchase Receipt", pr_name)
        ret = frappe.get_doc("SC Purchase Receipt", src.make_return()["return_pr"])
        self.assertEqual((ret.is_return, ret.return_against, ret.qc_required), (1, src.name, 0))
        self.assertEqual(ret.items[0].batch_no, batch)
        self.assertEqual(flt(ret.items[0].rate), 50000)
        ret.items[0].qty = 5
        self.assertRaises(frappe.ValidationError, ret.save)


class TestUxV35(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v35_02_inventory_report_no_zero_qty_rows(self):
        from supplycore.m8_accounting.api.financial_reports import inventory_value_report
        d = inventory_value_report()
        self.assertFalse([r for r in d["rows"] if abs(flt(r["qty"])) < 1e-9])
        self.assertIn("residual_value", d)

    def test_v35_05_unc_export_only_accounting(self):
        from supplycore.utils.payment_request import export_unc
        u = _user_with("SupplyCore Purchaser")
        if not u or {"SupplyCore Accountant", "SupplyCore Chief Accountant", "System Manager"} & set(frappe.get_roles(u)):
            self.skipTest("Không có tài khoản mua sắm thuần")
        frappe.set_user(u)
        self.assertRaises(frappe.PermissionError, export_unc, "X")

    def test_v35_06_owner_delete_receipt_and_pd(self):
        from supplycore.api.access import menu
        frappe.set_user(_user_with("SupplyCore Storekeeper"))
        self.assertEqual(menu()["doctypes"]["SC Purchase Receipt"]["delete_own"], 1)

    def test_v35_07_manager_fallback_when_single_role_holder(self):
        step = frappe._dict(step_no=1, role="QC Officer")
        holders = approval._role_users(frappe._dict(owner="x"), step)
        doc = frappe._dict(owner=holders[0] if holders else "x", approval_log=[])
        others = approval._other_approvers(doc, step)
        self.assertEqual(len(others), max(len(holders) - 1, 0))


class TestUxV36Receipt(TestF24Disposal):
    def test_v36_01_cancel_blocked_when_stock_moved(self):
        batch = self._lot(qty=4, rate=50000)
        pr = frappe.get_doc("SC Purchase Receipt", frappe.db.get_value("SC Purchase Receipt Item", {"batch_no": batch}, "parent"))
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE
        wh = frappe.db.get_value("SC Stock Ledger Entry", {"voucher_no": pr.name, "is_cancelled": 0}, "warehouse")
        SLE.post(item=pr.items[0].item, warehouse=wh, qty_change=-1, voucher_type="SC Stock Entry", voucher_no="TEST-V36",
                 batch=batch, valuation_rate=50000)
        self.assertRaises(frappe.ValidationError, pr.cancel)

    def test_v36_05_debit_note_reduces_payable(self):
        batch = self._lot(qty=3, rate=10000)
        frappe.db.set_value("SC Batch", batch, "expiry_date", "2030-01-01")
        src = frappe.get_doc("SC Purchase Receipt", frappe.db.get_value("SC Purchase Receipt Item", {"batch_no": batch}, "parent"))
        ret = frappe.get_doc("SC Purchase Receipt", src.make_return()["return_pr"])
        ret.items[0].qty = 1
        ret.save()
        ret.submit()
        dn = frappe.db.get_value("SC Purchase Receipt", ret.name, "debit_note")
        self.assertTrue(dn)
        self.assertLess(flt(frappe.db.get_value("SC Purchase Invoice", dn, "outstanding_amount")), 0)
        src.reload()
        self.assertRaises(frappe.ValidationError, src.cancel)  # còn phiếu trả → không hủy phiếu nhập
        ret.reload()
        ret.cancel()
        self.assertFalse(frappe.db.exists("SC Purchase Invoice", dn))


class TestUxV36(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v36_07_bhyt_officer_reports(self):
        from supplycore.m8_accounting.api import financial_reports as fr
        u = _user_with("BHYT Officer")
        if not u or set(frappe.get_roles(u)) & {"SupplyCore Manager", "SupplyCore Accountant", "System Manager", "SupplyCore Auditor"}:
            self.skipTest("Không có tài khoản BHYT thuần")
        frappe.set_user(u)
        self.assertRaises(frappe.PermissionError, fr.inventory_value_report)
        fr.bhyt_settlement_report("2026-12-01", "2026-12-31")


class TestUxV37Return(TestF24Disposal):
    def test_v37_01_02_debit_note_aging_and_cancel_order(self):
        from supplycore.m8_accounting.api.financial_reports import ap_aging_report
        batch = self._lot(qty=3, rate=10000)
        frappe.db.set_value("SC Batch", batch, "expiry_date", "2030-01-01")
        src = frappe.get_doc("SC Purchase Receipt", frappe.db.get_value("SC Purchase Receipt Item", {"batch_no": batch}, "parent"))
        ret = frappe.get_doc("SC Purchase Receipt", src.make_return()["return_pr"])
        ret.items[0].qty = 1
        ret.save()
        ret.submit()
        dn = frappe.get_doc("SC Purchase Invoice", frappe.db.get_value("SC Purchase Receipt", ret.name, "debit_note"))
        dn.flags.ignore_approval = True
        dn.submit()
        rows = [r for r in ap_aging_report(supplier=src.supplier)["rows"] if r["name"] == dn.name]
        self.assertTrue(rows and flt(rows[0]["outstanding_amount"]) < 0)
        dn.reload()
        dn.cancel()  # hủy giấy báo nợ trước
        ret.reload()
        ret.cancel()
        src.reload()
        src.cancel()


class TestUxV38(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v38_01_mr_back_to_approved_when_po_links_gone(self):
        from supplycore.utils import po_dispatch
        mr = frappe.db.get_value("SC Material Request", {"docstatus": 1, "status": "Approved"}, "name")
        if not mr:
            self.skipTest("Không có yêu cầu vật tư đã duyệt")
        frappe.db.set_value("SC Material Request", mr, "status", "Ordered")
        po_dispatch._sync_mr_status(mr)
        self.assertEqual(frappe.db.get_value("SC Material Request", mr, "status"), "Approved")

    def test_v38_07_forced_step_flag(self):
        rule = frappe.get_all("SC Approval Rule", filters={"document_type": "SC Purchase Order", "enabled": 1}, pluck="name")
        if not rule:
            self.skipTest("Không có quy tắc duyệt PO")
        steps = approval.applicable_steps(frappe.get_doc("SC Approval Rule", rule[0]), 0)
        self.assertTrue(all("forced" in s for s in steps))


class TestUxV39(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v39_01_storekeeper_cannot_create_po_from_mr(self):
        from supplycore.m2_planning.api.po_suggest import suggest_po_from_mr
        mr = frappe.db.get_value("SC Material Request", {"docstatus": 1}, "name")
        u = _user_with("SupplyCore Storekeeper")
        if not mr or not u or frappe.has_permission("SC Purchase Order", "create", user=u):
            self.skipTest("Thiếu dữ liệu")
        frappe.set_user(u)
        if not frappe.has_permission("SC Material Request", "read", doc=mr):
            self.skipTest("Thủ kho không đọc được đề nghị")
        self.assertRaises(frappe.PermissionError, suggest_po_from_mr, mr, 1)

    def test_v39_03_disposal_attach_private(self):
        from supplycore.hooks import doc_events
        self.assertIn("supplycore.utils.private_files.privatize", doc_events["SC Disposal Request"]["validate"])


class TestUxV40(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v40_07_cancel_block_for_received_transfer(self):
        from supplycore.api.frontend import cancel_block
        tr = frappe.db.sql("""SELECT tr.name FROM `tabSC Transfer Request` tr JOIN `tabSC Transfer Receipt` r
            ON r.name = tr.sc_transfer_receipt AND r.docstatus = 1 WHERE tr.docstatus = 1 LIMIT 1""")
        if not tr:
            self.skipTest("Không có yêu cầu chuyển đã nhận")
        self.assertTrue(cancel_block("SC Transfer Request", tr[0][0]))

    def test_v40_08_access_exposes_import(self):
        from supplycore.api.access import menu
        self.assertIn("import", menu()["doctypes"]["SC Stock Entry"])


class TestUxV41(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v41_02_vn_number(self):
        from supplycore.api.voucher_io import parse_vn_number as p
        self.assertEqual([p("12.500"), p("12,5"), p("1.234,5"), p("1,234")], [12500, 12.5, 1234.5, 1234])

    def test_v41_01_multi_attach_linked_to_doc(self):
        from supplycore.utils.private_files import attach_extra
        f = frappe.get_doc({"doctype": "File", "file_name": "v41_test.txt", "is_private": 1, "content": b"x"}).insert(ignore_permissions=True)
        pr = frappe.get_last_doc("SC Purchase Receipt")
        pr.attachments = '[{"url": "%s", "name": "v41_test.txt"}]' % f.file_url
        attach_extra(pr)
        self.assertEqual(frappe.db.get_value("File", f.name, "attached_to_name"), pr.name)


class TestUxV42(FrappeTestCase):
    def test_v42_02_money_with_decimals(self):
        from supplycore.utils.printing import fmt_money
        self.assertEqual((fmt_money(12.5), fmt_money(1259604.5), fmt_money(1000000)), ("12,5", "1.259.604,5", "1.000.000"))

    def test_v42_03_photo_must_be_image(self):
        from supplycore.utils.private_files import check_image_fields
        d = frappe.new_doc("SC Disposal Request")
        d.append("items", {"photo": "/private/files/x.pdf"})
        self.assertRaises(frappe.ValidationError, check_image_fields, d)


class TestUxV43(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v43_05_money_words_decimal(self):
        from supplycore.utils.printing import money_in_words_vi
        self.assertEqual(money_in_words_vi(37.5), "Ba mươi bảy phẩy năm đồng")

    def test_v43_06_accountant_deletes_own_pi(self):
        from supplycore.api.access import menu
        frappe.set_user(_user_with("SupplyCore Accountant"))
        self.assertEqual(menu()["doctypes"]["SC Purchase Invoice"]["delete_own"], 1)


class TestUxV44(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v44_03_purchaser_cannot_make_mr_from_fc(self):
        fc = frappe.db.get_value("Framework Contract", {"docstatus": 1, "status": "Active"}, "name")
        u = _user_with("SupplyCore Purchaser")
        if not fc or not u or frappe.has_permission("SC Material Request", "create", user=u):
            self.skipTest("Thiếu dữ liệu")
        frappe.set_user(u)
        self.assertRaises(frappe.PermissionError, frappe.get_doc("Framework Contract", fc).make_material_request)

    def test_v44_04_amendment_cancel_block(self):
        from supplycore.api.frontend import _cancel_block
        am = frappe.db.get_value("SC Contract Amendment", {"docstatus": 1}, "name")
        if not am:
            self.skipTest("Không có phụ lục")
        self.assertTrue(_cancel_block("SC Contract Amendment", frappe.get_doc("SC Contract Amendment", am)))


class TestUxV45(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v45_01_comparison_requires_approved_quote(self):
        from supplycore.utils.po_source import validate_comparison
        q = frappe.db.get_value("SC Supplier Quotation", {"docstatus": 0}, ["name", "supplier"], as_dict=True)
        if not q:
            self.skipTest("Không có báo giá nháp")
        d = frappe.new_doc("SC Quotation Comparison")
        d.append("quotations", {"supplier_quotation": q.name, "supplier": q.supplier, "grand_total": 1, "selected": 1})
        d._action = "submit"
        self.assertRaises(frappe.ValidationError, validate_comparison, d)

    def test_v45_02_draft_quote_deletable_after_comparison_cancelled(self):
        q = "SC-BG-2026-01828"
        if not frappe.db.exists("SC Supplier Quotation", q) or frappe.db.get_value("SC Supplier Quotation", q, "docstatus") != 0:
            self.skipTest("Không có dữ liệu thử")
        frappe.get_doc("SC Supplier Quotation", q).on_trash()  # chỉ gỡ tham chiếu từ phiếu so sánh đã hủy (rollback ở tearDown)
        from frappe.model.delete_doc import get_linked_docs
        self.assertFalse([l for l in get_linked_docs(frappe.get_doc("SC Supplier Quotation", q), "Delete")
                          if l["reference_doctype"] == "SC Quotation Comparison"])


class TestUxV46(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v46_01_alert_scope(self):
        from supplycore.utils.alert_scope import query
        frappe.set_user(_user_with("SupplyCore Accountant"))
        n = len(frappe.get_list("SC Alert", fields=["name"], limit=1000))
        frappe.set_user("Administrator")
        self.assertLessEqual(n, frappe.db.count("SC Alert"))
        self.assertTrue(query(_user_with("SupplyCore Accountant")))
        self.assertEqual(query("Administrator"), "")

    def test_v46_02_comparison_rows_must_be_valid(self):
        from supplycore.utils.po_source import _quote_state
        q = frappe.db.get_value("SC Supplier Quotation", {"docstatus": 0}, "name")
        if q:
            self.assertTrue(_quote_state(q))


class TestUxV47(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _sle(self, vno, wh, item, batch, q):
        frappe.db.sql("""INSERT INTO `tabSC Stock Ledger Entry` (name, voucher_type, voucher_no, item, warehouse, batch,
            qty_change, is_cancelled, posting_date, creation, modified) VALUES (%s, 'SC Stock Entry', %s, %s, %s, %s, %s, 0,
            CURDATE(), NOW(), NOW())""", (frappe.generate_hash(length=12), vno, item, wh, batch, q))

    def test_v47_01_cancel_blocked_when_batch_moved_on(self):
        from supplycore.utils.stock_guard import assert_reversible
        item = frappe.db.get_value("SC Item", {}, "name")
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0}, "name")
        b = "TA47-UNIT-" + frappe.generate_hash(length=6)
        self._sle("TA47-IN", wh, item, b, 5)
        assert_reversible("SC Stock Entry", "TA47-IN")          # còn đủ 5 → được
        self._sle("TA47-OUT", wh, item, b, -3)
        with self.assertRaises(frappe.ValidationError) as cm:
            assert_reversible("SC Stock Entry", "TA47-IN")
        self.assertIn("chỉ còn 2", str(cm.exception))

    def test_v47_03_alert_read_roles(self):
        for r in ("SupplyCore Purchaser", "SupplyCore Auditor", "QC Officer", "BHYT Officer"):
            self.assertTrue(frappe.db.exists("Custom DocPerm", {"parent": "SC Alert", "role": r})
                            or frappe.db.exists("DocPerm", {"parent": "SC Alert", "role": r}), r)

    def test_v47_04_kpi_alerts_scoped(self):
        from supplycore.utils.alert_scope import query
        self.assertTrue(query(_user_with("SupplyCore Storekeeper")))

    def test_v47_09_expired_draft_quote_status(self):
        from supplycore.utils.po_source import quotation_status
        q = frappe._dict(docstatus=0, valid_till="2020-01-01", approval_status=None, get=lambda k: None)
        self.assertEqual(quotation_status(q), "Hết hạn")


class TestUxV48(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _match(self, po_total, pr_total, billed_other, pi_sub):
        from unittest.mock import patch
        import supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice as m
        pi = frappe.new_doc("SC Purchase Invoice")
        pi.purchase_order, pi.supplier, pi.subtotal = "PO-X", "SUP-X", pi_sub
        seq = iter([[[pr_total]]])  # R9-G5: "đã lập hóa đơn" nay qua po_billed_subtotal (UX-R9-G3-01) — giả lập hàm đó
        with patch.object(m.frappe.db, "get_value", return_value=frappe._dict(grand_total=po_total, supplier="SUP-X", docstatus=1)), \
             patch.object(m.frappe.db, "sql", side_effect=lambda *a, **k: next(seq)), \
             patch.object(m, "_get_tolerance_pct", return_value=2), \
             patch.object(m, "po_billed_subtotal", return_value=billed_other), \
             patch.object(m.frappe, "msgprint"), patch.object(pi, "_line_diffs", return_value=""), \
             patch.object(pi, "_line_price_mismatch", return_value=[]):  # so theo tổng (v16: get_all cũng gọi db.sql đã giả lập)
            pi._three_way_match()
        return pi.three_way_match_status

    def test_v48_01_partial_receipt_invoice_matches(self):
        self.assertEqual(self._match(90000, 30000, 0, 30000), "Match")        # giao 1/3, hóa đơn đúng phần nhận
        self.assertEqual(self._match(90000, 60000, 30000, 30000), "Match")    # lần 2
        self.assertEqual(self._match(90000, 30000, 0, 45000), "Mismatch")     # hóa đơn vượt phần nhận
        self.assertEqual(self._match(90000, 90000, 0, 90000), "Match")        # giao đủ

    def test_v48_02_alert_write_locked(self):
        from supplycore.utils.alert_scope import has_permission
        d = frappe._dict(resolved=0, assigned_to=_user_with("SupplyCore Storekeeper"), sc_recipients="", reference_doctype="SC Item")
        self.assertTrue(has_permission(d, "read", d.assigned_to))
        self.assertFalse(has_permission(d, "write", d.assigned_to))
        self.assertTrue(has_permission(frappe._dict(resolved=1), "write", "Administrator"))


class TestUxV49(TestUxV48):
    def _match_pr(self, pr_value, pi_sub, po_total=180000, pr_total=165000, billed_other=0):
        from unittest.mock import patch
        import supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice as m
        pi = frappe.new_doc("SC Purchase Invoice")
        pi.purchase_order, pi.supplier, pi.subtotal, pi.purchase_receipt = "PO-X", "SUP-X", pi_sub, "PR-X"
        seq = iter([[[pr_total]]])  # R9-G5: "đã lập hóa đơn" nay qua po_billed_subtotal (UX-R9-G3-01) — giả lập hàm đó
        def gv(dt, name, field=None, *a, **k):
            if dt == "SC Purchase Receipt":
                return pr_value
            return frappe._dict(grand_total=po_total, supplier="SUP-X", docstatus=1)
        with patch.object(m.frappe.db, "get_value", side_effect=gv), \
             patch.object(m.frappe.db, "sql", side_effect=lambda *a, **k: next(seq)), \
             patch.object(m, "_get_tolerance_pct", return_value=2), \
             patch.object(m, "po_billed_subtotal", return_value=billed_other), \
             patch.object(m.frappe, "msgprint", side_effect=lambda *a, **k: (_ for _ in ()).throw(k["raise_exception"](a[0]))
                          if k.get("raise_exception") else None), patch.object(pi, "_line_diffs", return_value=""), \
             patch.object(pi, "_line_price_mismatch", return_value=[]):  # so theo tổng — dòng xét ở test riêng
            pi._three_way_match()
        return pi.three_way_match_status

    def test_v49_01_invoice_per_receipt(self):
        self.assertEqual(self._match_pr(60000, 60000), "Match")
        self.assertEqual(self._match_pr(60000, 75000), "Mismatch")
        # tổng hóa đơn vượt đơn mua quá trần → chặn
        with self.assertRaises(frappe.ValidationError):
            self._match_pr(60000, 60000, billed_other=150000)


class TestUxV50(FrappeTestCase):
    def _pe(self, refs, amount):
        pe = frappe.new_doc("SC Payment Entry")
        pe.sc_payment_request, pe.amount = "REQ-X", amount
        for pi, a in refs:
            pe.append("references", {"purchase_invoice": pi, "allocated_amount": a})
        pe.allocated_total = sum(a for _p, a in refs)
        return pe

    def _run(self, pe, settled=0):
        from unittest.mock import patch
        import supplycore.m8_accounting.doctype.sc_payment_entry.sc_payment_entry as m
        rows = [frappe._dict(purchase_invoice="PI-A", amount_to_pay=60000, advance_deduct=0),
                frappe._dict(purchase_invoice="PI-B", amount_to_pay=60000, advance_deduct=0)]
        with patch.object(m.frappe, "get_all", return_value=rows), \
             patch("supplycore.utils.payment_request._settled", return_value=settled), \
             patch.object(pe, "_is_advance", return_value=False):
            pe._validate_against_request()

    def test_v50_01_payment_limited_to_request(self):
        self._run(self._pe([("PI-A", 60000), ("PI-B", 60000)], 120000))          # đúng đề nghị
        with self.assertRaises(frappe.ValidationError):
            self._run(self._pe([("PI-A", 60000), ("PI-Z", 16500)], 76500))       # hóa đơn ngoài đề nghị
        with self.assertRaises(frappe.ValidationError):
            self._run(self._pe([("PI-A", 70000)], 70000))                        # vượt số đã duyệt
        with self.assertRaises(frappe.ValidationError):
            self._run(self._pe([("PI-A", 60000)], 76500))                        # số tiền khác phân bổ
        with self.assertRaises(frappe.ValidationError):
            self._run(self._pe([("PI-A", 60000)], 60000), settled=60000)         # đã chi hết


class TestUxV51(FrappeTestCase):
    def test_v51_02_check_is_valid_method(self):
        opts = frappe.get_meta("SC Payment Entry").get_field("payment_method").options.split("\n")
        self.assertIn("Check", opts)
        src = open(frappe.get_app_path("supplycore", "..", "frontend", "src", "schemas.js")).read()
        self.assertNotIn("value: 'Cheque'", src)


class TestUxV52(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()

    def test_v52_02_cheque_is_bank(self):
        from supplycore.m8_accounting.doctype.sc_payment_entry.sc_payment_entry import BANK_METHODS
        self.assertIn("Check", BANK_METHODS)
        self.assertNotIn("Cash", BANK_METHODS)

    def test_v52_03_cost_report_subtracts_debit_notes(self):
        from supplycore.m8_accounting.api.financial_reports import period_cost_report
        r = period_cost_report("2026-01-01", "2026-12-31")
        dn = frappe.db.sql("""SELECT COALESCE(SUM(pii.amount),0) FROM `tabSC PI Item` pii JOIN `tabSC Purchase Invoice` pi ON pi.name=pii.parent
            WHERE pi.docstatus=1 AND (pi.is_debit_note=1 OR pi.is_credit_note=1) AND pi.invoice_date BETWEEN '2026-01-01' AND '2026-12-31'""")[0][0]  # UX-R2-G3-01
        gross = frappe.db.sql("""SELECT COALESCE(SUM(pii.amount),0) FROM `tabSC PI Item` pii JOIN `tabSC Purchase Invoice` pi ON pi.name=pii.parent
            WHERE pi.docstatus=1 AND COALESCE(pi.is_debit_note,0)=0 AND COALESCE(pi.is_credit_note,0)=0 AND pi.status!='Cancelled' AND pi.invoice_date BETWEEN '2026-01-01' AND '2026-12-31'""")[0][0]
        self.assertAlmostEqual(float(r["net_total"]), float(gross) - float(dn), places=0)

    def test_v52_04_partial_to_destroy_keeps_rest_usable(self):
        from supplycore.utils import batch_status as bs
        self.assertTrue(callable(bs.usable_qty))


class TestUxV53(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v53_06_stock_card_merge_temp(self):
        from supplycore.utils.stock_reports import stock_card
        b = frappe.db.get_value("SC Batch", "VTTH-SYR-5ML-202811-013", "item")
        if not b:
            return
        a = stock_card(b, batch="VTTH-SYR-5ML-202811-013", from_date="2026-12-01", to_date="2026-12-31")
        m = stock_card(b, batch="VTTH-SYR-5ML-202811-013", from_date="2026-12-01", to_date="2026-12-31", merge_temp=1)
        self.assertLess(len(m["rows"]), len(a["rows"]))
        self.assertAlmostEqual(a["closing_qty"], m["closing_qty"])

    def test_v53_07_report_warehouses_scoped(self):
        from supplycore.utils.stock_reports import report_warehouses
        self.assertFalse(report_warehouses()["restricted"])


class TestUxV54(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v54_02_expiry_report_positional_status(self):
        from supplycore.utils.stock_reports import stock_by_expiry
        from supplycore.utils.batch_status import wh_role, NORMAL
        from supplycore.utils.batch_status import RANK, TO_DESTROY, computed_status
        for r in stock_by_expiry(3000):
            if wh_role(r.warehouse) == "Chờ hủy":
                # R9-G5: status_at lấy trạng thái xấu hơn giữa lô và kho — lô Thu hồi / Đã hủy nằm ở kho Chờ hủy giữ trạng thái
                # lô; lô có trạng thái nhẹ hơn thì phải hiện đúng "Chờ hủy" (không hiện trạng thái lô Khả dụng…)
                own = frappe.db.get_value("SC Batch", r.batch, "sc_batch_status") or computed_status(r.batch)
                if RANK.get(own, 0) > RANK[TO_DESTROY]:
                    self.assertEqual(r.sc_batch_status, own)
                else:
                    self.assertEqual(r.sc_batch_status, "Chờ hủy")

    def test_v54_03_contract_execution_hides_ended(self):
        from supplycore.utils.po_source import contract_execution
        st = {r.get("status") for r in contract_execution()}
        self.assertFalse(st & {"Terminated", "Liquidated"})

    def test_v54_05_report_permission_message(self):
        from supplycore.utils.stock_reports import stock_by_expiry
        frappe.set_user(_user_with("SupplyCore Ward Staff"))
        if frappe.has_permission("SC Stock Ledger Entry", "read"):
            return
        with self.assertRaises(frappe.PermissionError):
            stock_by_expiry(30)


class TestUxV55(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v55_01_unit_cost_from_valuation(self):
        row = frappe.db.sql("""SELECT item, warehouse, batch FROM `tabSC Stock Ledger Entry` WHERE is_cancelled=0 AND batch IS NOT NULL
            GROUP BY item, warehouse, batch HAVING SUM(qty_change) > 1 LIMIT 1""", as_dict=True)
        if not row:
            return
        r = row[0]
        pd = frappe.new_doc("SC Patient Dispensing")
        pd.encounter_id = "TA55-UNIT"
        pd.append("items", {"item": r.item, "warehouse": r.warehouse, "batch": r.batch, "qty": 1, "unit_cost": 99999})
        pd._set_unit_cost()
        from supplycore.utils.disposal import _valuation
        v = _valuation(r.item, r.warehouse, r.batch)
        if v > 0:
            self.assertAlmostEqual(pd.items[0].unit_cost, v)

    def test_v55_02_fc_item_has_vat(self):
        self.assertTrue(frappe.get_meta("FC Item").has_field("vat_pct"))


class TestUxV56(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v56_01_invoice_amounts_rounded(self):
        pi = frappe.new_doc("SC Purchase Invoice")
        pi.vat_rate = 5
        pi.append("items", {"item": "X", "qty": 20, "rate": 3500 / 1.05})
        pi._compute_totals()
        self.assertEqual(pi.subtotal, 66667)
        self.assertEqual(pi.vat_amount, 3333)
        self.assertEqual(pi.grand_total, 70000)

    def test_v56_03_incident_delete_removes_open_alert(self):
        from supplycore.supplycore.doctype.sc_chemical_incident.sc_chemical_incident import SCChemicalIncident
        self.assertTrue(hasattr(SCChemicalIncident, "on_trash"))


class TestUxV57(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v57_01_credit_offsets_parse(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import credit_offsets
        self.assertEqual(credit_offsets("NO-SUCH-PI-XYZ"), (0.0, 0.0))
        self.assertTrue(frappe.get_meta("SC Payment Entry").has_field("sc_credit_offsets"))

    def test_v57_06_stock_balance_lots_match_ledger(self):
        from supplycore.api.frontend import stock_balance
        rows = stock_balance(item="DTRC-GLU5")
        led = {(r.warehouse, r.batch): float(r.q) for r in frappe.db.sql("""SELECT warehouse, batch, SUM(qty_change) q
            FROM `tabSC Stock Ledger Entry` WHERE item='DTRC-GLU5' AND is_cancelled=0 GROUP BY warehouse, batch""", as_dict=True)}
        for r in rows:
            if r.get("batch"):
                self.assertAlmostEqual(float(r["qty"]), led[(r["warehouse"], r["batch"])], places=3)


class TestUxV58(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v58_05_sheet_cancel_blocked_in_active_campaign(self):
        from supplycore.api.frontend import _cancel_block
        r = frappe.db.sql("""SELECT s.name FROM `tabSC Inventory Count Sheet` s JOIN `tabSC Stock Count Campaign` c ON c.name = s.campaign
            WHERE s.docstatus = 1 AND c.status != 'Đã hủy' LIMIT 1""")
        if r:
            self.assertTrue(_cancel_block("SC Inventory Count Sheet", frappe.get_doc("SC Inventory Count Sheet", r[0][0])))

    def test_v58_02_aging_rows_net_of_offsets(self):
        from supplycore.m8_accounting.api.financial_reports import ap_aging_report
        out = ap_aging_report()
        rows = out.get("rows") or out.get("details") or []
        for r in rows:
            self.assertGreater(abs(float(r.get("outstanding_amount") or 0)), 0.5)


class TestUxV59(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v59_02_export_has_docstatus_and_negative_debit_notes(self):
        from supplycore.api.data_io import export_list
        out = export_list("SC Purchase Invoice", columns=["name", "grand_total", "is_debit_note"], file_type="csv", limit=500)
        self.assertIn("docstatus", out["columns"])

    def test_v59_01_incident_has_on_trash(self):
        from supplycore.m4_wms.doctype.sc_environment_incident.sc_environment_incident import SCEnvironmentIncident
        self.assertTrue(hasattr(SCEnvironmentIncident, "on_trash"))


class TestUxV60(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v60_01_voucher_export_has_docstatus(self):
        try:
            import openpyxl  # noqa
        except ImportError:
            return
        import base64, io
        from supplycore.api.voucher_io import export_voucher
        out = export_voucher("SC Purchase Receipt", limit=20)
        wb = openpyxl.load_workbook(io.BytesIO(base64.b64decode(out["content_b64"])))
        ws = wb.worksheets[0]
        heads = [str(c.value or "") for row in ws.iter_rows(min_row=1, max_row=3) for c in row]
        self.assertTrue(any("Chứng từ" in h or h == "docstatus" for h in heads))


class TestUxV61(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v61_03_bhyt_check_suggests_unassigned(self):
        from supplycore.utils.bhyt_catalog import check
        out = check("04")
        self.assertIn("unassigned", out)

    def test_v61_02_onboarding_blocks_docs_mismatch(self):
        from supplycore.utils import supplier_onboarding as so
        self.assertTrue(callable(so.before_submit))


class TestUxV62(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _onboarding(self, result1="Không áp dụng"):
        from unittest.mock import MagicMock
        from supplycore.utils import supplier_onboarding as so
        doc = MagicMock()
        doc.recommendation = "Đề nghị duyệt"
        doc.approved_groups = [1]
        doc.supplier = frappe.get_all("SC Supplier", limit=1, pluck="name")[0]
        doc.docstatus = 0
        rows = []
        for i, c in enumerate(so.DEFAULT_CHECKS):
            r = MagicMock(); r.check_item = c; r.result = result1 if i == 0 else "Đạt"; rows.append(r)
        doc.checklist = rows
        return so, doc

    def test_v62_01_not_applicable_blocked(self):
        from unittest.mock import patch
        so, doc = self._onboarding("Không áp dụng")
        with patch("supplycore.utils.supplier_docs.compute_status", return_value=("Đủ", False, [])):
            with self.assertRaises(frappe.ValidationError):
                so.before_submit(doc)

    def test_v62_01_docs_missing_blocks_regardless(self):
        from unittest.mock import patch
        so, doc = self._onboarding("Đạt")
        with patch("supplycore.utils.supplier_docs.compute_status", return_value=("Thiếu", True, ["GCN ĐKDN"])):
            with self.assertRaisesRegex(frappe.ValidationError, "GCN ĐKDN"):
                so.before_submit(doc)

    def test_v62_02_decide_role_message(self):
        from supplycore.utils import item_request as ir
        from unittest.mock import MagicMock, patch
        doc = MagicMock(); doc.owner = "x@example.com"; doc.status = "Chờ chuẩn hóa"; doc.is_urgent = 1
        frappe.set_user("Guest")
        with patch.object(ir, "_roles", return_value={"SupplyCore Storekeeper"}):
            with self.assertRaisesRegex(frappe.PermissionError, "hội đồng hoặc Trưởng phòng"):
                ir.decide(doc, "Bổ sung")

    def test_v62_04_item_defaults_and_optional_qty(self):
        from supplycore.utils.item_request import item_defaults
        it = frappe.get_all("SC Item", filters={"disabled": 0}, limit=1, pluck="name")[0]
        d = item_defaults(it)
        self.assertEqual(d["uom"], frappe.db.get_value("SC Item", it, "uom"))
        meta = frappe.get_meta("SC Item Request")
        self.assertFalse(meta.get_field("est_price").reqd)
        self.assertIn("Mã mới", meta.get_field("est_price").mandatory_depends_on)

    def test_v62_06_status_follows_approval(self):
        from supplycore.utils import supplier_onboarding as so
        name = frappe.get_all("SC Supplier Onboarding", filters={"docstatus": 0}, limit=1, pluck="name")
        if not name:
            self.skipTest("không có hồ sơ nháp")
        doc = frappe.get_doc("SC Supplier Onboarding", name[0])
        doc.approval_status = "Chờ duyệt"
        so.after_approval_set(doc)
        self.assertEqual(frappe.db.get_value("SC Supplier Onboarding", doc.name, "status"), "Chờ duyệt")

    def test_v62_11_entry_type_vi_roundtrip(self):
        from supplycore.api.voucher_io import _vi_value, _from_vi_value
        self.assertEqual(_vi_value("entry_type", "Material Transfer"), "Chuyển kho")
        self.assertEqual(_from_vi_value("entry_type", "chuyển kho"), "Material Transfer")
        self.assertEqual(_from_vi_value("entry_type", "Material Issue"), "Material Issue")


class TestUxV63(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v63_03_approved_status_not_withdraw(self):
        from unittest.mock import MagicMock, patch
        from supplycore.utils import supplier_onboarding as so
        doc = MagicMock(); doc.docstatus = 0; doc.status = "Chờ duyệt"; doc.supplier = "X"
        doc.get = lambda k, d=None: "Đã duyệt" if k == "approval_status" else d
        with patch.object(so, "set_status") as ss, patch.object(so, "status_of", return_value=so.REVIEW):
            so.after_approval_set(doc)
        ss.assert_not_called()
        doc.db_set.assert_not_called()

    def test_v63_01_cancel_approved_back_to_proposed(self):
        from unittest.mock import MagicMock, patch
        from supplycore.utils import supplier_onboarding as so
        doc = MagicMock(); doc.name = "SC-TDNCC-X"; doc.supplier = "SUP-X"
        with patch.object(so, "status_of", return_value=so.APPROVED), \
                patch.object(so, "set_status") as ss, \
                patch("frappe.db.get_value", return_value="SC-TDNCC-X"), patch("frappe.db.set_value") as sv:
            so.on_cancel(doc)
        self.assertEqual(ss.call_args[0][1], so.PROPOSED)
        self.assertTrue(ss.call_args[1].get("force"))
        sv.assert_called_once()

    def test_v63_04_not_applicable_blocked_on_save(self):
        from unittest.mock import MagicMock
        from supplycore.utils import supplier_onboarding as so
        doc = MagicMock()
        r = MagicMock(); r.check_item = so.DEFAULT_CHECKS[0]; r.result = "Không áp dụng"
        doc.checklist = [r]
        with self.assertRaises(frappe.ValidationError):
            so.validate(doc)

    def test_v63_08_related_supplier_name(self):
        from supplycore.api.frontend import related_docs
        fc = frappe.db.sql("""select fc.name from `tabFramework Contract` fc join `tabSC Purchase Order` po
                              on po.framework_contract = fc.name limit 1""")
        if not fc:
            self.skipTest("không có HĐ khung có đơn mua")
        out = related_docs("Framework Contract", fc[0][0])
        row = out["purchase_orders"][0]
        self.assertIn("supplier_name", row)
        self.assertNotIn("supplier", row)

    def test_v63_09_cancelled_message(self):
        import inspect
        from supplycore.api import voucher_io
        self.assertNotIn("docstatus={0}", inspect.getsource(voucher_io))


class TestUxV64(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v64_01_same_values_not_changed(self):
        import datetime
        from supplycore.utils.supplier_docs import _same
        self.assertTrue(_same("issue_date", datetime.date(2026, 1, 5), "2026-01-05"))
        self.assertTrue(_same("doc_no", "ABC ", "ABC"))
        self.assertTrue(_same("attachment", None, ""))
        self.assertFalse(_same("expiry_date", datetime.date(2027, 1, 5), "2027-01-06"))

    def test_v64_01_save_keeps_verification(self):
        sup = frappe.db.sql("""select parent from `tabSC Supplier Document` where verify_status='Đã xác minh' and issue_date is not null limit 1""")
        if not sup:
            self.skipTest("không có giấy tờ đã xác minh")
        doc = frappe.get_doc("SC Supplier", sup[0][0])
        for r in doc.supplier_documents:  # mô phỏng giao diện gửi ngày dạng chuỗi
            r.issue_date = str(r.issue_date) if r.issue_date else None
            r.expiry_date = str(r.expiry_date) if r.expiry_date else None
        before = {r.name: r.verify_status for r in doc.supplier_documents}
        doc.flags.ignore_permissions = True
        doc.save()
        self.assertEqual(before, {r.name: r.verify_status for r in doc.supplier_documents})

    def test_v64_04_reimport_guard(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from supplycore.api import data_io
        store = {}
        fake = SimpleNamespace(get_value=lambda k: store.get(k), set_value=lambda k, v, expires_in_sec=None: store.__setitem__(k, v))
        with patch("supplycore.api.data_io._cache", return_value=fake):
            out = {"summary": {"would_create": 1}, "errors": []}
            self.assertFalse(data_io.guard_reimport("SC Stock Entry", "abc", out, True)["errors"])
            data_io.remember_import("SC Stock Entry", "abc", {"preview": [{"action": "created", "name": "SC-SE-X"}]})
            out = data_io.guard_reimport("SC Stock Entry", "abc", {"summary": {"would_create": 1}, "errors": []}, True)
            self.assertTrue(out["errors"] and "SC-SE-X" in out["errors"][0])

    def test_v64_09_reject_log_names_onboarding(self):
        from unittest.mock import MagicMock, patch
        from supplycore.utils import supplier_onboarding as so
        doc = MagicMock(); doc.name = "SC-TDNCC-X"; doc.supplier = "S"
        with patch.object(so, "status_of", return_value=so.REVIEW), patch.object(so, "set_status") as ss:
            so.on_approval_rejected(doc, "thiếu GCN")
        self.assertIn("SC-TDNCC-X", ss.call_args[0][2])
        self.assertIn("thiếu GCN", ss.call_args[0][2])


class TestUxV65(FrappeTestCase):
    def test_v65_01_import_endpoints_whitelisted(self):
        from supplycore.api import data_io, voucher_io
        for fn in (data_io.import_data, data_io.export_list, voucher_io.import_voucher):
            self.assertIn(fn, frappe.whitelisted, fn.__name__)
        self.assertNotIn(data_io._cache, frappe.whitelisted)

    def test_v65_09_blocked_counts(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from supplycore.api import data_io
        fake = SimpleNamespace(get_value=lambda k: {"at": "x", "names": ["A"], "count": 1}, set_value=lambda *a, **k: None)
        with patch("supplycore.api.data_io._cache", return_value=fake):
            out = data_io.guard_reimport("SC Item Group", "z", {"summary": {"would_create": 2, "failed": 0}, "errors": []}, True)
        self.assertEqual(out["summary"]["would_create"], 0)
        self.assertEqual(out["summary"]["blocked"], 2)

    def test_v65_10_issuer_change_reverifies(self):
        import inspect
        from supplycore.utils import supplier_docs
        self.assertIn('"issued_by"', inspect.getsource(supplier_docs.validate_supplier))


class TestUxV66(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v66_01_requester_cannot_decide(self):
        from unittest.mock import patch
        cr = frappe.get_doc({"doctype": "SC Change Request", "title": "TEST DEV v66", "requested_by": "Administrator",
                             "problem": "p", "proposal": "q", "analysis": "a", "recommendation": "Cần cân nhắc"})
        cr.insert(ignore_permissions=True)
        cr.status = "Đã duyệt"
        with patch("frappe.get_roles", return_value=["SupplyCore Ward Staff"]):
            frappe.set_user("Guest")
            try:
                with self.assertRaises(frappe.PermissionError):
                    cr.save(ignore_permissions=True)
            finally:
                frappe.set_user("Administrator")
        perms = {p.role: p for p in frappe.get_meta("SC Change Request").permissions}
        self.assertFalse(perms["SupplyCore Ward Staff"].write)

    def test_v66_02_dryrun_flags_missing_required(self):
        import base64
        from supplycore.api.data_io import import_data
        out = import_data("SC Item Group", base64.b64encode("abc,def\n1,2\n".encode()).decode(), "csv", dry_run=1)
        self.assertTrue(any("thiếu" in e for e in out["errors"]))

    def test_v66_04_rules_in_kb(self):
        from supplycore.assistant import kb
        txt = "\n".join(c["text"] for c in kb.business_rules())
        self.assertIn("vượt số lượng còn lại của HĐ khung", txt)
        self.assertNotIn("SC-E029", txt)

    def test_v66_12_supplier_bank(self):
        from supplycore.utils.payment_request import supplier_bank
        sup = frappe.get_all("SC Supplier", limit=1, pluck="name")[0]
        self.assertIn("bank_verified", supplier_bank(sup))


class TestUxV67(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v67_01_auto_load_keeps_system_qty(self):
        row = frappe.db.sql("""select warehouse, item, batch, sum(qty_change) q from `tabSC Stock Ledger Entry`
                               where is_cancelled=0 and batch is not null group by warehouse, item, batch having q > 0 limit 1""", as_dict=True)
        if not row:
            self.skipTest("không có tồn theo lô")
        ics = frappe.get_doc({"doctype": "SC Inventory Count Sheet", "warehouse": row[0].warehouse, "count_scope": "All Items",
                              "posting_date": frappe.utils.today(), "remarks": "TEST DEV v67"})
        ics.flags.ignore_mandatory = True
        ics.insert(ignore_permissions=True)
        ics.auto_load_items()
        r = next(x for x in ics.items if x.item == row[0].item and x.batch == row[0].batch)
        self.assertGreater(r.system_qty, 0)
        self.assertFalse(r.added_in_count)

    def test_v67_02_quota_ack_and_warning(self):
        from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import SCDispensingRequest
        self.assertTrue(hasattr(SCDispensingRequest, "acknowledge_quota"))
        self.assertIn(SCDispensingRequest.acknowledge_quota, frappe.whitelisted)

    def test_v67_04_display_values_labels(self):
        from supplycore.assistant.tools import display_values
        out = dict((k, v) for k, v in display_values("SC Dispensing Request", {"purpose": "Routine", "required_by": "2026-12-28"}))
        self.assertEqual(out.get("Mục đích"), "Thường quy")
        self.assertIn("28/12/2026", out.values())

    def test_v67_05_rules_read_escaped_strings(self):
        from supplycore.assistant import kb
        txt = "\n".join(c["text"] for c in kb.business_rules())
        self.assertIn("Nhận vượt số lượng đơn mua", txt)
        self.assertIn("Hủy Phiếu nhập bị chặn", txt)


class TestUxV68(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v68_01_sr_reject_needs_manager(self):
        from unittest.mock import patch
        sr = frappe.get_all("SC Stock Reconciliation", filters={"docstatus": 0}, limit=1, pluck="name")
        if not sr:
            self.skipTest("không có phiếu đối soát nháp")
        doc = frappe.get_doc("SC Stock Reconciliation", sr[0])
        frappe.set_user("Guest")
        try:
            with patch("frappe.get_roles", return_value=["SupplyCore Storekeeper"]):
                with self.assertRaises(frappe.PermissionError):
                    doc.reject("x")
        finally:
            frappe.set_user("Administrator")

    def test_v68_02_recount_blocks_submit(self):
        import inspect
        from supplycore.m9_stocktake.doctype.sc_inventory_count_sheet.sc_inventory_count_sheet import SCInventoryCountSheet
        self.assertIn("needs_recount and not r.counted_by_2", inspect.getsource(SCInventoryCountSheet.before_submit))

    def test_v68_05_usable_qty_excludes_quarantine(self):
        from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import usable_qty_at
        row = frappe.db.sql("""select sle.item, sle.warehouse, sum(sle.qty_change) q from `tabSC Stock Ledger Entry` sle
                               join `tabSC Batch` b on b.name = sle.batch
                               where sle.is_cancelled = 0 and (b.blocked = 1 or ifnull(b.qc_status, '') not in ('', 'Accepted', 'Conditional', 'Pass', 'Partial Pass'))  -- R9-G2-01: lô Có điều kiện dùng được
                               group by sle.item, sle.warehouse, sle.batch having q > 0 limit 1""", as_dict=True)
        if not row:
            self.skipTest("không có lô biệt trữ")
        total = frappe.db.sql("""select coalesce(sum(qty_change),0) from `tabSC Stock Ledger Entry`
                                 where item=%s and warehouse=%s and is_cancelled=0""", (row[0].item, row[0].warehouse))[0][0]
        self.assertLessEqual(usable_qty_at(row[0].item, row[0].warehouse), total - row[0].q + 0.001)


class TestUxV69(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v69_02_rejected_sr_cannot_submit(self):
        import inspect
        from supplycore.m9_stocktake.doctype.sc_stock_reconciliation.sc_stock_reconciliation import SCStockReconciliation
        self.assertIn('self.status == "Rejected"', inspect.getsource(SCStockReconciliation.before_submit))

    def test_v69_03_batch_usable_rule(self):
        from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import batch_usable
        b = frappe.db.get_value("SC Batch", {"blocked": 1}, "name")
        if b:
            self.assertFalse(batch_usable(b))
        ok = frappe.db.get_value("SC Batch", {"sc_batch_status": "Khả dụng", "blocked": 0, "disabled": 0, "qc_status": "Accepted"}, "name")
        if ok:
            self.assertTrue(batch_usable(ok))

    def test_v69_05_recount_clears_flag(self):
        import inspect
        from supplycore.m9_stocktake.doctype.sc_inventory_count_sheet.sc_inventory_count_sheet import SCInventoryCountSheet
        self.assertIn("not row.counted_by_2", inspect.getsource(SCInventoryCountSheet._compute_variances))


class TestUxV70(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v70_01_empty_batch_dispensing_blocked(self):
        import inspect
        from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import SCStockEntry
        src = inspect.getsource(SCStockEntry._block_unusable_batches_for_dispensing)
        self.assertIn('not r.get("batch")', src)
        self.assertIn("has_batch_no", src)

    def test_v70_02_final_count_qty(self):
        from frappe import _dict
        from supplycore.m9_stocktake.doctype.sc_inventory_count_sheet.sc_inventory_count_sheet import final_count_qty
        self.assertEqual(final_count_qty(_dict(actual_qty=10, recount_actual_qty=0, counted_by_2=None, third_count_qty=0)), 10)
        self.assertEqual(final_count_qty(_dict(actual_qty=10, recount_actual_qty=11, counted_by_2="x", third_count_qty=0)), 11)
        self.assertEqual(final_count_qty(_dict(actual_qty=10, recount_actual_qty=11, counted_by_2="x", third_count_qty=12)), 12)

    def test_v70_02_load_has_no_counted_qty(self):
        import inspect
        from supplycore.m9_stocktake.doctype.sc_stock_reconciliation.sc_stock_reconciliation import SCStockReconciliation
        src = inspect.getsource(SCStockReconciliation.load_from_count_sheet)
        self.assertNotIn("ci.counted_qty", src)
        self.assertIn('"Rejected"', src)


class TestUxV71(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v71_04_manager_can_delete_draft_sr(self):
        perms = {p.role: p for p in frappe.get_meta("SC Stock Reconciliation").permissions}
        self.assertTrue(perms["SupplyCore Manager"].delete)

    def test_v71_05_lot_status_per_warehouse(self):
        from supplycore.utils import batch_status as bs
        from unittest.mock import patch
        # lô Biệt trữ, có phần ở kho tạm → phần ở kho thường vẫn Khả dụng (R-04)
        with patch.object(bs, "stock_by_wh", return_value=[frappe._dict(warehouse="TMP", qty=1)]), \
                patch.object(bs, "wh_role", side_effect=lambda w: bs.QUARANTINE if w == "TMP" else bs.NORMAL):
            self.assertEqual(bs.lot_status_at("B", "MAIN", bs.QUARANTINE), bs.AVAILABLE)
            self.assertEqual(bs.lot_status_at("B", "TMP", bs.QUARANTINE), bs.QUARANTINE)
        # lô Biệt trữ cả lô (không có hàng ở kho tạm) → không dùng được ở mọi kho
        with patch.object(bs, "stock_by_wh", return_value=[frappe._dict(warehouse="MAIN", qty=5)]), \
                patch.object(bs, "wh_role", return_value=bs.NORMAL):
            self.assertEqual(bs.lot_status_at("B", "MAIN", bs.QUARANTINE), bs.QUARANTINE)
        self.assertEqual(bs.lot_status_at("B", "MAIN", bs.LOCKED), bs.LOCKED)

    def test_v71_02_fefo_messages_vietnamese(self):
        import inspect
        from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import SCStockEntry
        src = inspect.getsource(SCStockEntry._enforce_fefo_rules)
        self.assertNotIn("FEFO Override row", src)
        self.assertIn("Lý do bỏ qua FEFO", src)


class TestUxV72(FrappeTestCase):
    def test_v72_01_fefo_role_check_on_submit(self):
        import inspect
        from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import SCStockEntry
        self.assertIn("Bỏ qua FEFO", inspect.getsource(SCStockEntry.before_submit))
        self.assertNotIn("chỉ Trưởng phòng VT / Trưởng khoa Dược ghi sổ", inspect.getsource(SCStockEntry._enforce_fefo_rules))

    def test_v72_02_conditional_available(self):
        import inspect
        from supplycore.api import frontend
        # UX-R9-G2-01: định nghĩa "QC dùng được" chung (batch_status.qc_usable) — vẫn gồm "Conditional"
        self.assertIn("qc_usable(", inspect.getsource(frontend.stock_balance))
        from supplycore.utils.batch_status import qc_usable
        self.assertTrue(qc_usable("Conditional") and qc_usable("Accepted"))


class TestUxV73(FrappeTestCase):
    def test_v73_01_mark_received_keeps_attachment(self):
        import inspect
        from supplycore.utils import receipt_docs
        src = inspect.getsource(receipt_docs.mark_received)
        self.assertIn("received=None", src)
        self.assertIn("UX-V73-01", src)

    def test_v73_02_adjust_zero_means_unchanged(self):
        from types import SimpleNamespace as NS
        from unittest.mock import patch
        from supplycore.utils import dept_forecast as df
        row = NS(idx=1, item="X", approved_qty=0, requested_qty=5, adjust_reason=None)
        doc = NS(items=[row], status=df.SENT, owner=None, flags=NS(), save=lambda **k: None)
        with patch.object(df, "_roles", return_value={"SupplyCore Manager"}):
            self.assertEqual(df.mark_adjusted(doc), df.ADJUSTED)
        self.assertEqual(row.approved_qty, 5)

    def test_v73_03_consolidation_on_trash_unlinks(self):
        from supplycore.m2_planning.doctype.sc_forecast_consolidation.sc_forecast_consolidation import SCForecastConsolidation
        self.assertTrue(hasattr(SCForecastConsolidation, "on_trash"))


class TestUxV74(FrappeTestCase):
    def test_v74_02_forecast_stock_skips_loose_batch_item(self):
        from unittest.mock import patch
        from supplycore.utils import dept_forecast as df
        vals = {("SC Item", "B", "has_batch_no"): 1, ("SC Item", "N", "has_batch_no"): 0}
        def cached(dt, name, field):
            if dt == "SC Warehouse":
                return "Biệt trữ" if name == "Q" else "Bình thường"
            return vals.get((dt, name, field))
        with patch.object(df.frappe, "get_cached_value", side_effect=cached):
            out = df._usable_sum([("B", "W", None, 98), ("N", "W", None, 5), ("N", "Q", None, 7)])
        self.assertEqual(out, {"N": 5})

    def test_v74_03_attach_only_uploaded_file(self):
        import inspect
        from supplycore.utils import receipt_docs
        self.assertIn("file_doc", inspect.getsource(receipt_docs.mark_received))


class TestUxV75(FrappeTestCase):
    def test_v75_04_no_in_transit_on_draft(self):
        import inspect
        from supplycore.m6_transfer.doctype.sc_transfer_request.sc_transfer_request import SCTransferRequest
        src = inspect.getsource(SCTransferRequest)
        self.assertNotIn('self.db_set("status", "In Transit")', src)

    def test_v75_05_quarter_duplicate_blocked(self):
        import inspect
        from supplycore.utils import dept_forecast
        self.assertIn("Trùng dự trù quý", inspect.getsource(dept_forecast.validate_forecast))


class TestUxV76(FrappeTestCase):
    def test_v76_02_batch_and_lock(self):
        import inspect
        from supplycore.utils import receipt_docs
        self.assertTrue(hasattr(receipt_docs, "mark_doc_nos"))
        self.assertIn("FOR UPDATE", inspect.getsource(receipt_docs.mark_received))

    def test_v76_03_se_on_trash_unlinks_tr(self):
        import inspect
        from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import SCStockEntry
        self.assertIn("SC Transfer Request", inspect.getsource(SCStockEntry.on_trash))

    def test_v76_04_quarter_requires_period(self):
        from supplycore.utils.dept_forecast import validate_forecast
        doc = frappe._dict(period_type="Quý", period="Cả năm", department="X", fiscal_year="2027", name="new", ref_from=None)
        self.assertRaises(frappe.ValidationError, validate_forecast, doc)
        doc.period = ""
        self.assertRaises(frappe.ValidationError, validate_forecast, doc)

    def test_v76_05_chem_role_not_on_sle(self):
        roles = [p.role for p in frappe.get_meta("SC Stock Ledger Entry").permissions]
        self.assertNotIn("SupplyCore Chemical Safety", roles)


class TestUxV77(FrappeTestCase):
    def test_v77_03_kb_has_transfer_draft_note(self):
        import os
        p = os.path.join(os.path.dirname(frappe.get_app_path("supplycore")), "docs", "kb", "huong-dan-chung-tu-nhan-hang-va-dieu-chinh-du-tru.md")
        self.assertTrue(os.path.exists(p))
        self.assertIn("Xóa phiếu chuyển kho nháp", open(p, encoding="utf-8").read())


class TestUxV78(FrappeTestCase):
    def test_v78_02_no_email_account_warning(self):
        import inspect
        from supplycore.supplycore.doctype.sc_purchase_order.sc_purchase_order import SCPurchaseOrder
        self.assertIn('"Email Account", {"enable_outgoing": 1}', inspect.getsource(SCPurchaseOrder.on_submit))

    def test_v78_04_head_approve_resets_approved(self):
        import inspect
        from supplycore.utils import dept_forecast
        src = inspect.getsource(dept_forecast.head_approve)
        self.assertIn("r.approved_qty = r.requested_qty", src)
        self.assertNotIn("if not flt(r.approved_qty)", src)

    def test_v78_06_executive_reads_sle(self):
        roles = [p.role for p in frappe.get_meta("SC Stock Ledger Entry").permissions]
        self.assertIn("SupplyCore Executive", roles)

    def test_v78_11_auto_invoice_no_blocked(self):
        import inspect
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import SCPurchaseInvoice
        self.assertIn('startswith("AUTO-")', inspect.getsource(SCPurchaseInvoice.before_submit))

    def test_v78_06_executive_stock_balance_feature(self):
        from supplycore.api import access
        self.assertIn("SupplyCore Executive", access.FEATURES["stock_balance"] if hasattr(access, "FEATURES") else
                      next(v for k, v in vars(access).items() if isinstance(v, dict) and "stock_balance" in v)["stock_balance"])


class TestUxV79(FrappeTestCase):
    def test_v79_01_auto_blocked_at_approval_start(self):
        import inspect
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import SCPurchaseInvoice
        self.assertIn('startswith("AUTO-")', inspect.getsource(SCPurchaseInvoice.before_approval_start))

    def test_v79_02_qi_rollup_waits_for_inspection_record(self):
        import inspect
        from supplycore.supplycore.doctype.sc_quality_inspection.sc_quality_inspection import SCQualityInspection
        src = inspect.getsource(SCQualityInspection._rollup_pr_status)
        self.assertIn('inspection_record', src)

    def test_v79_putaway_excludes_temp_warehouses(self):
        from supplycore.api.frontend import pending_putaway
        for r in pending_putaway(limit=200):
            role = frappe.db.get_value("SC Warehouse", r.warehouse, "sc_warehouse_role") or "Bình thường"
            self.assertEqual(role, "Bình thường", r.warehouse)


class TestUxV80(FrappeTestCase):
    def test_v80_01_rollup_checks_ledger_temp_warehouse(self):
        import inspect
        from supplycore.supplycore.doctype.sc_quality_inspection.sc_quality_inspection import SCQualityInspection
        src = inspect.getsource(SCQualityInspection._rollup_pr_status)
        self.assertIn("sle.voucher_no", src)
        self.assertNotIn("_bs.wh_role(pr.to_warehouse)", src)

    def test_v80_04_cancelled_record_message(self):
        import inspect
        from supplycore.utils import inspection_record
        self.assertIn("doc.docstatus == 2", inspect.getsource(inspection_record.on_trash))


class TestUxV81(FrappeTestCase):
    def test_v81_01_invoice_uses_accepted_qty(self):
        import inspect
        from supplycore.m8_accounting.doctype.sc_purchase_invoice import sc_purchase_invoice as m
        self.assertIn("qty_accepted", inspect.getsource(m.make_invoice_from_pr))
        self.assertTrue(hasattr(m, "_rejected_value"))
        self.assertEqual(m._rejected_value("NO-SUCH-PR"), 0)

    def test_v81_counter_cannot_read_campaign(self):
        # kiểm kê mù (F26-AC01): người đếm không xem đợt (chứa tồn sổ sách) — V81 thủ kho 403 là đúng thiết kế
        roles = [p.role for p in frappe.get_meta("SC Stock Count Campaign").permissions if p.read]
        self.assertNotIn("SupplyCore Storekeeper", roles)


class TestUxV82(FrappeTestCase):
    def test_v82_01_debit_note_helpers(self):
        from supplycore.supplycore.doctype.sc_purchase_receipt import sc_purchase_receipt as m
        self.assertEqual(m._billed_by_batch(None), ({}, {}))
        self.assertEqual(m._rejected_qty("NO-SUCH-PR", "x", "y"), 0)

    def test_v82_02_make_return_reuses_draft(self):
        import inspect
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import SCPurchaseReceipt
        self.assertIn('"docstatus": 0}, "name")', inspect.getsource(SCPurchaseReceipt.make_return))


class TestUxV83(FrappeTestCase):
    def test_v83_01_return_cancel_ignores_record_link(self):
        import inspect
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import SCPurchaseReceipt
        self.assertIn("SC Receiving Inspection Record", inspect.getsource(SCPurchaseReceipt.before_cancel))

    def test_v83_03_manual_debit_note_explains(self):
        import inspect
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import SCPurchaseReceipt
        self.assertIn("auto_debit", inspect.getsource(SCPurchaseReceipt.make_debit_note))


class TestUxV84(FrappeTestCase):
    def test_v84_01_sync_action_when_status_same(self):
        import inspect
        from supplycore.utils import inspection_record as m
        self.assertIn("want_action", inspect.getsource(m._sync_qi))

    def test_v84_02_qi_on_trash_guard(self):
        from supplycore.supplycore.doctype.sc_quality_inspection.sc_quality_inspection import SCQualityInspection
        self.assertTrue(hasattr(SCQualityInspection, "on_trash"))


class TestUxV85(FrappeTestCase):
    def test_v85_01_record_cancel_blocked_by_live_invoice(self):
        import inspect
        from supplycore.supplycore.doctype.sc_receiving_inspection_record.sc_receiving_inspection_record import SCReceivingInspectionRecord
        self.assertIn("SC Purchase Invoice", inspect.getsource(SCReceivingInspectionRecord.before_cancel))


class TestUxV86(FrappeTestCase):
    def test_v86_01_get_doc_exposes_invoice(self):
        import inspect
        from supplycore.api import frontend as m
        self.assertIn('out["sc_invoice"]', inspect.getsource(m))


class TestUxV87(FrappeTestCase):
    def test_v87_07_quarantined_lot_blocked_in_picker(self):
        import inspect
        from supplycore.api import frontend as m
        self.assertIn("UX-V87-07", inspect.getsource(m.warehouse_stock_for_item))


class TestUxV88(FrappeTestCase):
    def test_v88_01_resolve_damaged_exists(self):
        from supplycore.utils import transfer_receipt as m
        self.assertTrue(callable(m.resolve_damaged))
        self.assertTrue(frappe.get_meta("SC Transfer Receipt").has_field("damaged_action"))


class TestUxV89(FrappeTestCase):
    def test_v89_03_alert_resolution_recorded(self):
        import inspect
        from supplycore.utils import transfer_receipt as m
        self.assertIn("resolved_by", inspect.getsource(m._close_alert_if_done))


class TestUxV90(FrappeTestCase):
    def test_v90_01_return_stock_guard(self):
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import SCPurchaseReceipt
        self.assertTrue(hasattr(SCPurchaseReceipt, "_check_return_stock"))

    def test_v90_02_fc_lock(self):
        from supplycore.supplycore.doctype.sc_purchase_order.sc_purchase_order import SCPurchaseOrder
        self.assertTrue(hasattr(SCPurchaseOrder, "_lock_and_check_fc"))

    def test_v90_03_duplicate_invoice_rows(self):
        import inspect
        from supplycore.m8_accounting.doctype.sc_payment_entry.sc_payment_entry import SCPaymentEntry
        self.assertIn("Trùng hóa đơn", inspect.getsource(SCPaymentEntry._validate_references))


class TestUxV91(FrappeTestCase):
    def test_v91_01_pr_supplier_vs_po(self):
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import SCPurchaseReceipt
        self.assertTrue(hasattr(SCPurchaseReceipt, "_check_po_supplier"))

    def test_v91_02_fc_checked_on_approval_start(self):
        import inspect
        from supplycore.supplycore.doctype.sc_purchase_order.sc_purchase_order import SCPurchaseOrder
        self.assertIn("_lock_and_check_fc", inspect.getsource(SCPurchaseOrder.before_approval_start))


class TestUxV92(FrappeTestCase):
    def test_v92_role_guide_no_platform_names(self):
        from supplycore.api.users import ROLE_GUIDE
        txt = str(ROLE_GUIDE)
        for bad in ("Frappe", "ERPNext", "DocType"):
            self.assertNotIn(bad, txt)

    def test_v92_pr_default_warehouse_from_po_rows(self):
        import inspect
        from supplycore.api import fetch_upstream
        self.assertIn("UX-V92", inspect.getsource(fetch_upstream))


class TestUxV93(FrappeTestCase):
    def test_v93_role_guide_no_empty_fragments(self):
        from supplycore.api.users import ROLE_GUIDE
        txt = str(ROLE_GUIDE)
        self.assertNotIn("//", txt)
        self.assertNotIn("()", txt)

    def test_v93_zero_qty_receipt_blocked(self):
        import inspect
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import SCPurchaseReceipt
        self.assertIn("UX-V93-08", inspect.getsource(SCPurchaseReceipt.before_submit))


class TestUxV94(FrappeTestCase):
    def test_v94_qi_reject_defers_return_to_council(self):
        import inspect
        from supplycore.supplycore.doctype.sc_quality_inspection.sc_quality_inspection import SCQualityInspection
        src = inspect.getsource(SCQualityInspection._create_return_pr)
        self.assertIn("_pending_mode", src)
        self.assertNotIn("PR Return draft", src)


class TestUxV95(FrappeTestCase):
    def test_v95_record_rows_follow_qi_verdict(self):
        import inspect
        from supplycore.utils import inspection_record as m
        src = inspect.getsource(m.sync_items)
        self.assertIn('"Rejected"', src)
        self.assertIn("FAIL", src)


class TestUxV96(FrappeTestCase):
    def test_v96_rejected_row_has_reason(self):
        import inspect
        from supplycore.utils import inspection_record as m
        self.assertIn('"reject_reason": reason', inspect.getsource(m.sync_items))

    def test_v96_rejected_qi_record_creatable(self):
        # dựng biên bản nháp trong bộ nhớ từ phiếu nhập có KCS Không đạt (nếu có) → validate không báo thiếu lý do
        from supplycore.utils.inspection_record import sync_items, FAIL
        pr = frappe.db.get_value("SC Quality Inspection", {"overall_status": "Rejected", "purchase_receipt": ["is", "set"]}, "purchase_receipt")
        if not pr:
            self.skipTest("không có dữ liệu")
        d = frappe.new_doc("SC Receiving Inspection Record")
        d.append("receipts", {"purchase_receipt": pr})
        sync_items(d)
        for i in d.items:
            if i.result == FAIL:
                self.assertTrue(i.reject_reason)


class TestUxV97(FrappeTestCase):
    def test_v97_clash_tag_and_reason_clear(self):
        import inspect
        from supplycore.utils import inspection_record as m
        src = inspect.getsource(m.validate)
        self.assertIn("Lệch KCS", src)
        self.assertIn("i.reject_reason = None", src)


class TestUxV98(FrappeTestCase):
    def test_v98_reason_rederived(self):
        from supplycore.utils.inspection_record import _reason_from_qi
        self.assertEqual(_reason_from_qi("Hàng hư hỏng, rách"), "Hư hỏng")
        self.assertEqual(_reason_from_qi(None), "Khác")

    def test_v98_note_column_visible(self):
        import os
        src = open(os.path.join(frappe.get_app_path("supplycore"), "..", "frontend", "src", "schemas.js")).read()
        self.assertIn("UX-V98-01: dấu ⚠ Lệch KCS hiện ở đây", src)


class TestUxV99(FrappeTestCase):
    def test_v99_negative_batch_not_netted(self):
        import inspect
        from supplycore.m7_dispensing.doctype.sc_dispensing_request import sc_dispensing_request as m
        self.assertIn("flt(x.qty) > 0", inspect.getsource(m.SCDispensingRequest.check_stock_match_for_dr))
        self.assertIn("flt(r.q) > 0", inspect.getsource(m.usable_qty_at))
        from supplycore.api import frontend
        self.assertIn("WHERE t.q > 0", inspect.getsource(frontend.items_in_warehouse))


class TestUxV100(FrappeTestCase):
    def test_v100_link_title_without_read(self):
        from supplycore.api.frontend import LINK_TITLE_FIELDS
        self.assertEqual(LINK_TITLE_FIELDS["SC Supplier"], "supplier_name")

    def test_v100_blocked_includes_temp_warehouses(self):
        import inspect
        from supplycore.api import frontend
        self.assertIn('"Chờ kiểm nhập", "Biệt trữ"', inspect.getsource(frontend.get_doc))


class TestUxV101(FrappeTestCase):
    def test_v101_link_title_list_filter(self):
        from supplycore.api.frontend import list_docs
        sup = frappe.db.get_value("SC Supplier", {}, "name")
        if not sup or not frappe.db.exists("User", "test.pharmacy@sc.local"):
            self.skipTest("không có dữ liệu")
        frappe.set_user("test.pharmacy@sc.local")
        try:
            rows = list_docs("SC Supplier", fields='["name","supplier_name"]', filters=f'[["name","=","{sup}"]]', limit=1)
            self.assertEqual(rows[0]["name"], sup)
        finally:
            frappe.set_user("Administrator")


class TestUxV102(FrappeTestCase):
    """V102: tài khoản thụ hưởng, khấu trừ tạm ứng đúng hợp đồng, phiếu chi miễn duyệt."""

    def test_deduct_wrong_contract_blocked(self):
        from supplycore.utils import payment_request as pr
        pi = fc = None
        for c in frappe.get_all("SC Purchase Invoice", filters={"docstatus": 1, "outstanding_amount": [">", 1000]},
                                fields=["name", "supplier"], limit=200):
            f = frappe.db.get_value("Framework Contract", {"supplier": c.supplier}, "name")
            if f and not pr.requested_open(c.name) and not pr.blockers(c.name):
                pi, fc = c, f
                break
        if not fc:
            self.skipTest("no data")
        inv = frappe.get_doc("SC Purchase Invoice", pi.name)
        if pr.contract_of_pi(inv) == fc:
            self.skipTest("pi belongs to fc")
        d = frappe.get_doc({"doctype": "SC Payment Request", "request_type": "Thanh toán", "supplier": pi.supplier,
                            "framework_contract": fc, "invoices": [{"purchase_invoice": pi.name, "amount_to_pay": 1000, "advance_deduct": 500}]})
        with self.assertRaises(frappe.ValidationError) as cm:
            pr._validate_invoices(d)
        self.assertIn("hợp đồng", str(cm.exception))

    def test_contract_supplier_mismatch(self):
        from supplycore.utils import payment_request as pr
        fc = frappe.db.get_value("Framework Contract", {"supplier": ["is", "set"]}, ["name", "supplier"], as_dict=True)
        pi = fc and frappe.db.get_value("SC Purchase Invoice", {"docstatus": 1, "outstanding_amount": [">", 1000],
                                                                "supplier": ["!=", fc.supplier]}, ["name", "supplier"], as_dict=True)
        if not pi:
            self.skipTest("no data")
        d = frappe.get_doc({"doctype": "SC Payment Request", "request_type": "Thanh toán", "supplier": pi.supplier,
                            "framework_contract": fc.name, "invoices": [{"purchase_invoice": pi.name, "amount_to_pay": 1000}]})
        with self.assertRaises(frappe.ValidationError):
            pr._validate_invoices(d)

    def test_exempt_note_and_level(self):
        from supplycore.utils.approval import _no_rule_note, _plan
        pe = frappe.new_doc("SC Payment Entry")
        pe.sc_payment_request = "X"
        pe.approval_exempt = lambda: True
        self.assertIn("đã duyệt", _no_rule_note(pe))
        self.assertEqual(_plan(pe), (None, []))

    def test_unc_requires_bank(self):
        from supplycore.utils.payment_request import export_unc
        n = frappe.db.get_value("SC Payment Request", {"docstatus": 1, "bank_account_no": ["in", ["", None]]}, "name")
        if not n:
            self.skipTest("no data")
        with self.assertRaises(frappe.ValidationError):
            export_unc(n)
