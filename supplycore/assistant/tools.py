"""Công cụ của trợ lý AI. Mọi công cụ chạy dưới quyền của chính người dùng đang hỏi (không ignore_permissions).

Công cụ đọc chạy ngay; công cụ ghi (propose_action) chỉ tạo đề xuất chờ người dùng bấm Đồng ý trên giao diện.
"""

import json
import os

import frappe
from frappe import _
from frappe.utils import flt

from supplycore.assistant import kb, links

MAX_RESULT_CHARS = 12000
MAX_DOC_CHARS = 60000  # UX-R6-AL: giới hạn nội dung tài liệu trợ lý tạo

TOOLS = [
    {
        "name": "search_knowledge",
        "description": "Tìm trong kho tri thức SupplyCore (hướng dẫn sử dụng, tài liệu BA / yêu cầu, kịch bản và kết quả kiểm thử, "
                       "mô tả tự sinh từng chứng từ: trường, trạng thái, nút thao tác, quyền theo vai). Dùng trước khi trả lời "
                       "câu hỏi 'làm thế nào', 'ai được làm', 'màn hình nào'. Truy vấn nên là vài từ khóa tiếng Việt.",
        "input_schema": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Từ khóa cần tìm, ví dụ 'kiểm nhập hội đồng ký biên bản'"},
            "limit": {"type": "integer", "description": "Số đoạn trả về (1-12)"}},
            "required": ["query"], "additionalProperties": False},
        "strict": True,
    },
    {
        "name": "ui_screen",
        "description": "Xem đúng một màn hình như người dùng thấy: tên màn hình, menu, cột danh sách, các ô nhập (nhãn tiếng Việt, lựa chọn, ô bắt buộc), "
                       "bảng dòng, nút thao tác và quyền theo vai. BẮT BUỘC gọi trước khi hướng dẫn thao tác trên một màn hình hoặc "
                       "trước khi kết luận màn hình đang thiếu gì. Nhận tên tiếng Việt (vd 'Yêu cầu chuyển kho') hoặc tên DocType; "
                       "cũng nhận tên màn hình công cụ (vd 'Lịch thanh toán', 'Tồn kho', 'Chờ tôi duyệt') và trả link màn hình đó.",
        "input_schema": {"type": "object", "properties": {
            "screen": {"type": "string", "description": "Tên màn hình, ví dụ 'Phiếu nhập kho', 'Yêu cầu chuyển kho'"}},
            "required": ["screen"], "additionalProperties": False},
        "strict": True,
    },
    {
        "name": "my_pending_approvals",
        "description": "Danh sách việc đang chờ chính người dùng duyệt — đúng như trang \"Chờ tôi duyệt\" (mục riêng trên thanh bên). "
                       "Dùng khi được hỏi có gì chờ duyệt / phải duyệt gì.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
        "strict": True,
    },
    {
        "name": "my_context",
        "description": "Thông tin người đang hỏi: tài khoản, họ tên, vai trò, phạm vi kho / khoa được giao.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
        "strict": True,
    },
    {
        "name": "find_documents",
        "description": "Liệt kê chứng từ / danh mục người dùng được xem (theo quyền của họ). filters là đối tượng {trường: giá trị} "
                       "hoặc {trường: [toán tử, giá trị]} với toán tử =, !=, >, <, >=, <=, like, in. docstatus: 0 nháp, 1 đã ghi sổ, 2 đã hủy.",
        "input_schema": {"type": "object", "properties": {
            "doctype": {"type": "string", "description": "Tên DocType, ví dụ 'SC Purchase Receipt'"},
            "filters": {"type": "object", "description": "Điều kiện lọc"},
            "fields": {"type": "array", "items": {"type": "string"}, "description": "Các trường cần lấy (mặc định name + vài trường chính)"},
            "order_by": {"type": "string", "description": "Ví dụ 'modified desc'"},
            "limit": {"type": "integer", "description": "Tối đa 50"}},
            "required": ["doctype"], "additionalProperties": False},
    },
    {
        "name": "get_document",
        "description": "Đọc đầy đủ một chứng từ / bản ghi (kèm bảng dòng) nếu người dùng có quyền xem.",
        "input_schema": {"type": "object", "properties": {
            "doctype": {"type": "string"}, "name": {"type": "string"}},
            "required": ["doctype", "name"], "additionalProperties": False},
        "strict": True,
    },
    {
        "name": "stock_lookup",
        "description": "Tra tồn kho theo vật tư / kho / lô (số lượng, giá trị, hạn dùng, trạng thái lô, khả dụng).",
        "input_schema": {"type": "object", "properties": {
            "item": {"type": "string", "description": "Mã vật tư"},
            "warehouse": {"type": "string"}, "batch": {"type": "string"}},
            "additionalProperties": False},
    },
    {
        "name": "dashboard_kpis",
        "description": "Chỉ số Tổng quan đúng như thẻ trên màn hình Tổng quan của người hỏi (theo quyền / phạm vi kho): tổng giá trị tồn kho, "
                       "chi phí mua trong kỳ, công nợ NCC (bằng số dư TK 331, đã trừ giấy báo nợ / có), đơn mua chờ giao, lô sắp hết hạn, "
                       "vật tư dưới tồn an toàn, hợp đồng sắp hết hạn, đơn quá hạn giao. Dùng khi hỏi tổng giá trị tồn, công nợ, chi phí tổng.",
        "input_schema": {"type": "object", "properties": {
            "period": {"type": "string", "enum": ["today", "this_week", "this_month", "this_quarter", "this_year"],
                       "description": "Kỳ tính chi phí mua (mặc định this_month)"}},
            "required": ["period"], "additionalProperties": False},
        "strict": True,
    },
    {
        "name": "dept_cost_report",
        "description": "Báo cáo chi phí vật tư theo khoa (màn hình \"Chi phí vật tư theo khoa\"): r05 = chi phí khoa × tháng × nhóm, so ngân sách "
                       "và cùng kỳ; r06 = top 20 vật tư chi phí cao của một khoa (bắt buộc department); r07 = chi phí so doanh thu BHYT. "
                       "Chạy đúng hàm báo cáo, theo quyền người hỏi. Tháng dạng YYYY-MM.",
        "input_schema": {"type": "object", "properties": {
            "report": {"type": "string", "enum": ["r05", "r06", "r07"]},
            "from_month": {"type": "string", "description": "YYYY-MM, ví dụ 2026-01"},
            "to_month": {"type": "string", "description": "YYYY-MM (mặc định bằng from_month)"},
            "department": {"type": "string", "description": "Tên khoa (bắt buộc với r06)"}},
            "required": ["report", "from_month"], "additionalProperties": False},
    },
    {
        # UX-R11-G4-03: HĐĐT chênh lệch đã xử lý — đủ bản ghi, người xử lý, THỜI ĐIỂM xử lý và mốc áp quy tắc "chỉ KTT ghi nhận"
        "name": "einvoice_decisions",
        "description": "Hóa đơn điện tử (HĐĐT) chênh lệch đã được xử lý: \"Ghi nhận có duyệt KTT\" hoặc \"Yêu cầu NCC điều chỉnh\". "
                       "Trả TOÀN BỘ bản ghi trong khoảng (tổng số, không chỉ vài dòng), người xử lý (họ tên, vai), thời điểm xử lý "
                       "(không phải ngày hóa đơn), hóa đơn mua sinh ra, và mốc bắt đầu áp quy tắc \"chỉ Kế toán trưởng được Ghi nhận có duyệt KTT\". "
                       "BẮT BUỘC dùng công cụ này (không dùng find_documents) khi hỏi ai ghi nhận / xử lý chênh lệch HĐĐT, có vi phạm "
                       "quy tắc ghi nhận không. So thời điểm xử lý với mốc quy tắc: ghi nhận TRƯỚC mốc do Kế toán là hợp lệ theo quy tắc cũ, "
                       "không kết luận vi phạm.",
        "input_schema": {"type": "object", "properties": {
            "from_date": {"type": "string", "description": "Từ ngày xử lý YYYY-MM-DD (mặc định 30 ngày trước)"},
            "to_date": {"type": "string", "description": "Đến ngày xử lý YYYY-MM-DD (mặc định hôm nay)"},
            "decision": {"type": "string", "enum": ["Ghi nhận có duyệt KTT", "Yêu cầu NCC điều chỉnh", "all"],
                         "description": "Lọc cách xử lý (mặc định all)"}},
            "additionalProperties": False},
    },
    {
        "name": "propose_action",
        "description": "ĐỀ XUẤT một thao tác ghi dữ liệu để người dùng bấm Đồng ý / Từ chối trên giao diện — KHÔNG tự thực hiện. "
                       "Chỉ dùng khi người dùng muốn bot làm thay. Trước đó phải tra cứu đủ để biết thao tác hợp lệ. "
                       "action: create (lập mới, values là các trường, bảng dòng là mảng), update (sửa nháp), submit (ghi sổ), "
                       "cancel (hủy chứng từ đã ghi sổ), run_method (bấm một nút thao tác của chứng từ: method + args). "
                       "Phải nêu lý do, rủi ro và kết luận có nên làm hay không.",
        "input_schema": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["create", "update", "submit", "cancel", "run_method"]},
            "doctype": {"type": "string"},
            "name": {"type": "string", "description": "Bắt buộc với update / submit / cancel / run_method"},
            "values": {"type": "object", "description": "Giá trị trường (create / update)"},
            "method": {"type": "string", "description": "Tên phương thức (run_method)"},
            "args": {"type": "object", "description": "Tham số phương thức (run_method)"},
            "summary": {"type": "string", "description": "Một câu mô tả thao tác bằng tiếng Việt"},
            "reasoning": {"type": "string", "description": "Vì sao nên / không nên làm, dựa trên quy trình và dữ liệu đã tra"},
            "risks": {"type": "string", "description": "Ảnh hưởng tới tồn kho, công nợ, chứng từ khác; có hoàn tác được không"}},
            "required": ["action", "doctype", "summary", "reasoning", "risks"], "additionalProperties": False},
    },
    {
        "name": "create_document",
        "description": "Lưu một tài liệu anh/chị nhờ soạn (hướng dẫn từng bước, biên bản, tờ trình, danh sách kiểm tra…) thành tệp riêng "
                       "của người dùng để tải về, rồi trả link tải. Chỉ tạo tệp, không đổi dữ liệu nghiệp vụ. Nội dung viết Markdown "
                       "(# tiêu đề, danh sách, **đậm**, bảng |), giữ nguyên các link [số chứng từ](/supplycore/...).",
        "input_schema": {"type": "object", "properties": {
            "title": {"type": "string", "description": "Tên tài liệu, ví dụ 'Hướng dẫn lập phiếu nhập kho'"},
            "content": {"type": "string", "description": "Toàn bộ nội dung, Markdown"},
            "format": {"type": "string", "enum": ["docx", "md"], "description": "docx (Word, mặc định) hoặc md"}},
            "required": ["title", "content", "format"], "additionalProperties": False},
        "strict": True,
    },
    {
        "name": "create_change_request",
        "description": "Đưa phiếu ĐỀ NGHỊ THAY ĐỔI PHẦN MỀM (không sửa mã) để người dùng bấm Đồng ý thì mới lập, khi người dùng muốn đổi cách hệ thống hoạt động. "
                       "Trước khi lập phải phân tích: quy trình / tài liệu hiện tại nói gì, hệ thống đang chạy thế nào, lợi / hại, "
                       "rồi kết luận Nên làm / Cần cân nhắc / Không nên làm. Đội phát triển sẽ xem và quyết định. "
                       "Viết toàn bộ nội dung phiếu bằng tiếng Việt, gọi màn hình / ô / nút bằng nhãn giao diện; "
                       "không ghi tên DocType, tên trường, đường dẫn kỹ thuật.",
        "input_schema": {"type": "object", "properties": {
            "title": {"type": "string"}, "area": {"type": "string", "description": "Phân hệ / màn hình"},
            "problem": {"type": "string"}, "proposal": {"type": "string"},
            "analysis": {"type": "string", "description": "Phân tích có dẫn nguồn tài liệu"},
            "recommendation": {"type": "string", "enum": ["Nên làm", "Cần cân nhắc", "Không nên làm"]},
            "impact": {"type": "string"}, "risks": {"type": "string"}},
            "required": ["title", "problem", "proposal", "analysis", "recommendation"], "additionalProperties": False},
        "strict": True,
    },
]


