"""UX-V31 Đợt 17–20 (cổng NCC / HIS, tệp đính kèm, xuất file, số liệu báo cáo).
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_d17_20"""

import base64
import io
import json
import os

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_to_date, now_datetime, nowdate

from supplycore.utils import his_consumption as hc

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROTECTED = ("SC-PO-2026-02532", "SC-PR-2026-02535", "BBKN-2026-0027", "BBKN-2026-0001", "SC-PR-2026-01398", "SC-DNTT-2026-03677")
TOKEN = "t0ken-d17-test-xyz"


def _Req():
    from werkzeug.test import EnvironBuilder
    from werkzeug.wrappers import Request
    return Request(EnvironBuilder(path="/api/method/upload_file", method="POST").get_environ())


def _user(email, roles):
    if not frappe.db.exists("User", email):
        u = frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0,
                            "user_type": "System User"})
        u.flags.ignore_permissions = True
        u.insert()
    u = frappe.get_doc("User", email)
    u.set("roles", [])
    for r in roles:
        u.append("roles", {"role": r})
    u.flags.ignore_permissions = True
    u.save()
    return email


class TestD17Portals(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.local.response = frappe._dict()
        self.src = frappe.get_doc({"doctype": "SC Integration Source", "source_code": "_T-D17", "source_name": "HIS D17",
                                   "enabled": 1, "api_token": TOKEN}).insert().name

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.local.request = None
        frappe.db.rollback()

    # D17-01
    def test_d17_01_recon_system_fields_blocked(self):
        # R9-G5: tự tạo biên bản nháp trống (không dùng biên bản của tester — có thể đã mang sẵn giá trị "NCC qua link")
        supplier = frappe.db.get_value("SC Supplier", {}, "name")
        if not supplier:
            self.skipTest("không có NCC")
        name = frappe.get_doc({"doctype": "SC Supplier Reconciliation", "supplier": supplier,
                               "from_date": add_days(nowdate(), -30), "to_date": nowdate()}).insert(ignore_permissions=True).name
        for f, v in (("supplier_confirm_source", "NCC qua link"), ("confirm_token", "x" * 32),
                     ("confirm_token_expires", str(add_days(now_datetime(), 300))), ("supplier_confirmed_on", str(now_datetime()))):
            doc = frappe.get_doc("SC Supplier Reconciliation", name)
            doc.set(f, v)
            with self.assertRaises(frappe.PermissionError, msg=f):
                doc.save(ignore_permissions=True)
        doc = frappe.get_doc("SC Supplier Reconciliation", name)
        with self.assertRaises(frappe.ValidationError):
            doc.record_supplier_balance(0, "NCC qua link")

    def test_d17_01_new_recon_drops_token(self):
        from supplycore.m8_accounting.doctype.sc_supplier_reconciliation.sc_supplier_reconciliation import RECON_SYSTEM_FIELDS
        from supplycore.utils.guards import protect_system_fields
        doc = frappe.new_doc("SC Supplier Reconciliation")
        doc.confirm_token, doc.supplier_confirm_source = "y" * 30, "NCC qua link"
        protect_system_fields(doc, RECON_SYSTEM_FIELDS)
        self.assertFalse(doc.confirm_token or doc.supplier_confirm_source)

    # D17-02
    def test_d17_02_po_token_blocked(self):
        name = frappe.db.get_value("SC Purchase Order", {"docstatus": 1, "name": ["not in", PROTECTED]}, "name")
        if not name:
            self.skipTest("không có PO đã duyệt")
        for f, v in (("sc_ack_token", "z" * 32), ("sc_ack_token_expires", str(add_days(now_datetime(), 365)))):
            po = frappe.get_doc("SC Purchase Order", name)
            po.set(f, v)
            with self.assertRaises(frappe.PermissionError, msg=f):
                po.save(ignore_permissions=True)
        po = frappe.get_doc("SC Purchase Order", name)
        with self.assertRaises(frappe.ValidationError):
            from supplycore.utils.po_dispatch import record_ack
            record_ack(po, {}, "NCC qua link")

    # D17-03
    def test_d17_03_old_and_future_dates_invalid(self):
        src = frappe.get_doc("SC Integration Source", self.src)
        n0 = frappe.db.count("SC Consumption Record")
        for rid, when in (("D17-OLD", "2025-01-01 08:00:00"), ("D17-FUT", str(add_days(now_datetime(), 365 * 4)))):
            res = hc.ingest(src, {"his_record_id": rid, "encounter_id": "E1", "item_code": "X", "warehouse_code": "Y",
                                  "qty": 1, "consumed_on": when})
            self.assertEqual(res["status"], "INVALID", rid)
        self.assertEqual(frappe.db.count("SC Consumption Record"), n0)
        self.assertIsNone(hc._too_old(now_datetime()))

    # D17-05
    def test_d17_05_pii_patterns(self):
        for k in ("patient_full_name", "ho_ten_benh_nhan", "so_cccd", "ngay_sinh_bn", "the_bhyt", "PatientName", "so_dien_thoai"):
            self.assertTrue(hc.pii_keys_in({k: "x"}), k)
        for k in ("his_record_id", "encounter_id", "ma_luot_kham", "item_code", "batch_no", "qty", "bhyt_paid", "bhyt_amount",
                  "tien_bhyt", "warehouse_code", "consumed_on", "department_code", "service_code", "uom"):
            self.assertFalse(hc.pii_keys_in({k: "x"}), k)
        out = hc.consumption(records=[{"his_record_id": "P1", "encounter_id": "E", "qty": 1, "ho_ten_benh_nhan": "A"}],
                             source=self.src, token=TOKEN)
        self.assertEqual(frappe.local.response.http_status_code, 422)
        self.assertFalse(out["ok"])

    # D17-06
    def test_d17_06_unmapped_warehouse(self):
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0}, "name")
        if not wh:
            self.skipTest("không có kho")
        frappe.db.delete("SC HIS Warehouse Map", {"his_warehouse_name": wh})
        self.assertIsNone(hc.map_warehouse(wh))
        frappe.get_doc({"doctype": "SC HIS Warehouse Map", "his_warehouse_name": wh, "warehouse": wh}).insert()
        self.assertEqual(hc.map_warehouse(wh), wh)

    # D17-07
    def test_d17_07_same_auth_message(self):
        msgs = []
        for s, t in (("NO-SUCH-SRC", TOKEN), (self.src, "wrong-token")):
            try:
                hc._source_from_request(s, t)
            except frappe.AuthenticationError as e:
                msgs.append(str(e))
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0], msgs[1])

    # D17-04
    def test_d17_04_link_single_use(self):
        from supplycore.utils.po_dispatch import link_used
        t0 = now_datetime()
        self.assertFalse(link_used(frappe._dict(sc_ack_source="Điện thoại", sc_ack_on=t0, sent_to_supplier_at=t0)))
        self.assertTrue(link_used(frappe._dict(sc_ack_source="NCC qua link", sc_ack_on=add_to_date(t0, minutes=5),
                                               sent_to_supplier_at=t0)))
        # Gửi lại đơn sau khi NCC xác nhận → link mới dùng được
        self.assertFalse(link_used(frappe._dict(sc_ack_source="NCC qua link", sc_ack_on=t0,
                                                sent_to_supplier_at=add_to_date(t0, minutes=5))))


