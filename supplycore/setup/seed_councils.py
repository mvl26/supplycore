"""Dữ liệu demo F05: hội đồng kiểm nhập, kiểm kê, hủy toàn viện (UX-B03).

bench --site <site> execute supplycore.setup.seed_councils.run
Chỉ tạo khi loại hội đồng đó chưa có bản hiệu lực. Người lập là Phòng Vật tư, Giám đốc duyệt (F05, F03-BR02).
"""

import frappe
from frappe.utils import add_years, getdate, nowdate

DECISION_FILE = "/files/demo-qd-hoi-dong.pdf"
CREATOR = "truongphong.vattu@bv.local"
APPROVER = "test.executive@sc.local"
MEMBERS = [
    ("truongphong.vattu@bv.local", "Trưởng phòng Vật tư", "Chủ tịch"),
    ("duocsi.qc@bv.local", "Dược sĩ kiểm tra chất lượng", "Ủy viên"),
    ("ketoan.thanhtoan@bv.local", "Kế toán", "Ủy viên"),
    ("thukho.trungtam@bv.local", "Thủ kho trung tâm", "Thư ký"),
]
TYPES = [("Kiểm nhập", "Hội đồng kiểm nhập vật tư, hóa chất", "01"),
         ("Kiểm kê", "Hội đồng kiểm kê kho", "02"),
         ("Hủy", "Hội đồng thẩm định hủy vật tư, hóa chất", "03")]


def _pdf(text):
    """PDF một trang hợp lệ (có bảng xref) — Frappe kiểm tra cấu trúc PDF khi lưu File."""
    stream = f"BT /F1 14 Tf 60 780 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % x for x in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return out


def _decision_file():
    if not frappe.db.exists("File", {"file_name": "demo-qd-hoi-dong.pdf"}):
        frappe.get_doc({"doctype": "File", "file_name": "demo-qd-hoi-dong.pdf", "is_private": 0,
                        "content": _pdf("DEMO - Quyet dinh thanh lap hoi dong (du lieu mau)")}).insert(ignore_permissions=True)
    return frappe.db.get_value("File", {"file_name": "demo-qd-hoi-dong.pdf"}, "file_url")


def run():
    from supplycore.utils import approval as eng

    users = [m for m in MEMBERS if frappe.db.exists("User", m[0])]
    if len(users) < 3 or not frappe.db.exists("User", APPROVER):
        print("Thiếu người dùng demo (chạy seed_hospital_users / seed_test_users trước)")
        return []
    url = _decision_file()
    year = getdate(nowdate()).year
    out = []
    for ctype, cname, no in TYPES:
        if frappe.db.exists("SC Council", {"council_type": ctype, "docstatus": 1, "status": "Hiệu lực"}):
            continue
        frappe.set_user(CREATOR)
        doc = frappe.get_doc({
            "doctype": "SC Council", "council_type": ctype, "council_name": f"{cname} năm {year} (DEMO)",
            "decision_no": f"{no}/QĐ-BV-DEMO", "decision_date": f"{year}-01-02", "valid_from": f"{year}-01-02",
            "valid_to": str(add_years(getdate(f"{year}-12-31"), 0)), "decision_file": url,
            "members": [{"user": u, "position": p, "council_role": r, "required_signature": 1} for u, p, r in users],
        }).insert()
        eng.start(doc)
        frappe.set_user(APPROVER)
        eng.approve(frappe.get_doc("SC Council", doc.name))
        doc.reload()
        if doc.docstatus == 0:
            doc.submit()
        out.append((doc.name, ctype, frappe.db.get_value("SC Council", doc.name, "status")))
    frappe.set_user("Administrator")
    frappe.db.commit()
    print(out)
    return out