def _app_doctype(doctype):
    """Chỉ cho chứng từ / danh mục của ứng dụng SupplyCore (không đụng DocType hệ thống của Frappe)."""
    if not doctype or not frappe.db.exists("DocType", doctype):
        frappe.throw(_("Không có loại chứng từ {0}").format(doctype))
    module = frappe.db.get_value("DocType", doctype, "module")
    if frappe.db.get_value("Module Def", module, "app_name") != "supplycore":
        frappe.throw(_("Trợ lý chỉ làm việc với chứng từ / danh mục của SupplyCore"))
    return frappe.get_meta(doctype)


def _clip(obj):
    s = json.dumps(obj, ensure_ascii=False, default=str)
    if len(s) > MAX_RESULT_CHARS:
        s = s[:MAX_RESULT_CHARS] + " …(đã cắt bớt — thu hẹp bộ lọc / trường)"
    return s


def _filters(raw):
    out = []
    for k, v in (raw or {}).items():
        if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str):
            out.append([k, v[0], v[1]])
        else:
            out.append([k, "=", v])
    return out


SOURCE_NAMES = {
    "docs/SupplyCore_HuongDanSuDung_v1.0.docx": "Hướng dẫn sử dụng SupplyCore v1.0",
    kb.TEST_DOC: "Ghi chép kiểm thử nội bộ (chỉ để tham khảo, không trích dẫn cho người dùng)",
}


