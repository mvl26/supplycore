"""Retest lượt 7 nhóm G4: đếm danh sách chạy cả v15/v16 (không chuỗi hàm SQL trong fields), phân công cảnh báo không toast đỏ,
trợ lý AI lưu / làm sạch khối fallback + câu lỗi tiếng Việt, help-doc dựng HTML từ .dsl, tải PDF không cần wkhtmltopdf,
PO khẩn chọn kho nhận hợp lý + yêu cầu vật tư nháp giữ Nháp, tệp .docx trợ lý soạn đúng host:cổng và không lặp tiêu đề."""

import ast
import os
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import nowdate

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONT = os.path.join(os.path.dirname(APP), "frontend", "src")
SQL_FUNCS = ("count(", "sum(", "max(", "min(", "avg(", "ifnull(", "coalesce(", "concat(", "distinct ", "group_concat(")


def _read(*p):
    return open(os.path.join(*p), encoding="utf-8").read()


def _alert(alert_type, ref_dt=None, ref_name=None, assigned=None):
    d = frappe.get_doc({"doctype": "SC Alert", "alert_type": alert_type, "severity": "Warning", "alert_date": nowdate(),
                        "title": f"TEST R7G4 {alert_type} {frappe.generate_hash(length=6)}",
                        "reference_doctype": ref_dt, "reference_name": ref_name, "assigned_to": assigned})
    d.insert(ignore_permissions=True)
    return frappe.get_doc("SC Alert", d.name)


def _user(email, roles):
    if not frappe.db.exists("User", email):
        u = frappe.get_doc({"doctype": "User", "email": email, "first_name": "R7G4", "send_welcome_email": 0,
                            "user_type": "System User"})
        u.insert(ignore_permissions=True)
    u = frappe.get_doc("User", email)
    u.add_roles(*roles)
    return email


