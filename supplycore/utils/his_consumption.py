"""F31 — Tiêu hao theo người bệnh từ HIS, không lưu thông tin cá nhân.

HIS gửi bản ghi vật tư đã dùng cho từng lượt khám (encounter_id do HIS cấp). SupplyCore ánh xạ kho / vật tư / khoa / dịch vụ,
trừ kho theo lô (hoặc FEFO) và lưu SC Consumption Record. Không lưu họ tên, ngày sinh, số thẻ BHYT, CCCD… (BR01: payload có các
khóa này bị từ chối 422, không lưu gì). BR02: mỗi his_record_id xử lý một lần (gửi trùng trả kết quả cũ — E3).
E1 lỗi ánh xạ / E2 thiếu tồn → hàng chờ xử lý, không tồn âm (mặc định). E4 HIS hủy → đảo, ghi vào kỳ hiện tại nếu kỳ cũ đã khóa.
BR03: log tích hợp giữ 90 ngày.
"""

import csv
import hmac
import io
import json

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, getdate, now, now_datetime, nowdate

DONE, MAP_ERR, SHORT, CANCELLED, PENDING = "Đã trừ kho", "Lỗi ánh xạ", "Thiếu tồn", "Đã hủy theo HIS", "Chờ xử lý"
VOUCHER = "SC Consumption Record"

# BR01: khóa nhận dạng người bệnh — so sánh sau khi bỏ dấu gạch / khoảng trắng, chữ thường
PII_KEYS = {
    "patientname", "patient", "hoten", "ten", "tenbenhnhan", "fullname", "name", "firstname", "lastname",
    "dob", "birthdate", "dateofbirth", "ngaysinh", "namsinh", "birthyear",
    "bhytcardno", "cardno", "insurancecard", "insurancecardno", "sothe", "sothebhyt", "mathe", "mathebhyt", "bhytno",
    "cccd", "cmnd", "citizenid", "nationalid", "idcard", "idcardno", "passport",
    "phone", "mobile", "sodienthoai", "dienthoai", "address", "diachi", "email",
}
FIELD_ALIASES = {
    "his_record_id": ("his_record_id", "record_id", "id"),
    "encounter_id": ("encounter_id", "ma_luot_kham", "ma_lk", "visit_id"),
    "service": ("service_code", "service", "ma_dich_vu"),
    "department": ("department_code", "department", "ma_khoa"),
    "his_warehouse": ("warehouse_code", "warehouse", "ma_kho"),
    "consumed_on": ("consumed_on", "thoi_gian", "used_at"),
    "his_item_code": ("item_code", "his_item_code", "ma_vat_tu"),
    "batch_no": ("batch_no", "so_lo", "lot"),
    "qty": ("qty", "so_luong", "quantity"),
    "uom": ("uom", "don_vi"),
    "bhyt_paid": ("bhyt_paid",),
    "bhyt_amount": ("bhyt_amount", "tien_bhyt"),
}


def _norm_key(k):
    return "".join(ch for ch in str(k).lower() if ch.isalnum())


# UX-V31-D17-05: khớp theo mẫu (khóa chứa một trong các cụm dưới, sau khi bỏ dấu gạch / chữ hoa) — vd patient_full_name,
# ho_ten_benh_nhan, so_cccd, ngay_sinh_bn, the_bhyt. Không khớp khóa nghiệp vụ hợp lệ (bhyt_paid, bhyt_amount, tien_bhyt).
PII_PATTERNS = ("patient", "benhnhan", "hoten", "fullname", "firstname", "lastname", "tenbn", "cccd", "cmnd", "citizen",
                "nationalid", "idcard", "passport", "hochieu", "ngaysinh", "namsinh", "dob", "birth", "thebhyt", "sothe",
                "mathe", "bhytcard", "bhytno", "bhytnumber", "insurancecard", "insuranceno", "cardno", "phone", "mobile",
                "dienthoai", "sdt", "address", "diachi", "email")
_PII_SAFE = {"bhytpaid", "bhytamount", "tienbhyt", "encounterid", "malk", "maluotkham", "visitid"}


# UX-R6-R6-G4-04: khóa PHÂN LOẠI người bệnh (loai_benh_nhan, patient_type, doi_tuong_benh_nhan, nhom_benh_nhan…) không phải
# thông tin nhận dạng — chỉ bị chặn khi ngoài cụm chung "patient / benhnhan" còn chứa cụm nhận dạng (họ tên, CCCD, ngày sinh, thẻ…)
_CLASS_MARKERS = ("loai", "phanloai", "type", "doituong", "nhom", "class", "category", "kind", "group", "tuyen")
_GENERIC_PATTERNS = ("patient", "benhnhan")


def _is_pii_key(k):
    n = _norm_key(k)
    if n in PII_KEYS:
        return True
    if n in _PII_SAFE:
        return False
    hits = [p for p in PII_PATTERNS if p in n]
    if hits and any(m in n for m in _CLASS_MARKERS):
        rest = n
        for g in _GENERIC_PATTERNS:
            rest = rest.replace(g, " ")
        if not any(p in rest for p in PII_PATTERNS if p not in _GENERIC_PATTERNS) and "name" not in rest:
            return False
    return bool(hits)


