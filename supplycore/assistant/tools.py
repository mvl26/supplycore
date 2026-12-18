"""Công cụ của trợ lý AI. Mọi công cụ chạy dưới quyền của chính người dùng đang hỏi (không ignore_permissions).

Công cụ đọc chạy ngay; công cụ ghi (propose_action) chỉ tạo đề xuất chờ người dùng bấm Đồng ý trên giao diện.
"""

import json

import frappe
from frappe import _

from supplycore.assistant import kb

MAX_RESULT_CHARS = 12000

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
        "name": "create_change_request",
        "description": "Lập phiếu ĐỀ NGHỊ THAY ĐỔI PHẦN MỀM (không sửa mã) khi người dùng muốn đổi cách hệ thống hoạt động. "
                       "Trước khi lập phải phân tích: quy trình / tài liệu hiện tại nói gì, hệ thống đang chạy thế nào, lợi / hại, "
                       "rồi kết luận Nên làm / Cần cân nhắc / Không nên làm. Đội phát triển sẽ xem và quyết định.",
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


def run_read_tool(name, inp, conversation=None):
    if name == "search_knowledge":
        hits = kb.search(inp.get("query") or "", inp.get("limit") or 6)
        if not hits:
            return "Không tìm thấy đoạn nào khớp. Thử từ khóa khác (không cần dấu)."
        return "\n\n---\n\n".join(f"[Nguồn: {h['source']}{' › ' + h['heading'] if h['heading'] else ''}]\n{h['text']}" for h in hits)
    if name == "my_context":
        from supplycore.utils.scope import allowed_warehouses
        u = frappe.session.user
        whs = allowed_warehouses()
        return _clip({"user": u, "full_name": frappe.utils.get_fullname(u),
                      "roles": [r for r in frappe.get_roles(u) if r not in ("All", "Guest", "Desk User")],
                      "warehouses": "toàn bộ" if whs is None else whs})
    if name == "find_documents":
        meta = _app_doctype(inp["doctype"])
        fields = inp.get("fields") or ["name"] + [f for f in ("title", "status", "posting_date", "transaction_date", "supplier",
                                                               "item", "warehouse", "docstatus", "modified") if meta.has_field(f) or f in ("docstatus", "modified")]
        fields = [f for f in fields if f in ("name", "docstatus", "modified", "owner", "creation") or meta.has_field(f)]
        rows = frappe.get_list(inp["doctype"], filters=_filters(inp.get("filters")), fields=fields,
                               order_by=inp.get("order_by") or "modified desc", limit_page_length=min(int(inp.get("limit") or 20), 50))
        return _clip({"count": len(rows), "rows": rows})
    if name == "get_document":
        _app_doctype(inp["doctype"])
        doc = frappe.get_doc(inp["doctype"], inp["name"])
        doc.check_permission("read")
        d = doc.as_dict(no_default_fields=True)
        for k in list(d):
            if k.startswith("_") or k in ("confirm_token", "sc_ack_token"):
                d.pop(k, None)
        d["docstatus"] = doc.docstatus
        return _clip(d)
    if name == "stock_lookup":
        from supplycore.api.frontend import stock_balance
        rows = stock_balance(item=inp.get("item"), warehouse=inp.get("warehouse"), batch=inp.get("batch"))
        keep = ("item", "item_name", "warehouse", "batch", "qty", "value", "expiry_date", "sc_batch_status", "available", "bins")
        return _clip([{k: r.get(k) for k in keep} for r in rows[:60]])
    if name == "create_change_request":
        cr = frappe.get_doc({"doctype": "SC Change Request", "requested_by": frappe.session.user, "conversation": conversation,
                             **{k: inp.get(k) for k in ("title", "area", "problem", "proposal", "analysis", "recommendation",
                                                        "impact", "risks")}})
        cr.insert(ignore_permissions=True)  # phiếu đề nghị chỉ là đề xuất, ai cũng lập được; không đổi dữ liệu nghiệp vụ
        return f"Đã lập phiếu đề nghị thay đổi {cr.name} (kết luận: {cr.recommendation}). Đội phát triển sẽ xem xét; chưa có gì trong hệ thống bị thay đổi."
    raise ValueError(f"Công cụ không tồn tại: {name}")


# ---------------------------------------------------------------------------
# Thực hiện đề xuất đã được người dùng đồng ý
# ---------------------------------------------------------------------------
def validate_proposal(p):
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
    if act == "create":
        doc = frappe.get_doc({"doctype": dt, **(p.get("values") or {})})
        doc.insert()
        return f"Đã lập {dt} {doc.name} (nháp)."
    doc = frappe.get_doc(dt, p["name"])
    if act == "update":
        doc.check_permission("write")
        if doc.docstatus != 0:
            frappe.throw(_("Chỉ sửa được chứng từ nháp"))
        doc.update(p.get("values") or {})
        doc.save()
        return f"Đã lưu {dt} {doc.name}."
    if act == "submit":
        doc.submit()
        return f"Đã ghi sổ {dt} {doc.name}."
    if act == "cancel":
        doc.cancel()
        return f"Đã hủy {dt} {doc.name}."
    if act == "run_method":
        method = p["method"]
        fn = getattr(doc, method, None)
        if not fn or getattr(fn, "__func__", fn) not in frappe.whitelisted:
            frappe.throw(_("Thao tác {0} không được phép gọi").format(method))
        doc.check_permission("read")
        res = fn(**(p.get("args") or {}))
        return f"Đã chạy '{method}' trên {dt} {doc.name}. Kết quả: {json.dumps(res, ensure_ascii=False, default=str)[:2000]}"
    frappe.throw(_("Thao tác không hỗ trợ: {0}").format(act))
