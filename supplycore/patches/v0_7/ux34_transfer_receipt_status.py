"""UX-V34-05: yêu cầu chuyển đã có xác nhận nhận hàng (đã ghi sổ) nhưng bị phiếu kho phát sinh sau đưa về "Chờ nhận"."""
import frappe


def execute():
    for r in frappe.db.sql("""SELECT tr.name, rc.name rc, rc.result FROM `tabSC Transfer Request` tr
            JOIN `tabSC Transfer Receipt` rc ON rc.transfer = tr.name AND rc.docstatus = 1
            WHERE tr.sc_receive_status = 'Chờ nhận'""", as_dict=True):
        frappe.db.set_value("SC Transfer Request", r.name, {"sc_receive_status": r.result, "sc_transfer_receipt": r.rc,
                                                            "status": "Received"}, update_modified=False)
    # UX-V34-11: phiếu bù tủ nhận thiếu / hỏng trước khi có trạng thái "Nhận có chênh lệch"
    frappe.db.sql("""UPDATE `tabSC Cabinet Replenishment` rep JOIN `tabSC Transfer Request` tr ON tr.name = rep.linked_transfer
        SET rep.status = 'Nhận có chênh lệch'
        WHERE rep.docstatus = 1 AND rep.status = 'Đã nhận' AND tr.sc_receive_status IN ('Nhận có chênh lệch', 'Từ chối')""")
