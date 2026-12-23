"""F19 — Trang public NCC xác nhận đơn hàng: /supplycore/po-confirm/<token> (không cần tài khoản)."""

import frappe
from frappe.utils import flt, getdate

no_cache = 1


def get_context(context):
    from supplycore.utils.printing import fmt_qty
    from supplycore.utils.po_dispatch import link_used, po_by_token, rate_limited
    token = frappe.form_dict.get("token") or ""
    context.no_breadcrumbs = True
    context.title = "Xác nhận đơn hàng"
    if rate_limited(token):
        context.error = "Quá số lần truy cập trong một giờ. Vui lòng thử lại sau."
        return context
    po = po_by_token(token)
    if not po:  # AC03 / BR03
        context.error = "Link xác nhận đã hết hiệu lực hoặc không đúng. Vui lòng liên hệ bệnh viện để được gửi lại."
        return context
    if link_used(po):  # UX-V31-D17-04: link dùng một lần
        context.error = "Đơn {0} đã được xác nhận ({1}) lúc {2}. Muốn thay đổi, vui lòng liên hệ bệnh viện.".format(
            po.name, po.sc_supplier_ack, frappe.utils.format_datetime(po.sc_ack_on, "dd/MM/yyyy HH:mm"))
        return context
    # BR03: chỉ dữ liệu của PO này
    context.token = token
    context.po = frappe._dict(name=po.name, supplier_name=po.supplier_name or po.supplier,
                              transaction_date=getdate(po.transaction_date).strftime("%d/%m/%Y"),
                              schedule_date=getdate(po.schedule_date).strftime("%Y-%m-%d") if po.schedule_date else "",
                              grand_total=flt(po.grand_total), ack=po.sc_supplier_ack, note=po.sc_ack_note or "",
                              company=_hospital())
    context.lines = [frappe._dict(name=r.name, item=r.item, item_name=r.item_name or r.item, uom=r.uom or "", qty=flt(r.qty),
                                  rate=flt(r.rate), confirmed=(flt(r.qty) if (po.sc_supplier_ack or "Chưa phản hồi") == "Chưa phản hồi"  # UX-R6-G1-04: chưa phản hồi → điền sẵn SL đặt
                                             else flt(r.sc_confirmed_qty)),
                                  date=(getdate(r.sc_promised_date or r.schedule_date or po.schedule_date).strftime("%Y-%m-%d")
                                        if (r.sc_promised_date or r.schedule_date or po.schedule_date) else ""),
                                  note=r.sc_supplier_note or "",
                                  qty_txt=fmt_qty(r.qty))  # UX-R9-G1: SL kiểu Việt "2.900"
                     for r in po.items]
    return context


def _hospital():
    from supplycore.utils.printing import sc_print_header
    try:
        return sc_print_header().get("hospital_name") or ""
    except Exception:
        return ""
