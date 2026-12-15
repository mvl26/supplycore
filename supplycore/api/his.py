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
