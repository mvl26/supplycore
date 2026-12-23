"""API cho khung chat Trợ lý SupplyCore."""

import json

import frappe
from frappe import _

DT = "SC Assistant Conversation"


def _own(name):
    conv = frappe.get_doc(DT, name)
    if conv.user != frappe.session.user and "System Manager" not in frappe.get_roles():
        frappe.throw(_("Không phải hội thoại của anh/chị"), frappe.PermissionError)
    return conv


_OLD_ERR = "Trợ lý gặp lỗi khi trả lời — anh/chị thử lại; nếu vẫn lỗi, báo quản trị hệ thống."


def _base_url():
    """UX-R7-G4-06: URL gốc đúng host:cổng người dùng đang mở (link tuyệt đối trong tệp .docx trợ lý soạn)."""
    try:
        if getattr(frappe.local, "request", None) and frappe.request.host_url:
            return frappe.request.host_url.rstrip("/")
    except Exception:
        pass
    return frappe.utils.get_url()


def _clean_err(text):
    """UX-R7-G4-02: lỗi cũ lưu nguyên văn tiếng Anh của API (kèm request_id) → hiện câu tiếng Việt."""
    t = text or ""
    if t and ("request_id" in t or "Error code" in t or t.startswith("Trợ lý gặp lỗi: ")):
        return _(_OLD_ERR)
    return text


def _view(conv):
    display = json.loads(conv.display_json or "[]")
    for d in display:
        if isinstance(d, dict) and d.get("role") == "error":
            d["text"] = _clean_err(d.get("text"))
    return {"name": conv.name, "title": conv.title, "status": conv.status, "error": _clean_err(conv.last_error),
            "display": display, "pending": json.loads(conv.pending_json or "[]"),
            "usage": json.loads(conv.usage_json or "{}")}


@frappe.whitelist()
def status():
    """Trợ lý đã sẵn sàng chưa (có khóa API chưa) + kho tri thức."""
    from supplycore.assistant import kb
    from supplycore.assistant.agent import api_key
    has_key = bool(api_key()[0])
    data = kb._load()
    return {"ready": has_key, "kb_chunks": data["n"], "kb_sources": len(data["sources"]), "kb_built_at": data.get("built_at"),
            "can_rebuild": "System Manager" in frappe.get_roles() or frappe.session.user == "Administrator"}


@frappe.whitelist()
def conversations():
    return frappe.get_all(DT, filters={"user": frappe.session.user}, fields=["name", "title", "modified", "status"],
                          order_by="modified desc", limit=30)


@frappe.whitelist()
def get(name):
    return _view(_own(name))


@frappe.whitelist(methods=["POST"])
def send(message, name=None):
    message = (message or "").strip()
    if not message:
        frappe.throw(_("Nhập câu hỏi"))
    if name:
        conv = _own(name)
        if conv.status == "Đang trả lời":
            frappe.throw(_("Trợ lý đang trả lời câu trước — chờ một chút"))
    else:
        if frappe.session.user == "Guest":
            frappe.throw(_("Cần đăng nhập"), frappe.PermissionError)
        # mọi vai trò đều được hỏi trợ lý; quyền xem hội thoại kiểm ở _own()
        _title = message.split("\n\n(Tôi đang ở màn hình")[0][:80]  # UX-V68-08: không lẫn ngữ cảnh nội bộ vào tiêu đề
        conv = frappe.get_doc({"doctype": DT, "user": frappe.session.user, "title": _title}).insert(ignore_permissions=True)
    messages = json.loads(conv.messages_json or "[]")
    display = json.loads(conv.display_json or "[]")
    # Ngữ cảnh trang đang mở (nếu có) gửi kèm, không hiển thị
    messages.append({"role": "user", "content": message})
    display.append({"role": "user", "text": message})
    conv.db_set({"messages_json": json.dumps(messages, ensure_ascii=False), "display_json": json.dumps(display, ensure_ascii=False),
                 "status": "Đang trả lời", "last_error": None})
    frappe.db.commit()
    frappe.enqueue("supplycore.assistant.agent.run_turn", queue="long", timeout=900, conversation=conv.name,
                   base_url=_base_url(),  # UX-R7-G4-06
                   user=frappe.session.user, enqueue_after_commit=False)
    return _view(conv)


