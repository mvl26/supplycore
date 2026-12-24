"""Retest lượt 7 nhóm G1: R7-G1-01..05. Dữ liệu tự tạo (db_insert, mã ngẫu nhiên), rollback ở tearDown."""

import os
import secrets

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import today

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ins(doctype, **kw):
    d = frappe.get_doc({"doctype": doctype, **kw})
    d.name = kw.get("name") or f"R7G1-{secrets.token_hex(5)}"
    d.db_insert()
    return d


class TestUserDocR7G1(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.item = f"R7G1-IT-{secrets.token_hex(4)}"
        self.wh = f"R7G1-WH-{secrets.token_hex(4)}"

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---- R7-G1-01: hàng đang về tính cả đơn mua nháp / chờ duyệt, không đếm trùng phần đề nghị ----
    def _oo(self):
        from supplycore.m2_planning.reorder import on_order_qty
        return on_order_qty(self.item, self.wh)

    def _mr(self, qty=100, status="Approved"):
        mr = _ins("SC Material Request", docstatus=1, status=status, approval_status="Đã duyệt", warehouse=self.wh,
                  request_type="Purchase", transaction_date=today())
        mri = _ins("SC Material Request Item", parent=mr.name, parenttype="SC Material Request", parentfield="items",
                   item=self.item, qty=qty, stock_qty=qty, idx=1)
        return mr, mri

    def _po(self, qty, docstatus=0, approval="Nháp", status="Draft", mr=None, mri=None, link_qty=None):
        po = _ins("SC Purchase Order", docstatus=docstatus, status=status, approval_status=approval, to_warehouse=self.wh,
                  transaction_date=today())
        poi = _ins("SC Purchase Order Item", parent=po.name, parenttype="SC Purchase Order", parentfield="items",
                   item=self.item, qty=qty, conversion_factor=1, warehouse=self.wh, idx=1, docstatus=docstatus)
        if mr:
            _ins("SC PO Request Link", parent=po.name, parenttype="SC Purchase Order", parentfield="sc_mr_links",
                 po_item=poi.name, item=self.item, material_request=mr.name, mr_item=mri.name,
                 qty=qty if link_qty is None else link_qty, idx=1, docstatus=docstatus)
        return po

    def test_on_order_counts_mr_then_draft_po_once(self):
        mr, mri = self._mr(100)
        self.assertEqual(self._oo(), 100)
        po = self._po(100, mr=mr, mri=mri)
        frappe.db.set_value("SC Material Request", mr.name, "status", "Ordered")
        self.assertEqual(self._oo(), 100)  # PO nháp: tính phần PO, phần MR = 0 (không trùng, không mất)
        frappe.db.set_value("SC Purchase Order", po.name, "approval_status", "Chờ duyệt")
        self.assertEqual(self._oo(), 100)
        frappe.db.set_value("SC Purchase Order", po.name, "approval_status", "Từ chối")
        self.assertEqual(self._oo(), 100)  # PO bị từ chối không tính; đề nghị đã duyệt lại được tính
        frappe.db.set_value("SC Purchase Order", po.name, {"approval_status": "Đã duyệt", "docstatus": 2, "status": "Cancelled"})
        self.assertEqual(self._oo(), 100)  # PO hủy → chỉ còn phần đề nghị

    def test_on_order_partial_consolidation(self):
        mr, mri = self._mr(100)
        self._po(60, mr=mr, mri=mri)
        self.assertEqual(self._oo(), 100)  # 60 trên PO nháp + 40 còn trên đề nghị

    def test_on_order_submitted_po_received_part(self):
        mr, mri = self._mr(100, status="Ordered")
        po = self._po(100, docstatus=1, approval="Đã duyệt", status="Partially Received", mr=mr, mri=mri)
        frappe.db.set_value("SC Purchase Order Item", {"parent": po.name}, "received_qty", 30)
        self.assertEqual(self._oo(), 70)

    def test_on_order_standalone_draft_and_rejected_po(self):
        self._po(50)
        self.assertEqual(self._oo(), 50)
        self._po(40, approval="Từ chối")
        self.assertEqual(self._oo(), 50)

    def test_reorder_job_uses_same_function(self):
        import inspect
        from supplycore.m2_planning import tasks
        from supplycore.m2_planning.doctype.procurement_plan import procurement_plan
        self.assertIn("on_order_qty(", inspect.getsource(tasks._candidate))
        self.assertIn("on_order_qty(", inspect.getsource(procurement_plan))

    # ---- R7-G1-02: trạng thái yêu cầu cấp phát tiếng Việt ----
    def test_dispensed_label_vi(self):
        with open(os.path.join(APP, "translations", "vi.csv"), encoding="utf-8") as f:
            self.assertIn("Dispensed,Đã cấp cho người bệnh", f.read())
        src = open(os.path.join(os.path.dirname(APP), "frontend", "src", "modules.js"), encoding="utf-8").read()
        self.assertIn("Dispensed: 'Đã cấp cho người bệnh'", src)
        self.assertIn("...DR_STATUS_LABEL", src)
        opts = frappe.get_meta("SC Dispensing Request").get_field("status").options.split("\n")
        start = src.index("export const DR_STATUS_LABEL")
        block = src[start:src.index("}", start)]
        for o in opts:
            self.assertIn(f"{o}:" if " " not in o else f"'{o}':", block, o)

    # ---- R7-G1-03: câu riêng về mã vật tư sai chạy trước câu lõi "Không thể tìm thấy Hàng #1" ----
    def _assert_item_msg(self, doc):
        with self.assertRaises(frappe.ValidationError) as cm:
            doc.insert()
        self.assertNotIsInstance(cm.exception, frappe.LinkValidationError)
        self.assertIn("Dòng 1: vật tư QA-R7G1-KHONG-TON-TAI không tồn tại trong danh mục", str(cm.exception))

    def test_fc_unknown_item_custom_message(self):
        fc = frappe.new_doc("Framework Contract")
        fc.append("items", {"item_code": "QA-R7G1-KHONG-TON-TAI", "contract_qty": 1, "unit_price": 1})
        self._assert_item_msg(fc)

    def test_mr_po_unknown_item_custom_message(self):
        mr = frappe.new_doc("SC Material Request")
        mr.append("items", {"item": "QA-R7G1-KHONG-TON-TAI", "qty": 1})
        self._assert_item_msg(mr)
        po = frappe.new_doc("SC Purchase Order")
        po.append("items", {"item": "QA-R7G1-KHONG-TON-TAI", "qty": 1, "rate": 1})
        self._assert_item_msg(po)

    def test_pr_se_unknown_item_custom_message(self):
        for dt in ("SC Purchase Receipt", "SC Stock Entry"):
            d = frappe.new_doc(dt)
            d.append("items", {"item": "QA-R7G1-KHONG-TON-TAI", "qty": 1})
            self._assert_item_msg(d)

    # ---- R7-G1-04: câu báo không lặp "Kho Kho"; chặn ngay khi lưu kế hoạch ở kho không hợp lệ ----
    def test_plan_invalid_warehouse_message_and_block_on_save(self):
        from supplycore.m2_planning.reorder import purchase_warehouse_issue
        q = _ins("SC Warehouse", name=f"Kho R7G1 Biệt trữ {secrets.token_hex(3)}", warehouse_name="Kho R7G1 Biệt trữ",
                 warehouse_type="Quarantine", sc_warehouse_role="Biệt trữ", sc_is_usable=0)
        ward = _ins("SC Warehouse", name=f"Kho R7G1 Khoa {secrets.token_hex(3)}", warehouse_name="Kho R7G1 Khoa",
                    warehouse_type="Department", sc_warehouse_role="Bình thường", sc_is_usable=1, sc_is_ward_cabinet=1)
        for w in (q.name, ward.name):
            msg = purchase_warehouse_issue(w)
            self.assertTrue(msg)
            self.assertNotIn("Kho Kho", msg)
            self.assertTrue(msg.startswith(w))
            pp = frappe.new_doc("Procurement Plan")
            pp.warehouse = w
            with self.assertRaises(frappe.ValidationError) as cm:
                pp._validate_warehouse()
            self.assertIn("không lập yêu cầu vật tư" if w == ward.name else "không dùng để lập kế hoạch", str(cm.exception))
        main = _ins("SC Warehouse", name=f"R7G1 Tổng {secrets.token_hex(3)}", warehouse_name="R7G1 Tổng",
                    warehouse_type="Main", sc_warehouse_role="Bình thường", sc_is_usable=1)
        self.assertIsNone(purchase_warehouse_issue(main.name))
        pp = frappe.new_doc("Procurement Plan")
        pp.warehouse = main.name
        pp._validate_warehouse()  # kho mua hợp lệ không bị chặn

    # ---- R7-G1-05: phiếu khẩn chỉ ưu tiên đầu danh sách khi còn chờ ----
    def test_urgent_flag_only_while_pending(self):
        from supplycore.utils.urgent_request import sync_flags, validate
        dr = _ins("SC Dispensing Request", docstatus=1, status="Issued", purpose="Urgent", sc_is_urgent=1,
                  urgent_reason="test", request_date=today())
        sync_flags("SC Dispensing Request", dr.name)
        self.assertEqual(frappe.db.get_value("SC Dispensing Request", dr.name, "sc_is_urgent"), 0)
        frappe.db.set_value("SC Dispensing Request", dr.name, "status", "Approved")  # hủy phiếu xuất → về chờ cấp
        sync_flags()
        self.assertEqual(frappe.db.get_value("SC Dispensing Request", dr.name, "sc_is_urgent"), 1)
        frappe.db.set_value("SC Dispensing Request", dr.name, "status", "Dispensed")
        sync_flags("SC Dispensing Request", dr.name)
        self.assertEqual(frappe.db.get_value("SC Dispensing Request", dr.name, "sc_is_urgent"), 0)
        d = frappe.new_doc("SC Dispensing Request")
        d.purpose, d.urgent_reason, d.status = "Urgent", "x", "Pending"
        validate(d)
        self.assertEqual(d.sc_is_urgent, 1)
        d.status = "Issued"
        validate(d)
        self.assertEqual(d.sc_is_urgent, 0)
        d.purpose, d.status = "Routine", "Pending"
        validate(d)
        self.assertEqual(d.sc_is_urgent, 0)
