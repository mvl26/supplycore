"""F25 — Theo dõi nhiệt độ, độ ẩm kho.

- SC Monitoring Point: ngưỡng mặc định theo loại (tủ lạnh 2–8 °C, tủ âm, kho ≤ 30 °C / ≤ 75 %); ngưỡng phải chặt hơn
  điều kiện bảo quản của hàng đang cất (BR03, cảnh báo)
- SC Environment Reading: không ở tương lai (BR02), không sửa sau 24 giờ trừ ghi chú (BR01); ngoài ngưỡng → bắt buộc
  hành động (nhập tay), alert env_out_of_range, mở / gộp sự cố (AC01, E2)
- SC Environment Incident: tự liệt kê hàng tồn tại điểm đo; quyết định Biệt trữ / Hủy → phiếu đổi trạng thái lô F23 (E3)
- hourly_check: nhắc đến giờ đo; quá N giờ chưa đo → alert env_missed_reading (E1, AC02)
- monthly_log_html: sổ theo dõi tháng PF-23 (AC03)
"""

import re
from datetime import datetime, timedelta

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, flt, get_datetime, getdate, now, now_datetime

from supplycore.utils import settings

DEFAULTS = {"Tủ lạnh 2–8 °C": (2, 8, None, None), "Tủ âm": (-25, -15, None, None), "Kho": (15, 30, None, 75)}
EDIT_HOURS = 24
FUTURE_SKEW_MIN = 5
MANAGER_ROLES = {"SupplyCore Manager", "System Manager"}


def _none(v):
    return v is None or v == ""


def temp_range(p):
    """Cột Float của Frappe không NULL: cặp min = max = 0 nghĩa là không đặt ngưỡng."""
    lo, hi = p.get("temp_min"), p.get("temp_max")
    if _none(lo) and _none(hi) or (flt(lo) == 0 and flt(hi) == 0):
        return None, None
    return (None if _none(lo) else flt(lo)), (None if _none(hi) else flt(hi))


def rh_range(p):
    lo, hi = flt(p.get("rh_min")), flt(p.get("rh_max"))
    return (lo or None), (hi or None)


def _val(v, humidity=False):
    """Giá trị đo: độ ẩm 0 = không đo."""
    if _none(v) or (humidity and flt(v) == 0):
        return None
    return flt(v)


def slots(point):
    out = []
    for t in re.split(r"[,;\s]+", point.reading_times or ""):
        m = re.fullmatch(r"(\d{1,2})[:hH](\d{2})", t.strip())
        if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
            out.append((int(m.group(1)), int(m.group(2))))
    return sorted(set(out))


# ---------------------------------------------------------------------------
# Điểm đo
# ---------------------------------------------------------------------------
def validate_point(doc):
    d = DEFAULTS.get(doc.point_type)
    if d:
        if temp_range(doc) == (None, None):
            doc.temp_min, doc.temp_max = d[0], d[1]
        if rh_range(doc) == (None, None) and d[3]:
            doc.rh_min, doc.rh_max = d[2] or 0, d[3]
    lo, hi = temp_range(doc)
    if lo is not None and hi is not None and lo >= hi:
        frappe.throw(_("Nhiệt độ tối thiểu phải nhỏ hơn tối đa"))
    rlo, rhi = rh_range(doc)
    if rlo is not None and rhi is not None and rlo >= rhi:
        frappe.throw(_("Độ ẩm tối thiểu phải nhỏ hơn tối đa"))
    sl = slots(doc)
    if doc.reading_times and not sl:
        frappe.throw(_("Giờ đo không hợp lệ — ví dụ 08:00, 15:00"))
    if sl:
        doc.reading_times = ", ".join(f"{h:02d}:{m:02d}" for h, m in sl)
        doc.readings_per_day = len(sl)
    if doc.bin_location and frappe.db.get_value("Bin Location", doc.bin_location, "warehouse") != doc.warehouse:
        frappe.throw(_("Vị trí {0} không thuộc kho {1}").format(doc.bin_location, doc.warehouse))
    warn = looser_than_items(doc)
    if warn:  # BR03
        frappe.msgprint(_("Ngưỡng của điểm đo rộng hơn điều kiện bảo quản của hàng đang cất: {0}").format("; ".join(warn)),
                        indicator="orange", title=_("F25-BR03"))