@frappe.whitelist(methods=["POST"])
def decide(name, proposal_id, approve):
    """Người dùng Đồng ý / Từ chối một đề xuất của trợ lý. Đồng ý → thực hiện dưới quyền người dùng rồi để trợ lý báo lại."""
    from supplycore.assistant.tools import execute_proposal
    conv = _own(name)
    if conv.status == "Đang trả lời":
        frappe.throw(_("Trợ lý đang trả lời — chờ một chút"))
    pending = json.loads(conv.pending_json or "[]")
    p = next((x for x in pending if x["id"] == proposal_id), None)
    if not p or p.get("status") != "Chờ xác nhận":
        frappe.throw(_("Đề xuất không còn chờ xác nhận"))
    approve = frappe.utils.cint(approve)
    if approve:
        try:
            result = execute_proposal({**p, "conversation": conv.name})
            frappe.db.commit()
            p["status"], p["result"] = "Đã thực hiện", result
        except Exception as e:
            frappe.db.rollback()
            p["status"], p["result"] = "Lỗi", frappe.utils.strip_html(str(e))[:1500]
    else:
        p["status"], p["result"] = "Đã từ chối", None
    messages = json.loads(conv.messages_json or "[]")
    display = json.loads(conv.display_json or "[]")
    note = {"Đã thực hiện": f"[Hệ thống] Người dùng ĐỒNG Ý đề xuất #{p['id']}. Đã thực hiện: {p['result']}",
            "Lỗi": f"[Hệ thống] Người dùng đồng ý đề xuất #{p['id']} nhưng hệ thống báo lỗi: {p['result']}. Giải thích lỗi và cách xử lý.",
            "Đã từ chối": f"[Hệ thống] Người dùng TỪ CHỐI đề xuất #{p['id']}. Không làm gì thêm, hỏi họ muốn làm gì khác nếu cần."}[p["status"]]
    messages.append({"role": "user", "content": note})
    if p["status"] == "Đã từ chối":  # UX-V67-09: từ chối không cần trợ lý trả lời thêm (đỡ tốn lượt gọi)
        ack = "Em đã bỏ đề xuất này, không có gì được ghi. Anh/chị cần em làm gì khác thì cứ nói."
        messages.append({"role": "assistant", "content": ack})
        display.append({"role": "assistant", "text": ack})
        conv.db_set({"messages_json": json.dumps(messages, ensure_ascii=False), "pending_json": json.dumps(pending, ensure_ascii=False),
                     "display_json": json.dumps(display, ensure_ascii=False), "status": "Sẵn sàng"})
        frappe.db.commit()
        return _view(conv)
    conv.db_set({"messages_json": json.dumps(messages, ensure_ascii=False), "pending_json": json.dumps(pending, ensure_ascii=False),
                 "display_json": json.dumps(display, ensure_ascii=False), "status": "Đang trả lời"})
    frappe.db.commit()
    frappe.enqueue("supplycore.assistant.agent.run_turn", queue="long", timeout=900, conversation=conv.name,
                   base_url=_base_url(),  # UX-R7-G4-06
                   user=frappe.session.user, enqueue_after_commit=False)
    return _view(conv)


@frappe.whitelist(methods=["POST"])
def rebuild_kb():
    if "System Manager" not in frappe.get_roles() and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ quản trị dựng lại kho tri thức"), frappe.PermissionError)
    from supplycore.assistant import kb
    return kb.rebuild()


# ---------------------------------------------------------------------------
# Khóa API — chỉ System Manager; không bao giờ trả khóa về giao diện
# ---------------------------------------------------------------------------
def _sysman():
    if "System Manager" not in frappe.get_roles() and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ Quản trị hệ thống (System Manager) quản lý khóa API"), frappe.PermissionError)


@frappe.whitelist()
def key_status():
    _sysman()
    from supplycore.assistant.agent import api_key
    key, source = api_key()
    return {"configured": bool(key), "source": source,
            "hint": (key[:7] + "…" + key[-4:]) if key and len(key) > 16 else None}


@frappe.whitelist(methods=["POST"])
def set_key(key=None, clear=0):
    """Lưu (mã hóa) hoặc xóa khóa nhập trên giao diện. Khóa trong site_config vẫn được ưu tiên."""
    _sysman()
    from frappe.utils.password import remove_encrypted_password, set_encrypted_password
    from supplycore.assistant.agent import KEY_DT, KEY_FIELD
    if frappe.utils.cint(clear):
        remove_encrypted_password(KEY_DT, KEY_DT, KEY_FIELD)
    else:
        key = (key or "").strip()
        if len(key) < 20 or " " in key:
            frappe.throw(_("Khóa API không hợp lệ"))
        set_encrypted_password(KEY_DT, KEY_DT, key, KEY_FIELD)
    frappe.get_doc({"doctype": "Comment", "comment_type": "Info", "reference_doctype": KEY_DT, "reference_name": KEY_DT,
                    "content": _("Khóa API Trợ lý AI đã {0} bởi {1}").format(
                        _("xóa") if frappe.utils.cint(clear) else _("cập nhật"), frappe.session.user)}).insert(ignore_permissions=True)
    frappe.db.commit()
    return key_status()


