"""SC Alert — alert log + actionable workflow.

Mỗi alert có thể trigger 1 hành động cụ thể tuỳ alert_type:
- expiring_batch  → SE Material Transfer sang kho Biệt trữ của từng kho đang giữ lô (HDND-C-05)
- low_stock       → SC Material Request draft (refill)
- overdue_payment → SC Payment Entry draft (auto-fill từ PI)

Sau action: action_taken=1, action_doctype/name link đến doc đã tạo,
resolved=1, resolution_action='Acted Upon'.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now, today, flt, add_days


# Quarantine warehouse — đọc từ Settings hoặc fallback
DEFAULT_QUARANTINE_WAREHOUSE = "Kho Cách ly QC"


SEVERITY_RANK = {"Info": 0, "Warning": 1, "Critical": 2}


def _recipients(text):
    return [u.strip() for u in (text or "").replace("\n", ",").split(",") if u.strip()]


SNOOZE_MAX_HOURS = 720


def _dt_label(doctype):
    """HDND-A-08: tên loại chứng từ tiếng Việt trong câu báo (Yêu cầu vật tư…), không "SC Material Request"."""
    from supplycore.api.frontend import _dt_vi
    return _dt_vi(doctype) if doctype else ""


class SCAlert(Document):
    def _ensure_open(self):
        if self.resolved:
            frappe.throw(_("Cảnh báo đã đóng — không thực hiện thêm thao tác"))


    # UX-B05: một cảnh báo đang mở cho một đối tượng. Nơi tạo cảnh báo thường insert một bản cho mỗi
    # người nhận → gộp vào cảnh báo cũ (thêm người nhận, nâng mức độ, cập nhật nội dung) thay vì thêm thẻ.
    def insert(self, *args, **kwargs):
        dup = None if self.flags.ignore_dedup or self.original_alert else self._open_duplicate()
        if not dup:
            self.sc_recipients = ", ".join(dict.fromkeys(_recipients(self.sc_recipients) + ([self.assigned_to] if self.assigned_to else [])))
            return super().insert(*args, **kwargs)
        cur = frappe.db.get_value("SC Alert", dup, ["sc_recipients", "assigned_to", "severity", "message"], as_dict=True)
        users = list(dict.fromkeys(_recipients(cur.sc_recipients) + ([cur.assigned_to] if cur.assigned_to else [])
                                   + ([self.assigned_to] if self.assigned_to else [])))
        upd = {"sc_recipients": ", ".join(users)}
        if not cur.assigned_to and users:
            upd["assigned_to"] = users[0]
        if SEVERITY_RANK.get(self.severity, 0) > SEVERITY_RANK.get(cur.severity, 0):
            upd["severity"] = self.severity
        if self.message and self.message not in (cur.message or ""):
            upd["message"] = ((cur.message + "\n") if cur.message else "") + self.message
        frappe.db.set_value("SC Alert", dup, upd, update_modified=False)
        return frappe.get_doc("SC Alert", dup)

    def _open_duplicate(self):
        if not self.alert_type:
            return None
        f = {"alert_type": self.alert_type, "resolved": 0, "original_alert": ["is", "not set"]}
        if self.reference_doctype and self.reference_name:
            f.update(reference_doctype=self.reference_doctype, reference_name=self.reference_name)
        elif not self.title:
            return None
        if self.title:  # cùng đối tượng nhưng sự việc khác (tiêu đề khác) vẫn là cảnh báo riêng
            f["title"] = self.title
        return frappe.db.get_value("SC Alert", f, "name", order_by="creation asc")

    def validate(self):
        if self.resolved and not self.resolved_by:
            self.resolved_by = frappe.session.user
            self.resolved_at = now()

    # ==================================================================
    # UC-34 step 5: mark resolved + ghi chú
    # ==================================================================
    @frappe.whitelist()
    def mark_resolved(self, action: str = "Acknowledged", remarks: str = None):
        """Đánh dấu alert đã xử lý kèm ghi chú hành động."""
        self._need_act()  # UX-R5-G4-01: vai nghiệp vụ xử lý được cảnh báo của mình; vai chỉ xem bị chặn
        if self.resolved:
            frappe.throw(_("Cảnh báo đã được xử lý"))
        if action not in ("Acknowledged", "Acted Upon", "Dismissed", "Escalated"):
            action = "Acknowledged"
        if action == "Dismissed" and not (remarks or "").strip():  # UX-D5-09
            frappe.throw(_("Bỏ qua cảnh báo phải ghi lý do trong ô Ghi chú"))
        new_remarks = self.remarks or ""
        if remarks:
            new_remarks = (new_remarks + f"\n[{now()}] {remarks}").strip()
        self.db_set({
            "resolved": 1,
            "resolution_action": action,
            "resolved_by": frappe.session.user
                if frappe.session.user not in (None, "", "Guest") else "Administrator",
            "resolved_at": now(),
            "remarks": new_remarks,
        })
        return {"resolved": True, "resolution_action": action}

    # ==================================================================
    # UC-34 5a: snooze với lý do
    # ==================================================================
    @frappe.whitelist()
    def snooze_alert(self, hours, reason: str = None):
        """Tạm ẩn alert X giờ kèm lý do."""
        self._need_act()  # UX-R5-G4-01: vai nghiệp vụ xử lý được cảnh báo của mình; vai chỉ xem bị chặn
        if self.resolved:
            frappe.throw(_("Cảnh báo đã xử lý — không tạm ẩn được"))
        try:
            hrs = int(hours)
        except (TypeError, ValueError):
            hrs = 0
        if hrs <= 0:
            frappe.throw(_("Hours phải > 0 (Mã: SC-E-ALERT-SNOOZE-HOURS)"))
        if hrs > SNOOZE_MAX_HOURS:  # UX-D5-09: tạm ẩn tối đa 30 ngày
            frappe.throw(_("Tạm ẩn tối đa {0} giờ (30 ngày)").format(SNOOZE_MAX_HOURS))
        if not (reason or "").strip():
            frappe.throw(_("Nhập lý do tạm ẩn"))
        snooze_until = frappe.utils.add_to_date(now(), hours=hrs)
        self.db_set({
            "snooze_until": snooze_until,
            "snooze_reason": (reason or "(không lý do)")[:280],
        })
        return {"snooze_until": str(snooze_until), "hours": hrs}

    # ==================================================================
    # UC-34 4a: assign cho user khác
    # ==================================================================
    @frappe.whitelist()
    def assign_alert(self, user: str, note: str = None):
        self._need_act()  # UX-R5-G4-01: vai nghiệp vụ xử lý được cảnh báo của mình; vai chỉ xem bị chặn
        if not user or not frappe.db.exists("User", user):
            frappe.throw(_(
                "User {0} không tồn tại (Mã: SC-E-ALERT-NO-USER)"
            ).format(user))
        if not frappe.db.get_value("User", user, "enabled"):  # UX-D5-09
            frappe.throw(_("Tài khoản {0} đã bị vô hiệu hóa — chọn người khác").format(user))
        if not frappe.has_permission("SC Alert", "read", user=user):
            frappe.throw(_("{0} không có quyền xem cảnh báo — chọn người khác").format(user))
        if self.resolved:
            frappe.throw(_("Cảnh báo đã được xử lý"))
        self.db_set("assigned_to", user)
        # Tạo Frappe ToDo (built-in assignment)
        try:
            # UX-R7-R6-G4-05: assign_to.add kiểm quyền đọc của NGƯỜI GIAO sau khi assigned_to đã đổi → mất quyền → msgprint
            # "Không thuộc phạm vi được giao" (toast đỏ) và ToDo không được tạo. Quyền đã kiểm ở _need_act → bỏ kiểm lại.
            from frappe.desk.form.assign_to import _add as _assign_add
            _assign_add({
                "assign_to": [user],
                "doctype": "SC Alert",
                "name": self.name,
                "description": f"Alert {self.title}\n{note or ''}",
            }, ignore_permissions=True)
        except Exception:
            pass
        # UX-R6-R6-G4-05: người giao có thể mất quyền xem sau khi giao → SPA quay về danh sách thay vì tải lại (tránh lỗi quyền)
        self.reload()
        return {"assigned_to": user, "assigned_to_name": frappe.utils.get_fullname(user),
                "can_read": 1 if frappe.has_permission("SC Alert", "read", doc=self) else 0}

    # ==================================================================
    # UC-34 step 4 actions
    # ==================================================================
    def _need_act(self):
        """UX-R5-G4-01: thao tác (xử lý / tạm ẩn / phân công / hành động) khi người dùng xem được cảnh báo theo phạm vi
        (alert_scope: giao cho mình, gửi cho mình hoặc thuộc nghiệp vụ vai mình) VÀ có vai nghiệp vụ được xử lý cảnh báo.
        Vai chỉ xem (Kiểm soát nội bộ, BHYT, Khoa, Tích hợp) bị chặn. Không đổi DocPerm / alert_scope."""
        user = frappe.session.user
        roles = set(frappe.get_roles(user))
        if user == "Administrator" or "System Manager" in roles:
            return
        from supplycore.utils.alert_scope import ROLE_DOCTYPES
        act_roles = (set(ROLE_DOCTYPES) - {"BHYT Officer"}) | {"SupplyCore Manager", "SupplyCore Executive"}
        if not (roles & act_roles) or not frappe.has_permission("SC Alert", "read", doc=self):
            frappe.throw(_("Vai trò của anh/chị chỉ được xem cảnh báo — không thực hiện được thao tác này"),
                         frappe.PermissionError, title=_("Không có quyền"))

    def _need(self, doctype=None):
        """UX-R3-G4-04: hành động trên cảnh báo cần quyền ghi cảnh báo; tạo chứng từ cần quyền tạo chứng từ đó."""
        if frappe.session.user == "Administrator":
            return
        self._need_act()  # UX-R5-G4-01: thay need_write (alert_scope chỉ cho QL/GĐ ghi) → vai nghiệp vụ bị chặn oan
        if doctype and not frappe.has_permission(doctype, "create"):
            frappe.throw(_("Vai trò của anh/chị không được tạo {0} từ cảnh báo").format(_(doctype)), frappe.PermissionError)

    @frappe.whitelist()  # UX-R4-G4-01: decorator bị tách khỏi hàm khi chèn _need
    def action_create_purchase_order(self, warehouse: str | None = None):
        self._ensure_open()  # UX-D5-09: không thao tác trên cảnh báo đã đóng
        self._need("SC Purchase Order")  # UX-R3-G4-04: vai chỉ đọc (BHYT / Khoa) không chạy hành động tạo chứng từ
        """Tạo SC Purchase Order draft khi alert là low_stock có MR linked."""
        if self.alert_type != "low_stock":
            frappe.throw(_("Chỉ lập đơn mua khẩn từ cảnh báo tồn thấp"))
        if self.action_taken and self.action_doctype != "SC Material Request":
            frappe.throw(_("Cảnh báo đã được xử lý bằng {0} {1}").format(
                _dt_label(self.action_doctype), self.action_name))
        item_code = self.reference_name
        # UX-R5-G4-02: trường đúng là default_supplier (preferred_supplier không tồn tại → lỗi SQL); không lấy bừa NCC bất kỳ
        supplier = frappe.db.get_value("SC Item", item_code, "default_supplier") if item_code else None
        # UX-R10-FIX: như màn Gộp đặt hàng (po_dispatch._suggest) — chọn hợp đồng CÒN ĐỦ khối lượng cho SL cần đặt, không gắn
        # hợp đồng hết / gần hết khối lượng khi vật tư còn hợp đồng khác (trước: NCC theo HĐ hết hạn muộn nhất, bỏ qua SL còn)
        need = self._urgent_qty(item_code)
        fc = None
        if not supplier and item_code:
            from supplycore.utils.po_dispatch import _suggest
            supplier, fc = _suggest(item_code, need)
        if not supplier and item_code:  # NCC của hợp đồng khung đang hiệu lực có vật tư, rồi NCC đơn mua gần nhất
            from supplycore.utils.contract_rows import match_sql  # F39: mã cỡ của dòng hợp đồng
            r = frappe.db.sql(f"""SELECT fc.supplier FROM `tabFramework Contract` fc JOIN `tabFC Item` i ON i.parent = fc.name
                WHERE {match_sql("i")} AND fc.docstatus = 1 AND fc.status = 'Active' AND IFNULL(fc.valid_to, '2999-12-31') >= CURDATE()
                ORDER BY fc.valid_to DESC LIMIT 1""", {"item": item_code}) or frappe.db.sql("""SELECT po.supplier
                FROM `tabSC Purchase Order` po JOIN `tabSC Purchase Order Item` i ON i.parent = po.name
                WHERE i.item = %s AND po.docstatus = 1 ORDER BY po.transaction_date DESC, po.creation DESC LIMIT 1""", item_code)
            supplier = r[0][0] if r else None
        if not supplier:
            frappe.throw(_("Vật tư chưa có NCC mặc định, hợp đồng khung hay đơn mua trước — không lập được đơn mua khẩn. Lập yêu cầu vật tư rồi chọn NCC trên đơn mua."))
        if self.action_doctype == "SC Material Request" and self.action_name:
            mr_name = self.action_name
        else:
            # UX-R5-G4-02: chưa có yêu cầu vật tư → tự lập yêu cầu vật tư rồi lập đơn mua khẩn (một bước)
            mr_name = self._make_mr(warehouse)
        mr = frappe.get_doc("SC Material Request", mr_name)
        po = frappe.new_doc("SC Purchase Order")
        po.supplier = supplier
        po.transaction_date = today()
        po.schedule_date = add_days(today(), 7)
        for r in mr.items:
            po.append("items", {
                "item": r.item, "uom": r.uom,
                "qty": flt(r.qty),
                "rate": 0,
                "warehouse": mr.warehouse,
                "schedule_date": r.schedule_date or add_days(today(), 7),
                "sc_fc_item": self._urgent_fc_row(r.item, supplier, flt(r.qty), fc),  # UX-R10-FIX
            })
        po.remarks = f"Tự lập từ cảnh báo {self.name}: đơn mua khẩn từ yêu cầu vật tư {mr.name}"
        po.material_request = mr.name  # UX-R6-R6-G4-02: gắn yêu cầu vật tư vào đơn mua khẩn
        po.flags.ignore_permissions = True
        po.insert()
        # UX-R6-R6-G4-02: liên kết dòng (BR02) để yêu cầu vật tư không bị gộp đặt hàng lần nữa; yêu cầu vật tư → Đã đặt hàng
        for row, r in zip(po.items, mr.items):
            po.append("sc_mr_links", {"po_item": row.name, "item": r.item, "material_request": mr.name,
                                      "mr_item": r.name, "qty": flt(r.qty)})
        po.save()
        if mr.docstatus == 0:
            # UX-R7-G4-05: yêu cầu vật tư còn nháp KHÔNG gán thẳng "Đã đặt hàng" (chưa qua duyệt) — giữ Nháp, ghi nhận đơn mua khẩn;
            # liên kết dòng (sc_mr_links) khóa gộp đặt hàng lại, before_submit chặn trình duyệt trùng
            note = _("Đã đặt hàng khẩn bằng đơn mua {0} (từ cảnh báo {1}) — không trình duyệt / gộp đặt hàng lại yêu cầu này").format(
                po.name, self.name)
            frappe.db.set_value("SC Material Request", mr.name, {"status": "Draft",
                                                                "remarks": ((mr.remarks or "") + "\n" + note).strip()})
        else:
            from supplycore.utils.po_dispatch import _sync_mr_status
            _sync_mr_status(mr.name)
        # Update action link to PO
        self.db_set({
            "action_taken": 1,
            "action_doctype": "SC Purchase Order",
            "action_name": po.name,
            "resolved": 1,
            "resolution_action": "Acted Upon",
            "resolved_by": frappe.session.user
                if frappe.session.user not in (None, "", "Guest") else "Administrator",
            "resolved_at": now(),
        })
        return {"po": po.name, "url": f"/app/sc-purchase-order/{po.name}"}

    @frappe.whitelist()
    def action_priority_dispense(self, note: str = None):
        self._ensure_open()  # UX-D5-09: không thao tác trên cảnh báo đã đóng
        self._need(None)  # UX-R3-G4-04: vai chỉ đọc (BHYT / Khoa) không chạy hành động tạo chứng từ
        """expiring_batch → đánh dấu batch cần ưu tiên cấp phát.
        Hiện tại: ghi vào remarks + resolution_action=Acted Upon.
        Future: set batch.priority_pickup=1 khi field tồn tại."""
        if self.alert_type != "expiring_batch":
            frappe.throw(_("Action chỉ áp dụng cho expiring_batch"))
        if self.resolved:
            frappe.throw(_("Cảnh báo đã được xử lý"))
        remark = f"Đã đánh dấu ưu tiên cấp phát lô {self.reference_name}"  # UX-R10-G4-06
        if note:
            remark += f": {note}"
        new_remarks = (self.remarks or "") + f"\n[{now()}] {remark}"
        self.db_set({
            "remarks": new_remarks.strip(),
            "resolved": 1,
            "resolution_action": "Acted Upon",
            "resolved_by": frappe.session.user
                if frappe.session.user not in (None, "", "Guest") else "Administrator",
            "resolved_at": now(),
        })
        return {"batch": self.reference_name, "priority": True}

    @frappe.whitelist()
    def action_contact_supplier(self, message: str = None):
        self._ensure_open()  # UX-D5-09: không thao tác trên cảnh báo đã đóng
        self._need(None)  # UX-R3-G4-04: vai chỉ đọc (BHYT / Khoa) không chạy hành động tạo chứng từ
        """Gửi email contact tới supplier liên quan."""
        # Resolve supplier theo reference type
        supplier = None
        if self.reference_doctype == "SC Batch":
            supplier = frappe.db.get_value("SC Batch", self.reference_name, "supplier")
        elif self.reference_doctype == "SC Purchase Receipt":
            supplier = frappe.db.get_value("SC Purchase Receipt", self.reference_name, "supplier")
        elif self.reference_doctype == "SC Purchase Invoice":
            supplier = frappe.db.get_value("SC Purchase Invoice", self.reference_name, "supplier")
        elif self.reference_doctype == "Framework Contract":
            supplier = frappe.db.get_value("Framework Contract", self.reference_name, "supplier")
        elif self.reference_doctype in ("SC Purchase Order", "SC Supplier Quotation"):  # UX-R5-G4-03
            supplier = frappe.db.get_value(self.reference_doctype, self.reference_name, "supplier")
        elif self.reference_doctype == "SC Supplier":
            supplier = self.reference_name
        if not supplier:
            frappe.throw(_(
                "Không xác định được NCC từ chứng từ tham chiếu {0} {1}"
            ).format(_(self.reference_doctype or ""), self.reference_name or ""))
        supplier_email = frappe.db.get_value("SC Supplier", supplier, "email_id")
        if not supplier_email:
            frappe.throw(_("NCC {0} không có email").format(supplier))
        try:
            frappe.sendmail(
                recipients=[supplier_email],
                subject=f"[SupplyCore] {self.title}",
                message=(
                    f"<p>Kính gửi {supplier},</p>"
                    f"<p>{message or self.message or self.title}</p>"
                    f"<p>Reference: {self.reference_doctype} {self.reference_name}</p>"
                    f"<p>Vui lòng phản hồi sớm.</p>"
                ),
                delayed=True,
            )
        except Exception as e:
            frappe.log_error(message=str(e)[:1000],
                              title=f"UC-34 contact_supplier {self.name}")
        new_remarks = (self.remarks or "") + (
            f"\n[{now()}] Đã gửi email cho NCC {supplier} ({supplier_email})"
        )
        self.db_set("remarks", new_remarks.strip())
        return {"supplier": supplier, "email": supplier_email}

    # ------------------------------------------------------------------
    # Actions — whitelisted để gọi từ JS button trên Alert form
    # ------------------------------------------------------------------
    @frappe.whitelist()
    def action_quarantine_batch(self):
        self._ensure_open()  # UX-D5-09: không thao tác trên cảnh báo đã đóng
        self._need("SC Stock Entry")  # UX-R3-G4-04: vai chỉ đọc (BHYT / Khoa) không chạy hành động tạo chứng từ
        """expiring_batch alert → phiếu chuyển nháp từ mỗi kho đang giữ lô → kho Biệt trữ của chính kho đó (HDND-C-05).
        Returns: {name: phiếu đầu, entries: [...], skipped: [...]}."""
        if self.alert_type != "expiring_batch":
            frappe.throw(_("Action chỉ áp dụng cho alert expiring_batch"),
                          title="SC-E-ALERT-ACTION")
        if self.action_taken:
            frappe.throw(_("Alert này đã có action: {0} {1}").format(
                self.action_doctype, self.action_name),
                title="SC-E-ALERT-ACTION")
        if self.reference_doctype != "SC Batch" or not self.reference_name:
            frappe.throw(_("Cảnh báo chưa gắn lô"), title="SC-E-ALERT-ACTION")

        batch = frappe.db.get_value("SC Batch", self.reference_name,
                                      ["item", "expiry_date"], as_dict=True)
        if not batch:
            frappe.throw(_("Lô {0} không tồn tại").format(self.reference_name))

        # HDND-C-05 / KO-12: chuyển sang kho Biệt trữ của CHÍNH từng kho đang giữ lô (kho chính, kho khoa, tủ trực) —
        # không lấy kho Quarantine đầu tiên của toàn hệ thống. Mỗi kho một phiếu chuyển nháp để thủ kho kho đó ghi sổ;
        # ghi sổ xong lô chuyển "Biệt trữ" (batch_status.refresh_after_move).
        from supplycore.utils.batch_status import _fq, quarantine_plan
        from supplycore.utils.labels import wh_label
        plan = quarantine_plan(self.reference_name)
        if not plan:
            frappe.throw(_("Lô {0} không còn tồn ở kho dùng được nào (có thể đã ở kho Biệt trữ / Chờ hủy)").format(
                self.reference_name), title="SC-E-NO-STOCK")
        item_uom = frappe.db.get_value("SC Item", batch.item, "uom")
        created, skipped = [], []
        for from_wh, qty, target in plan:
            if not target:
                skipped.append(_("{0}: {1} (kho chưa có kho con Biệt trữ)").format(wh_label(from_wh), _fq(qty)))
                continue
            se = frappe.new_doc("SC Stock Entry")
            se.entry_type = "Material Transfer"
            se.posting_date = today()
            se.from_warehouse = from_wh
            se.to_warehouse = target
            se.purpose = _("Cách ly lô sắp hết hạn")
            se.remarks = _("Từ cảnh báo {0}: cách ly lô {1} sắp hết hạn ({2}) sang {3}").format(
                self.name, self.reference_name, frappe.utils.formatdate(batch.expiry_date, "dd/MM/yyyy"), wh_label(target))
            se.append("items", {
                "item": batch.item, "qty": qty, "uom": item_uom, "batch": self.reference_name,
                "valuation_rate": self._get_avg_valuation(self.reference_name, from_wh),
                "s_warehouse": from_wh, "t_warehouse": target,
            })
            se.flags.ignore_permissions = True
            se.insert()
            created.append({"name": se.name, "from_warehouse": from_wh, "to_warehouse": target, "qty": qty})
        if not created:
            frappe.throw(_("Không lập được phiếu cách ly: {0}").format("; ".join(skipped)), title="SC-E-NO-QUARANTINE")
        note = _("Đã lập {0} phiếu chuyển cách ly (nháp): {1}").format(
            len(created), "; ".join(f"{c['name']} — {wh_label(c['from_warehouse'])} {_fq(c['qty'])}" for c in created))
        if skipped:
            note += ". " + _("Chưa xử lý: {0}").format("; ".join(skipped))
        self.db_set("remarks", ((self.remarks or "") + f"\n[{now()}] {note}").strip())
        self._mark_action("SC Stock Entry", created[0]["name"])
        if len(created) > 1 or skipped:
            frappe.msgprint(note + ". " + _("Thủ kho từng kho mở phiếu và ghi sổ."), indicator="orange", alert=True)
        return {"name": created[0]["name"], "entries": created, "skipped": skipped, "message": note}

    @frappe.whitelist()
    def action_create_material_request(self, warehouse: str | None = None):
        self._ensure_open()  # UX-D5-09: không thao tác trên cảnh báo đã đóng
        self._need("SC Material Request")  # UX-R3-G4-04: vai chỉ đọc (BHYT / Khoa) không chạy hành động tạo chứng từ
        """low_stock alert → tạo SC Material Request draft với item này, qty = safety_stock × 2."""
        if self.alert_type != "low_stock":
            frappe.throw(_("Chỉ lập yêu cầu vật tư từ cảnh báo tồn thấp"),
                          title="SC-E-ALERT-ACTION")
        if self.action_taken:
            frappe.throw(_("Cảnh báo đã có chứng từ xử lý: {0} {1}").format(
                _dt_label(self.action_doctype), self.action_name),
                title="SC-E-ALERT-ACTION")
        mr_name = self._make_mr(warehouse)
        # UX-R5-G4-02: chỉ gắn yêu cầu vật tư, KHÔNG đóng cảnh báo — còn bấm "Tạo PO khẩn" được; đóng khi lập đơn mua
        self.db_set({"action_taken": 1, "action_doctype": "SC Material Request", "action_name": mr_name})
        return mr_name

    def _urgent_qty(self, item_code):
        """UX-R10-FIX: SL đơn mua khẩn sẽ đặt — theo yêu cầu vật tư đã lập từ cảnh báo, chưa có thì như _make_mr (tồn an toàn × 2)."""
        if not item_code:
            return 0
        if self.action_doctype == "SC Material Request" and self.action_name:
            q = frappe.db.sql("""SELECT SUM(qty) FROM `tabSC Material Request Item` WHERE parent = %s AND item = %s""",
                              (self.action_name, item_code))[0][0]
            if q:
                return flt(q)
        return max(flt(frappe.db.get_value("SC Item", item_code, "safety_stock")) * 2, 1)

    @staticmethod
    def _urgent_fc_row(item, supplier, qty, fc=None):
        """UX-R10-FIX: dòng hợp đồng cho dòng đơn mua khẩn: hợp đồng đã chọn (còn khối lượng) → hợp đồng của NCC còn đủ
        khối lượng, hết hạn sớm hơn trước (F17 luồng chính). Không có thì để prepare_po tự gợi ý như đơn mua thường."""
        from supplycore.utils.contract_rows import contract_rows_for_item
        rows = [c for c in contract_rows_for_item(item, supplier=supplier, order_by="fc.valid_to ASC, fc.name ASC, fi.idx ASC")
                if flt(c.remaining_qty) > 0] if item and supplier else []
        pick = next((c for c in rows if c.fc == fc), None) if fc else None
        pick = pick or next((c for c in rows if flt(c.remaining_qty) >= flt(qty)), None)
        return pick.fc_item if pick else None

    def _make_mr(self, warehouse=None):
        """Lập SC Material Request nháp cho vật tư của cảnh báo tồn thấp (qty = tồn an toàn × 2)."""
        if self.reference_doctype != "SC Item" or not self.reference_name:
            frappe.throw(_("Cảnh báo không gắn vật tư — không lập được yêu cầu vật tư"), title="SC-E-ALERT-ACTION")

        item = frappe.db.get_value("SC Item", self.reference_name,
                                     ["safety_stock", "uom", "item_name"], as_dict=True)
        if not item:
            frappe.throw(_("Vật tư {0} không tồn tại").format(self.reference_name))

        wh = self._receiving_warehouse(self.reference_name, warehouse)  # UX-R6-R6-G4-02 / UX-R7-G4-05: người dùng chọn được kho

        suggested_qty = max(flt(item.safety_stock) * 2, 1)

        mr = frappe.new_doc("SC Material Request")
        mr.request_type = "Purchase"
        mr.transaction_date = today()
        mr.schedule_date = add_days(today(), 7)
        mr.warehouse = wh
        mr.remarks = f"Tự lập từ cảnh báo {self.name}: bổ sung {item.item_name} dưới tồn an toàn"
        row = {"item": self.reference_name, "qty": suggested_qty, "uom": item.uom, "schedule_date": add_days(today(), 7)}
        try:  # UX-R6-R6-G4-02: lấy giá từ HĐ khung còn hiệu lực (nếu có) để yêu cầu vật tư có đơn giá ước tính
            from supplycore.utils.po_dispatch import _suggest
            fc = _suggest(self.reference_name, suggested_qty)[1]
            if fc:
                row["framework_contract"] = fc
        except Exception:
            pass
        mr.append("items", row)
        mr.flags.ignore_permissions = True
        mr.flags.sc_from_alert = True  # UX-R6-R6-G4-02: không hiện toast "Thiếu đơn giá" của yêu cầu vật tư lập ngầm
        mr.insert()
        return mr.name

    @staticmethod
    def _receiving_warehouse(item_code, warehouse=None):
        """UX-R6-R6-G4-02 / UX-R7-G4-05: kho nhận hàng bổ sung = kho thật (không phải kho Đang chuyển / Cách ly / Chờ kiểm nhập).
        Thứ tự: kho người dùng chọn → kho đang dưới tồn an toàn của vật tư → kho mặc định của vật tư →
        kho tổng (Main/Sub) đã nhận vật tư này nhiều nhất / đang giữ nhiều nhất → kho tổng nhận nhiều nhất nhóm vật tư,
        rồi loại vật tư → kho mặc định trong Cài đặt → kho chính (Main). Không suy ra được thì yêu cầu người dùng chọn kho
        (bỏ "kho Sub đầu tiên theo tên" — dễ chọn sai kho, vd băng gạc vào Kho Dịch truyền)."""
        bad = ("Transit", "Quarantine")

        def ok(w):
            if not w:
                return False
            r = frappe.db.get_value("SC Warehouse", w, ["disabled", "is_group", "warehouse_type"], as_dict=True)
            return bool(r) and not r.disabled and not r.is_group and r.warehouse_type not in bad

        if warehouse:
            if not ok(warehouse):
                frappe.throw(_("Kho {0} không nhận hàng được (kho nhóm, đã tắt, kho đang chuyển hoặc cách ly) — chọn kho khác").format(warehouse),
                             title="SC-E-ALERT-ACTION")
            return warehouse

        def top_receipt(cond, val):
            return [r[0] for r in frappe.db.sql(f"""SELECT pri.warehouse FROM `tabSC Purchase Receipt Item` pri
                JOIN `tabSC Warehouse` w ON w.name = pri.warehouse JOIN `tabSC Item` i ON i.name = pri.item
                WHERE {cond} = %s AND pri.docstatus = 1 AND w.warehouse_type IN ('Main', 'Sub') AND w.disabled = 0
                GROUP BY pri.warehouse ORDER BY COUNT(*) DESC, pri.warehouse LIMIT 1""", val)] if val else []

        cands = []
        try:
            from supplycore.utils.stock_levels import below_safety_rows
            cands += [r.warehouse for r in below_safety_rows(item=item_code) if r.warehouse]
        except Exception:
            pass
        it = frappe.db.get_value("SC Item", item_code, ["default_warehouse", "item_group", "item_type"], as_dict=True) or frappe._dict()
        cands.append(it.default_warehouse)
        cands += top_receipt("i.name", item_code)
        cands += [r[0] for r in frappe.db.sql("""SELECT sle.warehouse FROM `tabSC Stock Ledger Entry` sle
            JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
            WHERE sle.item = %s AND sle.is_cancelled = 0 AND w.warehouse_type IN ('Main', 'Sub')
            GROUP BY sle.warehouse HAVING SUM(sle.qty_change) > 0 ORDER BY SUM(sle.qty_change) DESC LIMIT 1""", item_code)]
        cands += top_receipt("i.item_group", it.item_group)  # UX-R7-G4-05: theo nhóm vật tư
        cands += top_receipt("i.item_type", it.item_type)  # vd VTYT tiêu hao → Kho Vật tư tiêu hao
        cands.append(frappe.db.get_single_value("SupplyCore Settings", "default_warehouse"))
        cands.append(frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0, "warehouse_type": "Main"}, "name"))
        wh = next((w for w in cands if ok(w)), None)
        if not wh:
            frappe.throw(_("Chưa xác định được kho nhận hàng cho vật tư {0} (chưa có kho mặc định, chưa từng nhập vào kho tổng) — "
                           "anh/chị chọn Kho nhận rồi bấm lại, hoặc khai báo Kho mặc định của vật tư / trong Cài đặt SupplyCore").format(item_code),
                         title=_("Cần chọn kho nhận"))
        return wh

    @frappe.whitelist()
    def action_create_payment(self):
        self._ensure_open()  # UX-D5-09: không thao tác trên cảnh báo đã đóng
        self._need("SC Payment Entry")  # UX-R3-G4-04: vai chỉ đọc (BHYT / Khoa) không chạy hành động tạo chứng từ
        """overdue_payment alert → tạo SC Payment Entry draft trỏ tới PI."""
        if self.alert_type != "overdue_payment":
            frappe.throw(_("Action chỉ áp dụng cho alert overdue_payment"),
                          title="SC-E-ALERT-ACTION")
        if self.action_taken:
            frappe.throw(_("Alert này đã có action: {0} {1}").format(
                self.action_doctype, self.action_name),
                title="SC-E-ALERT-ACTION")
        if self.reference_doctype != "SC Purchase Invoice" or not self.reference_name:
            frappe.throw(_("Alert thiếu reference SC Purchase Invoice"),
                          title="SC-E-ALERT-ACTION")

        pi = frappe.get_doc("SC Purchase Invoice", self.reference_name)
        # UX-R6-R6-G3-08: chỉ lập phiếu chi cho hóa đơn mua còn nợ — không cho giấy báo nợ / có
        if pi.get("is_debit_note") or pi.get("is_credit_note") or pi.docstatus != 1 or flt(pi.outstanding_amount) <= 0.5:
            frappe.throw(_("{0} không phải hóa đơn mua còn nợ (giấy báo nợ / có hoặc đã trả hết) — không lập phiếu chi.")
                         .format(pi.name), title=_("Không lập phiếu chi"))

        pe = frappe.new_doc("SC Payment Entry")
        pe.payment_date = today()
        pe.supplier = pi.supplier
        pe.amount = flt(pi.outstanding_amount)
        pe.payment_method = "Bank Transfer"
        pe.remarks = f"Auto từ Alert {self.name}: thanh toán PI {pi.name} quá hạn"
        pe.append("references", {
            "purchase_invoice": pi.name,
            "allocated_amount": flt(pi.outstanding_amount),
        })
        pe.flags.ignore_permissions = True
        pe.insert()

        self._mark_action("SC Payment Entry", pe.name)
        return pe.name

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _mark_action(self, doctype: str, name: str):
        """Set action fields + auto-resolve alert."""
        self.db_set({
            "action_taken": 1,
            "action_doctype": doctype,
            "action_name": name,
            "resolved": 1,
            "resolution_action": "Acted Upon",
            "resolved_by": frappe.session.user
                if frappe.session.user not in (None, "", "Guest") else "Administrator",
            "resolved_at": now(),
        })

    def _get_quarantine_warehouse(self) -> str:
        wh = frappe.db.get_value("SC Warehouse",
                                   {"disabled": 0, "warehouse_type": "Quarantine"}, "name")
        if wh:
            return wh
        if frappe.db.exists("SC Warehouse", DEFAULT_QUARANTINE_WAREHOUSE):
            return DEFAULT_QUARANTINE_WAREHOUSE
        frappe.throw(_("Không có Kho Quarantine nào configured"),
                      title="SC-E-NO-QUARANTINE")

    def _get_avg_valuation(self, batch: str, warehouse: str) -> float:
        """Lấy valuation_rate trung bình từ SLE."""
        v = frappe.db.sql("""
            SELECT AVG(valuation_rate) FROM `tabSC Stock Ledger Entry`
            WHERE batch = %s AND warehouse = %s
              AND is_cancelled = 0 AND qty_change > 0
        """, (batch, warehouse))[0][0]
        return flt(v or 0)
