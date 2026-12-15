"""F37 — Quản lý hóa chất. bench --site <site> run-tests --module supplycore.tests.test_f37_chemical"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate

from supplycore.m4_wms.api.bin_helpers import get_alternative_bin, suggest_bin
from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE
from supplycore.utils import chemical as ch

OX, FL = "VTPT-COND-70", "VTPT-IODINE"  # dùng tạm làm chất ôxy hóa / dễ cháy


class TestF37Chemical(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self._set(OX, ghs=["Ôxy hóa"], cas=[("7722-84-1", "Hydrogen peroxide", 35)], sds=1, kg=1)
        self._set(FL, ghs=["Dễ cháy"], cas=[("64-17-5", "Ethanol", 70)], sds=1, kg=0.5)
        self.wh = "Kho Vật tư tiêu hao"
        bins = frappe.get_all("Bin Location", filters={"warehouse": self.wh, "enabled": 1, "is_quarantine": 0}, pluck="name",
                              order_by="bin_code", limit=3)
        frappe.db.sql("UPDATE `tabBin Location` SET capacity_qty = 0 WHERE name IN %s", (tuple(bins),))
        self.b_ox, self.b_free = bins[0], bins[1]
        # Bin b_ox đang chứa chất ôxy hóa
        SLE.post(item=OX, warehouse=self.wh, qty_change=10, voucher_type="SC Stock Entry", voucher_no="_T-F37", batch=None,
                 bin_location=self.b_ox, valuation_rate=1000)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _set(self, item, ghs=(), cas=(), sds=1, kg=0, control=None):
        d = frappe.get_doc("SC Item", item)
        d.set("sc_ghs_classes", [{"ghs_class": g} for g in ghs])
        d.set("sc_cas_nos", [{"cas_no": c, "component": n, "concentration_pct": p} for c, n, p in cas])
        d.sc_sds_file = "/private/files/_t_sds.pdf" if sds else None
        d.sc_sds_version_date = nowdate() if sds else None
        d.sc_signal_word = "Nguy hiểm" if ghs else "Không"
        d.sc_kg_per_uom = kg
        if control:
            d.sc_control_list = control
        d.save()
        return d

    def test_item_flags_and_cas(self):
        d = frappe.get_doc("SC Item", FL)
        self.assertEqual(d.sc_is_chemical, 1)
        self.assertEqual(d.is_hazardous, 1)
        self.assertTrue(ch.cas_valid("7732-18-5"))
        self.assertFalse(ch.cas_valid("7732-18-4"))
        with self.assertRaises(frappe.ValidationError):
            self._set(FL, ghs=["Dễ cháy"], cas=[("64-17-6", "x", 1)])

    def test_br02_control_list_from_regulation(self):
        frappe.get_doc({"doctype": "SC Chemical Regulation List", "cas_no": "64-17-5", "chemical_name": "Ethanol",
                        "list_type": "Kiểm soát đặc biệt", "legal_reference": "_T văn bản thử"}).insert()
        d = self._set(FL, ghs=["Dễ cháy"], cas=[("64-17-5", "Ethanol", 70)])
        self.assertEqual(d.sc_control_list, "Kiểm soát đặc biệt")
        self.assertIn("_T văn bản thử", d.sc_control_refs)

    def test_ac01_receipt_without_sds_blocked(self):
        self._set(FL, ghs=["Dễ cháy"], cas=[("64-17-5", "Ethanol", 70)], sds=0)
        pr = frappe._dict(doctype="SC Purchase Receipt", to_warehouse=self.wh,
                          items=[frappe._dict(idx=1, item=FL, qty=5, stock_qty=5, warehouse=self.wh)])
        with self.assertRaises(frappe.ValidationError) as cm:
            ch.receipt_check(pr)
        self.assertIn("SDS", str(cm.exception))
        hooks = frappe.get_hooks("doc_events")["SC Purchase Receipt"]["before_submit"]
        self.assertIn("supplycore.utils.chemical.receipt_check", hooks)

    def test_ac02_putaway_skips_incompatible_bin(self):
        self.assertFalse(ch.bin_ok(FL, self.b_ox))
        self.assertTrue(ch.bin_ok(OX, self.b_ox))
        frappe.get_doc({"doctype": "Putaway Rule", "title": "_T F37", "enabled": 1, "priority": 99, "warehouse": self.wh,
                        "item": FL, "target_bin": self.b_ox}).insert()
        self.assertNotEqual(suggest_bin(FL, self.wh, 1)["bin"], self.b_ox)
        alts = [a.name for a in get_alternative_bin(self.b_free, 1, item=FL)["alternatives"]]
        self.assertNotIn(self.b_ox, alts)
        from supplycore.api.wms import lookup_bin_for_item
        self.assertNotEqual(lookup_bin_for_item(FL, self.wh)["bin_location"], self.b_ox)
        se = frappe._dict(doctype="SC Stock Entry", items=[frappe._dict(idx=1, item=FL, target_bin=self.b_ox)])
        with self.assertRaises(frappe.ValidationError):
            ch.check_target_bins(se)

    def test_ac03_register_matches_r02(self):
        from supplycore.utils.stock_reports import stock_movement
        f, t = "2000-01-01", nowdate()
        reg = ch.register(f, t)
        r02 = sum(flt(r.closing_qty) for r in stock_movement(f, t) if r.item == FL)
        cas = next(c for c in reg["by_cas"] if c["cas_no"] == "64-17-5")
        self.assertAlmostEqual(cas["closing_qty"], r02)
        self.assertTrue(all(r["item"] in (OX, FL) or frappe.db.get_value("SC Item", r["item"], "sc_is_chemical") for r in reg["rows"]))

    def test_e1_threshold_alert_and_block(self):
        d = frappe.get_doc("SC Item", FL)
        d.append("sc_max_storage", {"warehouse": self.wh, "max_qty": ch.stock_qty(FL, self.wh) + 3})
        d.save()
        issues = ch.storage_issues(FL, self.wh, 5)
        self.assertTrue(issues)
        frappe.db.set_single_value("SupplyCore Settings", "chem_block_over_threshold", 1)
        pr = frappe._dict(doctype="SC Purchase Receipt", to_warehouse=self.wh,
                          items=[frappe._dict(idx=1, item=FL, qty=5, stock_qty=5, warehouse=self.wh)])
        with self.assertRaises(frappe.ValidationError):
            ch.receipt_check(pr)
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "chem_threshold", "reference_name": FL}))

    def test_r12_cas_threshold(self):
        frappe.get_doc({"doctype": "SC Chemical Regulation List", "cas_no": "7722-84-1", "chemical_name": "Hydrogen peroxide",
                        "list_type": "Phải lập kế hoạch ứng phó", "legal_reference": "_T PL IV", "threshold_kg": 1}).insert()
        r = next(x for x in ch.thresholds()["per_cas"] if x["cas_no"] == "7722-84-1")
        self.assertAlmostEqual(r["total_kg"], round(ch.stock_qty(OX) * 1 * 0.35, 3))
        self.assertEqual(r["exceeded"], r["total_kg"] >= 1)

    def test_e3_banned_po_and_special_issue(self):
        self._set(FL, ghs=["Dễ cháy"], cas=[("64-17-5", "Ethanol", 70)], control="Cấm")
        with self.assertRaises(frappe.ValidationError):
            ch.block_banned(frappe._dict(items=[frappe._dict(idx=1, item=FL)]))
        frappe.db.set_value("SC Item", FL, "sc_control_list", "Kiểm soát đặc biệt")
        frappe.clear_document_cache("SC Item", FL)
        frappe.local.document_cache = {}
        frappe.cache.delete_value("SC Item")
        se = frappe._dict(doctype="SC Stock Entry", entry_type="Material Issue", from_warehouse=self.wh, items=[frappe._dict(idx=1, item=FL, qty=1)])
        with self.assertRaises(frappe.ValidationError):
            ch.stock_entry_check(se)
        se.sc_chem_purpose, se.sc_chem_receiver = "Khử khuẩn phòng mổ", "ĐD Lan"
        ch.stock_entry_check(se)

    def test_f09_request_requires_chem_info_and_incident(self):
        rq = frappe._dict(item_type="Hóa chất thí nghiệm", chem_sds_file=None, chem_signal_word="Nguy hiểm", chem_ghs_classes=[],
                          chem_cas_nos="64-17-5; Ethanol; 70")
        with self.assertRaises(frappe.ValidationError):
            ch.check_request(rq)
        rq.chem_sds_file, rq.chem_ghs_classes = "/x.pdf", [frappe._dict(ghs_class="Dễ cháy")]
        ch.check_request(rq)
        self.assertEqual(ch.item_extra(frappe._dict(rq, chem_sds_version_date=None))["sc_cas_nos"][0]["concentration_pct"], 70)
        inc = frappe.get_doc({"doctype": "SC Chemical Incident", "incident_date": frappe.utils.now(), "incident_type": "Tràn đổ",
                              "warehouse": self.wh, "item": FL, "qty": 1, "description": "Đổ vỡ chai"}).insert()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "chem_incident", "reference_name": inc.name}))

    def test_pf14_label_pictograms(self):
        from supplycore.utils.printing import sc_ghs
        html = str(sc_ghs(FL))
        self.assertIn("GHS02", html)
        self.assertIn("NGUY HIỂM", html)
        self.assertEqual(str(sc_ghs("VTTH-COTTON")), "")
