"""Retest lượt 6 nhóm G1 (mua hàng · kế hoạch · cấp phát): R6-G1-01..09 + cảnh báo phiếu khẩn tự đóng.
Mọi thay đổi dữ liệu trong giao dịch, rollback ở tearDown."""

import secrets

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_to_date, flt, now_datetime, today

PO = "SC Purchase Order"


class TestUserDocR6G1(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---- R6-G1-01: GĐ đọc được kế hoạch mua sắm; mọi bậc duyệt có quyền đọc chứng từ ----
    def test_executive_reads_procurement_plan(self):
        perms = [p for p in frappe.get_meta("Procurement Plan").permissions if p.role == "SupplyCore Executive" and not p.permlevel]
        self.assertTrue(perms and perms[0].read)
        self.assertFalse(perms[0].submit or perms[0].write or perms[0].cancel)  # chỉ đọc, ghi sổ qua quy trình duyệt

    def test_every_approval_step_role_can_read(self):
        missing = []
        for r in frappe.get_all("SC Approval Rule", filters={"enabled": 1}, fields=["name", "document_type"]):
            if not frappe.db.exists("DocType", r.document_type):
                continue
            perms = frappe.get_meta(r.document_type).permissions
            for s in frappe.get_all("SC Approval Step", filters={"parent": r.name}, fields=["role"]):
                if s.role and not any(p.role == s.role and p.read and not p.permlevel for p in perms):
                    missing.append(f"{r.name}: {s.role}")
        self.assertEqual(missing, [])

    # ---- R6-G1-02: phần "Đóng phần NCC không giao" ----
    def _open_po(self, status=("Approved", "Sent to Supplier", "Partially Received")):
        r = frappe.db.sql(f"""SELECT po.name FROM `tabSC Purchase Order` po WHERE po.docstatus = 1 AND po.status IN %(s)s
            AND EXISTS (SELECT 1 FROM `tabSC Purchase Order Item` i WHERE i.parent = po.name
                        AND i.qty - IFNULL(i.received_qty, 0) - IFNULL(i.sc_closed_qty, 0) > 0)
            ORDER BY po.creation DESC LIMIT 1""", {"s": status})
        if not r:
            self.skipTest("không có đơn mua còn phải nhận")
        return frappe.get_doc(PO, r[0][0])

    def _close_line(self, poi):
        closed = flt(poi.qty) - flt(poi.received_qty)
        frappe.db.set_value("SC Purchase Order Item", poi.name, "sc_closed_qty", closed, update_modified=False)
        return closed

    def test_build_pr_skips_closed_part(self):
        from supplycore.supplycore.doctype.sc_purchase_order.sc_purchase_order import build_pr_from_po
        po = self._open_po()
        poi = next(p for p in po.items if flt(p.qty) - flt(p.received_qty) - flt(p.sc_closed_qty) > 0)
        self._close_line(poi)
        try:
            pr = build_pr_from_po(po.name)
        except frappe.ValidationError as e:
            self.assertIn("đã đóng", str(e))
            return
        self.assertNotIn(poi.name, [r.po_item_ref for r in pr.items])
        for r in pr.items:
            self.assertGreater(flt(r.qty), 0)

    def test_receipt_into_closed_part_blocked(self):
        po = self._open_po()
        poi = next(p for p in po.items if flt(p.qty) - flt(p.received_qty) - flt(p.sc_closed_qty) > 0)
        self._close_line(poi)
        pr = frappe.new_doc("SC Purchase Receipt")
        pr.supplier, pr.purchase_order, pr.posting_date = po.supplier, po.name, today()
        pr.to_warehouse = poi.warehouse or po.to_warehouse
        pr.append("items", {"item": poi.item, "qty": 1, "uom": poi.uom, "rate": poi.rate, "po_item_ref": poi.name,
                            "warehouse": pr.to_warehouse})
        pr._compute_over_receipt()
        self.assertEqual(flt(pr.items[0].po_qty), 0)
        self.assertGreater(flt(pr.items[0].over_received_qty), 0)
        pr.over_receipt_acknowledged = 1  # tích nhận vượt cũng không cho nhận vào phần đã đóng
        with self.assertRaises(frappe.ValidationError) as cm:
            pr.before_submit()
        self.assertIn("đã đóng phần NCC không giao", str(cm.exception))

    def test_po_complete_when_received_plus_closed(self):
        r = frappe.db.sql("""SELECT pr.name FROM `tabSC Purchase Receipt` pr JOIN `tabSC Purchase Order` po ON po.name = pr.purchase_order
            WHERE pr.docstatus = 1 AND pr.is_return = 0 AND po.docstatus = 1 AND po.status = 'Partially Received'
            ORDER BY pr.creation DESC LIMIT 1""")
        if not r:
            self.skipTest("không có đơn mua đang nhận một phần")
        pr = frappe.get_doc("SC Purchase Receipt", r[0][0])
        pr._update_po_received_qty()
        po = frappe.get_doc(PO, pr.purchase_order)
        if not any(flt(p.received_qty) > 0 for p in po.items):
            self.skipTest("đơn chưa có SL nhận")
        for p in po.items:
            frappe.db.set_value("SC Purchase Order Item", p.name, "sc_closed_qty", max(flt(p.qty) - flt(p.received_qty), 0),
                                update_modified=False)
        pr._update_po_received_qty()
        self.assertEqual(frappe.db.get_value(PO, po.name, "status"), "Received")

    def test_close_remaining_caps_received(self):
        from supplycore.utils import po_dispatch as d
        src = open(d.__file__).read()
        self.assertIn("max(flt(r.sc_confirmed_qty), flt(r.received_qty))", src)

    # ---- R6-G1-03: gợi ý đặt hàng chỉ ở kho tổng / kho mua hàng ----
    def test_reorder_skips_special_and_ward_warehouses(self):
        from supplycore.m2_planning.reorder import is_purchase_warehouse
        from supplycore.m2_planning.tasks import _find_reorder_candidates
        bad = frappe.get_all("SC Warehouse", filters={"sc_warehouse_role": ["!=", "Bình thường"]}, pluck="name", limit=5)
        bad += frappe.get_all("SC Warehouse", filters={"warehouse_type": "Department"}, pluck="name", limit=3)
        for w in bad:
            self.assertFalse(is_purchase_warehouse(w), w)
        good = frappe.get_all("SC Warehouse", filters={"warehouse_type": "Sub", "sc_warehouse_role": "Bình thường", "is_group": 0,
                                                       "disabled": 0}, pluck="name", limit=1)
        if good:
            self.assertTrue(is_purchase_warehouse(good[0]))
        for c in _find_reorder_candidates():
            self.assertTrue(is_purchase_warehouse(c["warehouse"]), c["warehouse"])

    def test_plan_reorder_load_refuses_special_warehouse(self):
        w = frappe.get_all("SC Warehouse", filters={"sc_warehouse_role": "Biệt trữ"}, pluck="name", limit=1)
        if not w:
            self.skipTest("không có kho biệt trữ")
        with self.assertRaises(frappe.ValidationError) as cm:  # UX-R7-G1-04: nay chặn ngay khi lưu kế hoạch
            pp = self._plan(w[0])
            pp.auto_load_reorder_items()
        self.assertIn("không dùng để lập kế hoạch", str(cm.exception))

    # ---- R6-G1-04: trang NCC điền sẵn SL đặt; dòng không gửi = xác nhận đủ ----
    def _po_with_token(self):
        po = self._open_po(status=("Approved", "Sent to Supplier"))
        token = secrets.token_urlsafe(24)
        frappe.db.set_value(PO, po.name, {"sc_ack_token": token, "sc_ack_token_expires": add_to_date(now_datetime(), days=3),
                                          "sc_supplier_ack": "Chưa phản hồi", "sc_ack_source": None, "sc_ack_on": None,
                                          "status": "Sent to Supplier", "sent_to_supplier_at": now_datetime()},
                            update_modified=False)
        for p in po.items:
            frappe.db.set_value("SC Purchase Order Item", p.name, "sc_confirmed_qty", 0, update_modified=False)
        return frappe.get_doc(PO, po.name), token

    def test_confirm_page_prefills_ordered_qty(self):
        from supplycore.www import po_confirm
        po, token = self._po_with_token()
        frappe.form_dict.token = token
        ctx = frappe._dict()
        po_confirm.get_context(ctx)
        self.assertFalse(ctx.get("error"))
        self.assertEqual([flt(l.confirmed) for l in ctx.lines], [flt(p.qty) for p in po.items])

    def test_unsent_lines_count_as_full(self):
        from supplycore.utils.po_dispatch import supplier_confirm
        po, token = self._po_with_token()
        frappe.set_user("Guest")
        ack = supplier_confirm(token, "{}")
        frappe.set_user("Administrator")
        self.assertEqual(ack, "Xác nhận đủ")

    # ---- R6-G1-05 / 09: kế hoạch trống, câu tiếng Việt, SL đang đặt ----
    def _plan(self, wh):
        pp = frappe.get_doc({"doctype": "Procurement Plan", "warehouse": wh, "plan_date": today(), "period_type": "Monthly",
                             "from_date": today(), "to_date": add_days(today(), 30)})
        pp.insert(ignore_permissions=True)
        return pp

    def _purchase_wh(self):
        from supplycore.m2_planning.reorder import is_purchase_warehouse
        for w in ("Kho Vật tư tiêu hao",) + tuple(frappe.get_all("SC Warehouse", filters={"warehouse_type": "Sub"}, pluck="name")):
            if frappe.db.exists("SC Warehouse", w) and is_purchase_warehouse(w):
                return w
        self.skipTest("không có kho mua hàng")

    def test_empty_plan_cannot_be_submitted(self):
        pp = self._plan(self._purchase_wh())
        for fn in (pp.before_approval_start, pp.before_submit):
            with self.assertRaises(frappe.ValidationError) as cm:
                fn()
            self.assertIn("chưa có vật tư nào có SL kế hoạch", str(cm.exception))

    def test_plan_messages_vietnamese(self):
        from supplycore.m2_planning.doctype.procurement_plan import procurement_plan as m
        src = open(m.__file__).read()
        for eng in ("Plan phải được Submit", "Chỉ load items", "Chọn Warehouse trước", "planned_qty > 0\"))"):
            self.assertNotIn(eng, src)

    def test_reorder_load_sets_pending_qty_and_message(self):
        from supplycore.m2_planning.reorder import on_order_qty
        pp = self._plan(self._purchase_wh())
        res = pp.auto_load_reorder_items()
        self.assertTrue(res.get("message"))
        for r in pp.items:
            self.assertAlmostEqual(flt(r.pending_po_qty), round(on_order_qty(r.item_code, pp.warehouse), 2), places=2)

    # ---- R6-G1-06: ma trận quyền có Kế hoạch mua sắm (ẩn nút Hủy khi không có quyền) ----
    def test_access_tracks_procurement_plan(self):
        from supplycore.api.access import TRACKED_DOCTYPES
        self.assertIn("Procurement Plan", TRACKED_DOCTYPES)

    # ---- R6-G1-07: gửi đơn khi chưa cấu hình email ----
    def test_resend_without_email_account(self):
        from supplycore.utils.po_dispatch import resend
        if frappe.db.exists("Email Account", {"enable_outgoing": 1}):
            self.skipTest("máy có email gửi đi")
        po = self._open_po(status=("Approved", "Sent to Supplier"))
        with self.assertRaises(frappe.ValidationError) as cm:
            resend(po)
        self.assertIn("Chưa cấu hình email gửi đi", str(cm.exception))

    # ---- R6-G1-08: phiếu xuất liên quan của yêu cầu cấp phát ----
    def test_related_docs_lists_all_stock_entries(self):
        from supplycore.api.frontend import related_docs
        r = frappe.db.sql("""SELECT SUBSTRING(purpose, 20) dr, COUNT(*) n FROM `tabSC Stock Entry`
            WHERE purpose LIKE 'Dispensing Request %%' AND docstatus = 1 GROUP BY purpose ORDER BY n DESC LIMIT 1""", as_dict=True)
        if not r or not frappe.db.exists("SC Dispensing Request", r[0].dr):
            self.skipTest("không có yêu cầu cấp phát đã xuất")
        out = related_docs("SC Dispensing Request", r[0].dr)
        self.assertEqual(len(out["stock_entries"]), r[0].n)

    def test_status_labels_vietnamese(self):
        import os
        src = open(os.path.join(os.path.dirname(frappe.get_app_path("supplycore")), "frontend", "src", "modules.js")).read()
        self.assertIn("'Partially Issued': 'Cấp một phần'", src)
        self.assertIn("Urgent: 'Khẩn / cấp cứu'", src)

    # ---- Ghi chú 3: cảnh báo phiếu khẩn tự đóng khi phiếu đã xử lý ----
    def test_urgent_alert_auto_resolves(self):
        from supplycore.utils.urgent_request import resolve_done_alerts
        dr = frappe.get_all("SC Dispensing Request", filters={"status": "Issued", "docstatus": 1}, pluck="name", limit=1)
        if not dr:
            self.skipTest("không có phiếu lĩnh đã xuất")
        a = frappe.get_doc({"doctype": "SC Alert", "alert_type": "urgent_request_sla", "severity": "Critical",
                            "alert_date": now_datetime(), "reference_doctype": "SC Dispensing Request", "reference_name": dr[0],
                            "title": "R6G1 test SLA"})
        a.flags.ignore_dedup = True
        a.insert(ignore_permissions=True)
        resolve_done_alerts("SC Dispensing Request", dr[0])
        self.assertEqual(frappe.db.get_value("SC Alert", a.name, "resolved"), 1)

    def test_managers_for_warehouse(self):
        from supplycore.utils.urgent_request import managers_for
        self.assertTrue(managers_for("Kho Vật tư tiêu hao"))
