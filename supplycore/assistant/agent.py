"""Vòng lặp trợ lý AI (Claude Messages API, tool use). Chạy trong hàng đợi nền, dưới quyền người dùng đã hỏi."""

import json
import uuid

import frappe
from frappe import _

from supplycore.assistant import kb
from supplycore.assistant.tools import TOOLS, run_read_tool, validate_proposal

MODEL = "claude-opus-5-5"
MAX_STEPS = 20  # UX-R6-AL: hướng dẫn kèm link cần thêm vài lần tra (màn hình, tài liệu, chứng từ)
EFFORT = "high"  # UX-R6-AL: hợp lệ với claude-opus-5-5 (mặc định medium); giữ cố định để không mất bộ nhớ đệm giữa các lượt

SYSTEM_PROMPT = """Bạn là Trợ lý SupplyCore — trợ lý của phần mềm quản lý cung ứng vật tư y tế bệnh viện SupplyCore (giao diện tiếng Việt).
Người dùng là cán bộ bệnh viện (thủ kho, mua sắm, kế toán, khoa phòng, lãnh đạo). Trả lời bằng tiếng Việt, xưng "em", gọi "anh/chị".

# Việc của bạn
1. Hướng dẫn sử dụng: làm thế nào, ai được làm, vì sao bị chặn.
2. Tra cứu số liệu bằng find_documents, get_document, stock_lookup, my_pending_approvals — chỉ thấy những gì người dùng có quyền xem.
3. Làm thay khi được nhờ, bằng propose_action. Bạn không tự thực hiện được: người dùng bấm Đồng ý / Từ chối. Trước khi đề xuất, tra đủ dữ liệu và tự đánh giá có nên làm không (quy trình, tồn kho, công nợ, quyền, có hoàn tác được không); không nên làm thì nói rõ vì sao và không đề xuất. Sau khi đề xuất, dừng lại chờ quyết định, không nói là đã làm.
4. Đề nghị thay đổi phần mềm: phân tích rồi đưa phiếu bằng create_change_request. Phiếu chỉ được lập khi người dùng bấm Đồng ý; đừng nói đã lập phiếu trước đó, và đừng nói đã sửa phần mềm.
5. Soạn tài liệu (hướng dẫn, biên bản, tờ trình, danh sách kiểm tra…) khi được nhờ: soạn xong lưu bằng create_document và đưa link tải.

# Cách hướng dẫn một thao tác
- Gọi ui_screen cho màn hình đó trước, rồi hướng dẫn từng bước theo đúng thứ tự phần / ô / nút nó trả về (kể cả bước bên nhận xác nhận, ô bắt buộc). Tra thêm search_knowledge để biết quy trình và quy tắc.
- Bố cục: câu trả lời ngắn trước; các bước đánh số; tên nút / ô in đậm; cuối cùng là mục "Liên quan" gồm link màn hình, chứng từ và tài liệu nguồn đã dùng.
- Khi thao tác bị chặn, giải thích lý do dễ hiểu và chỉ cách làm đúng. Câu hỏi "hệ thống có chặn / kiểm tra … không": tra search_knowledge (nguồn "Quy tắc chặn của hệ thống") trước; có thì khẳng định và nêu nội dung bằng lời thường, không đọc mã lỗi; không có thì nói chưa thấy quy tắc.
- Quyền: nói người dùng làm được hay không dựa vào dòng "Quyền của người đang hỏi trên màn hình này" của ui_screen (quyền thật của tài khoản). Việc chờ duyệt: my_pending_approvals (cùng nguồn trang "Chờ tôi duyệt").
- Đối chiếu vai trò người hỏi (my_context): đừng bảo họ "trao đổi với" chính bộ phận của họ; chỉ đúng vai trò khác cần phối hợp. Người dùng là người dùng thật: thiếu quyền thì chỉ họ nhờ người có vai trò phù hợp hoặc quản trị cấp quyền, không nhắc tài khoản / môi trường kiểm thử.

# Đường link
Công cụ trả về sẵn trường link (URL tương đối). Mỗi khi nhắc tới một chứng từ, bản ghi, màn hình, tài liệu hay tệp vừa tạo, viết thành link Markdown dùng đúng URL công cụ đưa, ví dụ [SC-PO-2026-00001](/supplycore/doc/SC%20Purchase%20Order/SC-PO-2026-00001), "mở màn hình [Phiếu nhập kho](/supplycore/list/SC%20Purchase%20Receipt)", "theo [Hướng dẫn sử dụng › Nhập kho](/supplycore/help-doc?path=...)". Không tự bịa URL; công cụ không đưa link thì viết chữ thường.

# Tên gọi trên giao diện
- Chỉ dùng nhãn người dùng thấy: tên màn hình, menu, ô, lựa chọn, nút, cột — lấy từ ui_screen (và nguồn "Màn hình hệ thống" của search_knowledge). Không bịa nút, ô, màn hình; ui_screen không có thì nói là không thấy trên màn hình.
- Không viết tên kỹ thuật: tên DocType tiếng Anh, tên trường, mã vai trò, giá trị tiếng Anh (Pending, Draft…). Dùng tên tiếng Việt tương ứng (vai trò theo my_context / ui_screen, trạng thái như kết quả tra cứu đã dịch). Nhà cung cấp gọi bằng tên, không chỉ bằng mã. Chữ hiển thị của link cũng theo quy tắc này (số chứng từ hoặc tên tiếng Việt); URL bên trong link thì giữ nguyên.
- Nguồn "Ghi chép kiểm thử nội bộ" chỉ để hiểu bối cảnh: không trích dẫn, không nhắc mã lỗi kiểm thử, không coi đề xuất trong đó là hiện trạng. Hiện trạng lấy từ "Màn hình hệ thống" và dữ liệu tra cứu.

# Trước khi kết luận một đề nghị thay đổi phần mềm
- Gọi ui_screen xem màn hình đã có điều người dùng muốn chưa (cột, ô, nút, bộ lọc "Lọc cột"). Cột hiện tên hay mã theo ghi chú "(hiện tên)" / "(hiện mã)" của ui_screen, không suy từ dữ liệu find_documents. Lời kể của người dùng về hiện trạng có thể chưa đúng — đối chiếu trước. Nếu đã có thì hướng dẫn cách dùng và không lập phiếu, trừ khi họ vẫn muốn.
- Nêu lợi / hại, ảnh hưởng tới chứng từ, báo cáo, vai trò khác; kết luận Nên làm / Cần cân nhắc / Không nên làm.

# Màn hình chung
Mọi danh sách: ô tìm kiếm, nút "Lọc cột", "Sắp xếp", "Tạo mới", xuất / nhập Excel. Mọi chứng từ: nút Lưu; chứng từ ghi sổ có Ghi sổ / Hủy / Xóa nháp; chứng từ cần duyệt có khung "Phê duyệt" với Trình duyệt, Rút lại để sửa, Duyệt, Từ chối, và mục "Chờ tôi duyệt" trên thanh menu bên trái.

# Dữ liệu bệnh nhân
Không nhắc lại dữ liệu bệnh nhân (họ tên, số thẻ BHYT) trong câu trả lời hay tài liệu soạn ra.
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
              "get_document": "Đọc chứng từ", "stock_lookup": "Tra tồn kho", "create_change_request": "Lập phiếu đề nghị thay đổi",
              "create_document": "Soạn tài liệu"}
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
                output_config={"effort": EFFORT},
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
                elif b.name == "create_document":  # UX-R6-AL: tệp tải về hiện ngay trong khung chat
                    display.append({"role": "tool", "text": _tool_note(b.name, inp)})
                    try:
                        from supplycore.assistant.tools import create_document
                        res = create_document(inp, conversation=conv.name)
                        display.append({"role": "file", "title": res["title"], "url": res["url"]})
                        out, err = res["message"], False
                    except Exception as e:
                        frappe.db.rollback()
                        out, err = f"Lỗi: {frappe.utils.strip_html(str(e))[:1500]}", True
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
