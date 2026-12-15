"""API cấu hình hệ thống (F01)."""

import frappe
from frappe import _

from supplycore.utils.settings import PRIVATE_FIELDS, get_settings

SETTINGS_DT = "SupplyCore Settings"
EDITOR_ROLES = {"System Manager", "SupplyCore Manager"}  # QT, QL

# Mặc định gợi ý theo loại hình (F01: "Cài đặt mới chạy trình hướng dẫn hỏi loại hình rồi điền mặc định")
HOSPITAL_TYPE_PRESETS = {
    "Công lập tự chủ chi thường xuyên và đầu tư": {
        "apply_procurement_law": 1, "has_bhyt": 1, "quota_enforcement": "Cần duyệt thêm",
        "accounting_mode": "Giữ công nợ và xuất bút toán", "receiving_mode": "Nhập kho Chờ kiểm nhập",
    },
    "Công lập khác": {
        "apply_procurement_law": 1, "has_bhyt": 1, "quota_enforcement": "Cần duyệt thêm",
        "accounting_mode": "Giữ công nợ và xuất bút toán", "receiving_mode": "Nhập kho Chờ kiểm nhập",
    },
    "Tư nhân": {
        "apply_procurement_law": 0, "has_bhyt": 1, "quota_enforcement": "Cảnh báo",
        "accounting_mode": "Sổ kế toán chính", "receiving_mode": "Nhập kho Chờ kiểm nhập",
    },
}


def _is_editor() -> bool:
    return bool(EDITOR_ROLES.intersection(frappe.get_roles()))


@frappe.whitelist()
def public_settings() -> dict:
    """Giá trị cấu hình cần cho giao diện — mọi người dùng đã đăng nhập; không có endpoint, email."""
    if frappe.session.user == "Guest":
        frappe.throw(_("Cần đăng nhập"), frappe.PermissionError)
    return {k: v for k, v in get_settings().items() if k not in PRIVATE_FIELDS}


@frappe.whitelist()
def get_for_edit() -> dict:
    """Toàn bộ Settings + meta để SPA dựng màn hình Cấu hình hệ thống (chỉ QT, QL)."""
    if not _is_editor() or not frappe.has_permission(SETTINGS_DT, "read"):
        frappe.throw(_("Chỉ Quản trị hệ thống hoặc Trưởng khoa Dược / Phòng Vật tư được xem cấu hình."),
                     frappe.PermissionError)
    doc = frappe.get_doc(SETTINGS_DT)
    fields = []
    for df in doc.meta.fields:
        fields.append({
            "fieldname": df.fieldname, "fieldtype": df.fieldtype, "label": _(df.label) if df.label else "",
            "options": df.options, "reqd": int(df.reqd or 0), "description": _(df.description) if df.description else "",
            "depends_on": df.depends_on, "read_only": int(df.read_only or 0),
        })
    signer_meta = frappe.get_meta("SC Signer")
    return {
        "doc": doc.as_dict(no_default_fields=True),
        "fields": fields,
        "signer_fields": [{"fieldname": d.fieldname, "fieldtype": d.fieldtype, "label": _(d.label),
                           "options": d.options, "reqd": int(d.reqd or 0)} for d in signer_meta.fields],
        "presets": HOSPITAL_TYPE_PRESETS,
        "has_gl_entries": bool(frappe.db.exists("SC GL Entry", {})),
        "can_write": int(bool(frappe.has_permission(SETTINGS_DT, "write"))),
    }


@frappe.whitelist(methods=["POST"])
def save(values) -> dict:
    """Lưu Settings từ SPA. Validate (BR02–BR04) chạy trong controller."""
    if not _is_editor():
        frappe.throw(_("Không có quyền sửa cấu hình."), frappe.PermissionError)
    values = frappe.parse_json(values) or {}
    doc = frappe.get_doc(SETTINGS_DT)
    meta_fields = {df.fieldname: df for df in doc.meta.fields}
    for k, v in values.items():
        df = meta_fields.get(k)
        if not df or df.fieldtype in ("Section Break", "Column Break", "Tab Break") or df.read_only:
            continue
        if df.fieldtype == "Table":
            doc.set(k, [])
            child_fields = [d.fieldname for d in frappe.get_meta(df.options).fields]
            for row in v or []:
                doc.append(k, {f: row.get(f) for f in child_fields})
        else:
            doc.set(k, v)
    doc.save()
    return {"ok": 1, "modified": str(doc.modified)}