class TestUxR7G4(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.flags.sc_base_url = None
        frappe.db.rollback()

    # R7-G4-01: đếm danh sách theo quyền, cú pháp chạy cả v15/v16
    def test_r7g4_01_count_portable(self):
        from supplycore.utils.v16_compat import count_fields, count_list, is_v16_or_later
        f = count_fields("n")
        if is_v16_or_later():
            self.assertEqual(f, [{"COUNT": "*", "as": "n"}])
        else:
            self.assertEqual(f, ["count(*) as n"])
        self.assertEqual(count_list("SC Warehouse", {"disabled": 0}), frappe.db.count("SC Warehouse", {"disabled": 0}))
        from supplycore.api.frontend import count_docs
        self.assertEqual(count_docs("SC Warehouse", '{"disabled": 0}'), frappe.db.count("SC Warehouse", {"disabled": 0}))
        # form_dict có tham số lạ (vd parent) không làm hỏng đếm (frappe.client.get_count đọc cả form_dict)
        with patch.dict(frappe.local.form_dict, {"parent": "X", "foo": "bar"}):
            self.assertGreaterEqual(count_docs("SC Warehouse"), 0)

    def test_r7g4_01_no_sql_string_functions_in_queries(self):
        """Quét mã Python của app: get_list/get_all/get_value… không dùng chuỗi hàm SQL (v16 từ chối)."""
        bad = []
        for root, _d, files in os.walk(APP):
            if "/tests" in root or "__pycache__" in root:
                continue
            for fn in files:
                if not fn.endswith(".py"):
                    continue
                p = os.path.join(root, fn)
                try:
                    tree = ast.parse(open(p, encoding="utf-8").read())
                except SyntaxError:
                    continue
                for n in ast.walk(tree):
                    if not isinstance(n, ast.Call):
                        continue
                    name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                    if name not in ("get_all", "get_list", "get_value", "get_values", "getall"):
                        continue
                    for kw in n.keywords:
                        if kw.arg not in ("fields", "fieldname", "order_by", "group_by", "filters", "or_filters"):
                            continue
                        for s in ast.walk(kw.value):
                            if isinstance(s, ast.Constant) and isinstance(s.value, str) \
                                    and any(x in s.value.lower() for x in SQL_FUNCS):
                                bad.append(f"{os.path.relpath(p, APP)}:{s.lineno} {s.value!r}")
                    for a in n.args[1:]:
                        for s in ast.walk(a):
                            if isinstance(s, ast.Constant) and isinstance(s.value, str) and "(" in s.value \
                                    and any(x in s.value.lower() for x in SQL_FUNCS):
                                bad.append(f"{os.path.relpath(p, APP)}:{s.lineno} {s.value!r}")
        self.assertEqual(bad, [])
        # frontend: không gửi fields / order_by chứa hàm SQL
        for root, _d, files in os.walk(FRONT):
            for fn in files:
                if fn.endswith((".vue", ".js")):
                    src = _read(root, fn)
                    for m in __import__("re").finditer(r"fields:\s*\[([^\]]*)\]", src):
                        self.assertFalse(any(x in m.group(1).lower() for x in ("count(", "sum(", "max(")), fn)

    # R6-G4-05 (a): phân công làm mất quyền xem của người giao → không còn toast "Không thuộc phạm vi được giao"
    def test_r6g4_05_assign_no_red_toast(self):
        buyer = _user("r7g4.buyer@sc.local", ["SupplyCore Purchaser"])
        mgr = _user("r7g4.manager@sc.local", ["SupplyCore Manager"])
        a = _alert("expiring_batch", "SC Batch", None, buyer)
        a.db_set("sc_recipients", "")
        frappe.set_user(buyer)
        frappe.local.message_log = []
        from frappe import handler
        frappe.local.response = frappe._dict(docs=[])
        handler.run_doc_method("assign_alert", dt="SC Alert", dn=a.name, args={"user": mgr})
        r = frappe.local.response.get("message")
        self.assertEqual(r.get("assigned_to"), mgr)
        self.assertEqual(r.get("can_read"), 0)
        self.assertEqual([m for m in frappe.local.message_log], [])
        frappe.set_user("Administrator")
        self.assertTrue(frappe.db.exists("ToDo", {"reference_type": "SC Alert", "reference_name": a.name, "allocated_to": mgr}))

    # R7-G4-02: khối fallback lưu đúng khóa, lịch sử cũ được làm sạch, lỗi API tiếng Việt
    def test_r7g4_02_fallback_block_and_history(self):
        from anthropic.types.beta import BetaFallbackBlock
        from supplycore.assistant.agent import _block_dump, clean_assistant_content, sanitize_history
        b = BetaFallbackBlock.model_validate({"type": "fallback", "from": {"model": "claude-opus-5-5"},
                                              "to": {"model": "claude-opus-4-8"}, "trigger": {"type": "refusal"}})
        d = _block_dump(b)
        self.assertIn("from", d)
        self.assertNotIn("from_", d)
        # mid-output fallback: bỏ thinking / tool_use / server_tool_use mồ côi trước ranh giới, giữ text + fallback + phần sau
        content = [{"type": "thinking", "thinking": "", "signature": "s"}, {"type": "text", "text": "a"},
                   {"type": "tool_use", "id": "t0", "name": "x", "input": {}},
                   {"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {}},
                   {"type": "fallback", "from_": {"model": "m1"}, "to": {"model": "m2"}},
                   {"type": "thinking", "thinking": "", "signature": "s2"},
                   {"type": "tool_use", "id": "t1", "name": "x", "input": {}}]
        out = clean_assistant_content(content)
        self.assertEqual([c["type"] for c in out], ["text", "fallback", "thinking", "tool_use"])
        self.assertEqual(out[1]["from"], {"model": "m1"})
        self.assertEqual(out[3]["id"], "t1")
        hist = [{"role": "user", "content": "hỏi"}, {"role": "assistant", "content": content},
                {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "x"},
                                             {"type": "tool_result", "tool_use_id": "t1", "content": "y"}]}]
        h = sanitize_history(hist)
        self.assertEqual([c["tool_use_id"] for c in h[2]["content"]], ["t1"])
        self.assertNotIn("from_", str(h))
        # pre-output fallback (đầu danh sách): không bỏ gì, chỉ sửa khóa
        pre = [{"type": "fallback", "from_": {"model": "m1"}, "to": {"model": "m2"}}, {"type": "text", "text": "ok"}]
        self.assertEqual([c["type"] for c in clean_assistant_content(pre)], ["fallback", "text"])

    def test_r7g4_02_friendly_error(self):
        import anthropic
        import httpx2 as httpx
        from supplycore.assistant.agent import friendly_error
        req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
        resp = httpx.Response(400, request=req, headers={"request-id": "req_011abc"})
        e = anthropic.BadRequestError("messages.1.content.0.fallback.from: Field required (request_id: req_011abc)",
                                      response=resp, body=None)
        msg = friendly_error(e)
        self.assertNotIn("request_id", msg)
        self.assertNotIn("req_", msg)
        self.assertIn("Trợ lý", msg)
        self.assertIn("anh/chị", friendly_error(RuntimeError("boom")))
        from supplycore.api.assistant import _clean_err
        self.assertNotIn("request_id", _clean_err("Trợ lý gặp lỗi: Error code: 400 - {...} (request_id: req_1)"))
        self.assertEqual(_clean_err("Câu bình thường"), "Câu bình thường")

    # R7-G4-03: help-doc .dsl → HTML
    def test_r7g4_03_dsl_help_doc(self):
        from supplycore.api.assistant import kb_doc
        from supplycore.assistant import dsl
        r = kb_doc("docs/_manual_build/content/34_m4.dsl")
        self.assertEqual(r["title"], "3.4 M4 · Quản lý kho")
        h = r["html"]
        for raw in ("FIRST\t", "BODY\t", "\nOL", "TABLE\t", "ROW\t", "**", "# Nguồn"):
            self.assertNotIn(raw, h)
        self.assertNotIn("Nguồn: kpi.py", h)
        self.assertIn("<h2>3.4 M4 · Quản lý kho</h2>", h)
        self.assertIn("<ol>", h)
        self.assertIn("<strong>", h)
        self.assertIn("<table>", h)
        src = "# Nguồn: abc.py\nH2\t9.9\tTiêu đề\nFIRST\tĐoạn **đậm** <script>x</script>\nOL\ta\nOL\tb\nIMG\tẢnh không có\nTABLE\tA|B\nROW\t1|2\n"
        out = dsl.to_html(src)
        self.assertNotIn("abc.py", out)
        self.assertNotIn("<script>", out)
        self.assertIn("<strong>đậm</strong>", out)
        self.assertIn("<ol><li>a</li><li>b</li></ol>", out)
        self.assertNotIn("Ảnh không có", out)
        self.assertEqual(dsl.title(src), "9.9 Tiêu đề")
        md = dsl.to_markdown(src)
        self.assertIn("## 9.9 Tiêu đề", md)
        self.assertNotIn("FIRST", md)
        # ảnh phục vụ an toàn
        for bad in ("../build_docx.py", "manifest.json", "/etc/passwd", "..", "x.png/../../a.png", ".hidden.png"):
            self.assertIsNone(dsl.image_file(bad), bad)
        imgs = [n for n in os.listdir(dsl.IMG_DIR) if n.endswith(".png")]
        if imgs:
            self.assertTrue(dsl.image_file(imgs[0]))
        from supplycore.api.assistant import kb_img
        with self.assertRaises(frappe.PermissionError):
            kb_img("../build_docx.py")
        vue = _read(FRONT, "pages", "HelpDoc.vue")
        self.assertIn("UX-R7-G4-03", vue)

    # R7-G4-04: tải PDF không cần wkhtmltopdf; lỗi không kèm chi tiết tiếng Anh
    def test_r7g4_04_pdf(self):
        import importlib.util
        from supplycore.api import print as sc_print
        po = frappe.get_all("SC Purchase Order", limit=1, pluck="name")
        if importlib.util.find_spec("plutoprint") and po:
            pdf = frappe.get_print("SC Purchase Order", po[0], None, as_pdf=True, no_letterhead=1, pdf_generator="PlutoPrint")
            self.assertTrue(pdf.startswith(b"%PDF"))
        if not po:
            return
        with patch.object(frappe, "get_print", side_effect=OSError("No wkhtmltopdf executable found: b''")), \
                patch.object(frappe, "log_error"):
            with self.assertRaises(frappe.ValidationError) as cm:
                sc_print.download_pdf("SC Purchase Order", po[0])
        msg = str(cm.exception)
        self.assertNotIn("Chi tiết", msg)
        self.assertNotIn("wkhtmltopdf executable", msg)
        self.assertIn("Lưu thành PDF", msg)

    # R7-G4-05: kho nhận PO khẩn / yêu cầu vật tư nháp giữ Nháp
    def test_r7g4_05_receiving_warehouse(self):
        from supplycore.m11_dashboard.doctype.sc_alert.sc_alert import SCAlert
        transit = frappe.db.get_value("SC Warehouse", {"warehouse_type": "Transit", "disabled": 0, "is_group": 0}, "name")
        if transit:
            with self.assertRaises(frappe.ValidationError):
                SCAlert._receiving_warehouse("KHONG-CO-VAT-TU", transit)
        sub = frappe.db.get_value("SC Warehouse", {"warehouse_type": "Sub", "disabled": 0, "is_group": 0}, "name")
        if sub:
            self.assertEqual(SCAlert._receiving_warehouse("KHONG-CO-VAT-TU", sub), sub)
        # không suy ra được: không lấy "kho Sub đầu tiên theo tên" — trả kho Main / kho mặc định trong Cài đặt, hoặc hỏi chọn kho
        try:
            wh = SCAlert._receiving_warehouse("KHONG-CO-VAT-TU")
            wtype = frappe.db.get_value("SC Warehouse", wh, "warehouse_type")
            default = frappe.db.get_single_value("SupplyCore Settings", "default_warehouse")
            self.assertTrue(wtype == "Main" or wh == default, wh)
        except frappe.ValidationError as e:
            self.assertIn("chọn Kho nhận", str(e))
        src = _read(APP, "m11_dashboard", "doctype", "sc_alert", "sc_alert.py")
        self.assertIn('top_receipt("i.item_type"', src)
        self.assertIn('top_receipt("i.item_group"', src)
        self.assertNotIn('"warehouse_type": "Sub"}, "name",\n                                         order_by="name asc"', src)
        js = _read(FRONT, "actions.js")
        self.assertIn("UX-R7-G4-05", js)

    def test_r7g4_05_draft_mr_status(self):
        src = _read(APP, "m11_dashboard", "doctype", "sc_alert", "sc_alert.py")
        self.assertNotIn('frappe.db.set_value("SC Material Request", mr.name, "status", "Ordered")', src)
        mr_src = _read(APP, "supplycore", "doctype", "sc_material_request", "sc_material_request.py")
        self.assertIn('self.status = "Draft"', mr_src)
        self.assertIn("before_submit", mr_src)

    # R7-G4-06: .docx đúng host:cổng, không lặp tiêu đề
    def test_r7g4_06_docx(self):
        from supplycore.assistant.docgen import markdown_to_docx, strip_leading_title
        self.assertEqual(strip_leading_title("Hướng dẫn A", "# Hướng dẫn A\n\nNội dung"), "Nội dung")
        self.assertEqual(strip_leading_title("Hướng dẫn A", "**Hướng dẫn A**\nX"), "X")
        self.assertEqual(strip_leading_title("Hướng dẫn A", "# Mục khác\nX"), "# Mục khác\nX")
        import io
        import zipfile
        data = markdown_to_docx("Hướng dẫn A", "# Hướng dẫn A\n\nXem [Danh sách](/supplycore/list/SC%20Item)",
                                base_url="http://supplycore.localhost:8000")
        xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode()
        self.assertEqual(xml.count("Hướng dẫn A"), 1)
        rels = "".join(zipfile.ZipFile(io.BytesIO(data)).read(n).decode()
                       for n in zipfile.ZipFile(io.BytesIO(data)).namelist() if n.endswith(".rels") or n.endswith("document.xml"))
        self.assertIn("http://supplycore.localhost:8000/supplycore/list/SC%20Item", rels)
        from supplycore.assistant.tools import create_document
        frappe.flags.sc_base_url = "http://supplycore.localhost:8000"
        with patch("supplycore.assistant.docgen.markdown_to_docx", wraps=markdown_to_docx) as m:
            create_document({"title": "R7G4 tài liệu", "content": "# R7G4 tài liệu\n\nNội dung"})
            self.assertEqual(m.call_args.kwargs.get("base_url"), "http://supplycore.localhost:8000")
        src = _read(APP, "api", "assistant.py")
        self.assertEqual(src.count("base_url=_base_url()"), 2)
