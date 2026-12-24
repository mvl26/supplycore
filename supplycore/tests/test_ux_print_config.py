"""PRINT-CFG — Mẫu in tự cấu hình. bench --site <site> run-tests --module supplycore.tests.test_ux_print_config"""

import json

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.api import print as print_api
from supplycore.api import print_template as api
from supplycore.utils import print_template as ptl

PO = "SC Purchase Order"


def _po():
    n = frappe.get_all(PO, filters={"docstatus": ["<", 2]}, pluck="name", limit=1, order_by="modified desc")
    return n[0] if n else None


class TestPrintConfig(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.po = _po()
        if not self.po:
            self.skipTest("Chưa có đơn đặt hàng nào để in thử")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _make(self, name="Đơn hàng thử PRINT-CFG", **kw):
        d = api.new_config(PO, based_on="PF-05 Đơn đặt hàng")["doc"]
        d["template_name"] = name
        # ẩn cột "Mã VT", đổi chức danh ô ký thứ 2
        for c in d["columns"]:
            if c["fieldname"] == "item":
                c["hidden"] = 1
            if c["fieldname"] == "amount":
                c["label"] = "Thành tiền (đồng)"
        d["signers"] = [{"title": "Người lập", "name": ""}, {"title": "Trưởng phòng Vật tư duyệt", "name": ""}]
        d["title"] = "ĐƠN ĐẶT HÀNG TÙY CHỈNH"
        d["form_no"] = "01-ĐH"
        d.update(kw)
        return api.save_template(json.dumps(d, ensure_ascii=False))

    def test_quick_template_renders_title_columns_signers(self):
        r = self._make()
        self.assertTrue(frappe.db.exists("Print Format", r["print_format"]))
        pf = frappe.get_doc("Print Format", r["print_format"])
        self.assertEqual((pf.standard, pf.custom_format, pf.doc_type), ("No", 1, PO))
        html = frappe.get_print(PO, self.po, r["print_format"], no_letterhead=1)
        self.assertIn("ĐƠN ĐẶT HÀNG TÙY CHỈNH", html)
        self.assertIn("Mẫu số: 01-ĐH", html)
        self.assertIn("Thành tiền (đồng)", html)
        self.assertIn("Trưởng phòng Vật tư duyệt", html)
        self.assertNotIn("<th>Mã VT</th>", html)
        self.assertIn(self.po, html)

    def test_default_first_in_print_menu(self):
        r = self._make()
        api.set_default(PO, r["name"])
        out = print_api.formats(PO, self.po)
        self.assertEqual(out["formats"][0], r["print_format"])
        self.assertEqual(out["default"], r["print_format"])
        self.assertIn("PF-05 Đơn đặt hàng", out["formats"])
        # tắt mẫu → quay về mẫu chuẩn
        api.set_enabled(r["name"], 0)
        out = print_api.formats(PO, self.po)
        self.assertNotIn(r["print_format"], out["formats"])
        self.assertEqual(out["default"], "PF-05 Đơn đặt hàng")

    def test_advanced_syntax_error_blocked(self):
        d = api.new_config(PO, mode=ptl.MODE_ADV)["doc"]
        d["template_name"] = "Mẫu lỗi PRINT-CFG"
        d["html"] = "<h1>{{ doc.name }}</h1>\n{% if doc.name %}\n<p>thiếu endif</p>"
        with self.assertRaises(frappe.ValidationError) as cm:
            api.save_template(json.dumps(d))
        self.assertIn("dòng", str(cm.exception))
        self.assertFalse(frappe.db.exists("Print Format", "Mẫu lỗi PRINT-CFG"))
        d["html"] = "<h1>{{ doc.name }}</h1>{{ doc.items[0].item_name if doc.items else '' }}"
        r = api.save_template(json.dumps(d))
        self.assertIn(self.po, frappe.get_print(PO, self.po, r["print_format"], no_letterhead=1))

    def test_non_admin_cannot_edit_advanced(self):
        d = api.new_config(PO, mode=ptl.MODE_ADV)["doc"]
        d["template_name"] = "Mẫu NC PRINT-CFG"
        d["html"] = "<h1>{{ doc.name }}</h1>"
        r = api.save_template(json.dumps(d))
        user = self._manager_user()
        frappe.set_user(user)
        self.assertFalse(ptl.is_adv_admin())
        doc = api.get_template(r["name"])["doc"]
        doc["html"] = "<h2>{{ doc.name }}</h2>"
        with self.assertRaises(frappe.PermissionError):
            api.save_template(json.dumps(doc, default=str))
        d2 = api.new_config(PO)["doc"]  # cấu hình nhanh vẫn được
        d2["template_name"] = "Mẫu nhanh TP PRINT-CFG"
        d2["mode"] = ptl.MODE_ADV
        d2["html"] = "<b>x</b>"
        with self.assertRaises(frappe.PermissionError):
            api.save_template(json.dumps(d2))
        d2["mode"] = ptl.MODE_QUICK
        self.assertTrue(api.save_template(json.dumps(d2))["name"])
        api.set_default(PO, r["name"])  # đặt mặc định mẫu nâng cao: được
        with self.assertRaises(frappe.PermissionError):
            api.new_config(PO, mode=ptl.MODE_ADV)

    def test_standard_format_unchanged(self):
        html = frappe.get_print(PO, self.po, "PF-05 Đơn đặt hàng", no_letterhead=1)
        self.assertIn("Đơn đặt hàng", html)
        self.assertIn(self.po, html)
        self.assertEqual(frappe.db.get_value("Print Format", "PF-05 Đơn đặt hàng", "standard"), "Yes")

    def test_preview_and_overview(self):
        d = api.new_config(PO)["doc"]
        out = api.preview(PO, self.po, data=json.dumps(d))
        self.assertIn(self.po, out["html"])
        rows = {r["doctype"]: r for r in api.overview()["doctypes"]}
        self.assertIn("PF-05 Đơn đặt hàng", rows[PO]["standard"])
        self.assertIn("SC Purchase Invoice", rows)

    def test_reject_pf_prefix_and_duplicate(self):
        with self.assertRaises(frappe.ValidationError):
            self._make(name="PF-99 Giả mẫu chuẩn")
        with self.assertRaises(frappe.ValidationError):
            self._make(name="PF-05 Đơn đặt hàng")

    def _manager_user(self):
        email = "pcfg.manager@test.local"
        if not frappe.db.exists("User", email):
            u = frappe.get_doc({"doctype": "User", "email": email, "first_name": "PCFG", "send_welcome_email": 0,
                                "roles": [{"role": "SupplyCore Manager"}]})
            u.flags.ignore_permissions = True
            u.insert()
        return email
