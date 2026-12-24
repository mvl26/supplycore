"""Retest lượt 8 nhóm G1: R8-G1-01..04. Dữ liệu tự tạo (db_insert, mã ngẫu nhiên), rollback ở tearDown."""

import json
import os
import secrets

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ins(doctype, **kw):
    d = frappe.get_doc({"doctype": doctype, **kw})
    d.name = kw.get("name") or f"R8G1-{secrets.token_hex(5)}"
    d.db_insert()
    return d


class TestR8G1DispensingRemainder(FrappeTestCase):
    """R8-G1-01: lần cấp 2+ chỉ kiểm phần còn lại, theo mọi lô dùng được của kho (không chỉ lô đã ghim)."""

    def setUp(self):
        frappe.set_user("Administrator")
        self.uom = frappe.db.get_value("SC UOM", {}, "name")
        self.wh = _ins("SC Warehouse", name=f"R8G1-WH-{secrets.token_hex(4)}", warehouse_name="R8G1 kho",
                       warehouse_type="Main", sc_warehouse_role="Bình thường", sc_is_usable=1).name
        self.dept = frappe.get_all("SC Department", pluck="name", limit=1)[0]
        self.a = self._item("A")
        self.b = self._item("B")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _item(self, tag):
        return _ins("SC Item", name=f"R8G1-{tag}-{secrets.token_hex(4)}", item_name=f"R8G1 vật tư {tag}", uom=self.uom,
                    has_batch_no=1, is_stock_item=1, disabled=0).name

    def _lot(self, item, qty, days):
        b = _ins("SC Batch", item=item, expiry_date=add_days(today(), days), qc_status="Accepted", disabled=0, blocked=0)
        self._sle(item, b.name, qty)
        return b.name

    def _sle(self, item, batch, qty):
        _ins("SC Stock Ledger Entry", item=item, warehouse=self.wh, batch=batch, qty_change=qty, is_cancelled=0,
             posting_date=today())

    def _dr(self, rows):
        dr = _ins("SC Dispensing Request", department=self.dept, from_warehouse=self.wh, purpose="Routine",
                  request_date=today(), docstatus=1, status="Approved")
        for i, (item, qty, batch) in enumerate(rows, 1):
            _ins("SC DR Item", parent=dr.name, parenttype="SC Dispensing Request", parentfield="items", idx=i,
                 item=item, uom=self.uom, requested_qty=qty, approved_qty=qty, batch=batch, docstatus=1)
        return frappe.get_doc("SC Dispensing Request", dr.name)

    def _issued(self, dr, lines):
        """Giả lập phiếu xuất lần 1 đã ghi sổ: lines [(item, qty, batch)] + trừ sổ kho."""
        se = _ins("SC Stock Entry", entry_type="Material Issue", purpose=f"Dispensing Request {dr.name}",
                  from_warehouse=self.wh, posting_date=today(), docstatus=1)
        for i, (item, qty, batch) in enumerate(lines, 1):
            _ins("SC Stock Entry Item", parent=se.name, parenttype="SC Stock Entry", parentfield="items", idx=i,
                 item=item, qty=qty, batch=batch, uom=self.uom, docstatus=1)
            self._sle(item, batch, -qty)
        frappe.db.set_value("SC Dispensing Request", dr.name, "status", "Partially Issued")
        dr.reload()

    def test_second_issue_after_pinned_lot_of_other_row_used_up(self):
        a1 = self._lot(self.a, 30, 200)
        b1 = self._lot(self.b, 4, 100)        # lô ghim của dòng B: vừa đủ 4
        self._lot(self.b, 100, 300)           # kho còn lô B khác
        dr = self._dr([(self.a, 20, None), (self.b, 4, b1)])
        self._issued(dr, [(self.a, 12, a1), (self.b, 4, b1)])   # lần 1: A 12, B đủ 4 → lô ghim B còn 0
        chk = dr.check_stock_match_for_dr()
        self.assertTrue(chk["ok"], chk)       # dòng B đã cấp đủ → không bị kiểm nữa
        res = dr.make_stock_entry()
        se = frappe.get_doc("SC Stock Entry", res["stock_entry"])
        got = {}
        for r in se.items:
            got[r.item] = got.get(r.item, 0) + flt(r.qty)
        self.assertEqual(got, {self.a: 8})    # chỉ phần còn lại của A

    def test_pinned_lot_short_suggests_other_lots_fefo(self):
        a1 = self._lot(self.a, 2, 100)        # lô ghim chỉ còn 2
        a2 = self._lot(self.a, 50, 300)
        dr = self._dr([(self.a, 5, a1)])
        chk = dr.check_stock_match_for_dr()
        self.assertTrue(chk["ok"], chk)       # toàn kho còn 52 ≥ 5
        self.assertEqual(chk["lot_short"][0]["batch"], a1)
        self.assertIn(a2, chk["lot_short"][0]["alternatives"])
        res = dr.make_stock_entry()
        se = frappe.get_doc("SC Stock Entry", res["stock_entry"])
        self.assertEqual(sorted((r.batch, flt(r.qty)) for r in se.items), sorted([(a1, 2), (a2, 3)]))
        self.assertTrue(res["lot_notes"] and a1 in res["lot_notes"][0] and a2 in res["lot_notes"][0])

    def test_whole_warehouse_short_blocks_without_stock_count_hint(self):
        a1 = self._lot(self.a, 3, 100)
        dr = self._dr([(self.a, 5, a1)])
        with self.assertRaises(frappe.ValidationError) as cm:
            dr.make_stock_entry()
        msg = str(cm.exception)
        self.assertIn("cần cấp thêm 5, kho còn 3 dùng được", msg)
        self.assertNotIn("kiểm kê", msg)      # không có lô âm → không hướng sang kiểm kê

    def test_negative_lot_still_hints_stock_count(self):
        a1 = self._lot(self.a, 3, 100)
        bad = self._lot(self.a, 0, 200)
        self._sle(self.a, bad, -7)
        dr = self._dr([(self.a, 5, a1)])
        with self.assertRaises(frappe.ValidationError) as cm:
            dr.make_stock_entry()
        self.assertIn("kiểm kê", str(cm.exception))
        self.assertIn(bad, str(cm.exception))


