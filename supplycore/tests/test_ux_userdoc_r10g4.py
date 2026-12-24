"""Retest lượt 10 nhóm G4: phạm vi kho khi nhập tệp HIS, PDF tổng quan tiếng Việt, drill-down Công nợ NCC ≠ 0,
link Markdown trợ lý, HDSD / KB cách ly lô, tiêu đề cảnh báo lô tiếng Việt, Excel R-01..R-04 định dạng ngày / số,
Top 10 / thẻ lô hết hạn theo quyền, phần trăm dấu phẩy + trục tháng, ủy quyền cho người thiếu quyền xem chứng từ."""

import io
import os
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, now_datetime, today

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(APP)
FRONT = os.path.join(ROOT, "frontend", "src")


def _read(*p):
    return open(os.path.join(*p), encoding="utf-8").read()


def _user(email, roles):
    if not frappe.db.exists("User", email):
        u = frappe.get_doc({"doctype": "User", "email": email, "first_name": "R10G4", "send_welcome_email": 0,
                            "user_type": "System User"})
        u.flags.ignore_permissions = True
        u.insert()
    u = frappe.get_doc("User", email)
    u.flags.ignore_permissions = True
    u.set("roles", [])
    for r in roles:
        u.append("roles", {"role": r})
    u.save()
    return email


