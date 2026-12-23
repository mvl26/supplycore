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


def urgent_po_item():
    """Vật tư lập được đơn mua khẩn từ cảnh báo tồn thấp (SC Alert.action_create_purchase_order): có NCC (mặc định /
    hợp đồng còn khối lượng), hợp lệ pháp lý, kho nhận suy ra được, dòng hợp đồng sẽ gắn (nếu có) còn đủ khối lượng cho
    SL tồn an toàn × 2 và không thuộc hợp đồng của người thử nghiệm. Chỉ đọc dữ liệu."""
    from supplycore.m11_dashboard.doctype.sc_alert.sc_alert import SCAlert
    from supplycore.utils.po_dispatch import _suggest
    from supplycore.utils.po_source import fc_row, ordered_elsewhere, suggest_fc_item
    from supplycore.utils.supplier_onboarding import supplier_block_reason

    rows = frappe.db.sql("""SELECT DISTINCT i.item, it.default_supplier, it.safety_stock
        FROM `tabSC Purchase Order Item` i JOIN `tabSC Purchase Order` po ON po.name = i.parent AND po.docstatus = 1
        JOIN `tabSC Item` it ON it.name = i.item AND it.disabled = 0 AND IFNULL(it.is_discontinued, 0) = 0
        ORDER BY i.item LIMIT 300""")
    for item, sup, ss in rows:
        need = max(flt(ss) * 2, 1)
        fc = None
        if not sup:
            sup, fc = _suggest(item, need)
        if not sup or supplier_block_reason(sup, item) or not item_legal_ok(item):
            continue
        try:
            SCAlert._receiving_warehouse(item)
        except Exception:
            continue
        fci = SCAlert._urgent_fc_row(item, sup, need, fc) or suggest_fc_item(item, sup, getdate(nowdate()))
        if fci:
            row = fc_row(fci)
            if not row or (row.contract_number or "").startswith(TESTER_PREFIX):
                continue
            done, opt_used = ordered_elsewhere(fci)
            if flt(row.contract_qty) - (done - opt_used) < need:
                continue
        frappe.clear_messages()
        return item
    return None
