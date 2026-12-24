"""UX-R8-G3: lỗi lượt test 8 nhóm G3 (kế toán – thanh toán – kho). Không phụ thuộc dữ liệu tester; mọi ghi đều rollback."""
import os
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, nowdate

KT = "test.accountant@sc.local"
KTT = "test.ktt@sc.local"


def _src(*parts):
    return open(os.path.join(frappe.get_app_path("supplycore"), "..", "frontend", "src", *parts), encoding="utf-8").read()


def _item(stock):
    return frappe.db.get_value("SC Item", {"is_stock_item": 1 if stock else 0, "disabled": 0}, "name")


class TestUxR8G3(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---------------- R8-G3-01 ----------------
    def _pi(self, item, **kw):
        sup = frappe.db.get_value("SC Supplier", {}, "name")
        d = frappe.get_doc(dict({"doctype": "SC Purchase Invoice", "supplier": sup, "invoice_date": nowdate(),
                                 "subtotal": 1200000, "vat_amount": 96000, "grand_total": 1296000,
                                 "items": [{"item": item, "qty": 1, "rate": 1200000, "amount": 1200000}]}, **kw))
        d.name = "R8G3-PI-TEST"
        return d

    def _entries(self, doc):
        from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry
        with patch.object(SCGLEntry, "post_journal") as pj:
            doc._post_gl_entries()
        return pj.call_args.kwargs["entries"]

    def test_01_service_invoice_debits_expense_not_152(self):
        it = _item(False)
        if not it or not frappe.db.exists("SC GL Account", {"account_code": "642"}):
            self.skipTest("Thiếu vật tư không quản lý kho / TK 642")
        frappe.db.set_single_value("SupplyCore Settings", "service_expense_account", None)
        ent = self._entries(self._pi(it, service_invoice=1))
        accs = {frappe.db.get_value("SC GL Account", e["account"], "account_code"): e for e in ent}
        self.assertIn("642", accs)
        self.assertNotIn("152", accs)
        self.assertEqual(flt(accs["642"]["debit"]), 1200000)
        self.assertEqual(flt(accs["1331"]["debit"]), 96000)
        self.assertEqual(flt(accs["331"]["credit"]), 1296000)

    def test_01_configured_expense_account_used(self):
        it = _item(False)
        acc = frappe.db.get_value("SC GL Account", {"account_code": "811"}, "name")
        if not it or not acc:
            self.skipTest("Thiếu dữ liệu")
        frappe.db.set_single_value("SupplyCore Settings", "service_expense_account", acc)
        ent = self._entries(self._pi(it, service_invoice=1))
        self.assertEqual(ent[0]["account"], acc)

    def test_01_goods_invoice_still_152(self):
        it = _item(True)
        if not it:
            self.skipTest("Thiếu vật tư quản lý kho")
        ent = self._entries(self._pi(it))
        self.assertEqual(frappe.db.get_value("SC GL Account", ent[0]["account"], "account_code"), "152")
        # có phiếu nhập → luôn 152 dù vật tư không quản lý kho
        it2 = _item(False)
        if it2:
            ent = self._entries(self._pi(it2, purchase_receipt="X"))
            self.assertEqual(frappe.db.get_value("SC GL Account", ent[0]["account"], "account_code"), "152")

    # ---------------- R8-G3-02 ----------------
    def _sup(self):
        s = frappe.get_doc({"doctype": "SC Supplier", "supplier_name": "R8G3 NCC test", "bank_account_no": "0451000888999",
                            "bank_name": "VCB", "bank_verified": 1})
        s.name = "R8G3-SUP-TEST"
        s.db_insert()
        frappe.db.set_value("SC Supplier", s.name, {"bank_verified": 1, "bank_account_no": "0451000888999", "bank_name": "VCB"},
                            update_modified=False)
        return s.name

    def _raw_pi(self, name, sup, out, due, inv_date, debit_note=False):
        d = frappe.get_doc({"doctype": "SC Purchase Invoice", "supplier": sup, "invoice_date": inv_date, "due_date": due,
                            "subtotal": abs(out), "grand_total": abs(out), "outstanding_amount": out,
                            "is_debit_note": 1 if debit_note else 0, "status": "Approved"})
        d.name = name
        d.docstatus = 1
        d.db_insert()

    def test_02_same_due_debit_note_request_equals_schedule(self):
        from supplycore.utils import payment_request as pr
        sup = self._sup()
        due = add_days(nowdate(), 30)
        # 4 hóa đơn cùng hạn, tạo theo thứ tự tên ngược ngày HĐ để thử khóa phụ
        self._raw_pi("R8G3-PI-D", sup, 308000, due, add_days(nowdate(), -1))
        self._raw_pi("R8G3-PI-C", sup, 200000, due, add_days(nowdate(), -3))
        self._raw_pi("R8G3-PI-B", sup, 100000, due, add_days(nowdate(), -3))
        self._raw_pi("R8G3-PI-A", sup, 150000, due, add_days(nowdate(), -2))
        self._raw_pi("R8G3-DN-1", sup, -145000, None, add_days(nowdate(), -1), debit_note=True)
        with patch.object(pr, "blockers", side_effect=lambda *a: []):
            rows = pr.schedule(sup)
            self.assertEqual([r.name for r in rows], ["R8G3-PI-B", "R8G3-PI-C", "R8G3-PI-A", "R8G3-PI-D"])
            # giấy báo nợ 145.000 cấn vào hóa đơn đầu tiên (100.000) rồi 45.000 vào hóa đơn kế
            avail = {r.name: r.available for r in rows}
            self.assertEqual(avail, {"R8G3-PI-B": 0, "R8G3-PI-C": 155000, "R8G3-PI-A": 150000, "R8G3-PI-D": 308000})
            # màn lịch toàn bộ (mọi NCC) phân bổ giống hệt màn lọc theo NCC
            full = {r.name: r.available for r in pr.schedule() if r.supplier == sup}
            self.assertEqual(full, avail)
            name = pr.create_request(sup, ["R8G3-PI-C"])
        req = frappe.get_doc("SC Payment Request", name)
        self.assertEqual(flt(req.invoices[0].amount_to_pay), 155000)

    def test_02_allocate_shared(self):
        from supplycore.utils import payment_request as pr
        rows = [frappe._dict(name=n, supplier="S", available=a) for n, a in (("x", 50), ("y", 300))]
        with patch.object(pr, "supplier_credits", return_value={"S": {"left": 120.0, "names": ["DN"]}}):
            pr.allocate_debit_notes(rows)
        self.assertEqual([r.available for r in rows], [0, 230])
        self.assertEqual(rows[1].credit_applied, 70)

    # ---------------- R8-G3-03 ----------------
    def test_03_preview_labels_vietnamese(self):
        from supplycore.utils import backdate_post as bp
        name = frappe.db.get_value("SC Stock Entry", {"docstatus": 0, "entry_type": "Material Receipt"}, "name")
        if not name:
            self.skipTest("Không có phiếu nhập kho nháp")
        with patch.object(bp, "_in_queue", return_value=True):
            out = bp.backdate_preview("SC Stock Entry", name)
        vals = {h["label"]: h["value"] for h in out["header"]}
        self.assertEqual(vals.get("Loại giao dịch"), "Nhập kho")
        labels = {c["label"] for t in out["tables"] for c in t["columns"]}
        for en in ("UOM", "Source Bin", "Target Bin", "PI"):
            self.assertNotIn(en, labels)

    def test_03_payment_method_vietnamese(self):
        from supplycore.utils import backdate_post as bp
        name = frappe.db.get_value("SC Payment Entry", {"docstatus": 0, "payment_method": "Bank Transfer"}, "name")
        if not name:
            self.skipTest("Không có phiếu chi nháp")
        with patch.object(bp, "_in_queue", return_value=True):
            out = bp.backdate_preview("SC Payment Entry", name)
        self.assertIn("Chuyển khoản", [h["value"] for h in out["header"]])
        labels = {c["label"] for t in out["tables"] for c in t["columns"]}
        self.assertNotIn("PI", labels)

    # ---------------- R8-G3-04 ----------------
    def test_04_split_recomputes_running_balance(self):
        from supplycore.api.wms import _split_sle
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        it = _item(True)
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0}, "name")
        if not it or not wh:
            self.skipTest("Thiếu dữ liệu")
        batch = "R8G3-BATCH-T"
        b = frappe.get_doc({"doctype": "SC Batch", "item": it, "batch_no": batch})
        b.name = batch
        b.db_insert()
        src = SCStockLedgerEntry.post(it, wh, 20, "SC Stock Entry", "R8G3-SE-T", batch=batch, valuation_rate=15000)
        for q in (3, 4, 5, 2.5):
            _split_sle(src, q)
        rows = frappe.db.sql("""SELECT qty_change, balance_qty, stock_value FROM `tabSC Stock Ledger Entry`
            WHERE batch = %s AND is_cancelled = 0 ORDER BY posting_date, posting_time, creation, name""", batch, as_dict=True)
        run = 0
        for r in rows:
            run += flt(r.qty_change)
            self.assertAlmostEqual(flt(r.balance_qty), run)
            self.assertAlmostEqual(flt(r.stock_value), run * 15000)
        self.assertAlmostEqual(run, 20)
        self.assertEqual([flt(r.balance_qty) for r in rows], [5.5, 8.5, 12.5, 17.5, 20])

    # ---------------- R8-G3-05 ----------------
    def _pending_se(self):
        from supplycore.utils.backdate_post import MARK
        name = frappe.db.get_value("SC Stock Entry", {"docstatus": 0}, "name")
        if not name or not frappe.db.exists("User", KTT):
            self.skipTest("Thiếu dữ liệu")
        frappe.get_doc({"doctype": "ToDo", "allocated_to": KTT, "reference_type": "SC Stock Entry", "reference_name": name,
                        "description": f"{MARK} test R8-G3-05", "status": "Open"}).insert(ignore_permissions=True)
        return name

    def test_05_request_twice_no_duplicate_comment(self):
        from supplycore.utils import backdate_post as bp
        name = self._pending_se()
        n0 = frappe.db.count("Comment", {"reference_name": name, "content": ["like", "Chuyển Kế toán trưởng ghi sổ lùi ngày%"]})
        with patch.object(bp, "backdate_exceeded", return_value=frappe._dict(date=None, base=None, days=9, limit=3)):
            out = bp.request_backdate_post("SC Stock Entry", name)
        self.assertTrue(out.get("already"))
        self.assertEqual(frappe.db.count("Comment", {"reference_name": name,
                                                     "content": ["like", "Chuyển Kế toán trưởng ghi sổ lùi ngày%"]}), n0)

    def test_05_lock_while_pending_and_withdraw(self):
        from supplycore.utils import backdate_post as bp
        name = self._pending_se()
        doc = frappe.get_doc("SC Stock Entry", name)
        before = frappe.get_doc("SC Stock Entry", name)
        doc.remarks = (doc.remarks or "") + " sửa R8G3"
        doc._doc_before_save = before
        with patch.object(bp, "_is_ktt", return_value=False):
            with self.assertRaises(frappe.ValidationError) as cm:
                bp.lock_while_pending(doc)
            self.assertIn("Rút lại", str(cm.exception))
            with self.assertRaises(frappe.ValidationError):
                bp.block_trash_while_pending(doc)
            st = bp.backdate_status("SC Stock Entry", name)
            self.assertTrue(st["pending"])
            self.assertTrue(st["can_withdraw"])
            bp.withdraw_backdate_request("SC Stock Entry", name)
            self.assertFalse(bp.is_pending("SC Stock Entry", name))
            bp.lock_while_pending(doc)  # đã rút lại → sửa được
        # KTT vẫn sửa được khi đang chờ
        self._pending_se()
        with patch.object(bp, "_is_ktt", return_value=True):
            bp.lock_while_pending(doc)

    def test_05_frontend_hides_submit(self):
        s = _src("pages", "DocView.vue")
        self.assertIn("Chờ KTT ghi sổ lùi ngày", s)
        self.assertIn("withdraw_backdate_request", s)
        self.assertIn("!bdPending && approvalLocked", s)

    # ---------------- R8-G3-06 ----------------
    def test_06_preparer_is_uploading_accountant(self):
        from supplycore.utils.einvoice import _einvoice_preparer
        if not frappe.db.exists("User", KT) or not frappe.db.exists("User", KTT):
            self.skipTest("Thiếu user test")
        frappe.set_user(KTT)
        self.assertEqual(_einvoice_preparer(frappe._dict(owner=KT)), KT)
        self.assertIsNone(_einvoice_preparer(frappe._dict(owner=KTT)))
        self.assertIsNone(_einvoice_preparer(frappe._dict(owner="Administrator")))

    def test_06_accountant_can_submit_ktt_owned_ack_invoice(self):
        from supplycore.utils.approval import _owner_cannot_write
        if not frappe.db.exists("User", KT) or not frappe.db.exists("User", KTT):
            self.skipTest("Thiếu user test")
        doc = frappe._dict(doctype="SC Purchase Invoice", owner=KTT, sc_einvoice="X", sc_match_status="Ghi nhận có duyệt KTT")
        frappe.set_user(KT)
        self.assertTrue(_owner_cannot_write(doc))
        doc.sc_match_status = "Khớp"
        self.assertFalse(_owner_cannot_write(doc))
