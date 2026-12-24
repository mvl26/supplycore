"""Retest lượt 4 nhóm G1: thẻ BHYT khi yêu cầu có mã lượt khám, hàng trả NCC không tính là đã nhận trên đơn mua,
cảnh báo HĐ khung hết hạn cho người duyệt yêu cầu vật tư, số lượng theo ĐVT / màn Gộp đề nghị."""

import os
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

APP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TestUserDocR4G1(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---- R4-G1-01: DR có người bệnh + mã lượt khám → giữ quyền lợi BHYT, không lưu người bệnh ----
    def _pd_and_patient(self):
        pat = frappe.db.sql("""SELECT name, bhyt_payment_rate FROM `tabSC Patient` WHERE disabled = 0
            AND IFNULL(bhyt_card_no, '') != '' AND bhyt_payment_rate > 0 ORDER BY bhyt_payment_rate DESC LIMIT 1""", as_dict=True)
        pd = frappe.db.sql("""SELECT pd.name FROM `tabSC Patient Dispensing` pd
            WHERE IFNULL(pd.dispensing_request, '') != '' AND EXISTS (SELECT 1 FROM `tabSC PD Item` i WHERE i.parent = pd.name)
            ORDER BY pd.creation DESC LIMIT 1""")
        if not pat or not pd:
            self.skipTest("thiếu người bệnh có thẻ BHYT hoặc phiếu cấp từ yêu cầu")
        return frappe.get_doc("SC Patient Dispensing", pd[0][0]), pat[0]

    def _copy(self, pd):
        d = frappe.copy_doc(pd)
        d.dispensing_request = pd.dispensing_request  # no_copy
        d.docstatus = 0
        d.patient = d.bhyt_card_no = d.bhyt_type = None
        d.bhyt_payment_rate = None
        d.encounter_id = None
        return d

    def test_encounter_keeps_bhyt_rate_without_patient(self):
        pd, pat = self._pd_and_patient()
        frappe.db.set_value("SC Dispensing Request", pd.dispensing_request,
                            {"patient": pat.name, "encounter_id": "R4G1-TEST-ENC"}, update_modified=False)
        d = self._copy(pd)
        d._fill_from_request()
        self.assertEqual(d.encounter_id, "R4G1-TEST-ENC")
        self.assertFalse(d.patient)  # F31-BR01: không lưu người bệnh
        self.assertFalse(d.bhyt_card_no)
        self.assertEqual(flt(d.bhyt_payment_rate), flt(pat.bhyt_payment_rate))
        # không phụ thuộc vật tư của phiếu mẫu (phiếu tester có thể toàn mã chưa cấu hình BHYT): cấu hình BHYT cố định
        for r in d.items:
            r.unit_cost = flt(r.unit_cost) or 10000
        cfg = {"bhyt_code": "R4G1-TEST", "bhyt_group": None, "payment_rate": 100, "ceiling_price": 0}
        with patch("supplycore.api.bhyt.get_active_config", return_value=cfg):
            d._calculate_bhyt()
        self.assertTrue(all(flt(r.get("bhyt_amount")) > 0 for r in d.items))
        rate = min(flt(pat.bhyt_payment_rate), 100)
        for r in d.items:
            self.assertAlmostEqual(flt(r.bhyt_amount), round(flt(r.qty) * flt(r.unit_cost) * rate / 100, 2), places=2)

    def test_encounter_only_pays_full(self):
        pd, _pat = self._pd_and_patient()
        frappe.db.set_value("SC Dispensing Request", pd.dispensing_request,
                            {"patient": None, "encounter_id": "R4G1-TEST-ENC2"}, update_modified=False)
        d = self._copy(pd)
        d._fill_from_request()
        self.assertFalse(flt(d.bhyt_payment_rate))
        d._calculate_bhyt()
        self.assertTrue(all(flt(r.get("bhyt_amount")) == 0 for r in d.items))

    def test_make_patient_dispensing_still_drops_patient(self):
        from supplycore.m7_dispensing.doctype.sc_dispensing_request import sc_dispensing_request as m
        src = open(m.__file__).read()
        self.assertIn("pd.patient = self.patient if not self.encounter_id else None", src)

    # ---- R4-G1-02: phiếu trả NCC đã ghi sổ trừ vào SL đã nhận của đơn ----
    def _po_with_return(self):
        r = frappe.db.sql("""SELECT DISTINCT purchase_order FROM `tabSC Purchase Receipt`
            WHERE docstatus = 1 AND is_return = 1 AND IFNULL(purchase_order, '') != '' ORDER BY creation DESC LIMIT 1""")
        if not r:
            self.skipTest("chưa có phiếu trả NCC theo đơn mua")
        return frappe.get_doc("SC Purchase Order", r[0][0])

    def test_returns_reduce_po_received(self):
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import po_returned_by_ref
        po = self._po_with_return()
        ret = po_returned_by_ref(po)
        self.assertTrue(ret and all(k in {p.name for p in po.items} for k in ret))
        pr = frappe.get_all("SC Purchase Receipt", filters={"purchase_order": po.name, "docstatus": 1}, pluck="name", limit=1)[0]
        frappe.get_doc("SC Purchase Receipt", pr)._update_po_received_qty()
        for poi in po.items:
            gross = flt(frappe.db.sql("""SELECT COALESCE(SUM(pri.qty), 0) FROM `tabSC Purchase Receipt Item` pri
                JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent WHERE pr.purchase_order = %s AND pri.item = %s
                AND pr.docstatus = 1 AND pr.is_return = 0""", (po.name, poi.item))[0][0])
            got = flt(frappe.db.get_value("SC Purchase Order Item", poi.name, "received_qty"))
            self.assertAlmostEqual(got, max(gross - flt(ret.get(poi.name)), 0), places=6)

    def test_replacement_not_over_receipt(self):
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import po_returned_by_ref
        po = self._po_with_return()
        ret = po_returned_by_ref(po)
        ref, qty = next(iter(ret.items()))
        poi = next(p for p in po.items if p.name == ref)
        got = flt(frappe.db.sql("""SELECT COALESCE(SUM(pri.qty), 0) FROM `tabSC Purchase Receipt Item` pri
            JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
            WHERE pri.po_item_ref = %s AND pr.docstatus = 1 AND pr.is_return = 0""", ref)[0][0])
        pr = frappe.new_doc("SC Purchase Receipt")
        pr.update({"supplier": po.supplier, "purchase_order": po.name, "posting_date": today(), "is_return": 0})
        pr.append("items", {"item": poi.item, "qty": qty, "uom": poi.uom, "po_item_ref": ref})
        pr._server_po_qty()
        # UX-R6-G1-02: phần "Đóng phần NCC không giao" cũng trừ khỏi SL còn phải nhận (dữ liệu tester có thể đã đóng)
        closed = flt(poi.get("sc_closed_qty"))
        self.assertAlmostEqual(flt(pr.items[0].po_qty), max(flt(poi.qty) - closed - got + qty, 0), places=6)
        # không phụ thuộc việc dòng đơn đã đóng hay chưa: bỏ phần đóng (rollback ở tearDown) → cộng lại đủ phần đã trả
        frappe.db.set_value("SC Purchase Order Item", ref, "sc_closed_qty", 0, update_modified=False)
        pr._server_po_qty()
        self.assertAlmostEqual(flt(pr.items[0].po_qty), max(flt(poi.qty) - got + qty, 0), places=6)
        self.assertGreater(qty, 0)

    # ---- R4-G1-03: cảnh báo HĐ khung hết hạn trên thẻ duyệt yêu cầu vật tư (docstatus 1, Chờ duyệt) ----
    def test_expired_fc_warning_for_submitted_pending_mr(self):
        from supplycore.utils.approval import approval_warnings
        mr = frappe.db.sql("""SELECT mr.name FROM `tabSC Material Request` mr WHERE mr.docstatus = 1
            AND EXISTS (SELECT 1 FROM `tabSC Material Request Item` i WHERE i.parent = mr.name) ORDER BY mr.creation DESC LIMIT 1""")
        fc = frappe.db.sql("""SELECT f.name, i.item_code FROM `tabFramework Contract` f JOIN `tabFC Item` i ON i.parent = f.name
            WHERE f.docstatus = 1 AND f.valid_to < %s LIMIT 1""", today())
        if not mr or not fc:
            self.skipTest("thiếu yêu cầu vật tư đã trình hoặc HĐ khung hết hạn")
        d = frappe.get_doc("SC Material Request", mr[0][0])
        d.approval_status = "Chờ duyệt"
        d.items = d.items[:1]
        d.items[0].framework_contract, d.items[0].item = fc[0][0], fc[0][1]
        w = approval_warnings(d)
        self.assertTrue(any(fc[0][0] in x for x in w), w)
        d.approval_status = "Đã duyệt"
        self.assertEqual(approval_warnings(d), [])  # đã duyệt xong / đã ghi sổ: không cảnh báo nữa

    # ---- R4-G1-04: màn Gộp báo ngay đơn không có nguồn khi áp Luật Đấu thầu; chữ "hợp đồng khung" ----
    def test_consolidation_warns_sourceless_po(self):
        from supplycore.utils import po_dispatch, po_source as ps
        po = frappe.new_doc("SC Purchase Order")
        po.supplier = frappe.get_all("SC Supplier", pluck="name", limit=1)[0]
        po.append("items", {"item": "X-TEST", "qty": 1, "sc_source_type": ps.UNKNOWN})
        def msgs(law):
            frappe.local.message_log = []
            with patch.object(ps, "_law", return_value=law):
                po_dispatch._check_sources(po)
            return po_dispatch._drain_messages()
        self.assertTrue(any("Khẩn cấp" in m for m in msgs(True)))  # báo ngay ở màn Gộp, không chặn tạo nháp
        self.assertEqual(msgs(False), [])  # không áp Luật: không nhắc
        po.items[0].sc_source_type = ps.EMERGENCY
        self.assertEqual(msgs(True), [])

    def test_no_hdk_abbreviation_in_po_screens(self):
        for rel in ("frontend/src/components/ActionPanel.vue", "frontend/src/pages/BatchTrace.vue"):
            self.assertNotIn("HĐK", open(os.path.join(APP, rel)).read(), rel)
        import supplycore.m2_planning.api.po_suggest as m
        body = open(m.__file__).read().split('"""', 2)[2]  # bỏ docstring đầu file
        code = "\n".join(l.split("  #")[0] for l in body.splitlines() if not l.strip().startswith("#"))
        self.assertNotIn("HĐK", code)

    def test_pending_receipts_qty_by_uom(self):
        from supplycore.utils.inspection_record import pending_receipts
        rows = pending_receipts()
        for r in rows:
            uoms = frappe.db.sql("SELECT COUNT(DISTINCT IFNULL(uom, '')) FROM `tabSC Purchase Receipt Item` WHERE parent = %s", r.name)[0][0]
            if uoms > 1:
                self.assertIn(" + ", r.qty_by_uom)
                return
        self.assertIsInstance(rows, list)
