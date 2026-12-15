"""F07 — API cho HIS. HIS là bên gửi XML lên cổng giám định; SupplyCore chỉ cung cấp danh mục."""

import frappe

from supplycore.utils.bhyt_catalog import _check_access, catalog_rows


@frappe.whitelist(methods=["GET"])
def item_catalog(modified_since=None, list_type=None, on_date=None):
    """GET supplycore.api.his.item_catalog?modified_since=2026-07-01 10:00:00 — AC03: chỉ vật tư thay đổi sau mốc
    (thông tin vật tư hoặc hợp đồng). Trả cả dòng lỗi kèm danh sách lỗi để HIS không gửi mã sai."""
    _check_access()
    rows, errors = catalog_rows(list_type or None, on_date, modified_since)
    for r in rows:
        for k, v in list(r.items()):
            if hasattr(v, "isoformat"):
                r[k] = v.isoformat()
    return {"items": rows, "errors": errors, "count": len(rows)}


# ---------------------------------------------------------------------------
# F31 — Tiêu hao theo lượt khám (không nhận thông tin cá nhân người bệnh)
# ---------------------------------------------------------------------------
@frappe.whitelist(allow_guest=True, methods=["POST"])
def consumption(records=None, source=None, token=None):
    """POST /api/method/supplycore.api.his.consumption — header X-SC-Source: <mã nguồn>, X-SC-Token: <token>."""
    from supplycore.utils.his_consumption import consumption as _f
    return _f(records, source, token)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def consumption_cancel(records=None, source=None, token=None):
    """POST /api/method/supplycore.api.his.consumption_cancel — HIS hủy chỉ định → đảo bút toán."""
    from supplycore.utils.his_consumption import consumption_cancel as _f
    return _f(records, source, token)
