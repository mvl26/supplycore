"""F25-E2 — Cảm biến gửi nhiệt độ, độ ẩm: POST /api/method/supplycore.api.env.push

Header X-SC-Sensor-Token (hoặc tham số token) = Cấu hình hệ thống › Token API cảm biến. Giới hạn 120 lần / giờ / cảm biến.
Tham số: sensor_id, temperature, humidity, reading_time (ISO, mặc định bây giờ).
"""

import hmac

import frappe
from frappe import _
from frappe.utils import flt
from frappe.utils.password import get_decrypted_password

RATE = 120


def _token_ok(token):
    expected = get_decrypted_password("SupplyCore Settings", "SupplyCore Settings", "env_sensor_token", raise_exception=False)
    return bool(expected) and bool(token) and hmac.compare_digest(str(expected), str(token))


def _limited(sensor_id):
    r = frappe.cache()
    key = r.make_key(f"supplycore:env_push:{sensor_id}")
    n = r.incr(key)
    if n == 1:
        r.expire(key, 3600)
    return n > RATE


@frappe.whitelist(allow_guest=True, methods=["POST"])
def push(sensor_id=None, temperature=None, humidity=None, reading_time=None, token=None):
    token = (frappe.get_request_header("X-SC-Sensor-Token") if getattr(frappe.local, "request", None) else None) or token
    if not _token_ok(token):
        frappe.throw(_("Token cảm biến không hợp lệ"), frappe.AuthenticationError)
    if not sensor_id:
        frappe.throw(_("Thiếu sensor_id"))
    if _limited(sensor_id):
        frappe.throw(_("Vượt giới hạn gửi"), frappe.RateLimitExceededError)
    point = frappe.db.get_value("SC Monitoring Point", {"sensor_id": sensor_id, "is_active": 1})
    if not point:
        frappe.throw(_("Không có điểm đo gắn cảm biến {0}").format(sensor_id), frappe.DoesNotExistError)
    doc = frappe.get_doc({"doctype": "SC Environment Reading", "point": point, "source": "Cảm biến",
                          "temperature": None if temperature in (None, "") else flt(temperature),
                          "humidity": None if humidity in (None, "") else flt(humidity),
                          "reading_time": reading_time or None})
    doc.flags.ignore_permissions = True
    doc.insert()
    return {"name": doc.name, "out_of_range": doc.out_of_range, "incident": doc.incident}