class TestR8G1Small(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()

    # R8-G1-02
    def test_resolve_note_vietnamese_status(self):
        from supplycore.utils import urgent_request as u
        self.assertEqual(u.DONE_LABEL["Issued"], "Đã cấp đủ")
        dr = frappe.db.get_value("SC Dispensing Request", {"docstatus": 1, "status": "Issued"}, "name")
        if not dr:
            self.skipTest("không có phiếu lĩnh đã cấp đủ")
        a = _ins("SC Alert", alert_type="urgent_request_sla", resolved=0, reference_doctype="SC Dispensing Request",
                 reference_name=dr, title="R8G1")
        u.resolve_done_alerts("SC Dispensing Request", dr)
        remarks = frappe.db.get_value("SC Alert", a.name, "remarks") or ""
        self.assertIn("(Đã cấp đủ)", remarks)
        self.assertNotIn("Issued", remarks)

    # R8-G1-03
    def test_reorder_job_scans_purchase_warehouse_without_sle(self):
        from supplycore.m2_planning import tasks
        from supplycore.m2_planning.reorder import purchase_warehouses
        whs = purchase_warehouses()
        if not whs:
            self.skipTest("không có kho mua hàng")
        item = _ins("SC Item", name=f"R8G1-RO-{secrets.token_hex(4)}", item_name="R8G1 ngưỡng",
                    uom=frappe.db.get_value("SC UOM", {}, "name"), is_stock_item=1, is_purchase_item=1, disabled=0,
                    reorder_level=50, default_warehouse=whs[0]).name
        got = {c["warehouse"] for c in tasks._find_reorder_candidates() if c["item"] == item}
        # chưa có dòng sổ kho: ngưỡng cấp vật tư vẫn được gợi ý ở kho mặc định, không tràn sang mọi kho mua hàng
        self.assertEqual(got, {whs[0]})
        if len(whs) > 1:
            frappe.get_doc({"doctype": "SC Item Reorder", "parent": item, "parenttype": "SC Item", "parentfield": "reorder_levels",
                            "warehouse": whs[1], "reorder_level": 10, "standard_order_qty": 20, "name": frappe.generate_hash(length=10)}).db_insert()
            got = {c["warehouse"] for c in tasks._find_reorder_candidates() if c["item"] == item}
            self.assertEqual(got, {whs[0], whs[1]})  # dòng thiết lập riêng của kho luôn được quét

    def test_plan_and_job_share_item_query(self):
        import inspect
        from supplycore.m2_planning import tasks
        from supplycore.m2_planning.doctype.procurement_plan import procurement_plan as pp
        self.assertIn("reorder_items_for_warehouse", inspect.getsource(tasks._find_reorder_candidates))
        self.assertIn("reorder_items_for_warehouse", inspect.getsource(pp.ProcurementPlan.auto_load_reorder_items))

    # R8-G1-04
    def test_supplier_pages_use_dong_sign(self):
        for f in ("po_confirm.html", "recon_confirm.html"):
            src = open(os.path.join(APP, "www", f), encoding="utf-8").read()
            self.assertIn("₫", src)
            self.assertNotIn('}} đ', src)

    def test_m2_descriptions_vietnamese(self):
        d = json.load(open(os.path.join(APP, "m2_planning", "doctype", "procurement_plan", "procurement_plan.json")))
        desc = {f["fieldname"]: f.get("description") for f in d["fields"]}
        self.assertEqual(desc["required_by"], "Sẽ chuyển sang Yêu cầu vật tư")
        self.assertEqual(frappe.get_meta("Procurement Plan").get_field("required_by").description, "Sẽ chuyển sang Yêu cầu vật tư")
        self.assertEqual(frappe.get_meta("Procurement Plan Item").get_field("safety_stock_qty").label, "Tồn an toàn")
