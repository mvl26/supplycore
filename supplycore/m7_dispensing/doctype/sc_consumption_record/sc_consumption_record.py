"""SC Consumption Record."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCConsumptionRecord(Document):
    def validate(self):
        from supplycore.utils.his_consumption import validate_record
        validate_record(self)

    def before_submit(self):
        if not (self.item and self.warehouse):
            frappe.throw(frappe._("Chưa ánh xạ được vật tư / kho — sửa ánh xạ rồi bấm Xử lý lại"), title="F31-E1")

    def on_submit(self):
        from supplycore.utils.his_consumption import post_stock
        post_stock(self)

    def on_cancel(self):
        from supplycore.utils.his_consumption import reverse_stock
        reverse_stock(self)

    @frappe.whitelist()
    def retry(self):
        """E1/E2: xử lý lại sau khi sửa ánh xạ / bù tồn."""
        self.check_permission("write")  # UX-R3-G4-05: vai chỉ đọc (BHYT) không chạy bước xử lý
        from supplycore.utils.his_consumption import process
        return process(self, manual=True)
