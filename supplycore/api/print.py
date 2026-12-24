"""F04 — In biểu mẫu: danh sách mẫu, ghi vết in (BR05), tải PDF, in nhãn lô hàng loạt."""

import frappe
from frappe import _
from frappe.utils import now_datetime


def _check(doctype, name):
    if not frappe.has_permission(doctype, "read", doc=name):
        # UX-R8-G4-05: tên loại chứng từ tiếng Việt (nhãn ui_map / bản dịch), không lộ tên DocType tiếng Anh
        from supplycore.utils.scope import _dt_label
        frappe.throw(_("Không có quyền xem {0} {1}").format(_dt_label(doctype), name), frappe.PermissionError)


def _default_format(doctype, name, names):
    if doctype == "SC Stock Entry" and frappe.db.get_value(doctype, name, "entry_type") == "Material Transfer":
        return next((n for n in names if n.startswith("PF-03")), names[0] if names else None)
    return names[0] if names else None


@frappe.whitelist()
def formats(doctype, name=None):
    names = frappe.get_all("Print Format", filters={"doc_type": doctype, "disabled": 0},
                           order_by="standard desc, name asc", pluck="name")
    if doctype == "SC Stock Entry" and name:  # UX-V14-09: phiếu chuyển chỉ mời PF-03, phiếu xuất / nhập chỉ PF-02
        is_tr = frappe.db.get_value(doctype, name, "entry_type") == "Material Transfer"
        names = [n for n in names if not (n.startswith("PF-02") and is_tr) and not (n.startswith("PF-03") and not is_tr)]
    # PRINT-CFG: mẫu tự cấu hình đang bật được đặt "mặc định" → lên đầu danh sách và là mẫu in mặc định
    custom, default = [], None
    try:
        tpls = frappe.get_all("SC Print Template", filters={"doc_type": doctype},
                              fields=["print_format", "is_default", "enabled", "condition_field", "condition_value"],
                              order_by="is_default desc, template_name asc")
        # UX-R12-G2-02: mẫu có điều kiện áp dụng (vd entry_type = Material Issue) chỉ hiện / làm mặc định cho chứng từ khớp;
        # mẫu tắt không hiện. Mặc định có điều kiện khớp được ưu tiên hơn mặc định không điều kiện.
        from supplycore.utils.print_template import condition_matches
        hide = {t.print_format for t in tpls if not t.enabled}
        if name:
            fields = list({t.condition_field for t in tpls if t.condition_field})
            vals = frappe.db.get_value(doctype, name, fields, as_dict=True) if fields else {}
            hide |= {t.print_format for t in tpls if t.condition_field and not condition_matches(t, vals or {})}
        names = [n for n in names if n not in hide]
        tpls = [t for t in tpls if t.print_format not in hide]
        custom = [t.print_format for t in tpls if t.print_format in names]
        defaults = [t for t in tpls if t.is_default and t.print_format in names]
        default = next((t.print_format for t in defaults if t.condition_field), None) \
            or next((t.print_format for t in defaults), None)
    except Exception:  # bảng chưa migrate
        pass
    if default:
        names = [default] + [n for n in names if n != default]
        return {"formats": names, "default": default, "custom": custom}
    return {"formats": names, "default": _default_format(doctype, name, names) if name else (names[0] if names else None),
            "custom": custom}


@frappe.whitelist(methods=["POST"])
def log_print(doctype, name, print_format=None, pdf=0):
    """F04-BR05: Comment 'Đã in bởi … lúc …' để truy vết."""
    _check(doctype, name)
    who = frappe.db.get_value("User", frappe.session.user, "full_name") or frappe.session.user
    frappe.get_doc({
        "doctype": "Comment", "comment_type": "Info", "reference_doctype": doctype, "reference_name": name,
        "content": _("Đã in{0} bởi {1} lúc {2}{3}").format(" PDF" if int(pdf or 0) else "", who,
                                                          now_datetime().strftime("%H:%M %d/%m/%Y"),
                                                          f" — mẫu {print_format}" if print_format else ""),
    }).insert(ignore_permissions=True)
    return True


@frappe.whitelist()
def download_pdf(doctype, name, print_format=None):
    _check(doctype, name)
    print_format = print_format or formats(doctype, name)["default"]
    try:
        pdf = frappe.get_print(doctype, name, print_format, as_pdf=True, no_letterhead=1)
    except OSError:
        # UX-R7-G4-04: thiếu wkhtmltopdf → thử PlutoPrint (Frappe 16, gói Python, không cần chương trình ngoài);
        # vẫn không được thì báo tiếng Việt, không kèm chi tiết kỹ thuật tiếng Anh (ghi ở Error Log)
        pdf = None
        import importlib.util
        if importlib.util.find_spec("plutoprint") is not None:
            try:
                pdf = frappe.get_print(doctype, name, print_format, as_pdf=True, no_letterhead=1, pdf_generator="PlutoPrint")
            except Exception:
                pdf = None
        if not pdf:
            frappe.log_error(title="SC download_pdf", message=frappe.get_traceback())
            frappe.throw(_("Máy chủ chưa cài bộ tạo PDF nên chưa tải PDF được. Anh/chị bấm In (bản HTML) rồi chọn "
                           "Lưu thành PDF trong hộp thoại in của trình duyệt; hoặc báo quản trị cài wkhtmltopdf."),
                         title=_("Chưa tải được PDF"))
    log_print(doctype, name, print_format, pdf=1)
    frappe.local.response.filename = f"{name}.pdf"
    frappe.local.response.filecontent = pdf
    frappe.local.response.type = "pdf"


@frappe.whitelist()
def batch_labels_html(purchase_receipt=None, batches=None):
    """In nhãn cho mọi lô của phiếu nhập (hoặc danh sách lô) — HTML để trình duyệt in."""
    names = frappe.parse_json(batches) if batches else []
    if purchase_receipt:
        _check("SC Purchase Receipt", purchase_receipt)
        names += [b for b in frappe.get_all("SC Purchase Receipt Item", filters={"parent": purchase_receipt},
                                             pluck="batch_no") if b]
    names = list(dict.fromkeys(names))
    if not names:
        frappe.throw(_("Phiếu chưa có lô nào để in nhãn"))
    # UX-R12-G2-04: dùng mẫu in mặc định của Lô (mẫu tự cấu hình đặt mặc định) nếu có, không thì PF-14
    pf = label_format()
    pages = []
    for b in names:
        _check("SC Batch", b)
        html = frappe.get_print("SC Batch", b, pf, no_letterhead=1)
        pages.append(f'<div style="page-break-after: always">{html}</div>')
    if purchase_receipt:
        log_print("SC Purchase Receipt", purchase_receipt, pf)
    return "".join(pages)


PF14 = "PF-14 Nhãn lô nội bộ"


def label_format():
    """UX-R12-G2-04: mẫu nhãn lô dùng cho in hàng loạt — mẫu tự cấu hình mặc định (đang bật) của SC Batch, không thì PF-14."""
    try:
        pf = frappe.db.get_value("SC Print Template", {"doc_type": "SC Batch", "enabled": 1, "is_default": 1}, "print_format")
    except Exception:
        pf = None
    if pf and frappe.db.get_value("Print Format", pf, "disabled") == 0:
        return pf
    return PF14
