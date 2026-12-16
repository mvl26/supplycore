"""UX vòng 15 — phụ lục hợp đồng (F16), khóa sửa sau khi trình duyệt (F03), lô đã trừ của tiêu hao HIS (F31).
bench --site <site> run-tests --module supplycore.tests.test_ux_v15"""

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.tests import test_f16_contract_amendment as f16
from supplycore.utils import approval as eng
from supplycore.utils import contract_amendment as ca


class TestUxV15(FrappeTestCase):
    setUp = f16.TestF16ContractAmendment.setUp
    tearDown = f16.TestF16ContractAmendment.tearDown

    def _draft(self, typ):
        return frappe.get_doc("SC Contract Amendment", ca.make_amendment(self.fc.name, typ, "PL-V15", "test"))

    def test_v15_01_price_change_from_dialog(self):
        """Lập từ hợp đồng: lưới điền sẵn, nháp lưu được khi chưa nhập giá mới; nhập giá rồi trình duyệt."""
        d = self._draft("Đổi giá")
        self.assertEqual(len(d.lines), 2)
        self.assertEqual(d.lines[0].old_value, 10000)
        d.lines[0].new_value = 9500
        d.save()
        eng.start(d)
        d.reload()
        self.assertEqual(len(d.lines), 1)  # dòng không đổi bị bỏ khi trình
        self.assertEqual(d.lines[0].new_value, 9500)

    def test_v15_01_option_and_empty(self):
        d = self._draft("Tùy chọn mua thêm")
        with self.assertRaisesRegex(frappe.ValidationError, "Chưa có dòng nào thay đổi"):
            d.submit()
        d.reload()
        d.lines[0].new_value = 10
        d.save()
        d.submit()
        self.assertEqual(d.docstatus, 1)

    def test_v15_01_preview_lines(self):
        out = ca.preview_lines(self.fc.name, "Đổi số lượng")["lines"]
        self.assertEqual([l["old_value"] for l in out], [100, 100])
        self.assertEqual(ca.preview_lines(self.fc.name, "Gia hạn")["lines"], [])

    def test_v15_02_locked_after_submit_for_approval(self):
        d = self._draft("Đổi giá")
        d.lines[0].new_value = 9000
        d.save()
        eng.start(d)
        d.reload()
        self.assertEqual(d.approval_status, eng.PENDING)
        d.lines[0].new_value = 8000
        d.flags.sc_ui_edit = True
        with self.assertRaisesRegex(frappe.ValidationError, "Rút lại để sửa"):
            d.save()
        d.reload()
        self.assertTrue(eng.summary(d)["can_withdraw"])
        eng.withdraw(d)
        d.reload()
        self.assertEqual(d.approval_status, eng.DRAFT)
        d.lines[0].new_value = 8000
        d.flags.sc_ui_edit = True
        d.save()  # về nháp thì sửa được
        self.assertEqual(d.lines[0].new_value, 8000)

    def test_v15_04_batch_summary(self):
        from supplycore.utils.his_consumption import batch_summary
        self.assertEqual(batch_summary([("LOT-A", 4), (None, 2)]), "LOT-A × 4; Không lô (tồn nhập trước khi quản lý lô) × 2")
