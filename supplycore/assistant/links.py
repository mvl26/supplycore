"""Đường link trợ lý gắn vào câu trả lời (UX-R6-AL): chứng từ, màn hình, tài liệu hướng dẫn, tệp trợ lý tạo.

Mọi link là URL tương đối mở được trong giao diện SupplyCore (/supplycore/...), riêng tệp riêng tư là /private/files/...
"""

import os
from urllib.parse import quote, urlencode

import frappe

from supplycore.assistant import kb

SPA = "/supplycore"


def _q(s):
    return quote(str(s or ""), safe="")


def is_app_doctype(doctype):
    if doctype in kb.ui_map().get("doctypes", {}):
        return True
    module = frappe.db.get_value("DocType", doctype, "module") if doctype else None
    return bool(module) and frappe.db.get_value("Module Def", module, "app_name") == "supplycore"


def doc_link(doctype, name):
    """Chi tiết một chứng từ / bản ghi. SupplyCore → trang SPA /supplycore/doc/<loại>/<số>; loại khác → bàn làm việc /app."""
    if not doctype or not name:
        return None
    if doctype == "File":
        return frappe.db.get_value("File", name, "file_url")
    if is_app_doctype(doctype):
        return f"{SPA}/doc/{_q(doctype)}/{_q(name)}"
    return f"/app/{frappe.scrub(doctype).replace('_', '-')}/{_q(name)}"


def _route(r):
    # ui_map lưu route có khoảng trắng ("/list/SC Item") → mã hóa từng đoạn
    return SPA + "/".join(quote(p, safe="") for p in r.split("/")) if r else None


def list_link(doctype):
    e = kb.ui_map().get("doctypes", {}).get(doctype) or {}
    if e.get("list_route"):
        return _route(e["list_route"])
    return f"{SPA}/list/{_q(doctype)}" if is_app_doctype(doctype) else None


def new_link(doctype):
    e = kb.ui_map().get("doctypes", {}).get(doctype) or {}
    return _route(e["new_route"]) if e.get("new_route") else None


def md(text, url):
    """Link Markdown; không có url thì trả chữ thường."""
    text = str(text or "").replace("[", "(").replace("]", ")")
    return f"[{text}]({url})" if url else text


# ---------------------------------------------------------------------------
# Tài liệu hướng dẫn trong apps/supplycore/docs
# ---------------------------------------------------------------------------
VIEW_EXT = (".md", ".txt", ".docx", ".dsl", ".html")


def _user_facing(rel):
    low = rel.lower().replace("_", "-")
    if "assetcore" in low:
        return False
    return "huongdansudung" in low.replace("-", "") or "huong-dan" in low or low.startswith(os.path.join("docs", "-manual-build", "content"))


def allowed_docs():
    """Tài liệu được mở cho người dùng: đúng các tệp kho tri thức đã gom (đã bỏ bug/, superpowers/plans, img, tệp bỏ qua),
    trừ ghi chép kiểm thử nội bộ. Khóa là đường dẫn tương đối kể từ apps/supplycore."""
    out = {}
    for path in kb._doc_files():
        rel = os.path.relpath(path, kb.APP_DIR)
        if rel == kb.TEST_DOC or not rel.startswith("docs" + os.sep) or not rel.lower().endswith(VIEW_EXT):
            continue
        if not _user_facing(rel):  # chỉ tài liệu hướng dẫn cho người dùng; báo cáo QA / bug / tiến độ nội bộ không mở
            continue
        out[rel] = path
    return out


def resolve_doc(rel):
    """Đường dẫn tài liệu an toàn hoặc None (chặn ../, đường dẫn tuyệt đối, tệp ngoài danh sách cho phép)."""
    rel = (rel or "").strip().replace("\\", "/")
    if not rel or rel.startswith("/") or ".." in rel.split("/") or "\x00" in rel:
        return None
    path = allowed_docs().get(os.path.normpath(rel))
    if not path:
        return None
    real = os.path.realpath(path)
    if not real.startswith(os.path.realpath(kb.DOCS_DIR) + os.sep):
        return None
    return real


def kb_doc_link(source, heading=None):
    """Link mở tài liệu nguồn của một kết quả search_knowledge (kèm mục nếu có)."""
    if source == kb.SYS_SOURCE:
        from supplycore.assistant.tools import resolve_screen
        dt = resolve_screen(heading or "") if heading else None
        return list_link(dt) if dt else None
    if source == kb.RULES_SOURCE or source == kb.TEST_DOC:
        return None
    if not resolve_doc(source):
        return None
    q = {"path": source}
    if heading and heading != os.path.basename(source):
        q["h"] = heading
    return f"{SPA}/help-doc?{urlencode(q, quote_via=quote)}"