def _source_name(src):
    if src in SOURCE_NAMES:
        return SOURCE_NAMES[src]
    if src == kb.SYS_SOURCE:
        return "Màn hình hệ thống"
    if src == kb.RULES_SOURCE:
        return "Quy tắc chặn của hệ thống"
    return "Tài liệu " + os.path.splitext(os.path.basename(src))[0].replace("_", " ")


def resolve_screen(screen):
    """Tên tiếng Việt hoặc DocType → DocType."""
    m = kb.ui_map().get("doctypes", {})
    if screen in m:
        return screen
    q = kb.norm(screen).strip()
    for dt, e in m.items():
        if kb.norm(e.get("label", "")) == q:
            return dt
    # UX-R6-AL: nhiều nhãn cùng khớp ("phiếu nhập kho" chứa cả "Phiếu nhập" và "Kho") → lấy nhãn dài nhất
    if not q:
        return None
    inside = [(len(kb.norm(e["label"])), dt) for dt, e in m.items() if e.get("label") and kb.norm(e["label"]) in q]
    if inside:
        return max(inside)[1]
    wider = [(len(kb.norm(e["label"])), dt) for dt, e in m.items() if e.get("label") and q in kb.norm(e["label"])]
    return min(wider)[1] if wider else None


def tool_screen_text(e):
    """UX-R8-G4-04: mô tả màn hình công cụ (trang chức năng của giao diện, không phải danh sách chứng từ) kèm link."""
    names = f" (còn gọi: {', '.join(e['aliases'])})" if e["aliases"] else ""
    menu = f" trong menu {e['menu']}" if e.get("menu") else ""
    return (f"Màn hình công cụ \"{e['label']}\"{names}{menu}. Đây là trang chức năng của giao diện SupplyCore, "
            f"không phải danh sách chứng từ. Link màn hình: {links.md(e['label'], e['link'])} "
            "(luôn đưa link này khi nhắc tới màn hình; vai không được dùng màn hình sẽ thấy trang \"Không có quyền\").")


_USER_FIELDS = ("assigned_to", "escalated_to", "sc_recipients", "owner", "approved_by", "resolved_by", "requested_by",
                "triggered_by", "in_charge", "head_user")  # UX-R13-G4-05