def pii_keys_in(obj, path=""):
    """Tìm khóa PII trong payload (đệ quy). Trả danh sách đường dẫn."""
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else str(k)
            if _is_pii_key(k):
                found.append(p)
            found += pii_keys_in(v, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found += pii_keys_in(v, f"{path}[{i}]")
    return found


def _pick(rec, field):
    for k in FIELD_ALIASES[field]:
        if rec.get(k) not in (None, ""):
            return rec.get(k)
    return None


# ---------------------------------------------------------------------------
# Xác thực nguồn
# ---------------------------------------------------------------------------
def _source_from_request(source=None, token=None):
    # Header riêng: Authorization "token …" bị Frappe dùng cho API key người dùng
    if getattr(frappe.local, "request", None):
        source = source or frappe.get_request_header("X-SC-Source")
        token = token or frappe.get_request_header("X-SC-Token")
    # UX-V31-D17-07: cùng một câu báo cho nguồn sai / nguồn tắt / token sai — không lộ mã nguồn nào tồn tại
    _deny = _("Xác thực tích hợp không thành công (nguồn hoặc token không đúng)")
    if not source or not frappe.db.exists("SC Integration Source", source):
        hmac.compare_digest("x" * 32, str(token or ""))  # thời gian phản hồi tương đương nhánh kiểm token
        frappe.throw(_deny, frappe.AuthenticationError)
    src = frappe.get_doc("SC Integration Source", source)
    secret = src.get_password("api_token", raise_exception=False) or ""
    if not secret or not hmac.compare_digest(str(secret), str(token or "")) or not src.enabled:
        frappe.throw(_deny, frappe.AuthenticationError)
    return src


def _payload(records):
    if records is None and getattr(frappe.local, "request", None):
        try:
            body = frappe.request.get_json(silent=True) or {}
        except Exception:
            body = {}
        records = body.get("records") if isinstance(body, dict) else body
    if isinstance(records, str):
        records = json.loads(records)
    if isinstance(records, dict):
        records = records.get("records") or [records]
    return records or []


def _log(src, endpoint, status, n=0, ok=0, dup=0, err=0, message=None):
    frappe.get_doc({"doctype": "SC Integration Log", "his_source": src, "endpoint": endpoint, "received_at": now(), "http_status": status,
                    "record_count": n, "ok_count": ok, "duplicate_count": dup, "error_count": err,
                    "message": (message or "")[:2000]}).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@frappe.whitelist(allow_guest=True, methods=["POST"])
def consumption(records=None, source=None, token=None):
    """POST supplycore.api.his.consumption — danh sách bản ghi; idempotent theo his_record_id."""
    src = _source_from_request(source, token)
    recs = _payload(records)
    pii = pii_keys_in(recs)
    if pii:  # BR01 / AC02 — chưa ghi bản ghi nào; chỉ lưu log (không chứa giá trị)
        _log(src.name, "consumption", 422, len(recs), err=len(recs), message=_("Từ chối: payload có trường nhận dạng người bệnh {0}").format(
            ", ".join(sorted({p.split('.')[-1].split('[')[0] for p in pii}))))
        frappe.local.response.http_status_code = 422
        return {"ok": False, "error": "PII_NOT_ALLOWED", "fields": pii[:20],
                "message": "SupplyCore không nhận họ tên, ngày sinh, số thẻ BHYT, CCCD, địa chỉ, điện thoại người bệnh. Chỉ gửi encounter_id."}
    results = [ingest(src, r) for r in recs]
    ok = sum(1 for r in results if r["status"] == DONE and not r.get("duplicate"))
    dup = sum(1 for r in results if r.get("duplicate"))
    _log(src.name, "consumption", 200, len(recs), ok, dup, len(recs) - ok - dup)
    frappe.db.set_value("SC Integration Source", src.name, "last_received_at", now(), update_modified=False)
    return {"ok": True, "results": results}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def consumption_cancel(records=None, source=None, token=None):
    """POST supplycore.api.his.consumption_cancel — [{his_record_id}] HIS hủy chỉ định → đảo bút toán (E4)."""
    src = _source_from_request(source, token)
    recs = _payload(records)
    if pii_keys_in(recs):
        frappe.local.response.http_status_code = 422
        return {"ok": False, "error": "PII_NOT_ALLOWED"}
    out = []
    for r in recs:
        rid = str(r.get("his_record_id") or r.get("record_id") or r.get("id") or "")
        name = frappe.db.get_value(VOUCHER, {"his_source": src.name, "his_record_id": rid})
        if not name:
            out.append({"his_record_id": rid, "status": "NOT_FOUND"})
            continue
        out.append({"his_record_id": rid, "name": name, "status": his_cancel(frappe.get_doc(VOUCHER, name))})
    _log(src.name, "consumption_cancel", 200, len(recs), ok=sum(1 for o in out if o["status"] == CANCELLED))
    return {"ok": True, "results": out}


def ingest(src, rec, allowed_whs=None):
    """Một bản ghi: trùng → trả kết quả cũ (E3); mới → tạo, ánh xạ, trừ kho.
    allowed_whs: list kho được phép (nhập tệp bởi vai vận hành có phạm vi); None = không giới hạn (API / HIS_ADMIN)."""
    rid = str(_pick(rec, "his_record_id") or "").strip()
    if not rid:
        return {"his_record_id": None, "status": "INVALID", "message": _("Thiếu his_record_id")}
    old = frappe.db.get_value(VOUCHER, {"his_source": src.name, "his_record_id": rid}, ["name", "status"], as_dict=True)
    if old:  # BR02 / AC01
        return {"his_record_id": rid, "name": old.name, "status": old.status, "duplicate": True}
    enc = str(_pick(rec, "encounter_id") or "").strip()
    qty = flt(_pick(rec, "qty"))
    if not enc or qty <= 0:
        return {"his_record_id": rid, "status": "INVALID", "message": _("Thiếu encounter_id hoặc số lượng")}
    # UX-R9-G4-07: trần số lượng như các chứng từ kho khác (1.000.000.000) — báo INVALID, không tạo bản ghi "Thiếu tồn"
    from supplycore.utils.stock_count import MAX_COUNT_QTY
    if qty != qty or qty > MAX_COUNT_QTY:
        from supplycore.utils.printing import fmt_qty
        return {"his_record_id": rid, "status": "INVALID",
                "message": _("Số lượng quá lớn ({0}) — tối đa 1.000.000.000. Kiểm tra lại dữ liệu HIS.").format(
                    fmt_qty(qty) if qty == qty else "NaN")}
    _when = get_datetime(_pick(rec, "consumed_on") or now_datetime())
    if _when > frappe.utils.add_to_date(now_datetime(), minutes=10):  # UX-R3-G2-08: thời điểm tiêu hao ở tương lai — không trừ kho
        return {"his_record_id": rid, "status": "INVALID",
                "message": _("Thời điểm tiêu hao {0} ở tương lai — kiểm tra đồng hồ / dữ liệu HIS").format(
                    frappe.utils.format_datetime(_when, "dd/MM/yyyy HH:mm"))}
    _old = _too_old(_when)  # UX-V31-D17-03
    if _old:
        return {"his_record_id": rid, "status": "INVALID", "message": _old}
    if allowed_whs is not None:  # UX-R10-G4-01: người nhập tệp chỉ trừ kho trong phạm vi được giao
        _wh = map_warehouse(str(_pick(rec, "his_warehouse") or "").strip())
        if _wh and _wh not in allowed_whs:
            return {"his_record_id": rid, "status": "INVALID",
                    "message": _("Kho {0} ngoài phạm vi được giao — không nhập dòng này").format(_wh)}
    doc = frappe.get_doc({
        "doctype": VOUCHER, "his_source": src.name, "his_record_id": rid, "encounter_id": enc[:140],
        "consumed_on": get_datetime(_pick(rec, "consumed_on") or now_datetime()), "qty": qty,
        "his_item_code": str(_pick(rec, "his_item_code") or "").strip(), "his_warehouse": str(_pick(rec, "his_warehouse") or "").strip(),
        "batch_no": None, "bhyt_paid": cint(_pick(rec, "bhyt_paid") or 0), "bhyt_amount": flt(_pick(rec, "bhyt_amount")),
        "status": PENDING,
    })
    doc.flags.raw = rec
    doc.flags.ignore_permissions = True
    savepoint = "sc_ingest"
    frappe.db.savepoint(savepoint)
    try:
        doc.insert()
        st = process(doc)
    except Exception as e:  # một bản ghi lỗi không làm hỏng cả lô
        frappe.db.rollback(save_point=savepoint)
        frappe.log_error(title="F31 ingest", message=f"{rid}: {e}")
        return {"his_record_id": rid, "status": "ERROR", "message": str(e)[:200]}
    return {"his_record_id": rid, "name": doc.name, "status": st}


# ---------------------------------------------------------------------------
# Ánh xạ, trừ kho
# ---------------------------------------------------------------------------
def map_warehouse(code):
    if not code:
        return None
    # UX-V31-D17-06: chỉ kho đã khai báo ánh xạ — không tự nhận tên kho SupplyCore bất kỳ (HIS trừ nhầm kho khác)
    return frappe.db.get_value("SC HIS Warehouse Map", {"his_warehouse_name": code, "disabled": 0}, "warehouse")


def map_item(code):
    from supplycore.api.his_import import _match_item
    if not code:
        return None
    return _match_item(code) or (code if frappe.db.exists("SC Item", code) else None) \
        or frappe.db.get_value("SC Item", {"item_code": code}, "name") or frappe.db.get_value("SC Item", {"common_code": code}, "name")


def map_department(code, warehouse):
    if code:
        d = frappe.db.get_value("SC Department", {"department_code": code}, "name") or \
            (code if frappe.db.exists("SC Department", code) else None)
        if d:
            return d
    return frappe.db.get_value("SC Warehouse", warehouse, "department") if warehouse else None


def map_service(code):
    if not code or not frappe.db.table_exists("SC Medical Service"):
        return None
    return (code if frappe.db.exists("SC Medical Service", code) else None) or \
        frappe.db.get_value("SC Medical Service", {"bhyt_code": code}, "name")


def validate_record(doc):
    if doc.is_new() and frappe.db.exists(VOUCHER, {"his_source": doc.his_source, "his_record_id": doc.his_record_id}):
        frappe.throw(_("Bản ghi HIS {0} đã có").format(doc.his_record_id), frappe.DuplicateEntryError, title=_("F31-BR02"))
    if flt(doc.qty) <= 0:
        frappe.throw(_("Số lượng phải > 0"))
    from supplycore.utils.stock_count import check_doc_qty_max
    check_doc_qty_max(doc)  # UX-R9-G4-07: nhập tay / sửa bản ghi cũng chặn SL quá lớn


def _resolve(doc):
    raw = doc.flags.raw or {}
    doc.warehouse = doc.warehouse or map_warehouse(doc.his_warehouse)
    doc.item = doc.item or map_item(doc.his_item_code)
    doc.department = doc.department or map_department(_pick(raw, "department"), doc.warehouse)
    if not doc.service:
        doc.service = map_service(_pick(raw, "service"))
    if doc.item and not doc.uom:
        doc.uom = frappe.db.get_value("SC Item", doc.item, "uom")
    b = _pick(raw, "batch_no")
    if b and doc.item and not doc.batch_no:
        doc.batch_no = frappe.db.get_value("SC Batch", {"item": doc.item, "name": b}) or \
            frappe.db.get_value("SC Batch", {"item": doc.item, "supplier_batch_no": b}, "name")
    miss = []
    if not doc.warehouse:
        miss.append(_("kho HIS '{0}'").format(doc.his_warehouse or ""))
    if not doc.item:
        miss.append(_("vật tư HIS '{0}'").format(doc.his_item_code or ""))
    return miss


def _picks(doc, allow_negative=False):
    """[(batch, qty)] theo lô chỉ định hoặc FEFO. None nếu thiếu tồn và không cho âm."""
    from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
    qty = flt(doc.qty)
    has_batch = frappe.db.get_value("SC Item", doc.item, "has_batch_no")
    if doc.batch_no or not has_batch:
        avail = SCStockLedgerEntry.get_available_qty(doc.item, doc.warehouse, doc.batch_no or None)
        if avail + 1e-9 < qty and not allow_negative:
            return None, avail
        return [(doc.batch_no or None, qty)], avail
    from supplycore.api.fefo import auto_pick_fefo
    p = auto_pick_fefo(doc.item, doc.warehouse, qty)
    picks = [(b["batch_no"], flt(b["suggested_qty"])) for b in p["picked"]]
    short, got = flt(p["shortfall"]), flt(p["total_picked"])
    if short > 1e-9:  # tồn nhập trước khi bật quản lý lô (không ghi lô)
        loose = flt(frappe.db.sql("""SELECT COALESCE(SUM(qty_change), 0) FROM `tabSC Stock Ledger Entry`
            WHERE item = %s AND warehouse = %s AND is_cancelled = 0 AND IFNULL(batch, '') = ''""", (doc.item, doc.warehouse))[0][0])
        take = min(short, max(loose, 0))
        if take > 1e-9:
            picks.append((None, take))
            short, got = short - take, got + take
    if short > 1e-9:
        if not allow_negative:
            return None, got
        picks.append((None, short))
    return picks, got


def process(doc, manual=False):
    """Ánh xạ + kiểm tồn; đủ điều kiện thì submit (trừ kho). Lỗi → giữ nháp trong hàng chờ."""
    if doc.docstatus != 0 or doc.status == CANCELLED:
        return doc.status
    doc.flags.ignore_permissions = True
    miss = _resolve(doc)
    if miss:  # E1
        doc.status, doc.error_message = MAP_ERR, _("Không ánh xạ được: {0}").format("; ".join(miss))
        doc.save()
        _alert_mapping(doc)
        return doc.status
    allow_neg = cint(frappe.db.get_value("SC Integration Source", doc.his_source, "allow_negative_stock"))
    picks, avail = _picks(doc, allow_neg)
    if picks is None:  # E2
        doc.status = SHORT
        from supplycore.utils.printing import fmt_qty  # UX-R9-G4-07: số kiểu VN (1.000.000.000), không "1e+09"
        doc.error_message = _("Tồn khả dụng tại {0}: {1}, cần {2}. Bù tủ / chuyển kho rồi xử lý lại.").format(
            doc.warehouse, fmt_qty(avail), fmt_qty(doc.qty))
        doc.save()
        return doc.status
    if len(picks) == 1 and picks[0][0]:
        doc.batch_no = picks[0][0]
    doc.flags.picks = picks
    doc.status, doc.error_message = DONE, None
    doc.submit()
    return doc.status


def _too_old(when):
    """UX-V31-D17-03: HIS gửi thời điểm tiêu hao cũ quá giới hạn ghi lùi (SupplyCore Settings.backdate_limit_days, mặc định 3 ngày)
    hoặc rơi vào kỳ đã khóa sổ → từ chối (INVALID), không trừ kho. Trả câu báo lỗi hoặc None."""
    from supplycore.utils import period_lock
    d = getdate(when)
    try:
        lock = period_lock.locked_by(d, fresh=True)  # HDND-D-01
    except Exception:
        lock = None
    if lock:
        return _("Thời điểm tiêu hao {0} thuộc kỳ đã khóa sổ — không trừ kho, liên hệ kế toán").format(d.strftime("%d/%m/%Y"))
    limit = cint(frappe.db.get_single_value("SupplyCore Settings", "backdate_limit_days") or 3)
    if d < add_days(getdate(nowdate()), -limit):
        return _("Thời điểm tiêu hao {0} cũ quá {1} ngày cho phép ghi lùi — không trừ kho, kiểm tra dữ liệu HIS").format(
            d.strftime("%d/%m/%Y"), limit)
    return None


def _posting_date(d):
    """Ngày ghi sổ: ngày phát sinh, hoặc hôm nay nếu kỳ đó đã khóa."""
    from supplycore.utils import period_lock
    d = getdate(d)
    try:
        if period_lock.locked_by(d, fresh=True):  # HDND-D-01
            return getdate(nowdate())
    except Exception:
        pass
    # UX-R3-G2-08: lùi quá giới hạn ghi lùi (SupplyCore Settings.backdate_limit_days) → ghi sổ theo ngày hiện tại
    limit = cint(frappe.db.get_single_value("SupplyCore Settings", "backdate_limit_days"))
    if limit and d < frappe.utils.add_days(getdate(nowdate()), -limit):
        return getdate(nowdate())
    return d


def post_stock(doc):
    from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import _source_valuation
    from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
    picks = doc.flags.picks
    if picks is None:
        picks, _avail = _picks(doc, cint(frappe.db.get_value("SC Integration Source", doc.his_source, "allow_negative_stock")))
        if picks is None:
            frappe.throw(_("Không đủ tồn tại {0}").format(doc.warehouse), title=_("F31-E2"))
    if get_datetime(doc.consumed_on) > frappe.utils.add_to_date(now_datetime(), minutes=10):  # UX-R3-G2-08
        frappe.throw(_("Thời điểm tiêu hao {0} ở tương lai — không trừ kho").format(
            frappe.utils.format_datetime(doc.consumed_on, "dd/MM/yyyy HH:mm")), title=_("Ngày không hợp lệ"))
    pd = _posting_date(doc.consumed_on)
    rate = _source_valuation(doc.item, doc.warehouse, doc.batch_no)
    for i, (batch, q) in enumerate(picks):
        SCStockLedgerEntry.post(item=doc.item, warehouse=doc.warehouse, qty_change=-flt(q),
                                valuation_rate=_source_valuation(doc.item, doc.warehouse, batch) or rate,
                                voucher_type=VOUCHER, voucher_no=doc.name, voucher_detail_no=f"{doc.name}-{i}", batch=batch,
                                posting_date=pd, posting_time=get_datetime(doc.consumed_on).strftime("%H:%M:%S") if pd == getdate(doc.consumed_on) else None,
                                remarks=his_remark(doc.his_source, doc.encounter_id))
    doc.db_set({"unit_cost": rate, "status": DONE, "batch_summary": batch_summary(picks)})


def his_remark(source, encounter):
    """UX-R11-G4-04: diễn giải sổ kho của tiêu hao HIS — nguồn tên đã có chữ "HIS" (vd "HIS", "HIS-TEST") không lặp chữ HIS."""
    src = str(source or "").strip()
    head = src if "his" in src.lower() else f"HIS {src}".strip()
    return f"{head} lượt {encounter}"


def batch_summary(picks):
    """UX-V15-04: ghi rõ lô đã trừ (FEFO có thể nhiều lô); phần không lô = tồn nhập trước khi quản lý lô."""
    return "; ".join(f"{b} × {flt(q):g}" if b else _("Không lô (tồn nhập trước khi quản lý lô) × {0:g}").format(flt(q))
                     for b, q in picks) or None


def reverse_stock(doc):
    """Đảo SLE (người dùng hủy hoặc HIS hủy). Kỳ đã khóa → ghi vào kỳ hiện tại (E4)."""
    from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
    sles = frappe.get_all("SC Stock Ledger Entry", filters={"voucher_type": VOUCHER, "voucher_no": doc.name, "is_cancelled": 0,
                                                            "qty_change": ["<", 0]},
                          fields=["name", "item", "warehouse", "batch", "qty_change", "valuation_rate", "posting_date"])
    pd = None
    for s in sles:
        pd = _posting_date(s.posting_date)
        SCStockLedgerEntry.post(item=s.item, warehouse=s.warehouse, qty_change=-flt(s.qty_change), valuation_rate=flt(s.valuation_rate),
                                voucher_type=VOUCHER, voucher_no=doc.name, voucher_detail_no=s.name + "-CANCEL", batch=s.batch,
                                posting_date=pd, remarks=f"Đảo {doc.name}" + (" (HIS hủy)" if doc.flags.his_cancel else ""))
        if pd == getdate(s.posting_date):
            # cùng kỳ: đánh dấu cả cặp là hủy để báo cáo không đếm
            frappe.db.set_value("SC Stock Ledger Entry", s.name, "is_cancelled", 1)
            frappe.db.sql("UPDATE `tabSC Stock Ledger Entry` SET is_cancelled = 1 WHERE voucher_detail_no = %s", (s.name + "-CANCEL",))
    doc.db_set({"status": CANCELLED if doc.flags.his_cancel else doc.status, "cancel_posting_date": pd})


def his_cancel(doc):
    if doc.status == CANCELLED:
        return CANCELLED
    doc.flags.ignore_permissions = True
    doc.flags.his_cancel = True
    if doc.docstatus == 1:
        doc.cancel()
    doc.db_set({"status": CANCELLED, "cancelled_by_his_on": now()})
    return CANCELLED


def _alert_mapping(doc):
    if frappe.db.exists("SC Alert", {"alert_type": "his_mapping_error", "reference_doctype": "SC Integration Source",
                                     "reference_name": doc.his_source, "resolved": 0, "alert_date": [">=", nowdate()]}):
        return
    users = frappe.db.sql_list("""SELECT DISTINCT hr.parent FROM `tabHas Role` hr JOIN `tabUser` u ON u.name = hr.parent
        WHERE hr.role = 'System Manager' AND hr.parenttype = 'User' AND u.enabled = 1 AND u.name NOT IN ('Administrator', 'Guest')""")[:3]
    for u in users or ["Administrator"]:
        frappe.get_doc({"doctype": "SC Alert", "alert_type": "his_mapping_error", "severity": "Warning", "alert_date": now(),
                        "reference_doctype": "SC Integration Source", "reference_name": doc.his_source, "assigned_to": u,
                        "title": _("HIS {0}: có bản ghi tiêu hao không ánh xạ được").format(doc.his_source),
                        "message": doc.error_message}).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Nhập file (HIS không có API), hàng chờ, log
# ---------------------------------------------------------------------------
@frappe.whitelist(methods=["POST"])
def import_file(file_url, source):
    """CSV/Excel cùng cấu trúc API (một dòng một bản ghi)."""
    # HDND-XS-08: cùng guard với hàng chờ / xử lý lại — vai Tích hợp (HIS_ADMIN: tài khoản đẩy dữ liệu HIS qua API) nhập tệp
    # được như gọi API, không cần DocPerm tạo SC Consumption Record; vai vận hành khác vẫn theo DocPerm tạo
    admin = _his_guard()
    if not admin and not frappe.has_permission(VOUCHER, "create"):
        frappe.throw(_("Vai trò của anh/chị không được nhập tệp tiêu hao HIS"), frappe.PermissionError)
    src = frappe.get_doc("SC Integration Source", source)
    f = frappe.get_doc("File", {"file_url": file_url})
    content = f.get_content()
    if file_url.lower().endswith((".xlsx", ".xls")):
        from frappe.utils.xlsxutils import read_xlsx_file_from_attached_file
        rows = read_xlsx_file_from_attached_file(fcontent=content)
    else:
        text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
        rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return {"total": 0}
    header = [str(h or "").strip() for h in rows[0]]
    recs = [dict(zip(header, r)) for r in rows[1:] if any(str(c or "").strip() for c in r)]
    pii = pii_keys_in(recs[:1] or [dict.fromkeys(header)])
    if pii:
        frappe.throw(_("File có cột nhận dạng người bệnh ({0}) — bỏ các cột này trước khi nhập").format(", ".join(pii)),
                     title=_("F31-BR01"))
    # UX-R10-G4-01: vai vận hành (không thuộc HIS_ADMIN) chỉ nhập dòng có kho trong phạm vi của mình
    from supplycore.utils.scope import allowed_warehouses
    whs = None if admin else allowed_warehouses()
    res = [ingest(src, r, allowed_whs=whs) for r in recs]
    summary = {}
    rejected = []
    for i, (rec, r) in enumerate(zip(recs, res)):
        # UX-R11-G4-01: kết quả từng dòng — số dòng trong tệp (dòng 1 là tiêu đề), mã vật tư / kho HIS, nhãn tiếng Việt
        r["row"] = i + 2
        r["item_code"] = str(_pick(rec, "his_item_code") or "").strip()
        r["warehouse_code"] = str(_pick(rec, "his_warehouse") or "").strip()
        r["status_label"] = "Trùng" if r.get("duplicate") else STATUS_LABELS.get(r["status"], r["status"])
        k = r["status_label"]
        summary[k] = summary.get(k, 0) + 1
        if r.get("duplicate") or r["status"] == DONE:
            continue
        if not r.get("message") and r.get("name"):  # lỗi ánh xạ / thiếu tồn: bản ghi đã vào hàng chờ, lấy lý do
            r["message"] = frappe.db.get_value(VOUCHER, r["name"], "error_message")
        rejected.append(r)
    ok, dup = summary.get(DONE, 0), summary.get("Trùng", 0)
    # UX-R11-G4-01: lưu danh sách dòng bị từ chối vào nhật ký tích hợp để người nhập tra lại (import_history)
    frappe.get_doc({"doctype": "SC Integration Log", "his_source": src.name, "endpoint": "import_file", "received_at": now(),
                    "http_status": 200, "record_count": len(recs), "ok_count": ok, "duplicate_count": dup,
                    "error_count": len(recs) - ok - dup,
                    "message": _import_log_text(file_url, rejected)}).insert(ignore_permissions=True)
    return {"total": len(recs), "summary": summary, "results": res[:200], "rejected": rejected[:200],
            "rejected_count": len(rejected)}


# UX-R11-G4-01: nhãn tiếng Việt cho trạng thái kết quả nhập (INVALID / ERROR là mã nội bộ của ingest)
STATUS_LABELS = {"INVALID": "Không hợp lệ", "ERROR": "Lỗi xử lý"}


def _import_log_text(file_url, rejected):
    fname = (file_url or "").rsplit("/", 1)[-1]
    lines = [_("Tệp: {0}").format(fname)]
    for r in rejected:
        lines.append(_("Dòng {0} · mã {1} · vật tư {2} · kho {3} · {4}: {5}").format(
            r.get("row"), r.get("his_record_id") or "—", r.get("item_code") or "—", r.get("warehouse_code") or "—",
            r.get("status_label") or r.get("status"), r.get("message") or ""))
    text = "\n".join(lines)
    return text if len(text) <= 60000 else text[:60000] + "\n…"


@frappe.whitelist()
def import_history(limit=10):
    """UX-R11-G4-01: các lần nhập tệp gần đây + dòng bị từ chối. Người nhập chỉ thấy lần nhập của mình; HIS_ADMIN thấy tất cả."""
    admin = _his_guard()
    filters = {"endpoint": "import_file"}
    if not admin:
        filters["owner"] = frappe.session.user
    rows = frappe.get_all("SC Integration Log", filters=filters, order_by="received_at desc", limit=min(cint(limit) or 10, 50),
                          fields=["name", "his_source", "received_at", "owner", "record_count", "ok_count", "duplicate_count",
                                  "error_count", "message"])
    for r in rows:
        lines = (r.message or "").split("\n")
        r["file"] = lines[0].replace(_("Tệp: "), "", 1) if lines and lines[0].startswith(_("Tệp: ")) else ""
        r["rejected_lines"] = [ln for ln in lines[1:] if ln.strip()] if r["file"] or len(lines) > 1 else []
        r["owner_name"] = frappe.utils.get_fullname(r.owner)
        r.pop("message", None)
    return rows


# UX-R3-G4-05/07: vai xử lý hàng chờ HIS; vai khác chỉ thấy / xử lý phiếu trong phạm vi kho / khoa của mình
HIS_ADMIN = {"SupplyCore Integration", "SupplyCore Manager", "System Manager"}
HIS_OPERATORS = HIS_ADMIN | {"SupplyCore Storekeeper", "Warehouse Officer", "SupplyCore Ward Staff", "Department Requester"}


def _his_guard():
    from supplycore.utils.guards import require
    require(HIS_OPERATORS, _("hàng chờ tiêu hao HIS"))
    return frappe.session.user == "Administrator" or bool(HIS_ADMIN & set(frappe.get_roles()))


@frappe.whitelist()
def sources():
    """UX-R4-G2-10: danh sách nguồn tích hợp cho bộ lọc / nhập tệp trên trang Tiêu hao HIS — vai Integration không cần
    DocPerm đọc SC Integration Source (trước gọi list_docs → 403)."""
    _his_guard()
    return frappe.get_all("SC Integration Source", fields=["name", "source_name", "enabled"], limit=50, order_by="name")


def _is_his_admin(user=None):
    user = user or frappe.session.user
    return user == "Administrator" or bool(HIS_ADMIN & set(frappe.get_roles(user)))


def consumption_query(user=None, doctype=None):
    """UX-R11-G4-06: vai có phạm vi (Trưởng khoa, thủ kho, khoa…) chỉ thấy bản ghi tiêu hao HIS của kho / khoa mình hoặc do
    chính mình nhập; bản ghi chưa ánh xạ được kho chỉ HIS_ADMIN (và người nhập) thấy. Giữ điều kiện phạm vi hết hạn (UX-D6-01)."""
    from supplycore.utils import scope
    user = user or frappe.session.user
    base = scope.expired_scope_query(user, doctype)
    if base or _is_his_admin(user):
        return base
    whs, depts = scope.allowed_warehouses(user), scope.allowed_departments(user)
    t = f"`tab{VOUCHER}`"
    conds = [f"{t}.owner = {frappe.db.escape(user)}"]
    if whs is None:
        conds.append(f"IFNULL({t}.warehouse, '') != ''")
    elif whs:
        conds.append(f"{t}.warehouse IN ({', '.join(frappe.db.escape(w) for w in whs)})")
    if depts:
        conds.append(f"{t}.department IN ({', '.join(frappe.db.escape(d) for d in depts)})")
    return "(" + " OR ".join(conds) + ")"


def consumption_has_permission(doc, ptype=None, user=None, debug=False):
    """UX-R11-G4-06: cùng quy tắc với consumption_query cho mở / sửa từng bản ghi."""
    from supplycore.utils import scope
    user = user or frappe.session.user
    if doc.is_new():
        return True
    if scope.expired_scope_has_permission(doc, ptype, user) is False:
        return False
    if _is_his_admin(user) or doc.owner == user:
        return True
    whs, depts = scope.allowed_warehouses(user), scope.allowed_departments(user)
    if doc.warehouse and (whs is None or doc.warehouse in whs):
        return True
    return bool(depts and doc.department in depts)


@frappe.whitelist()
def queue(status=None):
    """Hàng chờ xử lý (E1, E2) + tổng hợp."""
    admin = _his_guard()
    if not admin and not frappe.has_permission(VOUCHER, "read"):  # UX-R3-G2-09: vai Integration (HIS_ADMIN) không cần DocPerm đọc
        frappe.throw(_("Không có quyền xem hàng chờ tiêu hao HIS"), frappe.PermissionError)
    filters = {"docstatus": 0, "status": ["in", [status] if status else [MAP_ERR, SHORT, PENDING]]}
    rows = (frappe.get_all if admin else frappe.get_list)(VOUCHER, filters=filters, fields=["name", "his_source", "his_record_id", "encounter_id", "consumed_on", "warehouse",
                                                             "his_warehouse", "item", "his_item_code", "qty", "status", "error_message"],
                          order_by="consumed_on desc", limit=500)
    if admin:
        stats = dict(frappe.db.sql(f"""SELECT status, COUNT(*) FROM `tab{VOUCHER}` WHERE DATE(consumed_on) >= %s GROUP BY status""",
                                   add_days(nowdate(), -30)))
    else:  # UX-R10-G4-01: thống kê theo phạm vi kho / khoa của người xem (cùng quyền như danh sách)
        stats = {}
        for st in frappe.get_list(VOUCHER, filters={"consumed_on": [">=", add_days(nowdate(), -30)]}, pluck="status",
                                  limit_page_length=0):
            stats[st] = stats.get(st, 0) + 1
    return {"rows": rows, "stats": stats}


@frappe.whitelist(methods=["POST"])
def retry_all(status=None):
    admin = _his_guard()
    if not admin and not frappe.has_permission(VOUCHER, "write"):  # UX-R3-G2-09
        frappe.throw(_("Không có quyền xử lý lại hàng chờ tiêu hao HIS"), frappe.PermissionError)
    out = {}
    for n in (frappe.get_all if admin else frappe.get_list)(VOUCHER, filters={"docstatus": 0, "status": ["in", [status] if status else [MAP_ERR, SHORT]]}, pluck="name"):
        st = process(frappe.get_doc(VOUCHER, n), manual=True)
        out[st] = out.get(st, 0) + 1
    return out


def purge_logs():
    """BR03: log tích hợp giữ N ngày (mặc định 90)."""
    days = cint(frappe.db.get_single_value("SupplyCore Settings", "his_log_retention_days") or 90)
    frappe.db.delete("SC Integration Log", {"received_at": ["<", add_days(nowdate(), -days)]})


def encounters_for_batch(batch_no):
    """AC03: các lượt khám đã dùng lô (chỉ mã lượt khám, không có tên người bệnh)."""
    return frappe.db.sql(f"""SELECT c.encounter_id, c.consumed_on, c.department, c.warehouse, c.service, -SUM(s.qty_change) qty
        FROM `tabSC Stock Ledger Entry` s JOIN `tab{VOUCHER}` c ON c.name = s.voucher_no
        WHERE s.voucher_type = %s AND s.batch = %s AND s.is_cancelled = 0 AND s.qty_change < 0 AND c.docstatus = 1
        GROUP BY c.name ORDER BY c.consumed_on""", (VOUCHER, batch_no), as_dict=True)