def looser_than_items(point):
    rows = frappe.db.sql("""SELECT DISTINCT i.storage_condition FROM `tabSC Stock Ledger Entry` sle
        JOIN `tabSC Item` i ON i.name = sle.item WHERE sle.is_cancelled = 0 AND sle.warehouse = %s
          AND IFNULL(i.storage_condition, '') != '' GROUP BY sle.item, i.storage_condition HAVING SUM(sle.qty_change) > 0""",
                         point.warehouse)
    out = []
    for (c,) in rows:
        sc = frappe.get_cached_value("SC Storage Condition", c, ["temp_min", "temp_max", "humidity_max"], as_dict=True)
        if not sc:
            continue
        bad = []
        plo, phi = temp_range(point)
        clo, chi = temp_range(sc)
        if clo is not None and (plo is None or plo < clo):
            bad.append(_("tối thiểu {0} °C").format(clo))
        if chi is not None and (phi is None or phi > chi):
            bad.append(_("tối đa {0} °C").format(chi))
        if flt(sc.humidity_max) and (rh_range(point)[1] is None or rh_range(point)[1] > flt(sc.humidity_max)):
            bad.append(_("độ ẩm ≤ {0} %").format(flt(sc.humidity_max)))
        if bad:
            out.append(f"{c} ({', '.join(bad)})")
    return out


# ---------------------------------------------------------------------------
# Lần đo
# ---------------------------------------------------------------------------
def deviation(point, t, h):
    """→ mức lệch lớn nhất so với ngưỡng (0 nếu trong ngưỡng)."""
    dev = 0.0
    lo, hi = temp_range(point)
    if t is not None:
        if lo is not None:
            dev = max(dev, lo - t)
        if hi is not None:
            dev = max(dev, t - hi)
    rlo, rhi = rh_range(point)
    if h is not None:
        if rlo is not None:
            dev = max(dev, rlo - h)
        if rhi is not None:
            dev = max(dev, h - rhi)
    return round(dev, 2)


def validate_reading(doc):
    point = frappe.get_cached_doc("SC Monitoring Point", doc.point)
    if not point.is_active:
        frappe.throw(_("Điểm đo {0} đã ngừng theo dõi").format(doc.point))
    if _none(doc.temperature) and _val(doc.humidity, True) is None:
        frappe.throw(_("Nhập nhiệt độ hoặc độ ẩm"))
    doc.reading_time = doc.reading_time or now()
    if get_datetime(doc.reading_time) > add_to_date(now_datetime(), minutes=FUTURE_SKEW_MIN):  # BR02
        frappe.throw(_("Thời điểm đo không được ở tương lai"), title=_("F25-BR02"))
    if doc.is_new():
        doc.recorded_by = doc.recorded_by or (frappe.session.user if frappe.session.user != "Guest" else None)
    else:  # BR01
        old = doc.get_doc_before_save()
        if old and get_datetime(old.creation) < add_to_date(now_datetime(), hours=-EDIT_HOURS):
            changed = [f for f in ("point", "reading_time", "temperature", "humidity", "source", "action_taken")
                       if str(old.get(f) or "") != str(doc.get(f) or "")]
            if changed:
                frappe.throw(_("Bản ghi đo quá {0} giờ — chỉ thêm ghi chú").format(EDIT_HOURS), title=_("F25-BR01"))
    t = _val(doc.temperature)
    h = _val(doc.humidity, True)
    doc.deviation = deviation(point, t, h)
    doc.out_of_range = 1 if doc.deviation > 0 else 0
    if doc.out_of_range and doc.source != "Cảm biến" and not (doc.action_taken or "").strip():  # AC01
        frappe.throw(_("Ngoài ngưỡng ({0}) — bắt buộc ghi hành động đã làm").format(_range_text(point)), title=_("F25-AC01"))


