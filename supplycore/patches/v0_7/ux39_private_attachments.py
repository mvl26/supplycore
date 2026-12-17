"""UX-V39-03: tệp đính kèm cũ (công khai) của chứng từ nội bộ → riêng tư; cập nhật đường dẫn trên chứng từ."""
import frappe

DOCTYPES = ("SC Award Decision", "Framework Contract", "SC Contract Amendment", "SC Council", "SC Disposal Request",
            "SC Supplier Quotation", "SC Receiving Inspection Record", "SC Purchase Invoice", "SC Payment Request",
            "SC Supplier Reconciliation", "SC Tender Plan", "SC Tender Package", "SC Stock Count Campaign",
            "SC Chemical Incident", "SC Environment Incident")


def execute():
    from supplycore.utils.private_files import make_private
    for dt in DOCTYPES:
        if not frappe.db.exists("DocType", dt):
            continue
        meta = frappe.get_meta(dt)
        fields = [df.fieldname for df in meta.get("fields", {"fieldtype": ["in", ["Attach", "Attach Image"]]})]
        for fn in fields:
            for name, url in frappe.db.sql(f"SELECT name, `{fn}` FROM `tab{dt}` WHERE `{fn}` LIKE '/files/%%'"):
                doc = frappe.get_doc(dt, name)
                new = make_private(url, doc, fn)
                if new and new != url:
                    frappe.db.set_value(dt, name, fn, new, update_modified=False)
