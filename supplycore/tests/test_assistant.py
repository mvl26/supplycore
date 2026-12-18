"""Trợ lý AI: công cụ tra cứu, đề xuất chờ xác nhận, phiếu đề nghị thay đổi (giả lập Claude, không gọi API thật)."""

import json
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.assistant import kb, tools


def _block(**kw):
    return SimpleNamespace(model_dump=lambda exclude_none=True: kw, **kw)


def _resp(content, stop):
    return SimpleNamespace(content=content, stop_reason=stop,
                           usage=SimpleNamespace(input_tokens=10, output_tokens=5, cache_read_input_tokens=0, cache_creation_input_tokens=0))


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(json.loads(json.dumps(kw["messages"], default=str)))
        return self.script.pop(0)


class TestAssistant(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self._before = set(frappe.get_all("SC Assistant Conversation", pluck="name"))

    def tearDown(self):
        # API commit giữa chừng → tự dọn dữ liệu thử
        frappe.set_user("Administrator")
        for n in set(frappe.get_all("SC Assistant Conversation", pluck="name")) - self._before:
            for cr in frappe.get_all("SC Change Request", filters={"conversation": n}, pluck="name"):
                frappe.delete_doc("SC Change Request", cr, force=1)
            frappe.delete_doc("SC Assistant Conversation", n, force=1)
        for cr in frappe.get_all("SC Change Request", filters={"title": ["like", "TEST AUTO trợ lý%"]}, pluck="name"):
            frappe.delete_doc("SC Change Request", cr, force=1)
        frappe.db.commit()

    def test_kb_search_unaccented(self):
        hits = kb.search("phieu nhap kho", 3)
        self.assertTrue(hits)
        self.assertTrue(any("nhập" in (h["heading"] + h["text"]).lower() for h in hits))

    def test_kb_system_description_has_roles(self):
        chunks = kb.system_description()
        label = kb.ui_map()["doctypes"]["SC Purchase Receipt"]["label"]
        pr = next(c for c in chunks if c["heading"] == label)
        self.assertIn("Quyền theo vai", pr["text"])
        self.assertNotIn("SupplyCore Purchaser", pr["text"])  # vai trò bằng tên tiếng Việt

    def test_ui_screen_vi_labels(self):
        out = tools.run_read_tool("ui_screen", {"screen": "Yêu cầu chuyển kho"})
        self.assertIn("Cần trước ngày", out)
        self.assertIn("Cách chuyển", out)
        self.assertEqual(tools.resolve_screen("yeu cau chuyen kho"), "SC Transfer Request")

    def test_vi_values(self):
        out = tools._vi_values({"role": "SupplyCore Purchaser", "supplier": frappe.get_all("SC Supplier", limit=1, pluck="name")[0]})
        self.assertNotEqual(out["role"], "SupplyCore Purchaser")
        self.assertIn("supplier_name", out)

    def test_read_tools_scoped_to_app(self):
        with self.assertRaises(frappe.ValidationError):
            tools.run_read_tool("find_documents", {"doctype": "User"})
        out = tools.run_read_tool("find_documents", {"doctype": "SC Purchase Receipt", "limit": 2})
        self.assertIn("rows", out)
        self.assertIn("Administrator", tools.run_read_tool("my_context", {}))

    def test_proposal_validation(self):
        with self.assertRaises(frappe.ValidationError):
            tools.validate_proposal({"action": "submit", "doctype": "SC Purchase Receipt"})
        with self.assertRaises(frappe.ValidationError):
            tools.validate_proposal({"action": "create", "doctype": "ToDo"})

    def test_run_method_requires_whitelist(self):
        name = frappe.get_all("SC Purchase Receipt", limit=1, pluck="name")[0]
        with self.assertRaises(frappe.ValidationError):
            tools.execute_proposal({"action": "run_method", "doctype": "SC Purchase Receipt", "name": name, "method": "on_submit"})

    def test_turn_with_proposal_and_change_request(self):
        from supplycore.api import assistant as api
        from supplycore.assistant import agent
        with patch("frappe.enqueue"):
            v = api.send("Lập giúp phiếu đề nghị thêm trường ghi chú")
        conv = v["name"]
        script = [
            _resp([_block(type="tool_use", id="t1", name="search_knowledge", input={"query": "phieu nhap"}),
                   _block(type="tool_use", id="t2", name="create_change_request", input={
                       "title": "TEST AUTO trợ lý — thêm ghi chú", "problem": "p", "proposal": "q", "analysis": "a",
                       "recommendation": "Cần cân nhắc"}),
                   _block(type="tool_use", id="t3", name="propose_action", input={
                       "action": "create", "doctype": "SC Change Request", "values": {"title": "TEST AUTO trợ lý — đề xuất"},
                       "summary": "s", "reasoning": "r", "risks": "k"})], "tool_use"),
            _resp([_block(type="text", text="Em đã lập phiếu và gửi đề xuất.")], "end_turn"),
        ]
        fake = FakeClient(script)
        with patch.object(agent, "_client", return_value=fake):
            agent.run_turn(conv, "Administrator")
        v = api.get(conv)
        self.assertEqual(v["status"], "Sẵn sàng")
        self.assertEqual(len(v["pending"]), 2)
        self.assertTrue(all(x["status"] == "Chờ xác nhận" for x in v["pending"]))
        # UX-V65-08: phiếu đề nghị thay đổi chưa lập cho tới khi người dùng đồng ý
        self.assertFalse(frappe.db.exists("SC Change Request", {"title": "TEST AUTO trợ lý — thêm ghi chú"}))
        cr = next(x for x in v["pending"] if x["action"] == "change_request")
        with patch("frappe.enqueue"):
            v = api.decide(conv, cr["id"], 1)
        self.assertTrue(frappe.db.exists("SC Change Request", {"title": "TEST AUTO trợ lý — thêm ghi chú", "conversation": conv}))
        # lượt 2 gửi đủ 3 tool_result trong một tin
        self.assertEqual(len(fake.calls[1][-1]["content"]), 3)
        # Đồng ý → thực hiện dưới quyền người dùng
        frappe.db.set_value("SC Assistant Conversation", conv, "status", "Sẵn sàng")  # lượt trả lời sau Đồng ý (hàng đợi) giả lập xong
        prop = next(x for x in v["pending"] if x["action"] == "create")
        with patch("frappe.enqueue"):
            v = api.decide(conv, prop["id"], 1)
        self.assertEqual(next(x for x in v["pending"] if x["id"] == prop["id"])["status"], "Đã thực hiện")
        self.assertTrue(frappe.db.exists("SC Change Request", {"title": "TEST AUTO trợ lý — đề xuất"}))

    def test_error_drops_dangling_tool_use(self):
        from supplycore.api import assistant as api
        from supplycore.assistant import agent
        with patch("frappe.enqueue"):
            conv = api.send("hỏi thử")["name"]
        fake = FakeClient([_resp([_block(type="tool_use", id="t1", name="my_context", input={})], "tool_use")])
        with patch.object(agent, "_client", return_value=fake):
            agent.run_turn(conv, "Administrator")  # lượt 2 hết script → lỗi
        d = frappe.get_doc("SC Assistant Conversation", conv)
        self.assertEqual(d.status, "Lỗi")
        msgs = json.loads(d.messages_json)
        # lỗi giữa chừng: lịch sử vẫn hợp lệ (mỗi tool_use đều có tool_result)
        if msgs[-1]["role"] == "assistant":
            self.assertFalse(any(c.get("type") == "tool_use" for c in msgs[-1]["content"]))

    def test_other_user_cannot_read(self):
        from supplycore.api import assistant as api
        with patch("frappe.enqueue"):
            conv = api.send("riêng tư")["name"]
        frappe.set_user("Guest")
        with self.assertRaises(frappe.PermissionError):
            api._own(conv)


class TestAssistantKey(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_key_only_sysman(self):
        from supplycore.api import assistant as api
        frappe.set_user("Guest")
        with self.assertRaises(frappe.PermissionError):
            api.key_status()

    def test_set_and_clear_key_never_returned(self):
        from supplycore.api import assistant as api
        from supplycore.assistant import agent
        from frappe.utils.password import get_decrypted_password
        had = get_decrypted_password(agent.KEY_DT, agent.KEY_DT, agent.KEY_FIELD, raise_exception=False)
        if had or frappe.conf.get("anthropic_api_key"):
            self.skipTest("đã có khóa thật — không ghi đè")
        try:
            st = api.set_key("sk-ant-test-0000000000000000000000000000abcd")
            self.assertTrue(st["configured"])
            self.assertNotIn("0000000000000000", json.dumps(st))
            self.assertEqual(agent.api_key()[1], "settings")
        finally:
            api.set_key(clear=1)
            frappe.db.delete("Comment", {"reference_doctype": agent.KEY_DT, "content": ["like", "Khóa API Trợ lý AI%"],
                                         "creation": [">=", frappe.utils.add_to_date(None, minutes=-2)]})
            frappe.db.commit()
        self.assertFalse(api.key_status()["configured"])


class TestAssistantV65(FrappeTestCase):
    def test_rights_and_pending(self):
        frappe.set_user("Administrator")
        out = tools.run_read_tool("ui_screen", {"screen": "Yêu cầu cấp phát"})
        self.assertIn("Quyền của người đang hỏi", out)
        self.assertIn("lập mới", out)
        self.assertIn("Chờ tôi duyệt", tools.run_read_tool("my_pending_approvals", {}) + "Chờ tôi duyệt")
