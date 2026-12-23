"""Retest lượt 8 nhóm G4: help-doc cuộn tới mục sau khi render, nhãn tiếng Việt cho mọi loại cảnh báo, .docx trợ lý soạn
hiểu trích dẫn / bảng / danh sách lồng / nghiêng / link, trợ lý đưa link màn hình công cụ, câu báo không có quyền tải PDF
dùng tên chứng từ tiếng Việt."""

import io
import os
import re
import zipfile
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONT = os.path.join(os.path.dirname(APP), "frontend", "src")


def _read(*p):
    return open(os.path.join(*p), encoding="utf-8").read()


def _docx(md, base_url="http://h:8000"):
    from supplycore.assistant.docgen import markdown_to_docx
    z = zipfile.ZipFile(io.BytesIO(markdown_to_docx("Tài liệu R8G4", md, base_url=base_url)))
    return z.read("word/document.xml").decode(), z.read("word/_rels/document.xml.rels").decode()


class TestUxR8G4(FrappeTestCase):
    # R8-G4-01: jump() chạy sau khi loading=false (article ref="box" đã render), khớp gần đúng / slug / số mục
    def test_r8g4_01_helpdoc_jump_after_render(self):
        src = _read(FRONT, "pages", "HelpDoc.vue")
        load = src[src.index("async function load"):src.index("function findTarget")]
        self.assertLess(load.index("finally { loading.value = false }"), load.index("jump()"))
        self.assertIn("await nextTick()", load[load.index("finally"):])
        self.assertIn("function slug(", src)
        self.assertIn("sc-hd-hit", src)
        self.assertIn(r"\d+(?:\.\d+)+", src)  # khớp theo số mục "3.8.4"

    # R8-G4-02: mọi alert_type sinh ra trong mã đều có nhãn tiếng Việt ở modules.js
    def test_r8g4_02_alert_type_labels(self):
        js = _read(FRONT, "modules.js")
        block = js[js.index("  alert_type: {"):]
        block = block[:block.index("\n  },")]
        labels = set(re.findall(r"([a-z_]+):\s*'", block))
        found = set()
        pats = [r"[\"']alert_type[\"']\s*:\s*[\"']([a-z_]+)[\"']", r"alert_type\s*==?\s*[\"']([a-z_]+)[\"']",
                r"^\s*[A-Z_]*ALERT[A-Z_]*\s*=\s*[\"']([a-z_]+)[\"']", r"\b_alert\(\s*(?:[\w.]+,\s*)?[\"']([a-z_]+)[\"']",
                r"kind\s*=\s*[\"']([a-z_]+)[\"'](?:\s+if .* else [\"']([a-z_]+)[\"'])?"]
        for root, _dirs, files in os.walk(APP):
            if "tests" in root or "node_modules" in root:
                continue
            for f in files:
                if not f.endswith(".py"):
                    continue
                txt = _read(root, f)
                if "SC Alert" not in txt and "alert_type" not in txt:
                    continue
                for p in pats:
                    for m in re.finditer(p, txt, re.M):
                        found.update(g for g in m.groups() if g)
        for t in ("supplier_doc_expiry", "urgent_request_sla", "sds_outdated", "forecast_due_soon"):
            self.assertIn(t, labels)
        missing = sorted(t for t in found if t not in labels)
        self.assertEqual(missing, [], f"Loại cảnh báo chưa có nhãn tiếng Việt: {missing}")
        for (t,) in frappe.db.sql("select distinct alert_type from `tabSC Alert`"):
            self.assertIn(t, labels, f"Loại cảnh báo trong dữ liệu chưa có nhãn: {t}")

    # R8-G4-03: trích dẫn "> " không còn ký tự ">" và trình bày thụt lề nghiêng; bảng có tiêu đề đậm; danh sách lồng; link bấm được
    def test_r8g4_03_docx_markdown(self):
        xml, rels = _docx("> Ghi chú: TEST V3-R8\n> > lồng\n\n| A | B |\n|---|---|\n| [PO](/supplycore/doc/X) | a \\| b |\n\n"
                          "- cấp 1 _nghiêng_ snake_case\n  - cấp 2 `mã`\n1. Một\n---\nChữ *nghiêng* và ***cả hai***")
        self.assertNotIn("&gt; Ghi chú", xml)
        self.assertNotIn(">Ghi chú", xml.replace('xml:space="preserve">Ghi chú', ""))
        q = xml[:xml.index("Ghi chú: TEST V3-R8")]
        q = q[q.rindex("<w:p>"):]
        self.assertIn('<w:left w:val="single"', q)
        self.assertIn('w:left="567"', q)
        self.assertIn("<w:i/>", q)
        self.assertIn('w:left="1134"', xml)  # trích dẫn lồng
        self.assertIn('w:fill="EDEDED"', xml)  # tiêu đề bảng
        self.assertIn("a | b", xml)
        self.assertIn('<w:hyperlink r:id="rId2">', xml)
        self.assertIn('Target="http://h:8000/supplycore/doc/X" TargetMode="External"', rels)
        self.assertIn("PO (http://h:8000/supplycore/doc/X)", xml)
        self.assertIn("◦ cấp 2", xml)
        self.assertIn('w:left="720"', xml)
        self.assertIn("snake_case", xml)
        self.assertNotIn("*nghiêng*", xml)
        self.assertNotIn("_nghiêng_", xml)
        self.assertNotIn("***", xml)
        self.assertNotIn(">---<", xml)
        self.assertIn('<w:bottom w:val="single"', xml)

    # R8-G4-04: trợ lý trả link cho màn hình công cụ (Lịch thanh toán…), có trong lời nhắc hệ thống
    def test_r8g4_04_tool_screen_links(self):
        from supplycore.assistant import links
        from supplycore.assistant.tools import run_read_tool
        e = links.find_tool_screen("Lịch thanh toán")
        self.assertEqual(e["link"], "/supplycore/payment-schedule")
        self.assertEqual(links.find_tool_screen("/supplycore/payment-schedule")["route"], "/payment-schedule")
        self.assertEqual(links.find_tool_screen("mở lịch thanh toán tháng này")["route"], "/payment-schedule")
        self.assertEqual(links.screen_link("Chờ tôi duyệt"), "[Chờ tôi duyệt](/supplycore/approvals)")
        self.assertEqual(links.tool_link("/financial-reports?tab=bhyt"), "/supplycore/financial-reports?tab=bhyt")
        out = run_read_tool("ui_screen", {"screen": "Lịch thanh toán"})
        self.assertIn("[Lịch thanh toán](/supplycore/payment-schedule)", out)
        # màn hình chứng từ vẫn trả mô tả chứng từ, kèm link công cụ cùng menu
        out = run_read_tool("ui_screen", {"screen": "Đề nghị thanh toán"})
        self.assertIn("Link màn hình danh sách", out)
        self.assertIn("/supplycore/payment-schedule", out)
        self.assertIn("Lịch thanh toán = /supplycore/payment-schedule", links.tools_overview())
        from supplycore.assistant import agent
        self.assertIn("/supplycore/payment-schedule", agent._system()[0]["text"])
        self.assertIn("không có link", agent.SYSTEM_PROMPT)

    # R8-G4-05: câu báo không có quyền tải PDF dùng tên chứng từ tiếng Việt
    def test_r8g4_05_print_check_vi(self):
        from supplycore.api import print as pr
        with patch("frappe.has_permission", return_value=False):
            with self.assertRaises(frappe.PermissionError) as cm:
                pr._check("SC Purchase Order", "SC-PO-TEST-R8G4")
        msg = str(cm.exception)
        self.assertIn("Không có quyền xem Đơn mua hàng SC-PO-TEST-R8G4", msg)
        self.assertNotIn("SC Purchase Order", msg)
