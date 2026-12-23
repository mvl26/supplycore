"""F29 — Tủ trực, cơ số, bù tủ. bench --site <site> run-tests --module supplycore.tests.test_f29_ward_cabinet"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, nowdate

from supplycore.utils import ward_cabinet as wc

CAB = "_T Tủ trực F29"


class TestF29WardCabinet(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        # UX-V31-Q13: vật tư quản lý lô không chuyển tồn "không lô" → chọn vật tư không quản lý lô cho kịch bản tủ trực
        row = frappe.db.sql("""SELECT sle.warehouse, sle.item FROM `tabSC Stock Ledger Entry` sle
            JOIN `tabSC Warehouse` w ON w.name = sle.warehouse AND w.warehouse_type = 'Sub'
            JOIN `tabSC Item` i ON i.name = sle.item
            LEFT JOIN `tabSC Batch` b ON b.name = sle.batch
            WHERE sle.is_cancelled = 0 AND (i.has_batch_no = 0 OR (IFNULL(sle.batch, '') != '' AND IFNULL(b.blocked, 0) = 0
                  AND b.expiry_date > DATE_ADD(CURDATE(), INTERVAL 30 DAY) AND IFNULL(b.qc_status, '') IN ('', 'Accepted')))
            GROUP BY sle.warehouse, sle.item HAVING SUM(sle.qty_change) >= 20 ORDER BY MAX(i.has_batch_no) LIMIT 2""")
        if not row:
            self.skipTest("không có vật tư (lô dùng được) còn tồn ở kho con")
        self.store, self.item = row[0]
        self.item2 = frappe.db.get_value("SC Item", {"name": ["not in", [self.item]], "disabled": 0}, "name")
        if not frappe.db.exists("SC Warehouse", CAB):
            frappe.get_doc({"doctype": "SC Warehouse", "warehouse_name": CAB, "warehouse_type": "Department",
                            "parent_warehouse": frappe.db.get_value("SC Warehouse", self.store, "parent_warehouse"),
                            "department": frappe.db.get_value("SC Department", {}, "name")}).insert(ignore_permissions=True)
        frappe.db.set_value("SC Warehouse", CAB, {"sc_is_ward_cabinet": 1, "sc_supplying_store": self.store,
                                                  "sc_replenish_cycle": "Hằng ngày", "sc_last_replenished": None})
        frappe.clear_document_cache("SC Warehouse", CAB)
        frappe.local.document_cache = {}
        frappe.clear_cache(doctype="SC Warehouse")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _par(self, par=20, mn=5, mx=25, eff=None):
        d = frappe.get_doc({"doctype": "SC Cabinet Par Level", "cabinet": CAB, "effective_from": eff or nowdate(),
                            "items": [{"item": self.item, "par_qty": par, "min_qty": mn, "max_qty": mx}]}).insert()
        d.flags.ignore_permissions = True
        d.approval_status = "Đã duyệt"
        d.db_set("approval_status", "Đã duyệt")
        d.submit()
        return d

    def _stock(self, qty):
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        SCStockLedgerEntry.post(item=self.item, warehouse=CAB, qty_change=qty, valuation_rate=1000,
                                voucher_type="SC Stock Entry", voucher_no="_T-F29", voucher_detail_no="_T-F29-1")

    def test_ac01_job_par_minus_stock(self):
        self._par()
        self._stock(12)
        made = wc.daily_replenish()
        rep = frappe.get_doc("SC Cabinet Replenishment", {"cabinet": CAB, "docstatus": 0})
        self.assertIn(rep.name, made)
        self.assertEqual(rep.mode, "Tự động")
        self.assertEqual(flt(rep.items[0].replenish_qty), 8)
        self.assertEqual(flt(rep.items[0].current_qty), 12)

    def test_br02_cap(self):
        self._par(par=20, mn=5, mx=22)
        self._stock(12)
        rep = frappe.get_doc(frappe.get_doc("SC Cabinet Replenishment", wc.make_manual(CAB)).as_dict())
        rep.items[0].replenish_qty = 11  # > tối đa − tồn = 10
        with self.assertRaises(frappe.ValidationError):
            rep.save()

    def test_ac02_block_item_outside_par(self):
        self._par()
        tr = frappe.get_doc({"doctype": "SC Transfer Request", "request_date": nowdate(), "transfer_type": "Replenishment",
                             "from_warehouse": self.store, "to_warehouse": CAB,
                             "required_by": nowdate(), "items": [{"item": self.item2, "requested_qty": 1, "approved_qty": 1}]})
        with self.assertRaises(frappe.ValidationError):
            tr.insert()

    def test_ac03_two_step(self):
        self._par()
        self._stock(12)
        name = wc.make_manual(CAB)
        rep = frappe.get_doc("SC Cabinet Replenishment", name)
        rep.submit()
        rep.reload()
        self.assertEqual(rep.status, "Chờ cấp")
        tr = frappe.get_doc("SC Transfer Request", rep.linked_transfer)
        self.assertEqual((tr.docstatus, tr.transfer_type, tr.sc_transfer_mode), (1, "Replenishment", "Hai bước"))
        se = frappe.get_doc("SC Stock Entry", tr.make_stock_entry())
        se.submit()
        tr.reload()
        self.assertEqual(tr.sc_receive_status, "Chờ nhận")
        self.assertEqual(frappe.db.get_value("SC Cabinet Replenishment", name, "status"), "Đang chuyển")
        self.assertEqual(wc.cabinet_stock(CAB).get(self.item), 12)  # chưa vào tủ khi khoa chưa xác nhận

    def test_br03_versions(self):
        a = self._par(par=20)
        b = self._par(par=30, mx=35, eff=add_days(nowdate(), 2))
        self.assertEqual(frappe.db.get_value("SC Cabinet Par Level", b.name, "status"), wc.PENDING)
        self.assertEqual(wc.active_par(CAB), a.name)
        wc.daily_replenish(add_days(nowdate(), 2))
        self.assertEqual(frappe.db.get_value("SC Cabinet Par Level", a.name, "status"), wc.EXPIRED)
        self.assertEqual(wc.active_par(CAB, add_days(nowdate(), 2)), b.name)

    def test_e1_over_max_alert(self):
        self._par(par=20, mx=25)
        self._stock(30)
        wc.daily_replenish()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "cabinet_over_par", "reference_name": CAB}))
