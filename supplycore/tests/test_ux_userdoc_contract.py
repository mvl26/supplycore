"""Tài liệu test người dùng (Test-Supplycore_V2): HĐ khung, yêu cầu vật tư, NCC, gia hạn."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today


def _any(dt, filters=None, field="name"):
    return frappe.db.get_value(dt, filters or {}, field)


# v15: câu của app ("không tồn tại"); v16: Frappe kiểm Link trước → "Could not find …" / "Không thể tìm thấy …"
LINK_MISSING_RE = r"không tồn tại|Could not find|Không thể tìm thấy|Không tìm thấy"

class TestUserDocContract(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.sup = (_any("SC Supplier", {"disabled": 0, "sc_supplier_status": "Đã duyệt", "blacklist_flag": 0}) or _any("SC Supplier", {"disabled": 0})) if frappe.get_meta("SC Supplier").has_field("disabled") else _any("SC Supplier")
        self.item = frappe.db.get_value("SC Item", {}, ["name", "uom"], as_dict=True)
        if not (self.sup and self.item):
            self.skipTest("no master data")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _fc(self, items):
        return frappe.get_doc({"doctype": "Framework Contract", "supplier": self.sup, "contract_number": "UXT-" + frappe.generate_hash(length=6),
                               "contract_date": today(), "valid_from": today(), "valid_to": add_days(today(), 200),
                               "items": items})

    def _row(self, **kw):
        r = {"item_code": self.item.name, "uom": self.item.uom, "contract_qty": 10, "unit_price": 1000}
        r.update(kw)
        return r

    def _err(self, doc, needle):
        with self.assertRaises(frappe.ValidationError) as cm:
            doc.insert()
        self.assertIn(needle, str(cm.exception))

    def test_m1_1_item_must_exist(self):
        # Frappe v16 chặn mã liên kết sai ngay ở bước kiểm Link (trước validate của app) → chấp nhận cả câu lỗi lõi
        with self.assertRaises(frappe.ValidationError) as cm:
            self._fc([self._row(item_code="QA-KHONG-TON-TAI-X")]).insert()
        self.assertRegex(str(cm.exception), LINK_MISSING_RE)

    def test_m1_5_qty_price_positive(self):
        self._err(self._fc([self._row(contract_qty=0)]), "số lượng hợp đồng")
        self._err(self._fc([self._row(unit_price=0)]), "đơn giá")

    def test_m1_8c_negative_row_message(self):
        self._err(self._fc([self._row(contract_qty=-5)]), "Dòng 1")

    def test_m1_6_duplicate_item(self):
        self._err(self._fc([self._row(), self._row(unit_price=2000)]), "trùng vật tư")

    def test_m1_7_uom_must_belong(self):
        bad = frappe.db.get_value("SC UOM", {"name": ["not in", [self.item.uom] + list(
            frappe.get_all("SC Item UOM Conversion", filters={"parent": self.item.name}, pluck="uom"))]}, "name")
        if not bad:
            self.skipTest("no foreign uom")
        self._err(self._fc([self._row(uom=bad)]), "ĐVT")

    def test_valid_fc_still_saves(self):
        self._fc([self._row()]).insert()

    def test_m1_8a_phone(self):
        s = frappe.get_doc("SC Supplier", self.sup)
        s.mobile_no = "123"
        with self.assertRaises(frappe.ValidationError):
            s.save()
        s.reload()
        s.mobile_no = "+84 901 234 567"
        s.save()

    def test_m23_l2_negative_cost_and_l1_item(self):
        wh = _any("SC Warehouse")
        mr = frappe.get_doc({"doctype": "SC Material Request", "request_type": "Purchase", "transaction_date": today(),
                             "schedule_date": add_days(today(), 7), "warehouse": wh,
                             "items": [{"item": self.item.name, "uom": self.item.uom, "qty": 1, "estimated_unit_cost": -50000,
                                        "warehouse": wh}]})
        with self.assertRaises(frappe.ValidationError) as cm:
            mr.insert()
        self.assertIn("âm", str(cm.exception))
        mr.items[0].item = "QA-KHONG-TON-TAI-X"
        with self.assertRaises(frappe.ValidationError) as cm:
            mr.insert()
        self.assertRegex(str(cm.exception), LINK_MISSING_RE)

    def test_m23_08_fc_not_effective(self):
        from supplycore.supplycore.doctype.sc_material_request.sc_material_request import SCMaterialRequest
        fc = frappe.db.get_value("Framework Contract", {"docstatus": 0}, "name")
        if not fc:
            self.skipTest("no draft fc")
        mr = frappe.new_doc("SC Material Request")
        mr.transaction_date = today()
        r = frappe._dict(idx=1, item=self.item.name, item_name="x", framework_contract=fc)
        with self.assertRaises(frappe.ValidationError) as cm:
            SCMaterialRequest._check_fc_effective(mr, r)
        self.assertIn("chưa ký", str(cm.exception))

    def test_d6_03_d6_07_legacy_renewal(self):
        fc = frappe.db.get_value("Framework Contract", {"docstatus": 1, "status": "Active"}, "name")
        if not fc:
            self.skipTest("no active fc")
        doc = frappe.get_doc("Framework Contract", fc)
        doc.append("renewal_history", {"old_valid_to": doc.valid_to, "new_valid_to": add_days(doc.valid_to, 30),
                                       "renewed_by": "Administrator", "approval_status": "Pending", "reason": "t"})
        doc.flags.ignore_validate_update_after_submit = True
        doc.flags.ignore_permissions = True
        doc.save()
        with self.assertRaises(frappe.ValidationError):  # D6-07: yêu cầu thứ hai khi còn Pending
            doc.request_renewal(str(add_days(doc.valid_to, 60)), "lần 2")
        with self.assertRaises(frappe.ValidationError):  # D6-07: từ chối phải có lý do
            doc.reject_renewal(doc.renewal_history[-1].idx, "")
        doc.renewal_history[-1].db_set("renewed_by", "test.manager@sc.local")
        if frappe.db.exists("User", "test.manager@sc.local"):
            frappe.set_user("test.manager@sc.local")
            with self.assertRaises(frappe.PermissionError):  # D6-03
                frappe.get_doc("Framework Contract", fc).approve_renewal(doc.renewal_history[-1].idx)
