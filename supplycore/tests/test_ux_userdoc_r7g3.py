"""UX-R7-G3: lỗi lượt test 7 nhóm G3 (kế toán – thanh toán – NCC). Không phụ thuộc dữ liệu tester; mọi ghi đều rollback."""
import os
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, nowdate

KT = "test.accountant@sc.local"
KTT = "test.ktt@sc.local"


def _src(*parts):
    return open(os.path.join(frappe.get_app_path("supplycore"), "..", "frontend", "src", *parts), encoding="utf-8").read()


class TestUxR7G3(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---------------- R7-G3-01 ----------------
    def test_01_require_bank_message_names_save_button(self):
        from supplycore.utils.payment_request import require_bank
        doc = frappe._dict(request_type="Thanh toán", net_total=1000, advance_amount=0, bank_account_no="", bank_name="",
                           supplier="X", supplier_name="NCC X")
        with self.assertRaises(frappe.ValidationError) as cm:
            require_bank(doc)
        self.assertIn("\"Lưu\"", str(cm.exception))
        self.assertNotIn("Cập nhật chứng từ", str(cm.exception))

    def test_01_create_request_blocks_supplier_without_bank(self):
        from supplycore.utils import payment_request as pr
        sup = frappe.db.sql("""SELECT name FROM `tabSC Supplier` WHERE IFNULL(bank_account_no, '') = '' LIMIT 1""")
        if not sup:
            self.skipTest("Không có NCC chưa có tài khoản")
        fake = [frappe._dict(name="R7G3-NO-PI", available=1000.0)]
        with patch.object(pr, "schedule", return_value=fake), \
                patch.object(frappe, "has_permission", return_value=True):
            with self.assertRaises(frappe.ValidationError) as cm:
                pr.create_request(sup[0][0], ["R7G3-NO-PI"])
        self.assertIn("chưa có số tài khoản", str(cm.exception))

    def test_01_schedule_marks_supplier_without_bank(self):
        from supplycore.utils.payment_request import NO_BANK_MSG, schedule
        rows = schedule()
        nobank = {s.name for s in frappe.get_all("SC Supplier", filters={"bank_account_no": ["in", ["", None]]}, fields=["name"])}
        hit = [r for r in rows if r.supplier in nobank]
        for r in hit:
            self.assertIn(NO_BANK_MSG(), r.blockers)
        self.assertIn("chưa có hoặc chưa xác nhận tài khoản", _src("pages", "PaymentSchedule.vue"))

    # ---------------- R7-G3-02 ----------------
    def _queued_draft(self, doctype="SC Stock Entry"):
        name = frappe.db.get_value(doctype, {"docstatus": 0}, "name")
        if not name:
            self.skipTest(f"Không có {doctype} nháp")
        from supplycore.utils.backdate_post import MARK
        frappe.get_doc({"doctype": "ToDo", "allocated_to": KTT, "reference_type": doctype, "reference_name": name,
                        "description": f"{MARK} test R7-G3-02", "status": "Open"}).insert(ignore_permissions=True)
        return name

    def test_02_preview_only_for_ktt_and_queued(self):
        from supplycore.utils.backdate_post import backdate_preview
        if not frappe.db.exists("User", KTT) or not frappe.db.exists("User", KT):
            self.skipTest("Thiếu user test")
        name = self._queued_draft()
        frappe.set_user(KT)
        with self.assertRaises(frappe.PermissionError):
            backdate_preview("SC Stock Entry", name)
        frappe.set_user(KTT)
        other = frappe.db.get_value("SC Stock Entry", {"docstatus": 0, "name": ["!=", name]}, "name")
        if other and not frappe.db.exists("ToDo", {"reference_name": other, "status": "Open", "allocated_to": KTT,
                                                    "description": ["like", "%[Ghi sổ lùi ngày]%"]}):
            with self.assertRaises(frappe.PermissionError):
                backdate_preview("SC Stock Entry", other)
        out = backdate_preview("SC Stock Entry", name)
        self.assertEqual(out["name"], name)
        self.assertTrue(out["tables"], "phải có bảng vật tư")
        cols = [c["fieldname"] for c in out["tables"][0]["columns"]]
        self.assertIn("item", cols)
        self.assertIn("qty", cols)
        doc = frappe.get_doc("SC Stock Entry", name)
        exp = flt(doc.total_value) or sum(flt(r.amount) for r in doc.items)
        self.assertAlmostEqual(flt(out["amount"]), exp, places=2)

    def test_02_queue_amount_uses_total_value(self):
        from supplycore.utils.backdate_post import _amount
        name = frappe.db.get_value("SC Stock Entry", {"total_value": [">", 0]}, "name")
        if not name:
            self.skipTest("Không có phiếu kho có giá trị")
        doc = frappe.get_doc("SC Stock Entry", name)
        self.assertEqual(flt(_amount(doc)), flt(doc.total_value))
        vue = _src("pages", "MyApprovals.vue")
        self.assertIn("viewBackdate", vue)
        self.assertIn("backdatePreview", _src("api.js"))

    # ---------------- R7-G3-03 ----------------
    def test_03_confirm_button_hidden_for_last_editor(self):
        from supplycore.api.frontend import get_doc
        sup = (frappe.db.sql_list("SELECT name FROM `tabSC Supplier` WHERE IFNULL(bank_account_no, '') != '' LIMIT 1") or [None])[0]
        if not sup or not frappe.db.exists("User", KT):
            self.skipTest("Không có NCC có tài khoản")
        frappe.db.set_value("SC Supplier", sup, "bank_verified", 0, update_modified=False)
        frappe.set_user(KT)
        with patch("supplycore.utils.supplier_docs.bank_last_editor", return_value=KT):
            self.assertEqual(get_doc("SC Supplier", sup).get("sc_bank_self_edited"), 1)
        with patch("supplycore.utils.supplier_docs.bank_last_editor", return_value="someone.else@sc.local"):
            self.assertEqual(get_doc("SC Supplier", sup).get("sc_bank_self_edited"), 0)
        self.assertIn("!d.sc_bank_self_edited", _src("actions.js"))

    # ---------------- R7-G3-04 ----------------
    def test_04_refund_dialog_defaults_today(self):
        js = _src("actions.js")
        i = js.index("record_supplier_refund")
        seg = js[i:i + 1500]
        self.assertIn("key: 'posting_date', label: 'Ngày nhận tiền', type: 'date', required: true, default: () => todayISO()", seg)
        self.assertIn("import { todayISO } from './utils'", js)

    # ---------------- R7-G3-05 ----------------
    def test_05_norm_time(self):
        import datetime
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import _norm_time
        self.assertEqual(_norm_time("11:52:03"), "11:52:03.000000")
        self.assertEqual(_norm_time("8:00:00"), "08:00:00.000000")
        self.assertEqual(_norm_time(datetime.timedelta(hours=8, seconds=5, microseconds=7)), "08:00:05.000007")
        self.assertEqual(_norm_time(datetime.time(9, 1, 2)), "09:01:02.000000")

    def test_05_same_second_running_balance(self):
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        row = frappe.db.sql("""SELECT i.name, w.name FROM `tabSC Item` i JOIN `tabSC Warehouse` w
            WHERE COALESCE(i.has_batch_no, 0) = 0 AND COALESCE(w.is_group, 0) = 0 AND NOT EXISTS (
                SELECT 1 FROM `tabSC Stock Ledger Entry` s WHERE s.item = i.name AND s.warehouse = w.name) LIMIT 1""")
        if not row:
            self.skipTest("Không có cặp vật tư – kho trống")
        item, wh = row[0]
        today = nowdate()
        post = SCStockLedgerEntry.post
        # dòng có phần lẻ giây (giống nowtime()) rồi nhiều dòng cùng giây ghi "hh:mm:ss" không lẻ, rồi một dòng ghi lùi ngày
        post(item, wh, 10, "SC Stock Entry", "R7G3-T1", posting_date=today, posting_time="10:00:00.250000")
        for k in range(5):
            post(item, wh, -1, "SC Stock Entry", f"R7G3-T2-{k}", posting_date=today, posting_time="10:00:03")
        post(item, wh, 2, "SC Stock Entry", "R7G3-T3", posting_date=today, posting_time="10:00:03.500000")
        post(item, wh, -1, "SC Stock Entry", "R7G3-T4", posting_date=add_days(today, -1), posting_time="09:00:00")
        post(item, wh, -1, "SC Stock Entry", "R7G3-T5", posting_date=today, posting_time="10:00:03")
        rows = frappe.db.sql("""SELECT name, qty_change, balance_qty FROM `tabSC Stock Ledger Entry`
            WHERE item = %s AND warehouse = %s AND is_cancelled = 0
            ORDER BY posting_date, posting_time, creation, name""", (item, wh), as_dict=True)
        run = 0.0
        for r in rows:
            run += flt(r.qty_change)
            self.assertAlmostEqual(flt(r.balance_qty), run, places=6, msg=r.name)
        self.assertAlmostEqual(run, 5.0)

    def test_05_orderings_have_tiebreak(self):
        src = open(os.path.join(frappe.get_app_path("supplycore"), "utils", "stock_reports.py"), encoding="utf-8").read()
        self.assertIn("sle.posting_time, sle.creation, sle.name", src)

    # ---------------- R7-G3-06 ----------------
    def test_06_vnd_currency(self):
        from supplycore.patches.v0_7.ux_r7_g3_vnd_currency import apply
        apply()
        cur = frappe.db.get_value("Currency", "VND", ["enabled", "symbol", "symbol_on_right", "number_format"], as_dict=True)
        self.assertEqual(cur.enabled, 1)
        self.assertEqual(cur.symbol, "₫")
        self.assertEqual(cur.symbol_on_right, 1)
        self.assertEqual(cur.number_format, "#.###,##")
        self.assertEqual(frappe.db.get_single_value("System Settings", "currency"), "VND")
        self.assertEqual(frappe.db.get_default("currency"), "VND")
        self.assertEqual(apply(), [], "chạy lại không đổi gì (idempotent)")
        self.assertIn("₫", frappe.utils.fmt_money(31900, currency="VND"))
