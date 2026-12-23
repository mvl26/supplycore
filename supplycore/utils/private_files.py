"""UX-V19-01/02: tệp đính kèm nhạy cảm (giấy tờ NCC, quyết định trúng thầu, hợp đồng, phụ lục) để ở thư mục riêng tư.

Frappe chuyển tệp công khai sang /private bằng cách đổi tên; nếu đã có tệp cùng tên ở /private (ví dụ tải lại tệp cũ)
thì báo FileExistsError — giao diện hiện "Bản ghi đã tồn tại". Ở đây: cùng nội dung → dùng lại tệp riêng tư sẵn có;
khác nội dung → tạo bản riêng tư mới (Frappe tự thêm hậu tố tên). Luôn trả đường dẫn mới để cập nhật vào chứng từ,
và gắn tệp vào chứng từ để người có quyền đọc chứng từ mở được."""

import frappe
from frappe import _

PRIVATE_DOCTYPES = ("SC Supplier", "SC Award Decision", "Framework Contract", "SC Contract Amendment")


def make_private(url, doc=None, fieldname=None):
    if not url or not url.startswith("/files/"):
        return url
    pub = frappe.db.get_value("File", {"file_url": url, "is_private": 0}, ["name", "content_hash", "file_name"], as_dict=True)
    if not pub:
        return url
    attach = {"attached_to_doctype": doc.doctype, "attached_to_name": doc.name, "attached_to_field": fieldname} \
        if doc is not None and doc.name and not doc.is_new() else {}
    same = pub.content_hash and frappe.db.get_value("File", {"content_hash": pub.content_hash, "is_private": 1}, "file_url")
    if same:
        new_url = same
    else:
        f = frappe.get_doc("File", pub.name)
        try:
            f.is_private = 1
            f.update(attach)
            f.save(ignore_permissions=True)
            return f.file_url
        except FileExistsError:
            frappe.clear_last_message()
            content = frappe.get_doc("File", pub.name).get_content()
            nf = frappe.get_doc({"doctype": "File", "file_name": pub.file_name, "is_private": 1, "content": content, **attach})
            nf.flags.ignore_permissions = True
            nf.insert()
            new_url = nf.file_url
    # bản công khai không còn dùng ở đâu (chưa gắn chứng từ nào) → xóa để không mở được khi chưa đăng nhập.
    # Xóa sau khi commit: xóa File xóa luôn tệp trên đĩa, không hoàn tác được nếu giao dịch bị rollback.
    if not frappe.db.get_value("File", pub.name, "attached_to_name"):
        def _drop(name=pub.name, public_url=url):
            if frappe.db.exists("File", name) and not frappe.db.get_value("File", name, "attached_to_name"):
                frappe.delete_doc("File", name, ignore_permissions=True, force=True)
                frappe.db.commit()
            _remove_public_disk_file(public_url)
        frappe.db.after_commit.add(_drop)
    return new_url


def _remove_public_disk_file(url):
    """UX-V40-01: Frappe giữ tệp trên đĩa khi còn File khác cùng nội dung — tệp công khai không còn bản ghi nào trỏ tới
    thì xóa hẳn khỏi /public/files để không mở được khi chưa đăng nhập."""
    import os
    if not url or not url.startswith("/files/") or frappe.db.exists("File", {"file_url": url}):
        return
    path = frappe.get_site_path("public", "files", os.path.basename(url))
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        frappe.log_error(frappe.get_traceback(), "private_files remove public")


def privatize(doc, method=None):
    """validate: mọi trường Attach (kể cả bảng con) của các chứng từ nhạy cảm → tệp riêng tư, cập nhật đường dẫn."""
    for df in doc.meta.get("fields", {"fieldtype": ["in", ["Attach", "Attach Image"]]}):
        v = doc.get(df.fieldname)
        if v and v.startswith("/files/"):
            doc.set(df.fieldname, make_private(v, doc, df.fieldname))
    for tf in doc.meta.get_table_fields():
        for row in doc.get(tf.fieldname) or []:
            for df in frappe.get_meta(tf.options).get("fields", {"fieldtype": ["in", ["Attach", "Attach Image"]]}):
                v = row.get(df.fieldname)
                if v and v.startswith("/files/"):
                    row.set(df.fieldname, make_private(v, doc))


_URL_RE = None


