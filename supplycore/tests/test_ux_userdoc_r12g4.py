"""UX-R12-G4 — bảo mật mẫu in tự cấu hình (SC Print Template), trợ lý, router.
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_r12g4"""

import json
import os

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.api import print_template as api
from supplycore.utils import print_template as ptl

PO = "SC Purchase Order"
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _po():
    n = frappe.get_all(PO, filters={"docstatus": ["<", 2]}, pluck="name", limit=1, order_by="modified desc")
    return n[0] if n else None


def _manager():
    """Người dùng tạm chỉ mang vai SupplyCore Manager (rollback cuối test)."""
    email = "r12g4.mgr.test@sc.local"
    if not frappe.db.exists("User", email):
        u = frappe.get_doc({"doctype": "User", "email": email, "first_name": "R12G4 QL", "send_welcome_email": 0,
                            "user_type": "System User", "roles": [{"role": "SupplyCore Manager"}]})
        u.flags.ignore_permissions = True
        u.insert()
    return email


class TestR12G4PrintSecurity(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.local.sc_print_jenv = None
        self.po = _po()
        if not self.po:
            self.skipTest("Chưa có đơn đặt hàng nào để in thử")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---------------- R12-G4-01 ----------------
    def _adv(self, html, name="R12G4 test nâng cao"):
        d = api.new_config(PO, mode=ptl.MODE_ADV)["doc"]
        d["template_name"] = name
        d["html"] = html
        return d

    def test_01_dangerous_advanced_blocked_on_save(self):
        bad = [
            "{{ frappe.get_module('subprocess').getoutput('echo R12G4_RCE_OK') }}",
            "{{ 'HASPW' if frappe.conf.db_password else 'NOPW' }}",
            "{{ frappe.db.sql(\"update `tabSC Print Template` set footer_note='HACK' where 1=0\") }}",
            "{{ frappe.db.sql('select password from __Auth') }}",
            "{% set f = frappe %}{{ f['get_' ~ 'all']('User') | length }}",
            "{{ doc | attr('db_set') }}",
            "{{ doc.db_set('title', 'x') }}",
            "{{ doc['save']() }}",
            "{{ frappe.get_all('User') | length }}",
            "{{ frappe.get_doc('User', 'Administrator').email }}",
            "{{ frappe.sendmail(recipients=['a@b.c']) }}",
            "{{ run_script('x') }}",
            "{% include 'templates/includes/footer.html' %}",
            "{{ doc.items | map(attribute='db_set') | list }}",
        ]
        for html in bad:
            with self.assertRaises(frappe.ValidationError, msg=html) as cm:
                api.save_template(json.dumps(self._adv("<p>" + html + "</p>")))
            self.assertNotIn("R12G4_RCE_OK", str(cm.exception))
        self.assertFalse(frappe.db.exists(ptl.DT, {"template_name": "R12G4 test nâng cao"}))

    def test_01_runtime_sandbox_blocks_dynamic_access(self):
        """Phòng hờ lọt kiểm tĩnh: sandbox riêng không cho gọi method ghi của Document / không có frappe thật."""
        from jinja2.exceptions import SecurityError
        env = ptl._sc_env()
        doc = frappe.get_doc(PO, self.po)
        before = frappe.db.get_value(PO, self.po, "modified")
        with self.assertRaises(SecurityError):
            env.from_string("{% set k = 'db_' ~ 'set' %}{{ doc[k]('title', 'R12G4') }}").render(doc=doc)
        self.assertEqual(frappe.db.get_value(PO, self.po, "modified"), before)
        out = env.from_string("{{ frappe.db }}|{{ frappe.conf }}|{{ frappe.get_module }}").render(doc=doc)
        self.assertNotIn("<module", out)
        self.assertNotIn("password", out.lower())
        self.assertNotIn("frappe", [k for k, v in env.globals.items() if v is frappe])

    def test_01_valid_advanced_saves_and_previews_like_print(self):
        html = ("<h1>ĐƠN R12G4 {{ doc.name }}</h1><p>{{ sc_fmt_money(1600000) }}</p>"
                "<p>{{ frappe.format_value(5, {'fieldtype': 'Int'}) }}</p>")
        r = api.save_template(json.dumps(self._adv(html)))
        self.assertTrue(frappe.db.exists("Print Format", r["print_format"]))
        real = frappe.get_print(PO, self.po, r["print_format"], no_letterhead=1)
        self.assertIn("ĐƠN R12G4 " + self.po, real)
        prev = api.preview(PO, self.po, template=r["name"])["html"]
        self.assertIn("ĐƠN R12G4 " + self.po, prev)
        self.assertIn("1.600.000", prev)

    def test_01_copy_standard_html_still_valid(self):
        html = ptl.standard_html("PF-05 Đơn đặt hàng")
        self.assertNotIn("frappe.db.get_value(", html)
        ptl.validate_source(html)
        self.assertTrue(ptl.check_advanced(html, PO, self.po))

    # ---------------- R12-G4-05 ----------------
    def test_05_legacy_dangerous_pf_blocked_at_print_and_on_desk_edit(self):
        r = api.save_template(json.dumps(self._adv("<p>{{ doc.name }}</p>", "R12G4 test PF")))
        pf = frappe.get_doc("Print Format", r["print_format"])
        pf.html = "<p>{{ frappe.db.get_value('SC Payment Entry', {}, 'name') }}</p>"
        with self.assertRaises(ptl.TemplateBlocked):
            pf.save()
        # ghi thẳng CSDL (bỏ qua validate) → in thật vẫn bị chặn ở hook
        frappe.db.set_value("Print Format", r["print_format"], "html",
                            "<p>U={{ frappe.get_all('User') | length }}</p>", update_modified=False)
        with self.assertRaises(frappe.ValidationError) as cm:
            frappe.get_print(PO, self.po, r["print_format"], no_letterhead=1)
        self.assertNotIn("U=", str(cm.exception))
        # xem trước bản đã lưu (SC Print Template.html cũng bị sửa) cũng bị chặn, không chạy
        frappe.db.set_value(ptl.DT, r["name"], "html", "<p>{{ frappe.conf.db_password }}</p>", update_modified=False)
        with self.assertRaises(frappe.ValidationError):
            api.preview(PO, self.po, template=r["name"])

    def test_05_sc_get_value_respects_permission(self):
        fc = frappe.db.get_value("Framework Contract", {}, "name")
        if not fc:
            self.skipTest("Chưa có hợp đồng khung")
        self.assertEqual(ptl.sc_get_value("Framework Contract", fc, "name"), fc)
        self.assertIsNone(ptl.sc_get_value("User", "Administrator", "password"))
        frappe.set_user("Guest")
        self.assertIsNone(ptl.sc_get_value("Framework Contract", fc, "name"))
        self.assertIsNone(ptl.sc_get_doc("Framework Contract", fc))
        self.assertEqual(ptl.sc_get_all("Framework Contract", fields=["name"]), [])

    # ---------------- R12-G4-02 / 04 ----------------
    def _quick(self, **kw):
        d = api.new_config(PO, based_on="PF-05 Đơn đặt hàng")["doc"]
        d["template_name"] = "R12G4 test nhanh"
        d.update(kw)
        return d

    def test_02_quick_align_width_injection_blocked(self):
        d = self._quick()
        d["columns"][1]["align"] = 'c"><img src=x onerror="document.title=\'R12G4XSS\'">'
        with self.assertRaises(frappe.ValidationError):
            api.save_template(json.dumps(d, ensure_ascii=False))
        d = self._quick()
        d["columns"][1]["width"] = "20%;background:red"
        with self.assertRaises(frappe.ValidationError) as cm:
            api.save_template(json.dumps(d, ensure_ascii=False))
        self.assertIn("Độ rộng cột", str(cm.exception))
        d = self._quick()
        d["columns"][1].update(align="center", width="25mm", label="<b>Tên</b>")
        r = api.save_template(json.dumps(d, ensure_ascii=False))
        cols = json.loads(frappe.db.get_value(ptl.DT, r["name"], "columns"))
        self.assertEqual((cols[1]["align"], cols[1]["width"]), ("c", "25mm"))
        html = frappe.get_print(PO, self.po, r["print_format"], no_letterhead=1)
        self.assertIn("&lt;b&gt;Tên&lt;/b&gt;", html)

    def test_02_legacy_bad_config_not_rendered_raw(self):
        d = self._quick()
        r = api.save_template(json.dumps(d, ensure_ascii=False))
        cols = json.loads(frappe.db.get_value(ptl.DT, r["name"], "columns"))
        cols[1]["align"] = 'c"><img src=x onerror=alert(1)>'
        cols[1]["width"] = "20%;background:red"
        frappe.db.set_value(ptl.DT, r["name"], "columns", json.dumps(cols), update_modified=False)
        frappe.clear_document_cache(ptl.DT, r["name"])
        html = frappe.get_print(PO, self.po, r["print_format"], no_letterhead=1)
        self.assertNotIn("<img src=x", html)
        self.assertNotIn("background:red", html)

    def test_04_signers_fields_and_name_message(self):
        d = self._quick(signers=[{"title": f"Ký {i}", "name": ""} for i in range(7)])
        with self.assertRaises(frappe.ValidationError) as cm:
            api.save_template(json.dumps(d, ensure_ascii=False))
        self.assertIn("6 ô chữ ký", str(cm.exception))
        d = self._quick()
        d["columns"].append({"fieldname": "khong_co_cot", "label": "X"})
        with self.assertRaises(frappe.ValidationError) as cm:
            api.save_template(json.dumps(d, ensure_ascii=False))
        self.assertIn("khong_co_cot", str(cm.exception))
        d = self._quick(header_fields=[{"fieldname": "khong_co_truong", "label": "X"}])
        with self.assertRaises(frappe.ValidationError):
            api.save_template(json.dumps(d, ensure_ascii=False))
        d = self._quick(item_table="khong_co_bang")
        with self.assertRaises(frappe.ValidationError):
            api.save_template(json.dumps(d, ensure_ascii=False))
        d = self._quick(template_name="R12G4 {x}")
        with self.assertRaises(frappe.ValidationError) as cm:
            api.save_template(json.dumps(d, ensure_ascii=False))
        self.assertIn("{ }", str(cm.exception))
        self.assertNotIn("{{ }}", str(cm.exception))

    # ---------------- R12-G4-06 ----------------
    def test_06_manager_cannot_delete_or_toggle_advanced(self):
        r = api.save_template(json.dumps(self._adv("<p>{{ doc.name }}</p>", "R12G4 test QT")))
        frappe.set_user(_manager())
        with self.assertRaises(frappe.PermissionError):
            api.delete_template(r["name"])
        with self.assertRaises(frappe.PermissionError):
            api.set_enabled(r["name"], 0)
        api.set_default(PO, r["name"])  # đặt mặc định vẫn được
        frappe.set_user("Administrator")
        self.assertTrue(frappe.db.exists(ptl.DT, r["name"]))
        self.assertEqual(frappe.db.get_value(ptl.DT, r["name"], "enabled"), 1)


class TestR12G4AssistantRouter(FrappeTestCase):
    def test_03_assistant_has_print_templates_link(self):
        from supplycore.assistant import links
        e = links.find_tool_screen("Mẫu in")
        self.assertTrue(e)
        self.assertEqual(e["route"], "/print-templates")

    def test_03_kb_no_false_security_claim(self):
        with open(os.path.join(os.path.dirname(APP), "docs", "kb", "huong-dan-cau-hinh-mau-in.md"), encoding="utf-8") as f:
            kb = f.read()
        self.assertIn("sc_get_value", kb)
        self.assertIn("/supplycore/print-templates", kb)
        self.assertNotIn("không gọi được hàm nguy hiểm", kb)

    def test_07_router_guards(self):
        with open(os.path.join(os.path.dirname(APP), "frontend", "src", "router.js"), encoding="utf-8") as f:
            src = f.read()
        for route, dt in (("/einvoice", "SC E-Invoice Inbox"), ("/contract-execution", "Framework Contract")):
            line = next(ln for ln in src.splitlines() if f"path: '{route}'" in ln)
            self.assertIn(f"requireDoctypeRead: '{dt}'", line)
