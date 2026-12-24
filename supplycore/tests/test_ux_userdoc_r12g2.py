"""Lượt test 12 — nhóm G2 (kho, kiểm kê, lô, mẫu in tự cấu hình): R12-G2-01..07.
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_r12g2"""

import json
import os
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.api import print_template as api
from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
from supplycore.utils import print_template as ptl

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAMP = "SC Stock Count Campaign"


def _user(email, roles, first="R12G2"):
    if not frappe.db.exists("User", email):
        u = frappe.get_doc({"doctype": "User", "email": email, "first_name": first, "send_welcome_email": 0,
                            "user_type": "System User", "roles": [{"role": r} for r in roles]})
        u.flags.ignore_permissions = True
        u.insert()
    return email


def _batch_item():
    r = frappe.db.sql("""SELECT b.item, b.name FROM `tabSC Batch` b JOIN `tabSC Item` i ON i.name = b.item
        JOIN `tabSC UOM` u ON u.name = i.uom
        WHERE i.disabled = 0 AND i.has_batch_no = 1 AND IFNULL(i.sc_is_chemical, 0) = 0 AND u.must_be_whole_number = 1
        ORDER BY b.name LIMIT 1""")
    return r[0] if r else (None, None)


def _quick(doctype, name, **kw):
    d = api.new_config(doctype, based_on=kw.pop("based_on", None))["doc"]
    d["template_name"] = name
    d.update(kw)
    return d


