"""UX vòng 16 — sổ hóa chất theo CAS (F37), mẫu in PF-13/15/22 (F04), mã hóa chất lập thẳng, phiếu nhập.
bench --site <site> run-tests --module supplycore.tests.test_ux_v16"""

from types import SimpleNamespace

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate

from supplycore.tests import test_f37_chemical as f37
from supplycore.utils import chemical as ch


class TestUxV16(FrappeTestCase):
    setUp = f37.TestF37Chemical.setUp
    tearDown = f37.TestF37Chemical.tearDown
    _set = f37.TestF37Chemical._set

    def test_v16_02_cas_excludes_internal_transfer(self):
        f, t = "2000-01-01", nowdate()
        reg = ch.register(f, t)
        cas = next(c for c in reg["by_cas"] if c["cas_no"] == "64-17-5")
        rows = [r for r in reg["rows"] if r["item"] == f37.FL]
        self.assertAlmostEqual(cas["in_qty"], sum(r["in_qty"] - r["transfer_in_qty"] for r in rows))
        self.assertAlmostEqual(cas["out_qty"], sum(r["out_qty"] - r["transfer_out_qty"] for r in rows))
        self.assertAlmostEqual(cas["closing_qty"], sum(r["closing_qty"] for r in rows))  # tồn cuối không đổi
        # lọc một kho: chuyển kho vẫn là nhập / xuất của kho đó
        wh = rows[0]["warehouse"]
        one = next(c for c in ch.register(f, t, warehouse=wh)["by_cas"] if c["cas_no"] == "64-17-5")
        self.assertAlmostEqual(one["in_qty"], sum(r["in_qty"] for r in rows if r["warehouse"] == wh))

    def test_v16_04_ui_chemical_item_needs_cas_ghs(self):
        d = frappe.get_doc({"doctype": "SC Item", "item_code": "_T-V16-HC", "item_name": "_T hóa chất", "item_group":
                            frappe.db.get_value("SC Item", f37.FL, "item_group"), "uom": frappe.db.get_value("SC Item", f37.FL, "uom"),
                            "item_type": "Hóa chất khử khuẩn"})
        frappe.local.request = SimpleNamespace(method="POST")
        try:
            with self.assertRaisesRegex(frappe.ValidationError, "số CAS, phân loại GHS"):
                d.insert()
        finally:
            del frappe.local.request

    def test_v16_03_prints(self):
        from frappe.www.printview import get_html_and_style
        for dt, needle in (("SC Batch Status Change", "Phiếu đề nghị"), ("SC Recall Notice", "Phiếu thu hồi"),
                           ("SC Forecast Consolidation", "landscape")):
            name = frappe.db.get_value(dt, {"docstatus": ["<", 2]})
            if not name:
                continue
            pf = frappe.get_all("Print Format", filters={"doc_type": dt, "disabled": 0}, pluck="name")
            self.assertTrue(pf, dt)
            h = get_html_and_style(dt, name, pf[0])["html"]
            self.assertIn(needle, h)
            for en in ("Class II", "Voluntary", "Notified"):
                self.assertNotIn(en, h)
