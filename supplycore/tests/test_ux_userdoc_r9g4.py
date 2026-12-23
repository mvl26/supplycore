"""Retest lượt 9 nhóm G4: help-doc cuộn bù thanh đầu trang, thẻ Tổng quan cho Kế toán trưởng / 16 vai, thẻ Công nợ NCC
cùng công thức số dư 331, công cụ trợ lý (chỉ số Tổng quan, chi phí theo khoa), xuất Excel R-05..R-07, nhãn trạng thái PO,
trần số lượng cổng HIS, .docx có tblGrid / Heading, hóa đơn nhiều PO liệt kê đủ PO / phiếu nhập."""

import io
import os
import zipfile

import frappe
from frappe.tests.utils import FrappeTestCase

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONT = os.path.join(os.path.dirname(APP), "frontend", "src")


def _read(*p):
    return open(os.path.join(*p), encoding="utf-8").read()


def _user(email, roles):
    if not frappe.db.exists("User", email):
        u = frappe.get_doc({"doctype": "User", "email": email, "first_name": "R9G4", "send_welcome_email": 0,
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


class TestUxR9G4(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")

    # R9-G4-01: cuộn tuyệt đối trừ chiều cao thanh đầu trang, không smooth scroll
    def test_r9g4_01_helpdoc_offset(self):
        src = _read(FRONT, "pages", "HelpDoc.vue")
        jump = src[src.index("function jump()"):src.index("watch(() => [route.query.path")]
        self.assertIn("HEADER_GAP", src)
        self.assertIn("scrollToEl(el)", jump)
        self.assertNotIn("behavior: 'smooth'", jump)

    # R9-G4-02: Kế toán trưởng có thẻ tài chính; vai không có bộ thẻ vẫn có thẻ cơ bản
    def test_r9g4_02_chief_accountant_widgets(self):
        from supplycore.api.kpi import ROLE_WIDGETS, allowed_widgets
        ktt = set(ROLE_WIDGETS["SupplyCore Chief Accountant"])
        self.assertTrue({"monthly_cost", "ap_outstanding", "pending_pos", "stock_value"} <= ktt)
        u = _user("r9g4.ktt@example.com", ["SupplyCore Chief Accountant"])
        self.assertTrue({"monthly_cost", "ap_outstanding", "pending_pos"} <= allowed_widgets(u, strict=True))
        # Kiểm soát nội bộ không có quyền Sổ kho → không thẻ giá trị tồn
        self.assertNotIn("stock_value", ROLE_WIDGETS["SupplyCore Auditor"])
        u2 = _user("r9g4.basic@example.com", ["QC Officer"])
        self.assertEqual(allowed_widgets(u2, strict=True), set(ROLE_WIDGETS["_basic"]))
        dash = _read(FRONT, "pages", "Dashboard.vue")
        self.assertIn("'SupplyCore Chief Accountant': ['stock_value'", dash)

    # R9-G4-03: thẻ Công nợ NCC = tổng Báo cáo tài chính (số dư 331)
    def test_r9g4_03_ap_outstanding_same_formula(self):
        from supplycore.api.kpi import _executive_dashboard
        from supplycore.m8_accounting.api.financial_reports import ap_aging_report, ap_outstanding_total
        card = _executive_dashboard("this_month", force_refresh=1)["kpis"]["ap_outstanding"]
        self.assertAlmostEqual(card, ap_outstanding_total(), places=0)
        self.assertAlmostEqual(card, ap_aging_report(limit=10 ** 9)["total_outstanding"], places=0)

    # R9-G4-04: công cụ trợ lý đọc chỉ số Tổng quan / R-05..R-07 theo quyền; ánh xạ màn hình theo mã báo cáo
    def test_r9g4_04_assistant_tools(self):
        from supplycore.assistant import links
        from supplycore.assistant.tools import TOOLS, run_read_tool
        names = {t["name"] for t in TOOLS}
        self.assertTrue({"dashboard_kpis", "dept_cost_report"} <= names)
        out = run_read_tool("dashboard_kpis", {"period": "this_month"})
        self.assertIn("Công nợ NCC", out)
        self.assertIn("Tổng giá trị tồn kho", out)
        r05 = run_read_tool("dept_cost_report", {"report": "r05", "from_month": "2026-01", "to_month": "2026-12"})
        self.assertIn("/supplycore/dept-cost", r05)
        for q in ("R-05", "R-07", "R-06 Top 20 vật tư", "Chi phí vật tư theo khoa"):
            self.assertEqual(links.find_tool_screen(q)["route"], "/dept-cost", q)
        self.assertEqual(links.find_tool_screen("R-02 Nhập xuất tồn")["route"], "/stock-reports")
        # vai không được xem chi phí theo khoa → bị chặn; chỉ số tài chính không lộ
        u = _user("r9g4.basic@example.com", ["QC Officer"])
        frappe.set_user(u)
        with self.assertRaises(frappe.PermissionError):
            run_read_tool("dept_cost_report", {"report": "r05", "from_month": "2026-01"})
        out = run_read_tool("dashboard_kpis", {"period": "this_month"})
        self.assertNotIn("Công nợ NCC (₫", out.split("not_allowed")[0])
        # kho tri thức có mục phân bổ giấy báo nợ
        kbdoc = _read(os.path.dirname(APP), "docs", "kb", "huong-dan-bao-cao-chi-phi-khoa-va-giay-bao-no.md")
        self.assertIn("Phân bổ giấy báo nợ", kbdoc)

    # R9-G4-05: xuất Excel R-05 / R-06 / R-07, tháng mm/yyyy; CSV R-05 dấu phẩy thập phân
    def test_r9g4_05_dept_cost_export(self):
        from openpyxl import load_workbook
        from supplycore.utils import dept_cost
        for rep in ("r05", "r07"):
            frappe.response.pop("filecontent", None)
            dept_cost.export_xlsx(rep, "2026-01", "2026-12")
            ws = load_workbook(io.BytesIO(frappe.response["filecontent"])).active
            self.assertTrue(ws.max_row >= 1)
            if rep == "r05" and ws.max_row > 2:
                self.assertRegex(str(ws.cell(2, 2).value), r"^\d{2}/\d{4}$")
        self.assertEqual(dept_cost._mmyyyy("2026-12"), "12/2026")
        with self.assertRaises(frappe.ValidationError):
            dept_cost.export_xlsx("r06", "2026-01")
        src = _read(FRONT, "pages", "DeptCost.vue")
        self.assertIn("dept_cost.export_xlsx", src)
        self.assertIn("fmtMonth(r.month)", src)

    # R9-G4-06: nhãn trạng thái PO theo trạng thái thực
    def test_r9g4_06_po_badge(self):
        src = _read(FRONT, "pages", "DocView.vue")
        blk = src[src.index("const statusBadge = computed"):src.index("UX-V14-09")]
        for s in ("'Đã nhận đủ'", "'Nhận một phần'", "'Đã đóng'"):
            self.assertIn(s, blk)

    # R9-G4-07: cổng HIS — SL quá lớn → INVALID, số kiểu VN
    def test_r9g4_07_his_qty_max(self):
        from supplycore.utils.his_consumption import ingest
        from supplycore.utils.printing import fmt_qty
        res = ingest(frappe._dict(name="__r9g4_none__"), {"his_record_id": "R9G4-QTY", "encounter_id": "E1", "qty": 1.5e9})
        self.assertEqual(res["status"], "INVALID")
        self.assertIn("1.500.000.000", res["message"])
        self.assertEqual(fmt_qty(1e9), "1.000.000.000")
        src = _read(APP, "utils", "his_consumption.py")
        self.assertNotIn("{2:g}", src)

    # R9-G4-08: bảng có w:tblGrid, tiêu đề dùng kiểu Heading
    def test_r9g4_08_docx_grid_heading(self):
        from supplycore.assistant.docgen import markdown_to_docx
        z = zipfile.ZipFile(io.BytesIO(markdown_to_docx("T", "# Mục 1\n## Mục 2\n\n| A | B | C |\n|---|---|---|\n| 1 | 2 | 3 |\n")))
        doc, sty = z.read("word/document.xml").decode(), z.read("word/styles.xml").decode()
        self.assertIn("<w:tblGrid>", doc)
        self.assertEqual(doc.count("<w:gridCol "), 3)
        self.assertIn('<w:pStyle w:val="Heading1"/>', doc)
        self.assertIn('<w:pStyle w:val="Heading2"/>', doc)
        self.assertIn('w:styleId="Heading1"', sty)
        self.assertIn('<w:outlineLvl w:val="0"/>', sty)

    # R9-G4-09: hóa đơn nhiều PO / phiếu nhập — liệt kê đủ theo dòng
    def test_r9g4_09_pi_links(self):
        from supplycore.utils.printing import sc_pi_links
        rows = frappe.db.sql("""SELECT name, parent FROM `tabSC Purchase Order Item` GROUP BY parent ORDER BY parent LIMIT 2""",
                             as_dict=True)
        prs = frappe.db.sql("""SELECT name, parent FROM `tabSC Purchase Receipt Item` GROUP BY parent ORDER BY parent LIMIT 2""",
                            as_dict=True)
        if len(rows) < 2 or len(prs) < 2:
            self.skipTest("Thiếu dữ liệu PO / phiếu nhập")
        doc = frappe._dict(purchase_order=rows[0].parent, purchase_receipt=None, items=[
            frappe._dict(po_item_ref=rows[0].name, pr_item_ref=prs[0].name),
            frappe._dict(po_item_ref=rows[1].name, pr_item_ref=prs[1].name)])
        lk = sc_pi_links(doc)
        self.assertEqual(lk.pos[0], rows[0].parent)
        self.assertIn(rows[1].parent, lk.pos)
        self.assertEqual(lk.prs[:2], [prs[0].parent, prs[1].parent])
        tpl = _read(APP, "templates", "sc_print", "pf25_purchase_invoice.html")
        self.assertIn("sc_pi_links(doc)", tpl)
