"""F23: kho con (Chờ kiểm nhập, Biệt trữ, Chờ hủy, Đang chuyển) cho kho chính hiện có; Kho Cách ly QC = Biệt trữ
dùng chung; trạng thái lô ban đầu: Khả dụng, lô có lệnh thu hồi còn hiệu lực = Thu hồi, lô hết hạn hoặc đang bị
khóa = Tạm khóa, lô QC Pending = Chờ kiểm nhập."""

import frappe
from frappe.utils import now


def execute():
    for dt in ("sc_batch", "sc_warehouse", "sc_batch_status_change"):
        frappe.reload_doc("supplycore", "doctype", dt)
    from supplycore.utils import batch_status as bs

    for w in frappe.get_all("SC Warehouse", fields=["name", "warehouse_type", "is_group", "sc_warehouse_role", "sc_parent_store"]):
        if not w.sc_parent_store:  # kho cũ (cột mới mặc định Bình thường); kho cách ly cũ = Biệt trữ dùng chung
            role = bs.QUARANTINE if w.warehouse_type == "Quarantine" else bs.NORMAL
            frappe.db.set_value("SC Warehouse", w.name, {"sc_warehouse_role": role, "sc_is_usable": 1 if role == bs.NORMAL else 0},
                                update_modified=False)
    frappe.clear_cache(doctype="SC Warehouse")
    for name in frappe.get_all("SC Warehouse", filters={"is_group": 0, "sc_warehouse_role": bs.NORMAL,
                                                        "warehouse_type": ["in", bs.STORE_TYPES]}, pluck="name"):
        bs.create_temp_children(frappe.get_doc("SC Warehouse", name))

    recalled = set(frappe.get_all("SC Recall Notice", filters={"docstatus": 1, "status": ["not in", ["Closed", "Completed"]]},
                                  pluck="batch_no"))
    for b in frappe.get_all("SC Batch", fields=["name", "expiry_date", "blocked", "block_reason", "qc_status"]):
        if b.name in recalled:
            st, why = bs.RECALLED, "Lệnh thu hồi còn hiệu lực"
        elif b.expiry_date and str(b.expiry_date) < frappe.utils.nowdate():
            st, why = bs.LOCKED, "Hết hạn dùng"
        elif b.blocked:
            st, why = bs.LOCKED, b.block_reason or "Đang bị khóa trước nâng cấp"
        elif b.qc_status == "Pending":
            st, why = bs.PENDING, "Chưa kiểm nhập"
        else:
            st, why = bs.AVAILABLE, ""
        frappe.db.set_value("SC Batch", b.name, {"sc_batch_status": st, "sc_status_reason": why, "sc_status_since": now(),
                                                 "blocked": 1 if st in bs.LOCK_STATUSES else 0}, update_modified=False)
