import frappe

DEFAULT_ROLES = [
    # Roles cũ
    "SupplyCore Manager",
    "SupplyCore User",
    "SupplyCore Auditor",
    "Warehouse Officer",
    "QC Officer",
    "Pharmacy Officer",
    "BHYT Officer",
    "Department Requester",
    # Roles URS-aligned (mapping với SC-* code trong tài liệu)
    "SupplyCore Storekeeper",   # SC-STOREKEEPER
    "SupplyCore Ward Staff",    # SC-WARD-STAFF
    "SupplyCore Accountant",    # SC-ACCOUNTANT
    "SupplyCore Executive",     # SC-EXECUTIVE
    "SupplyCore Purchaser",     # SC-PURCHASER
    "SupplyCore Chief Accountant",  # KTT — bảng 0.4 đặc tả; bậc 1 duyệt đề nghị thanh toán (V-03)
    # Các vai trò mới khác của bảng 0.4 (UX-T06)
    "SupplyCore Tender Officer",    # ĐT
    "SupplyCore Council Member",    # HĐ — cấp/thu tự động theo hội đồng hiệu lực (F05)
    "SupplyCore Chemical Safety",   # ATHC
    "SupplyCore Integration",       # TH — tài khoản kỹ thuật HIS, cảm biến
]


def after_install():
    create_default_roles()
    set_time_zone()


def set_time_zone():
    # Frappe để trống time_zone thì lấy Asia/Kolkata → giờ chứng từ lệch 1,5 giờ so với Việt Nam
    if not frappe.db.get_single_value("System Settings", "time_zone"):
        frappe.db.set_single_value("System Settings", "time_zone", "Asia/Ho_Chi_Minh")
    set_vn_formats()


def set_vn_formats():
    # U-05: số "." ngăn nghìn, ngày dd-mm-yyyy cho mọi chuỗi server định dạng (cảnh báo, bản in)
    from supplycore.patches.v0_7.ux07_vn_formats import apply
    apply()
    from supplycore.patches.v0_7.ux_r7_g3_vnd_currency import apply as apply_vnd  # UX-R7-G3-06: tiền tệ VND (₫)
    apply_vnd()


def create_default_roles():
    for role_name in DEFAULT_ROLES:
        if not frappe.db.exists("Role", role_name):
            frappe.get_doc({
                "doctype": "Role",
                "role_name": role_name,
                "desk_access": 1,
            }).insert(ignore_permissions=True)
    frappe.db.commit()