def _vn(x):
    return f"{x:g}".replace(".", ",")


def _bound(lo, hi, unit, prefix=""):
    """UX-V17-05: "2–8 °C", "RH ≤ 75%", "≥ 15 °C" — không in "–75" khi thiếu cận dưới; số kiểu Việt."""
    if lo is not None and hi is not None:
        return f"{prefix}{_vn(lo)}–{_vn(hi)}{unit}"
    if hi is not None:
        return f"{prefix}≤ {_vn(hi)}{unit}"
    return f"{prefix}≥ {_vn(lo)}{unit}"


def _range_text(p):
    parts = []
    lo, hi = temp_range(p)
    if lo is not None or hi is not None:
        parts.append(_bound(lo, hi, " °C"))
    rlo, rhi = rh_range(p)
    if rlo is not None or rhi is not None:
        parts.append(_bound(rlo, rhi, "%", "RH "))
    return ", ".join(parts)


def after_reading(doc):
    point = frappe.get_cached_doc("SC Monitoring Point", doc.point)
    last = frappe.db.get_value("SC Monitoring Point", doc.point, "last_reading_time")
    if not last or get_datetime(doc.reading_time) >= get_datetime(last):
        frappe.db.set_value("SC Monitoring Point", doc.point, {
            "last_reading_time": doc.reading_time, "last_temperature": flt(doc.temperature), "last_humidity": flt(doc.humidity),
            "last_out_of_range": doc.out_of_range}, update_modified=False)
    inc = frappe.db.get_value("SC Environment Incident", {"point": doc.point, "docstatus": 0, "status": "Mở"},
                              ["name", "end_time"], as_dict=True, order_by="start_time desc")
    if doc.out_of_range:
        if inc:  # E2: ngoài ngưỡng liên tiếp → gộp một sự cố
            i = frappe.get_doc("SC Environment Incident", inc.name)
            i.end_time = None
        else:
            i = frappe.get_doc({"doctype": "SC Environment Incident", "point": doc.point, "start_time": doc.reading_time})
            fill_affected(i)
        i.reading_count = cint(i.reading_count) + 1
        if not _none(doc.temperature):
            t = flt(doc.temperature)
            i.min_temperature = t if _none(i.min_temperature) or i.is_new() else min(flt(i.min_temperature), t)
            i.max_temperature = t if _none(i.max_temperature) or i.is_new() else max(flt(i.max_temperature), t)
        i.max_deviation = max(flt(i.max_deviation), flt(doc.deviation))
        i.flags.ignore_permissions = True
        i.save()
        doc.db_set("incident", i.name, update_modified=False)
        if not inc:
            _alert("env_out_of_range", point, doc, i.name, "Critical",
                   _("{0}: {1} ngoài ngưỡng {2} — sự cố {3}").format(point.point_name, _value_text(doc), _range_text(point), i.name))
    elif inc and not inc.end_time:
        frappe.db.set_value("SC Environment Incident", inc.name, "end_time", doc.reading_time, update_modified=False)


def _value_text(doc):
    p = []
    if _val(doc.temperature) is not None:
        p.append(f"{flt(doc.temperature):g} °C")
    if _val(doc.humidity, True) is not None:
        p.append(f"{flt(doc.humidity):g} %")
    return " / ".join(p)


