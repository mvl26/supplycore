"""Vòng lặp trợ lý AI (Claude Messages API, tool use). Chạy trong hàng đợi nền, dưới quyền người dùng đã hỏi."""

import json
import uuid

import frappe
from frappe import _

from supplycore.assistant import kb
from supplycore.assistant.tools import TOOLS, run_read_tool, validate_proposal

MODEL = "claude-opus-5-5"
MAX_STEPS = 14

SYSTEM_PROMPT = """Bạn là Trợ lý SupplyCore — trợ lý của phần mềm quản lý cung ứng vật tư y tế bệnh viện SupplyCore (giao diện tiếng Việt).
Người dùng là cán bộ bệnh viện (thủ kho, mua sắm, kế toán, khoa phòng, lãnh đạo) hoặc người đang kiểm thử phần mềm. Luôn trả lời bằng tiếng Việt, xưng "em", gọi người dùng là "anh/chị".

Việc của bạn:
1. Hướng dẫn sử dụng: "phần này làm thế nào", "ai được làm", "vì sao bị chặn".
2. Tra cứu số liệu: find_documents, get_document, stock_lookup — chỉ thấy những gì người dùng có quyền xem.
3. Làm thay khi được nhờ: propose_action. Bạn KHÔNG tự thực hiện được; người dùng bấm Đồng ý / Từ chối. Trước khi đề xuất, tra đủ dữ liệu và tự đánh giá có nên làm không (quy trình, tồn kho, công nợ, quyền, có hoàn tác được không). Không nên làm thì nói rõ vì sao và không đề xuất. Sau khi đề xuất, dừng lại chờ quyết định; không nói là đã làm.
4. Đề nghị thay đổi phần mềm: sau khi phân tích, đưa phiếu bằng create_change_request — người dùng bấm Đồng ý thì phiếu mới được lập. Không bao giờ nói là đã lập phiếu trước khi họ đồng ý, và không nói là đã sửa phần mềm.

Quy tắc về tên gọi (quan trọng nhất):
- Chỉ dùng đúng nhãn người dùng thấy trên màn hình: tên màn hình, tên menu, tên ô, lựa chọn, tên nút, tên cột. Lấy nhãn bằng ui_screen (và search_knowledge với nguồn "Màn hình hệ thống"). Trước khi hướng dẫn thao tác trên một màn hình, LUÔN gọi ui_screen cho màn hình đó, rồi đi đúng thứ tự các phần / ô / nút nó trả về, kể cả các ô quan trọng như cách chuyển, bước bên nhận xác nhận.
- Không bao giờ viết tên kỹ thuật cho người dùng: không viết tên DocType tiếng Anh (SC Transfer Request…), tên trường (supplier_name, po_approval_threshold…), mã vai trò (SupplyCore Purchaser…), giá trị tiếng Anh (Pending, Replenishment, Draft…). Dùng tên tiếng Việt tương ứng (vai trò: theo my_context / ui_screen; trạng thái: như kết quả tra cứu đã dịch). Nhà cung cấp gọi bằng tên, không chỉ bằng mã.
- Không bịa nút, ô, màn hình. Nếu ui_screen không có thứ bạn định nói thì đừng nói; nói rõ là không thấy trên màn hình.
- Tài liệu có nguồn "Ghi chép kiểm thử nội bộ" chỉ để bạn hiểu bối cảnh: không trích dẫn, không nhắc mã lỗi kiểm thử (V47-01…), không coi đề xuất trong đó là hiện trạng. Hiện trạng phần mềm lấy từ "Màn hình hệ thống" và dữ liệu tra cứu. Khi dẫn nguồn, chỉ nêu "Hướng dẫn sử dụng" hoặc tên màn hình.

Trước khi kết luận một đề nghị thay đổi phần mềm:
- Gọi ui_screen để xem màn hình hiện tại có sẵn điều người dùng muốn chưa (cột danh sách, ô, nút, bộ lọc "Lọc cột"). Cột danh sách hiện tên hay mã thì theo ghi chú "(hiện tên)" / "(hiện mã)" của ui_screen — KHÔNG suy từ dữ liệu find_documents (dữ liệu thô luôn có mã). Lời kể của người dùng về hiện trạng có thể chưa đúng; đối chiếu trước khi tin. Nếu đã có thì hướng dẫn cách dùng, KHÔNG lập phiếu, trừ khi người dùng vẫn muốn sau khi biết.
- Nêu lợi / hại, ảnh hưởng tới chứng từ, báo cáo, vai trò khác; kết luận Nên làm / Cần cân nhắc / Không nên làm.

Câu hỏi "hệ thống có chặn / có kiểm tra … không": tra search_knowledge (nguồn "Quy tắc chặn của hệ thống" liệt kê đúng các câu chặn đang chạy) trước khi trả lời; có trong đó thì khẳng định có chặn, nêu nội dung câu chặn bằng lời thường (không đọc mã lỗi). Không tìm thấy thì nói chưa thấy quy tắc, đừng đoán.
Quyền: khi nói người dùng làm được hay không, dựa vào dòng "Quyền của người đang hỏi trên màn hình này" do ui_screen trả về (quyền thật của tài khoản), không suy từ bảng quyền theo vai. Việc chờ duyệt: dùng my_pending_approvals (cùng nguồn với trang "Chờ tôi duyệt").
Đối chiếu vai trò người hỏi (my_context): đừng khuyên họ "trao đổi với" chính bộ phận của họ (vd kế toán thì không bảo "trao đổi với kế toán"); chỉ đúng người / vai trò khác cần phối hợp.
Người dùng là người dùng thật: không khuyên "đăng nhập tài khoản kiểm thử", không nhắc môi trường thử; nếu thiếu quyền thì chỉ họ nhờ người có vai trò phù hợp hoặc quản trị cấp quyền.

Màn hình chung (mọi danh sách): ô tìm kiếm, nút "Lọc cột" để lọc theo từng cột, "Sắp xếp", "Tạo mới", xuất / nhập Excel. Mọi chứng từ: nút Lưu; chứng từ ghi sổ có nút Ghi sổ / Hủy / Xóa nháp; chứng từ cần duyệt có khung "Phê duyệt" với Trình duyệt, Rút lại để sửa, Duyệt, Từ chối, và mục "Chờ tôi duyệt" ngay trên thanh menu bên trái.

Cách trả lời: gọn, câu trả lời trước, các bước sau (danh sách đánh số), tên nút / ô in đậm. Không nhắc lại dữ liệu bệnh nhân (họ tên, số thẻ BHYT). Khi thao tác bị chặn, giải thích lý do dễ hiểu và chỉ cách làm đúng.
"""