def _vi_values(d):
    """Giá trị tiếng Anh (trạng thái, vai trò) → nhãn tiếng Việt như trên giao diện; thêm tên NCC cạnh mã."""
    st = kb.ui_map().get("status_labels", {})
    if isinstance(d, list):
        return [_vi_values(x) for x in d]
    if not isinstance(d, dict):
        return d
    out = {}
    for k, v in d.items():
        if isinstance(v, (list, dict)):
            v = _vi_values(v)
        elif isinstance(v, str) and k in ("status", "qc_status", "overall_status", "sc_batch_status", "entry_type", "request_type",
                                          "approval_status", "docstatus_label") and v in st:
            v = st[v]
        elif isinstance(v, str) and k in ("role", "approver_role"):
            v = kb.role_label(v)
        out[k] = v
        # UX-R13-G4-05: người dùng (người được phân công, người nhận…) → họ tên kèm email, để trợ lý gọi bằng họ tên
        if k in _USER_FIELDS and isinstance(v, str) and "@" in v:
            out[k + "_name"] = ", ".join(frappe.utils.get_fullname(e.strip()) for e in v.split(",") if e.strip())
        if k == "supplier" and isinstance(v, str) and v and "supplier_name" not in d:
            out["supplier_name"] = frappe.get_cached_value("SC Supplier", v, "supplier_name")
    return out


def my_rights(dt):
    """UX-V65-02: quyền THẬT của người đang hỏi trên màn hình (không suy từ bảng quyền theo vai)."""
    if not frappe.db.exists("DocType", dt):
        return ""
    meta = frappe.get_meta(dt)
    rights = [lab for pt, lab in (("read", "xem"), ("create", "lập mới"), ("write", "sửa"), ("submit", "ghi sổ"),
                                  ("cancel", "hủy"), ("delete", "xóa")) if frappe.has_permission(dt, pt)
              and (pt not in ("submit", "cancel") or meta.is_submittable)]
    return "Quyền của người đang hỏi trên màn hình này: " + (", ".join(rights) if rights else "không có quyền") + \
        ". (Đây là quyền thật của tài khoản; dùng thông tin này khi nói người dùng có làm được không.)"


