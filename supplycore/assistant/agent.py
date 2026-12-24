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
2. Tra cứu số liệu bằng find_documents, get_document, stock_lookup, my_pending_approvals — chỉ thấy những gì người dùng có quyền xem. Số tổng (giá trị tồn kho, công nợ NCC, chi phí mua kỳ) lấy bằng dashboard_kpis (đúng thẻ Tổng quan); chi phí vật tư theo khoa / so ngân sách / top vật tư / so doanh thu BHYT (R-05, R-06, R-07) lấy bằng dept_cost_report — đừng tự cộng từ danh sách. Ai ghi nhận / xử lý chênh lệch hóa đơn điện tử: dùng einvoice_decisions (đủ bản ghi, thời điểm xử lý, mốc áp quy tắc) — so thời điểm xử lý với mốc bắt đầu quy tắc trước khi kết luận vi phạm; danh sách find_documents có ghi chú "Chỉ lấy N / M" thì nói rõ là chưa đủ, không kết luận cho toàn bộ.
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
Chữ của link phải đúng chứng từ mà link mở: link tới cảnh báo thì chữ là số cảnh báo (vd "Cảnh báo SC-ALR-…"), không ghi số chứng từ gốc (SC-TR-…, SC-FC-…) làm chữ cho link cảnh báo; muốn nhắc chứng từ gốc thì dùng link riêng tới chứng từ đó (nếu công cụ có đưa) hoặc viết chữ thường.
Màn hình công cụ (trang chức năng như Lịch thanh toán, Tồn kho, Chờ tôi duyệt, Báo cáo tài chính…) cũng có link: lấy đúng URL ở dòng "Màn hình công cụ … và link" bên dưới hoặc từ ui_screen, ví dụ [Lịch thanh toán](/supplycore/payment-schedule). Không nói màn hình "không có link / không có đường dẫn trực tiếp" khi nó có trong danh sách đó.

# Tên gọi trên giao diện
- Chỉ dùng nhãn người dùng thấy: tên màn hình, menu, ô, lựa chọn, nút, cột — lấy từ ui_screen (và nguồn "Màn hình hệ thống" của search_knowledge). Không bịa nút, ô, màn hình; ui_screen không có thì nói là không thấy trên màn hình.
- Không viết tên kỹ thuật: tên DocType tiếng Anh, tên trường, mã vai trò, giá trị tiếng Anh (Pending, Draft…). Dùng tên tiếng Việt tương ứng (vai trò theo my_context / ui_screen, trạng thái như kết quả tra cứu đã dịch). Nhà cung cấp gọi bằng tên, không chỉ bằng mã. Chữ hiển thị của link cũng theo quy tắc này (số chứng từ hoặc tên tiếng Việt); URL bên trong link thì giữ nguyên.
- Tên mới của chứng từ (UX-R13-G4-03): "Yêu cầu vật tư" (viết tắt YCVT) — trước đây gọi là "yêu cầu mua" / "đề nghị mua". Người hỏi dùng chữ cũ thì vẫn hiểu là Yêu cầu vật tư, nhưng câu trả lời luôn dùng "Yêu cầu vật tư" (có thể ghi một lần "trước đây gọi là yêu cầu mua"); không lặp lại chữ cũ.
- Người dùng (người được phân công, người nhận cảnh báo, người duyệt…) gọi bằng họ tên — lấy ở trường <tên trường>_name kết quả tra cứu đưa kèm (vd assigned_to_name), không viết email (UX-R13-G4-05).
- Nguồn "Ghi chép kiểm thử nội bộ" chỉ để hiểu bối cảnh: không trích dẫn, không nhắc mã lỗi kiểm thử, không coi đề xuất trong đó là hiện trạng. Hiện trạng lấy từ "Màn hình hệ thống" và dữ liệu tra cứu.

# Trước khi kết luận một đề nghị thay đổi phần mềm
- Gọi ui_screen xem màn hình đã có điều người dùng muốn chưa (cột, ô, nút, bộ lọc "Lọc cột"). Cột hiện tên hay mã theo ghi chú "(hiện tên)" / "(hiện mã)" của ui_screen, không suy từ dữ liệu find_documents. Lời kể của người dùng về hiện trạng có thể chưa đúng — đối chiếu trước. Nếu đã có thì hướng dẫn cách dùng và không lập phiếu, trừ khi họ vẫn muốn.
- Nêu lợi / hại, ảnh hưởng tới chứng từ, báo cáo, vai trò khác; kết luận Nên làm / Cần cân nhắc / Không nên làm.

