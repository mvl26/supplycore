"""F11: 6 loại giấy tờ mặc định; chuyển GPKD/GPP/ISO cũ vào bảng giấy tờ; tính trạng thái hồ sơ; chặn đặt hàng
để TẮT trong giai đoạn bổ sung giấy tờ; tài khoản ngân hàng đang dùng coi như đã xác nhận."""

import frappe

TYPES = [
    ("Giấy chứng nhận đăng ký doanh nghiệp", "Tất cả", 1, 0, "Luật Doanh nghiệp 2020"),
    ("Công bố đủ điều kiện mua bán TBYT", "NCC TBYT", 1, 0,
     "NĐ 98/2021/NĐ-CP (sửa bởi NĐ 07/2023, NĐ 04/2025) — mua bán TBYT loại B, C, D"),
    ("Giấy chứng nhận đủ điều kiện kinh doanh hóa chất", "NCC hóa chất", 1, 0,
     "Luật Hóa chất; NĐ 113/2017/NĐ-CP và sửa đổi"),
    ("Giấy ủy quyền của hãng", "NCC TBYT", 0, 1, "Hồ sơ dự thầu, hợp đồng"),
    ("Chứng nhận ISO 13485", "Tất cả", 0, 1, "ISO 13485:2016"),
    ("Giấy phép nhập khẩu", "Hãng nước ngoài", 0, 1, "NĐ 98/2021/NĐ-CP"),
]
LEGACY = [("gpkd_no", "gpkd_attachment", None, "Giấy chứng nhận đăng ký doanh nghiệp"),
          ("gpp_certificate_no", None, "gpp_expiry", "Công bố đủ điều kiện mua bán TBYT"),
          ("iso_certificate_no", "iso_attachment", None, "Chứng nhận ISO 13485")]


def execute():
    for dt in ("sc_supplier_doc_type", "sc_supplier_document", "sc_supplier", "supplycore_settings"):
        frappe.reload_doc("supplycore", "doctype", dt)
    for name, applies, mand, exp, basis in TYPES:
        if not frappe.db.exists("SC Supplier Doc Type", name):
            frappe.get_doc({"doctype": "SC Supplier Doc Type", "doc_type_name": name, "applies_to": applies,
                            "is_mandatory": mand, "has_expiry": exp, "warn_days": 60, "legal_basis": basis}).insert()
    frappe.db.set_single_value("SupplyCore Settings", "require_supplier_docs", 0)
    from supplycore.utils.supplier_docs import compute_status

    for s in frappe.get_all("SC Supplier", fields=["name", "creation", "bank_account_no", "gpkd_no", "gpkd_attachment",
                                                   "gpp_certificate_no", "gpp_expiry", "iso_certificate_no", "iso_attachment"]):
        idx = frappe.db.count("SC Supplier Document", {"parent": s.name}) + 1
        for no_f, att_f, exp_f, dtype in LEGACY:
            if not s.get(no_f) or frappe.db.exists("SC Supplier Document", {"parent": s.name, "doc_type": dtype}):
                continue
            frappe.get_doc({"doctype": "SC Supplier Document", "parent": s.name, "parenttype": "SC Supplier",
                            "parentfield": "supplier_documents", "idx": idx, "doc_type": dtype, "doc_no": s.get(no_f),
                            # UX-V10-08: hồ sơ cũ không có ngày cấp — để trống (trước đây lấy ngày tạo NCC → hết hạn trước ngày cấp)
                            "issue_date": None, "expiry_date": s.get(exp_f) if exp_f else None,
                            "attachment": s.get(att_f) if att_f else None, "verify_status": "Chờ xác minh",
                            "uploaded_by": "Administrator"}).db_insert()
            idx += 1
        sup = frappe.get_doc("SC Supplier", s.name)
        status, blocked, missing = compute_status(sup)
        frappe.db.set_value("SC Supplier", s.name, {"sc_doc_status": status, "sc_is_blocked": blocked,
                                                    "sc_doc_missing": ", ".join(missing),
                                                    "bank_verified": 1 if s.bank_account_no else 0}, update_modified=False)