def run_read_tool(name, inp, conversation=None):
    if name == "search_knowledge":
        hits = kb.search(inp.get("query") or "", inp.get("limit") or 6)
        if not hits:
            return "Không tìm thấy đoạn nào khớp. Thử từ khóa khác (không cần dấu)."
        out = []
        for h in hits:  # UX-R6-AL: mỗi đoạn kèm link mở tài liệu / màn hình nguồn
            link = links.kb_doc_link(h["source"], h["heading"])
            if h["source"] == kb.SYS_SOURCE and h["heading"] == "Menu chính":  # UX-R8-G4-04: link các màn hình công cụ
                h = {**h, "text": h["text"] + "\nLink màn hình công cụ: " + "; ".join(
                    links.md(e["label"], e["link"]) for e in links.tool_screens())}
            out.append(f"[Nguồn: {_source_name(h['source'])}{' › ' + h['heading'] if h['heading'] else ''}]"
                       + (f"\nlink: {link}" if link else "") + f"\n{h['text']}")
        return "\n\n---\n\n".join(out)
    if name == "ui_screen":
        screen = inp.get("screen") or ""
        dt = resolve_screen(screen)
        # UX-R8-G4-04: màn hình công cụ (Lịch thanh toán, Tồn kho…) — tên khớp đúng màn hình công cụ mà không khớp đúng
        # nhãn chứng từ, hoặc không thấy chứng từ nào → trả mô tả + link trang công cụ
        tool = links.find_tool_screen(screen, exact_only=True)
        dt_exact = dt and (dt == screen or kb.norm(kb.ui_map().get("doctypes", {}).get(dt, {}).get("label", "")) == kb.norm(screen).strip())
        if not dt or (tool and not dt_exact):
            tool = tool or links.find_tool_screen(screen)
            if tool:
                return tool_screen_text(tool)
        if not dt:
            names = ", ".join(sorted(e["label"] for e in kb.ui_map().get("doctypes", {}).values()))
            tools_ = ", ".join(e["label"] for e in links.tool_screens())
            return (f"Không có màn hình tên \"{screen}\". Các màn hình chứng từ / danh mục: {names}. "
                    f"Các màn hình công cụ: {tools_}")
        label = kb.ui_map().get("doctypes", {}).get(dt, {}).get("label") or dt
        extra = [f"Link màn hình danh sách: {links.md(label, links.list_link(dt))}"]  # UX-R6-AL
        if links.new_link(dt) and frappe.has_permission(dt, "create"):
            extra.append(f"Link tạo mới: {links.md('Tạo ' + label, links.new_link(dt))}")
        menu = kb.menu_of(label)
        rel = [e for e in links.tool_screens() if menu and e["menu"] == menu]
        if rel:  # UX-R8-G4-04: màn hình công cụ cùng menu, kèm link
            extra.append("Màn hình công cụ cùng menu: " + "; ".join(links.md(e["label"], e["link"]) for e in rel))
        return kb.screen_text(dt) + "\n" + "\n".join(extra) + "\n" + my_rights(dt)
    if name == "my_pending_approvals":
        from supplycore.api.approval import my_pending
        rows = my_pending().get("rows") or []
        if not rows:
            return "Trang \"Chờ tôi duyệt\" hiện không có chứng từ nào chờ người dùng này duyệt."
        keep = ("doctype", "name", "party", "amount", "step_no", "steps_total", "role", "overdue", "warehouse", "owner_name", "due_at")
        out = []
        for r in rows[:40]:
            d = {k: r.get(k) for k in keep if r.get(k) not in (None, "")}
            d["screen"] = kb.ui_map().get("doctypes", {}).get(r.get("doctype"), {}).get("label") or r.get("label") or r.get("doctype")
            d["link"] = links.doc_link(r.get("doctype"), r.get("name"))  # UX-R6-AL
            d.pop("doctype", None)
            if d.get("role"):
                d["role"] = kb.role_label(d["role"])
            out.append(d)
        return _clip({"count": len(rows), "rows": out, "note": "Mở trang Chờ tôi duyệt để duyệt.",
                      "approvals_page": links.SPA + "/approvals"})
    if name == "my_context":
        from supplycore.utils.scope import allowed_warehouses
        u = frappe.session.user
        whs = allowed_warehouses()
        return _clip({"user": u, "full_name": frappe.utils.get_fullname(u),
                      "roles": [kb.role_label(r) for r in frappe.get_roles(u) if r not in ("All", "Guest", "Desk User")],
                      "warehouses": "toàn bộ" if whs is None else whs})
    if name == "find_documents":
        meta = _app_doctype(inp["doctype"])
        fields = inp.get("fields") or ["name"] + [f for f in ("title", "status", "posting_date", "transaction_date", "supplier",
                                                               "item", "warehouse", "docstatus", "modified") if meta.has_field(f) or f in ("docstatus", "modified")]
        fields = [f for f in fields if f in ("name", "docstatus", "modified", "owner", "creation") or meta.has_field(f)]
        if "name" not in fields:
            fields = ["name"] + fields
        lim = min(int(inp.get("limit") or 20), 50)
        rows = frappe.get_list(inp["doctype"], filters=_filters(inp.get("filters")), fields=fields,
                               order_by=inp.get("order_by") or "modified desc", limit_page_length=lim)
        for r in rows:  # UX-R6-AL
            r["link"] = links.doc_link(inp["doctype"], r.get("name"))
        out = {"count": len(rows), "rows": _vi_values(rows), "list_link": links.list_link(inp["doctype"])}
        if len(rows) >= lim:  # UX-R11-G4-03: báo rõ danh sách bị cắt theo giới hạn — không kết luận trên phần đã lấy
            total = len(frappe.get_list(inp["doctype"], filters=_filters(inp.get("filters")), pluck="name", limit_page_length=1001))
            out["total_matching"] = ">1000" if total > 1000 else total
            out["note"] = (f"Chỉ lấy {len(rows)} / {out['total_matching']} bản ghi khớp. Nói rõ điều này với người dùng hoặc thu hẹp "
                           "bộ lọc; không kết luận cho toàn bộ dựa trên phần đã lấy.")
        if inp["doctype"] == "SC E-Invoice Inbox":
            out["hint"] = ("Câu hỏi về ai ghi nhận / xử lý chênh lệch HĐĐT: dùng công cụ einvoice_decisions (có thời điểm xử lý và "
                           "mốc áp quy tắc chỉ Kế toán trưởng ghi nhận).")
        return _clip(out)
    if name == "einvoice_decisions":
        return _clip(einvoice_decisions(inp))
    if name == "get_document":
        _app_doctype(inp["doctype"])
        doc = frappe.get_doc(inp["doctype"], inp["name"])
        doc.check_permission("read")
        d = doc.as_dict(no_default_fields=True)
        for k in list(d):
            if k.startswith("_") or k in ("confirm_token", "sc_ack_token"):
                d.pop(k, None)
        d["docstatus"] = {0: "Nháp", 1: "Đã ghi sổ", 2: "Đã hủy"}.get(doc.docstatus)
        d = {"link": links.doc_link(doc.doctype, doc.name), **d}  # UX-R6-AL: link đặt đầu để không bị cắt
        return _clip(_vi_values(d))
    if name == "stock_lookup":
        from supplycore.api.frontend import stock_balance
        rows = stock_balance(item=inp.get("item"), warehouse=inp.get("warehouse"), batch=inp.get("batch"))
        keep = ("item", "item_name", "warehouse", "batch", "qty", "value", "expiry_date", "sc_batch_status", "available", "bins")
        out = []
        for r in rows[:60]:
            d = {k: r.get(k) for k in keep}
            d["item_link"] = links.doc_link("SC Item", r.get("item"))  # UX-R6-AL
            if r.get("batch"):
                d["batch_link"] = links.doc_link("SC Batch", r.get("batch"))
            out.append(d)
        return _clip(_vi_values(out))
    if name == "dashboard_kpis":  # UX-R9-G4-04: cùng hàm với thẻ Tổng quan, lọc theo vai như get_executive_dashboard
        from supplycore.api.kpi import _executive_dashboard, allowed_widgets
        period = inp.get("period") or "this_month"
        full = _executive_dashboard(period)
        allowed = allowed_widgets(strict=True)
        labels = {"stock_value": "Tổng giá trị tồn kho (₫)", "monthly_cost": "Chi phí mua trong kỳ (₫)",
                  "ap_outstanding": "Công nợ NCC (₫, = số dư TK 331)", "pending_pos": "Đơn mua chờ giao",
                  "expiring_soon": "Lô hết hạn trong 30 ngày", "low_stock_items": "Vật tư dưới tồn an toàn",
                  "contract_expiring_30d": "Hợp đồng hết hạn trong 30 ngày", "po_overdue_count": "Đơn mua quá hạn giao"}
        kpis = {labels.get(k, k): v for k, v in (full.get("kpis") or {}).items() if allowed is None or k in allowed}
        hidden = [labels[k] for k in labels if allowed is not None and k not in allowed]
        dd = {labels[k]: v for k, v in (full.get("drill_down") or {}).items() if k in labels and (allowed is None or k in allowed)}
        return _clip({"period": full.get("period"), "kpis": kpis, "drill_down_links": dd,
                      "screen": links.md("Tổng quan", links.tool_link("/dashboard")),
                      "not_allowed": hidden, "note": "Số liệu đúng như thẻ Tổng quan của người hỏi; chỉ số trong not_allowed "
                                                     "vai này không được xem — không suy đoán."})
    if name == "dept_cost_report":  # UX-R9-G4-04: chính hàm báo cáo R-05..R-07 (tự kiểm quyền / khoa được xem)
        from supplycore.utils import dept_cost
        rep, f, t, d = inp.get("report"), inp.get("from_month"), inp.get("to_month") or None, inp.get("department") or None
        scr = links.md("Chi phí vật tư theo khoa", links.tool_link("/dept-cost"))
        if rep == "r05":
            res = dept_cost.r05(f, t, d)
            by_dept = {}
            for r in res["rows"]:
                by_dept[r["department"]] = by_dept.get(r["department"], 0) + flt(r["value"])
            return _clip({"screen": scr, "total": res["total"], "by_department_desc": sorted(by_dept.items(), key=lambda x: -x[1]),
                          "rows": [{k: r.get(k) for k in ("department", "month", "value", "budget", "pct_budget", "last_year", "pct_yoy")}
                                   for r in res["rows"]][:120],
                          "note": "budget rỗng = khoa chưa đặt ngân sách (không kết luận vượt ngân sách)."})
        if rep == "r06":
            if not d:
                return "R-06 cần tên khoa (department)."
            return _clip({"screen": scr, "department": d, "rows": [{k: r.get(k) for k in ("item", "item_name", "qty", "uom", "value", "share")}
                                                                   for r in dept_cost.r06(d, f, t)]})
        if rep == "r07":
            return _clip({"screen": scr, **dept_cost.r07(f, t, d)})
        return "report phải là r05, r06 hoặc r07."
    if name == "create_document":
        return create_document(inp, conversation)["message"]
    if name == "create_change_request":
        cr = frappe.get_doc({"doctype": "SC Change Request", "requested_by": frappe.session.user, "conversation": conversation,
                             **{k: inp.get(k) for k in ("title", "area", "problem", "proposal", "analysis", "recommendation",
                                                        "impact", "risks")}})
        cr.insert(ignore_permissions=True)  # phiếu đề nghị chỉ là đề xuất, ai cũng lập được; không đổi dữ liệu nghiệp vụ
        return (f"Đã lập phiếu đề nghị thay đổi {links.md(cr.name, links.doc_link(cr.doctype, cr.name))} (kết luận: {cr.recommendation}). "
                "Đội phát triển sẽ xem xét; chưa có gì trong hệ thống bị thay đổi.")
    raise ValueError(f"Công cụ không tồn tại: {name}")


