# UX-LINKPEEK: API xem nhanh bản ghi liên kết (panel bên phải) + đổi nhãn "Yêu cầu mua" → "Yêu cầu vật tư".
import os

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.api.peek import link_meta, peek

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONT = os.path.join(os.path.dirname(APP), "frontend", "src")


def _read(*p):
    return open(os.path.join(*p), encoding="utf-8").read()


def _make_item(code):
    if not frappe.db.exists("SC Item", code):
        uom = frappe.db.get_value("SC UOM", {}, "name") or frappe.get_doc(
            {"doctype": "SC UOM", "uom_name": "Cái LP"}).insert(ignore_permissions=True).name
        frappe.get_doc({"doctype": "SC Item", "item_code": code, "item_name": f"Vật tư thử peek {code}", "uom": uom,
                        "is_stock_item": 1}).insert(ignore_permissions=True)
    return code


class TestUxLinkPeek(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")

    def test_peek_item_fields(self):
        code = _make_item("TEST-LP-ITEM-01")
        d = peek("SC Item", code)
        self.assertEqual(d["name"], code)
        self.assertIn("Vật tư thử peek", d["title"])
        fields = {f["field"]: f for f in d["fields"]}
        self.assertTrue(6 <= len(d["fields"]) <= 12, d["fields"])
        for fn in ("item_code", "item_name", "uom"):
            self.assertIn(fn, fields)
        self.assertEqual(fields["uom"]["link_doctype"], "SC UOM")
        self.assertIn("_stock_qty", fields)  # tồn kho
        self.assertEqual(fields["item_name"]["label"], "Tên vật tư")  # nhãn tiếng Việt
        meta = frappe.get_meta("SC Item")
        for f in d["fields"]:
            df = meta.get_field(f["field"])
            if df:  # không lộ trường ẩn / permlevel
                self.assertFalse(df.hidden or df.permlevel, f["field"])

    def test_peek_formats_document(self):
        po = frappe.db.get_value("SC Purchase Order", {"docstatus": 1, "grand_total": [">", 999]},
                                 ["name", "transaction_date", "grand_total"], as_dict=True)
        if not po:
            self.skipTest("chưa có đơn mua đã ghi sổ")
        d = peek("SC Purchase Order", po.name)
        fields = {f["field"]: f for f in d["fields"]}
        self.assertEqual(fields["transaction_date"]["display"], po.transaction_date.strftime("%d/%m/%Y"))
        self.assertTrue(fields["grand_total"]["display"].endswith(" ₫"))
        self.assertNotIn(",", fields["grand_total"]["display"].replace(" ₫", "").split(".")[0][:1])
        self.assertEqual(fields["supplier"]["link_doctype"], "SC Supplier")
        self.assertIsNotNone(d["status"])

    def test_supplier_bank_fields_hidden(self):
        sup = frappe.db.get_value("SC Supplier", {}, "name")
        if not sup:
            self.skipTest("chưa có NCC")
        d = peek("SC Supplier", sup)
        names = {f["field"] for f in d["fields"]}
        self.assertFalse(names & {"bank_name", "bank_account_no", "bank_account_holder"})  # permlevel 1

    def test_no_permission_403(self):
        code = _make_item("TEST-LP-ITEM-01")
        email = "test.linkpeek.noperm@example.com"
        if not frappe.db.exists("User", email):
            frappe.get_doc({"doctype": "User", "email": email, "first_name": "LP", "send_welcome_email": 0,
                            "user_type": "System User"}).insert(ignore_permissions=True)
        frappe.set_user(email)
        with self.assertRaises(frappe.PermissionError) as cm:
            peek("SC Item", code)
        self.assertIn("Không có quyền", str(cm.exception))
        self.assertEqual(link_meta("SC Item"), {"fields": {}, "tables": {}})
        frappe.set_user("Administrator")
        # bản ghi hệ thống / bảng con không xem nhanh được
        with self.assertRaises(frappe.PermissionError):
            peek("User", "Administrator")
        with self.assertRaises(frappe.PermissionError):
            peek("SC Purchase Order Item", "x")

    def test_link_meta_child_tables(self):
        m = link_meta("SC Purchase Order")
        self.assertEqual(m["fields"].get("supplier"), "SC Supplier")
        items = m["tables"].get("items") or {}
        self.assertEqual(items.get("item"), "SC Item")
        self.assertNotIn("owner", m["fields"])

    def test_label_renamed(self):
        self.assertIn("'SC Material Request': 'Yêu cầu vật tư'", _read(FRONT, "i18n.js"))
        for f in ("i18n.js", "modules.js", "actions.js", "schemas.js", "detail-configs.js", "personas.js"):
            self.assertNotIn("Yêu cầu mua", _read(FRONT, f), f)
        self.assertIn("SC Material Request,Yêu cầu vật tư", _read(APP, "translations", "vi.csv"))
        self.assertEqual(frappe.get_meta("SC Quality Inspection").get_field("material_request").label, "Yêu cầu vật tư")
        # tên doctype / naming series giữ nguyên
        self.assertTrue(frappe.db.exists("DocType", "SC Material Request"))

    def test_frontend_wiring(self):
        app = _read(FRONT, "App.vue")
        self.assertIn("<LinkPeekPanel />", app)
        ff = _read(FRONT, "components", "FormField.vue")
        self.assertIn("PeekLink", ff)
        self.assertIn("LinkAutocomplete", ff)
        for f in (("pages", "DocView.vue"), ("pages", "DocList.vue"), ("components", "DataTable.vue"),
                  ("components", "RelatedDocs.vue"), ("components", "DetailViewGeneric.vue"), ("components", "ChildTable.vue")):
            self.assertIn("UX-LINKPEEK", _read(FRONT, *f), f)
