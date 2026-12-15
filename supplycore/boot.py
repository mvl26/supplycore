import frappe


def boot_session(bootinfo):
    """Đưa cấu hình SupplyCore xuống Desk (form dùng depends_on: eval:frappe.boot.supplycore.has_bhyt)."""
    if frappe.session.user == "Guest":
        return
    try:
        from supplycore.utils.settings import get_settings

        s = get_settings()
        bootinfo.supplycore = {
            "has_bhyt": int(s.get("has_bhyt") or 0),
            "apply_procurement_law": int(s.get("apply_procurement_law") or 0),
            "fefo_strict_mode": int(s.get("fefo_strict_mode") or 0),
            "min_remaining_shelf_life_months": int(s.get("min_remaining_shelf_life_months") or 0),
            "expiry_alert_days_warning": int(s.get("expiry_alert_days_warning") or 0),
        }
    except Exception:
        # Settings chưa migrate — bỏ qua
        pass
