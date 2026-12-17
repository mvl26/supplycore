"""F36: xuất bút toán — hai bộ ánh xạ mẫu (TT 24/2024 HCSN, TT 99/2025 DN), CHƯA xác nhận.

Số hiệu theo hệ thống tài khoản của từng chế độ; KTT bệnh viện đối chiếu văn bản gốc rồi xác nhận trên trang
Ánh xạ tài khoản (chi tiết theo nguồn kinh phí / mục lục NS khi HCSN nhập ở Mã chi tiết).
"""

import frappe

NOTE = "Ánh xạ mẫu — Kế toán trưởng đối chiếu văn bản gốc và xác nhận"
SEED = {
    "TT 99/2025/TT-BTC": {
        "1111": "1111", "1121": "1121", "131": "131", "1331": "1331", "1381": "1381", "152": "152", "153": "153", "156": "156",
        "331": "331", "3331": "33311", "632": "632", "641": "641", "642": "642", "711": "711",
    },
    "TT 24/2024/TT-BTC": {
        "1111": "1111", "1121": "1121", "131": "131", "1331": "1331", "152": "152", "153": "153", "156": "156",
        "331": "331", "3331": "33311", "632": "632", "642": "642", "711": "711",
        "1381": ("1388", "HCSN: tài sản thiếu chờ xử lý theo dõi ở phải thu khác — KTT xác nhận"),
        "641": ("642", "HCSN không dùng TK chi phí bán hàng riêng — KTT xác nhận TK chi phí (642 / 154 / 611)"),
    },
}


def execute():
    for dt in ("sc_account_mapping", "sc_journal_export", "sc_gl_entry", "supplycore_settings"):
        frappe.reload_doc("supplycore", "doctype", dt)
    frappe.db.add_index("SC GL Entry", ["posting_date", "sc_journal_export"])
    for regime, m in SEED.items():
        for acc, ext in m.items():
            if not frappe.db.exists("SC GL Account", acc) or frappe.db.get_value("SC GL Account", acc, "is_group"):
                continue
            if frappe.db.exists("SC Account Mapping", {"regime": regime, "sc_account": acc}):
                continue
            code, note = (ext if isinstance(ext, tuple) else (ext, NOTE))
            frappe.get_doc({"doctype": "SC Account Mapping", "regime": regime, "sc_account": acc, "external_account_code": code,
                            "note": note, "confirmed": 0}).insert(ignore_permissions=True)
