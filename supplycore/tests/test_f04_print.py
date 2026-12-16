"""F04 — Biểu mẫu in. bench --site <site> run-tests --module supplycore.tests.test_f04_print"""

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.utils import printing as pr

FORMATS = [("SC Purchase Receipt", "PF-01 Phiếu nhập kho"), ("SC Stock Entry", "PF-02 Phiếu xuất kho"),
           ("SC Stock Entry", "PF-03 Phiếu chuyển kho"), ("SC Dispensing Request", "PF-04 Phiếu lĩnh vật tư"),
           ("SC Purchase Order", "PF-05 Đơn đặt hàng"), ("SC Inventory Count Sheet", "PF-08 Biên bản kiểm kê"),
           ("SC Recall Notice", "PF-13 Phiếu thu hồi"), ("SC Batch", "PF-14 Nhãn lô nội bộ")]


class TestF04Print(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()

    def test_br01_money_in_words(self):
        cases = {
            0: "Không đồng", 5: "Năm đồng", 15: "Mười lăm đồng", 21: "Hai mươi mốt đồng", 44: "Bốn mươi tư đồng",
            105: "Một trăm lẻ năm đồng", 1001: "Một nghìn không trăm lẻ một đồng",
            1005000: "Một triệu không trăm lẻ năm nghìn đồng",
            1234567: "Một triệu hai trăm ba mươi tư nghìn năm trăm sáu mươi bảy đồng",  # AC03
            2000000000: "Hai tỷ đồng", 1000000000000: "Một nghìn tỷ đồng",
            3500000001: "Ba tỷ năm trăm triệu không trăm lẻ một đồng",  # BUG guard: không đọc "không nghìn"
        }
        for n, words in cases.items():
            self.assertEqual(pr.money_in_words_vi(n), words, n)
        self.assertTrue(pr.money_in_words_vi(-12).startswith("Âm mười hai"))

    def test_br02_watermark(self):
        self.assertEqual(pr.watermark(frappe._dict(docstatus=0)), "NHÁP")
        self.assertEqual(pr.watermark(frappe._dict(docstatus=1)), "")
        self.assertEqual(pr.watermark(frappe._dict(docstatus=2)), "ĐÃ HỦY")

    def test_br03_qty_conversion(self):
        item = frappe.get_all("SC Item", filters={"buy_uom": ["is", "set"], "uom_conversion_factor": [">", 1]},
                              fields=["name", "uom", "buy_uom", "uom_conversion_factor"], limit=1)
        if not item or item[0].uom == item[0].buy_uom:
            self.skipTest("Không có vật tư có ĐVT mua khác ĐVT gốc")
        it = item[0]
        text = pr.qty_with_conversion(frappe._dict(item=it.name, uom=it.buy_uom, qty=2))
        self.assertIn(f"2 {it.buy_uom} ({pr.fmt_qty(2 * it.uom_conversion_factor)} {it.uom})", text)

    def test_all_formats_render(self):
        for dt, pf in FORMATS:
            name = frappe.get_all(dt, filters={"docstatus": ["<", 2]}, pluck="name", limit=1, order_by="modified desc")
            if not name:
                continue
            html = frappe.get_print(dt, name[0], pf, no_letterhead=1)
            self.assertIn(name[0] if dt != "SC Batch" else "<svg", html, pf)

    def test_ac02_settings_signer_and_logo(self):
        s = frappe.get_doc("SupplyCore Settings")
        s.hospital_logo = "/files/logo-test.png"
        s.set("signers", [{"chuc_danh": "Thủ kho", "ho_ten": "Nguyễn Văn Kho"}])
        s.flags.ignore_mandatory = True
        s.change_reason = "test in ấn"
        s.save()
        frappe.clear_document_cache("SupplyCore Settings", "SupplyCore Settings")
        name = frappe.get_all("SC Purchase Receipt", filters={"docstatus": ["<", 2]}, pluck="name", limit=1)
        if not name:
            self.skipTest("Không có phiếu nhập")
        html = frappe.get_print("SC Purchase Receipt", name[0], "PF-01 Phiếu nhập kho", no_letterhead=1)
        self.assertIn("Nguyễn Văn Kho", html)
        self.assertIn("/files/logo-test.png", html)

    def test_br05_log_print_comment(self):
        from supplycore.api.print import log_print

        name = frappe.get_all("SC Purchase Order", filters={"docstatus": ["<", 2]}, pluck="name", limit=1)[0]
        log_print("SC Purchase Order", name, "PF-05 Đơn đặt hàng")
        c = frappe.get_all("Comment", filters={"reference_name": name, "comment_type": "Info",
                                               "content": ["like", "Đã in bởi%"]}, pluck="content")
        self.assertTrue(c)

    def test_code128(self):
        svg = pr.code128_svg("LOT-01")
        self.assertTrue(svg.startswith("<svg") and "LOT-01" in svg)
