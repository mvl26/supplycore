"""Retest lượt 9 nhóm G1: R9-G1-01..03 + ghi chú nhỏ. Dữ liệu tự tạo, rollback ở tearDown."""

import secrets

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.api import approval as api
from supplycore.utils import approval as eng

SK = "test.storekeeper@sc.local"
MGR = "test.manager@sc.local"


def _ins(doctype, **kw):
    d = frappe.get_doc({"doctype": doctype, **kw})
    d.name = kw.get("name") or f"R9G1-{secrets.token_hex(5)}"
    d.db_insert()
    return d


class TestR9G1MRWithdraw(FrappeTestCase):
    """R9-G1-01: thủ kho (không có quyền Cancel Yêu cầu vật tư) rút lại / sửa để trình lại MR của mình."""

    def setUp(self):
        frappe.set_user("Administrator")
        if not frappe.db.exists("User", SK) or frappe.has_permission("SC Material Request", "cancel", user=SK):
            self.skipTest("Cần user thủ kho thử không có quyền Cancel SC Material Request")
        from supplycore.tests.test_ux_v20 import _mr_item
        it = _mr_item()
        if not it:
            self.skipTest("Không có vật tư có NCC")
        self.item = it[0]

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _submitted_mr(self):
        frappe.set_user(SK)
        mr = frappe.get_doc({"doctype": "SC Material Request", "request_type": "Purchase", "transaction_date": today(),
                             "schedule_date": add_days(today(), 5),
                             "items": [{"item": self.item, "qty": 10, "estimated_unit_cost": 1000}]}).insert()
        api.submit_for_approval("SC Material Request", mr.name)
        mr.reload()
        if mr.docstatus != 1 or mr.approval_status != "Chờ duyệt":
            self.skipTest("Không có quy tắc duyệt khớp cho yêu cầu vật tư thử")
        return mr

    def test_withdraw_pending(self):
        mr = self._submitted_mr()
        out = api.withdraw("SC Material Request", mr.name)  # thủ kho gọi
        new = out["amended_to"]
        self.assertEqual(frappe.db.get_value("SC Material Request", mr.name, "docstatus"), 2)
        d = frappe.get_doc("SC Material Request", new)
        self.assertEqual((d.docstatus, d.amended_from, d.approval_status), (0, mr.name, "Nháp"))
        self.assertEqual(d.owner, SK)

    def test_resubmit_after_reject(self):
        mr = self._submitted_mr()
        frappe.set_user("Administrator")
        mr.reload()
        mr.flags.in_approval = True
        eng.reject(mr, "R9G1 từ chối thử")
        mr.reload()
        self.assertEqual(mr.approval_status, "Từ chối")
        frappe.set_user(SK)
        new = api.withdraw("SC Material Request", mr.name)["amended_to"]
        self.assertEqual(frappe.db.get_value("SC Material Request", new, ["docstatus", "amended_from"]), (0, mr.name))

    def test_other_user_cannot_withdraw(self):
        mr = self._submitted_mr()
        frappe.set_user(MGR)
        with self.assertRaises(frappe.PermissionError):
            api.withdraw("SC Material Request", mr.name)


