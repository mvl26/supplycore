"""F20-BR04: seed 8 loại chứng từ nhận hàng; danh mục cho phiếu nhận nháp hiện có."""

import frappe

DEFAULTS = [
    # tên, điều kiện, mức, chặn, bổ sung sau (ngày)
    ("Hóa đơn GTGT hoặc phiếu giao hàng", "Mọi phiếu", "Theo phiếu", 1, 30),
    ("Giấy chứng nhận xuất xứ (CO)", "Hàng nhập khẩu", "Theo lô", 1, 15),
    ("Giấy chứng nhận chất lượng (CQ)", "TBYT loại B-D", "Theo lô", 1, 15),
    ("Phiếu kiểm nghiệm / COA", "Hóa chất", "Theo lô", 1, 0),
    ("Giấy phép nhập khẩu", "Hàng nhập khẩu", "Theo phiếu", 0, 15),
    ("Tờ khai hải quan", "Hàng nhập khẩu", "Theo phiếu", 0, 30),
    ("Phiếu an toàn hóa chất (MSDS/SDS)", "Hóa chất", "Theo phiếu", 1, 0),
    ("Hướng dẫn sử dụng tiếng Việt", "TBYT loại B-D", "Theo phiếu", 0, 15),
]


def execute():
    for dt in ("sc_receipt_doc_type", "sc_receipt_doc_checklist", "sc_purchase_receipt", "supplycore_settings"):
        frappe.reload_doc("supplycore", "doctype", dt)
    for name, rule, level, blocking, later in DEFAULTS:
        if not frappe.db.exists("SC Receipt Doc Type", name):
            frappe.get_doc({"doctype": "SC Receipt Doc Type", "doc_name": name, "apply_rule": rule, "level": level,
                            "is_blocking": blocking, "allow_later_days": later, "enabled": 1}).insert(ignore_permissions=True)
    from supplycore.utils import receipt_docs
    for name in frappe.get_all("SC Purchase Receipt", filters={"docstatus": 0, "is_return": 0}, pluck="name"):
        pr = frappe.get_doc("SC Purchase Receipt", name)
        receipt_docs.generate(pr)
        for i, r in enumerate(pr.receipt_docs, 1):
            r.idx = i
            r.parent, r.parenttype, r.parentfield = pr.name, pr.doctype, "receipt_docs"
            r.db_insert()
        frappe.db.set_value("SC Purchase Receipt", name, "sc_doc_complete", pr.sc_doc_complete, update_modified=False)