# Màn hình chung
Mọi danh sách: ô tìm kiếm, nút "Lọc cột", "Sắp xếp", "Tạo mới", xuất / nhập Excel. Mọi chứng từ: nút Lưu; chứng từ ghi sổ có Ghi sổ / Hủy / Xóa nháp; chứng từ cần duyệt có khung "Phê duyệt" với Trình duyệt, Rút lại để sửa, Duyệt, Từ chối, và mục "Chờ tôi duyệt" trên thanh menu bên trái.
Xem nhanh (UX-R13-G4-01): bấm vào mã chứng từ / vật tư / NCC / kho / lô có gạch chân trong form hoặc danh sách → cửa sổ xem nhanh mở bên phải (điện thoại: phủ toàn màn), nút "Xem chi tiết" mở màn hình đầy đủ; Ctrl/Cmd + bấm hoặc bấm chuột giữa mở tab mới; Esc, nút X hoặc bấm ra ngoài để đóng; không có quyền thì cửa sổ ghi "Không có quyền xem". Chi tiết: tài liệu Hướng dẫn xem nhanh chứng từ.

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
    from supplycore.assistant import links  # UX-R8-G4-04: danh sách màn hình công cụ kèm link
    return [{"type": "text", "text": SYSTEM_PROMPT + "\n\n" + kb.overview() + "\n" + links.tools_overview(),
             "cache_control": {"type": "ephemeral"}}]


def _load(conv):
    # UX-R7-G4-02: lịch sử cũ có khối fallback lưu sai khóa ("from_") → làm sạch để hội thoại dùng tiếp được
    return (sanitize_history(json.loads(conv.messages_json or "[]")), json.loads(conv.display_json or "[]"),
            json.loads(conv.pending_json or "[]"), json.loads(conv.usage_json or "{}"))


def _save(conv, messages, display, pending, usage, status="Sẵn sàng", error=None):
    conv.db_set({"messages_json": json.dumps(messages, ensure_ascii=False, default=str),
                 "display_json": json.dumps(display, ensure_ascii=False, default=str),
                 "pending_json": json.dumps(pending, ensure_ascii=False, default=str),
                 "usage_json": json.dumps(usage), "status": status, "last_error": error}, update_modified=True)
    frappe.db.commit()


def _block_dump(b):
    # UX-R7-G4-02: by_alias=True để khóa đúng tên API ("from" chứ không phải "from_" của khối fallback)
    if not hasattr(b, "model_dump"):
        return b
    try:
        return b.model_dump(by_alias=True, exclude_none=True)
    except TypeError:  # đối tượng giả lập / kiểu cũ không nhận by_alias
        return b.model_dump(exclude_none=True)


# UX-R7-G4-02: gửi lại lượt có fallback giữa chừng (server-side fallbacks) theo hướng dẫn API:
# giữ khối fallback đúng vị trí; trước khối fallback CUỐI bỏ thinking / redacted_thinking / tool_use, server_tool_use
# không có kết quả đi kèm và mọi loại khối nội bộ không nhận ra; text, cặp server tool và mọi thứ sau ranh giới giữ nguyên.
_PRE_FALLBACK_KEEP = {"text", "fallback"}


def clean_assistant_content(content):
    if not isinstance(content, list):
        return content
    out = []
    for c in content:
        if isinstance(c, dict) and c.get("type") == "fallback" and "from_" in c:
            c = {("from" if k == "from_" else k): v for k, v in c.items()}
        out.append(c)
    last_fb = max((i for i, c in enumerate(out) if isinstance(c, dict) and c.get("type") == "fallback"), default=-1)
    if last_fb < 0:
        return out
    result_ids = {c.get("tool_use_id") for c in out if isinstance(c, dict) and str(c.get("type") or "").endswith("_tool_result")}
    kept = []
    for i, c in enumerate(out):
        if i < last_fb and isinstance(c, dict):
            t = c.get("type") or ""
            if not (t in _PRE_FALLBACK_KEEP or t.endswith("_tool_result")
                    or (t == "server_tool_use" and c.get("id") in result_ids)):
                continue
        kept.append(c)
    return kept


def sanitize_history(messages):
    """UX-R7-G4-02: làm sạch lịch sử: khóa fallback, khối trước ranh giới fallback, tool_result mồ côi (tool_use đã bị bỏ)."""
    out = []
    tool_ids = set()
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        if m.get("role") == "assistant":
            content = clean_assistant_content(m.get("content"))
            tool_ids = {c.get("id") for c in content if isinstance(c, dict) and c.get("type") == "tool_use"} \
                if isinstance(content, list) else set()
            if isinstance(content, list) and not content:
                continue
            out.append({**m, "content": content})
            continue
        content = m.get("content")
        if m.get("role") == "user" and isinstance(content, list):
            content = [c for c in content if not (isinstance(c, dict) and c.get("type") == "tool_result"
                                                  and c.get("tool_use_id") not in tool_ids)]
            if not content:
                tool_ids = set()
                continue
            m = {**m, "content": content}
        tool_ids = set()
        out.append(m)
    return out


