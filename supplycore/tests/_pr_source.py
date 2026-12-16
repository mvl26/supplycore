"""Phiếu nhập mẫu cho test sao chép — không phụ thuộc đơn mua của phiếu mới nhất.

Trên site demo người thử nghiệm có thể vừa tạo phiếu nhập gắn đơn mua đã nhận gần đủ; bản sao của phiếu đó
nhận vượt SL đơn (SC-E-OVER-RECEIPT). Bỏ liên kết đơn mua trên bản nguồn để test độc lập dữ liệu đang thay đổi.
"""
import frappe


def last_pr_source():
    src = frappe.get_last_doc("SC Purchase Receipt", filters={"docstatus": 1, "is_return": 0})
    src.purchase_order = None
    src.no_po_reason = "Test — phiếu sao chép không gắn đơn mua"
    for r in src.items:
        for f in ("po_item_ref", "po_qty", "over_received_qty"):
            if r.meta.has_field(f):
                r.set(f, None if f == "po_item_ref" else 0)
    return src
