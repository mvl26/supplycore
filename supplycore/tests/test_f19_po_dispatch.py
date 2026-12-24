"""F19 — Gộp đề nghị thành PO, NCC xác nhận qua link. bench --site <site> run-tests --module supplycore.tests.test_f19_po_dispatch"""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_to_date, now_datetime, today

from supplycore.utils import po_dispatch as pd


def _supplier(tag):
    name = frappe.db.get_value("SC Supplier", {"supplier_name": f"_T F19 {tag}"})
    if name:
        return name
    s = frappe.get_doc({"doctype": "SC Supplier", "supplier_name": f"_T F19 {tag}", "email_id": f"f19{tag.lower()}@example.com",
                        "mobile_no": "0900000000", "address": "Hà Nội", "tax_id": f"01000019{ord(tag)}"})
    s.flags.ignore_mandatory = True
    s.insert(ignore_permissions=True)
    return s.name


class TestF19PODispatch(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self._mail = patch("frappe.sendmail")
        self.sent = self._mail.start()
        self._email_ok = patch.object(pd, "has_outgoing_email", return_value=True)  # UX-R6-G1-07: máy test không có email gửi đi
        self._email_ok.start()
        self.wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0, "sc_warehouse_role": "Bình thường"})
        # vật tư hợp lệ pháp lý (F06), không phải mã người thử nghiệm HD26-…
        from supplycore.tests._safe_data import legal_items
        self.items = legal_items(3)
        self.a, self.b = _supplier("A"), _supplier("B")

    def tearDown(self):
        self._mail.stop()
        self._email_ok.stop()
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _mr(self, lines):
        mr = frappe.get_doc({"doctype": "SC Material Request", "transaction_date": today(), "schedule_date": add_days(today(), 7),
                             "warehouse": self.wh, "department": frappe.db.get_value("SC Department", {"disabled": 0}),
                             "purpose": "Purchase",
                             "items": [{"item": it, "qty": q, "uom": frappe.db.get_value("SC Item", it, "uom"),
                                        "estimated_unit_cost": 1000, "schedule_date": add_days(today(), 7)} for it, q in lines]})
        mr.flags.ignore_mandatory = True
        mr.flags.ignore_validate = True
        mr.insert(ignore_permissions=True)
        mr.db_set({"docstatus": 1, "status": "Approved"})
        for r in mr.items:
            r.db_set("docstatus", 1)
        return mr

    def _po(self, qty=100):
        mr = self._mr([(self.items[0], qty)])
        po = frappe.get_doc("SC Purchase Order", pd.make_pos([{"mr_item": mr.items[0].name, "supplier": self.a}])[0])
        po.db_set({"docstatus": 1, "status": "Approved"})
        for r in po.items + po.sc_mr_links:
            r.db_set("docstatus", 1)
        po.reload()
        return po

    def test_ac01_group_by_supplier_and_merge(self):
        i1, i2, i3 = self.items
        m1 = self._mr([(i1, 10), (i2, 5), (i3, 4)])
        m2 = self._mr([(i1, 7), (i2, 3)])
        sel = [{"mr_item": m1.items[0].name, "supplier": self.a}, {"mr_item": m2.items[0].name, "supplier": self.a},
               {"mr_item": m1.items[2].name, "supplier": self.a},
               {"mr_item": m1.items[1].name, "supplier": self.b}, {"mr_item": m2.items[1].name, "supplier": self.b}]
        pos = pd.make_pos(sel)
        self.assertEqual(len(pos), 2)
        pa = frappe.get_doc("SC Purchase Order", pos[0])
        self.assertEqual(pa.supplier, self.a)
        q = {r.item: r.qty for r in pa.items}
        self.assertEqual(q[i1], 17)
        self.assertEqual(len(pa.sc_mr_links), 3)
        self.assertEqual({l.material_request for l in pa.sc_mr_links}, {m1.name, m2.name})
        # BR02: đặt đủ → không còn trong danh sách gộp; MR đặt đủ chuyển Ordered
        left = {r.mr_item for r in pd.pending_lines()}
        self.assertFalse({x["mr_item"] for x in sel} & left)
        self.assertEqual(frappe.db.get_value("SC Material Request", m2.name, "status"), "Ordered")

    def test_br02_partial_remaining(self):
        m = self._mr([(self.items[0], 10)])
        pd.make_pos([{"mr_item": m.items[0].name, "qty": 4, "supplier": self.a}])
        row = [r for r in pd.pending_lines() if r.mr_item == m.items[0].name][0]
        self.assertEqual(row.remaining_qty, 6)
        with self.assertRaises(frappe.ValidationError):
            pd.make_pos([{"mr_item": m.items[0].name, "qty": 7, "supplier": self.a}])

    def test_ac02_partial_confirm_via_link(self):
        po = self._po(100)
        token = pd.send_po(po)
        frappe.set_user("Guest")
        ack = pd.supplier_confirm(token, {po.items[0].name: {"confirmed_qty": 80, "promised_date": add_days(today(), 5)}})
        frappe.set_user("Administrator")
        self.assertEqual(ack, pd.PARTIAL)
        po.reload()
        self.assertEqual((po.sc_supplier_ack, po.sc_ack_source, po.items[0].sc_confirmed_qty), (pd.PARTIAL, "NCC qua link", 80))
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "po_supplier_ack", "reference_name": po.name}))
        # E2: đóng phần còn lại → 20 quay lại danh sách gộp
        po.close_remaining("NCC hết hàng")
        row = [r for r in pd.pending_lines() if r.mr_item == po.sc_mr_links[0].mr_item]
        self.assertEqual(row[0].remaining_qty, 20)

    def test_br04_confirm_over_qty(self):
        po = self._po(10)
        token = pd.send_po(po)
        with self.assertRaises(frappe.ValidationError):
            pd.supplier_confirm(token, {po.items[0].name: {"confirmed_qty": 11}})

    def test_ac03_replaced_token(self):
        po = self._po(10)
        old = pd.send_po(po)
        po.reload()
        po.resend_to_supplier()
        self.assertIsNone(pd.po_by_token(old))
        with self.assertRaises(frappe.ValidationError):
            pd.supplier_confirm(old, {po.items[0].name: {"confirmed_qty": 10}})
        po.reload()
        self.assertIsNotNone(pd.po_by_token(po.sc_ack_token))
        frappe.db.set_value("SC Purchase Order", po.name, "sc_ack_token_expires", add_to_date(now_datetime(), days=-1))
        self.assertIsNone(pd.po_by_token(po.sc_ack_token))

    def test_e1_reminder_once_and_e5_manual(self):
        po = self._po(10)
        pd.send_po(po)
        frappe.db.set_value("SC Purchase Order", po.name, "sent_to_supplier_at", add_to_date(now_datetime(), days=-5))
        pd.check_po_response()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "po_no_response", "reference_name": po.name}))
        first = frappe.db.get_value("SC Purchase Order", po.name, "last_reminder_sent_at")
        pd.check_po_response()
        self.assertEqual(frappe.db.get_value("SC Purchase Order", po.name, "last_reminder_sent_at"), first)
        po.reload()
        self.assertEqual(po.record_supplier_ack(source="Điện thoại"), pd.FULL)
        self.assertEqual(frappe.db.get_value("SC Purchase Order", po.name, "sc_ack_source"), "Điện thoại")

    def test_rate_limit(self):
        tok = "x" * 30
        for _ in range(pd.RATE_LIMIT):
            self.assertFalse(pd.rate_limited(tok))
        self.assertTrue(pd.rate_limited(tok))
        frappe.cache().delete(frappe.cache().make_key(f"supplycore:po_confirm:{tok}"))

    def test_e4_send_error_keeps_approved(self):
        po = self._po(10)
        self.sent.side_effect = frappe.OutgoingEmailError("smtp down")
        with self.assertRaises(frappe.OutgoingEmailError):
            pd.send_po(po)
        self.assertEqual(frappe.db.get_value("SC Purchase Order", po.name, "status"), "Approved")
