"""F24 — Hủy vật tư, hóa chất. bench --site <site> run-tests --module supplycore.tests.test_f24_disposal"""

import frappe

from supplycore.tests._pr_source import last_pr_source
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.utils import disposal as dp
from supplycore.utils import batch_status as bs
from supplycore.utils import approval
from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE

MS, TK, DD = "nv.muasam@bv.local", "thukho.trungtam@bv.local", "dieuduong.truong@bv.local"
DT = "SC Disposal Request"


def _user_with(role, exclude=()):
    for u in frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent"):
        if u not in ("Administrator", "Guest") and u not in exclude and frappe.db.get_value("User", u, "enabled") \
                and "SupplyCore Executive" not in frappe.get_roles(u) if role != "SupplyCore Executive" else True:
            return u


class TestF24Disposal(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        # F37-BR01: hóa chất cần SDS mới nhập kho được — gán SDS tạm cho fixture (rollback ở tearDown)
        frappe.db.sql("UPDATE `tabSC Item` SET sc_sds_file = IFNULL(sc_sds_file, '/private/files/_t_sds.pdf'), sc_sds_version_date = CURDATE() WHERE sc_is_chemical = 1")
        for k, v in {"receiving_mode": "Nhập kho Chờ kiểm nhập", "enforce_receipt_docs": 0, "require_supplier_docs": 0}.items():
            frappe.db.set_single_value("SupplyCore Settings", k, v)
        frappe.cache.delete_value("supplycore:settings")
        self.store = frappe.db.get_value("SC Warehouse", {"sc_warehouse_role": "Bình thường", "warehouse_type": "Sub", "is_group": 0, "disabled": 0})  # data-independent: skip disabled tester warehouses
        self.src = last_pr_source()
        self.item = self.src.items[0].item
        frappe.db.set_value("SC Item", self.item, {"item_type": "Vật tư khác", "is_hazardous": 0})
        frappe.clear_document_cache("SC Item", self.item)
        c = frappe.get_doc({"doctype": "SC Council", "council_type": "Hủy", "council_name": "HĐ hủy test", "decision_no": "03/QĐ",
                            "decision_date": today(), "valid_from": add_days(today(), -10), "decision_file": "/files/qd.pdf",
                            "members": [{"user": MS, "position": "Phó GĐ", "council_role": "Chủ tịch"},
                                        {"user": TK, "position": "Thủ kho", "council_role": "Thư ký"},
                                        {"user": DD, "position": "Điều dưỡng", "council_role": "Ủy viên"}]}).insert()
        c.submit()
        self.council = c.name

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        frappe.clear_document_cache("SC Item", self.item)

    def _lot(self, qty=20, rate=750000):
        pr = frappe.copy_doc(self.src)
        pr.posting_date, pr.to_warehouse, pr.qc_required, pr.docstatus = today(), self.store, 0, 0
        pr.items = pr.items[:1]
        r = pr.items[0]
        r.qty, r.rate, r.batch_no, r.target_bin, r.warehouse = qty, rate, None, None, self.store
        r.uom = frappe.db.get_value("SC Item", self.item, "uom")
        r.conversion_factor = 1
        r.supplier_batch_no = "LF24-" + frappe.generate_hash(length=5)
        r.expiry_date = add_days(today(), 400)
        pr.receipt_docs = []
        pr.insert()
        pr.submit()
        pr.reload()
        batch = pr.items[0].batch_no
        frappe.db.set_value("SC Batch", batch, "expiry_date", add_days(today(), -3))
        return batch

    def _request(self, batch):
        row = next(r for r in dp.suggestions(self.store) if r.batch_no == batch)
        return frappe.get_doc(DT, dp.make_request([row]))

    def _complete(self, doc):
        doc.reload()
        doc.update({"council": self.council, "disposal_date": today(), "disposal_location": "Lò đốt BV",
                    "council_minutes": "/private/files/bbh.pdf", "waste_manifest_no": "CTNH-001",
                    "disposal_vendor": self.src.supplier})
        doc.save()
        return doc

    def test_ac01_expired_lot_suggested_and_moved(self):
        batch = self._lot()
        rows = [r for r in dp.suggestions(self.store) if r.batch_no == batch]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].reason, "Hết hạn")
        doc = self._request(batch)
        target = bs.temp_warehouse(self.store, bs.TO_DESTROY)
        self.assertEqual(doc.warehouse, target)
        self.assertEqual(SLE.get_qty(self.item, target, batch), 20)
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "sc_batch_status"), bs.TO_DESTROY)
        self.assertAlmostEqual(doc.total_amount, 20 * 750000)
        self.assertTrue(dp.suggestions(self.store) and next(r for r in dp.suggestions(self.store) if r.batch_no == batch).in_request)

    def test_ac02_ac03_two_level_approval_then_disposed(self):
        batch = self._lot()
        doc = self._request(batch)
        approval.start(doc)
        doc.reload()
        self.assertEqual(doc.status, "Chờ thẩm định")
        mgr = _user_with("SupplyCore Manager")
        frappe.set_user(mgr)
        approval.approve(frappe.get_doc(DT, doc.name))
        frappe.set_user("Administrator")
        doc.reload()
        self.assertEqual((doc.approval_status, doc.status), (approval.PENDING, "Chờ phê duyệt"))  # 15 tr → GĐ
        frappe.set_user("test.executive@sc.local")
        approval.approve(frappe.get_doc(DT, doc.name))
        frappe.set_user("Administrator")
        doc.reload()
        self.assertEqual(doc.status, "Đã duyệt")
        self.assertEqual(doc.docstatus, 0)  # còn bước hội đồng hủy
        doc = self._complete(doc)
        doc.submit()
        target = doc.warehouse
        self.assertEqual(SLE.get_qty(self.item, target, batch), 0)
        self.assertTrue(frappe.db.exists("SC Stock Ledger Entry", {"voucher_no": doc.stock_entry, "batch": batch}))
        gl = frappe.get_all("SC GL Entry", filters={"voucher_type": DT, "voucher_no": doc.name, "is_cancelled": 0},
                            fields=["account", "debit", "credit"])
        self.assertEqual({(g.account, flt(g.debit), flt(g.credit)) for g in gl},
                         {("811", 15000000.0, 0.0), ("152", 0.0, 15000000.0)})  # UX-V31-Q2: hàng hủy Nợ 811
        self.assertEqual(frappe.db.get_value("SC Batch", batch, "sc_batch_status"), bs.DESTROYED)
        self.assertEqual(frappe.db.get_value(DT, doc.name, "status"), "Đã hủy")
        doc.cancel()  # đảo xuất kho + bút toán
        self.assertEqual(SLE.get_qty(self.item, target, batch), 20)
        self.assertFalse(frappe.get_all("SC GL Entry", filters={"voucher_no": doc.name, "is_cancelled": 0}))

    def test_small_amount_single_step(self):
        batch = self._lot(qty=2, rate=100000)
        doc = self._request(batch)
        approval.start(doc)
        frappe.set_user(_user_with("SupplyCore Manager"))
        approval.approve(frappe.get_doc(DT, doc.name))
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value(DT, doc.name, "status"), "Đã duyệt")

    def test_missing_execution_info_blocks(self):
        batch = self._lot(qty=2, rate=1000)
        doc = self._request(batch)
        with self.assertRaises(frappe.ValidationError):
            doc.submit()

    def test_ac04_chemical_needs_safety_confirmation(self):
        frappe.db.set_value("SC Item", self.item, "item_type", "Hóa chất khử khuẩn")
        frappe.clear_document_cache("SC Item", self.item)
        batch = self._lot(qty=2, rate=1000)
        doc = self._complete(self._request(batch))
        self.assertTrue(doc.has_chemical)
        with self.assertRaises(frappe.ValidationError):
            doc.submit()
        dp.confirm_chemical_safety(doc)
        doc.reload()
        doc.submit()
        self.assertEqual(doc.docstatus, 1)

    def test_e3_hazardous_onsite_needs_permit(self):
        frappe.db.set_value("SC Item", self.item, {"item_type": "Hóa chất thí nghiệm", "is_hazardous": 1})
        frappe.clear_document_cache("SC Item", self.item)
        batch = self._lot(qty=2, rate=1000)
        doc = self._request(batch)
        doc.method = dp.ONSITE
        with self.assertRaises(frappe.ValidationError):
            doc.save()

    def test_br01_qty_over_stock(self):
        batch = self._lot(qty=5, rate=1000)
        doc = self._request(batch)
        doc.items[0].qty = 6
        with self.assertRaises(frappe.ValidationError):
            doc.save()

    def test_e1_return_to_supplier_no_expense(self):
        batch = self._lot(qty=4, rate=1000)
        doc = self._request(batch)
        doc.method = dp.RETURN
        doc.save()
        self.assertEqual(doc.total_amount, 0)
        doc.submit()
        self.assertTrue(doc.return_receipt)
        self.assertEqual(frappe.db.get_value("SC Purchase Receipt", doc.return_receipt, "is_return"), 1)
        self.assertFalse(frappe.get_all("SC GL Entry", filters={"voucher_no": doc.name}))