class TestR9G1PatientDispensing(FrappeTestCase):
    """R9-G1-02 / 03: người bệnh + BHYT từ yêu cầu / lượt khám; lô từ mọi phiếu xuất của yêu cầu."""

    def setUp(self):
        frappe.set_user("Administrator")
        self.uom = frappe.db.get_value("SC UOM", {}, "name")
        self.wh = _ins("SC Warehouse", name=f"R9G1-WH-{secrets.token_hex(4)}", warehouse_name="R9G1 kho",
                       warehouse_type="Main", sc_warehouse_role="Bình thường", sc_is_usable=1).name
        self.dept = frappe.get_all("SC Department", pluck="name", limit=1)[0]
        self.item = _ins("SC Item", name=f"R9G1-IT-{secrets.token_hex(4)}", item_name="R9G1 bơm tiêm", uom=self.uom,
                         has_batch_no=1, is_stock_item=1, disabled=0).name
        self.enc = f"R9G1-ENC-{secrets.token_hex(4)}"

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _lot(self, qty, days):
        b = _ins("SC Batch", item=self.item, expiry_date=add_days(today(), days), qc_status="Accepted", disabled=0,
                 blocked=0).name
        _ins("SC Stock Ledger Entry", item=self.item, warehouse=self.wh, batch=b, qty_change=qty, is_cancelled=0,
             posting_date=today(), valuation_rate=1000)
        return b

    def _patient(self, rate=95):
        return _ins("SC Patient", name=f"R9G1-BN-{secrets.token_hex(4)}", patient_id=secrets.token_hex(4),
                    patient_name="R9G1 BN", bhyt_card_no="DN4010000000001", bhyt_type="DN", bhyt_payment_rate=rate).name

    def _dr(self, qty, patient=None):
        dr = _ins("SC Dispensing Request", department=self.dept, from_warehouse=self.wh, purpose="Patient-Specific",
                  encounter_id=self.enc, patient=patient, request_date=today(), docstatus=1, status="Issued")
        _ins("SC DR Item", parent=dr.name, parenttype="SC Dispensing Request", parentfield="items", idx=1,
             item=self.item, uom=self.uom, requested_qty=qty, approved_qty=qty, docstatus=1)
        return dr.name

    def _se(self, dr, qty, batch):
        se = _ins("SC Stock Entry", entry_type="Material Issue", purpose=f"Dispensing Request {dr}",
                  from_warehouse=self.wh, posting_date=today(), docstatus=1)
        _ins("SC Stock Entry Item", parent=se.name, parenttype="SC Stock Entry", parentfield="items", idx=1,
             item=self.item, qty=qty, stock_qty=qty, batch=batch, uom=self.uom, docstatus=1)
        frappe.db.set_value("SC Dispensing Request", dr, "stock_entry", se.name)
        return se.name

    def test_pd_lots_from_all_stock_entries(self):
        l1, l2 = self._lot(50, 100), self._lot(50, 200)
        dr = self._dr(20)
        self._se(dr, 12, l1)   # lần 1
        self._se(dr, 8, l2)    # lần 2 (phiếu gần nhất)
        pd = frappe.get_doc("SC Patient Dispensing",
                            frappe.get_doc("SC Dispensing Request", dr).make_patient_dispensing())
        got = sorted((r.batch, flt(r.qty)) for r in pd.items)
        self.assertEqual(got, sorted([(l1, 12.0), (l2, 8.0)]))

    def test_bhyt_from_dr_patient(self):
        l1 = self._lot(50, 100)
        dr = self._dr(5, patient=self._patient(95))
        self._se(dr, 5, l1)
        pd = frappe.get_doc("SC Patient Dispensing",
                            frappe.get_doc("SC Dispensing Request", dr).make_patient_dispensing())
        self.assertFalse(pd.patient)  # F31-BR01: có mã lượt khám thì không lưu người bệnh trên phiếu
        self.assertEqual(flt(pd.bhyt_payment_rate), 95)

    def test_patient_filled_from_encounter(self):
        p = self._patient(80)
        _ins("SC Dispensing Request", department=self.dept, from_warehouse=self.wh, purpose="Patient-Specific",
             encounter_id=self.enc, patient=p, request_date=today(), docstatus=1, status="Issued")
        from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import patient_for_encounter
        self.assertEqual(patient_for_encounter(self.enc), p)
        dr = frappe.get_doc({"doctype": "SC Dispensing Request", "department": self.dept, "from_warehouse": self.wh,
                             "purpose": "Patient-Specific", "encounter_id": self.enc, "request_date": today(),
                             "items": [{"item": self.item, "uom": self.uom, "requested_qty": 1}]})
        dr.flags.ignore_permissions = True
        dr.run_method("validate")
        self.assertEqual(dr.patient, p)

    def test_no_patient_message_not_claim_no_card(self):
        l1 = self._lot(50, 100)
        dr = self._dr(5)
        self._se(dr, 5, l1)
        frappe.message_log = []
        pd = frappe.get_doc("SC Patient Dispensing",
                            frappe.get_doc("SC Dispensing Request", dr).make_patient_dispensing())
        msgs = " ".join(str(m) for m in frappe.message_log)
        self.assertIn("Chưa chọn bệnh nhân", msgs)
        self.assertNotIn("không có thẻ BHYT", msgs)
        self.assertEqual(flt(pd.bhyt_payment_rate), 0)


class TestR9G1Minor(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_rate_message_no_html_gt(self):
        import inspect
        from supplycore.supplycore.doctype.sc_purchase_order.sc_purchase_order import SCPurchaseOrder
        src = inspect.getsource(SCPurchaseOrder._validate_rates_before_submit)
        self.assertNotIn("phải > 0", src)
        self.assertIn("lớn hơn 0", src)

    def test_po_confirm_qty_vn_format(self):
        from supplycore.utils.printing import fmt_qty
        self.assertEqual(fmt_qty(2900), "2.900")
        html = open(frappe.get_app_path("supplycore", "www", "po_confirm.html")).read()
        self.assertIn("l.qty_txt", html)
        self.assertNotIn('"%g"|format(l.qty)', html)

    def test_pp_warehouse_filter_and_autofetch(self):
        from supplycore.api.frontend import form_schema
        s = form_schema("Procurement Plan")
        wh = next(f for sec in s["sections"] for f in sec["fields"] if f["name"] == "warehouse")
        self.assertEqual(wh["filters"]["sc_warehouse_role"], "Bình thường")
        self.assertEqual(wh["filters"]["sc_is_ward_cabinet"], 0)
        names = frappe.get_list("SC Warehouse", filters=[["SC Warehouse", k, *(v if isinstance(v, list) else ["=", v])]
                                                         for k, v in wh["filters"].items()], pluck="name")
        from supplycore.m2_planning.reorder import purchase_warehouse_issue
        self.assertFalse([n for n in names if purchase_warehouse_issue(n)])
        self.assertEqual(s["items"]["autoFetch"]["api"], "supplycore.api.frontend.pp_item_autofetch")

    def test_pp_manual_row_fills_stock_and_on_order(self):
        uom = frappe.db.get_value("SC UOM", {}, "name")
        wh = _ins("SC Warehouse", name=f"R9G1-WH-{secrets.token_hex(4)}", warehouse_name="R9G1 kho KH",
                  warehouse_type="Main", sc_warehouse_role="Bình thường", sc_is_usable=1).name
        item = _ins("SC Item", name=f"R9G1-PP-{secrets.token_hex(4)}", item_name="R9G1 KH", uom=uom,
                    is_stock_item=1, disabled=0).name
        _ins("SC Stock Ledger Entry", item=item, warehouse=wh, qty_change=2800, is_cancelled=0, posting_date=today())
        from supplycore.api.frontend import pp_item_autofetch
        self.assertEqual(flt(pp_item_autofetch(item, wh)["current_stock"]), 2800)
        pp = frappe.new_doc("Procurement Plan")
        pp.warehouse = wh
        pp.append("items", {"item_code": item, "planned_qty": 5})
        pp._fill_manual_rows()
        self.assertEqual(flt(pp.items[0].current_stock), 2800)