class TestUxR10G4(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ------------------------------------------------------------------ R10-G4-01
    def _his_setup(self):
        from supplycore.utils import his_consumption as hc
        src = frappe.get_doc({"doctype": "SC Integration Source", "source_code": "_R10G4-HIS", "source_name": "HIS R10G4",
                              "enabled": 1, "api_token": "r10g4-token"}).insert(ignore_permissions=True).name
        wh = frappe.db.get_value("SC Warehouse", {"is_group": 0, "disabled": 0}, "name")
        if not wh:
            self.skipTest("không có kho")
        frappe.get_doc({"doctype": "SC HIS Warehouse Map", "his_warehouse_name": "_R10G4-KD", "warehouse": wh}).insert(
            ignore_permissions=True)
        rec = {"his_record_id": "R10G4-1", "encounter_id": "LK-R10G4", "warehouse_code": "_R10G4-KD", "item_code": "_none_",
               "qty": 1, "consumed_on": str(now_datetime())}
        return hc, src, wh, rec

    def test_r10g4_01_his_ingest_scope(self):
        hc, src, wh, rec = self._his_setup()
        res = hc.ingest(frappe.get_doc("SC Integration Source", src), rec, allowed_whs=["__kho_khac__"])
        self.assertEqual(res["status"], "INVALID")
        self.assertIn("ngoài phạm vi được giao", res["message"])
        self.assertFalse(frappe.db.exists(hc.VOUCHER, {"his_source": src, "his_record_id": "R10G4-1"}))
        # kho trong phạm vi → đi tiếp (vật tư lạ → Lỗi ánh xạ, không phải INVALID phạm vi)
        res2 = hc.ingest(frappe.get_doc("SC Integration Source", src), rec, allowed_whs=[wh])
        self.assertNotEqual(res2["status"], "INVALID")

    def test_r10g4_01_import_file_uses_scope(self):
        hc, src, wh, rec = self._his_setup()
        csv_text = "his_record_id,encounter_id,warehouse_code,item_code,qty\nR10G4-F1,LK-1,_R10G4-KD,_none_,1\n"
        f = frappe.get_doc({"doctype": "File", "file_name": "_r10g4_his.csv", "is_private": 1,
                            "content": csv_text.encode()}).insert(ignore_permissions=True)
        with mock.patch.object(hc, "_his_guard", return_value=False), \
                mock.patch("supplycore.utils.scope.allowed_warehouses", return_value=["__kho_khac__"]):
            out = hc.import_file(f.file_url, src)
        self.assertEqual(out["summary"].get("Không hợp lệ"), 1)  # UX-R11-G4-01: nhãn tiếng Việt
        self.assertIn("ngoài phạm vi", out["results"][0]["message"])
        # vai Tích hợp / QL (HIS_ADMIN) không bị giới hạn
        with mock.patch.object(hc, "_his_guard", return_value=True), \
                mock.patch("supplycore.utils.scope.allowed_warehouses", return_value=["__kho_khac__"]):
            out = hc.import_file(f.file_url, src)
        self.assertNotIn("Không hợp lệ", out["summary"])
        # thống kê hàng chờ: vai vận hành dùng get_list (theo phạm vi)
        q = _read(APP, "utils", "his_consumption.py")
        body = q[q.index("def queue("):q.index("def retry_all(")]
        self.assertIn("frappe.get_list(VOUCHER, filters={\"consumed_on\"", body)

    # ------------------------------------------------------------------ R10-G4-02
    def test_r10g4_02_pdf_snapshot_vi(self):
        from supplycore.api import kpi
        d = kpi.get_dashboard_snapshot_pdf_data(period="this_year")
        self.assertEqual(d["period"]["label"], "Năm nay")
        self.assertRegex(d["period"]["from"], r"^01/01/\d{4}$")
        self.assertRegex(d["generated_at"], r"^\d{2}/\d{2}/\d{4} \d{2}:\d{2}$")
        self.assertTrue(d["generated_by_name"])
        for k in d["kpis"]:
            self.assertNotEqual(d["kpi_labels"][k], k)
        self.assertEqual(d["kpi_labels"].get("ap_outstanding", "Công nợ NCC (VND)"), "Công nợ NCC (VND)")
        dash = _read(FRONT, "pages", "Dashboard.vue")
        self.assertIn("{{ kpiLabel(k) }}", dash)
        self.assertIn("generated_by_name", dash)

    # ------------------------------------------------------------------ R10-G4-03 / R9-G4-03
    def test_r10g4_03_ap_drill_not_equal_zero(self):
        dash = _read(FRONT, "pages", "Dashboard.vue")
        self.assertNotIn("['outstanding_amount', '>', 0]", dash)
        self.assertIn("['outstanding_amount', '!=', 0]", dash)
        self.assertIn("d.drill_down?.[key]", dash)
        from supplycore.api.kpi import _drill_down_urls
        self.assertIn("%21%3D", _drill_down_urls()["ap_outstanding"])  # "!=" đã mã hóa

    # ------------------------------------------------------------------ R10-G4-04
    def test_r10g4_04_md_links(self):
        from supplycore.assistant.links import normalize_md_links
        t = normalize_md_links("Xem [Công nợ nhà cung cấp](</supplycore/list/SC Purchase Invoice?f=%5B1%5D>) nhé")
        self.assertIn("[Công nợ nhà cung cấp](/supplycore/list/SC%20Purchase%20Invoice?f=%5B1%5D)", t)
        t = normalize_md_links("[Găng tay phẫu thuật [A]](/supplycore/doc/SC%20Item/HD26-010-A)")
        self.assertEqual(t, "[Găng tay phẫu thuật (A)](/supplycore/doc/SC%20Item/HD26-010-A)")
        self.assertEqual(normalize_md_links("[a](/b) và [c](/d)"), "[a](/b) và [c](/d)")
        panel = _read(FRONT, "components", "AssistantPanel.vue")
        self.assertIn("UX-R10-G4-04", panel)
        self.assertIn("&lt;((?:(?!&gt;)[^\\n])+)&gt;", panel)
        self.assertIn("normalize_md_links(text)", _read(APP, "assistant", "agent.py"))

    # ------------------------------------------------------------------ R10-G4-05
    def test_r10g4_05_docs_quarantine(self):
        docs = os.path.join(ROOT, "docs")
        m11 = _read(docs, "_manual_build", "content", "41_m11.dsl")
        m5 = _read(docs, "_manual_build", "content", "35_m5.dsl")
        self.assertNotIn("Kho Cách ly QC", m11)
        self.assertIn("Biệt trữ", m11)
        for bad in ("Priority Issue", "Return to Supplier", "Write Off", "Batch Expiry Alert"):
            self.assertNotIn(bad, m5)
        self.assertIn("90 / 60 / 30", m5)
        self.assertIn("Cách ly lô", m5)
        kb = _read(docs, "kb", "huong-dan-canh-bao-lo-sap-het-han-va-cach-ly.md")
        self.assertIn("phiếu chuyển", kb.lower())
        self.assertIn("không** đi quy trình duyệt", kb)

    # ------------------------------------------------------------------ R10-G4-06
    def test_r10g4_06_titles_vi(self):
        src = _read(APP, "m11_dashboard", "tasks.py")
        self.assertIn('f"Lô {r.batch} sắp hết hạn', src)
        self.assertNotIn('f"Batch ', src)
        from supplycore.assistant.agent import _tool_note
        note = _tool_note("find_documents", {"doctype": "SC Stock Count"})
        self.assertNotIn("SC Stock Count", note)
        self.assertIn("Đợt kiểm kê", note)
        self.assertEqual(_tool_note("find_documents", {"doctype": "SC Purchase Order"}), "Tìm chứng từ: Đơn mua hàng")

    # ------------------------------------------------------------------ R10-G4-07
    def test_r10g4_07_stock_xlsx_format(self):
        import datetime
        from openpyxl import Workbook, load_workbook
        from supplycore.utils import stock_reports as sr
        wb = Workbook()
        ws = wb.active
        ws.append(["Mã", "Hạn dùng", "Tồn", "Giá trị"])
        ws.append(["A", sr._xdate("2027-01-17"), 2.5, sr._vnd(4392489.795918368)])
        ws.append(["B", None, 3.0, sr._vnd(None)])
        sr._fmt_ws(ws)
        buf = io.BytesIO()
        wb.save(buf)
        ws2 = load_workbook(io.BytesIO(buf.getvalue())).active
        self.assertIsInstance(ws2["B2"].value, datetime.datetime)
        self.assertEqual(ws2["B2"].number_format, "dd/mm/yyyy")
        self.assertEqual(ws2["D2"].value, 4392490)
        self.assertEqual(ws2["D2"].number_format, "#,##0")
        self.assertEqual(ws2["C3"].value, 3)
        self.assertEqual(ws2["C3"].number_format, "#,##0")
        # export thật R-04 (Administrator)
        frappe.local.response = frappe._dict()
        sr.export_xlsx("stock_by_expiry", days=3650)
        ws3 = load_workbook(io.BytesIO(frappe.local.response["filecontent"])).active
        for row in ws3.iter_rows(min_row=2, max_row=20):
            if row[3].value:
                self.assertIsInstance(row[3].value, datetime.datetime)
            if isinstance(row[8].value, (int, float)):
                self.assertEqual(row[8].number_format, "#,##0")

    # ------------------------------------------------------------------ R10-G4-08
    def test_r10g4_08_top_items_and_expiry_by_permission(self):
        from supplycore.api import kpi
        aud = _user("r10g4.aud@example.com", ["SupplyCore Auditor"])
        frappe.set_user(aud)
        frappe.local.request = mock.Mock()  # allowed_widgets lọc theo vai khi có request
        try:
            d = kpi.get_executive_dashboard(force_refresh=1)
        finally:
            del frappe.local.request
        self.assertFalse(d.get("top_items_visible", True))
        self.assertEqual(d["top_items"], [])
        if not frappe.has_permission("SC Stock Ledger Entry", "read", user=aud):
            self.assertNotIn("expiring_soon", d["kpis"])
            self.assertNotIn("expiring_soon", d["drill_down"])
        dash = _read(FRONT, "pages", "Dashboard.vue")
        self.assertIn('v-if="dashboard.top_items_visible !== false"', dash)

    # ------------------------------------------------------------------ R10-G4-09
    def test_r10g4_09_pct_month(self):
        self.assertIn("fmtPct(r.pct, 2)", _read(FRONT, "components", "DeptCostCard.vue"))
        abc = _read(FRONT, "components", "AbcCard.vue")
        self.assertIn("fmtPct(data.a_pct, 2)", abc)
        self.assertNotIn("}}%", abc)
        self.assertIn("labels: trend.value.map(r => fmtMonth(r.month))", _read(FRONT, "pages", "Dashboard.vue"))
        from supplycore.api.kpi import get_monthly_cost_trend
        rows = get_monthly_cost_trend(months=12)
        if rows:
            self.assertGreaterEqual(len(rows), 12)
            months = [r["month"] for r in rows]
            self.assertEqual(months, sorted(months))

    # ------------------------------------------------------------------ R10-G4-10 / HDND-A-03
    def test_r10g4_10_delegate_must_read_all_doctypes(self):
        gd = _user("r10g4.gd@example.com", ["SupplyCore Executive"])
        ward = _user("r10g4.ward@example.com", ["SupplyCore Ward Staff"])
        base = {"doctype": "SC Approval Delegation", "delegator": gd, "from_date": today(), "to_date": add_days(today(), 5),
                "role": "SupplyCore Executive", "enabled": 1, "reason": "Đi công tác"}
        steps = frappe.db.sql("""SELECT DISTINCT r.document_type FROM `tabSC Approval Rule` r
            JOIN `tabSC Approval Step` s ON s.parent = r.name AND s.parenttype = 'SC Approval Rule'
            WHERE r.enabled = 1 AND s.role = 'SupplyCore Executive'""", pluck=True)
        if not steps:
            self.skipTest("không có quy tắc duyệt cho Giám đốc")
        readable = [dt for dt in steps if frappe.has_permission(dt, "read", user=ward)]
        if len(readable) == len(steps):
            self.skipTest("vai Khoa đọc được mọi loại")
        with self.assertRaises(frappe.ValidationError) as cm:
            frappe.get_doc({**base, "delegate": ward}).insert(ignore_permissions=True)
        self.assertIn("không được xem", str(cm.exception))
        self.assertIn(f"/{len(steps)} loại", str(cm.exception))
        # cùng vai → luôn được
        gd2 = _user("r10g4.gd2@example.com", ["SupplyCore Executive"])
        frappe.get_doc({**base, "delegate": gd2}).insert(ignore_permissions=True)
