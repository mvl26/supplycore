"""HDND-XS: luồng xuyên suốt HĐ (kịch bản BV Phụ sản Nam Định nhóm XS). Không phụ thuộc dữ liệu tester; mọi ghi đều rollback.
bench --site supplycore.localhost run-tests --module supplycore.tests.test_ux_hdnd_xs"""
import inspect
import json
import os
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, nowdate, today

from supplycore.tests._pr_source import last_pr_source
from supplycore.utils import batch_status as bs
from supplycore.utils import payment_request as prq

SUP = "HDNDXS-SUP-TEST"
FC_A, FC_B = "HDNDXS-FC-A", "HDNDXS-FC-B"


def _src(*parts):
    return open(os.path.join(frappe.get_app_path("supplycore"), "..", "frontend", "src", *parts), encoding="utf-8").read()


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


def _item():
    return frappe.db.get_value("SC Item", {"is_stock_item": 1, "disabled": 0}, ["name", "uom"], as_dict=True)


def _user(email, roles):
    if not frappe.db.exists("User", email):
        u = frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0,
                            "user_type": "System User"})
        u.flags.ignore_permissions = True
        u.insert()
    u = frappe.get_doc("User", email)
    u.set("roles", [])
    for r in roles:
        u.append("roles", {"role": r})
    u.flags.ignore_permissions = True
    u.save()
    return email


