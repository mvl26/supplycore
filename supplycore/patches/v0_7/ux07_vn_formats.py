"""UX-U05: định dạng Việt Nam cho chuỗi server tạo ra — số #.###,## (tiền không lẻ), ngày dd/mm/yyyy, tiền không lẻ."""
import frappe
from frappe.utils import flt

FORMATS = {"number_format": "#.###,##", "date_format": "dd/mm/yyyy", "currency_precision": "0", "float_precision": "2",
           "first_day_of_the_week": "Monday", "language": "vi"}


def apply():
    for k, v in FORMATS.items():
        frappe.db.set_single_value("System Settings", k, v)
    frappe.db.set_default("number_format", FORMATS["number_format"])
    frappe.db.set_default("date_format", FORMATS["date_format"])
    frappe.clear_cache()


def execute():
    apply()
    # cảnh báo đối chiếu NCC đang mở mang số theo định dạng cũ (-2,000,000.00)
    for a in frappe.get_all("SC Alert", filters={"alert_type": "supplier_recon_diff", "resolved": 0},
                            fields=["name", "reference_doctype", "reference_name"]):
        if not (a.reference_doctype and frappe.db.exists(a.reference_doctype, a.reference_name)):
            continue
        d = frappe.db.get_value(a.reference_doctype, a.reference_name, ["supplier", "supplier_name", "difference"], as_dict=True)
        title = "NCC {0} báo số dư khác {1}".format(d.supplier_name or d.supplier,
                                                    frappe.utils.fmt_money(flt(d.difference), precision=0) + " ₫")
        frappe.db.set_value("SC Alert", a.name, "title", title[:140], update_modified=False)
