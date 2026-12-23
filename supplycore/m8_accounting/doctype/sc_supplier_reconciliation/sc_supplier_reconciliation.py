"""SC Supplier Reconciliation."""

import frappe
from frappe import _
from frappe.model.document import Document


# UX-V31-D17-01: chỉ hàm gửi link (send_to_supplier) và ghi số dư NCC (apply_supplier_balance) được ghi
RECON_SYSTEM_FIELDS = ("supplier_confirm_source", "supplier_confirmed_on", "confirm_token", "confirm_token_expires", "sent_at")
# UX-R6-R6-G3-02: khóa thêm khi nguồn hiện tại là "NCC qua link"
RECON_SUPPLIER_LINK_FIELDS = ("supplier_closing", "supplier_note")


class SCSupplierReconciliation(Document):
    def validate(self):
        from supplycore.utils.guards import protect_system_fields
        from supplycore.utils.supplier_recon import validate_recon
        protect_system_fields(self, RECON_SYSTEM_FIELDS)  # UX-V31-D17-01
        # UX-R6-R6-G3-02: NCC đã xác nhận qua link thì số dư / ghi chú NCC chỉ ghi qua hàm nghiệp vụ
        # (record_supplier_balance → nguồn mới, hoặc cổng NCC) — không sửa tay mà vẫn giữ nguồn "NCC qua link"
        before = None if self.is_new() else self.get_doc_before_save()
        if before and before.get("supplier_confirm_source") == "NCC qua link":
            protect_system_fields(self, RECON_SUPPLIER_LINK_FIELDS)
        validate_recon(self)

    def before_submit(self):
        from supplycore.utils.supplier_recon import before_submit
        before_submit(self)

    def before_approval_start(self):
        # Không trình KTT ký khi NCC chưa xác nhận / chênh lệch chưa giải thích / BR01.
        # UX-R5-G3-01: Kế toán trình được — quyền ký của KTT chỉ kiểm ở bước chốt (before_submit, khi KTT duyệt bậc cuối)
        from supplycore.utils.supplier_recon import check_ready
        check_ready(self)

    def before_cancel(self):
        from supplycore.utils.supplier_recon import before_cancel
        before_cancel(self)

    def on_trash(self):
        # HDND-D-12: xóa biên bản nháp → xóa cảnh báo (SC Alert) của chính biên bản, không vướng LinkExistsError tiếng Anh
        for a in frappe.get_all("SC Alert", filters={"reference_doctype": self.doctype, "reference_name": self.name}, pluck="name"):
            frappe.delete_doc("SC Alert", a, ignore_permissions=True, force=True)

    @frappe.whitelist()
    def request_sign(self):
        # UX-R4-G3-04: Kế toán chuyển Kế toán trưởng ký chốt
        from supplycore.utils.supplier_recon import request_sign
        return request_sign(self)

    def on_submit(self):
        from supplycore.utils.supplier_recon import on_submit
        on_submit(self)

    def on_cancel(self):
        from supplycore.utils.supplier_recon import on_cancel
        on_cancel(self)

    @frappe.whitelist()
    def recompute(self):
        self.flags.recompute = True
        self.save()

    @frappe.whitelist()
    def send_to_supplier(self):
        from supplycore.utils.supplier_recon import send_to_supplier
        return send_to_supplier(self)

    @frappe.whitelist()
    def record_supplier_balance(self, supplier_closing, source=None, note=None):
        from supplycore.utils.supplier_recon import apply_supplier_balance
        # UX-V31-D17-01: nguồn "NCC qua link" chỉ do cổng NCC ghi (supplier_confirm, khách không đăng nhập)
        if (source or "") not in ("", "Bản ký scan", "Email", "Điện thoại"):
            frappe.throw(_("Nguồn xác nhận không hợp lệ: chọn Bản ký scan, Email hoặc Điện thoại"))
        return apply_supplier_balance(self, supplier_closing, source or "Bản ký scan", note)