class TestHdndXS(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.flags.pop("sc_dn_origin", None)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        frappe.flags.pop("sc_dn_origin", None)
        frappe.cache.delete_value("supplycore:settings")

    # ================= dữ liệu công nợ: 2 hợp đồng của cùng NCC =================
    def _sup(self):
        if not frappe.db.exists("SC Supplier", SUP):
            _raw("SC Supplier", SUP, supplier_name="HDNDXS NCC test", tax_id="9990007773001")
        frappe.db.set_value("SC Supplier", SUP, {"bank_verified": 1, "bank_account_no": "0451000777888", "bank_name": "VCB",
                                                 "bank_account_holder": "CONG TY XS", "disabled": 0, "blacklist_flag": 0},
                            update_modified=False)
        return SUP

    def _pi(self, name, total, fc=None, due=None, inv_date=None, pr=None):
        it = _item()
        _raw("SC Purchase Invoice", name, supplier=SUP, invoice_date=inv_date or add_days(nowdate(), -5),
             due_date=due or add_days(nowdate(), 30), subtotal=total, grand_total=total, outstanding_amount=total,
             purchase_receipt=pr, is_debit_note=0, is_credit_note=0, status="Approved", docstatus=1,
             supplier_invoice_no=name)
        poi = None
        if fc:
            po = name + "-PO"
            _raw("SC Purchase Order", po, supplier=SUP, transaction_date=nowdate(), docstatus=1)
            poi = _raw_child("SC Purchase Order Item", po + "-I", po, "SC Purchase Order", "items", item=it.name, qty=1,
                             rate=total, uom=it.uom, sc_framework_contract=fc).name
        _raw_child("SC PI Item", name + "-I", name, "SC Purchase Invoice", "items", item=it.name, qty=1, uom=it.uom,
                   rate=total, amount=total, po_item_ref=poi)
        return name

    def _dn(self, name, amount, orig_pr, inv_date=None):
        """Giấy báo nợ của phiếu trả trỏ phiếu nhập gốc orig_pr."""
        ret = name + "-RET"
        _raw("SC Purchase Receipt", ret, supplier=SUP, posting_date=nowdate(), docstatus=1, is_return=1, return_against=orig_pr)
        _raw("SC Purchase Invoice", name, supplier=SUP, invoice_date=inv_date or add_days(nowdate(), -3), due_date=nowdate(),
             subtotal=amount, grand_total=amount, outstanding_amount=-amount, is_debit_note=1, is_credit_note=0,
             return_against_pr=ret, purchase_receipt=ret, status="Approved", docstatus=1, supplier_invoice_no=name)
        return name

    def _ledger(self):
        """HĐ1 (hợp đồng A, gốc của GBN-A 19.330.398), HĐ2 (A), HĐ3 (hợp đồng B, gốc của GBN-B 1.460.000 — nhóm khác)."""
        self._sup()
        for fc in (FC_A, FC_B):
            if not frappe.db.exists("Framework Contract", fc):
                _raw("Framework Contract", fc, supplier=SUP, docstatus=1, contract_number=fc, total_value=5_000_000_000)
        for pr in ("HDNDXS-PR1", "HDNDXS-PR3"):
            _raw("SC Purchase Receipt", pr, supplier=SUP, posting_date=add_days(nowdate(), -6), docstatus=1, is_return=0)
        self._pi("HDNDXS-PI3", 30_000_000, FC_B, due=add_days(nowdate(), 5), inv_date=add_days(nowdate(), -9), pr="HDNDXS-PR3")
        self._pi("HDNDXS-PI1", 314_137_532, FC_A, due=add_days(nowdate(), 20), pr="HDNDXS-PR1")
        self._pi("HDNDXS-PI2", 3_750_023, FC_A, due=add_days(nowdate(), 25))
        self._dn("HDNDXS-DNB", 1_460_000, "HDNDXS-PR3", inv_date=add_days(nowdate(), -8))
        self._dn("HDNDXS-DNA", 19_330_398, "HDNDXS-PR1")

    def _out(self, name):
        return flt(frappe.db.get_value("SC Purchase Invoice", name, "outstanding_amount"))

    # ---------------- XS-03 / XS-30: phân bổ giấy báo nợ theo hóa đơn gốc / cùng hợp đồng ----------------
    def test_xs03_dn_origin_and_schedule_by_contract(self):
        self._ledger()
        self.assertEqual(prq.dn_origin("HDNDXS-DNA"), ("HDNDXS-PI1", FC_A))
        self.assertEqual(prq.dn_origin("HDNDXS-DNB"), ("HDNDXS-PI3", FC_B))
        with patch.object(prq, "blockers", side_effect=lambda *a: []):
            rows = {r.name: r for r in prq.schedule(SUP)}
        # GBN-B (ngày sớm hơn, hóa đơn HĐ3 đến hạn trước) không chia sang HĐ1; GBN-A cấn vào chính HĐ1
        self.assertEqual(flt(rows["HDNDXS-PI1"].available), 314_137_532 - 19_330_398)
        self.assertEqual([x["dn"] for x in rows["HDNDXS-PI1"].credit_alloc], ["HDNDXS-DNA"])
        self.assertEqual(flt(rows["HDNDXS-PI3"].available), 30_000_000 - 1_460_000)
        self.assertEqual(flt(rows["HDNDXS-PI2"].available), 3_750_023)
        self.assertFalse(rows["HDNDXS-PI2"].get("credit_applied"))

    def test_xs03_remaining_credit_same_contract_only(self):
        self._ledger()
        # HĐ1 chỉ còn 10.000.000 → phần còn của GBN-A sang HĐ2 (cùng hợp đồng A), không sang HĐ3 (hợp đồng B)
        frappe.db.set_value("SC Purchase Invoice", "HDNDXS-PI1", "outstanding_amount", 10_000_000)
        with patch.object(prq, "blockers", side_effect=lambda *a: []):
            rows = {r.name: r for r in prq.schedule(SUP)}
        self.assertEqual(flt(rows["HDNDXS-PI1"].available), 0)
        self.assertEqual(flt(rows["HDNDXS-PI2"].available), 0)  # 3.750.023 bị cấn hết
        self.assertEqual(flt(rows["HDNDXS-PI3"].available), 30_000_000 - 1_460_000)

    def test_xs30_request_and_payment_settle_invoice_and_debit_note(self):
        self._ledger()
        with patch.object(prq, "blockers", side_effect=lambda *a: []):
            name = prq.create_request(SUP, ["HDNDXS-PI1", "HDNDXS-PI2"])
            req = frappe.get_doc("SC Payment Request", name)
            rows = {r.purchase_invoice: r for r in req.invoices}
            self.assertEqual(rows["HDNDXS-PI1"].sc_debit_notes, "HDNDXS-DNA: 19330398")
            self.assertEqual(flt(rows["HDNDXS-PI1"].sc_credit_applied), 19_330_398)
            self.assertEqual(flt(req.total), 314_137_532 - 19_330_398 + 3_750_023)
            # đề nghị đang mở giữ phần cấn trừ — lịch không cho đề nghị lại 19.330.398 của HĐ1
            self.assertAlmostEqual(prq.requested_open("HDNDXS-PI1"), 314_137_532)
            req.submit()
            pe = frappe.get_doc("SC Payment Entry", prq.make_payment_entry(req)[0])
            pe.submit()
        self.assertEqual(self._out("HDNDXS-PI1"), 0)
        self.assertEqual(self._out("HDNDXS-PI2"), 0)
        self.assertEqual(self._out("HDNDXS-DNA"), 0)
        self.assertEqual(self._out("HDNDXS-DNB"), -1_460_000)  # giấy báo nợ hợp đồng khác không bị đụng
        self.assertEqual(json.loads(frappe.db.get_value("SC Payment Entry", pe.name, "sc_credit_offsets")),
                         [{"inv": "HDNDXS-PI1", "dn": "HDNDXS-DNA", "amt": 19330398}])

    def test_xs03_manual_pick_and_cross_contract_blocked(self):
        self._ledger()
        with patch.object(prq, "blockers", side_effect=lambda *a: []):
            base = {"doctype": "SC Payment Request", "supplier": SUP, "request_type": "Thanh toán", "funding_source": "NSNN"}
            # chọn giấy báo nợ của hợp đồng B cấn vào HĐ1 (hợp đồng A) → chặn
            with self.assertRaises(frappe.ValidationError) as cm:
                frappe.get_doc(dict(base, invoices=[{"purchase_invoice": "HDNDXS-PI1", "amount_to_pay": 1_000_000,
                                                     "sc_debit_notes": "HDNDXS-DNB"}])).insert()
            self.assertIn("hợp đồng", str(cm.exception))
            # chọn đúng giấy báo nợ, bỏ trống số tiền = cấn tối đa; đề nghị trả tự giảm cho vừa còn nợ
            d = frappe.get_doc(dict(base, invoices=[{"purchase_invoice": "HDNDXS-PI1", "amount_to_pay": 314_137_532,
                                                     "sc_debit_notes": "HDNDXS-DNA"}])).insert()
            self.assertEqual(d.invoices[0].sc_debit_notes, "HDNDXS-DNA: 19330398")
            self.assertEqual(flt(d.invoices[0].amount_to_pay), 314_137_532 - 19_330_398)
            # giấy báo nợ đã giữ trên đề nghị đang mở → đề nghị khác không giữ thêm được
            with self.assertRaises(frappe.ValidationError):
                frappe.get_doc(dict(base, invoices=[{"purchase_invoice": "HDNDXS-PI2", "amount_to_pay": 1_000_000,
                                                     "sc_debit_notes": "HDNDXS-DNA: 1000000"}])).insert()
        self.assertEqual(prq.parse_credits("A: 19.330.398; B"), [("A", 19330398.0), ("B", None)])

    # ---------------- XS-02 / XS-25: phiếu chi từ đề nghị — chỉ cấn GBN đã chọn, qua quy trình duyệt ----------------
    def test_xs02_partial_request_does_not_pull_supplier_debit_notes(self):
        self._ledger()
        with patch.object(prq, "blockers", side_effect=lambda *a: []):
            req = frappe.get_doc({"doctype": "SC Payment Request", "supplier": SUP, "request_type": "Thanh toán",
                                  "funding_source": "NSNN",
                                  "invoices": [{"purchase_invoice": "HDNDXS-PI1", "amount_to_pay": 200_000_000}]}).insert()
            req.submit()
            pe = frappe.get_doc("SC Payment Entry", prq.make_payment_entry(req)[0])
            pe.submit()
        self.assertEqual(self._out("HDNDXS-PI1"), 114_137_532)
        self.assertEqual(self._out("HDNDXS-DNA"), -19_330_398)
        self.assertEqual(self._out("HDNDXS-DNB"), -1_460_000)
        self.assertFalse(frappe.db.get_value("SC Payment Entry", pe.name, "sc_credit_offsets"))

    def test_xs25_payment_entry_from_request_stays_exempt(self):
        # Quyết định của anh (17/12): GĐ duyệt đề nghị thanh toán là đủ → phiếu chi theo đề nghị đã duyệt không duyệt lại.
        # HDND-XS-25 chỉ sửa phần cấn trừ giấy báo nợ (xem test_xs02_*).
        from supplycore.m8_accounting.doctype.sc_payment_entry.sc_payment_entry import SCPaymentEntry
        pe = frappe.new_doc("SC Payment Entry")
        pe.sc_payment_request = "X"
        with patch.object(frappe.db, "get_value", return_value=1):
            self.assertTrue(pe.approval_exempt())
        self.assertIn("ignore_approval = True", inspect.getsource(SCPaymentEntry.before_submit))

    # ---------------- XS-01 (đã sửa bởi HDND-C-01): trả NCC hết phần Biệt trữ → lô Khả dụng ----------------
    def _pr(self, qty=100, sbn=None, exp=None):
        frappe.db.set_single_value("SupplyCore Settings", "receiving_mode", "Nhập kho Chờ kiểm nhập")
        frappe.db.set_single_value("SupplyCore Settings", "require_supplier_docs", 0)
        frappe.cache.delete_value("supplycore:settings")
        frappe.db.sql("UPDATE `tabSC Item` SET sc_sds_file = IFNULL(sc_sds_file, '/private/files/_t_sds.pdf'), "
                      "sc_sds_version_date = CURDATE() WHERE sc_is_chemical = 1")
        store = frappe.db.get_value("SC Warehouse", {"disabled": 0, "sc_warehouse_role": "Bình thường", "warehouse_type": "Sub", "is_group": 0})
        pr = frappe.copy_doc(last_pr_source())
        pr.posting_date, pr.to_warehouse, pr.qc_required, pr.docstatus = today(), store, 1, 0
        pr.items = pr.items[:1]
        r = pr.items[0]
        r.qty, r.batch_no, r.target_bin, r.warehouse = qty, None, None, store
        r.supplier_batch_no = sbn or "XS-" + frappe.generate_hash(length=6)
        r.expiry_date = exp or add_days(today(), 700)
        r.conversion_factor = 1
        pr.insert()
        pr.submit()
        pr.reload()
        return pr, store

    def test_xs01_return_rejected_part_releases_lot(self):
        pr, store = self._pr(30)
        batch, item = pr.items[0].batch_no, pr.items[0].item
        frappe.db.set_value("SC Batch", batch, "qc_status", "Accepted")
        bs.release_after_inspection(batch, True, "HDND-XS-01")
        q = bs.temp_warehouse(store, bs.QUARANTINE)
        bs.transfer(batch, store, q, 5, "HDND-XS-01 phần không đạt")  # biên bản Đạt một phần: 5 vào Biệt trữ
        bs.set_status(batch, bs.QUARANTINE, "HDND-XS-01")
        ret = frappe.get_doc({"doctype": "SC Purchase Receipt", "is_return": 1, "supplier": pr.supplier, "return_against": pr.name,
                              "posting_date": today(), "to_warehouse": q, "qc_required": 0, "return_reason": "HDND-XS-01",
                              "items": [{"item": item, "qty": 5, "uom": pr.items[0].uom, "rate": pr.items[0].rate,
                                         "batch_no": batch, "warehouse": q, "conversion_factor": 1,
                                         "expiry_date": pr.items[0].expiry_date}]})
        ret.insert()
        ret.submit()
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "sc_batch_status"), bs.AVAILABLE)

    # ---------------- XS-09: nhận lần 2 cùng lô NCC + hạn dùng → dùng lại lô hệ thống ----------------
    def test_xs09_second_receipt_reuses_batch(self):
        sbn, exp = "XS09-" + frappe.generate_hash(length=6), add_days(today(), 900)
        pr1, _s = self._pr(10, sbn, exp)
        pr2, _s = self._pr(7, sbn, exp)
        self.assertEqual(pr1.items[0].batch_no, pr2.items[0].batch_no)
        pr3, _s = self._pr(3, sbn, add_days(exp, 31))  # khác hạn dùng → lô mới
        self.assertNotEqual(pr3.items[0].batch_no, pr1.items[0].batch_no)
        # lô đang bị khóa (thu hồi) không được dùng lại
        frappe.db.set_value("SC Batch", pr1.items[0].batch_no, "sc_batch_status", bs.RECALLED)
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import _reusable_batch
        self.assertIsNone(_reusable_batch(pr1.items[0].item, sbn, exp, pr1.supplier))

    # ---------------- XS-10: giấy báo nợ nhiều dòng kho cùng lô làm tròn một lần ----------------
    def test_xs10_debit_note_merges_rows_rounds_once(self):
        it = _item()
        self._sup()
        b = "HDNDXS-B10"
        _raw("SC Batch", b, item=it.name, sc_batch_status=bs.AVAILABLE)
        _raw("SC Purchase Receipt", "HDNDXS-PR10", supplier=SUP, posting_date="2001-03-01", docstatus=1, is_return=0)
        _raw_child("SC Purchase Receipt Item", "HDNDXS-PRI10", "HDNDXS-PR10", "SC Purchase Receipt", "items", item=it.name,
                   qty=1900, uom=it.uom, rate=14600, batch_no=b, conversion_factor=1)
        _raw("SC Purchase Invoice", "HDNDXS-PI10", supplier=SUP, purchase_receipt="HDNDXS-PR10", invoice_date="2001-03-02",
             vat_rate=5, docstatus=1, is_debit_note=0, is_credit_note=0)
        _raw_child("SC PI Item", "HDNDXS-PII10", "HDNDXS-PI10", "SC Purchase Invoice", "items", item=it.name, qty=1900,
                   uom=it.uom, rate=13904.76, batch_no=b, pr_item_ref="HDNDXS-PRI10")
        _raw("SC Purchase Receipt", "HDNDXS-RET10", supplier=SUP, posting_date="2001-03-05", docstatus=1, is_return=1,
             return_against="HDNDXS-PR10")
        for i, q in enumerate((705, 559, 60), 1):  # thu hồi từ 3 kho
            _raw_child("SC Purchase Receipt Item", f"HDNDXS-RETI10-{i}", "HDNDXS-RET10", "SC Purchase Receipt", "items", idx=i,
                       item=it.name, qty=q, uom=it.uom, rate=14600, batch_no=b, conversion_factor=1)
        ret = frappe.get_doc("SC Purchase Receipt", "HDNDXS-RET10")
        ret.flags.auto_debit = True
        dn = frappe.get_doc("SC Purchase Invoice", ret.make_debit_note())
        self.assertEqual([(r.batch_no, flt(r.qty)) for r in dn.items], [(b, 1324)])
        self.assertEqual(flt(dn.subtotal), 18_409_902)
        self.assertEqual(flt(dn.vat_amount), 920_495)
        self.assertEqual(flt(dn.grand_total), 19_330_397)

    # ---------------- XS-11: báo cáo sử dụng theo khoa tính tiêu hao HIS ----------------
    def test_xs11_usage_includes_his_consumption(self):
        from supplycore.utils.stock_reports import usage_rows
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "department": ["is", "set"], "is_group": 0}, ["name", "department"], as_dict=True)
        it = _item()
        if not wh:
            self.skipTest("Thiếu kho khoa")
        for n, q, v in (("HDNDXS-SLE11a", -1200, -1_800_000), ("HDNDXS-SLE11b", 200, 300_000)):  # trừ kho rồi HIS hủy 200 (khác kỳ)
            _raw("SC Stock Ledger Entry", n, posting_date="2001-04-10", voucher_type="SC Consumption Record", voucher_no="HDNDXS-CR",
                 item=it.name, warehouse=wh.name, qty_change=q, stock_value_difference=v, is_cancelled=0)
        rows = [r for r in usage_rows("2001-04-01", "2001-04-30", wh.department, scoped=False) if r.item == it.name]
        self.assertEqual(flt(rows[0].consumed_qty), 1000)
        self.assertEqual(flt(rows[0].consumed_value), 1_500_000)
        self.assertEqual(flt(rows[0].received_qty), 0)

    # ---------------- XS-12: thực hiện hợp đồng theo đồng ----------------
    def test_xs12_contract_value_execution_rounded(self):
        from supplycore.utils import supplier_recon as sr
        fake = [frappe._dict(framework_contract="FC", total_value=4_799_798_450, received=316_387_500.0, advance_open=0,
                             invoiced=317_887_554.6, paid=298_557_156.59)]
        real = frappe.db.sql
        with patch.object(frappe.db, "sql", side_effect=lambda q, *a, **k: fake if "FROM `tabFramework Contract` fc" in q
                          else real(q, *a, **k)):
            r = sr.contract_value_execution()[0]
        self.assertEqual((r.invoiced, r.paid, r.unpaid), (317_887_555, 298_557_157, 19_330_398))

    # ---------------- XS-06 / XS-07 / XS-05: kho mua hàng của đợt dự trù ----------------
    def test_xs07_main_stock_by_selected_warehouse(self):
        from supplycore.m2_planning.reorder import purchase_warehouses
        from supplycore.utils import dept_forecast as df
        whs = [w for w in purchase_warehouses() if not frappe.db.get_value("SC Warehouse", w, "department")][:2]
        if len(whs) < 2:
            self.skipTest("Cần 2 kho mua hàng")
        it = frappe.db.get_value("SC Item", {"disabled": 0, "has_batch_no": 0, "is_stock_item": 1}, "name")
        if not it:
            self.skipTest("Cần vật tư không quản lý lô")
        base = df._main_stock([it], whs[0]).get(it, 0), df._main_stock([it], whs[1]).get(it, 0)
        _raw("SC Stock Ledger Entry", "HDNDXS-SLE07a", posting_date="2001-04-10", voucher_type="SC Stock Entry", voucher_no="X",
             item=it, warehouse=whs[0], qty_change=100, is_cancelled=0)
        _raw("SC Stock Ledger Entry", "HDNDXS-SLE07b", posting_date="2001-04-10", voucher_type="SC Stock Entry", voucher_no="X",
             item=it, warehouse=whs[1], qty_change=40, is_cancelled=0)
        self.assertEqual(df._main_stock([it], whs[0]).get(it, 0) - base[0], 100)
        self.assertEqual(df._main_stock([it], whs[1]).get(it, 0) - base[1], 40)

    def test_xs06_no_auto_first_warehouse(self):
        from supplycore.utils import dept_forecast as df
        cons = frappe._dict(name="SC-THDT-X", warehouse=None, docstatus=1, procurement_plan=None)
        with patch.object(df.settings, "get", return_value=None):
            with self.assertRaises(frappe.ValidationError) as cm:
                df._purchase_warehouse(cons)
        self.assertIn("Kho mua hàng", str(cm.exception))
        self.assertNotIn("cands", inspect.getsource(df.make_procurement_plan))
        self.assertIn("type: 'link', linkTo: 'SC Warehouse'", _src("actions.js").split("'SC Forecast Consolidation'")[1].split("'SC Tender Package'")[0])
        self.assertTrue(frappe.get_meta("SC Forecast Consolidation").has_field("warehouse"))

    def test_xs05_purchaser_cannot_create_plan_he_cannot_open(self):
        from supplycore.utils import dept_forecast as df
        self.assertFalse(any(p.role == "SupplyCore Purchaser" for p in frappe.get_meta("Procurement Plan").permissions))
        u = _user("_hdndxs.purchaser@sc.local", ["SupplyCore Purchaser"])
        frappe.set_user(u)
        cons = frappe._dict(name="SC-THDT-X", warehouse=None, docstatus=1, procurement_plan=None)
        with self.assertRaises(frappe.PermissionError):
            df.make_procurement_plan(cons)
        frappe.set_user("Administrator")
        act = _src("actions.js").split("'SC Forecast Consolidation'")[1].split("'SC Tender Package'")[0]
        self.assertNotIn("SupplyCore Purchaser", act.split("make_procurement_plan")[1])

    # ---------------- XS-07 / XS-09 (UI): NCC xác nhận một phần theo dòng ----------------
    def test_xs07_partial_ack_by_line(self):
        po = frappe.get_doc({"doctype": "SC Purchase Order", "supplier": SUP, "transaction_date": nowdate(),
                             "schedule_date": add_days(nowdate(), 20),
                             "items": [{"item": "A", "qty": 36000, "schedule_date": add_days(nowdate(), 20)},
                                       {"item": "B", "qty": 100}]})
        for i, r in enumerate(po.items, 1):
            r.idx, r.name = i, f"POI-{i}"
        got = {}
        with patch("supplycore.utils.po_dispatch.record_ack", side_effect=lambda doc, lines, source, note: got.update(lines) or "ok"):
            po.record_supplier_ack(source="Điện thoại", note="NCC hẹn", promised_date="2027-01-18", q_1=35000, q_2="")
        self.assertEqual(flt(got["POI-1"]["confirmed_qty"]), 35000)
        self.assertEqual(got["POI-1"]["promised_date"], "2027-01-18")
        self.assertEqual(flt(got["POI-2"]["confirmed_qty"]), 100)  # trống = đủ theo đơn
        act = _src("actions.js").split("'SC Purchase Order': [")[1].split("\n  ],")[0]
        self.assertIn("Ghi nhận NCC xác nhận theo dòng", act)
        self.assertIn("key: `q_${r.idx}`", act)

    # ---------------- XS-08: vai Tích hợp nhập tệp tiêu hao HIS ----------------
    def test_xs08_integration_role_can_import_file(self):
        from supplycore.utils import his_consumption as hc
        u = _user("_hdndxs.integration@sc.local", ["SupplyCore Integration"])
        frappe.set_user(u)
        # qua được kiểm quyền (lỗi tiếp theo là nguồn không tồn tại, không phải 403)
        with self.assertRaises(frappe.DoesNotExistError):
            hc.import_file("/private/files/_none_.csv", "HDNDXS-NO-SOURCE")
        frappe.set_user("Administrator")
        u2 = _user("_hdndxs.nobody@sc.local", ["SupplyCore Purchaser"])
        frappe.set_user(u2)
        with self.assertRaises(frappe.PermissionError):
            hc.import_file("/private/files/_none_.csv", "HDNDXS-NO-SOURCE")

    # ---------------- XS-29: câu báo thiếu ánh xạ nêu rõ TK và chỗ cấu hình ----------------
    def test_xs29_missing_mapping_message(self):
        from supplycore.utils import journal_export as je
        acc = frappe.db.get_value("SC GL Account", {"account_code": "811"}, "name") or "811"
        ents = [(frappe._dict(account=acc, debit=90000, credit=0), False), (frappe._dict(account="152X", debit=0, credit=90000), False)]
        doc = frappe._dict(export_type="Tạm", regime="TT 24/2024", from_date="2026-12-01", to_date="2026-12-31", name="JE-X")
        with patch.object(je, "_entries", return_value=ents), patch.object(je, "previous_official", return_value=[]), \
                patch.object(je, "check_mapping", return_value=([acc], [])):
            res = je.precheck(doc)
        msg = "\n".join(res["messages"])
        self.assertIn(f"TK {acc}", msg)
        self.assertIn("1 bút toán", msg)
        self.assertIn("/supplycore/account-mapping", msg)
        self.assertFalse(res["ok"])

    # ---------------- XS-04 (đã sửa bởi HDND-A-01): nhập KQLCNT 2 sheet trên giao diện ----------------
    def test_xs04_award_decision_voucher_import(self):
        self.assertIn("'SC Award Decision'", _src("api.js").split("VOUCHER_IO_DOCTYPES")[1].split("]")[0])
        from supplycore.api import voucher_io
        self.assertIn("SC Award Decision", voucher_io.list_voucher_doctypes())
