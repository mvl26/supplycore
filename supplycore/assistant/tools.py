"""Công cụ của trợ lý AI. Mọi công cụ chạy dưới quyền của chính người dùng đang hỏi (không ignore_permissions).

Công cụ đọc chạy ngay; công cụ ghi (propose_action) chỉ tạo đề xuất chờ người dùng bấm Đồng ý trên giao diện.
"""

import json
import os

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
        "name": "ui_screen",
        "description": "Xem đúng một màn hình như người dùng thấy: tên màn hình, menu, cột danh sách, các ô nhập (nhãn tiếng Việt, lựa chọn, ô bắt buộc), "
                       "bảng dòng, nút thao tác và quyền theo vai. BẮT BUỘC gọi trước khi hướng dẫn thao tác trên một màn hình hoặc "
                       "trước khi kết luận màn hình đang thiếu gì. Nhận tên tiếng Việt (vd 'Yêu cầu chuyển kho') hoặc tên DocType.",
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
    for dt, e in m.items():
        if q and (q in kb.norm(e.get("label", "")) or kb.norm(e.get("label", "")) in q):
            return dt
    return None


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
        return "\n\n---\n\n".join(f"[Nguồn: {_source_name(h['source'])}{' › ' + h['heading'] if h['heading'] else ''}]\n{h['text']}" for h in hits)
    if name == "ui_screen":
        dt = resolve_screen(inp.get("screen") or "")
        if not dt:
            names = ", ".join(sorted(e["label"] for e in kb.ui_map().get("doctypes", {}).values()))
            return f"Không có màn hình tên \"{inp.get('screen')}\". Các màn hình hiện có: {names}"
        return kb.screen_text(dt) + "\n" + my_rights(dt)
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
            d.pop("doctype", None)
            if d.get("role"):
                d["role"] = kb.role_label(d["role"])
            out.append(d)
        return _clip({"count": len(rows), "rows": out, "note": "Mở trang Chờ tôi duyệt để duyệt."})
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
        rows = frappe.get_list(inp["doctype"], filters=_filters(inp.get("filters")), fields=fields,
                               order_by=inp.get("order_by") or "modified desc", limit_page_length=min(int(inp.get("limit") or 20), 50))
        return _clip({"count": len(rows), "rows": _vi_values(rows)})
    if name == "get_document":
        _app_doctype(inp["doctype"])
        doc = frappe.get_doc(inp["doctype"], inp["name"])
        doc.check_permission("read")
        d = doc.as_dict(no_default_fields=True)
        for k in list(d):
            if k.startswith("_") or k in ("confirm_token", "sc_ack_token"):
                d.pop(k, None)
        d["docstatus"] = {0: "Nháp", 1: "Đã ghi sổ", 2: "Đã hủy"}.get(doc.docstatus)
        return _clip(_vi_values(d))
    if name == "stock_lookup":
        from supplycore.api.frontend import stock_balance
        rows = stock_balance(item=inp.get("item"), warehouse=inp.get("warehouse"), batch=inp.get("batch"))
        keep = ("item", "item_name", "warehouse", "batch", "qty", "value", "expiry_date", "sc_batch_status", "available", "bins")
        return _clip(_vi_values([{k: r.get(k) for k in keep} for r in rows[:60]]))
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
