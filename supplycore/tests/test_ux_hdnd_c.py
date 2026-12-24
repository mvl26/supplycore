"""HDND-C: lỗi kịch bản BV Phụ sản Nam Định nhóm C (NH, KO, CK, CP, TH). Không phụ thuộc dữ liệu tester; mọi ghi đều rollback.
bench --site supplycore.localhost run-tests --module supplycore.tests.test_ux_hdnd_c"""
import inspect
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.tests._pr_source import last_pr_source
from supplycore.utils import batch_status as bs

SUP = "HDNDC-SUP-TEST"


def _raw(doctype, name, **vals):
    d = frappe.get_doc(dict({"doctype": doctype}, **vals))
    d.name = name
    d.db_insert()
    return d


def _raw_child(doctype, name, parent, parenttype, parentfield, idx=1, **vals):
    d = frappe.get_doc(dict({"doctype": doctype, "parent": parent, "parenttype": parenttype, "parentfield": parentfield,
                             "idx": idx}, **vals))
    d.name = name
    d.db_insert()
    return d


def _sle(name, voucher_type, voucher_no, item, warehouse, qty, batch=None, value=0, date="2001-03-15"):
    return _raw("SC Stock Ledger Entry", name, posting_date=date, voucher_type=voucher_type, voucher_no=voucher_no,
                item=item, warehouse=warehouse, qty_change=qty, batch=batch, stock_value_difference=value, is_cancelled=0)


def _item():
    return frappe.db.get_value("SC Item", {"is_stock_item": 1, "disabled": 0}, ["name", "uom"], as_dict=True)