class TestUserDocR12G2(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.local.sc_print_jenv = None

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ------------------------------------------------------------------
    # R12-G2-01: mẫu tự cấu hình của đợt kiểm kê không lộ tồn sổ khi đang đếm mù
    # ------------------------------------------------------------------
    def _campaign(self, blind=1, status="Đang đếm"):
        item, batch = _batch_item()
        wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, }, "name")
        return frappe.get_doc({"doctype": CAMP, "name": "SC-DKK-R12G2-TEST", "title": "R12G2 đợt mù", "blind_count": blind,
                               "status": status, "campaign_type": frappe.get_meta(CAMP).get_field("campaign_type")
                               .options.split("\n")[0], "docstatus": 0,
                               "book_lines": [{"item": item, "batch": batch, "warehouse": wh, "book_qty": 987654}]})

    def _book_cfg(self):
        cfg = ptl.default_config(CAMP)
        self.assertEqual(cfg["item_table"], "book_lines")
        self.assertIn("book_qty", [c["fieldname"] for c in cfg["columns"]])
        return ptl.cfg_from(frappe._dict(cfg))

    def test_01a_quick_render_masks_book_for_counter(self):
        cfg = self._book_cfg()
        counter = _user("r12g2.counter@sc.local", ["SupplyCore Council Member", "SupplyCore Accountant"])
        frappe.set_user(counter)
        html = ptl.render_quick(self._campaign(), cfg)
        self.assertNotIn("987.654", html)
        self.assertNotIn("987654", html)
        # người không đếm (quản lý) vẫn thấy tồn sổ; đợt không mù cũng thấy
        frappe.set_user("Administrator")
        self.assertIn("987.654", ptl.render_quick(self._campaign(), cfg))
        frappe.set_user(counter)
        self.assertIn("987.654", ptl.render_quick(self._campaign(blind=0), cfg))

    def test_01b_before_print_masks_every_format(self):
        counter = _user("r12g2.counter@sc.local", ["SupplyCore Council Member", "SupplyCore Accountant"])
        frappe.set_user(counter)
        doc = self._campaign()
        doc.run_method("before_print", {})  # printview chạy before_print trước MỌI Print Format (chuẩn, tự cấu hình)
        self.assertIsNone(doc.book_lines[0].book_qty)
        src = open(os.path.join(APP, "m9_stocktake/doctype/sc_stock_count_campaign/sc_stock_count_campaign.py")).read()
        self.assertIn("UX-R12-G2-01", src)

    def test_01c_saved_template_printview_masked(self):
        """Mẫu tự cấu hình đã lưu, in qua printview (get_rendered_template + hook sandbox) bởi thành viên hội đồng."""
        if not frappe.db.exists(CAMP, {}):
            self.skipTest("chưa có đợt kiểm kê nào để chạy thử khi lưu mẫu")
        d = _quick(CAMP, "R12G2 biên bản đợt mù test")
        r = api.save_template(json.dumps(d, default=str))
        from frappe.www.printview import get_rendered_template
        pf = frappe.get_doc("Print Format", r["print_format"])
        counter = _user("r12g2.counter@sc.local", ["SupplyCore Council Member", "SupplyCore Accountant"])
        frappe.set_user(counter)
        html = get_rendered_template(self._campaign(), print_format=pf, no_letterhead=1)
        self.assertNotIn("987.654", html)

    # ------------------------------------------------------------------
    # R12-G2-02: điều kiện áp dụng theo loại phiếu (entry_type)
    # ------------------------------------------------------------------
    def test_02a_condition_from_standard(self):
        d2 = api.new_config("SC Stock Entry", based_on="PF-02 Phiếu xuất kho")["doc"]
        self.assertEqual((d2["condition_field"], d2["condition_value"]), ("entry_type", "Material Issue"))
        d3 = api.new_config("SC Stock Entry", based_on="PF-03 Phiếu chuyển kho")["doc"]
        self.assertEqual(d3["condition_value"], "Material Transfer")
        self.assertTrue(ptl.condition_matches(d2, {"entry_type": "Material Issue"}))
        self.assertFalse(ptl.condition_matches(d2, {"entry_type": "Material Transfer"}))
        self.assertTrue(ptl.condition_matches({"condition_field": ""}, {}))
        opts = ptl.field_options("SC Stock Entry")["condition_fields"]
        et = next(f for f in opts if f["fieldname"] == "entry_type")
        self.assertIn({"value": "Material Issue", "label": "Xuất kho"}, et["options"])

    def test_02b_bad_condition_rejected(self):
        d = _quick("SC Stock Entry", "R12G2 cond sai", condition_field="remarks", condition_value="x")
        with self.assertRaises(frappe.ValidationError):
            api.save_template(json.dumps(d, default=str))
        d = _quick("SC Stock Entry", "R12G2 cond sai 2", condition_field="entry_type", condition_value="Hack")
        with self.assertRaises(frappe.ValidationError):
            api.save_template(json.dumps(d, default=str))

    def test_02c_print_menu_filters_by_entry_type(self):
        from supplycore.api.print import formats
        iss = frappe.db.get_value("SC Stock Entry", {"entry_type": "Material Issue", "docstatus": 1}, "name")
        trf = frappe.db.get_value("SC Stock Entry", {"entry_type": "Material Transfer", "docstatus": 1}, "name")
        if not (iss and trf):
            self.skipTest("thiếu phiếu xuất / phiếu chuyển đã ghi sổ")
        a = api.save_template(json.dumps(_quick("SC Stock Entry", "R12G2 PX test", based_on="PF-02 Phiếu xuất kho"),
                                         default=str))
        b = api.save_template(json.dumps(_quick("SC Stock Entry", "R12G2 PC test", based_on="PF-03 Phiếu chuyển kho"),
                                         default=str))
        api.set_default("SC Stock Entry", a["name"])
        api.set_default("SC Stock Entry", b["name"])
        # mỗi loại phiếu một mặc định: đặt mặc định mẫu chuyển không bỏ mặc định mẫu xuất
        self.assertEqual(frappe.db.get_value(ptl.DT, a["name"], "is_default"), 1)
        fi, ft = formats("SC Stock Entry", iss), formats("SC Stock Entry", trf)
        self.assertEqual(fi["default"], a["print_format"])
        self.assertNotIn(b["print_format"], fi["formats"])
        self.assertEqual(ft["default"], b["print_format"])
        self.assertNotIn(a["print_format"], ft["formats"])

    # ------------------------------------------------------------------
    # R12-G2-03: nhãn / giá trị tiếng Việt; tạo từ mẫu chuẩn đủ cột như mẫu chuẩn
    # ------------------------------------------------------------------
    def test_03a_vietnamese_labels_values(self):
        meta = frappe.get_meta("SC Stock Entry")
        self.assertEqual(ptl._label(meta.get_field("posting_date")), "Ngày ghi sổ")
        cm = frappe.get_meta("SC Stock Entry Item")
        self.assertEqual(ptl._label(cm.get_field("uom")), "ĐVT")
        bm = frappe.get_meta("SC Batch")
        self.assertEqual(ptl._label(bm.get_field("qc_status")), "Trạng thái KCS")
        self.assertEqual(ptl._label(bm.get_field("batch_id")), "Mã lô")
        self.assertEqual(ptl._fmt(meta.get_field("entry_type"), "Material Issue"), "Xuất kho")
        # Mã VT in mã (không in tên vật tư); người đếm in họ tên, không in email
        self.assertEqual(ptl._fmt(bm.get_field("item"), "VT-X", link_title=True), "VT-X")
        u = _user("r12g2.dem@sc.local", ["SupplyCore Storekeeper"], first="Người Đếm R12")
        im = frappe.get_meta("SC ICS Item")
        self.assertEqual(ptl._fmt(im.get_field("counted_by_1"), u), "Người Đếm R12")

    def test_03b_default_config_like_standard(self):
        d = ptl.default_config("SC Stock Entry", "PF-02 Phiếu xuất kho")
        cols = [c["fieldname"] for c in d["columns"]]
        for fn in ("item", "item_name", "uom", "batch", "__expiry", "qty", "valuation_rate", "amount"):
            self.assertIn(fn, cols)
        self.assertEqual(d["form_no"], "C31-HD")
        self.assertEqual(d["title"], "Phiếu xuất kho")
        self.assertEqual(d["money_field"], "total_value")
        ics = [c["fieldname"] for c in ptl.default_config("SC Inventory Count Sheet", "PF-08 Biên bản kiểm kê")["columns"]]
        self.assertIn("batch", ics)
        self.assertIn("__expiry", ics)
        items = next(t for t in ptl.field_options("SC Stock Entry")["tables"] if t["fieldname"] == "items")
        self.assertIn("__expiry", [f["fieldname"] for f in items["fields"]])

    def test_03c_render_stock_entry_vietnamese(self):
        se = frappe.db.get_value("SC Stock Entry", {"entry_type": "Material Issue", "docstatus": 1}, "name")
        if not se:
            self.skipTest("chưa có phiếu xuất")
        cfg = ptl.cfg_from(frappe._dict(ptl.default_config("SC Stock Entry", "PF-02 Phiếu xuất kho")))
        html = ptl.render_quick(frappe.get_doc("SC Stock Entry", se), cfg)
        self.assertIn("Xuất kho", html)
        self.assertIn("Hạn dùng", html)
        self.assertIn("C31-HD", html)
        self.assertNotIn("Material Issue", html)
        self.assertNotIn("Ngày posting", html)

    # ------------------------------------------------------------------
    # R12-G2-04: nhãn lô tự cấu hình
    # ------------------------------------------------------------------
    def test_04a_batch_label(self):
        from supplycore.utils.printing import watermark
        _item, batch = _batch_item()
        if not batch:
            self.skipTest("chưa có lô")
        doc = frappe.get_doc("SC Batch", batch)
        self.assertEqual(watermark(doc), "")
        d = ptl.default_config("SC Batch", "PF-14 Nhãn lô nội bộ")
        self.assertEqual(d["paper"], "Nhãn 50×30 mm")
        self.assertEqual((d["show_barcode"], d["show_ghs"], d["show_watermark"]), (1, 1, 0))
        self.assertFalse(d["signers"])
        html = ptl.render_quick(doc, ptl.cfg_from(frappe._dict(d)))
        self.assertIn("50mm 30mm", html)
        self.assertIn("<svg", html)
        self.assertNotIn("NHÁP", html)
        self.assertNotIn("Ký, ghi rõ", html)
        for p in ("Nhãn 70×40 mm", "Nhãn 100×50 mm"):
            self.assertIn(p, frappe.get_meta(ptl.DT).get_field("paper").options)

    def test_04b_bulk_labels_use_default_template(self):
        from supplycore.api.print import PF14, label_format
        self.assertEqual(label_format(), frappe.db.get_value(
            ptl.DT, {"doc_type": "SC Batch", "enabled": 1, "is_default": 1}, "print_format") or PF14)
        if not frappe.db.exists("SC Batch", {}):
            self.skipTest("chưa có lô")
        r = api.save_template(json.dumps(_quick("SC Batch", "R12G2 nhãn test", based_on="PF-14 Nhãn lô nội bộ"),
                                         default=str))
        api.set_default("SC Batch", r["name"])
        self.assertEqual(label_format(), r["print_format"])
        api.set_enabled(r["name"], 0)
        self.assertEqual(label_format(), PF14)

    # ------------------------------------------------------------------
    # R12-G2-05: ô nguồn ghi tay phải đủ tồn của lô tại ô
    # ------------------------------------------------------------------
    def _wh(self, codes):
        tag = frappe.generate_hash(length=6)
        wh = frappe.get_doc({"doctype": "SC Warehouse", "warehouse_name": f"QA R12G2 {tag}"}).insert(ignore_permissions=True)
        bins = [frappe.get_doc({"doctype": "Bin Location", "warehouse": wh.name, "bin_code": f"QA{tag}-{c}",
                                "capacity_qty": 500, "enabled": 1}).insert(ignore_permissions=True).name for c in codes]
        return wh.name, bins

    def _lot_in_bins(self):
        item, batch = _batch_item()
        if not item:
            self.skipTest("không có vật tư quản lý lô")
        frappe.db.set_value("SC Batch", batch, {"qc_status": "Accepted", "blocked": 0, "disabled": 0,
                                                "sc_batch_status": "Khả dụng", "expiry_date": add_days(today(), 300)})
        wh, (b01, b02, b03) = self._wh(["B-01", "B-02", "B-03"])
        SCStockLedgerEntry.post(item, wh, 5, "SC Stock Entry", "QA-R12G2-IN1", batch=batch, bin_location=b01,
                                valuation_rate=1000, posting_date=add_days(today(), -1))
        SCStockLedgerEntry.post(item, wh, 1, "SC Stock Entry", "QA-R12G2-IN2", batch=batch, bin_location=b03,
                                valuation_rate=1000, posting_date=add_days(today(), -1))
        return item, batch, wh, b01, b02, b03

    def _se(self, item, batch, wh, qty, src):
        se = frappe.new_doc("SC Stock Entry")
        se.update({"entry_type": "Material Issue", "from_warehouse": wh, "posting_date": today(), "purpose": "QA R12G2"})
        se.append("items", {"item": item, "batch": batch, "qty": qty, "source_bin": src,
                            "uom": frappe.db.get_value("SC Item", item, "uom"), "valuation_rate": 1000})
        se.flags.ignore_permissions = True
        se.insert()
        return se

    def test_05a_source_bin_without_stock_blocked(self):
        item, batch, wh, b01, b02, b03 = self._lot_in_bins()
        se = self._se(item, batch, wh, 1, b02)
        with self.assertRaises(frappe.ValidationError) as cm:
            se.submit()
        msg = str(cm.exception)
        self.assertIn("chỉ còn 0", msg)
        self.assertIn(frappe.db.get_value("Bin Location", b01, "bin_code"), msg)  # gợi ý ô đang có hàng
        se2 = self._se(item, batch, wh, 3, b03)  # B-03 chỉ có 1
        with self.assertRaises(frappe.ValidationError):
            se2.submit()

    def test_05b_source_bin_enough_and_occupancy(self):
        from supplycore.m4_wms.doctype.bin_location.bin_location import lot_bin_splits
        item, batch, wh, b01, b02, b03 = self._lot_in_bins()
        se = self._se(item, batch, wh, 3, b01)
        try:
            se.submit()
        except frappe.ValidationError as e:
            if "ô" in str(e) and "chỉ còn" in str(e):
                raise
            self.skipTest(f"không ghi sổ được phiếu thử: {e}")
        self.assertEqual(lot_bin_splits(items=[item], warehouse=wh)[(item, wh, batch)]["bins"], {b01: 2, b03: 1})
        self.assertEqual(frappe.db.get_value("Bin Location", b01, "current_qty"), 2)
        self.assertEqual(frappe.db.get_value("Bin Location", b03, "current_qty"), 1)

    # ------------------------------------------------------------------
    # R12-G2-06: thẻ kho gộp dòng phiếu tách theo ô, có cột Ô kệ
    # ------------------------------------------------------------------
    def test_06_stock_card_merges_bin_rows(self):
        from supplycore.utils.stock_reports import stock_card
        item, batch, wh, b01, b02, b03 = self._lot_in_bins()
        for b, q in ((b01, -4), (b03, -1)):
            SCStockLedgerEntry.post(item, wh, q, "SC Stock Entry", "QA-R12G2-OUT", batch=batch, bin_location=b,
                                    valuation_rate=1000, voucher_detail_no="QA-R12G2-ROW1")
        rows = [r for r in stock_card(item, wh)["rows"] if r["voucher_no"] == "QA-R12G2-OUT"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["out_qty"], 5)
        c1, c3 = (frappe.db.get_value("Bin Location", b, "bin_code") for b in (b01, b03))
        self.assertEqual(rows[0]["bins"], f"{c1}: 4, {c3}: 1")

    # ------------------------------------------------------------------
    # R12-G2-07: 7 ô ký bị chặn; Tắt mẫu không ghi lịch sử như sửa nội dung, không sinh ảnh xem trước
    # ------------------------------------------------------------------
    def test_07a_seven_signers_blocked(self):
        d = _quick("SC Stock Entry", "R12G2 7 ô ký")
        d["signers"] = [{"title": f"Ký {i}", "name": ""} for i in range(7)]
        with self.assertRaises(frappe.ValidationError):
            api.save_template(json.dumps(d, default=str))

    def test_07b_toggle_history_and_no_preview_job(self):
        if not frappe.db.exists("SC Stock Entry", {}):
            self.skipTest("chưa có phiếu kho")
        d = _quick("SC Stock Entry", "R12G2 tắt mẫu test")
        r = api.save_template(json.dumps(d, default=str))
        # lưu lại bản JSON không chuẩn hóa (khoảng trắng / thiếu khóa) như dữ liệu cũ
        tpl = frappe.get_doc(ptl.DT, r["name"])
        cols = json.loads(tpl.columns)
        frappe.db.set_value(ptl.DT, r["name"], "columns",
                            json.dumps([{"fieldname": c["fieldname"], "label": c["label"]} for c in cols], indent=2))
        enq = []
        with mock.patch.object(frappe, "enqueue", side_effect=lambda *a, **k: enq.append(k.get("job_id"))), \
                mock.patch.object(frappe, "in_test", False, create=True):
            api.set_enabled(r["name"], 0)
        self.assertFalse([j for j in enq if j and "print_format_preview" in str(j)])
        v = frappe.get_all("Version", filters={"ref_doctype": ptl.DT, "docname": r["name"]}, fields=["data"],
                           order_by="creation desc", limit=1)
        changed = [c[0] for c in json.loads(v[0].data).get("changed", [])]
        self.assertEqual(changed, ["enabled"])
        h = api.history(r["name"])[0]
        self.assertEqual(h["action"], "Tắt mẫu")