def _alert(kind, point, ref, ref_name, severity, title):
    users = {point.responsible_user} | set(frappe.get_all("Has Role", filters={"role": "SupplyCore Manager", "parenttype": "User"},
                                                          pluck="parent", limit=5))
    users = {u for u in users if u and u not in ("Administrator", "Guest")} or {None}
    for u in users:
        frappe.get_doc({"doctype": "SC Alert", "alert_type": kind, "severity": severity, "alert_date": now(),
                        "reference_doctype": "SC Environment Incident" if ref_name and kind == "env_out_of_range" else "SC Monitoring Point",
                        "reference_name": ref_name or point.name, "assigned_to": u, "title": title}).insert(ignore_permissions=True)


def guard_delete(doc):
    if get_datetime(doc.creation) < add_to_date(now_datetime(), hours=-EDIT_HOURS) and frappe.session.user != "Administrator":
        frappe.throw(_("Không xóa bản ghi đo quá {0} giờ").format(EDIT_HOURS), title=_("F25-BR01"))


# ---------------------------------------------------------------------------
# Sự cố
# ---------------------------------------------------------------------------
def fill_affected(inc):
    """Hàng đang tồn tại kho của điểm đo (theo lô)."""
    wh = frappe.db.get_value("SC Monitoring Point", inc.point, "warehouse")
    rows = frappe.db.sql("""SELECT sle.item, sle.batch, sle.warehouse, SUM(sle.qty_change) AS qty, i.storage_condition
        FROM `tabSC Stock Ledger Entry` sle JOIN `tabSC Item` i ON i.name = sle.item
        WHERE sle.is_cancelled = 0 AND sle.warehouse = %s GROUP BY sle.item, sle.batch, sle.warehouse HAVING qty > 0
        ORDER BY i.storage_condition DESC, sle.item""", wh, as_dict=True)
    inc.set("affected_items", [dict(r) for r in rows])


def validate_incident(doc):
    if doc.end_time and get_datetime(doc.end_time) < get_datetime(doc.start_time):
        frappe.throw(_("Kết thúc phải sau bắt đầu"))
    if doc.is_new() and not doc.affected_items:
        fill_affected(doc)


def before_submit_incident(doc):
    if frappe.session.user != "Administrator" and not (MANAGER_ROLES & set(frappe.get_roles())):
        frappe.throw(_("Quản lý kho duyệt xử lý sự cố"), frappe.PermissionError)
    if not doc.decision:
        frappe.throw(_("Chọn quyết định: Giữ nguyên / Biệt trữ / Hủy"))
    if not (doc.assessment or "").strip():
        frappe.throw(_("Ghi đánh giá ảnh hưởng tới hàng"))
    doc.approved_by = frappe.session.user
    doc.status = "Đã xử lý"
    doc.end_time = doc.end_time or now()


def on_submit_incident(doc):
    """E3: Biệt trữ / Hủy → phiếu đổi trạng thái lô (F23) sang Biệt trữ cho các lô bị ảnh hưởng."""
    if doc.decision not in ("Biệt trữ", "Hủy"):
        return
    from supplycore.utils.batch_status import AVAILABLE
    done, failed = 0, []
    for r in doc.affected_items:
        if not r.batch or flt(r.qty) <= 0:
            continue
        if (frappe.db.get_value("SC Batch", r.batch, "sc_batch_status") or AVAILABLE) != AVAILABLE:
            continue
        ch = frappe.get_doc({"doctype": "SC Batch Status Change", "batch": r.batch, "item": r.item, "to_status": "Biệt trữ",
                             "warehouse": r.warehouse, "qty": r.qty,
                             "reason": _("Sự cố nhiệt độ/độ ẩm {0} ({1}): {2}").format(doc.name, doc.decision, doc.assessment)})
        ch.flags.ignore_permissions = True
        frappe.db.savepoint("f25_status")  # HDND-D-06: savepoint tường minh (không dùng with)
        try:
            ch.insert()
            ch.submit()
            done += 1
        except Exception as e:
            frappe.db.rollback(save_point="f25_status")
            failed.append(f"{r.batch}: {e}")
            ch = None
        if ch:
            r.db_set("status_change", ch.name, update_modified=False)
    msg = _("Đã chuyển {0} lô sang Biệt trữ").format(done)
    if doc.decision == "Hủy":
        msg += _(" — lập biên bản hủy (SC Disposal Request) cho các lô này")
    if failed:
        msg += _("; không chuyển được: {0}").format("; ".join(failed[:5]))
    frappe.msgprint(msg, indicator="orange" if failed else "green")