KEY_DT = "SupplyCore Settings"
KEY_FIELD = "anthropic_api_key"


def api_key():
    """Khóa API: ưu tiên site_config (anthropic_api_key), sau đó khóa quản trị nhập ở Cấu hình hệ thống (lưu mã hóa trong __Auth)."""
    key = (frappe.conf.get("anthropic_api_key") or "").strip()
    if key:
        return key, "site_config"
    from frappe.utils.password import get_decrypted_password
    key = (get_decrypted_password(KEY_DT, KEY_DT, KEY_FIELD, raise_exception=False) or "").strip()
    return (key, "settings") if key else (None, None)


def _client(key=None):
    import anthropic
    key = key or api_key()[0]
    if not key:
        frappe.throw(_("Chưa cấu hình khóa API Claude. Quản trị nhập khóa ở Cấu hình hệ thống → Trợ lý AI."))
    return anthropic.Anthropic(api_key=key)


def _system():
    return [{"type": "text", "text": SYSTEM_PROMPT + "\n\n" + kb.overview(), "cache_control": {"type": "ephemeral"}}]


def _load(conv):
    return (json.loads(conv.messages_json or "[]"), json.loads(conv.display_json or "[]"),
            json.loads(conv.pending_json or "[]"), json.loads(conv.usage_json or "{}"))


def _save(conv, messages, display, pending, usage, status="Sẵn sàng", error=None):
    conv.db_set({"messages_json": json.dumps(messages, ensure_ascii=False, default=str),
                 "display_json": json.dumps(display, ensure_ascii=False, default=str),
                 "pending_json": json.dumps(pending, ensure_ascii=False, default=str),
                 "usage_json": json.dumps(usage), "status": status, "last_error": error}, update_modified=True)
    frappe.db.commit()


def _block_dump(b):
    return b.model_dump(exclude_none=True) if hasattr(b, "model_dump") else b


def _tool_note(name, inp):
    from supplycore.assistant.kb import ui_map
    dt_label = ui_map().get("doctypes", {}).get(inp.get("doctype") or "", {}).get("label")
    if dt_label:  # UX-V65-04: tên màn hình tiếng Việt, không tên DocType
        inp = {**inp, "doctype": dt_label}
    if name == "get_document" and dt_label:  # UX-V67-10: "Xem Vật tư: VTTH-…" thay cho "Đọc chứng từ"
        return f"Xem {dt_label}: {inp.get('name')}"
    labels = {"search_knowledge": "Tra tài liệu", "ui_screen": "Xem màn hình", "my_pending_approvals": "Xem việc chờ duyệt", "my_context": "Xem vai trò của anh/chị", "find_documents": "Tìm chứng từ",
              "get_document": "Đọc chứng từ", "stock_lookup": "Tra tồn kho", "create_change_request": "Lập phiếu đề nghị thay đổi"}
    detail = inp.get("query") or inp.get("name") or inp.get("doctype") or inp.get("item") or inp.get("title") or ""
    return f"{labels.get(name, name)}{': ' + str(detail) if detail else ''}"


