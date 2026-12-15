"""F35 — Trang public NCC xác nhận công nợ: /supplycore/recon-confirm/<token> (không cần tài khoản)."""

import frappe
from frappe.utils import flt, getdate

no_cache = 1


def get_context(context):
    from supplycore.utils.supplier_recon import rate_limited, recon_by_token
    token = frappe.form_dict.get("token") or ""
    context.no_breadcrumbs = True
    context.title = "Xác nhận công nợ"
    if rate_limited(token):
        context.error = "Quá số lần truy cập trong một giờ. Vui lòng thử lại sau."
        return context
    d = recon_by_token(token)
    if not d:
        context.error = "Link xác nhận đã hết hiệu lực hoặc không đúng. Vui lòng liên hệ bệnh viện để được gửi lại."
        return context
    from supplycore.www.po_confirm import _hospital
    context.token = token
    # Chỉ số liệu của biên bản này
    context.r = frappe._dict(name=d.name, supplier_name=d.supplier_name or d.supplier, company=_hospital(),
                             from_date=getdate(d.from_date).strftime("%d/%m/%Y"), to_date=getdate(d.to_date).strftime("%d/%m/%Y"),
                             opening=flt(d.opening), purchases=flt(d.purchases), returns=flt(d.returns), payments=flt(d.payments),
                             other=flt(d.other_adjustments), closing=flt(d.closing), confirmed=bool(d.supplier_confirm_source),
                             supplier_closing=flt(d.supplier_closing), note=d.supplier_note or "")
    return context