# ---------------------------------------------------------------------------
# Lịch đo
# ---------------------------------------------------------------------------
def _has_reading(point, f, t):
    return frappe.db.exists("SC Environment Reading", {"point": point, "reading_time": ["between", [f, t]]})


def hourly_check(at=None):
    """Nhắc đến giờ đo; quá env_missed_after_hours chưa có lần đo → alert env_missed_reading (E1, AC02)."""
    at = get_datetime(at) if at else now_datetime()
    missed_h = cint(settings.get("env_missed_after_hours") or 2)
    n = 0
    for p in frappe.get_all("SC Monitoring Point", filters={"is_active": 1, "reading_times": ["is", "set"]},
                            fields=["name", "point_name", "reading_times", "responsible_user", "sensor_id", "warehouse", "creation"]):
        # UX-Q04: xét cả giờ đo hôm qua — job lỡ chạy (máy chủ tắt, scheduler dừng) vẫn bắt được lần bỏ đo
        for day, (h, m) in [(d, hm) for d in (at.date() - timedelta(days=1), at.date()) for hm in slots(p)]:
            slot = datetime.combine(day, datetime.min.time()).replace(hour=h, minute=m)
            if p.creation and day < get_datetime(p.creation).date():
                continue  # điểm đo chưa lập vào ngày đó
            win_from = slot - timedelta(hours=1)
            if slot <= at < slot + timedelta(hours=1) and p.responsible_user and not _has_reading(p.name, win_from, at):
                key = f"supplycore:env_remind:{p.name}:{slot:%Y%m%d%H%M}"
                if not frappe.cache().get_value(key):
                    frappe.cache().set_value(key, 1, expires_in_sec=7200)
                    _notify(p.responsible_user, _("Đến giờ đo nhiệt độ, độ ẩm: {0} ({1:%H:%M})").format(p.point_name, slot), p.name)
            if at >= slot + timedelta(hours=missed_h) and not _has_reading(p.name, win_from, slot + timedelta(hours=missed_h)):
                title = _("{0}: bỏ lần đo {1:%H:%M} ngày {1:%d/%m/%Y}").format(p.point_name, slot)
                if frappe.db.exists("SC Alert", {"alert_type": "env_missed_reading", "reference_name": p.name, "title": title}):
                    continue
                _alert("env_missed_reading", frappe._dict(p, name=p.name), None, None, "Warning", title)
                n += 1
    return n


def _notify(user, subject, point):
    try:
        frappe.get_doc({"doctype": "Notification Log", "for_user": user, "type": "Alert", "subject": subject,
                        "document_type": "SC Monitoring Point", "document_name": point}).insert(ignore_permissions=True)
    except Exception:
        frappe.log_error(title="F25 nhắc đo", message=frappe.get_traceback())


# ---------------------------------------------------------------------------
# Màn hình, sổ tháng
# ---------------------------------------------------------------------------
@frappe.whitelist()
def overview():
    from supplycore.utils.scope import warehouse_condition
    pts = frappe.db.sql(f"""SELECT name, point_name, warehouse, bin_location, point_type, temp_min, temp_max, rh_min, rh_max,
            reading_times, sensor_id, last_reading_time, last_temperature, last_humidity, last_out_of_range, is_active
        FROM `tabSC Monitoring Point` WHERE is_active = 1 {warehouse_condition('warehouse')} ORDER BY warehouse, point_name""",
                        as_dict=True)
    for p in pts:
        p.open_incident = frappe.db.get_value("SC Environment Incident", {"point": p.name, "docstatus": 0, "status": "Mở"})
        p.today_count = frappe.db.count("SC Environment Reading", {"point": p.name, "reading_time": [">=", getdate()]})
    return pts