class TestUxHdndC(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.sql("UPDATE `tabSC Item` SET sc_sds_file = IFNULL(sc_sds_file, '/private/files/_t_sds.pdf'), "
                      "sc_sds_version_date = CURDATE() WHERE sc_is_chemical = 1")
        frappe.db.set_single_value("SupplyCore Settings", "receiving_mode", "Nhập kho Chờ kiểm nhập")
        frappe.db.set_single_value("SupplyCore Settings", "require_supplier_docs", 0)
        frappe.cache.delete_value("supplycore:settings")
        self.store = frappe.db.get_value("SC Warehouse", {"disabled": 0, "sc_warehouse_role": "Bình thường", "warehouse_type": "Sub", "is_group": 0})

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        frappe.cache.delete_value("supplycore:settings")

    def _pr(self, qty=100):
        pr = frappe.copy_doc(last_pr_source())
        pr.posting_date, pr.to_warehouse, pr.qc_required, pr.docstatus = today(), self.store, 1, 0
        pr.items = pr.items[:1]
        r = pr.items[0]
        r.qty, r.batch_no, r.target_bin, r.warehouse = qty, None, None, self.store
        r.supplier_batch_no = "HDC-" + frappe.generate_hash(length=6)
        r.expiry_date = add_days(today(), 700)
        r.conversion_factor = 1
        pr.insert()
        pr.submit()
        pr.reload()
        batch = pr.items[0].batch_no
        frappe.db.set_value("SC Batch", batch, "qc_status", "Accepted")
        bs.release_after_inspection(batch, True, "HDND-C test")
        return pr, batch, r.item

    # ---------------- C-01: trả hết phần Biệt trữ → lô về Khả dụng ----------------
    def test_c01_return_from_quarantine_restores_available(self):
        from supplycore.api.fefo import get_suggested_batches
        pr, batch, item = self._pr(20)
        ch = frappe.get_doc({"doctype": "SC Batch Status Change", "batch": batch, "to_status": bs.QUARANTINE,
                             "warehouse": self.store, "qty": 5, "reason": "HDND-C-01"}).insert()
        ch.submit()
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "sc_batch_status"), bs.QUARANTINE)
        q = bs.temp_warehouse(self.store, bs.QUARANTINE)
        ret = frappe.get_doc({"doctype": "SC Purchase Receipt", "is_return": 1, "supplier": pr.supplier, "return_against": pr.name,
                              "posting_date": today(), "to_warehouse": q, "qc_required": 0, "return_reason": "HDND-C-01",
                              "items": [{"item": item, "qty": 5, "uom": pr.items[0].uom, "rate": pr.items[0].rate,
                                         "batch_no": batch, "warehouse": q, "conversion_factor": 1,
                                         "expiry_date": pr.items[0].expiry_date}]})
        ret.insert()
        ret.submit()
        self.assertFalse([s for s in bs.stock_by_wh(batch) if not bs.is_usable(s.warehouse)])
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "sc_batch_status"), bs.AVAILABLE)
        self.assertIn(batch, [b.get("batch_no") or b.get("batch")
                              for b in get_suggested_batches(item, self.store).get("batches", [])])

    def test_c01_refresh_after_move_rules(self):
        calls = []
        with patch.object(bs, "refresh", side_effect=lambda b, r=None: calls.append(b)):
            q = bs.temp_warehouse(self.store, bs.QUARANTINE)
            se = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Transfer", "from_warehouse": q,
                                 "to_warehouse": self.store, "items": [{"item": "X", "qty": 1, "batch": "B-TEMP"}]})
            bs.refresh_after_move(se, "on_submit")
            self.assertEqual(calls, ["B-TEMP"])
            se.flags.sc_status_change = True  # chứng từ đổi trạng thái tự đặt trạng thái
            bs.refresh_after_move(se, "on_submit")
            self.assertEqual(calls, ["B-TEMP"])
            se2 = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Issue", "from_warehouse": self.store,
                                  "items": [{"item": "X", "qty": 1, "batch": "B-NORMAL"}]})
            bs.refresh_after_move(se2, "on_submit")  # không chạm kho tạm → không tính lại
            self.assertEqual(calls, ["B-TEMP"])
            pr = frappe.get_doc({"doctype": "SC Purchase Receipt", "is_return": 0,
                                 "items": [{"item": "X", "qty": 1, "batch_no": "B-PR", "warehouse": q}]})
            bs.refresh_after_move(pr, "on_submit")  # phiếu nhập thường do after_pr_submit xử lý
            self.assertEqual(calls, ["B-TEMP"])
        hooks = frappe.get_hooks("doc_events")
        self.assertIn("supplycore.utils.batch_status.refresh_after_move", str(hooks.get("SC Stock Entry")))
        self.assertIn("supplycore.utils.batch_status.refresh_after_move", str(hooks.get("SC Purchase Receipt")))

    # ---------------- C-02: hội đồng Đạt gỡ khóa KCS ----------------
    def test_c02_clear_qc_block(self):
        it = _item()
        _raw("SC Batch", "HDNDC-B02", item=it.name, sc_batch_status=bs.AVAILABLE, qc_status="Accepted", blocked=1,
             block_reason="QC Rejected by SC-QI-X: rách")
        self.assertTrue(bs.clear_qc_block("HDNDC-B02"))
        self.assertEqual(frappe.db.get_value("SC Batch", "HDNDC-B02", "blocked"), 0)
        _raw("SC Batch", "HDNDC-B02b", item=it.name, sc_batch_status=bs.RECALLED, blocked=1, block_reason="QC Rejected by X")
        self.assertFalse(bs.clear_qc_block("HDNDC-B02b"))  # trạng thái khóa giữ nguyên
        _raw("SC Batch", "HDNDC-B02c", item=it.name, sc_batch_status=bs.AVAILABLE, blocked=1, block_reason="Thu hồi SC-RCL-1")
        self.assertFalse(bs.clear_qc_block("HDNDC-B02c"))  # khóa không do KCS
        from supplycore.utils import inspection_record
        self.assertIn("clear_qc_block", inspect.getsource(inspection_record.on_submit))

    # ---------------- C-03: Đạt mà SL đạt = 0 ----------------
    def test_c03_pass_requires_accepted_qty(self):
        from supplycore.utils.inspection_record import _validate_items, PASS, FAIL
        row = frappe._dict(idx=1, result=PASS, qty_received=1250, qty_accepted=0, qty_rejected=1250, reject_reason="Khác",
                           purchase_receipt=None, batch_no=None, expiry_date=None)
        doc = SimpleNamespace(items=[row], inspection_date=today())
        with self.assertRaises(frappe.ValidationError) as cm:
            _validate_items(doc)
        self.assertIn("1.250", str(cm.exception))
        row.update(result=FAIL, qty_accepted=5, qty_rejected=1245)
        with self.assertRaises(frappe.ValidationError):
            _validate_items(doc)
        row.update(result=PASS, qty_accepted=1250, qty_rejected=0)
        _validate_items(doc)  # hợp lệ

    # ---------------- C-04: người nhận cảnh báo theo phạm vi kho ----------------
    def test_c04_managers_by_warehouse_scope(self):
        users = ["m1@x", "m2@x", "m3@x", "m4@x", "m5@x"]
        scope = {"m1@x": ["KHO-A"], "m2@x": ["KHO-A"], "m3@x": ["KHO-A"], "m4@x": ["KHO-B"], "m5@x": None}
        with patch("supplycore.utils.urgent_request._users_with_roles", return_value=users), \
                patch("supplycore.utils.scope.allowed_warehouses", side_effect=lambda u: scope[u]):
            self.assertEqual(bs.managers_of("KHO-B"), ["m4@x", "m5@x"])  # trước đây: 3 người đầu (m1..m3)
            self.assertEqual(bs.managers_of("KHO-X"), ["m5@x"])
        from supplycore.utils import transfer_receipt
        self.assertIn("managers_of", inspect.getsource(transfer_receipt._managers))

    # ---------------- C-05 / KO-12: cách ly đúng kho, mọi kho đang giữ ----------------
    def test_c05_quarantine_to_own_temp_warehouses(self):
        pr, batch, item = self._pr(30)
        dept = frappe.get_doc({"doctype": "SC Warehouse", "warehouse_name": "_T Khoa HDND C05", "warehouse_type": "Department", "department": frappe.db.get_value("SC Department", {}, "name"),
                               "parent_warehouse": frappe.db.get_value("SC Warehouse", self.store, "parent_warehouse")}).insert()
        bs.transfer(batch, self.store, dept.name, 10, "HDND-C-05 test")
        a = frappe.get_doc({"doctype": "SC Alert", "alert_type": "expiring_batch", "severity": "Warning", "alert_date": today(),
                            "title": "HDND-C-05", "message": "x", "reference_doctype": "SC Batch", "reference_name": batch})
        a.flags.ignore_permissions = True
        a.insert()
        res = a.action_quarantine_batch()
        self.assertEqual(len(res["entries"]), 2)
        targets = {e["from_warehouse"]: e["to_warehouse"] for e in res["entries"]}
        for src, dst in targets.items():
            self.assertEqual(bs.wh_role(dst), bs.QUARANTINE)
            self.assertEqual(bs.main_store(dst), src)  # kho Biệt trữ của CHÍNH kho đang giữ
        self.assertEqual({e["from_warehouse"]: e["qty"] for e in res["entries"]}, {self.store: 20, dept.name: 10})
        se = frappe.get_doc("SC Stock Entry", res["entries"][0]["name"])
        se.submit()
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "sc_batch_status"), bs.QUARANTINE)
        a.reload()
        self.assertEqual(a.action_name, res["name"])

    def test_c05_expiry_levels(self):
        from supplycore.m11_dashboard.tasks import expiry_levels, _expiry_level
        self.assertEqual(expiry_levels(frappe._dict(threshold_levels="")), [90, 60, 30])
        self.assertEqual(expiry_levels(frappe._dict(threshold_levels="30, 90;60")), [90, 60, 30])
        lv = [90, 60, 30]
        self.assertEqual(_expiry_level(25, lv), 30)
        self.assertEqual(_expiry_level(80, lv), 90)
        self.assertIsNone(_expiry_level(120, lv))
        self.assertTrue(frappe.get_meta("SC Alert Rule").has_field("threshold_levels"))

    def test_c05_scan_levels_and_escalation(self):
        from supplycore.m11_dashboard.tasks import _scan_expiring_batch
        it = _item()
        b = "HDNDC-B05S"
        _raw("SC Batch", b, item=it.name, sc_batch_status=bs.AVAILABLE, expiry_date=add_days(today(), 80), disabled=0, blocked=0)
        _sle("HDNDC-SLE05S", "SC Stock Entry", "X", it.name, self.store, 10, batch=b, date=today())
        _raw("SC Alert Rule", "HDNDC-RULE", title="HDNDC", alert_type="expiring_batch", enabled=0, channel_email=0,
             channel_sms=0, channel_inapp=1, threshold_levels="90,60,30")
        rule = frappe._dict(name="HDNDC-RULE", alert_type="expiring_batch", severity="Warning", threshold_value=30,
                            threshold_levels="90,60,30")
        _scan_expiring_batch(rule)  # quy tắc không có bản ghi → không gửi kênh ngoài
        a = frappe.db.get_value("SC Alert", {"reference_name": b, "resolved": 0}, ["name", "title", "severity"], as_dict=True)
        self.assertTrue(a and "≤90" in a.title)  # trước đây quy tắc 30 ngày không cảnh báo lô còn 80 ngày
        frappe.db.set_value("SC Batch", b, "expiry_date", add_days(today(), 25))
        _scan_expiring_batch(rule)  # quy tắc không có bản ghi → không gửi kênh ngoài
        rows = frappe.get_all("SC Alert", filters={"reference_name": b, "resolved": 0}, fields=["title", "severity"])
        self.assertEqual(len(rows), 1)  # nâng mức, không tạo trùng
        self.assertIn("≤30", rows[0].title)
        self.assertEqual(rows[0].severity, "Critical")

    # ---------------- C-06 / CP-15: chi phí khoa gồm cấp phát trực tiếp ----------------
    def test_c06_dept_cost_includes_direct_issue(self):
        from supplycore.utils.dept_cost import cost_rows
        it = _item()
        dept = frappe.db.get_value("SC Department", {}, "name")
        wh_central = frappe.db.get_value("SC Warehouse", {"disabled": 0, "sc_warehouse_role": "Bình thường", "is_group": 0,
                                                          "department": ["in", ["", None]]}, "name") or self.store
        wh_dept = frappe.db.get_value("SC Warehouse", {"disabled": 0, "department": dept, "is_group": 0})
        _raw("SC Dispensing Request", "HDNDC-DR06", department=dept, request_date="2001-03-10", purpose="Normal", docstatus=1)
        _raw("SC Stock Entry", "HDNDC-SE06", entry_type="Material Issue", posting_date="2001-03-15", from_warehouse=wh_central,
             purpose="Dispensing Request HDNDC-DR06", docstatus=1)
        _sle("HDNDC-SLE06a", "SC Stock Entry", "HDNDC-SE06", it.name, wh_central, -2, value=-38180)
        if wh_dept:  # xuất từ kho khoa: đã tính lúc vào kho khoa → không đếm lại
            _raw("SC Stock Entry", "HDNDC-SE06b", entry_type="Material Issue", posting_date="2001-03-15", from_warehouse=wh_dept,
                 purpose="Dispensing Request HDNDC-DR06", docstatus=1)
            _sle("HDNDC-SLE06b", "SC Stock Entry", "HDNDC-SE06b", it.name, wh_dept, -1, value=-500)
        rows = cost_rows("2001-03-01", "2001-03-31", [dept], group_by=("department",))
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(flt(rows[0].value), 38180)
        rows = cost_rows("2001-03-01", "2001-03-31", None, group_by=("department", "month", "item_group"))
        self.assertAlmostEqual(sum(flt(r.value) for r in rows if r.department == dept), 38180)
        # ABC (không nhóm theo khoa) giữ nguyên cách tính
        self.assertFalse([r for r in cost_rows("2001-03-01", "2001-03-31", None, group_by=("item", "warehouse"))
                          if r.warehouse == wh_central])

    # ---------------- C-07 / TH-03: danh sách ảnh hưởng gồm hàng đã dùng ----------------
    def test_c07_affected_items_include_his_and_department_issues(self):
        it = _item()
        dept = frappe.db.get_value("SC Department", {}, "name")
        wh = self.store
        b = "HDNDC-B07"
        _raw("SC Batch", b, item=it.name, sc_batch_status=bs.AVAILABLE)
        _raw("SC Consumption Record", "HDNDC-CR07", his_record_id="X1", encounter_id="LK-HDNDC-1", consumed_on="2001-03-15 08:00:00",
             qty=275, item=it.name, warehouse=wh, department=dept, docstatus=1, status="Đã trừ kho")
        _sle("HDNDC-SLE07a", "SC Consumption Record", "HDNDC-CR07", it.name, wh, -275, batch=b)
        _raw("SC Dispensing Request", "HDNDC-DR07", department=dept, request_date="2001-03-10", purpose="Normal", docstatus=1)
        _raw("SC Stock Entry", "HDNDC-SE07", entry_type="Material Issue", posting_date="2001-03-15", from_warehouse=wh,
             purpose="Dispensing Request HDNDC-DR07", docstatus=1)
        _sle("HDNDC-SLE07b", "SC Stock Entry", "HDNDC-SE07", it.name, wh, -300, batch=b)
        # phiếu xuất đã có phiếu cấp người bệnh → không liệt kê lần nữa
        _raw("SC Stock Entry", "HDNDC-SE07c", entry_type="Material Issue", posting_date="2001-03-15", from_warehouse=wh,
             purpose="Dispensing Request HDNDC-DR07", docstatus=1)
        _sle("HDNDC-SLE07c", "SC Stock Entry", "HDNDC-SE07c", it.name, wh, -1, batch=b)
        _raw("SC Patient Dispensing", "HDNDC-PD07", stock_entry="HDNDC-SE07c", dispensing_request="HDNDC-DR07", docstatus=1)
        rn = frappe.new_doc("SC Recall Notice")
        rn.batch_no, rn.item = b, it.name
        rn._append_used_rows()
        got = {(r.voucher_type, r.voucher_no): r for r in rn.affected_items}
        self.assertEqual(set(got), {("SC Consumption Record", "HDNDC-CR07"), ("SC Stock Entry", "HDNDC-SE07")})
        self.assertEqual(flt(got[("SC Consumption Record", "HDNDC-CR07")].qty_dispensed), 275)
        self.assertEqual(got[("SC Consumption Record", "HDNDC-CR07")].status, "Used (No Recovery)")
        self.assertEqual(flt(got[("SC Stock Entry", "HDNDC-SE07")].qty_dispensed), 300)
        self.assertEqual(got[("SC Stock Entry", "HDNDC-SE07")].department, dept)
        rn._compute_summary()
        self.assertEqual(flt(rn.total_affected_qty), 575)
        self.assertEqual(flt(rn.outstanding_qty), 300)  # phần đã dùng HIS không còn để thu

    # ---------------- C-08 / TH-02: giấy báo nợ theo hóa đơn gốc ----------------
    def test_c08_return_source_and_debit_note_rate(self):
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import (
            batch_source_receipt, return_source_receipt, _orig_invoice_of)
        it = _item()
        if not frappe.db.exists("SC Supplier", SUP):
            _raw("SC Supplier", SUP, supplier_name="HDNDC NCC test", tax_id="9990007772001")
        b = "HDNDC-B08"
        _raw("SC Batch", b, item=it.name, sc_batch_status=bs.AVAILABLE)
        _raw("SC Purchase Receipt", "HDNDC-PR08", supplier=SUP, posting_date="2001-03-01", docstatus=1, is_return=0)
        _raw_child("SC Purchase Receipt Item", "HDNDC-PRI08", "HDNDC-PR08", "SC Purchase Receipt", "items", item=it.name,
                   qty=1900, uom=it.uom, rate=14600, batch_no=b, conversion_factor=1)
        _raw("SC Purchase Invoice", "HDNDC-PI08", supplier=SUP, purchase_receipt="HDNDC-PR08", invoice_date="2001-03-02",
             vat_rate=5, docstatus=1, is_debit_note=0, is_credit_note=0)
        _raw_child("SC PI Item", "HDNDC-PII08", "HDNDC-PI08", "SC Purchase Invoice", "items", item=it.name, qty=1900,
                   uom=it.uom, rate=13904.76, batch_no=b, pr_item_ref="HDNDC-PRI08")
        self.assertEqual(batch_source_receipt(b, SUP, 1324), "HDNDC-PR08")
        self.assertIsNone(batch_source_receipt(b, SUP, 5000))
        _raw("SC Purchase Receipt", "HDNDC-RET08", supplier=SUP, posting_date="2001-03-05", docstatus=1, is_return=1)
        _raw_child("SC Purchase Receipt Item", "HDNDC-RETI08", "HDNDC-RET08", "SC Purchase Receipt", "items", item=it.name,
                   qty=1324, uom=it.uom, rate=14600, batch_no=b, conversion_factor=1)
        ret = frappe.get_doc("SC Purchase Receipt", "HDNDC-RET08")
        self.assertEqual(return_source_receipt(ret), "HDNDC-PR08")  # phiếu trả từ lệnh thu hồi cũ (không ghi phiếu gốc)
        self.assertEqual(_orig_invoice_of(return_source_receipt(ret)).name, "HDNDC-PI08")
        ret.flags.auto_debit = True
        dn = frappe.get_doc("SC Purchase Invoice", ret.make_debit_note())
        self.assertAlmostEqual(flt(dn.items[0].rate), 13904.76, 2)
        self.assertEqual(flt(dn.vat_rate), 5)
        self.assertAlmostEqual(flt(dn.grand_total), 19330397, delta=2)
        # lệnh thu hồi ghi phiếu nhập gốc khi lập phiếu trả
        from supplycore.m10_traceability.doctype.sc_recall_notice import sc_recall_notice as m
        self.assertIn("batch_source_receipt", inspect.getsource(m.SCRecallNotice.create_return_to_supplier))

    # ---------------- C-09: liên kết hai chiều phiếu trả ↔ phiếu nhập hàng đổi ----------------
    def test_c09_linked_receipts_both_ways(self):
        from supplycore.api.frontend import _linked_receipts
        _raw("SC Purchase Receipt", "HDNDC-REP09", supplier=SUP, posting_date="2001-03-01", docstatus=1, is_return=0)
        _raw("SC Purchase Receipt", "HDNDC-RET09", supplier=SUP, posting_date="2001-03-01", docstatus=1, is_return=1,
             replacement_pr="HDNDC-REP09", return_status="Replaced")
        back = _linked_receipts("HDNDC-REP09")
        self.assertEqual([(r["name"], r["relation"]) for r in back], [("HDNDC-RET09", "Đổi cho phiếu trả")])
        fwd = _linked_receipts("HDNDC-RET09")
        self.assertEqual([(r["name"], r["relation"]) for r in fwd], [("HDNDC-REP09", "Phiếu nhập hàng đổi")])

    # ---------------- C-10: tháng dạng mm/yyyy ----------------
    def test_c10_month_formats(self):
        from supplycore.utils.dept_cost import _months
        self.assertEqual(_months("12/2026", None), _months("2026-12", None))
        self.assertEqual(str(_months("1/2027", "02/2027")[1]), "2027-02-28")
        with self.assertRaises(frappe.ValidationError):
            _months("13/2026", None)
