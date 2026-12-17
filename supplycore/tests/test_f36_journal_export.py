"""F36 — Xuất bút toán cho phần mềm kế toán. bench --site <site> run-tests --module supplycore.tests.test_f36_journal_export"""

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry
from supplycore.utils import journal_export as je
from supplycore.utils import period_lock as pl

F, T = "2001-03-01", "2001-03-31"
REG = "TT 24/2024/TT-BTC"


class TestF36JournalExport(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        pl.clear_cache()
        self._journal("_T-PI-1", 1_000_000, 100_000, "2001-03-05")
        self._journal("_T-PI-2", 500_000, 50_000, "2001-03-20")
        for acc in ("152", "1331", "331"):
            n = frappe.db.get_value("SC Account Mapping", {"regime": REG, "sc_account": acc})
            frappe.db.set_value("SC Account Mapping", n, "confirmed", 1)
        self.closing = self._close()

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        pl.clear_cache()

    def _journal(self, vno, net, vat, date):
        SCGLEntry.post_journal([{"account": "152", "debit": net}, {"account": "1331", "debit": vat},
                                {"account": "331", "credit": net + vat, "party_type": "SC Supplier", "party": "_T NCC F36"}],
                               voucher_type="SC Purchase Invoice", voucher_no=vno, posting_date=date, remarks=f"Mua {vno}")

    def _close(self):
        c = frappe.get_doc({"doctype": "SC Period Closing", "period_type": "Tháng", "from_date": F, "to_date": T}).insert()
        c.submit()
        pl.clear_cache()
        return c

    def _exp(self, **kw):
        d = frappe.get_doc(dict({"doctype": "SC Journal Export", "from_date": F, "to_date": T, "regime": REG, "format": "CSV",
                                 "grouping": "Theo chứng từ"}, **kw)).insert()
        return d

    def _file_rows(self, d):
        import csv, io
        content = frappe.get_doc("File", {"file_url": d.file}).get_content()
        text = content.decode("utf-8-sig") if isinstance(content, bytes) else content.lstrip("\ufeff")
        return list(csv.reader(io.StringIO(text)))

    def test_ac01_locked_period_balanced(self):
        d = self._exp()
        d.submit()
        d.reload()
        self.assertEqual(d.status, "Đã xuất")
        self.assertEqual(d.total_debit, 1_650_000)
        self.assertEqual(d.total_debit, d.total_credit)
        gl = frappe.db.sql("SELECT SUM(debit) FROM `tabSC GL Entry` WHERE is_cancelled = 0 AND posting_date BETWEEN %s AND %s", (F, T))[0][0]
        self.assertEqual(d.total_debit, gl)
        rows = self._file_rows(d)
        self.assertEqual(rows[0], je.COLUMNS)
        self.assertEqual(sum(float(r[8]) for r in rows[1:]), sum(float(r[9]) for r in rows[1:]))
        self.assertEqual(frappe.db.count("SC GL Entry", {"sc_journal_export": d.name}), 6)

    def test_e1_missing_and_unconfirmed_mapping(self):
        frappe.db.delete("SC Account Mapping", {"regime": REG, "sc_account": "1331"})
        n = frappe.db.get_value("SC Account Mapping", {"regime": REG, "sc_account": "152"})
        frappe.db.set_value("SC Account Mapping", n, "confirmed", 0)
        d = self._exp()
        res = d.precheck()
        self.assertFalse(res["ok"])
        self.assertEqual(res["missing"], ["1331"])
        self.assertEqual(res["unconfirmed"], ["152"])
        with self.assertRaises(frappe.ValidationError):
            d.submit()

    def test_br02_unlocked_period_only_provisional(self):
        self.closing.reopen("kiểm tra")
        d = self._exp()
        self.assertFalse(d.precheck()["ok"])
        t = self._exp(export_type="Tạm")
        t.submit()
        self.assertEqual(frappe.db.count("SC GL Entry", {"sc_journal_export": t.name}), 0)
        self.assertIn("XUẤT TẠM", self._file_rows(t.reload() or t)[0][0])

    def test_ac02_reexport_only_copy(self):
        d = self._exp()
        d.submit()
        again = self._exp()
        res = again.precheck()
        self.assertFalse(res["ok"])
        self.assertIn("Bản sao", " ".join(res["messages"]))
        cp = self._exp(export_type="Bản sao")
        cp.submit()
        cp.reload()
        self.assertEqual(cp.original_export, d.name)
        self.assertIn("BAN-SAO", cp.file)
        self.assertEqual(self._file_rows(cp)[0], ["BẢN SAO"])
        self.assertEqual(cp.total_debit, d.reload().total_debit)
        self.assertEqual(frappe.db.count("SC GL Entry", {"sc_journal_export": d.name}), 6)  # BR03 không đổi

    def test_e2_supplement_only_delta(self):
        d = self._exp()
        d.submit()
        self.closing.reopen("sửa hóa đơn")
        SCGLEntry.cancel_voucher("SC Purchase Invoice", "_T-PI-2")
        self._journal("_T-PI-3", 200_000, 20_000, "2001-03-25")
        self.closing.reload()
        self.closing.relock()
        pl.clear_cache()
        res = self._exp().precheck()
        self.assertIn("Bổ sung", " ".join(res["messages"]))
        s = self._exp(export_type="Bổ sung")
        s.submit()
        s.reload()
        self.assertEqual(s.entry_count, 6)  # 3 dòng mới + 3 dòng đảo
        self.assertEqual(s.total_debit, s.total_credit)
        self.assertEqual(s.total_debit, 220_000 + 550_000)
        rows = self._file_rows(s)
        self.assertTrue(any(r[1] == "_T-PI-2-DAO" for r in rows[1:]))
        self.assertEqual(frappe.db.count("SC GL Entry", {"sc_journal_reversal": s.name}), 3)
        self.assertFalse(self._exp(export_type="Bổ sung").precheck()["ok"])  # không còn gì để bổ sung

    def test_grouping_period_and_xlsx_xml(self):
        d = self._exp(grouping="Tổng hợp theo kỳ", format="Excel")
        d.submit()
        d.reload()
        self.assertEqual(d.line_count, 3)
        self.assertTrue(d.file.endswith(".xlsx"))
        x = self._exp(export_type="Bản sao", format="XML", grouping="Tổng hợp theo ngày")
        x.submit()
        x.reload()
        self.assertEqual(x.line_count, 6)
        self.assertIn(b"<but_toan", frappe.get_doc("File", {"file_url": x.file}).get_content() if isinstance(
            frappe.get_doc("File", {"file_url": x.file}).get_content(), bytes) else frappe.get_doc("File", {"file_url": x.file}).get_content().encode())

    def test_cancel_unmarks(self):
        d = self._exp()
        d.submit()
        d.cancel()
        self.assertEqual(frappe.db.count("SC GL Entry", {"sc_journal_export": d.name}), 0)
        self.assertTrue(self._exp().precheck()["ok"])

    def test_mapping_edit_resets_confirmation_and_dimension(self):
        n = frappe.db.get_value("SC Account Mapping", {"regime": REG, "sc_account": "152"})
        m = frappe.get_doc("SC Account Mapping", n)
        m.external_account_code = "1521"
        m.save()
        self.assertEqual(m.confirmed, 0)
        self.assertEqual(je.parse_dimension_rules("khoa:Khoa Nội=NOI\n# ghi chú"), {("khoa", "Khoa Nội"): "NOI"})
        m.dimension_rules = "sai dạng"
        with self.assertRaises(frappe.ValidationError):
            m.save()


class TestUxV31Provisional(TestF36JournalExport):
    """UX-V31-02: ánh xạ chưa được KTT xác nhận chỉ chặn bản Chính thức / Bổ sung, bản Tạm vẫn xuất (có cảnh báo)."""

    def test_unconfirmed_only_blocks_official(self):
        n = frappe.db.get_value("SC Account Mapping", {"regime": REG, "sc_account": "152"})
        frappe.db.set_value("SC Account Mapping", n, "confirmed", 0)
        t = self._exp(export_type="Tạm")
        res = t.precheck()
        self.assertTrue(res["ok"])
        self.assertTrue(any("Kế toán trưởng" in m for m in res["messages"]))
