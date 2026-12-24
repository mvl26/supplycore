"""F21 — Biên bản kiểm nhập theo hội đồng. bench --site <site> run-tests --module supplycore.tests.test_f21_inspection_record"""

import frappe

from supplycore.tests._pr_source import last_pr_source
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.utils import inspection_record as ir
from supplycore.utils import batch_status as bs
from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE

TK, MS, DD, GD = "thukho.trungtam@bv.local", "nv.muasam@bv.local", "dieuduong.truong@bv.local", "test.executive@sc.local"
DT = "SC Receiving Inspection Record"


class TestF21InspectionRecord(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        # F37-BR01: hóa chất cần SDS mới nhập kho được — gán SDS tạm cho fixture (rollback ở tearDown)
        frappe.db.sql("UPDATE `tabSC Item` SET sc_sds_file = IFNULL(sc_sds_file, '/private/files/_t_sds.pdf'), sc_sds_version_date = CURDATE() WHERE sc_is_chemical = 1")
        for k, v in {"receiving_mode": "Nhập kho Chờ kiểm nhập", "enforce_receipt_docs": 0, "require_supplier_docs": 0,
                     "council_inspection": 1, "min_inspection_members": 3}.items():
            frappe.db.set_single_value("SupplyCore Settings", k, v)
        frappe.cache.delete_value("supplycore:settings")
        self.store = frappe.db.get_value("SC Warehouse", {"disabled": 0, "sc_warehouse_role": "Bình thường", "warehouse_type": "Sub", "is_group": 0})
        # Cô lập khỏi hội đồng demo / người thử tạo trên site (rollback ở tearDown)
        frappe.db.sql("update `tabSC Council` set status = 'Hết hiệu lực', valid_to = DATE_SUB(CURDATE(), INTERVAL 1 DAY) where docstatus = 1 and status = 'Hiệu lực'")
        c = frappe.get_doc({"doctype": "SC Council", "council_type": "Kiểm nhập", "council_name": "HĐ kiểm nhập test",
                            "decision_no": "02/QĐ-BV", "decision_date": today(), "valid_from": add_days(today(), -30),
                            "decision_file": "/files/qd.pdf",
                            "members": [{"user": MS, "position": "Trưởng khoa Dược", "council_role": "Chủ tịch"},
                                        {"user": TK, "position": "Thủ kho", "council_role": "Thư ký"},
                                        {"user": DD, "position": "Điều dưỡng trưởng", "council_role": "Ủy viên"},
                                        {"user": GD, "position": "Kế toán", "council_role": "Ủy viên"}]}).insert()
        c.submit()
        self.council = c.name

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _pr(self, qty=100, expiry_days=700):
        src = last_pr_source()
        pr = frappe.copy_doc(src)
        pr.posting_date, pr.to_warehouse, pr.qc_required, pr.docstatus = today(), self.store, 1, 0
        pr.items = pr.items[:1]
        r = pr.items[0]
        r.qty, r.batch_no, r.target_bin, r.warehouse = qty, None, None, self.store
        r.supplier_batch_no = "LF21-" + frappe.generate_hash(length=5)
        r.expiry_date = add_days(today(), expiry_days)
        pr.receipt_docs = []
        pr.insert()
        pr.submit()
        pr.reload()
        return pr

    def _record(self, pr, **row):
        name = ir.make_from_receipts([pr.name])
        doc = frappe.get_doc(DT, name)
        doc.members = [m for m in doc.members if m.member in (MS, TK, DD)]
        for i in doc.items:
            i.update({"result": "Đạt", **row})
        doc.save()
        return doc

    def _confirm(self, doc, users):
        for u in users:
            frappe.set_user(u)
            ir.confirm(doc.name)
        frappe.set_user("Administrator")
        return frappe.get_doc(DT, doc.name)

    def test_generate_rows_and_council(self):
        pr = self._pr()
        doc = self._record(pr)
        self.assertEqual(doc.council, self.council)
        self.assertEqual(len(doc.items), 1)
        i = doc.items[0]
        self.assertEqual(i.warehouse, bs.temp_warehouse(self.store, bs.PENDING))
        self.assertEqual(i.qty_received, pr.items[0].stock_qty or pr.items[0].qty)
        self.assertEqual(i.check_expiry_min, 1)

    def test_ac01_quorum_required(self):
        pr = self._pr()
        doc = self._record(pr)
        ir.send_for_confirmation(doc.name)
        frappe.set_user(TK)
        ir.confirm(doc.name)
        frappe.set_user(MS)
        with self.assertRaises(frappe.ValidationError):
            ir.confirm(doc.name)
        frappe.set_user("Administrator")

    def test_ac02_partial_accept(self):
        pr = self._pr(100)
        batch, item = pr.items[0].batch_no, pr.items[0].item
        doc = self._record(pr, qty_accepted=90, qty_rejected=10, reject_reason="Hư hỏng")
        self.assertEqual(doc.conclusion, "Đạt một phần")
        ir.send_for_confirmation(doc.name)
        doc = self._confirm(doc, [TK, DD, MS])
        self.assertEqual((doc.docstatus, doc.status), (1, ir.SIGNED))
        self.assertEqual(SLE.get_qty(item, self.store, batch), 90)
        self.assertEqual(SLE.get_qty(item, bs.temp_warehouse(self.store, bs.QUARANTINE), batch), 10)
        ret = frappe.get_doc("SC Purchase Receipt", doc.return_receipt)
        self.assertEqual((ret.is_return, ret.docstatus, ret.items[0].qty), (1, 0, 10))
        self.assertEqual(frappe.db.get_value("SC Purchase Receipt", pr.name, "inspection_record"), doc.name)
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "inspection_rejected", "reference_name": doc.name}))
        # BR03: hủy → đảo chuyển kho, xóa nháp trả NCC
        doc.cancel()
        self.assertEqual(SLE.get_qty(item, bs.temp_warehouse(self.store, bs.PENDING), batch), 100)
        self.assertFalse(frappe.db.exists("SC Purchase Receipt", ret.name))

    def test_ac03_short_expiry_needs_conditional_approval(self):
        pr = self._pr(10, expiry_days=60)
        with self.assertRaises(frappe.ValidationError):
            self._record(pr)
        doc = frappe.get_doc(DT, frappe.get_all(DT, filters={"supplier": pr.supplier, "docstatus": 0}, order_by="creation desc",
                                                 pluck="name", limit=1)[0]) if frappe.get_all(DT, filters={"docstatus": 0, "supplier": pr.supplier}) else None
        name = ir.active_record_for(pr.name) or ir.make_from_receipts([pr.name])
        doc = frappe.get_doc(DT, name)
        self.assertEqual(doc.items[0].check_expiry_min, 0)
        doc.members = [m for m in doc.members if m.member in (MS, TK, DD)]
        doc.items[0].result = "Đạt có điều kiện"
        doc.items[0].conditional_reason = "Khoa Cấp cứu cần dùng ngay"
        doc.save()
        ir.send_for_confirmation(doc.name)
        frappe.set_user(TK); ir.confirm(doc.name)
        frappe.set_user(DD); ir.confirm(doc.name)
        frappe.set_user(MS)
        with self.assertRaises(frappe.ValidationError):
            ir.confirm(doc.name)
        frappe.set_user("Administrator")
        doc.reload()
        ir.approve_conditional(doc.name, doc.items[0].name)
        frappe.set_user(MS)
        ir.confirm(doc.name)
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value(DT, doc.name, "docstatus"), 1)
        self.assertEqual(frappe.db.get_value("SC Batch", pr.items[0].batch_no, "qc_status"), "Conditional")

    def test_e3_qty_must_balance(self):
        pr = self._pr(100)
        with self.assertRaises(frappe.ValidationError):
            self._record(pr, qty_accepted=80, qty_rejected=10, reject_reason="Hư hỏng")

    def test_br04_one_record_per_receipt(self):
        pr = self._pr()
        self._record(pr)
        with self.assertRaises(frappe.ValidationError):
            ir.make_from_receipts([pr.name])

    def test_br02_missing_result(self):
        pr = self._pr()
        doc = self._record(pr)
        doc.items[0].result = ""
        doc.save()
        with self.assertRaises(frappe.ValidationError):
            ir.send_for_confirmation(doc.name)

    def test_ac04_print_has_members_and_dissent(self):
        pr = self._pr()
        doc = self._record(pr)
        ir.send_for_confirmation(doc.name)
        frappe.set_user(DD)
        ir.confirm(doc.name, opinion="Đề nghị kiểm tra lại nhiệt độ vận chuyển", dissent=1)
        frappe.set_user("Administrator")
        html = frappe.get_print(DT, doc.name, print_format="PF-06 Biên bản kiểm nhập")
        self.assertIn("Đề nghị kiểm tra lại nhiệt độ vận chuyển", html)
        self.assertIn("Ý kiến bảo lưu", html)
        self.assertIn("Trưởng khoa Dược", html)
        self.assertIn("Thư ký", html)