class TestD18Files(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.local.request = None
        frappe.db.rollback()

    def _file(self, owner, name):
        f = frappe.get_doc({"doctype": "File", "file_name": name, "is_private": 1, "content": b"d18 test"})
        f.flags.ignore_permissions = True
        f.insert()
        frappe.db.set_value("File", f.name, "owner", owner, update_modified=False)
        return frappe.get_doc("File", f.name)

    def test_d18_01_no_hijack(self):
        from supplycore.utils.private_files import attach_extra
        a, b = "d18-a@example.com", "d18-b@example.com"
        fa, fb = self._file(a, "d18_a.txt"), self._file(b, "d18_b.txt")
        frappe.set_user(b)
        doc = frappe.new_doc("SC Purchase Invoice")
        doc.name = "D18-TEST-PI"
        doc.remarks = f"xem {fa.file_url}"  # ô văn bản tự do: không quét
        doc.attachments = json.dumps([fa.file_url, fb.file_url])
        attach_extra(doc)
        frappe.set_user("Administrator")
        self.assertFalse(frappe.db.get_value("File", fa.name, "attached_to_name"))  # tệp của A không bị chiếm
        self.assertEqual(frappe.db.get_value("File", fb.name, "attached_to_name"), "D18-TEST-PI")  # tệp của B vẫn gắn

    def test_d18_01_free_text_not_scanned(self):
        from supplycore.utils.private_files import attach_extra
        fb = self._file("Administrator", "d18_c.txt")
        doc = frappe.new_doc("SC Purchase Invoice")
        doc.name = "D18-TEST-PI2"
        doc.remarks = fb.file_url
        attach_extra(doc)
        self.assertFalse(frappe.db.get_value("File", fb.name, "attached_to_name"))

    def test_d18_02_file_types(self):
        frappe.local.request = _Req()
        for bad in ("x.exe", "x.js", "x.html", "x.bat", "x.sh", "x.svg", "noext"):
            f = frappe.get_doc({"doctype": "File", "file_name": bad, "is_private": 1, "content": b"bad"})
            with self.assertRaises(frappe.ValidationError, msg=bad):
                f.insert(ignore_permissions=True)
        for ok in ("x.txt", "x.xml", "x.xlsx", "x.docx", "x.CSV", "x.zip"):
            frappe.get_doc({"doctype": "File", "file_name": ok, "is_private": 1, "content": b"ok " + ok.encode()}).insert(
                ignore_permissions=True)

    def test_d18_02_nosniff(self):
        from werkzeug.wrappers import Response
        from supplycore.utils.private_files import nosniff
        r = Response("x")
        nosniff(r)
        self.assertEqual(r.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertIn("supplycore.utils.private_files.nosniff", frappe.get_hooks("after_request"))

    def test_d18_03_backup_name_and_attach(self):
        src = open(os.path.join(APP, "patches", "manual", "f31_remove_patient_pii.py"), encoding="utf-8").read()
        self.assertIn("secrets.token_hex", src)
        self.assertIn('"attached_to_doctype": "System Settings"', src)


class TestD19Export(FrappeTestCase):
    def test_d19_01_csv(self):
        from supplycore.utils.safe_export import csv_cell
        self.assertEqual(csv_cell("=HYPERLINK(\"x\")"), "'=HYPERLINK(\"x\")")
        for v in ("+1+2", "-2+3", "@SUM(A1)", "\tx", "\rx"):
            self.assertTrue(csv_cell(v).startswith("'"), v)
        self.assertEqual(csv_cell(-100), -100)
        self.assertEqual(csv_cell("-100"), "-100")
        self.assertEqual(csv_cell("Bình thường"), "Bình thường")

    def test_d19_01_build_file(self):
        from openpyxl import load_workbook
        from supplycore.api.data_io import _build_file
        rows = [["=1+1", -5000, "@cmd", "ok"]]
        x = _build_file("t", ["a", "b", "c", "d"], rows, "xlsx")
        raw = base64.b64decode(x["content_b64"])
        import zipfile
        sheet = zipfile.ZipFile(io.BytesIO(raw)).read("xl/worksheets/sheet1.xml").decode()
        self.assertNotIn("<f>", sheet)
        ws = load_workbook(io.BytesIO(raw)).active
        self.assertEqual(ws.cell(row=2, column=1).value, "=1+1")
        self.assertEqual(ws.cell(row=2, column=2).value, -5000)
        c = _build_file("t", ["a", "b", "c", "d"], rows, "csv")
        text = base64.b64decode(c["content_b64"]).decode("utf-8-sig")
        self.assertIn("'=1+1,-5000,'@cmd,ok", text)

    def test_d19_01_unc_and_reports_use_helper(self):
        for rel in ("utils/payment_request.py", "utils/stock_reports.py", "utils/bhyt_catalog.py", "utils/journal_export.py",
                    "utils/item_master.py", "api/voucher_io.py"):
            src = open(os.path.join(APP, rel), encoding="utf-8").read()
            self.assertIn("safe_export", src, rel)

    def test_d19_02_datatable_no_vhtml(self):
        src = open(os.path.join(os.path.dirname(APP), "frontend", "src", "components", "DataTable.vue"), encoding="utf-8").read()
        self.assertNotIn("v-html", src)


class TestD20Reports(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # D20-01
    def test_d20_01_warehouse_required_and_cost_from_batch(self):
        row = frappe.db.sql("""SELECT s.item, s.warehouse, s.batch, SUM(s.qty_change) q FROM `tabSC Stock Ledger Entry` s
            JOIN `tabSC Batch` b ON b.name = s.batch AND IFNULL(b.blocked, 0) = 0
            WHERE s.is_cancelled = 0 AND s.batch IS NOT NULL AND s.valuation_rate > 0
              AND s.item NOT LIKE 'HD26-%%'
            GROUP BY s.item, s.warehouse, s.batch HAVING q >= 2 ORDER BY q DESC LIMIT 200""", as_dict=True)
        # lô còn tồn KHẢ DỤNG ≥ 2 (không chờ kiểm nhập / không đạt / đã giữ chỗ) — không chỉ tồn sổ
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        row = [x for x in row if SCStockLedgerEntry.get_available_qty(x.item, x.warehouse, x.batch) >= 2][:1]
        if not row:
            self.skipTest("không có lô tồn")
        r = row[0]
        pd = frappe.new_doc("SC Patient Dispensing")
        pd.encounter_id, pd.dispensing_date = "LK-D20", nowdate()
        pd.append("items", {"item": r.item, "batch": r.batch, "qty": 1, "unit_cost": 9999999})
        with self.assertRaises(frappe.ValidationError):
            pd.validate()
        pd.items[0].warehouse = r.warehouse
        pd.validate()
        from supplycore.utils.disposal import _valuation
        self.assertAlmostEqual(pd.items[0].unit_cost, _valuation(r.item, r.warehouse, r.batch), places=2)
        self.assertNotEqual(pd.items[0].unit_cost, 9999999)

    # D20-02
    def test_d20_02_aging_no_negative_buckets(self):
        from supplycore.m8_accounting.api.financial_reports import ap_aging_report
        d = ap_aging_report(limit=5000)
        self.assertIn("unapplied", d["buckets"])
        for r in d["rows"]:
            if flt0(r["outstanding_amount"]) < -0.5 and not r.get("is_debit_note") or r.get("is_advance"):
                self.assertEqual(r["bucket"], "unapplied")
        self.assertAlmostEqual(d["total_outstanding"], sum(flt0(r["outstanding_amount"]) for r in d["rows"]), places=0)
        self.assertTrue(getattr(ap_aging_report, "whitelisted", None) is not False)
        self.assertIn(ap_aging_report, frappe.whitelisted)

    def test_d20_02_unapplied_matches_payments(self):
        """Dòng ứng trước / chưa phân bổ = phiếu chi (có bút toán) − phân bổ hóa đơn − khấu trừ tạm ứng, theo NCC."""
        from supplycore.m8_accounting.api.financial_reports import _unapplied_advances
        rows = _unapplied_advances({"asof": nowdate()})
        tot = sum(-r["outstanding_amount"] for r in rows)
        exp = frappe.db.sql("""SELECT COALESCE(SUM(CASE WHEN pe.payment_method = 'Khấu trừ tạm ứng' THEN -pe.amount
                ELSE pe.amount - (SELECT COALESCE(SUM(ref.allocated_amount), 0) FROM `tabSC Payment Reference` ref
                                  WHERE ref.parent = pe.name AND IFNULL(ref.purchase_invoice, '') != '') END), 0)
            FROM `tabSC Payment Entry` pe WHERE pe.docstatus = 1 AND pe.payment_date <= %s""", nowdate())[0][0]
        small = sum(1 for r in rows)  # mỗi NCC lệch < 0,5 bị bỏ qua
        self.assertLessEqual(abs(tot - flt0(exp)), 0.5 * (small + 50))

    # D20-03
    def test_d20_03_filters(self):
        from supplycore.m8_accounting.api.financial_reports import period_cost_report
        fd, td = add_days(nowdate(), -365), nowdate()
        d = period_cost_report(fd, td, warehouse="KHO-KHONG-TON-TAI-D20")
        self.assertEqual((d["total_cost"], d["net_total"], d["by_item_group"]), (0, 0, []))
        g = frappe.db.get_value("SC Item Group", {}, "name") if frappe.db.table_exists("SC Item Group") else None
        if g:
            d = period_cost_report(fd, td, item_group=g)
            self.assertAlmostEqual(d["total_cost"], d["net_total"] + d["vat_total"], places=2)
            self.assertLessEqual(abs(d["net_total"]), abs(period_cost_report(fd, td)["net_total"]) + 1)

    # D20-04
    def test_d20_04_dept_cost_roles(self):
        from unittest.mock import patch
        from supplycore.utils import dept_cost
        m = nowdate()[:7]
        frappe.set_user("Guest")  # không phải Administrator — vai lấy theo mock
        try:
            for roles in (["SupplyCore Storekeeper"], ["SupplyCore Purchaser"], ["BHYT Officer"],
                          ["Department Requester"]):  # khoa phòng chưa gán khoa → không xem toàn viện
                with patch("frappe.get_roles", return_value=roles), \
                        patch("supplycore.utils.scope.allowed_departments", return_value=None):
                    for fn in (dept_cost.r05, dept_cost.r07):
                        with self.assertRaises(frappe.PermissionError, msg=f"{roles} {fn.__name__}"):
                            fn(m)
                    self.assertIsNone(dept_cost.dashboard_card())
            dept = frappe.db.get_value("SC Department", {}, "name")
            if dept:
                with patch("frappe.get_roles", return_value=["Department Requester"]), \
                        patch("supplycore.utils.scope.allowed_departments", return_value=[dept]):
                    self.assertEqual(dept_cost.r05(m)["departments"], [dept])  # trưởng khoa: chỉ khoa mình
            with patch("frappe.get_roles", return_value=["SupplyCore Accountant"]), \
                    patch("supplycore.utils.scope.allowed_departments", return_value=None):
                self.assertIsNone(dept_cost.r05(m)["departments"])  # kế toán: toàn viện
        finally:
            frappe.set_user("Administrator")

    # D20-05
    def test_d20_05_invalid_dates(self):
        from supplycore.m8_accounting.api.financial_reports import ap_aging_report, period_cost_report
        from supplycore.utils import dept_cost
        for a, b in (("abc", nowdate()), (nowdate(), add_days(nowdate(), -10))):
            with self.assertRaises(frappe.ValidationError):
                period_cost_report(a, b)
        with self.assertRaises(frappe.ValidationError):
            ap_aging_report(as_of_date="abc")
        with self.assertRaises(frappe.ValidationError):
            dept_cost.r05("abc")


def flt0(v):
    return float(v or 0)