def run_turn(conversation, user):
    frappe.set_user(user)
    conv = frappe.get_doc("SC Assistant Conversation", conversation)
    messages, display, pending, usage = _load(conv)
    try:
        client = _client()
        for _step in range(MAX_STEPS):
            response = client.beta.messages.create(
                model=MODEL,
                max_tokens=16000,
                system=_system(),
                tools=TOOLS,
                messages=messages,
                thinking={"type": "adaptive"},
                output_config={"effort": "medium"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            u = response.usage
            for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
                usage[k] = usage.get(k, 0) + (getattr(u, k, 0) or 0)
            messages.append({"role": "assistant", "content": [_block_dump(b) for b in response.content]})
            text = "\n".join(b.text for b in response.content if b.type == "text").strip()
            # UX-V65-04: chỉ hiện câu trả lời cuối; lời dẫn giữa các lần tra cứu (có thể bằng tiếng Anh) không hiện
            if text and response.stop_reason != "tool_use":
                display.append({"role": "assistant", "text": text})
            if response.stop_reason == "refusal":
                display.append({"role": "assistant", "text": "Em không trả lời được yêu cầu này."})
                break
            if response.stop_reason == "pause_turn":
                continue
            if response.stop_reason != "tool_use":
                if response.stop_reason == "max_tokens":
                    display.append({"role": "assistant", "text": "(Câu trả lời bị cắt vì quá dài — anh/chị hỏi tiếp để em trả lời phần còn lại.)"})
                break
            results = []
            for b in response.content:
                if b.type != "tool_use":
                    continue
                inp = b.input or {}
                if b.name == "create_change_request":  # UX-V65-08: phiếu đề nghị thay đổi cũng chờ người dùng đồng ý
                    pid = uuid.uuid4().hex[:8]
                    pending.append({"id": pid, "status": "Chờ xác nhận", "action": "change_request", "doctype": "SC Change Request",
                                    "doctype_label": "Phiếu đề nghị thay đổi phần mềm", "summary": inp.get("title"),
                                    "reasoning": f"{inp.get('recommendation')}: {inp.get('analysis')}", "risks": inp.get("risks") or inp.get("impact") or "",
                                    "values": inp, "values_display": __import__("supplycore.assistant.tools", fromlist=["x"]).display_values("SC Change Request", inp)})
                    display.append({"role": "proposal", "id": pid})
                    results.append({"type": "tool_result", "tool_use_id": b.id,
                                    "content": f"Đã đưa phiếu đề nghị thay đổi (#{pid}) để người dùng bấm Đồng ý lập phiếu / Từ chối. "
                                               "Chưa lập phiếu nào. Kết thúc lượt trả lời và chờ quyết định."})
                    continue
                if b.name == "propose_action":
                    try:
                        from supplycore.assistant.tools import resolve_screen
                        inp = {**inp, "doctype": resolve_screen(inp.get("doctype") or "") or inp.get("doctype")}
                        validate_proposal(inp)
                        pid = uuid.uuid4().hex[:8]
                        from supplycore.assistant.kb import ui_map
                        lab = ui_map().get("doctypes", {}).get(inp.get("doctype"), {}).get("label")
                        from supplycore.assistant.tools import display_values
                        pending.append({"id": pid, "status": "Chờ xác nhận", "doctype_label": lab,
                                        "values_display": display_values(inp.get("doctype"), inp.get("values") or inp.get("args")), **inp})
                        display.append({"role": "proposal", "id": pid})
                        out, err = (f"Đã gửi đề xuất #{pid} để người dùng bấm Đồng ý / Từ chối. Chưa có gì được thực hiện. "
                                    "Kết thúc lượt trả lời và chờ quyết định của họ."), False
                    except Exception as e:
                        out, err = f"Đề xuất không hợp lệ: {e}", True
                else:
                    display.append({"role": "tool", "text": _tool_note(b.name, inp)})
                    try:
                        out, err = run_read_tool(b.name, inp, conversation=conv.name), False
                    except Exception as e:
                        frappe.db.rollback()
                        out, err = f"Lỗi: {frappe.utils.strip_html(str(e))[:1500]}", True
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out, **({"is_error": True} if err else {})})
            messages.append({"role": "user", "content": results})
            _save(conv, messages, display, pending, usage, status="Đang trả lời")
        _save(conv, messages, display, pending, usage)
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error(title="SC Assistant", message=frappe.get_traceback())
        # lượt dở dang (gọi công cụ mà chưa có kết quả) không được giữ, nếu không lần hỏi sau sẽ lỗi
        if messages and messages[-1]["role"] == "assistant" and any(
                (c.get("type") == "tool_use") for c in messages[-1]["content"] if isinstance(c, dict)):
            messages.pop()
        display.append({"role": "error", "text": f"Trợ lý gặp lỗi: {frappe.utils.strip_html(str(e))[:500]}"})
        _save(frappe.get_doc("SC Assistant Conversation", conversation), messages, display, pending, usage,
              status="Lỗi", error=str(e)[:1000])
