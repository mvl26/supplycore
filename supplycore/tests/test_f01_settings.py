"""F01 — Công tắc cấu hình theo loại bệnh viện.

Chạy: bench --site <site> run-tests --module supplycore.tests.test_f01_settings
"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.utils import settings as sc_settings

DT = "SupplyCore Settings"
SNAPSHOT_FIELDS = (
    "has_bhyt", "apply_procurement_law", "option_purchase_max_pct", "accounting_mode",
    "chart_of_accounts_template", "fefo_strict_mode", "expiry_alert_days_warning",
    "min_remaining_shelf_life_months", "change_reason",
)


class TestF01Settings(FrappeTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        cls._snapshot = {f: frappe.db.get_single_value(DT, f) for f in SNAPSHOT_FIELDS}

    def tearDown(self):
        frappe.db.rollback()
        for f, v in self._snapshot.items():
            frappe.db.set_single_value(DT, f, v, update_modified=False)
        frappe.clear_document_cache(DT, DT)
        frappe.cache.delete_value(sc_settings.CACHE_KEY)
        frappe.local.form_dict = frappe._dict()
        frappe.set_user("Administrator")

    def _doc(self):
        frappe.clear_document_cache(DT, DT)
        return frappe.get_doc(DT)

    # F01-BR04 / AC03
    def test_br04_option_purchase_over_30_rejected(self):
        doc = self._doc()
        doc.option_purchase_max_pct = 35
        with self.assertRaises(frappe.ValidationError) as cm:
            doc.save()
        self.assertIn("Điều 39", str(cm.exception))

        doc = self._doc()
        doc.option_purchase_max_pct = 30
        doc.save()  # đúng trần → lưu được

    # F01-BR02: đổi công tắc quan trọng phải có lý do; lý do vào Version rồi bị xóa trắng
    def test_br02_change_reason_required_and_versioned(self):
        doc = self._doc()
        doc.has_bhyt = 0 if doc.has_bhyt else 1
        doc.change_reason = ""
        with self.assertRaises(frappe.ValidationError):
            doc.save()

        doc = self._doc()
        new_val = 0 if doc.has_bhyt else 1
        doc.has_bhyt = new_val
        doc.change_reason = "Test F01-BR02: bệnh viện ngừng khám BHYT"
        doc.save(ignore_version=False)  # Frappe tắt Version khi chạy test — bật lại để kiểm BR02

        self.assertEqual(int(frappe.db.get_single_value(DT, "has_bhyt")), new_val)
        self.assertFalse(frappe.db.get_single_value(DT, "change_reason"))
        version = frappe.get_last_doc("Version", filters={"ref_doctype": DT, "docname": DT})
        self.assertIn("Test F01-BR02", version.data)

    def test_br02_other_fields_need_no_reason(self):
        doc = self._doc()
        doc.backdate_limit_days = 5
        doc.change_reason = ""
        doc.save()

    def test_chart_of_accounts_locked_after_gl_entries(self):
        if not frappe.db.exists("SC GL Entry", {}):
            self.skipTest("Chưa có SC GL Entry trên site")
        doc = self._doc()
        doc.chart_of_accounts_template = (
            "TT 99/2025/TT-BTC" if doc.chart_of_accounts_template != "TT 99/2025/TT-BTC" else "TT 24/2024/TT-BTC"
        )
        doc.change_reason = "Test"
        with self.assertRaises(frappe.ValidationError):
            doc.save()

    # F01-BR03: gộp trường trùng (patch)
    def test_br03_patch_merges_legacy_fields(self):
        from supplycore.patches.v0_6 import f01_settings_switches as patch

        frappe.db.sql("delete from `tabSingles` where doctype=%s and field in "
                      "('fefo_strict_mode','expiry_alert_days_warning','min_remaining_shelf_life_months')", DT)
        for field, value in (("enforce_fefo", "1"), ("expiry_alert_days", "120"), ("fefo_min_shelf_life_days", "45")):
            frappe.db.sql("insert into `tabSingles` (doctype, field, value) values (%s, %s, %s)", (DT, field, value))

        patch.execute()

        self.assertEqual(int(frappe.db.get_single_value(DT, "fefo_strict_mode")), 1)
        self.assertEqual(int(frappe.db.get_single_value(DT, "expiry_alert_days_warning")), 120)
        # ngưỡng chung = 6 tháng (mức SC Batch đang chặn), không quy đổi từ cảnh báo mềm 45 ngày
        self.assertEqual(int(frappe.db.get_single_value(DT, "min_remaining_shelf_life_months")), 6)
        left = frappe.db.sql("select field from `tabSingles` where doctype=%s and field in "
                             "('enforce_fefo','expiry_alert_days','fefo_min_shelf_life_days')", DT)
        self.assertFalse(left)

    def test_br03_code_reads_merged_fields(self):
        frappe.db.set_single_value(DT, "min_remaining_shelf_life_months", 6)
        frappe.db.set_single_value(DT, "fefo_strict_mode", 0)
        frappe.cache.delete_value(sc_settings.CACHE_KEY)
        from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import _is_fefo_strict

        self.assertEqual(sc_settings.min_shelf_life_days(), 180)
        self.assertFalse(_is_fefo_strict())

    # F01-BR05: has_bhyt = 0 → cờ features.bhyt = false và API BHYT bị chặn
    def test_br05_bhyt_off_hides_feature_and_blocks_api(self):
        frappe.db.set_single_value(DT, "has_bhyt", 0)
        frappe.cache.delete_value(sc_settings.CACHE_KEY)
        from supplycore.api.access import menu
        from supplycore.api.bhyt import get_active_config

        self.assertFalse(menu()["features"]["bhyt"])

        item = frappe.db.get_value("SC Item", {}, "name")
        frappe.local.form_dict = frappe._dict(cmd="supplycore.api.bhyt.get_active_config")
        with self.assertRaises(frappe.PermissionError):
            get_active_config(item)
        # gọi nội bộ (không phải endpoint) vẫn chạy
        frappe.local.form_dict = frappe._dict(cmd="frappe.desk.form.save.savedocs")
        get_active_config(item)

        frappe.db.set_single_value(DT, "has_bhyt", 1)
        frappe.cache.delete_value(sc_settings.CACHE_KEY)
        self.assertTrue(menu()["features"]["bhyt"])

    def test_public_settings_hides_private_fields(self):
        from supplycore.api.settings import public_settings

        data = public_settings()
        for f in ("his_endpoint", "bhyt_endpoint", "sms_gateway_endpoint", "email_alert_recipients"):
            self.assertNotIn(f, data)
        self.assertIn("has_bhyt", data)

    def test_settings_editor_api_requires_manager(self):
        from supplycore.api.settings import get_for_edit

        # Chỉ chọn tài khoản khoa KHÔNG kiêm vai trò quản lý (người thử trên site demo có thể gán thêm vai trò)
        admin_roles = {"SupplyCore Manager", "SupplyCore Executive", "System Manager"}
        ward = next((u for u in frappe.get_all("Has Role", filters={"role": "SupplyCore Ward Staff", "parenttype": "User"},
                                               pluck="parent", order_by="parent")
                     if not admin_roles & set(frappe.get_roles(u))), None)
        if not ward:
            self.skipTest("Không có user Ward Staff")
        frappe.set_user(ward)
        with self.assertRaises(frappe.PermissionError):
            get_for_edit()

    # F01-AC02: tắt Luật Đấu thầu → đơn mua không gắn hợp đồng khung vẫn submit được
    def test_ac02_po_without_contract_when_law_off(self):
        frappe.db.set_single_value(DT, "apply_procurement_law", 0)
        frappe.cache.delete_value(sc_settings.CACHE_KEY)
        # chọn PO mẫu có vật tư đặt được (không dùng mã / hợp đồng người thử nghiệm đã đặt hết khối lượng)
        from supplycore.tests._safe_data import po_item_ok
        src = row = None
        for name in frappe.get_all("SC Purchase Order", filters={"docstatus": 1}, pluck="name", order_by="creation desc", limit=300):
            d = frappe.get_doc("SC Purchase Order", name)
            r = next((x for x in d.items if po_item_ok(x.item, d.supplier, 1)), None)
            if r:
                src, row = d, r
                break
        if not src:
            self.skipTest("không có PO mẫu với vật tư đặt được")
        po = frappe.get_doc({
            "doctype": "SC Purchase Order",
            "supplier": src.supplier,
            "transaction_date": today(),
            "schedule_date": add_days(today(), 7),
            "items": [{"item": row.item, "qty": 1, "uom": row.uom, "rate": row.rate}],
        })
        po.insert()
        self.assertFalse(po.framework_contract)
        po.submit()
        self.assertEqual(po.docstatus, 1)

    def test_batch_short_expiry_uses_setting(self):
        from frappe.utils import add_months

        frappe.db.set_single_value(DT, "min_remaining_shelf_life_months", 3)
        frappe.cache.delete_value(sc_settings.CACHE_KEY)
        b = frappe.new_doc("SC Batch")
        b.expiry_date = add_months(today(), 4)
        b._compute_short_expiry()
        self.assertEqual(b.is_short_expiry, 0)  # 4 tháng ≥ 3 tháng
        b.expiry_date = add_months(today(), 2)
        b._compute_short_expiry()
        self.assertEqual(b.is_short_expiry, 1)
