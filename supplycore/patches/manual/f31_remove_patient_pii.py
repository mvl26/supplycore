"""F31 — Xóa / ẩn danh dữ liệu cá nhân người bệnh hiện có. KHÔNG ĐẢO NGƯỢC ĐƯỢC.

KHÔNG nằm trong patches.txt — không tự chạy khi migrate. Chỉ chạy tay sau khi bệnh viện xác nhận bằng văn bản:

    1. Nhập số, ngày văn bản vào SupplyCore Settings → "Văn bản bệnh viện xác nhận xóa dữ liệu cá nhân người bệnh".
    2. Chạy thử (không thay đổi gì, chỉ đếm):
         bench --site <site> execute supplycore.patches.manual.f31_remove_patient_pii.execute --kwargs "{'dry_run': 1}"
    3. Chạy thật:
         bench --site <site> execute supplycore.patches.manual.f31_remove_patient_pii.execute --kwargs "{'dry_run': 0, 'confirm': 'XOA DU LIEU CA NHAN'}"

Các bước (đặc tả F31):
  (1) SC Patient Dispensing.encounter_id lấy từ dữ liệu hiện có (mã người bệnh HIS kèm ngày cấp phát) nếu đang trống.
  (2) Xuất bản sao SC Patient ra tệp riêng tư (CSV) cho bệnh viện lưu trữ.
  (3) Xóa trắng họ tên, ngày sinh, số thẻ BHYT, điện thoại, địa chỉ trong SC Patient, SC Patient Dispensing (họ tên ghi "(đã ẩn danh)").
  (4) Xóa lịch sử thay đổi (Version) của các doctype trên vì chứa giá trị cũ.
"""

import csv
import io

import frappe
from frappe.utils import now, nowdate

CONFIRM_PHRASE = "XOA DU LIEU CA NHAN"
PII = {
    "SC Patient": ["patient_name", "dob", "phone", "bhyt_card_no", "address"],
    "SC Patient Dispensing": ["patient_name", "bhyt_card_no"],
}


def _fields(dt):
    if not frappe.db.table_exists(dt):
        return []
    meta = frappe.get_meta(dt)
    return [f for f in PII.get(dt, []) if meta.has_field(f)]


def execute(dry_run=1, confirm=None):
    doc_ref = frappe.db.get_single_value("SupplyCore Settings", "pii_removal_confirmation")
    if not doc_ref:
        raise frappe.ValidationError("Chưa có văn bản xác nhận của bệnh viện (SupplyCore Settings). Dừng, không thay đổi gì.")
    dry = int(dry_run or 0) == 1
    if not dry and confirm != CONFIRM_PHRASE:
        raise frappe.ValidationError(f"Chạy thật cần confirm='{CONFIRM_PHRASE}'. Dừng, không thay đổi gì.")
    report = {"confirmation": doc_ref, "dry_run": dry}
    for dt in PII:
        report[dt] = {"rows": frappe.db.count(dt) if frappe.db.table_exists(dt) else 0, "fields": _fields(dt),
                      "versions": frappe.db.count("Version", {"ref_doctype": dt})}
    if dry:
        print(report)
        return report

    # (1) encounter_id cho phiếu cấp phát cũ
    if frappe.get_meta("SC Patient Dispensing").has_field("encounter_id"):
        frappe.db.sql("""UPDATE `tabSC Patient Dispensing` SET encounter_id = CONCAT(IFNULL(patient, name), ':', IFNULL(dispensing_date, ''))
            WHERE IFNULL(encounter_id, '') = ''""")
    # (2) bản sao SC Patient cho bệnh viện
    if frappe.db.table_exists("SC Patient"):
        cols = [f.fieldname for f in frappe.get_meta("SC Patient").fields if f.fieldtype not in ("Section Break", "Column Break", "Tab Break")]
        rows = frappe.get_all("SC Patient", fields=["name"] + cols)
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=["name"] + cols)
        w.writeheader()
        w.writerows(rows)
        # UX-V31-D18-03: tên khó đoán (hậu tố ngẫu nhiên) + gắn vào System Settings (chỉ System Manager đọc được) —
        # tệp riêng tư chưa gắn chứng từ thì bất kỳ người nào biết đường dẫn và "gắn" được đều có thể mở
        import secrets
        f = frappe.get_doc({"doctype": "File", "file_name": f"sc_patient_backup_{nowdate()}_{secrets.token_hex(12)}.csv", "is_private": 1,
                            "attached_to_doctype": "System Settings", "attached_to_name": "System Settings",
                            "content": buf.getvalue().encode("utf-8-sig")})
        f.save(ignore_permissions=True)
        report["backup_file"] = f.file_url
    # (3) xóa trắng trường cá nhân
    for dt in PII:
        fs = _fields(dt)
        if fs:
            frappe.db.sql(f"UPDATE `tab{dt}` SET " + ", ".join(
                f"`{x}` = '(đã ẩn danh)'" if x == "patient_name" else f"`{x}` = NULL" for x in fs))
    # (4) lịch sử thay đổi chứa giá trị cũ
    for dt in PII:
        frappe.db.delete("Version", {"ref_doctype": dt})
    frappe.db.set_single_value("SupplyCore Settings", "pii_removal_confirmation", f"{doc_ref} — ĐÃ THỰC HIỆN {now()}")
    frappe.db.commit()
    print(report)
    return report
