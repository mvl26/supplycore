"""Retest V3 nhóm G3/G4 — các mục Không đạt / lỗi mới (RT-G3-xx, RT-G4-xx). Mọi test rollback."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today


class _Req:
    path = "/api/method/x"


class _Base(FrappeTestCase):
    def setUp(self):
        self._req = getattr(frappe.local, "request", None)

    def tearDown(self):
        frappe.local.request = self._req
        frappe.set_user("Administrator")
        frappe.db.rollback()


class TestLockingRead(_Base):
    """RT-G4-01: kiểm tồn / chống trùng dùng locking read (FOR UPDATE) — thấy dữ liệu mới nhất ở REPEATABLE-READ."""

    def test_available_qty_locking_sql(self):
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        seen = []
        real = frappe.db.sql

        def spy(q, *a, **k):
            seen.append(str(q))
            return real(q, *a, **k)

        with patch.object(frappe.db, "sql", side_effect=spy):
            SCStockLedgerEntry.get_available_qty("__none__", "__none__", for_update=True)
            SCStockLedgerEntry.get_qty("__none__", "__none__", for_update=True)
        self.assertTrue(all("FOR UPDATE" in q for q in seen[-2:]))

    def test_locked_values_helper(self):
        from supplycore.utils.locking import locked_values, locked_first
        u = frappe.db.get_value("User", {}, "name")
        self.assertEqual(locked_values("User", u, ["name"]).get("name"), u)
        self.assertEqual(locked_first("SELECT name FROM `tabUser` WHERE name = %s", (u,)), u)
        self.assertIsNone(locked_first("SELECT name FROM `tabUser` WHERE name = %s", ("__nobody__",)))


class TestStockLedgerCancel(_Base):
    """D7-04: hủy phiếu ghi lùi ngày → các dòng sổ kho sau được trừ lại."""

    def test_cancel_backdated_reverts_later_balances(self):
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as S
        item = frappe.db.get_value("SC Item", {"has_batch_no": 0}, "name") or frappe.db.get_value("SC Item", {}, "name")
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0}, "name")
        frappe.flags.ignore_period_lock = True
        b = "__RT_D704__"
        d0 = add_days(today(), -400)
        with patch("supplycore.utils.period_lock.check", lambda *a, **k: None):
            S.post(item, wh, 2, "SC Stock Entry", "RT-A", posting_date=add_days(d0, 2), posting_time="08:00:00", remarks=b)
            S.post(item, wh, 3, "SC Stock Entry", "RT-B", posting_date=add_days(d0, 3), posting_time="08:00:00", remarks=b)
            back = S.post(item, wh, 5, "SC Stock Entry", "RT-C", posting_date=add_days(d0, 1), posting_time="08:00:00",
                          voucher_detail_no="RTROW1", remarks=b)
            later = frappe.db.get_value("SC Stock Ledger Entry", {"voucher_no": "RT-B"}, "balance_qty")
            # hủy phiếu lùi ngày (giống _reverse_stock_ledger)
            S.post(item, wh, -5, "SC Stock Entry", "RT-C", voucher_detail_no=back + "-CANCEL", remarks=b)
            frappe.db.set_value("SC Stock Ledger Entry", back, "is_cancelled", 1)
        after = frappe.db.get_value("SC Stock Ledger Entry", {"voucher_no": "RT-B"}, "balance_qty")
        self.assertAlmostEqual(after, later - 5)


class TestPurchaseInvoiceRT(_Base):
    def _pi_with_po(self):
        po = frappe.db.sql("""SELECT po.name FROM `tabSC Purchase Order` po JOIN `tabSC Purchase Order Item` i ON i.parent = po.name
            WHERE po.docstatus = 1 AND i.rate > 1000 LIMIT 1""", pluck=True)
        if not po:
            self.skipTest("no PO")
        po = frappe.get_doc("SC Purchase Order", po[0])
        pi = frappe.new_doc("SC Purchase Invoice")
        pi.supplier, pi.purchase_order, pi.vat_rate = po.supplier, po.name, 0
        r = po.items[0]
        pi.append("items", {"item": r.item, "qty": 1, "uom": r.uom, "rate": r.rate, "po_item_ref": r.name})
        return pi, r

    def test_line_price_mismatch(self):
        """RT-G4-07: lệch đơn giá theo dòng là lệch dù tổng nằm trong dung sai."""
        pi, r = self._pi_with_po()
        self.assertEqual(pi._line_price_mismatch(5), [])
        pi.items[0].rate = r.rate * 1.2
        self.assertEqual(pi._line_price_mismatch(5), [1])

    def test_ktt_hold_kept_until_ktt(self):
        """RT-G4-07: "Ghi nhận có duyệt KTT" giữ thanh toán cả khi ghi sổ; chỉ gỡ khi có KTT duyệt."""
        pi, _r = self._pi_with_po()
        pi.sc_match_status = "Ghi nhận có duyệt KTT"
        pi.docstatus = 1
        pi.three_way_match_status = "Match"
        pi._set_payment_hold()
        self.assertEqual(pi.payment_hold, 1)
        acc = "test.accountant@sc.local"
        if frappe.db.exists("User", acc) and not {"SupplyCore Chief Accountant", "System Manager"} & set(frappe.get_roles(acc)):
            frappe.set_user(acc)
            self.assertFalse(pi._ktt_approved())
            frappe.set_user("Administrator")
        # quyết định 22/12: Giám đốc duyệt cũng đủ để mở thanh toán
        ex = frappe.db.get_value("Has Role", {"role": "SupplyCore Executive", "parenttype": "User",
                                             "parent": ["like", "test.%"]}, "parent")
        if ex:
            pi2 = frappe.copy_doc(pi)
            pi2.approval_log = []
            pi2.append("approval_log", {"action": "Duyệt", "user": ex, "step_no": 1})
            frappe.set_user(acc if frappe.db.exists("User", acc) else "Administrator")
            self.assertTrue(pi2._ktt_approved())
            frappe.set_user("Administrator")
        ktt = "test.ktt@sc.local"
        if frappe.db.exists("User", ktt):
            pi.append("approval_log", {"action": "Duyệt", "user": ktt, "step_no": 1})
            frappe.set_user(acc if frappe.db.exists("User", acc) else "Administrator")
            self.assertTrue(pi._ktt_approved())

    def test_old_invoice_date_blocked(self):
        """D8-04: hóa đơn cách hôm nay hơn một năm bị chặn khi trình / ghi sổ."""
        pi, _r = self._pi_with_po()
        pi.invoice_date = "2019-01-01"
        with self.assertRaises(frappe.ValidationError):
            pi._check_invoice_date_age()
        pi.invoice_date = today()
        pi._check_invoice_date_age()

    def test_second_invoice_for_receipt_blocked_at_start(self):
        """RT-G3-09 / D7-01: phiếu nhập đã có hóa đơn ghi sổ → hóa đơn thứ hai bị chặn ngay khi trình."""
        row = frappe.db.sql("""SELECT purchase_receipt, supplier FROM `tabSC Purchase Invoice` WHERE docstatus = 1
            AND IFNULL(purchase_receipt, '') != '' AND COALESCE(is_debit_note, 0) = 0 AND COALESCE(is_credit_note, 0) = 0 LIMIT 1""",
                            as_dict=True)
        if not row:
            self.skipTest("no PI with PR")
        pi = frappe.new_doc("SC Purchase Invoice")
        pi.supplier, pi.purchase_receipt = row[0].supplier, row[0].purchase_receipt
        with self.assertRaises(frappe.ValidationError):
            pi._check_other_invoice_for_pr()

    def test_make_invoice_permission_message_vi(self):
        """RT-G4-05: vai không được lập hóa đơn nhận thông báo tiếng Việt."""
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import make_invoice_from_pr
        u = "test.ward@sc.local"
        if not frappe.db.exists("User", u) or frappe.has_permission("SC Purchase Invoice", "create", user=u):
            self.skipTest("ward can create")
        frappe.set_user(u)
        with self.assertRaises(frappe.PermissionError) as cm:
            make_invoice_from_pr("SC-PR-NOT-EXIST")
        self.assertIn("Vai trò của anh/chị", str(cm.exception))


class TestRolesRT(_Base):
    def test_ktt_in_deciders(self):
        """RT-G4-02: Kế toán trưởng xử lý HĐĐT và xác nhận tài khoản ngân hàng NCC."""
        from supplycore.utils import einvoice, supplier_docs
        self.assertIn("SupplyCore Chief Accountant", einvoice.DECIDERS)
        self.assertIn("SupplyCore Chief Accountant", supplier_docs.ACCOUNTANT_ROLES)

    def test_blacklist_override_executive_only(self):
        """RT-G3-03 (D6-02): Giám đốc bật cờ qua hàm riêng (có lý do); kế toán bị chặn."""
        from supplycore.utils.supplier_onboarding import set_blacklist_override
        fc = frappe.db.get_value("Framework Contract", {"docstatus": 0}, "name")
        if not fc:
            self.skipTest("no draft FC")
        acc, exe = "test.accountant@sc.local", "test.executive@sc.local"
        if frappe.db.exists("User", acc) and not {"SupplyCore Executive", "System Manager"} & set(frappe.get_roles(acc)):
            frappe.set_user(acc)
            with self.assertRaises(frappe.PermissionError):
                set_blacklist_override(fc, 1, "lý do thử")
            frappe.set_user("Administrator")
        if not frappe.db.exists("User", exe):
            self.skipTest("no executive")
        frappe.set_user(exe)
        with self.assertRaises(frappe.ValidationError):
            set_blacklist_override(fc, 1, "")  # thiếu lý do
        self.assertEqual(set_blacklist_override(fc, 1, "Lãnh đạo cho phép thử")["executive_override_blacklist"], 1)
        self.assertEqual(frappe.db.get_value("Framework Contract", fc, "executive_override_blacklist"), 1)

    def test_blacklist_message_vietnamese_doctype(self):
        """RT-G3-07: thông báo NCC danh sách đen dùng tên loại chứng từ tiếng Việt."""
        from supplycore.utils.supplier_onboarding import assert_not_blacklisted
        sup = frappe.db.get_value("SC Supplier", {}, "name")
        frappe.db.set_value("SC Supplier", sup, "blacklist_flag", 1)
        po = frappe.new_doc("SC Purchase Order")
        po.supplier = sup
        with self.assertRaises(frappe.ValidationError) as cm:
            assert_not_blacklisted(po)
        self.assertNotIn("SC Purchase Order", str(cm.exception))


class TestPeriodClosingRT(_Base):
    def _closing(self):
        c = frappe.get_doc({"doctype": "SC Period Closing", "period_type": "Tháng", "from_date": "2020-03-01", "to_date": "2020-03-31"})
        c.insert(ignore_permissions=True)
        return c

    def test_relock_only_reopened(self):
        """RT-G4-04: khóa lại chỉ cho kỳ đã ghi sổ đang Mở lại; kỳ nháp / đã hủy bị chặn."""
        from supplycore.utils.period_lock import lock
        c = self._closing()
        with self.assertRaises(frappe.ValidationError):
            lock(c)  # còn nháp
        c.submit()
        self.assertEqual(frappe.db.get_value("SC Period Closing", c.name, "status"), "Đã khóa")
        with self.assertRaises(frappe.ValidationError):
            lock(frappe.get_doc("SC Period Closing", c.name))  # đang khóa rồi

    def test_cancel_requires_reason_via_http(self):
        """D15-01: hủy kỳ khóa qua API phải có lý do; có lý do thì ghi vào nhật ký."""
        c = self._closing()
        c.submit()
        frappe.local.request = _Req()
        frappe.set_user("test.ktt@sc.local" if frappe.db.exists("User", "test.ktt@sc.local") else "Administrator")
        if frappe.session.user == "Administrator":
            self.skipTest("no ktt")
        d = frappe.get_doc("SC Period Closing", c.name)
        with self.assertRaises(frappe.ValidationError):
            d.cancel()
        d = frappe.get_doc("SC Period Closing", c.name)
        d.flags.cancel_reason = "Khóa nhầm kỳ thử"
        d.cancel()
        self.assertIn("Khóa nhầm kỳ thử", frappe.db.get_value("SC Period Closing", c.name, "lock_log"))
        frappe.cache.delete_value("sc_period_locks")

    def test_cancel_block_hides_for_accountant(self):
        """RT-G4-04: kế toán không thấy nút Hủy kỳ khóa."""
        from supplycore.api.frontend import _cancel_block
        c = self._closing()
        acc = "test.accountant@sc.local"
        if not frappe.db.exists("User", acc) or {"SupplyCore Chief Accountant", "System Manager"} & set(frappe.get_roles(acc)):
            self.skipTest("no plain accountant")
        frappe.set_user(acc)
        self.assertTrue(_cancel_block("SC Period Closing", c))

    def test_skip_backdate_flag(self):
        """RT-G3-01/02: chứng từ hệ thống sinh (cờ sc_skip_backdate) không bị giới hạn ghi lùi ngày."""
        from supplycore.utils.period_lock import _check_posting_window
        doc = frappe.new_doc("SC Stock Entry")
        doc.docstatus, doc._action, doc.creation = 1, "submit", today()
        frappe.local.request = _Req()
        u = "test.storekeeper@sc.local"
        if not frappe.db.exists("User", u):
            self.skipTest("no storekeeper")
        frappe.set_user(u)
        with patch("frappe.db.get_single_value", lambda *a, **k: 3):
            with self.assertRaises(frappe.ValidationError):
                _check_posting_window(doc, add_days(today(), -10))
            doc.flags.sc_skip_backdate = True
            _check_posting_window(doc, add_days(today(), -10))


class TestEInvoiceRT(_Base):
    def test_self_signed_without_ca_invalid(self):
        """D10-01 → UX-V31-C5 (BA chốt 22/12): chưa cấu hình CA tin cậy → chứng thư tự ký chỉ cảnh báo (Chưa xác minh CA)."""
        from supplycore.tests.test_f33_einvoice import sign, build_xml
        from supplycore.utils.einvoice import xmldsig
        from lxml import etree
        tax = "0101234567"
        xml = sign(build_xml(tax, [("X1", "X", "Cái", 1, 1000, 0)]))
        root = etree.fromstring(xml)
        with patch.dict(frappe.conf, {"einvoice_test_mode": 0, "einvoice_trusted_ca": []}):
            present, valid, note = xmldsig.verify(root, today(), tax)
        self.assertTrue(present)
        self.assertTrue(valid)  # UX-V31-C5
        self.assertIn("tự ký", note)
        self.assertIn("Chưa xác minh CA", note)

    def test_missing_hospital_tax_id_flagged(self):
        """D10-03: chưa cấu hình MST bệnh viện → hóa đơn ra Chênh lệch có lý do (không tự tạo hóa đơn mua)."""
        from supplycore.utils import einvoice as ei
        doc = frappe.new_doc("SC E-Invoice Inbox")
        doc.update({"invoice_no": "1", "invoice_series": "C26TYY", "invoice_template": "1", "seller_tax_id": "0100000001",
                    "buyer_tax_id": "0100000002", "invoice_date": today(), "signature_present": 1, "signature_valid": 1,
                    "signature_note": ""})
        with patch.dict(frappe.conf, {"einvoice_test_mode": 0}), \
                patch("frappe.db.get_single_value", lambda dt, f, *a, **k: "" if f == "hospital_tax_id" else None):
            st = ei.match(doc)
        self.assertEqual(st, ei.DIFF)
        self.assertIn("MST bệnh viện", doc.issues)


class TestScopeExpiredRT(_Base):
    def _expired_user(self):
        u = "_t.scope.rt3@sc.local"
        if not frappe.db.exists("User", u):
            frappe.get_doc({"doctype": "User", "email": u, "first_name": "Exp", "send_welcome_email": 0,
                            "roles": [{"role": "SupplyCore Storekeeper"}]}).insert(ignore_permissions=True)
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0}, "name")
        if not frappe.db.exists("SC User Scope", u):
            frappe.get_doc({"doctype": "SC User Scope", "user": u, "all_warehouses": 0, "all_departments": 1,
                            "valid_from": add_days(today(), -30), "valid_to": add_days(today(), -1),
                            "warehouses": [{"warehouse": wh}]}).insert(ignore_permissions=True)
        frappe.clear_cache(user=u)
        return u

    def test_expired_cannot_create(self):
        """RT-G3-04: phạm vi hết hạn không lập chứng từ mới (vd Phiếu nhập)."""
        from supplycore.utils.scope import block_expired_scope_create
        u = self._expired_user()
        pr = frappe.new_doc("SC Purchase Receipt")
        frappe.local.request = _Req()
        frappe.set_user(u)
        with self.assertRaises(frappe.PermissionError) as cm:
            block_expired_scope_create(pr)
        self.assertIn("hết hiệu lực", str(cm.exception))

    def test_expired_hides_more_doctypes(self):
        """RT-G3-05: phạm vi hết hạn không thấy danh mục kho, cấp phát người bệnh, lô… (không lộ thêm)."""
        from supplycore.utils.scope import expired_scope_query
        u = self._expired_user()
        for dt in ("SC Warehouse", "SC Patient Dispensing", "SC Batch", "SC Environment Reading"):
            self.assertIn(dt, frappe.get_hooks("permission_query_conditions"))
        self.assertEqual(expired_scope_query(u), "1=0")


class TestReturnNotesRT(_Base):
    def test_credit_note_blocked_by_draft_debit_note(self):
        """D8-02: phiếu trả đã có giấy báo nợ ĐÃ GHI SỔ → không lập giấy báo có (nháp tự sinh thì được thay — R2-G3-02)."""
        row = frappe.db.sql("""SELECT pr.name FROM `tabSC Purchase Receipt` pr JOIN `tabSC Purchase Invoice` pi ON pi.name = pr.debit_note
            WHERE pr.is_return = 1 AND pr.docstatus = 1 AND pi.docstatus = 1 LIMIT 1""", pluck=True)
        if not row:
            self.skipTest("no return with submitted DN")
        pr = frappe.get_doc("SC Purchase Receipt", row[0])
        with self.assertRaises(frappe.ValidationError):
            pr.make_credit_note()

    def test_debit_note_blocked_by_credit_note(self):
        pr = frappe.new_doc("SC Purchase Receipt")
        pr.docstatus, pr.is_return = 1, 1
        cn = frappe.db.get_value("SC Purchase Invoice", {"docstatus": ["!=", 2]}, "name")
        pr.credit_note = cn
        with self.assertRaises(frappe.ValidationError) as cm:
            pr.make_debit_note()
        self.assertIn("giấy báo có", str(cm.exception))


class TestMessagesRT(_Base):
    def test_wh_label(self):
        """RT-G3-06: không lặp "Kho Kho"."""
        from supplycore.utils.labels import wh_label
        self.assertEqual(wh_label("Kho Trung chuyển"), "Kho Trung chuyển")
        self.assertEqual(wh_label("Tủ trực ICU"), "Kho Tủ trực ICU")

    def test_payment_request_requires_bank(self):
        """D9-05: đề nghị thanh toán thiếu tài khoản thụ hưởng không trình duyệt được."""
        from supplycore.utils.payment_request import require_bank
        d = frappe.new_doc("SC Payment Request")
        d.request_type, d.net_total, d.supplier = "Thanh toán", 1000, "X"
        with self.assertRaises(frappe.ValidationError):
            require_bank(d)
        d.bank_account_no, d.bank_name = "123", "VCB"
        require_bank(d)