@frappe.whitelist()
def series(point, days=30):
    frappe.has_permission("SC Monitoring Point", "read", point, throw=True)
    return frappe.get_all("SC Environment Reading", filters={"point": point, "reading_time": [">=", add_to_date(now_datetime(), days=-cint(days))]},
                          fields=["name", "reading_time", "temperature", "humidity", "out_of_range", "source", "action_taken"],
                          order_by="reading_time asc", limit=5000)


def monthly_log(point, month):
    """AC03: mọi lần đo trong tháng, xếp theo ngày và giờ đo; đánh dấu ngoài ngưỡng."""
    p = frappe.get_doc("SC Monitoring Point", point)
    y, m = (int(x) for x in str(month).split("-")[:2])
    start = datetime(y, m, 1)
    end = datetime(y + (m == 12), m % 12 + 1, 1)
    rds = frappe.get_all("SC Environment Reading", filters={"point": point, "reading_time": ["between", [start, end - timedelta(seconds=1)]]},
                         fields=["reading_time", "temperature", "humidity", "out_of_range", "source", "recorded_by", "action_taken"],
                         order_by="reading_time asc", limit=20000)
    sl = slots(p)
    days = []
    d = start
    while d < end:
        day_rows = [r for r in rds if get_datetime(r.reading_time).date() == d.date()]
        cells, used = [], set()
        for h, mi in sl:
            target = d.replace(hour=h, minute=mi)
            best = min((r for r in day_rows if id(r) not in used and abs((get_datetime(r.reading_time) - target).total_seconds()) <= 7200),
                       key=lambda r: abs((get_datetime(r.reading_time) - target).total_seconds()), default=None)
            if best:
                used.add(id(best))
            cells.append(best)
        extra = [r for r in day_rows if id(r) not in used]
        days.append(frappe._dict(date=d.date(), cells=cells, extra=extra,
                                 recorder=", ".join(sorted({r.recorded_by for r in day_rows if r.recorded_by}))))
        d += timedelta(days=1)
    return frappe._dict(point=p, month=f"{m:02d}/{y}", slots=[f"{h:02d}:{mi:02d}" for h, mi in sl], days=days,
                        out=[r for r in rds if r.out_of_range], total=len(rds), range_text=_range_text(p))


@frappe.whitelist()
def monthly_log_html(point, month):
    frappe.has_permission("SC Monitoring Point", "read", point, throw=True)
    return frappe.render_template("templates/sc_print/pf23_env_log.html", {"data": monthly_log(point, month), "frappe": frappe})


@frappe.whitelist(methods=["POST"])
def record_reading(point, temperature=None, humidity=None, action_taken=None, remarks=None):
    """UX-V06 (mục 0.3 điểm 7): ghi nhiệt độ / độ ẩm tại chỗ trên app di động. Cùng kiểm tra như web
    (validate_reading: ngoài ngưỡng phải ghi hành động; after_reading: sự cố, cảnh báo)."""
    if not frappe.has_permission("SC Environment Reading", "create"):
        frappe.throw(_("Không có quyền ghi nhiệt độ"), frappe.PermissionError)
    doc = frappe.get_doc({"doctype": "SC Environment Reading", "point": point, "reading_time": now(), "source": "Tay",
                          "temperature": None if temperature in (None, "") else flt(temperature),
                          "humidity": None if humidity in (None, "") else flt(humidity),
                          "action_taken": action_taken or None, "remarks": remarks or None})
    doc.insert()
    p = frappe.get_doc("SC Monitoring Point", point)
    return {"name": doc.name, "out_of_range": cint(doc.get("out_of_range")), "incident": doc.get("incident"),
            "range": _range_text(p)}