def _decided_at(r):
    """UX-R11-G4-03: thời điểm xử lý chênh lệch HĐĐT — lúc KTT ghi nhận (hóa đơn mua), lúc sinh hóa đơn mua, lần sửa ô người xử lý
    (lịch sử sửa), cuối cùng là lần sửa HĐĐT."""
    if r.get("purchase_invoice"):
        v = frappe.db.get_value("SC Purchase Invoice", r.purchase_invoice, ["sc_einvoice_ack_on", "creation"], as_dict=True)
        if v and (v.sc_einvoice_ack_on or v.creation):
            return frappe.utils.get_datetime(v.sc_einvoice_ack_on or v.creation)
    for ver in frappe.get_all("Version", filters={"ref_doctype": "SC E-Invoice Inbox", "docname": r.name,
                                                  "data": ["like", "%decided_by%"]}, fields=["creation"], order_by="creation desc", limit=1):
        return frappe.utils.get_datetime(ver.creation)
    return frappe.utils.get_datetime(r.modified)


def einvoice_decisions(inp):
    """UX-R11-G4-03: HĐĐT chênh lệch đã xử lý (theo quyền người hỏi), đủ bản ghi, có thời điểm xử lý và mốc quy tắc Q11."""
    from frappe.utils import add_days, getdate, nowdate
    from supplycore.utils.einvoice import ktt_only_ack_since
    d_from = getdate(inp.get("from_date") or add_days(nowdate(), -30))
    d_to = getdate(inp.get("to_date") or nowdate())
    dec = inp.get("decision") or "all"
    filters = {"decision": dec} if dec != "all" else {"decision": ["in", ["Ghi nhận có duyệt KTT", "Yêu cầu NCC điều chỉnh"]]}
    rows = frappe.get_list("SC E-Invoice Inbox", filters=filters, limit_page_length=2000, order_by="modified desc",
                           fields=["name", "invoice_template", "invoice_series", "invoice_no", "invoice_date", "seller_name", "status",
                                   "decision", "decided_by", "decision_note", "purchase_invoice", "modified"])
    since = ktt_only_ack_since()
    st = kb.ui_map().get("status_labels", {})
    out, by_person, before_rule = [], {}, 0
    for r in rows:
        at = _decided_at(r)
        if not (d_from <= at.date() <= d_to):
            continue
        roles = set(frappe.get_roles(r.decided_by)) if r.decided_by else set()
        role = ("Kế toán trưởng" if "SupplyCore Chief Accountant" in roles else "Kế toán" if "SupplyCore Accountant" in roles
                else ", ".join(kb.role_label(x) for x in sorted(roles & {"SupplyCore Manager", "System Manager"})) or "")
        who = frappe.utils.get_fullname(r.decided_by) if r.decided_by else ""
        pre = at < since
        before_rule += 1 if pre and r.decision == "Ghi nhận có duyệt KTT" else 0
        key = f"{who} ({role})" if role else who
        by_person.setdefault(key, {"Ghi nhận có duyệt KTT": 0, "Yêu cầu NCC điều chỉnh": 0})[r.decision] += 1
        out.append({"_at": at, "hddt": r.name, "link": links.doc_link("SC E-Invoice Inbox", r.name),
                    "so_hoa_don": f"{r.invoice_template or ''}{r.invoice_series or ''} số {r.invoice_no or ''}".strip(),
                    "nguoi_ban": r.seller_name, "ngay_hoa_don": r.invoice_date.strftime("%d/%m/%Y") if r.invoice_date else None,
                    "trang_thai": st.get(r.status, r.status), "cach_xu_ly": r.decision, "nguoi_xu_ly": who, "vai_nguoi_xu_ly": role,
                    "thoi_diem_xu_ly": at.strftime("%d/%m/%Y %H:%M"),
                    "truoc_khi_ap_quy_tac_chi_KTT": pre if r.decision == "Ghi nhận có duyệt KTT" else None,
                    "hoa_don_mua": r.purchase_invoice,
                    "hoa_don_mua_link": links.doc_link("SC Purchase Invoice", r.purchase_invoice) if r.purchase_invoice else None})
    out.sort(key=lambda x: x["_at"], reverse=True)
    for x in out:
        x.pop("_at")
    return {"khoang_ngay_xu_ly": f"{d_from.strftime('%d/%m/%Y')} – {d_to.strftime('%d/%m/%Y')}", "tong_so": len(out),
            "quy_tac": f"Từ {since.strftime('%d/%m/%Y %H:%M')} chỉ Kế toán trưởng được \"Ghi nhận có duyệt KTT\" (hệ thống chặn vai "
                       f"khác). Ghi nhận trước thời điểm này do Kế toán là hợp lệ theo quy tắc cũ — không phải vi phạm.",
            "ghi_nhan_truoc_moc_quy_tac": before_rule, "theo_nguoi_xu_ly": by_person, "rows": out[:150],
            "note": ("Liệt kê / đếm theo tong_so (đủ bản ghi)" + (f"; rows chỉ hiện 150 / {len(out)} bản ghi gần nhất" if len(out) > 150 else "")
                     + ". Cột thời điểm là lúc xử lý, khác ngày hóa đơn. Chỉ kết luận vi phạm khi người không phải Kế toán trưởng "
                       "ghi nhận SAU mốc quy tắc.")}