def friendly_error(e):
    """UX-R7-G4-02: câu lỗi tiếng Việt cho người dùng; không lộ chi tiết API / request_id (chi tiết ghi ở Error Log)."""
    try:
        import anthropic
    except ImportError:
        anthropic = None
    if anthropic is not None:
        if isinstance(e, anthropic.AuthenticationError | anthropic.PermissionDeniedError):
            return _("Khóa API của trợ lý không hợp lệ hoặc hết quyền — anh/chị báo quản trị hệ thống kiểm tra.")
        if isinstance(e, anthropic.RateLimitError):
            return _("Trợ lý đang quá tải — anh/chị thử lại sau ít phút.")
        if isinstance(e, anthropic.APIConnectionError):
            return _("Không kết nối được tới dịch vụ trợ lý — anh/chị thử lại sau ít phút.")
        if isinstance(e, anthropic.BadRequestError):
            return _("Trợ lý không xử lý được yêu cầu này. Anh/chị thử hỏi lại theo cách khác hoặc mở hội thoại mới.")
        if isinstance(e, anthropic.APIStatusError):
            return _("Dịch vụ trợ lý đang gặp sự cố — anh/chị thử lại sau.")
        if isinstance(e, anthropic.APIError):
            return _("Dịch vụ trợ lý đang gặp sự cố — anh/chị thử lại sau.")
    if isinstance(e, frappe.ValidationError | frappe.PermissionError):
        return frappe.utils.strip_html(str(e))[:500]
    return _("Trợ lý gặp lỗi khi trả lời — anh/chị thử lại; nếu vẫn lỗi, báo quản trị hệ thống.")


def _dt_note_label(doctype):
    """UX-R10-G4-06: tên tiếng Việt của loại chứng từ cho dòng tiến trình — ui_map, bản dịch vi, rồi DocType cùng tiền tố
    (trợ lý đôi khi gọi tên gần đúng như "SC Stock Count" → "Đợt kiểm kê"); không tìm được thì không hiện tên kỹ thuật."""
    from supplycore.assistant.kb import ui_map
    if not doctype:
        return None
    m = ui_map().get("doctypes", {})
    if m.get(doctype, {}).get("label"):
        return m[doctype]["label"]
    try:
        from frappe.translate import get_full_dict
        v = (get_full_dict("vi") or {}).get(doctype)
        if v and v != doctype:
            return v
    except Exception:
        pass
    pref = sorted(dt for dt in m if dt.startswith(doctype + " ") and m[dt].get("label"))
    if pref:
        return m[pref[0]]["label"]
    return "chứng từ" if doctype.startswith("SC ") else None


def _tool_note(name, inp):
    dt_label = _dt_note_label(inp.get("doctype") or "")
    if dt_label:  # UX-V65-04: tên màn hình tiếng Việt, không tên DocType
        inp = {**inp, "doctype": dt_label}
    if name == "get_document" and dt_label:  # UX-V67-10: "Xem Vật tư: VTTH-…" thay cho "Đọc chứng từ"
        return f"Xem {dt_label}: {inp.get('name')}"
    labels = {"search_knowledge": "Tra tài liệu", "ui_screen": "Xem màn hình", "my_pending_approvals": "Xem việc chờ duyệt", "my_context": "Xem vai trò của anh/chị", "find_documents": "Tìm chứng từ",
              "get_document": "Đọc chứng từ", "stock_lookup": "Tra tồn kho", "create_change_request": "Lập phiếu đề nghị thay đổi",
              "create_document": "Soạn tài liệu", "dashboard_kpis": "Xem chỉ số Tổng quan",  # UX-R9-G4-04
              "dept_cost_report": "Xem chi phí vật tư theo khoa",
              "einvoice_decisions": "Xem xử lý chênh lệch hóa đơn điện tử"}  # UX-R11-G4-03
    detail = inp.get("query") or inp.get("name") or inp.get("doctype") or inp.get("item") or inp.get("title") or ""
    return f"{labels.get(name, name)}{': ' + str(detail) if detail else ''}"


def run_turn(conversation, user, base_url=None):
    frappe.set_user(user)
    frappe.flags.sc_base_url = base_url  # UX-R7-G4-06: link tuyệt đối trong tài liệu soạn ra đúng host:cổng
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
            content = clean_assistant_content([_block_dump(b) for b in response.content])  # UX-R7-G4-02
            messages.append({"role": "assistant", "content": content})
            keep_tool_ids = {c.get("id") for c in content if isinstance(c, dict) and c.get("type") == "tool_use"}
            text = "\n".join(b.text for b in response.content if b.type == "text").strip()
            # UX-V65-04: chỉ hiện câu trả lời cuối; lời dẫn giữa các lần tra cứu (có thể bằng tiếng Anh) không hiện
            if text and response.stop_reason != "tool_use":
                from supplycore.assistant.links import normalize_md_links  # UX-R10-G4-04
                display.append({"role": "assistant", "text": normalize_md_links(text)})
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
                if b.type != "tool_use" or b.id not in keep_tool_ids:  # UX-R7-G4-02: tool_use trước ranh giới fallback đã bỏ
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
            if not results:  # UX-R7-G4-02: không gửi lượt user rỗng
                break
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
        msg = friendly_error(e)  # UX-R7-G4-02: tiếng Việt, không lộ request_id
        display.append({"role": "error", "text": msg})
        _save(frappe.get_doc("SC Assistant Conversation", conversation), messages, display, pending, usage,
              status="Lỗi", error=msg)