def attach_extra(doc, method=None):
    """UX-V41-01: tệp ở ô nhiều tệp (Long Text JSON / AttachMultiple) và ô Attach / Attach Image của bảng con không được
    Frappe tự gắn vào chứng từ → người đọc được chứng từ vẫn bị 403. Sau khi lưu, gắn các tệp riêng tư chưa gắn vào chứng từ cha."""
    import json
    import re
    global _URL_RE
    if not (doc.doctype or "").startswith("SC ") and doc.doctype not in ("Framework Contract",):
        return
    _URL_RE = _URL_RE or re.compile(r'(/private/files/[^"\'\s,\]\}]+)')
    urls = set()
    for df in doc.meta.fields:
        v = doc.get(df.fieldname)
        # UX-V31-D18-01: chỉ quét ô nhiều tệp thật (JSON danh sách tệp, vd "attachments") — không quét ô văn bản tự do
        # (Ghi chú, Lý do…): dán đường dẫn tệp riêng tư của người khác vào ghi chú không được "chiếm" tệp đó
        if df.fieldtype in ("Long Text", "Code", "JSON") and isinstance(v, str) and "/private/files/" in v:
            try:
                parsed = json.loads(v)
            except Exception:
                continue
            if isinstance(parsed, (list, dict)):
                urls |= set(_URL_RE.findall(v))
    for tf in doc.meta.get_table_fields():
        cmeta = frappe.get_meta(tf.options)
        afs = [f.fieldname for f in cmeta.fields if f.fieldtype in ("Attach", "Attach Image")]
        for row in doc.get(tf.fieldname) or []:
            for fn in afs:
                v = row.get(fn)
                if v and v.startswith("/private/files/"):
                    urls.add(v)
    if not urls:
        return
    user = frappe.session.user
    flt_ = {"file_url": ["in", list(urls)], "is_private": 1, "attached_to_name": ["is", "not set"]}
    if user != "Administrator":
        flt_["owner"] = user  # UX-V31-D18-01: chỉ gắn tệp do chính người đang lưu tải lên
    for name in frappe.get_all("File", filters=flt_, pluck="name"):
        frappe.db.set_value("File", name, {"attached_to_doctype": doc.doctype, "attached_to_name": doc.name},
                            update_modified=False)


_IMG_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".heic", ".heif")


def check_image_fields(doc, method=None):
    """UX-V42-03: ô Ảnh (Attach Image, hoặc trường tên photo / image) chỉ nhận tệp ảnh."""
    if not (doc.doctype or "").startswith("SC "):
        return

    def _chk(meta, row, where):
        for df in meta.fields:
            if df.fieldtype == "Attach Image" or (df.fieldtype == "Attach" and df.fieldname in ("photo", "image")):
                v = (row.get(df.fieldname) or "").lower().split("?")[0]
                if v and not v.endswith(_IMG_EXT):
                    frappe.throw(_("{0}: ô \"{1}\" chỉ nhận tệp ảnh (png, jpg…).").format(where, _(df.label or df.fieldname)),
                                 title=_("Không phải tệp ảnh"))
    _chk(doc.meta, doc, _("Chứng từ"))
    for tf in doc.meta.get_table_fields():
        cmeta = frappe.get_meta(tf.options)
        for r in doc.get(tf.fieldname) or []:
            _chk(cmeta, r, _("Dòng {0}").format(r.idx))


# UX-V31-D18-02: chỉ nhận loại tệp chứng từ / ảnh / bảng tính — chặn tệp chạy được (.exe .js .html .bat .sh .svg …)
# Kiểm ở hook File.validate (không đổi System Settings / site_config). Tệp do hệ thống tạo (job, patch, in PDF) không qua request.
ALLOWED_EXT = {
    "pdf", "xml", "jpg", "jpeg", "png", "gif", "webp", "bmp", "heic", "heif", "tif", "tiff",
    "xlsx", "xls", "docx", "doc", "pptx", "ppt", "odt", "ods", "csv", "txt", "zip", "rar", "7z", "p7s",
}


def check_file_type(doc, method=None):
    import os
    if doc.is_folder or not getattr(frappe.local, "request", None) or not doc.is_new():
        return
    name = doc.file_name or os.path.basename((doc.file_url or "").split("?")[0])
    ext = os.path.splitext(name or "")[1].lstrip(".").lower()
    if doc.file_url and doc.file_url.startswith(("http://", "https://")) and not ext:
        return  # liên kết ngoài (không lưu tệp trên máy chủ)
    if ext not in ALLOWED_EXT:
        frappe.throw(_("Không nhận tệp loại .{0} — chỉ đính kèm PDF, XML, ảnh (JPG, PNG…), Word, Excel, CSV, TXT, ZIP").format(
            ext or "?"), frappe.ValidationError, title=_("Loại tệp không hợp lệ"))


def nosniff(response=None, request=None):
    """UX-V31-D18-02: trình duyệt không đoán lại loại nội dung (tệp .txt / .csv không chạy như script).
    Tệp công khai /files do nginx phục vụ ở bản chạy thật — cần thêm add_header X-Content-Type-Options nosniff ở nginx."""
    if response is not None:
        try:
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
        except Exception:
            pass