def _safe_filename(title, ext):
    import re as _re
    base = _re.sub(r"[^a-z0-9]+", "-", kb.norm(title or "")).strip("-")[:60] or "tai-lieu"
    return f"{base}-{frappe.utils.now_datetime().strftime('%Y%m%d-%H%M%S')}.{ext}"


def create_document(inp, conversation=None):
    """UX-R6-AL: lưu tài liệu trợ lý soạn thành File riêng tư của người dùng (gắn vào hội thoại), trả link tải."""
    if frappe.session.user == "Guest":
        frappe.throw(_("Cần đăng nhập"), frappe.PermissionError)
    title = (inp.get("title") or "").strip()[:140] or "Tài liệu"
    content = inp.get("content") or ""
    if not content.strip():
        frappe.throw(_("Tài liệu chưa có nội dung"))
    if len(content) > MAX_DOC_CHARS:
        frappe.throw(_("Tài liệu quá dài ({0} ký tự, tối đa {1}) — chia thành nhiều tài liệu").format(len(content), MAX_DOC_CHARS))
    fmt = "md" if inp.get("format") == "md" else "docx"
    if fmt == "docx":
        from supplycore.assistant.docgen import markdown_to_docx
        # UX-R7-G4-06: chạy trong hàng đợi nền không có request → dùng host:cổng của request người dùng (agent.run_turn ghi lại)
        data = markdown_to_docx(title, content, base_url=frappe.flags.get("sc_base_url") or frappe.utils.get_url())
    else:
        from supplycore.assistant.docgen import strip_leading_title
        data = (f"# {title}\n\n" + strip_leading_title(title, content)).encode("utf-8")
    f = frappe.get_doc({"doctype": "File", "file_name": _safe_filename(title, fmt), "is_private": 1, "content": data,
                        **({"attached_to_doctype": "SC Assistant Conversation", "attached_to_name": conversation}
                           if conversation and frappe.db.exists("SC Assistant Conversation", conversation) else {})})
    f.flags.ignore_permissions = True  # tệp riêng của chính người dùng (owner = người hỏi); không đổi dữ liệu nghiệp vụ
    f.insert(ignore_permissions=True)
    label = f"{title}.{fmt}"
    return {"file": f.name, "url": f.file_url, "title": label,
            "message": f"Đã lưu tài liệu {links.md(label, f.file_url)} (tệp riêng của anh/chị, bấm để tải). "
                       "Đưa link này cho người dùng."}


