"""Chọn dữ liệu mẫu cho test — tránh dữ liệu người thử nghiệm đang dùng (mã / hợp đồng HD26-…),
vật tư hết hiệu lực pháp lý (số lưu hành hết hạn / bị thu hồi, giấy phép nhập khẩu hết hạn)
và dòng hợp đồng đã đặt hết khối lượng. Không sửa dữ liệu — chỉ lọc.
"""
import frappe
from frappe.utils import flt, getdate, nowdate

TESTER_PREFIX = "HD26-"


def item_legal_ok(item):
    """Vật tư đặt mua được về mặt pháp lý (F06): số lưu hành còn hiệu lực, giấy phép nhập khẩu chưa hết hạn."""
    from supplycore.utils.legal import effective_status

    if not item or item.startswith(TESTER_PREFIX):
        return False
    if not effective_status(item)[0]:
        return False
    lic = frappe.db.get_value("SC Item", item, ["import_license_no", "import_license_expiry"], as_dict=True)
    if lic and lic.import_license_no and lic.import_license_expiry and getdate(lic.import_license_expiry) < getdate(nowdate()):
        return False
    return True


def po_item_ok(item, supplier, qty=1, on=None):
    """Đặt được `qty` vật tư của NCC trên PO mới: hợp lệ pháp lý và — nếu PO sẽ tự gắn dòng hợp đồng (F17 luồng chính) —
    dòng đó không thuộc hợp đồng của người thử nghiệm và còn đủ khối lượng."""
    from supplycore.utils.po_source import fc_row, ordered_elsewhere, suggest_fc_item

    if not item_legal_ok(item):
        return False
    fci = suggest_fc_item(item, supplier, getdate(on or nowdate()))
    if not fci:
        return True
    row = fc_row(fci)
    if not row or (row.contract_number or "").startswith(TESTER_PREFIX):
        return False
    done, opt_used = ordered_elsewhere(fci)
    return flt(row.contract_qty) - (done - opt_used) >= qty


def legal_items(n, filters=None):
    """n mã vật tư đang dùng, hợp lệ pháp lý, không phải mã của người thử nghiệm."""
    f = {"disabled": 0, "is_discontinued": 0, "name": ["not like", "TEST-UX%"]}
    f.update(filters or {})
    out = []
    for it in frappe.get_all("SC Item", filters=f, pluck="name", order_by="name asc"):
        if item_legal_ok(it):
            out.append(it)
            if len(out) == n:
                break
    return out