@frappe.whitelist(methods=["POST"])
def test_key():
    """Gọi thử danh sách mô hình (không tốn phí) để biết khóa dùng được."""
    _sysman()
    import anthropic
    from supplycore.assistant.agent import _client, MODEL
    try:
        m = _client().models.retrieve(MODEL)
        return {"ok": 1, "message": _("Khóa dùng được — mô hình {0} sẵn sàng").format(getattr(m, "display_name", MODEL))}
    except anthropic.AuthenticationError:
        return {"ok": 0, "message": _("Khóa không đúng hoặc đã bị thu hồi")}
    except anthropic.PermissionDeniedError:
        return {"ok": 0, "message": _("Khóa không có quyền dùng mô hình {0}").format(MODEL)}
    except anthropic.APIConnectionError:
        return {"ok": 0, "message": _("Máy chủ không kết nối được tới api.anthropic.com")}
    except anthropic.APIStatusError as e:
        return {"ok": 0, "message": _("Lỗi từ máy chủ Claude ({0})").format(e.status_code)}


# ---------------------------------------------------------------------------
# UX-R6-AL: mở tài liệu hướng dẫn mà trợ lý dẫn nguồn (trang /supplycore/help-doc)
# ---------------------------------------------------------------------------
@frappe.whitelist()
def kb_doc(path, download=0):
    """Nội dung một tài liệu trong thư mục docs của ứng dụng (chỉ tệp kho tri thức, trừ ghi chép kiểm thử nội bộ).
    download=1 → tải nguyên tệp."""
    import os
    import html as _html
    from urllib.parse import quote
    from frappe.utils.html_utils import sanitize_html
    from supplycore.assistant import kb, links
    if frappe.session.user == "Guest":
        frappe.throw(_("Cần đăng nhập"), frappe.PermissionError)
    real = links.resolve_doc(path)
    if not real:
        frappe.throw(_("Không mở được tài liệu này"), frappe.PermissionError)
    name = os.path.basename(real)
    ext = os.path.splitext(name)[1].lower()
    if frappe.utils.cint(download):
        with open(real, "rb") as f:
            frappe.local.response.filename = name
            frappe.local.response.filecontent = f.read()
            frappe.local.response.type = "download"
        return
    title = os.path.splitext(name)[0].replace("_", " ")
    if ext == ".md":
        body = frappe.utils.md_to_html(kb._read(real)) or ""
    elif ext == ".dsl":  # UX-R7-G4-03: dựng HTML từ DSL (tiêu đề, đoạn, danh sách, bảng, đậm; bỏ ghi chú # và chỗ chờ ảnh)
        from supplycore.assistant import dsl
        with open(real, encoding="utf-8", errors="ignore") as f:
            src = f.read()
        body = dsl.to_html(src)
        title = dsl.title(src) or title
    else:  # .docx / .txt / .html: văn bản thuần, mỗi dòng một đoạn
        body = "".join(f"<p>{_html.escape(p.strip())}</p>" for p in kb._read(real).split("\n") if p.strip())
    return {"title": title, "path": path, "html": sanitize_html(body),
            "download_url": f"/api/method/supplycore.api.assistant.kb_doc?path={quote(path, safe='')}&download=1"}


@frappe.whitelist()
def kb_img(name):
    """UX-R7-G4-03: ảnh minh họa của Hướng dẫn sử dụng (docs/_manual_build/img), chỉ tên tệp ảnh có thật, cần đăng nhập."""
    import os
    from supplycore.assistant.dsl import image_file
    if frappe.session.user == "Guest":
        frappe.throw(_("Cần đăng nhập"), frappe.PermissionError)
    real = image_file(name)
    if not real:
        frappe.throw(_("Không mở được ảnh này"), frappe.PermissionError)
    with open(real, "rb") as f:
        frappe.local.response.filename = os.path.basename(real)
        frappe.local.response.filecontent = f.read()
    frappe.local.response.type = "download"
    frappe.local.response.display_content_as = "inline"
