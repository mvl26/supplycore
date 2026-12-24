"""PRINT-CFG — SC Print Template: mẫu in người dùng tự cấu hình; sinh Print Format thật cùng tên."""

import json
import re

import frappe
from frappe import _
from frappe.model.document import Document

from supplycore.utils import print_template as ptl

_JSON_FIELDS = ("header_fields", "columns", "signers")
_ADV_GUARDED = ("html", "mode", "template_name", "doc_type", "enabled")  # UX-R12-G4-06: Quản lý không tắt/bật mẫu nâng cao


def _canon(v):
    """UX-R12-G2-07: dạng so sánh của JSON cấu hình — bỏ khóa rỗng / 0, không phụ thuộc khoảng trắng, thứ tự khóa."""
    def norm(x):
        if isinstance(x, dict):
            return {k: norm(y) for k, y in x.items() if y not in (None, "", 0, False, [], {})}
        if isinstance(x, list):
            return [norm(y) for y in x]
        return x
    try:
        return json.dumps(norm(json.loads(v) if isinstance(v, str) else (v or [])), sort_keys=True, ensure_ascii=False)
    except Exception:
        return v


class SCPrintTemplate(Document):
    def validate(self):
        self.template_name = (self.template_name or "").strip()
        if not self.template_name:
            frappe.throw(_("Nhập tên mẫu in."))
        if re.match(r"(?i)^PF-\d", self.template_name):
            frappe.throw(_("Tên mẫu tự cấu hình không được bắt đầu bằng \"PF-\" (dành cho mẫu chuẩn)."))
        if re.search(r"[\"'{}<>%\\/]", self.template_name) or len(self.template_name) > 120:
            # UX-R12-G4-04: chuỗi không qua .format() → viết "{ }" (trước đây hiện "{{ }}")
            frappe.throw(_("Tên mẫu in không được chứa các ký tự \" ' { } < > % \\ / và tối đa 120 ký tự."))
        pf_owner = frappe.db.get_value("Print Format", self.template_name, ["name", "standard"], as_dict=True)
        if pf_owner and (pf_owner.standard == "Yes" or not frappe.db.exists(ptl.DT, {"print_format": self.template_name,
                                                                                     "name": self.name})):
            frappe.throw(_("Đã có mẫu in tên \"{0}\" — chọn tên khác.").format(self.template_name))
        meta = frappe.get_meta(self.doc_type)
        if meta.istable or meta.issingle:
            frappe.throw(_("Loại chứng từ {0} không dùng được cho mẫu in.").format(ptl._dt_vi(self.doc_type)))  # UX-R13-G4-06
        for f in _JSON_FIELDS:
            v = self.get(f)
            if isinstance(v, (list, dict)):
                self.set(f, json.dumps(v, ensure_ascii=False))
            elif v:
                try:
                    json.loads(v)
                except Exception:
                    frappe.throw(_("Dữ liệu cấu hình \"{0}\" không hợp lệ.").format(_(self.meta.get_label(f))))
        # UX-R13-G4-06: cỡ chữ không phải số (vd "12;}</style>…") → câu báo tiếng Việt, không lỗi Python thô
        if self.font_size not in (None, ""):
            try:
                fs = float(str(self.font_size).strip().replace(",", "."))
            except (TypeError, ValueError):
                fs = None
            if fs is None or fs != fs or not (6 <= fs <= 30):
                frappe.throw(_("Cỡ chữ phải là số từ 6 đến 30."), title=_("Cỡ chữ không hợp lệ"))
            self.font_size = fs
        for f in ("margin_top", "margin_right", "margin_bottom", "margin_left"):
            if (self.get(f) or 0) < 0 or (self.get(f) or 0) > 50:
                frappe.throw(_("Lề trang phải trong khoảng 0–50 mm."))
        if not self.enabled:
            self.is_default = 0  # PRINT-CFG: tắt mẫu = khôi phục mẫu chuẩn
        self._check_advanced_rights()
        ptl.clean_condition(self)  # UX-R12-G2-02: điều kiện áp dụng theo trường lựa chọn (entry_type…)
        if self.mode == ptl.MODE_ADV:
            # UX-R12-G4-01: kiểm danh sách chặn + chạy thử trong sandbox riêng (không còn module frappe thật)
            ptl.check_advanced(self.html, self.doc_type)
        else:
            ptl.clean_quick_config(self)  # UX-R12-G4-02/04: kiểm giá trị cho phép (căn lề, độ rộng, trường có thật, ≤ 6 ô ký)
            self._keep_unchanged_json()  # UX-R12-G2-07
            doc = ptl.sample_doc(self.doc_type)
            if doc:
                try:
                    ptl.render_quick(doc, ptl.cfg_from(self))
                except Exception as e:
                    frappe.throw(_("Mẫu in chưa dựng được với chứng từ {0}: {1}").format(doc.name, ptl.render_error_vi(e)))  # UX-R13-G3-02

    def _keep_unchanged_json(self):
        """UX-R12-G2-07: clean_quick_config ghi lại JSON chuẩn hóa (thêm khóa mặc định, đổi khoảng trắng) → bấm Tắt / Bật
        cũng bị lịch sử ghi "header_fields, columns" như có sửa. Nội dung không đổi (bỏ khóa rỗng) → giữ nguyên chuỗi cũ."""
        before = self.get_doc_before_save()
        if not before:
            return
        for f in _JSON_FIELDS:
            old, new = before.get(f), self.get(f)
            if old != new and _canon(old) == _canon(new):
                self.set(f, old)

    def _check_advanced_rights(self):
        """PRINT-CFG: chỉ Quản trị hệ thống tạo / sửa mẫu nâng cao (HTML/Jinja). Người khác vẫn bật/tắt, đặt mặc định."""
        if ptl.is_adv_admin():
            return
        before = self.get_doc_before_save()
        was_adv = before and before.mode == ptl.MODE_ADV
        if self.mode == ptl.MODE_ADV or was_adv:
            # UX-R12-G4-06: người không phải QT chỉ được đặt / bỏ mặc định mẫu nâng cao — không sửa, tắt/bật, xóa
            changed = [df.fieldname for df in self.meta.fields if df.fieldname not in ("is_default", "print_format")
                       and self.has_value_changed(df.fieldname)]
            if self.is_new() or changed or any(self.has_value_changed(f) for f in _ADV_GUARDED):
                frappe.throw(_("Chỉ Quản trị hệ thống (System Manager) được tạo hoặc sửa mẫu in nâng cao (HTML/Jinja)."),
                             frappe.PermissionError)
        elif self.html and (self.is_new() or self.has_value_changed("html")):
            self.html = before.html if before else None  # mẫu nhanh không mang HTML tùy ý của người không phải QT

    def on_update(self):
        ptl.sync_print_format(self)
        if self.is_default:
            # UX-R12-G2-02: mỗi điều kiện áp dụng (vd phiếu xuất / phiếu chuyển) có mặc định riêng — chỉ bỏ mặc định của
            # mẫu cùng loại chứng từ mà điều kiện chồng lấn (cùng không điều kiện, hoặc cùng trường và chung giá trị)
            for n in ptl.overlapping_defaults(self):
                frappe.db.set_value(ptl.DT, n, "is_default", 0)
        frappe.clear_document_cache(ptl.DT, self.name)

    def on_trash(self):
        # UX-R12-G4-06: mẫu nâng cao chỉ Quản trị hệ thống xóa được
        if self.mode == ptl.MODE_ADV and not ptl.is_adv_admin():
            frappe.throw(_("Chỉ Quản trị hệ thống (System Manager) được xóa mẫu in nâng cao."), frappe.PermissionError)
        pf = self.print_format or self.template_name
        if pf and frappe.db.exists("Print Format", pf) and frappe.db.get_value("Print Format", pf, "standard") == "No":
            frappe.delete_doc("Print Format", pf, ignore_permissions=True, force=True)
