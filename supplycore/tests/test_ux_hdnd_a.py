"""Kịch bản BV Phụ sản Nam Định — nhóm A (HDND-A-01..08).
bench --site <site> run-tests --module supplycore.tests.test_ux_hdnd_a"""

import os

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

APP = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
FRONT = os.path.join(APP, "frontend", "src")


def _read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


def _uom(name):
    if not frappe.db.exists("SC UOM", name):
        frappe.get_doc({"doctype": "SC UOM", "uom_name": name}).insert(ignore_permissions=True)
    return name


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


class TestHdndA(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        for u in ("_HA Cái", "_HA Hộp"):
            _uom(u)
        self.wh = frappe.get_all("SC Warehouse", filters={"is_group": 0, "disabled": 0, "sc_is_ward_cabinet": 0,
                                                          "sc_warehouse_role": ["!=", "Đang chuyển"]}, pluck="name", limit=1)[0]
        self.supplier = frappe.db.get_value("SC Supplier", {"sc_supplier_status": "Đã duyệt"}, "name")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _item(self, **kw):
        code = "_HA-" + frappe.generate_hash(length=6)
        d = {"doctype": "SC Item", "item_code": code, "item_name": code, "uom": "_HA Cái", "item_type": "Vật tư khác",
             "item_group": frappe.db.get_value("SC Item Group", {"is_group": 0}),
             "uom_conversions": [{"uom": "_HA Cái", "conversion_factor": 1, "is_default_issue": 1},
                                 {"uom": "_HA Hộp", "conversion_factor": 100, "is_default_purchase": 1}]}
        d.update(kw)
        it = frappe.get_doc(d)
        it.flags.ignore_permissions = True
        return it.insert()

    def _po(self, item, qty, uom, rate):
        if not self.supplier:
            self.skipTest("Không có NCC Đã duyệt")
        po = frappe.get_doc({"doctype": "SC Purchase Order", "supplier": self.supplier, "transaction_date": today(),
                             "schedule_date": add_days(today(), 7), "to_warehouse": self.wh,
                             "items": [{"item": item, "qty": qty, "uom": uom, "rate": rate, "warehouse": self.wh,
                                        "sc_source_type": "Khẩn cấp", "sc_emergency_reason": "HDND-A test"}]})
        po.flags.ignore_permissions = True
        po.insert()
        # giả lập đơn đã duyệt / phát hành (không đi qua bộ máy duyệt)
        frappe.db.set_value("SC Purchase Order", po.name, {"docstatus": 1, "status": "Approved"})
        frappe.db.sql("UPDATE `tabSC Purchase Order Item` SET docstatus = 1 WHERE parent = %s", po.name)
        return frappe.get_doc("SC Purchase Order", po.name)

    # ------------------------------------------------------------------ A-05 / DM-08
    def test_a05_rate_in_uom_helper(self):
        from supplycore.utils.item_master import rate_in_uom, safe_factor
        it = self._item()
        self.assertEqual(rate_in_uom(it.name, 750, "_HA Cái", "_HA Hộp"), 75000)
        self.assertEqual(rate_in_uom(it.name, 75000, "_HA Hộp", "_HA Cái"), 750)
        self.assertEqual(rate_in_uom(it.name, 750, "_HA Cái", "_HA Cái"), 750)
        self.assertEqual(safe_factor(it.name, "ĐVT-không-có"), 1)

    def test_a05_pr_from_po_in_boxes(self):
        """Đơn 5.000 Cái × 750 đ; nhận 50 Hộp → 75.000 đ/Hộp, thành tiền 3.750.000 đ, giá kho 750 đ/Cái, đơn nhận đủ."""
        from supplycore.supplycore.doctype.sc_purchase_order.sc_purchase_order import build_pr_from_po
        from supplycore.utils.item_master import base_rate
        it = self._item()
        po = self._po(it.name, 5000, "_HA Cái", 750)
        self.assertEqual(flt(po.items[0].amount), 3750000)
        pr = build_pr_from_po(po.name)
        pr.items[0].uom, pr.items[0].qty = "_HA Hộp", 50
        pr.flags.ignore_permissions = True
        pr.insert()
        r = pr.items[0]
        self.assertEqual(flt(r.conversion_factor), 100)
        self.assertEqual(flt(r.stock_qty), 5000)
        self.assertEqual(flt(r.rate), 75000)
        self.assertEqual(flt(r.amount), 3750000)
        self.assertEqual(flt(pr.total_value), 3750000)
        self.assertEqual(base_rate(r), 750)  # giá kho (SLE valuation_rate) theo ĐVT gốc
        self.assertEqual(flt(r.po_qty), 50)  # còn phải nhận theo ĐVT của dòng
        self.assertEqual(flt(r.over_received_qty), 0)
        self.assertFalse(pr.has_over_receipt)
        # ghi nhận đã nhận về đơn (theo ĐVT của dòng đơn: 5.000 Cái)
        frappe.db.set_value("SC Purchase Receipt", pr.name, "docstatus", 1)
        frappe.db.sql("UPDATE `tabSC Purchase Receipt Item` SET docstatus = 1 WHERE parent = %s", pr.name)
        pr.reload()
        pr._update_po_received_qty()
        self.assertEqual(flt(frappe.db.get_value("SC Purchase Order Item", po.items[0].name, "received_qty")), 5000)
        self.assertEqual(frappe.db.get_value("SC Purchase Order", po.name, "status"), "Received")

    def test_a05_pr_over_receipt_in_boxes(self):
        from supplycore.supplycore.doctype.sc_purchase_order.sc_purchase_order import build_pr_from_po
        it = self._item()
        po = self._po(it.name, 5000, "_HA Cái", 750)
        pr = build_pr_from_po(po.name)
        pr.items[0].uom, pr.items[0].qty = "_HA Hộp", 51
        pr.flags.ignore_permissions = True
        pr.insert()
        self.assertEqual(flt(pr.items[0].over_received_qty), 1)  # vượt 1 Hộp
        self.assertTrue(pr.has_over_receipt)

    def test_a05_po_contract_rate_converted(self):
        """Dòng đơn theo Hộp, hợp đồng theo Cái 750 đ → đơn giá dòng 75.000 đ/Hộp, SL hợp đồng quy đổi đúng."""
        if not self.supplier:
            self.skipTest("Không có NCC Đã duyệt")
        it = self._item()
        fc = frappe.get_doc({"doctype": "Framework Contract", "supplier": self.supplier, "contract_number": "_HA-" + it.name,
                             "contract_date": today(), "valid_from": add_days(today(), -1), "valid_to": add_days(today(), 300),
                             "items": [{"item_code": it.name, "uom": "_HA Cái", "contract_qty": 10000, "unit_price": 750}]})
        fc.flags.ignore_permissions = True
        fc.flags.ignore_validate = True
        fc.flags.ignore_links = True
        fc.flags.ignore_mandatory = True
        try:
            fc.insert()
        except frappe.ValidationError as e:
            self.skipTest(f"Không lập được hợp đồng thử: {e}")
        frappe.db.set_value("Framework Contract", fc.name, {"docstatus": 1, "status": "Active"})
        frappe.db.sql("UPDATE `tabFC Item` SET docstatus = 1 WHERE parent = %s", fc.name)
        po = frappe.get_doc({"doctype": "SC Purchase Order", "supplier": self.supplier, "transaction_date": today(),
                             "schedule_date": add_days(today(), 7), "to_warehouse": self.wh,
                             "items": [{"item": it.name, "qty": 50, "uom": "_HA Hộp", "warehouse": self.wh,
                                        "sc_source_type": "Hợp đồng", "sc_fc_item": fc.items[0].name}]})
        po.flags.ignore_permissions = True
        po.insert()
        r = po.items[0]
        self.assertEqual(r.sc_fc_item, fc.items[0].name)
        self.assertEqual(flt(r.rate), 75000)
        self.assertEqual(flt(r.amount), 3750000)
        self.assertEqual(flt(r.sc_remaining_before), 10000)
        self.assertFalse(r.has_price_variance)
        # 101 Hộp = 10.100 Cái vượt 10.000 Cái của hợp đồng
        po.items[0].qty = 101
        with self.assertRaises(frappe.ValidationError):
            po.save()

    def test_a05_invoice_line_price_normalized(self):
        """Đối chiếu ba chiều so đơn giá theo ĐVT gốc: hóa đơn 75.000 đ/Hộp khớp đơn 750 đ/Cái."""
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import _uom_factor
        it = self._item()
        self.assertEqual(_uom_factor(it.name, "_HA Hộp"), 100)
        self.assertEqual(_uom_factor(it.name, None), 1)
        src = _read(APP, "supplycore", "m8_accounting", "doctype", "sc_purchase_invoice", "sc_purchase_invoice.py")
        self.assertIn("got /= _uom_factor(r.item, r.get(\"uom\"))", src)
        self.assertIn("accepted[r.name] / (flt(r.get(\"conversion_factor\")) or 1)", src)

    # ------------------------------------------------------------------ A-06 / DM-14
    def test_a06_discontinued_blocked_on_material_request(self):
        new = self._item()
        old = self._item()
        frappe.db.set_value("SC Item", old.name, {"is_discontinued": 1, "replaced_by": new.name})
        frappe.clear_document_cache("SC Item", old.name)
        mr = frappe.get_doc({"doctype": "SC Material Request", "request_type": "Purchase", "transaction_date": today(),
                             "schedule_date": add_days(today(), 7), "warehouse": self.wh,
                             "items": [{"item": old.name, "qty": 10, "uom": "_HA Cái"}]})
        mr.flags.ignore_permissions = True
        with self.assertRaises(frappe.ValidationError) as cm:
            mr.insert()
        self.assertIn("ngừng sử dụng", str(cm.exception))
        self.assertIn(new.name, str(cm.exception))
        # mã bị vô hiệu cũng chặn
        dis = self._item()
        frappe.db.set_value("SC Item", dis.name, "disabled", 1)
        frappe.clear_document_cache("SC Item", dis.name)
        mr2 = frappe.get_doc({"doctype": "SC Material Request", "request_type": "Purchase", "transaction_date": today(),
                              "schedule_date": add_days(today(), 7), "warehouse": self.wh,
                              "items": [{"item": dis.name, "qty": 1, "uom": "_HA Cái"}]})
        mr2.flags.ignore_permissions = True
        with self.assertRaises(frappe.ValidationError):
            mr2.insert()

    def test_a06_hooks_cover_purchase_docs(self):
        from supplycore import hooks
        for dt in ("SC Purchase Order", "SC Material Request", "SC Supplier Quotation", "Framework Contract", "Release Order"):
            self.assertIn("supplycore.utils.item_request.block_discontinued", hooks.doc_events[dt]["validate"], dt)

    # ------------------------------------------------------------------ A-03 / CH-11
    def test_a03_delegate_without_approver_role_blocked(self):
        gd = _user("_ha.gd@sc.local", ["SupplyCore Executive"])
        ward = _user("_ha.ward@sc.local", ["SupplyCore Ward Staff"])
        pgd = _user("_ha.pgd@sc.local", ["SupplyCore Manager", "SupplyCore Council Member"])
        base = {"doctype": "SC Approval Delegation", "delegator": gd, "from_date": today(), "to_date": add_days(today(), 5),
                "role": "SupplyCore Executive", "enabled": 1, "reason": "Đi công tác"}
        with self.assertRaises(frappe.ValidationError) as cm:
            frappe.get_doc({**base, "delegate": ward}).insert(ignore_permissions=True)
        self.assertIn("không có vai trò duyệt", str(cm.exception))
        # người có vai trò duyệt (Trưởng phòng VT / Phó GĐ) nhận được
        frappe.get_doc({**base, "delegate": pgd}).insert(ignore_permissions=True)
        # cùng vai thì luôn được
        gd2 = _user("_ha.gd2@sc.local", ["SupplyCore Executive"])
        frappe.get_doc({**base, "delegate": gd2}).insert(ignore_permissions=True)

    # ------------------------------------------------------------------ A-01
    def test_a01_award_decision_voucher_io(self):
        self.assertIn("'SC Award Decision'", _read(FRONT, "api.js").split("VOUCHER_IO_DOCTYPES")[1].split("]")[0])
        from supplycore.api import voucher_io
        self.assertIn("SC Award Decision", voucher_io.list_voucher_doctypes())
        t = voucher_io.voucher_template("SC Award Decision", with_data=1, limit=3)
        self.assertTrue(t["content_b64"])
        out = voucher_io.import_voucher("SC Award Decision", t["content_b64"], dry_run=1)
        self.assertTrue(out["dry_run"])
        self.assertIn("summary", out)

    # ------------------------------------------------------------------ A-02 / DT-11
    def test_a02_publish_columns_default(self):
        from supplycore.utils import award
        orig = frappe.db.get_single_value("SupplyCore Settings", "award_publish_columns")
        frappe.db.set_single_value("SupplyCore Settings", "award_publish_columns", "")
        frappe.clear_cache(doctype="SupplyCore Settings")
        try:
            cols = award._publish_columns()
        finally:
            frappe.db.set_single_value("SupplyCore Settings", "award_publish_columns", orig)
        fields = [f for _h, f in cols]
        for f in ("decision_no", "package_name", "supplier_name", "item", "awarded_name", "uom", "qty", "rate", "amount"):
            self.assertIn(f, fields)
        self.assertEqual(award._parse_columns("  \nabc\n|x\nTên|"), [])

    # ------------------------------------------------------------------ A-07 / DT-10
    def test_a07_award_row_gets_item_from_request(self):
        from supplycore.utils import item_request as ir_mod
        it = self._item()
        ir = frappe.get_doc({"doctype": "SC Item Request", "request_type": "Mã mới", "proposed_name": "Phần thử HDND-A",
                             "technical_spec": "-", "item_group": it.item_group, "uom": "_HA Cái", "est_annual_qty": 1,
                             "est_price": 1, "reason": "HDND-A-07", "is_urgent": 1})
        ir.flags.ignore_permissions = True
        ir.flags.ignore_mandatory = True
        ir.insert()
        ad = frappe.new_doc("SC Award Decision")
        ad.decision_no = "_HA-" + frappe.generate_hash(length=5)
        ad.append("awards", {"lot_no": "95", "awarded_name": "Phần thử", "qty": 1, "rate": 1, "item_request": ir.name})
        ad.flags.ignore_permissions = True
        ad.flags.ignore_validate = True
        ad.flags.ignore_mandatory = True
        ad.flags.ignore_links = True
        ad.db_insert()
        for r in ad.awards:
            r.parent, r.parenttype, r.parentfield = ad.name, "SC Award Decision", "awards"
            r.db_insert()
        frappe.db.set_value("SC Item Request", ir.name, {"created_item": it.name, "status": ir_mod.EXISTING}, update_modified=False)
        ir.reload()
        ir_mod._link_award_rows(ir)
        self.assertEqual(frappe.db.get_value("SC Award Decision Item", ad.awards[0].name, "item"), it.name)

    # ------------------------------------------------------------------ A-08
    def test_a08_alert_label_and_hidden_flag(self):
        from supplycore.m11_dashboard.doctype.sc_alert.sc_alert import _dt_label
        self.assertNotIn("SC ", _dt_label("SC Material Request"))
        self.assertIn("'sc_can_act'", _read(FRONT, "pages", "DocView.vue"))
        src = _read(APP, "supplycore", "m11_dashboard", "doctype", "sc_alert", "sc_alert.py")
        self.assertNotIn("_(self.action_doctype)", src)