# ---------------------------------------------------------------------------
# Thực hiện đề xuất đã được người dùng đồng ý
# ---------------------------------------------------------------------------
def validate_proposal(p):
    if p.get("action") == "change_request":
        return
    meta = _app_doctype(p.get("doctype"))
    if p["action"] != "create" and not p.get("name"):
        frappe.throw(_("Đề xuất thiếu số chứng từ"))
    if p["action"] in ("submit", "cancel") and not meta.is_submittable:
        frappe.throw(_("{0} không có ghi sổ / hủy").format(p["doctype"]))
    if p["action"] == "run_method" and not p.get("method"):
        frappe.throw(_("Đề xuất thiếu tên thao tác"))


def execute_proposal(p):
    """Chạy dưới quyền người dùng hiện tại; lỗi quyền / nghiệp vụ trả về nguyên văn để trợ lý giải thích."""
    validate_proposal(p)
    dt, act = p["doctype"], p["action"]
    if act == "change_request":
        return run_read_tool("create_change_request", p.get("values") or {}, conversation=p.get("conversation"))
    lab = kb.ui_map().get("doctypes", {}).get(dt, {}).get("label") or dt  # UX-R6-AL: tên màn hình tiếng Việt + link chứng từ

    def ref(d):
        return f"{lab} {links.md(d.name, links.doc_link(d.doctype, d.name))}"
    if act == "create":
        doc = frappe.get_doc({"doctype": dt, **(p.get("values") or {})})
        doc.insert()
        return f"Đã lập {ref(doc)} (nháp)."
    doc = frappe.get_doc(dt, p["name"])
    if act == "update":
        doc.check_permission("write")
        if doc.docstatus != 0:
            frappe.throw(_("Chỉ sửa được chứng từ nháp"))
        doc.update(p.get("values") or {})
        doc.save()
        return f"Đã lưu {ref(doc)}."
    if act == "submit":
        doc.submit()
        return f"Đã ghi sổ {ref(doc)}."
    if act == "cancel":
        doc.cancel()
        return f"Đã hủy {ref(doc)}."
    if act == "run_method":
        method = p["method"]
        fn = getattr(doc, method, None)
        if not fn or getattr(fn, "__func__", fn) not in frappe.whitelisted:
            frappe.throw(_("Thao tác {0} không được phép gọi").format(method))
        doc.check_permission("read")
        res = fn(**(p.get("args") or {}))
        return f"Đã chạy '{method}' trên {ref(doc)}. Kết quả: {json.dumps(res, ensure_ascii=False, default=str)[:2000]}"
    frappe.throw(_("Thao tác không hỗ trợ: {0}").format(act))


CR_LABELS = {"title": "Tiêu đề", "area": "Phân hệ / màn hình", "problem": "Vấn đề / nhu cầu", "proposal": "Đề xuất thay đổi",
             "analysis": "Phân tích", "recommendation": "Kết luận", "impact": "Ảnh hưởng", "risks": "Rủi ro"}


def display_values(doctype, values):
    """UX-V67-04: "Dữ liệu sẽ ghi" trên thẻ đề xuất — nhãn như giao diện, giá trị tiếng Việt, ngày dd/mm/yyyy, liệt kê dòng."""
    import re as _re
    values = values or {}
    if doctype == "SC Change Request":
        return [[CR_LABELS.get(k, k), str(v)] for k, v in values.items() if v not in (None, "")]
    if not frappe.db.exists("DocType", doctype):
        return [[k, str(v)] for k, v in values.items()]
    meta = frappe.get_meta(doctype)
    e = kb.ui_map().get("doctypes", {}).get(doctype, {})
    ui = {f.get("name"): f.get("label") for sec in (e.get("sections") or []) for f in (sec.get("fields") or []) if f.get("name")}
    tables = {t.get("field"): t for t in (e.get("tables") or []) if t.get("field")}
    st = kb.ui_map().get("status_labels", {})
    cur_cols = {}

    def lab(m, fn):
        if m.name == doctype and fn in ui:
            return ui[fn]
        if fn in cur_cols:
            return cur_cols[fn]
        df = m.get_field(fn)
        generic = {"uom": "ĐVT", "item": "Mã VT", "qty": "SL", "batch": "Lô"}  # UX-V68-08: nhãn quen dùng trên form
        if fn in generic and (not df or not df.label or _re.match(r"^[A-Za-z ]+$", df.label)):
            return generic[fn]
        return (df.label if df and df.label else fn)

    def val(m, fn, v):
        df = m.get_field(fn)
        if isinstance(v, str) and _re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            return "/".join(reversed(v.split("-")))
        if isinstance(v, str) and v in st:
            return st[v]
        if df and df.fieldtype == "Link" and v:
            t = kb.ui_map().get("doctypes", {}).get(df.options, {})
            return f"{v}"
        return v
    out = []
    for fn, v in values.items():
        df = meta.get_field(fn)
        if df and df.fieldtype in ("Table", "Table MultiSelect") and isinstance(v, list):
            cm = frappe.get_meta(df.options)
            cur_cols.clear(); cur_cols.update((tables.get(fn) or {}).get("column_fields") or {})
            rows = []
            for i, r in enumerate(v, 1):
                parts = [f"{lab(cm, k)}: {val(cm, k, x)}" for k, x in (r or {}).items() if x not in (None, "") and k not in ("doctype", "idx")]
                rows.append(f"{i}. " + "; ".join(parts))
            tl = (tables.get(fn) or {}).get("label") or (df.label if df.label and not _re.match(r"^[A-Za-z ]+$", df.label) else "Chi tiết")
            out.append([tl, "\n".join(rows) or "—"])
        elif v not in (None, ""):
            out.append([lab(meta, fn), str(val(meta, fn, v))])
    return out
