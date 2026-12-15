"""F27 — Khóa kỳ kho. check(): chặn ghi sổ kho vào kỳ đã khóa (dùng chung cho chứng từ kho)."""

import frappe
from frappe import _
from frappe.utils import getdate


def locked_until(warehouse=None):
    """Ngày cuối của kỳ đã khóa gần nhất (toàn hệ thống hoặc theo kho), None nếu chưa khóa."""
    if not frappe.db.table_exists("SC Stock Period"):
        return None
    rows = frappe.get_all("SC Stock Period", filters={"status": "Đã khóa"}, fields=["to_date", "warehouse"],
                          order_by="to_date desc", limit=50)
    for r in rows:
        if not r.warehouse or not warehouse or r.warehouse == warehouse:
            return getdate(r.to_date)
    return None


def check(posting_date, warehouse=None):
    lu = locked_until(warehouse)
    if lu and getdate(posting_date) <= lu:
        frappe.throw(_("Kỳ kho đến {0} đã khóa — không ghi chứng từ ngày {1}").format(
            lu.strftime("%d/%m/%Y"), getdate(posting_date).strftime("%d/%m/%Y")), title=_("Kỳ đã khóa"))
