"""SupplyCore — Quản lý người dùng & phân quyền.

API path: supplycore.api.users.*

- list_roles()        — danh sách role có hướng dẫn (chức năng + giới hạn) tiếng Việt
- list_users()        — bảng user hệ thống + role + trạng thái
- get_user(name)      — chi tiết 1 user (cho form sửa)
- create_user(...)    — tạo user mới + gán role
- update_user_roles() — set lại danh sách role của 1 user
- set_user_enabled()  — bật/tắt user
- reset_password()    — gửi link đặt lại mật khẩu

Quyền gọi: xem danh sách, gán phạm vi — "System Manager" hoặc "SupplyCore Manager";
tạo user, đổi vai trò, bật/tắt, đặt lại mật khẩu — chỉ "System Manager" (UX-V21-04).
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint
from frappe.utils.password import update_password


def _require_system_manager(target=None):
    """UX-V21-04 (F02): tạo user, đổi vai trò, bật/tắt, đặt lại mật khẩu chỉ System Manager.
    SupplyCore Manager chỉ xem danh sách và gán phạm vi kho / khoa. Không ai tự đổi vai trò của chính mình."""
    if "System Manager" not in set(frappe.get_roles()):
        frappe.throw(_("Chỉ Quản trị hệ thống (System Manager) được tạo user, đổi vai trò, bật/tắt tài khoản. "
                       "Quản lý chỉ gán phạm vi kho, khoa."), frappe.PermissionError)
    if target and target == frappe.session.user and frappe.session.user != "Administrator":
        frappe.throw(_("Không tự đổi vai trò hoặc trạng thái tài khoản của chính mình"), frappe.PermissionError)


# ---------------------------------------------------------------------------
# Role guide — chức năng + giới hạn cho người phân quyền
# ---------------------------------------------------------------------------

# vn_name = tên hiển thị tiếng Việt
# scope = phạm vi hoạt động chính
# duties = chức năng được làm (bullets)
# limits = giới hạn / điều cấm (bullets)
# modules = các module dùng nhiều
# danger_level = "high" hiện badge đỏ (System Manager etc.), "medium" vàng, "low" xanh
ROLE_GUIDE: dict[str, dict] = {
    "System Manager": {
        "vn_name": "Quản trị hệ thống (siêu quyền)",
        "scope": "Toàn bộ hệ thống",
        "duties": [
            "Tạo / sửa / xoá mọi loại chứng từ, người dùng, vai trò",
            "Cấu hình hệ thống, cấu hình kỹ thuật",
            "Truy cập tất cả dữ liệu, không bị lọc",
        ],
        "limits": [
            "⚠ Cấp tối cao — chỉ quản trị CNTT mới được gán",
            "Mọi thao tác được ghi đầy đủ trong nhật ký thao tác",
            "Không có giới hạn nào về dữ liệu — gán cho sai người = mất kiểm soát",
        ],
        "modules": ["ALL"],
        "danger_level": "high",
    },
    "SupplyCore Manager": {
        "vn_name": "Quản lý hệ thống SupplyCore",
        "scope": "Toàn bộ 11 phân hệ SupplyCore",
        "duties": [
            "Duyệt hợp đồng khung, đơn mua giá trị lớn",
            "Cấu hình quy tắc cảnh báo, hết hạn trước xuất trước, xếp kệ, BHYT",
            "Xem bảng điều hành và mọi báo cáo chỉ số",
            "Quản lý người dùng + phân quyền cấp module",
        ],
        "limits": [
            "Không thay thế vai Quản trị hệ thống",
            "Không trực tiếp sửa sổ kho/bút toán — chỉ qua chứng từ",
            "Mọi hành động duyệt được ghi audit",
        ],
        "modules": ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9", "M10", "M11"],
        "danger_level": "medium",
    },
    "SupplyCore User": {
        "vn_name": "Người dùng SupplyCore (cơ bản)",
        "scope": "Đọc dữ liệu chung + thao tác nghiệp vụ cơ bản",
        "duties": [
            "Đọc danh sách vật tư, NCC, kho, bệnh nhân",
            "Tạo / sửa các phiếu nghiệp vụ dạng nháp",
            "Xem báo cáo cá nhân",
        ],
        "limits": [
            "Không duyệt/ghi sổ hợp đồng, đơn mua, hóa đơn",
            "Không cấu hình quy tắc cảnh báo",
            "Không quản lý người dùng khác",
        ],
        "modules": ["M0", "M3", "M4", "M6"],
        "danger_level": "low",
    },
    "SupplyCore Auditor": {
        "vn_name": "Kiểm toán SupplyCore",
        "scope": "Chỉ đọc — toàn bộ dữ liệu lịch sử",
        "duties": [
            "Xem mọi loại chứng từ + nhật ký thao tác",
            "Xuất báo cáo, dữ liệu lịch sử",
            "Đánh giá tuân thủ, lập biên bản kiểm tra",
        ],
        "limits": [
            "🛡 KHÔNG được tạo / sửa / xoá bất kỳ bản ghi nào",
            "Không ghi sổ / hủy / sửa đổi",
            "Phù hợp cho kiểm toán nội bộ hoặc thanh tra",
        ],
        "modules": ["M1", "M2", "M3", "M8", "M9", "M10", "M11"],
        "danger_level": "low",
    },
    "SupplyCore Storekeeper": {
        "vn_name": "Thủ kho",
        "scope": "Nhập, Kho, hết hạn trước xuất trước, Chuyển kho",
        "duties": [
            "Tạo Phiếu nhập  từ đơn mua",
            "Xếp hàng lên kệ , phân vị trí kệ",
            "Tạo / ghi sổ Phiếu chuyển kho ",
            "Truy cập tồn kho tất cả kho được gán",
        ],
        "limits": [
            "Không tạo / sửa vật tư, NCC, bệnh nhân",
            "Không duyệt đơn mua, hợp đồng",
            "Không đụng vào kế toán / cấp phát cho bệnh nhân",
            "Bị lọc theo kho được gán ",
        ],
        "modules": ["M3", "M4", "M5", "M6", "M9"],
        "danger_level": "low",
    },
    "SupplyCore Ward Staff": {
        "vn_name": "Nhân viên khoa lâm sàng",
        "scope": "Cấp phát, đọc tồn kho kho khoa",
        "duties": [
            "Tạo yêu cầu cấp phát cho khoa",
            "Ghi nhận cấp phát cho bệnh nhân",
            "Đọc tồn kho khoa, lịch sử cấp phát",
        ],
        "limits": [
            "Chỉ truy cập kho thuộc khoa được gán",
            "Không cấu hình mã BHYT / tỷ lệ thanh toán",
            "Không duyệt phiếu khác khoa",
            "Không truy cập hợp đồng, mua hàng, kế toán",
        ],
        "modules": ["M7"],
        "danger_level": "low",
    },
    "SupplyCore Accountant": {
        "vn_name": "Kế toán",
        "scope": "Kế toán, hợp đồng, đọc đơn mua",
        "duties": [
            "Tạo / ghi sổ Hoá đơn mua , phiếu chi",
            "Đối soát đối chiếu ba chiều (đơn mua – phiếu nhập – hóa đơn)",
            "Truy cập bút toán, sổ kế toán",
            "Đọc hợp đồng khung để khớp giá",
        ],
        "limits": [
            "Không trực tiếp sửa sổ kho — chỉ qua chứng từ",
            "Không thay đổi danh mục vật tư / NCC",
            "Payment > 50tr cần duyệt thêm bởi Trưởng phòng",
            "Không cấp phát BN, không kiểm kê",
        ],
        "modules": ["M8", "M1"],
        "danger_level": "medium",
    },
    "SupplyCore Executive": {
        "vn_name": "Lãnh đạo / Phê duyệt cấp cao",
        "scope": "Bảng điều hành, duyệt phiếu giá trị lớn",
        "duties": [
            "Duyệt cấp 2 cho hợp đồng / đơn mua giá trị lớn",
            "Xem bảng chỉ số tổng hợp toàn bệnh viện",
            "Đọc báo cáo điều hành",
        ],
        "limits": [
            "Không tạo phiếu nghiệp vụ trực tiếp",
            "Chỉ duyệt khi có đề xuất từ Trưởng phòng",
            "Không truy cập chi tiết cấp phát BN",
        ],
        "modules": ["M1", "M2", "M11"],
        "danger_level": "medium",
    },
    "SupplyCore Purchaser": {
        "vn_name": "Cán bộ mua hàng",
        "scope": "Lập kế hoạch & mua, đọc hợp đồng",
        "duties": [
            "Tạo dự trù / yêu cầu vật tư, đơn mua",
            "Gửi đơn mua cho NCC (Gửi NCC)",
            "Đọc hợp đồng khung để khớp giá + giá trị còn lại",
            "Theo dõi tình trạng đơn mua",
        ],
        "limits": [
            "Không ghi sổ đơn mua > ngưỡng giá trị (cần Trưởng phòng)",
            "Không sửa hợp đồng khung đã duyệt",
            "Không cấp phát / kiểm kê / kế toán",
        ],
        "modules": ["M2", "M1"],
        "danger_level": "low",
    },
    "Warehouse Officer": {
        "vn_name": "Phụ trách kho (vận hành)",
        "scope": "Quản lý kho, chuyển kho, hỗ trợ nhập hàng",
        "duties": [
            "Quản lý vị trí kệ, quy tắc xếp kệ",
            "Phối hợp với Thủ kho khi nhập / chuyển kho",
            "Đọc tồn kho tức thời",
        ],
        "limits": [
            "Không tạo vật tư / NCC mới",
            "Không duyệt đơn mua / hóa đơn",
            "Bị lọc theo kho được gán",
        ],
        "modules": ["M3", "M4", "M5", "M6"],
        "danger_level": "low",
    },
    "QC Officer": {
        "vn_name": "KCS (kiểm tra chất lượng)",
        "scope": "Phiếu KCS, biệt trữ lô",
        "duties": [
            "Lấy mẫu, ghi kết quả phiếu KCS cho lô nhập kho",
            "Quyết định Đạt / Không đạt / Đạt có điều kiện",
            "Khóa lô không đạt",
        ],
        "limits": [
            "Không sửa kết quả KCS đã kết luận (Trưởng phòng mới sửa đổi được)",
            "Không cấp phát / chuyển kho",
            "Không truy cập kế toán",
        ],
        "modules": ["M3", "M4", "M5"],
        "danger_level": "low",
    },
    "Pharmacy Officer": {
        "vn_name": "Cán bộ dược",
        "scope": "Cấp phát, hết hạn trước xuất trước, đọc nhập / kho",
        "duties": [
            "Cấp phát thuốc theo hết hạn trước xuất trước",
            "Theo dõi BHYT đề nghị thanh toán BHYT, hạn dùng",
            "Phối hợp cấp phát cho khoa",
        ],
        "limits": [
            "Không tạo vật tư mới",
            "Không kế toán",
            "Tuân thủ hết hạn trước xuất trước bắt buộc, không skip lô gần hết hạn",
        ],
        "modules": ["M5", "M7"],
        "danger_level": "low",
    },
    "BHYT Officer": {
        "vn_name": "Cán bộ BHYT",
        "scope": "Cấu hình mã BHYT, kiểm soát đề nghị thanh toán BHYT",
        "duties": [
            "Cập nhật bảng giá BHYT (cấu hình mã BHYT)",
            "Audit BHYT đề nghị thanh toán BHYT, đối chiếu N01–N09",
            "Phối hợp với Dược về thuốc BHYT",
        ],
        "limits": [
            "Không cấp phát trực tiếp",
            "Thay đổi tỷ lệ BHYT phải ghi sổ + audit",
        ],
        "modules": ["M0", "M7"],
        "danger_level": "medium",
    },
    "Department Requester": {
        "vn_name": "Người yêu cầu (khoa/phòng)",
        "scope": "Tạo yêu cầu — không duyệt",
        "duties": [
            "Tạo dự trù / yêu cầu vật tư từ phòng/khoa",
            "Tạo yêu cầu chuyển kho liên khoa",
            "Đọc tình trạng yêu cầu của mình",
        ],
        "limits": [
            "Không duyệt yêu cầu của khoa khác",
            "Không truy cập kho ngoài khoa của mình",
            "Không cấu hình hệ thống",
        ],
        "modules": ["M2", "M6"],
        "danger_level": "low",
    },
    "SupplyCore Chief Accountant": {
        "vn_name": "Kế toán trưởng (KTT)",
        "scope": "Toàn bộ chứng từ kế toán vật tư, công nợ, thanh toán",
        "duties": [
            "Duyệt bậc 1 đề nghị thanh toán trước Giám đốc",
            "Ký biên bản đối chiếu công nợ NCC",
            "Mọi quyền của Kế toán: hóa đơn, phiếu chi, xuất bút toán",
        ],
        "limits": [
            "Không nhập / xuất kho",
            "Không tự duyệt chứng từ mình lập",
        ],
        "modules": ["M8", "M10"],
        "danger_level": "medium",
    },
    "SupplyCore Tender Officer": {
        "vn_name": "Tổ đấu thầu / phòng Kế hoạch (ĐT)",
        "scope": "Kế hoạch lựa chọn nhà thầu, gói thầu, kết quả trúng thầu, hợp đồng khung",
        "duties": [
            "Lập kế hoạch lựa chọn nhà thầu, gói thầu",
            "Nhập kết quả lựa chọn nhà thầu, lập hợp đồng khung và phụ lục",
        ],
        "limits": [
            "Không đặt hàng, không nhập kho",
            "Kế hoạch và hợp đồng phải qua duyệt F03",
        ],
        "modules": ["M1"],
        "danger_level": "low",
    },
    "SupplyCore Council Member": {
        "vn_name": "Thành viên hội đồng (HĐ)",
        "scope": "Biên bản kiểm nhập, kiểm kê, hủy của hội đồng mình tham gia",
        "duties": [
            "Xác nhận / bảo lưu ý kiến trên biên bản",
        ],
        "limits": [
            "Vai trò cấp và thu TỰ ĐỘNG theo hội đồng đang hiệu lực — không gán tay",
            "Chỉ thấy biên bản của hội đồng mình",
        ],
        "modules": ["M3", "M9"],
        "danger_level": "low",
    },
    "SupplyCore Chemical Safety": {
        "vn_name": "An toàn hóa chất (ATHC)",
        "scope": "Danh mục hóa chất, SDS, GHS, ngưỡng tồn trữ, sự cố hóa chất",
        "duties": [
            "Khai báo CAS, phân loại GHS, từ cảnh báo, SDS khi duyệt mã hóa chất",
            "Cập nhật danh mục kiểm soát và ngưỡng theo văn bản (danh mục theo văn bản)",
            "Theo dõi R-11 Sổ hóa chất, R-12 Tồn trữ so với ngưỡng; xử lý sự cố",
        ],
        "limits": [
            "Không nhập / xuất kho",
            "Không duyệt mua sắm, không kế toán",
        ],
        "modules": ["M0", "M4"],
        "danger_level": "low",
    },
    "SupplyCore Item Master": {  # UX-V24-03: vai trò có trong hệ thống nhưng trước đây không gán được ở màn này
        "vn_name": "Chuyên viên chuẩn hóa danh mục",
        "scope": "Danh mục vật tư, hóa chất",
        "duties": [
            "Chuẩn hóa đề nghị mã vật tư mới, kiểm tra trùng",
            "Cập nhật thông tin danh mục: quy cách, đơn vị tính, nhóm, mã BHYT",
        ],
        "limits": [
            "Không duyệt mã mới (hội đồng quyết định)",
            "Không lập chứng từ mua, nhập, xuất",
        ],
        "modules": ["M0"],
        "danger_level": "low",
    },
    "SupplyCore Integration": {
        "vn_name": "Tài khoản kỹ thuật tích hợp (TH)",
        "scope": "API cho HIS, cảm biến nhiệt độ",
        "duties": [
            "Gửi tiêu hao theo lượt khám từ HIS, số đo nhiệt độ từ cảm biến",
        ],
        "limits": [
            "Chỉ dùng API key/secret, không đăng nhập giao diện",
            "Không gán cho người dùng thật",
        ],
        "modules": ["M7", "M4"],
        "danger_level": "medium",
    },
}


# ---------------------------------------------------------------------------
# Permission gate
# ---------------------------------------------------------------------------

def _require_user_admin():
    """Chỉ System Manager hoặc SupplyCore Manager mới được dùng API user-mgmt."""
    user_roles = set(frappe.get_roles())
    if "System Manager" in user_roles or "SupplyCore Manager" in user_roles:
        return
    frappe.throw(_("Chỉ System Manager hoặc SupplyCore Manager mới được quản lý user"),
                 frappe.PermissionError)


# ---------------------------------------------------------------------------
# Role guide
# ---------------------------------------------------------------------------

@frappe.whitelist()
def list_roles() -> list[dict]:
    """Trả role guide. UI render checkboxes + giải thích."""
    _require_user_admin()
    out = []
    for role_name, g in ROLE_GUIDE.items():
        exists = bool(frappe.db.exists("Role", role_name))
        out.append({
            "role": role_name,
            "vn_name": g["vn_name"],
            "scope": g["scope"],
            "duties": g["duties"],
            "limits": g["limits"],
            "modules": g["modules"],
            "danger_level": g["danger_level"],
            "available": int(exists),
        })
    return out


# ---------------------------------------------------------------------------
# List + get user
# ---------------------------------------------------------------------------

def _user_to_row(u: dict) -> dict:
    roles = frappe.db.sql("""
        SELECT role FROM `tabHas Role`
        WHERE parent = %s AND parenttype = 'User'
        ORDER BY role
    """, u["name"], as_dict=True)
    return {
        "name": u["name"],
        "email": u.get("email") or u["name"],
        "full_name": u.get("full_name") or "",
        "enabled": int(u.get("enabled") or 0),
        "user_type": u.get("user_type") or "",
        "last_login": u.get("last_login"),
        "creation": u.get("creation"),
        "roles": [r["role"] for r in roles],
        "sc_roles": [r["role"] for r in roles if r["role"] in ROLE_GUIDE],
        "scope": _scope_label(u["name"]),
    }


# ---------------------------------------------------------------------------
# F02: Phạm vi kho / khoa / nhóm hàng (SC User Scope)
# ---------------------------------------------------------------------------
SCOPE_DT = "SC User Scope"


def _scope_label(user: str) -> str:
    """Tóm tắt phạm vi cho cột "Phạm vi" trên danh sách user."""
    if user == "Administrator":
        return "Toàn quyền"
    if not frappe.db.exists(SCOPE_DT, user):
        return "Chưa gán"
    s = frappe.db.get_value(SCOPE_DT, user, ["all_warehouses", "all_departments", "valid_to"], as_dict=True)
    nw = frappe.db.count("SC User Scope Warehouse", {"parent": user, "parenttype": SCOPE_DT})
    nd = frappe.db.count("SC User Scope Department", {"parent": user, "parenttype": SCOPE_DT})
    wh = "mọi kho" if s.all_warehouses else f"{nw} kho"
    dp = "mọi khoa" if s.all_departments else f"{nd} khoa"
    out = f"{wh} · {dp}"
    if s.valid_to:
        out += f" · đến {frappe.utils.formatdate(s.valid_to, 'dd/MM/yyyy')}"
    return out


@frappe.whitelist()
def scope_options() -> dict:
    """Danh sách kho, khoa, nhóm hàng để chọn phạm vi."""
    _require_user_admin()
    return {
        "warehouses": frappe.get_all("SC Warehouse", filters={"is_group": 0, "disabled": 0},
                                     fields=["name", "warehouse_name", "warehouse_type", "department"],
                                     order_by="warehouse_name asc"),
        "departments": frappe.get_all("SC Department", filters={"disabled": 0} if frappe.get_meta("SC Department").has_field("disabled") else {},
                                      fields=["name"], order_by="name asc"),
        "item_groups": frappe.get_all("SC Item Group", fields=["name", "is_group"], order_by="lft asc"
                                      if frappe.get_meta("SC Item Group").has_field("lft") else "name asc"),
    }


@frappe.whitelist()
def get_scope(name: str) -> dict:
    _require_user_admin()
    if not frappe.db.exists(SCOPE_DT, name):
        from supplycore.utils.scope import ALL_SCOPE_DEFAULT_ROLES

        default_all = int(bool(set(frappe.get_roles(name)) & ALL_SCOPE_DEFAULT_ROLES))  # BR05
        return {"exists": 0, "user": name, "all_warehouses": default_all, "all_departments": default_all,
                "warehouses": [], "departments": [], "approval_item_groups": [], "valid_from": None, "valid_to": None}
    d = frappe.get_doc(SCOPE_DT, name)
    return {
        "exists": 1, "user": name,
        "all_warehouses": d.all_warehouses, "all_departments": d.all_departments,
        "warehouses": [r.warehouse for r in d.warehouses], "departments": [r.department for r in d.departments],
        "approval_item_groups": [r.item_group for r in d.approval_item_groups],
        "valid_from": d.valid_from, "valid_to": d.valid_to,
        "synced_at": d.synced_at, "synced_summary": d.synced_summary,
    }


@frappe.whitelist(methods=["POST"])
def save_scope(name: str, scope) -> dict:
    """Lưu SC User Scope → controller đồng bộ User Permission + xóa cache quyền."""
    _require_user_admin()
    if name == frappe.session.user and frappe.session.user != "Administrator":
        frappe.throw(_("Không tự gán phạm vi cho chính mình"), frappe.PermissionError)  # UX-V21-04
    scope = frappe.parse_json(scope) or {}
    if not frappe.db.exists("User", name):
        frappe.throw(_("User không tồn tại"))
    # UX-D5-06: chỉ Quản trị hệ thống sửa phạm vi của quản trị / Trưởng phòng VT / Giám đốc
    me = frappe.session.user
    if me != "Administrator" and "System Manager" not in frappe.get_roles(me):
        if name == "Administrator" or {"System Manager", "SupplyCore Manager", "SupplyCore Executive"} & set(frappe.get_roles(name)):
            frappe.throw(_("Chỉ Quản trị hệ thống sửa phạm vi dữ liệu của tài khoản quản trị / Trưởng phòng VT / Giám đốc"),
                         frappe.PermissionError)
    doc = frappe.get_doc(SCOPE_DT, name) if frappe.db.exists(SCOPE_DT, name) else frappe.new_doc(SCOPE_DT)
    doc.user = name
    doc.all_warehouses = cint(scope.get("all_warehouses"))
    doc.all_departments = cint(scope.get("all_departments"))
    doc.valid_from = scope.get("valid_from") or None
    doc.valid_to = scope.get("valid_to") or None
    doc.set("warehouses", [{"warehouse": w} for w in scope.get("warehouses") or []])
    doc.set("departments", [{"department": d} for d in scope.get("departments") or []])
    doc.set("approval_item_groups", [{"item_group": g} for g in scope.get("approval_item_groups") or []])
    doc.save()
    return get_scope(name)


@frappe.whitelist()
def my_scope() -> dict:
    """Mọi người: xem phạm vi của mình."""
    from supplycore.utils.scope import user_scope_summary

    out = user_scope_summary()
    out["label"] = _scope_label(frappe.session.user)
    return out


@frappe.whitelist()
def list_users(search: str = "", limit: int = 100, only_supplycore: int = 1) -> list[dict]:
    _require_user_admin()
    conds = ["u.user_type != 'Website User'"]
    params: dict = {}
    if search:
        conds.append("(u.name LIKE %(q)s OR u.full_name LIKE %(q)s OR u.email LIKE %(q)s)")
        params["q"] = f"%{search}%"
    if cint(only_supplycore):
        # Chỉ user có ít nhất 1 role thuộc ROLE_GUIDE (hoặc Administrator)
        # UX-V24-03: tham số đặt tên (trước đây trộn %s với %(q)s → "format requires a mapping" khi tìm)
        params["sc_roles"] = tuple(ROLE_GUIDE.keys())
        conds.append("""(u.name = 'Administrator' OR EXISTS (
            SELECT 1 FROM `tabHas Role` hr
            WHERE hr.parent = u.name AND hr.parenttype = 'User'
              AND hr.role IN %(sc_roles)s))""")

    sql = f"""
        SELECT u.name, u.email, u.full_name, u.enabled, u.user_type,
               u.last_login, u.creation
        FROM `tabUser` u
        WHERE {' AND '.join(conds)}
        ORDER BY u.enabled DESC, u.creation DESC
        LIMIT {cint(limit) or 100}
    """
    rows = frappe.db.sql(sql, params, as_dict=True)
    return [_user_to_row(r) for r in rows]


@frappe.whitelist()
def get_user(name: str) -> dict:
    _require_user_admin()
    if not frappe.db.exists("User", name):
        frappe.throw(_("User không tồn tại"))
    u = frappe.db.get_value("User", name,
        ["name", "email", "full_name", "enabled", "user_type", "last_login", "creation"],
        as_dict=True)
    return _user_to_row(u)


# ---------------------------------------------------------------------------
# Create / update
# ---------------------------------------------------------------------------

@frappe.whitelist()
def create_user(email: str, full_name: str, roles=None,
                 password: str = "", send_welcome: int | str = 0,
                 user_type: str = "System User") -> dict:
    """Tạo user mới + gán role."""
    _require_system_manager()
    if not email or "@" not in email:
        frappe.throw(_("Email không hợp lệ"))
    if frappe.db.exists("User", email):
        frappe.throw(_("Email {0} đã tồn tại").format(email))

    if isinstance(roles, str):
        import json
        roles = json.loads(roles)
    roles = roles or []
    # Lọc role không hợp lệ
    valid = [r for r in roles if frappe.db.exists("Role", r)]
    invalid = [r for r in roles if r not in valid]
    if invalid:
        frappe.msgprint(_("Bỏ qua role không tồn tại: {0}").format(", ".join(invalid)))

    # BUG-008: tách full_name → first_name + last_name (+ middle_name nếu có)
    # vì Frappe User auto-compute full_name = first + middle + last; chỉ set
    # first_name = bị mất phần còn lại (vd "Nguyễn Thị Thu Hương" → "Nguyễn").
    parts = (full_name or email.split("@")[0]).strip().split()
    if len(parts) >= 3:
        first, middle, last = parts[0], " ".join(parts[1:-1]), parts[-1]
    elif len(parts) == 2:
        first, middle, last = parts[0], "", parts[1]
    else:
        first, middle, last = parts[0] if parts else email.split("@")[0], "", ""

    doc = frappe.get_doc({
        "doctype": "User",
        "email": email,
        "first_name": first,
        "middle_name": middle,
        "last_name": last,
        "send_welcome_email": cint(send_welcome),
        "user_type": user_type,
        "enabled": 1,
        "roles": [{"role": r} for r in valid],
    })
    doc.insert(ignore_permissions=False)
    if password:
        update_password(email, password)
    frappe.db.commit()
    return _user_to_row({
        "name": doc.name, "email": doc.email, "full_name": doc.full_name,
        "enabled": 1, "user_type": doc.user_type,
        "last_login": None, "creation": doc.creation,
    })


@frappe.whitelist()
def update_user_roles(name: str, roles=None) -> dict:
    """Set lại toàn bộ SupplyCore roles của user (giữ nguyên các role khác)."""
    _require_system_manager(name)
    if not frappe.db.exists("User", name):
        frappe.throw(_("User không tồn tại"))
    if name == "Administrator":
        frappe.throw(_("Không được sửa role của Administrator qua giao diện này"))

    if isinstance(roles, str):
        import json
        roles = json.loads(roles)
    target_sc = set(r for r in (roles or []) if r in ROLE_GUIDE)

    doc = frappe.get_doc("User", name)
    # Lấy role hiện tại không nằm trong ROLE_GUIDE → giữ nguyên
    non_sc = [r.role for r in doc.roles if r.role not in ROLE_GUIDE]
    new_role_list = sorted(set(non_sc) | target_sc)
    # Xoá toàn bộ + add lại theo new_role_list
    doc.set("roles", [])
    for r in new_role_list:
        if frappe.db.exists("Role", r):
            doc.append("roles", {"role": r})
    doc.save(ignore_permissions=False)
    frappe.db.commit()
    return _user_to_row({
        "name": doc.name, "email": doc.email, "full_name": doc.full_name,
        "enabled": doc.enabled, "user_type": doc.user_type,
        "last_login": doc.last_login, "creation": doc.creation,
    })


@frappe.whitelist()
def set_user_enabled(name: str, enabled: int | str) -> dict:
    _require_system_manager(name)
    if not frappe.db.exists("User", name):
        frappe.throw(_("User không tồn tại"))
    if name == "Administrator":
        frappe.throw(_("Không được vô hiệu hoá Administrator"))
    doc = frappe.get_doc("User", name)
    doc.enabled = cint(enabled)
    doc.save(ignore_permissions=False)
    frappe.db.commit()
    return {"name": name, "enabled": doc.enabled}


@frappe.whitelist()
def reset_password(name: str) -> dict:
    """Gửi email reset password cho user."""
    _require_system_manager(name)
    if not frappe.db.exists("User", name):
        frappe.throw(_("User không tồn tại"))
    if name == "Administrator":
        frappe.throw(_("Không reset Administrator qua đây"))
    user = frappe.get_doc("User", name)
    try:
        link = user.reset_password(send_email=True)
        return {"ok": 1, "link": link}
    except Exception as e:
        frappe.throw(_("Không gửi được email: {0}").format(e))
