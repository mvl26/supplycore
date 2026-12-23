"""UX-R6-AL: trợ lý gắn link chứng từ / màn hình / tài liệu; xem tài liệu an toàn; tạo tài liệu tải về (giả lập Claude)."""

import io
import json
import zipfile
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.assistant import kb, links, tools


def _block(**kw):
    return SimpleNamespace(model_dump=lambda exclude_none=True: kw, **kw)


def _resp(content, stop):
    return SimpleNamespace(content=content, stop_reason=stop,
                           usage=SimpleNamespace(input_tokens=1, output_tokens=1, cache_read_input_tokens=0, cache_creation_input_tokens=0))


class FakeClient:
    def __init__(self, script):
        self.script, self.kwargs = list(script), []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.kwargs.append(kw)
        return self.script.pop(0)


class TestAssistantLinks(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self._t0 = frappe.utils.now()

    def tearDown(self):
        import os
        frappe.set_user("Administrator")
        # tệp vừa ghi ra đĩa không theo rollback → xóa tay
        for url in frappe.get_all("File", filters={"creation": [">=", self._t0], "is_private": 1}, pluck="file_url"):
            path = frappe.get_site_path(url.lstrip("/"))
            if os.path.exists(path):
                os.remove(path)
        frappe.db.rollback()

    def test_doc_links(self):
        self.assertEqual(links.doc_link("SC Purchase Order", "SC-PO-2026-00001"),
                         "/supplycore/doc/SC%20Purchase%20Order/SC-PO-2026-00001")
        self.assertEqual(links.doc_link("SC Item", "VT/01 A"), "/supplycore/doc/SC%20Item/VT%2F01%20A")
        self.assertEqual(links.doc_link("User", "a@b.vn"), "/app/user/a%40b.vn")
        self.assertEqual(links.list_link("SC Purchase Receipt"), "/supplycore/list/SC%20Purchase%20Receipt")
        self.assertEqual(links.new_link("SC Item"), "/supplycore/doc/SC%20Item/new")
        self.assertEqual(links.md("Phiếu [1]", "/x"), "[Phiếu (1)](/x)")

    def test_read_tools_return_links(self):
        out = json.loads(tools.run_read_tool("find_documents", {"doctype": "SC Item", "fields": ["item_name"], "limit": 2}))
        self.assertTrue(out["list_link"].startswith("/supplycore/list/"))
        for r in out["rows"]:
            self.assertEqual(r["link"], links.doc_link("SC Item", r["name"]))
        if out["rows"]:
            d = json.loads(tools.run_read_tool("get_document", {"doctype": "SC Item", "name": out["rows"][0]["name"]}))
            self.assertEqual(d["link"], out["rows"][0]["link"])
        scr = tools.run_read_tool("ui_screen", {"screen": "Phiếu nhập kho"})
        self.assertIn("(/supplycore/list/SC%20Purchase%20Receipt)", scr)
        self.assertIn("Link tạo mới", scr)

    def test_search_knowledge_links(self):
        allowed = links.allowed_docs()
        self.assertTrue(allowed)
        self.assertNotIn(kb.TEST_DOC, allowed)
        rel = next(iter(allowed))
        url = links.kb_doc_link(rel, "Mục A")
        self.assertTrue(url.startswith("/supplycore/help-doc?path="))
        self.assertIn("h=M%E1%BB%A5c%20A", url)
        self.assertIsNone(links.kb_doc_link(kb.TEST_DOC, "x"))
        self.assertIsNone(links.kb_doc_link("docs/bug/x.md"))
        label = kb.ui_map()["doctypes"]["SC Purchase Receipt"]["label"]
        self.assertEqual(links.kb_doc_link(kb.SYS_SOURCE, label), links.list_link("SC Purchase Receipt"))

    def test_kb_doc_endpoint_blocks_traversal_and_internal(self):
        from supplycore.api.assistant import kb_doc
        for bad in ("../supplycore/hooks.py", "docs/../supplycore/hooks.py", "/etc/passwd", kb.TEST_DOC,
                    "docs/bug/anything.md", "docs/superpowers/plans/x.md", "docs/SupplyCore_Master_Data_Import.xlsx",
                    "docs/../../../sites/common_site_config.json"):
            with self.assertRaises(frappe.PermissionError, msg=bad):
                kb_doc(bad)
        rel = next(p for p in links.allowed_docs() if p.endswith(".md"))
        r = kb_doc(rel)
        self.assertTrue(r["html"])
        self.assertNotIn("<script", r["html"].lower())
        self.assertIn("download=1", r["download_url"])
        frappe.set_user("Guest")
        with self.assertRaises(frappe.PermissionError):
            kb_doc(rel)

    def test_create_document_private_file(self):
        conv = frappe.get_doc({"doctype": "SC Assistant Conversation", "user": "Administrator", "title": "TEST AL"}).insert(ignore_permissions=True)
        res = tools.create_document({"title": "Hướng dẫn ../../nhập kho", "format": "docx",
                                     "content": "# Bước\n1. Mở [Phiếu nhập kho](/supplycore/list/SC%20Purchase%20Receipt)\n- **Lưu**\n| A | B |\n|---|---|\n| 1 | 2 |"},
                                    conversation=conv.name)
        f = frappe.get_doc("File", res["file"])
        self.assertTrue(f.is_private)
        self.assertEqual(f.attached_to_name, conv.name)
        self.assertTrue(f.file_url.startswith("/private/files/huong-dan-nhap-kho-"))
        self.assertNotIn("..", f.file_name)
        self.assertIn(f"]({f.file_url})", res["message"])
        with zipfile.ZipFile(io.BytesIO(f.get_content())) as z:
            xml = z.read("word/document.xml").decode()
        self.assertIn("Phiếu nhập kho (http", xml)
        md = tools.create_document({"title": "Biên bản", "format": "md", "content": "Nội dung"})
        self.assertIn("Nội dung", frappe.get_doc("File", md["file"]).get_content().decode() if isinstance(
            frappe.get_doc("File", md["file"]).get_content(), bytes) else frappe.get_doc("File", md["file"]).get_content())
        with self.assertRaises(frappe.ValidationError):
            tools.create_document({"title": "x", "format": "md", "content": "a" * (tools.MAX_DOC_CHARS + 1)})

    def test_execute_proposal_result_has_link(self):
        res = tools.execute_proposal({"action": "create", "doctype": "SC Change Request",
                                      "values": {"title": "TEST AUTO AL", "problem": "p", "proposal": "q"}})
        name = frappe.get_all("SC Change Request", filters={"title": "TEST AUTO AL"}, pluck="name")[0]
        self.assertIn(f"[{name}](/supplycore/doc/SC%20Change%20Request/{name})", res)
        self.assertNotIn("SC Change Request " + name, res)  # không lộ tên DocType ở chữ hiển thị

    def test_turn_create_document_and_effort(self):
        from supplycore.assistant import agent
        conv = frappe.get_doc({"doctype": "SC Assistant Conversation", "user": "Administrator", "title": "TEST AL2",
                               "messages_json": json.dumps([{"role": "user", "content": "Soạn hướng dẫn"}])}).insert(ignore_permissions=True)
        fake = FakeClient([
            _resp([_block(type="tool_use", id="t1", name="create_document",
                          input={"title": "HD", "content": "Nội dung", "format": "md"})], "tool_use"),
            _resp([_block(type="text", text="Đã lưu [HD.md](/private/files/x.md)")], "end_turn"),
        ])
        with patch.object(agent, "_client", return_value=fake), patch.object(frappe.db, "commit"):
            agent.run_turn(conv.name, "Administrator")
        display = json.loads(frappe.db.get_value("SC Assistant Conversation", conv.name, "display_json"))
        f = next(d for d in display if d["role"] == "file")
        self.assertTrue(f["url"].startswith("/private/files/"))
        self.assertEqual(fake.kwargs[0]["output_config"], {"effort": "high"})
        self.assertIn("link Markdown", fake.kwargs[0]["system"][0]["text"])
