"""Retest lượt 11 nhóm G4: kết quả nhập tệp HIS từng dòng + nhật ký tra lại, KB phân bổ giấy báo nợ, trợ lý tra HĐĐT ghi nhận
chênh lệch (thời điểm + mốc quy tắc KTT), nhãn / diễn giải R-01, chữ link khớp đích, phạm vi hàng chờ HIS, người nhận ToDo theo vai.
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_r11g4"""

import os
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, now_datetime

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(APP)
FRONT = os.path.join(ROOT, "frontend", "src")


def _read(*p):
    return open(os.path.join(*p), encoding="utf-8").read()


class TestUxR11G4(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ------------------------------------------------------------------ R11-G4-01
    def _his_setup(self):
        from supplycore.utils import his_consumption as hc
        src = frappe.get_doc({"doctype": "SC Integration Source", "source_code": "_R11G4-HIS", "source_name": "HIS R11G4",
                              "enabled": 1, "api_token": "r11g4-token"}).insert(ignore_permissions=True).name
        wh = frappe.db.get_value("SC Warehouse", {"is_group": 0, "disabled": 0}, "name")
        if not wh:
            self.skipTest("không có kho")
        frappe.get_doc({"doctype": "SC HIS Warehouse Map", "his_warehouse_name": "_R11G4-KD", "warehouse": wh}).insert(
            ignore_permissions=True)
        return hc, src, wh

    def test_r11g4_01_import_rejected_rows_and_history(self):
        hc, src, wh = self._his_setup()
        csv_text = ("his_record_id,encounter_id,warehouse_code,item_code,qty,consumed_on\n"
                    f"R11G4-F1,LK-1,_R11G4-KD,VT-X,1,{now_datetime()}\n"
                    f"R11G4-F2,LK-2,_R11G4-KD,VT-Y,1,{add_days(now_datetime(), -30)}\n")
        f = frappe.get_doc({"doctype": "File", "file_name": "_r11g4_his.csv", "is_private": 1,
                            "content": csv_text.encode()}).insert(ignore_permissions=True)
        with mock.patch.object(hc, "_his_guard", return_value=False), \
                mock.patch("supplycore.utils.scope.allowed_warehouses", return_value=["__kho_khac__"]):
            out = hc.import_file(f.file_url, src)
        self.assertEqual(out["summary"].get("Không hợp lệ"), 2)
        self.assertNotIn("INVALID", out["summary"])
        self.assertEqual(out["rejected_count"], 2)
        r1, r2 = out["rejected"]
        self.assertEqual((r1["row"], r1["his_record_id"], r1["item_code"], r1["warehouse_code"]), (2, "R11G4-F1", "VT-X", "_R11G4-KD"))
        self.assertEqual(r1["status_label"], "Không hợp lệ")
        self.assertIn("ngoài phạm vi được giao", r1["message"])
        self.assertEqual(r2["row"], 3)
        # nhật ký tích hợp giữ danh sách dòng bị từ chối, người nhập tra lại được
        with mock.patch.object(hc, "_his_guard", return_value=False):
            hist = hc.import_history()
        h = next(x for x in hist if x.his_source == src)
        self.assertEqual(h["file"], f.file_url.rsplit("/", 1)[-1])
        self.assertEqual(h.error_count, 2)
        self.assertTrue(any("Dòng 2" in ln and "R11G4-F1" in ln and "ngoài phạm vi" in ln for ln in h["rejected_lines"]))
        # người khác (không phải HIS_ADMIN) không thấy lần nhập của người này
        frappe.set_user("Guest")
        with mock.patch.object(hc, "_his_guard", return_value=False):
            self.assertFalse([x for x in hc.import_history() if x.his_source == src])
        frappe.set_user("Administrator")
        vue = _read(FRONT, "pages", "HisConsumption.vue")
        self.assertIn("importResult.rejected", vue)
        self.assertIn("import_history", vue)
        self.assertIn("từ chối", vue)

    # ------------------------------------------------------------------ R11-G4-06
    def test_r11g4_06_queue_scope_hides_unmapped(self):
        hc, src, wh = self._his_setup()
        # bản ghi lỗi ánh xạ, chưa có kho, do tài khoản khác (tích hợp) nhập
        no_wh = hc.ingest(frappe.get_doc("SC Integration Source", src),
                          {"his_record_id": "R11G4-Q1", "encounter_id": "LK-Q1", "warehouse_code": "_chua_anh_xa_",
                           "item_code": "_none_", "qty": 1})
        self.assertEqual(no_wh["status"], hc.MAP_ERR)
        in_wh = hc.ingest(frappe.get_doc("SC Integration Source", src),
                          {"his_record_id": "R11G4-Q2", "encounter_id": "LK-Q2", "warehouse_code": "_R11G4-KD",
                           "item_code": "_none_", "qty": 1})
        self.assertEqual(in_wh["status"], hc.MAP_ERR)
        user = "r11g4.khoa@example.com"
        with mock.patch.object(hc, "_is_his_admin", return_value=False), \
                mock.patch("supplycore.utils.scope.expired_scope_query", return_value=""), \
                mock.patch("supplycore.utils.scope.allowed_warehouses", return_value=[wh]), \
                mock.patch("supplycore.utils.scope.allowed_departments", return_value=None):
            cond = hc.consumption_query(user)
            names = frappe.db.sql_list(f"SELECT name FROM `tabSC Consumption Record` WHERE his_source = %s AND {cond}", src)
            self.assertIn(in_wh["name"], names)
            self.assertNotIn(no_wh["name"], names)
            d1, d2 = frappe.get_doc(hc.VOUCHER, no_wh["name"]), frappe.get_doc(hc.VOUCHER, in_wh["name"])
            self.assertFalse(hc.consumption_has_permission(d1, "read", user))
            self.assertTrue(hc.consumption_has_permission(d2, "read", user))
            # chính người nhập vẫn thấy bản ghi chưa có kho của mình
            frappe.db.set_value(hc.VOUCHER, d1.name, "owner", user, update_modified=False)
            d1.reload()
            self.assertTrue(hc.consumption_has_permission(d1, "read", user))
        # HIS_ADMIN không bị giới hạn
        with mock.patch.object(hc, "_is_his_admin", return_value=True), \
                mock.patch("supplycore.utils.scope.expired_scope_query", return_value=""):
            self.assertEqual(hc.consumption_query(user), "")
        hooks = frappe.get_hooks("permission_query_conditions").get("SC Consumption Record")
        self.assertIn("supplycore.utils.his_consumption.consumption_query", hooks)

    # ------------------------------------------------------------------ R11-G4-02
    def test_r11g4_02_kb_debit_note_rule(self):
        kbdoc = _read(ROOT, "docs", "kb", "huong-dan-bao-cao-chi-phi-khoa-va-giay-bao-no.md")
        sec = kbdoc[kbdoc.index("## Phân bổ giấy báo nợ"):]
        self.assertIn("Hóa đơn gốc", sec)
        self.assertIn("cùng hợp đồng", sec)
        self.assertIn("Giấy báo nợ cấn trừ", sec)
        self.assertNotIn("không chọn được", sec.split("**Ba chỗ")[0])
        self.assertNotIn("của NCC đó, hóa đơn đến hạn trước trừ trước", sec)
        self.assertIn("hóa đơn gốc", _read(ROOT, "docs", "_manual_build", "content", "38_m8.dsl"))
        from supplycore.assistant import kb
        hits = kb.search("giấy báo nợ cấn trừ hóa đơn gốc cùng hợp đồng đề nghị thanh toán", 6)
        self.assertTrue(any("Hóa đơn gốc" in h["text"] or "hóa đơn gốc" in h["text"] for h in hits))

    # ------------------------------------------------------------------ R11-G4-03
    def _inbox(self, no, decided_by, decision, modified):
        d = frappe.get_doc({"doctype": "SC E-Invoice Inbox", "source": "Tải lên", "status": "Đã tạo hóa đơn",
                            "invoice_template": "1", "invoice_series": "C26TR", "invoice_no": no, "seller_name": "NCC R11G4",
                            "invoice_date": "2026-12-01", "decision": decision, "decided_by": decided_by,
                            "decision_note": "R11G4"})
        d.name = f"R11G4-HDDT-{no}"
        d.db_insert()
        frappe.db.set_value("SC E-Invoice Inbox", d.name, "modified", modified, update_modified=False)
        return d.name

    def test_r11g4_03_einvoice_decisions_tool(self):
        from supplycore.assistant import tools
        from supplycore.utils.einvoice import ktt_only_ack_since
        since = ktt_only_ack_since()
        before = self._inbox("R11G4-1", "Administrator", "Ghi nhận có duyệt KTT", since - frappe.utils.datetime.timedelta(hours=2))
        after = self._inbox("R11G4-2", "Administrator", "Ghi nhận có duyệt KTT", since + frappe.utils.datetime.timedelta(hours=2))
        res = tools.einvoice_decisions({"from_date": str(add_days(since.date(), -1)), "to_date": str(add_days(since.date(), 1)),
                                        "decision": "Ghi nhận có duyệt KTT"})
        rows = {r["hddt"]: r for r in res["rows"]}
        self.assertIn(before, rows)
        self.assertIn(after, rows)
        self.assertTrue(rows[before]["truoc_khi_ap_quy_tac_chi_KTT"])
        self.assertFalse(rows[after]["truoc_khi_ap_quy_tac_chi_KTT"])
        self.assertRegex(rows[before]["thoi_diem_xu_ly"], r"^\d{2}/\d{2}/\d{4} \d{2}:\d{2}$")
        self.assertGreaterEqual(res["tong_so"], 2)
        self.assertIn("không phải vi phạm", res["quy_tac"])
        self.assertIn(since.strftime("%d/%m/%Y"), res["quy_tac"])
        # find_documents: báo rõ khi danh sách bị cắt + gợi ý công cụ HĐĐT
        import json
        out = json.loads(tools.run_read_tool("find_documents", {"doctype": "SC E-Invoice Inbox",
                                                                "filters": {"seller_name": "NCC R11G4"}, "limit": 1}))
        self.assertEqual(out["total_matching"], 2)
        self.assertIn("Chỉ lấy 1 / 2", out["note"])
        self.assertIn("einvoice_decisions", out["hint"])
        self.assertIn("einvoice_decisions", {t["name"] for t in tools.TOOLS})
        self.assertIn("mốc bắt đầu quy tắc", _read(APP, "assistant", "agent.py"))

    # ------------------------------------------------------------------ R11-G4-04
    def test_r11g4_04_stock_card_labels(self):
        from supplycore.utils import his_consumption as hc
        from supplycore.utils import stock_reports as sr
        self.assertEqual(sr.voucher_label("SC Consumption Record"), "Tiêu hao HIS")
        self.assertEqual(sr.voucher_label("SC Purchase Receipt"), "Phiếu nhập")
        self.assertFalse(sr.voucher_label("SC Dispensing Request").startswith("SC "))
        r = frappe._dict(purpose="Dispensing Request SC-DR-2026-00001", remarks=None, voucher_type="SC Stock Entry")
        self.assertEqual(sr._describe(r), "Yêu cầu cấp phát SC-DR-2026-00001")
        r = frappe._dict(purpose=None, remarks="HIS HIS lượt LK261", voucher_type="SC Consumption Record")
        self.assertEqual(sr._describe(r), "HIS lượt LK261")
        r = frappe._dict(purpose=None, remarks="HIS BV1 lượt LK9", voucher_type="SC Consumption Record")
        self.assertEqual(sr._describe(r), "HIS BV1 lượt LK9")
        self.assertEqual(hc.his_remark("HIS-TEST", "X1"), "HIS-TEST lượt X1")
        self.assertEqual(sr._describe(frappe._dict(purpose="Material Issue", remarks=None, voucher_type="SC Stock Entry")), "Xuất kho")

    # ------------------------------------------------------------------ R11-G4-05
    def test_r11g4_05_link_label_matches_target(self):
        from supplycore.assistant import links
        self.assertEqual(links.doctype_of_code("SC-TR-2026-06906"), "SC Transfer Request")
        self.assertEqual(links.doctype_of_code("BBKN-2026-0027"), "SC Receiving Inspection Record")
        self.assertIsNone(links.doctype_of_code("VTTH-SYR-5ML-202906-002"))
        wrong = "Xem [SC-TR-2026-06906](/supplycore/doc/SC%20Alert/SC-ALR-2026-00007548) ngay"
        real_exists = frappe.db.exists
        with mock.patch.object(frappe.db, "exists", side_effect=lambda dt, n=None, *a, **k:
                               True if (dt, n) == ("SC Transfer Request", "SC-TR-2026-06906") else real_exists(dt, n, *a, **k)):
            self.assertEqual(links.normalize_md_links(wrong),
                             "Xem [SC-TR-2026-06906](/supplycore/doc/SC%20Transfer%20Request/SC-TR-2026-06906) ngay")
        with mock.patch.object(frappe.db, "exists", side_effect=lambda dt, n=None, *a, **k:
                               False if dt == "SC Transfer Request" else real_exists(dt, n, *a, **k)):
            self.assertEqual(links.normalize_md_links(wrong), "Xem SC-TR-2026-06906 ngay")
        ok = "[Cảnh báo SC-ALR-2026-00007548 (SC-TR-2026-06906)](/supplycore/doc/SC%20Alert/SC-ALR-2026-00007548)"
        self.assertEqual(links.normalize_md_links(ok), ok)
        screen = "[Lịch thanh toán](/supplycore/payment-schedule)"
        self.assertEqual(links.normalize_md_links(screen), screen)
        self.assertIn("Chữ của link phải đúng chứng từ", _read(APP, "assistant", "agent.py"))

    # ------------------------------------------------------------------ HDND-D-15
    def test_hdnd_d15_role_recipients(self):
        from supplycore.utils import assign
        with mock.patch.object(assign, "role_holders", return_value=["a@x", "b@x", "c@x"]), \
                mock.patch("supplycore.utils.backdate_post.ktt_recipients", side_effect=lambda us: [u for u in us if u == "b@x"] or us):
            self.assertEqual(assign.role_recipients("SupplyCore Manager"), ["b@x"])
            self.assertEqual(assign.role_recipients("SupplyCore Manager", exclude="b@x"), ["a@x", "c@x"])
            self.assertEqual(assign.role_recipients("SupplyCore Manager", exclude="b@x", limit=1), ["a@x"])
        holders = assign.role_holders(["SupplyCore Manager"])
        self.assertNotIn("Administrator", holders)
        for path, needle in ((("utils", "supplier_docs.py"), "role_recipients("),
                             (("supplycore", "doctype", "sc_purchase_receipt", "sc_purchase_receipt.py"), "role_recipients("),
                             (("m9_stocktake", "doctype", "sc_stock_reconciliation", "sc_stock_reconciliation.py"), "configured_only("),
                             (("utils", "contract_amendment.py"), "role_recipients("),
                             (("utils", "stock_count.py"), "role_recipients(")):
            self.assertIn(needle, _read(APP, *path), path)
