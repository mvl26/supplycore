"""Retest lượt 6 nhóm G4: R-07 bản ghi không khoa, PO khẩn từ cảnh báo (kho nhận / liên kết MR), xuất–nhập lại không
cộng dồn dấu ', lọc PII HIS cho khóa phân loại, phân công cảnh báo / câu thiếu quyền, Dashboard định dạng + ẩn nút theo quyền."""

import base64
import os

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import nowdate

BHYT = "test.bhyt@sc.local"
BUYER = "test.purchaser@sc.local"

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONT = os.path.join(os.path.dirname(APP), "frontend", "src")


def _read(*p):
    return open(os.path.join(*p), encoding="utf-8").read()


def _alert(alert_type, ref_dt=None, ref_name=None, assigned=None):
    d = frappe.get_doc({"doctype": "SC Alert", "alert_type": alert_type, "severity": "Warning", "alert_date": nowdate(),
                        "title": f"TEST R6G4 {alert_type} {frappe.generate_hash(length=6)}",
                        "reference_doctype": ref_dt, "reference_name": ref_name, "assigned_to": assigned})
    d.insert(ignore_permissions=True)
    return frappe.get_doc("SC Alert", d.name)


class TestUxR6G4(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # R6-G4-01: R-07 không lỗi khi có bản ghi HIS không có khoa
    def test_r6g4_01_r07_null_department(self):
        from supplycore.utils import dept_cost
        rec = frappe.db.get_value("SC Consumption Record", {"docstatus": 1, "status": "Đã trừ kho"},
                                  ["name", "consumed_on"], as_dict=True)
        if not rec:
            self.skipTest("chưa có bản ghi tiêu hao HIS")
        frappe.db.set_value("SC Consumption Record", rec.name, "department", None, update_modified=False)
        m = str(rec.consumed_on)[:7]
        out = dept_cost.r07(m, m)
        self.assertTrue(out["available"])
        names = [r["department"] for r in out["rows"]]
        self.assertNotIn(None, names)
        self.assertIn("(Chưa xác định khoa)", names)
        self.assertEqual(names[-1], "(Chưa xác định khoa)")

    # R6-G4-02: PO khẩn — kho nhận thật, gắn MR, MR không bị gộp lại, không toast "Thiếu đơn giá"
    def test_r6g4_02_urgent_po_warehouse_and_link(self):
        item = frappe.db.sql("""SELECT i.item FROM `tabSC Purchase Order Item` i JOIN `tabSC Purchase Order` po ON po.name = i.parent
            JOIN `tabSC Item` it ON it.name = i.item AND it.disabled = 0 WHERE po.docstatus = 1 LIMIT 1""")
        if not item:
            self.skipTest("thiếu vật tư có đơn mua")
        item = item[0][0]
        a = _alert("low_stock", "SC Item", item)
        r = a.action_create_purchase_order()
        po = frappe.get_doc("SC Purchase Order", r["po"])
        wh_type = frappe.db.get_value("SC Warehouse", po.items[0].warehouse, "warehouse_type")
        self.assertNotIn(wh_type, ("Transit", "Quarantine"))
        self.assertTrue(po.sc_mr_links)
        mr = po.sc_mr_links[0].material_request
        self.assertEqual(po.material_request, mr)
        # UX-R7-G4-05: MR nháp giữ Nháp (không gán thẳng Đã đặt hàng), có ghi nhận đơn mua khẩn
        self.assertEqual(frappe.db.get_value("SC Material Request", mr, "status"), "Draft")
        self.assertIn(po.name, frappe.db.get_value("SC Material Request", mr, "remarks") or "")
        # lưu lại MR nháp vẫn Nháp, trình duyệt bị chặn (đã đặt hàng khẩn)
        d = frappe.get_doc("SC Material Request", mr)
        d.flags.ignore_permissions = True
        d.save()
        self.assertEqual(d.status, "Draft")
        self.assertRaises(frappe.ValidationError, d.submit)
        # xóa đơn mua nháp → MR về Nháp
        frappe.delete_doc("SC Purchase Order", po.name, ignore_permissions=True, force=True)
        self.assertEqual(frappe.db.get_value("SC Material Request", mr, "status"), "Draft")

    def test_r6g4_02_receiving_warehouse_never_transit(self):
        from supplycore.m11_dashboard.doctype.sc_alert.sc_alert import SCAlert
        item = frappe.db.get_value("SC Item", {"disabled": 0, "is_stock_item": 1}, "name")
        if not item:
            self.skipTest("thiếu vật tư")
        wh = SCAlert._receiving_warehouse(item)
        self.assertNotIn(frappe.db.get_value("SC Warehouse", wh, "warehouse_type"), ("Transit", "Quarantine"))

    def test_r6g4_02_frontend_open_mr(self):
        panel = _read(FRONT, "components", "ActionPanel.vue")
        self.assertIn("result.value[nav.from] ?? result.value.result", panel)
        mr_src = _read(APP, "supplycore", "doctype", "sc_material_request", "sc_material_request.py")
        self.assertIn("sc_from_alert", mr_src)

    # R6-G4-03: xuất rồi nhập lại không cộng dồn dấu '
    def test_r6g4_03_unescape_roundtrip(self):
        from supplycore.utils.safe_export import csv_cell, unescape_cell
        for v in ["- Bổ sung theo y lệnh", "+ Ca mổ cấp cứu", "=HYPERLINK(1)", "@SUM(1)", "\tx", "bình thường", "-100", "'abc"]:
            self.assertEqual(unescape_cell(csv_cell(v)), v)
        self.assertEqual(unescape_cell("''- x"), "''- x")  # chỉ bỏ dấu ' đứng ngay trước ký tự công thức
        from supplycore.api.data_io import _parse_payload
        raw = "name,remarks\nX-1,'- Bổ sung\nX-2,'+ Ca mổ\nX-3,'abc\n".encode("utf-8")
        _h, rows, _s = _parse_payload(base64.b64encode(raw).decode(), "csv")
        self.assertEqual([r["remarks"] for r in rows], ["- Bổ sung", "+ Ca mổ", "'abc"])
        from supplycore.api.voucher_io import _map_rows
        recs = _map_rows([["Ghi chú", "Mã"], ["'- a", "1"]], [("Ghi chú", "remarks"), ("Mã", "code")])
        self.assertEqual(recs[0]["remarks"], "- a")

    # R6-G4-04: khóa phân loại người bệnh không bị coi là PII
    def test_r6g4_04_pii_classification_keys(self):
        from supplycore.utils.his_consumption import _is_pii_key
        for k in ("loai_benh_nhan", "patient_type", "patientType", "doi_tuong_benh_nhan", "nhom_benh_nhan", "doi_tuong_kcb"):
            self.assertFalse(_is_pii_key(k), k)
        for k in ("patient_full_name", "ho_ten_benh_nhan", "so_cccd", "ngay_sinh_bn", "the_bhyt", "patientName", "HoTen",
                  "sdt_bn", "dia_chi", "patient", "patient_name_type", "loai_the_bhyt"):
            self.assertTrue(_is_pii_key(k), k)

    # R6-G4-05: phân công không tải lại khi mất quyền; câu thiếu quyền mặc định không lộ email, tên tiếng Việt
    def test_r6g4_05_assign_and_permission_message(self):
        users = frappe.get_all("Has Role", filters={"role": "SupplyCore Manager", "parenttype": "User"}, pluck="parent")
        users = [u for u in users if frappe.db.get_value("User", u, "enabled") and u != "Administrator"]
        if not users:
            self.skipTest("thiếu tài khoản QL")
        a = _alert("low_stock")
        r = a.assign_alert(users[0])
        self.assertIn("can_read", r)
        self.assertTrue(r.get("assigned_to_name"))
        js = _read(FRONT, "actions.js")
        self.assertIn("leaveTo", js)
        csv = _read(APP, "translations", "vi.csv")
        self.assertIn("User {0} does not have doctype access via role permission for document {1}", csv)
        frappe.local.lang = "vi"
        frappe.cache.delete_value("translations_from_apps")
        from frappe.translate import get_translations_from_apps
        tr = get_translations_from_apps("vi")
        msg = tr["User {0} does not have doctype access via role permission for document {1}"].format(
            "test.bhyt@sc.local", tr.get("SC Transfer Request", "SC Transfer Request"))
        self.assertNotIn("@", msg)
        self.assertIn("Yêu cầu chuyển kho", msg)

    # R6-G4-06: Dashboard dùng định dạng chung; vai chỉ xem không thấy nút xử lý cảnh báo
    def test_r6g4_06_dashboard_and_can_act(self):
        dash = _read(FRONT, "pages", "Dashboard.vue")
        self.assertNotIn("toFixed(1) + ' tr'", dash)
        self.assertIn("fmtShort as _fmtShort", dash)
        self.assertIn("d.sc_can_act !== 0", _read(FRONT, "actions.js"))
        if not frappe.db.exists("User", BHYT):
            self.skipTest("thiếu tài khoản BHYT")
        a = _alert("low_stock")
        from supplycore.api.frontend import get_doc
        self.assertEqual(get_doc("SC Alert", a.name).get("sc_can_act"), 1)
        frappe.set_user(BHYT)
        if frappe.has_permission("SC Alert", "read", doc=a.name):
            self.assertEqual(get_doc("SC Alert", a.name).get("sc_can_act"), 0)
