"""PRINT-CFG — SC Print Template: mẫu in người dùng tự cấu hình; sinh Print Format thật cùng tên."""

import json
import re

import frappe
from frappe import _
from frappe.model.document import Document

from supplycore.utils import print_template as ptl

_JSON_FIELDS = ("header_fields", "columns", "signers")
_ADV_GUARDED = ("html", "mode", "template_name", "doc_type")


class SCPrintTemplate(Document):
    def validate(self):
        self.template_name = (self.template_name or "").strip()
        if not self.template_name:
            frappe.throw(_("Nhập tên mẫu in."))
        if re.match(r"(?i)^PF-\d", self.template_name):
            frappe.throw(_("Tên mẫu tự cấu hình không được bắt đầu bằng \"PF-\" (dành cho mẫu chuẩn)."))
        if re.search(r"[\"'{}<>%\\/]", self.template_name) or len(self.template_name) > 120:
            frappe.throw(_("Tên mẫu in không được chứa các ký tự \" ' {{ }} < > % \\ / và tối đa 120 ký tự."))
        pf_owner = frappe.db.get_value("Print Format", self.template_name, ["name", "standard"], as_dict=True)
        if pf_owner and (pf_owner.standard == "Yes" or not frappe.db.exists(ptl.DT, {"print_format": self.template_name,
                                                                                     "name": self.name})):
            frappe.throw(_("Đã có mẫu in tên \"{0}\" — chọn tên khác.").format(self.template_name))
        meta = frappe.get_meta(self.doc_type)
        if meta.istable or meta.issingle:
            frappe.throw(_("Loại chứng từ {0} không dùng được cho mẫu in.").format(self.doc_type))
        for f in _JSON_FIELDS:
            v = self.get(f)
            if isinstance(v, (list, dict)):
                self.set(f, json.dumps(v, ensure_ascii=False))
            elif v:
                try:
                    json.loads(v)
                except Exception:
                    frappe.throw(_("Dữ liệu cấu hình \"{0}\" không hợp lệ.").format(_(self.meta.get_label(f))))
        if self.font_size and not (6 <= float(self.font_size) <= 30):
            frappe.throw(_("Cỡ chữ phải trong khoảng 6–30."))
        for f in ("margin_top", "margin_right", "margin_bottom", "margin_left"):
            if (self.get(f) or 0) < 0 or (self.get(f) or 0) > 50:
                frappe.throw(_("Lề trang phải trong khoảng 0–50 mm."))
        if not self.enabled:
            self.is_default = 0  # PRINT-CFG: tắt mẫu = khôi phục mẫu chuẩn
        self._check_advanced_rights()
        if self.mode == ptl.MODE_ADV:
            ptl.check_advanced(self.html, self.doc_type)  # PRINT-CFG: chặn lưu mẫu lỗi cú pháp / lỗi chạy thử
        else:
            doc = ptl.sample_doc(self.doc_type)
            if doc:
                try:
                    ptl.render_quick(doc, ptl.cfg_from(self))
                except Exception as e:
                    frappe.throw(_("Mẫu in chưa dựng được với chứng từ {0}: {1}").format(doc.name, str(e)[:300]))

    def _check_advanced_rights(self):
        """PRINT-CFG: chỉ Quản trị hệ thống tạo / sửa mẫu nâng cao (HTML/Jinja). Người khác vẫn bật/tắt, đặt mặc định."""
        if ptl.is_adv_admin():
            return
        before = self.get_doc_before_save()
        was_adv = before and before.mode == ptl.MODE_ADV
        if self.mode == ptl.MODE_ADV or was_adv:
            if self.is_new() or any(self.has_value_changed(f) for f in _ADV_GUARDED):
                frappe.throw(_("Chỉ Quản trị hệ thống (System Manager) được tạo hoặc sửa mẫu in nâng cao (HTML/Jinja)."),
                             frappe.PermissionError)
        elif self.html and (self.is_new() or self.has_value_changed("html")):
            self.html = before.html if before else None  # mẫu nhanh không mang HTML tùy ý của người không phải QT

    def on_update(self):
        ptl.sync_print_format(self)
        if self.is_default:
            for n in frappe.get_all(ptl.DT, filters={"doc_type": self.doc_type, "is_default": 1, "name": ["!=", self.name]},
                                    pluck="name"):
                frappe.db.set_value(ptl.DT, n, "is_default", 0)
        frappe.clear_document_cache(ptl.DT, self.name)

    def on_trash(self):
        pf = self.print_format or self.template_name
        if pf and frappe.db.exists("Print Format", pf) and frappe.db.get_value("Print Format", pf, "standard") == "No":
            frappe.delete_doc("Print Format", pf, ignore_permissions=True, force=True)
