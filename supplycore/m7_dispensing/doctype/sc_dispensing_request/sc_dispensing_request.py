"""SC Dispensing Request — yêu cầu cấp phát từ khoa (M7, UC-20)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, today


class SCDispensingRequest(Document):

    def before_insert(self):
        # UX-V30-04: khoa yêu cầu mặc định = khoa duy nhất trong phạm vi của người lập
        if not self.department and getattr(frappe.local, "request", None):
            from supplycore.utils.scope import allowed_departments
            depts = allowed_departments()
            if depts and len(depts) == 1:
                self.department = depts[0]

    def on_update(self):
        from supplycore.utils.urgent_request import on_update as _urgent_on_update
        _urgent_on_update(self)  # UX-V31-D22-03: báo thủ kho ngay khi có yêu cầu khẩn

    def validate(self):
        from supplycore.utils.stock_count import check_doc_qty_max
        check_doc_qty_max(self)  # UX-R8-G2-03: SL quá lớn → câu tiếng Việt, không lỗi tràn cột 500
        # F31-BR01
        from supplycore.utils.urgent_request import validate as _urgent_validate
        _urgent_validate(self)  # UX-V31-D22-03: cờ khẩn + lý do khẩn / UX-B02: chỉ lưu mã lượt khám, không lưu thông tin nhận dạng người bệnh
        if self.encounter_id:
            self.encounter_id = self.encounter_id.strip()
        if self.purpose == "Patient-Specific" and not (self.encounter_id or self.patient):
            frappe.throw(_("Cấp theo người bệnh phải nhập Mã lượt khám (HIS)"))
        # UX-R9-G1-02 (tạm, chờ BA chốt cách tính BHYT cho phiếu từ yêu cầu): chọn lượt khám mà chưa chọn người bệnh
        # → lấy người bệnh của lượt khám đó (từ yêu cầu / phiếu cấp trước) để phiếu cấp người bệnh tính được BHYT
        if self.purpose == "Patient-Specific" and self.encounter_id and not self.patient:
            self.patient = patient_for_encounter(self.encounter_id, exclude=self.name)
        for r in self.items:  # UX-D3-07
            if flt(r.requested_qty) <= 0:
                frappe.throw(_("Dòng {0} ({1}): SL yêu cầu phải lớn hơn 0").format(r.idx, r.item_name or r.item),
                             title=_("Số lượng không hợp lệ"))
        self._sync_approved_qty()
        self.total_qty = sum(flt(r.requested_qty) for r in self.items)
        self._compute_estimated_value()
        if not self.requested_by and frappe.session.user not in (None, "", "Guest"):
            self.requested_by = frappe.session.user
        if self.docstatus == 0:
            self.status = "Draft"
            self._warn_stock()

    def _sync_approved_qty(self):
        """UX-V20-02: SL duyệt không vượt SL yêu cầu. Khi phiếu còn Nháp (chưa trình), SL duyệt luôn theo SL yêu cầu —
        người lập không tự đặt SL duyệt; muốn cấp ít hơn thì người duyệt từ chối kèm lý do để người lập sửa."""
        draft = (self.docstatus == 0 and (self.get("approval_status") or "Nháp") in ("Nháp", "Từ chối")
                 and getattr(frappe.local, "request", None) and not self.flags.keep_approved_qty)
        for r in self.items:
            if draft or not r.approved_qty:
                r.approved_qty = r.requested_qty
            if flt(r.approved_qty) > flt(r.requested_qty):
                frappe.throw(_("Dòng {0} ({1}): SL duyệt {2} lớn hơn SL yêu cầu {3}.").format(
                    r.idx, r.item_name or r.item, _n(r.approved_qty), _n(r.requested_qty)), title=_("SL duyệt không hợp lệ"))

    def _warn_stock(self):
        """UX-V20-02: báo ngay khi lưu nếu kho cấp không đủ tồn (chưa chặn — chặn ở bước ghi sổ)."""
        if not self.from_warehouse or not getattr(frappe.local, "request", None):
            return
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        demand = {}
        for r in self.items:
            if r.item and flt(r.requested_qty):
                demand.setdefault(r.item, [0, r.item_name or r.item])[0] += flt(r.requested_qty)
        short = []
        for item, (need, label) in demand.items():
            avail = flt(SCStockLedgerEntry.get_available_qty(item, self.from_warehouse))
            if need > avail:
                short.append(_("{0}: yêu cầu {1}, kho còn {2}").format(label, _n(need), _n(avail)))
        if short:
            frappe.msgprint(_("{0} không đủ tồn — giảm số lượng hoặc chọn kho khác: {1}").format(
                self.from_warehouse, "; ".join(short)), title=_("Thiếu tồn"), indicator="orange", alert=True)

    def before_submit(self):
        # UC-20 ngoại lệ: quota check
        self._validate_quota()
        # BUG-009: chặn approved_qty vượt tồn khả dụng tại thời điểm duyệt
        self._validate_approved_qty_vs_stock()

    def before_approval_start(self):
        # UX-D3-08: bộ máy duyệt đổi trạng thái không qua validate → kiểm tồn khả dụng ngay khi trình duyệt
        self._validate_approved_qty_vs_stock()

    def _validate_approved_qty_vs_stock(self):
        """BUG-009: Khi DR submit (approve), kiểm tra approved_qty <= tồn khả
        dụng tại from_warehouse (loại Pending/Rejected QC + blocked batch).
        Cộng dồn theo item nếu nhiều dòng.
        """
        if not self.from_warehouse:
            return
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        demand = {}
        for r in self.items:
            qty = flt(r.approved_qty) or flt(r.requested_qty)
            if not (r.item and qty):
                continue
            demand[r.item] = demand.get(r.item, 0) + qty
        for item, need in demand.items():
            avail = SCStockLedgerEntry.get_available_qty(item, self.from_warehouse)
            if need > avail:
                frappe.throw(_(
                    "Không đủ tồn khả dụng cho {0} tại {1}: "
                    "cần {2}, còn {3} (không tính lô chờ kiểm nhập, không đạt hoặc bị khóa). "
                    "Giảm số lượng hoặc chọn kho khác."
                ).format(frappe.db.get_value("SC Item", item, "item_name") or item, self.from_warehouse, _n(need), _n(avail)),
                    title=_("Không đủ tồn kho (Mã: SC-E010)"))  # UX-R10-G2-08

    def on_submit(self):
        self.db_set("status", "Approved")

    def _compute_estimated_value(self):
        total = 0
        for r in self.items:
            rate = _last_purchase_rate(r.item)
            if not rate:
                # Fallback: SLE valuation_rate gần nhất (Material Receipt)
                rate_row = frappe.db.sql("""
                    SELECT valuation_rate FROM `tabSC Stock Ledger Entry`
                    WHERE item = %s AND valuation_rate > 0 AND is_cancelled = 0
                    ORDER BY posting_date DESC, creation DESC LIMIT 1
                """, r.item)
                rate = flt(rate_row[0][0]) if rate_row else 0
            total += flt(r.approved_qty or r.requested_qty) * rate
        self.total_estimated_value = total

    def quota_status(self):
        """UX-V67-02: (vượt?, đã dùng trong tháng, giá trị phiếu này, hạn mức) — dùng chung cho cảnh báo và chặn ghi sổ."""
        if not self.department:
            return False, 0, 0, 0
        quota = flt(frappe.db.get_value("SC Department", self.department, "monthly_dispensing_quota"))
        if quota <= 0:
            return False, 0, 0, 0
        from frappe.utils import get_first_day, get_last_day
        month_start = get_first_day(self.request_date or today())
        month_end = get_last_day(self.request_date or today())
        consumed = flt(frappe.db.sql("""
            SELECT COALESCE(SUM(total_estimated_value), 0)
            FROM `tabSC Dispensing Request`
            WHERE department = %s
              AND request_date BETWEEN %s AND %s
              AND docstatus = 1
              AND status != 'Cancelled'
              AND name != %s
        """, (self.department, month_start, month_end, self.name or ""))[0][0])
        mine = flt(self.total_estimated_value)
        return consumed + mine > quota, consumed, mine, quota

    def _quota_text(self):
        over, consumed, mine, quota = self.quota_status()
        vnd = lambda x: "{:,.0f} đ".format(x).replace(",", ".")
        return _("{0} vượt hạn mức cấp phát tháng: đã dùng {1}, phiếu này {2}, hạn mức {3}.").format(
            self.department, vnd(consumed), vnd(mine), vnd(quota))

    def _validate_quota(self):
        if self.quota_override_acknowledged:
            return
        if self.quota_status()[0]:
            frappe.throw(self._quota_text() + " " + _(
                "Trưởng phòng VT / Trưởng khoa Dược bấm \"Xác nhận vượt hạn mức\" (ghi lý do) rồi ghi sổ lại."),
                title=_("Vượt hạn mức cấp phát"))

    def approval_warnings(self):
        """UX-V67-02: báo ngay ở khung Phê duyệt (khi trình / duyệt), không đợi tới lúc ghi sổ."""
        out = []
        if self.docstatus == 0 and not self.quota_override_acknowledged and self.quota_status()[0]:
            out.append(self._quota_text() + " " + _("Cần Trưởng phòng VT / Trưởng khoa Dược xác nhận vượt hạn mức."))
        # UX-V68-05: SL duyệt / yêu cầu vượt tồn dùng được (lô biệt trữ, chưa đạt KCS không tính)
        if self.docstatus in (0, 1) and self.from_warehouse and not self.get("stock_entry"):  # UX-V69-10: vẫn báo khi lập phiếu xuất
            short = []
            for r in self.items or []:
                need = flt(r.approved_qty or r.requested_qty)
                if r.item and need > 0:
                    ok = usable_qty_at(r.item, self.from_warehouse)
                    if need > ok:
                        short.append(_("{0}: cần {1}, dùng được {2}").format(r.item, "{:,.0f}".format(need).replace(",", "."), "{:,.0f}".format(ok).replace(",", ".")))
            if short:
                out.append(_("Kho cấp không đủ hàng dùng được (lô biệt trữ / chưa đạt KCS không tính): ") + "; ".join(short))
        return out

    @frappe.whitelist()
    def acknowledge_quota(self, reason=None):
        """UX-V67-02: Trưởng phòng VT / Trưởng khoa Dược xác nhận cho vượt hạn mức (bắt buộc lý do)."""
        if not ({"SupplyCore Manager", "System Manager"} & set(frappe.get_roles())) and frappe.session.user != "Administrator":
            frappe.throw(_("Chỉ Trưởng phòng VT / Trưởng khoa Dược xác nhận vượt hạn mức"), frappe.PermissionError)
        if self.docstatus != 0:
            frappe.throw(_("Phiếu đã ghi sổ hoặc đã hủy"))
        if not (reason or "").strip():
            frappe.throw(_("Nhập lý do cho vượt hạn mức"))
        self.db_set("quota_override_acknowledged", 1)
        self.add_comment("Info", _("Xác nhận vượt hạn mức: {0}. Lý do: {1}").format(self._quota_text(), reason.strip()))
        return {"acknowledged": 1}

    def before_cancel(self):
        # UX-V23-03: hàng đã ra khỏi kho theo phiếu xuất — hủy phiếu xuất trước (yêu cầu tự về Đã duyệt)
        if self.stock_entry and frappe.db.get_value("SC Stock Entry", self.stock_entry, "docstatus") == 1:
            frappe.throw(_("Yêu cầu {0} đã xuất kho theo phiếu {1}. Hủy phiếu xuất trước — yêu cầu sẽ tự về \"Đã duyệt\" "
                           "để xuất lại; sau đó mới hủy yêu cầu nếu cần.").format(self.name, self.stock_entry),
                         title=_("Đã xuất kho"))

    def on_cancel(self):
        self.db_set("status", "Cancelled")
        from supplycore.utils.urgent_request import sync_flags
        sync_flags(self.doctype, self.name)  # UX-R7-G1-05

    @frappe.whitelist()
    def set_approved_qty(self, reason=None, **kwargs):
        """UX-V24-02: người duyệt bậc hiện tại điều chỉnh SL duyệt (0 ≤ SL duyệt ≤ SL yêu cầu) trước khi bấm Duyệt."""
        from supplycore.utils import approval as eng

        ok, _b, why = eng.check_can_approve(self)
        if not ok:
            frappe.throw(why or _("Anh/chị không phải người duyệt bậc hiện tại"), frappe.PermissionError)
        changed = []
        for r in self.items:
            key = f"q_{r.idx}"
            if key not in kwargs or kwargs[key] in (None, ""):
                continue
            v = flt(kwargs[key])
            if v < 0 or v > flt(r.requested_qty):
                frappe.throw(_("Dòng {0} ({1}): SL duyệt phải từ 0 đến SL yêu cầu {2}").format(
                    r.idx, r.item_name or r.item, _n(r.requested_qty)))
            if v != flt(r.approved_qty):
                changed.append(_("dòng {0}: {1} → {2}").format(r.idx, _n(r.approved_qty), _n(v)))
                r.approved_qty = v
                if v < flt(r.requested_qty):
                    r.shortage_note = (reason or "").strip() or _("Người duyệt giảm SL")
        if not changed:
            return {"changed": 0}
        if not (reason or "").strip():
            frappe.throw(_("Nhập lý do điều chỉnh SL duyệt"))
        self._compute_estimated_value()
        self.flags.in_approval = True
        self.flags.keep_approved_qty = True
        self.save(ignore_permissions=True)
        self.add_comment("Comment", _("Điều chỉnh SL duyệt ({0}): {1}").format(reason.strip(), "; ".join(changed)))
        return {"changed": len(changed)}

    @frappe.whitelist()
    def make_stock_entry(self):
        """Tạo SC Stock Entry Material Issue từ DR Approved (UC-21)."""
        # UX-R4-G4-02: chỉ vai được lập phiếu xuất kho (thủ kho / kho / dược / QL) — phiếu insert với ignore_permissions
        from supplycore.utils.guards import need_create
        need_create("SC Stock Entry", _("phiếu xuất kho (chỉ thủ kho / nhân viên kho)"))
        if self.docstatus != 1:
            frappe.throw(_("Yêu cầu cấp phát phải được ghi sổ (duyệt) trước"))
        # UX-D13-02: khóa yêu cầu để hai người bấm "Lập phiếu xuất" cùng lúc không tạo hai phiếu
        from supplycore.utils.locking import locked_values, locked_first  # UX-RT-G4-01: locking read
        # UX-V31-Q4 (BA 22/12): một yêu cầu xuất nhiều phiếu đến khi đủ SL duyệt — khóa vẫn giữ chống tạo trùng
        v = locked_values(self.doctype, self.name, ["stock_entry", "status"])
        if v.get("status") == "Issued":
            frappe.throw(_("Yêu cầu đã cấp đủ số duyệt (phiếu xuất {0})").format(v.get("stock_entry") or "—"))
        issued = dr_issued_by_item(self.name)
        # UX-V23-02: phiếu xuất nháp đã lập → mở lại phiếu đó, không lập trùng. Yêu cầu chỉ gắn phiếu khi phiếu được ghi sổ.
        draft = locked_first("SELECT name FROM `tabSC Stock Entry` WHERE purpose = %s AND docstatus = 0 ORDER BY creation LIMIT 1",
                             (f"Dispensing Request {self.name}",))
        if draft:
            return {"stock_entry": draft}

        # UX-R8-G1-01: tính phần còn lại TRƯỚC rồi mới kiểm tồn — lần cấp 2+ chỉ kiểm phần chưa xuất của các dòng
        # chưa đủ (dòng đã cấp đủ bỏ qua), và kiểm theo mọi lô dùng được của kho chứ không chỉ lô đã ghim.
        valid = self._remaining_rows(issued)
        if not valid:
            frappe.throw(_("Không còn số lượng nào cần cấp (đã xuất đủ số duyệt)") if issued else
                         _("Không có vật tư nào có số lượng duyệt lớn hơn 0"))

        # UC-21 ngoại lệ: block khi tồn dùng được của kho không đủ phần còn lại
        check = self.check_stock_match_for_dr(_needs=valid)
        if check["mismatches"]:
            details = "; ".join(  # UX-V99-01: nói rõ thiếu bao nhiêu và lô nào đang âm
                _("{0}: cần cấp thêm {1}, kho còn {2} dùng được").format(m["item"], _n(m["need_qty"]), _n(m["actual_qty"]))
                + (_("; lô âm: {0}").format(", ".join(m["negative_batches"][:3])) if m.get("negative_batches") else "")
                for m in check["mismatches"][:3]
            )
            neg = any(m.get("negative_batches") for m in check["mismatches"])
            frappe.throw(_("{0} không đủ tồn dùng được để cấp phần còn lại ({1}). {2} (Mã: SC-E-DR-STOCK-MISMATCH)").format(
                self.from_warehouse, details,
                _("Có lô âm trên sổ — thủ kho kiểm đếm thực tế; nếu lệch, Trưởng phòng VT lập Phiếu kiểm kê / điều chỉnh tồn "
                  "cho lô âm rồi lập lại phiếu xuất.") if neg else
                _("Chờ nhập thêm hàng (hoặc chuyển kho) rồi lập phiếu xuất cho phần còn lại.")),
                title=_("Không đủ tồn"))

        se = frappe.new_doc("SC Stock Entry")
        se.entry_type = "Material Issue"
        se.posting_date = today()
        se.from_warehouse = self.from_warehouse
        se.purpose = f"Dispensing Request {self.name}"
        used, notes = {}, []
        for row, qty in valid:
            base = {"item": row.item, "uom": row.uom, "valuation_rate": _last_purchase_rate(row.item)}
            # UX-V20-03 / UX-R8-G1-01: lô đã ghim lấy trước; lô ghim không đủ → bổ sung lô khác theo hạn dùng (FEFO)
            picks, rest = _allocate_lots(row.item, self.from_warehouse, qty, row.batch, used)
            if row.batch and (not picks or picks[0][0] != row.batch or picks[0][1] < qty):
                got = picks[0][1] if picks and picks[0][0] == row.batch else 0
                others = [f"{b} ({_n(q)})" for b, q in picks if b != row.batch]
                notes.append(_("Dòng {0} ({1}): lô đã duyệt {2} chỉ còn {3} — đã đề xuất thêm lô {4} theo hạn dùng; "
                               "có thể chọn lại lô trên phiếu xuất trước khi ghi sổ.").format(
                    row.idx, row.item_name or row.item, row.batch, _n(got), ", ".join(others) or "—"))
            for b, q in picks:
                se.append("items", dict(base, qty=q, batch=b))
            if rest > 1e-9:
                se.append("items", dict(base, qty=rest))
        se.flags.ignore_permissions = True
        se.insert()
        if notes:
            frappe.msgprint("<br>".join(notes), title=_("Đã đổi / bổ sung lô"), indicator="orange")
        return {"stock_entry": se.name, "lot_notes": notes}

    def _remaining_rows(self, issued=None):
        """UX-V31-Q4 / UX-R8-G1-01: [(dòng, SL còn phải cấp)] — duyệt − đã xuất, phân bổ theo thứ tự dòng cho cùng vật tư."""
        if issued is None:
            issued = dr_issued_by_item(self.name) if self.name and not self.is_new() else {}
        left_by_item = {}
        for r in self.items:
            left_by_item[r.item] = left_by_item.get(r.item, 0) + flt(r.approved_qty)
        for it, q in issued.items():
            left_by_item[it] = left_by_item.get(it, 0) - q
        out = []
        for r in self.items:
            q = min(flt(r.approved_qty), max(left_by_item.get(r.item, 0), 0))
            if q > 0:
                left_by_item[r.item] -= q
                out.append((r, q))
        return out

    @frappe.whitelist()
    def auto_pick_fefo_for_dr(self):
        """UC-21 step 3: auto-fill batch theo FEFO + adjust approved_qty."""
        from supplycore.api.fefo import get_suggested_batches
        if self.docstatus != 0:
            frappe.throw(_("Chỉ tự chọn lô khi phiếu lĩnh còn nháp"))
        if not self.from_warehouse:
            frappe.throw(_("Chọn from_warehouse trước"))

        picked = []
        for r in self.items:
            res = get_suggested_batches(r.item, self.from_warehouse, flt(r.requested_qty))
            if res["batches"]:
                first = res["batches"][0]
                r.batch = first["batch_no"]
                r.approved_qty = flt(first["suggested_qty"])
                if res["shortfall"] > 0:
                    r.shortage_note = (
                        f"Thiếu {res['shortfall']:.1f} so với yêu cầu — "
                        f"chỉ cấp {r.approved_qty:.1f}"
                    )
                picked.append({"item": r.item, "batch": r.batch,
                                "approved_qty": flt(r.approved_qty)})
            else:
                r.shortage_note = "Không có batch khả dụng (hết hàng / hết hạn / blocked)"
                r.approved_qty = 0
        self.flags.keep_approved_qty = True
        self.save(ignore_permissions=False)
        return {"picked": picked, "rows": len(self.items)}

    @frappe.whitelist()
    def check_stock_match_for_dr(self, _needs=None):
        """UC-21 ngoại lệ: phát hiện tồn hệ thống không đủ để cấp.
        UX-R8-G1-01: chỉ kiểm phần CÒN LẠI (duyệt − đã xuất) của các dòng chưa cấp đủ, và theo toàn kho
        (mọi lô dùng được, còn hạn — FEFO), không chỉ lô đã ghim; lô ghim thiếu thì báo kèm lô thay thế."""
        if isinstance(_needs, str):  # gọi qua HTTP không truyền danh sách dòng
            _needs = None
        needs = _needs if _needs is not None else self._remaining_rows()
        demand = {}
        for r, q in needs:
            if r.item and self.from_warehouse and flt(q) > 0:
                demand.setdefault(r.item, {"rows": [], "need": 0})
                demand[r.item]["rows"].append(r)
                demand[r.item]["need"] += flt(q)
        mismatches, lot_short = [], []
        for item, d in demand.items():
            lots, loose = _usable_lots(item, self.from_warehouse)
            # UX-V99-01: tính theo từng lô — lô âm (dữ liệu sai) không được trừ vào lô còn hàng
            rows = frappe.db.sql("""
                SELECT IFNULL(batch, '') AS batch, SUM(qty_change) AS qty
                FROM `tabSC Stock Ledger Entry`
                WHERE item = %(item)s AND warehouse = %(wh)s AND is_cancelled = 0
                GROUP BY IFNULL(batch, '')
            """, {"item": item, "wh": self.from_warehouse}, as_dict=True)
            negative = [f"{x.batch or _('không lô')} ({flt(x.qty):g})" for x in rows if flt(x.qty) < 0]
            actual = flt(sum(q for _b, q in lots) + loose)
            ledger = sum(flt(x.qty) for x in rows if flt(x.qty) > 0)  # tồn sổ dương (kể cả lô chưa dùng được) — để đối chiếu
            first = d["rows"][0]
            if d["need"] > actual + 1e-9:
                mismatches.append({
                    "row_idx": first.idx, "item": item, "batch": first.batch,
                    "approved_qty": sum(flt(r.approved_qty) for r in d["rows"]),
                    "need_qty": d["need"],
                    "actual_qty": actual,
                    "ledger_qty": ledger,
                    "deficit": d["need"] - actual,
                    "negative_batches": negative,
                })
                continue
            by_lot = dict(lots)
            for r in d["rows"]:
                need_r = sum(flt(q) for rr, q in needs if rr is r)
                if r.batch and flt(by_lot.get(r.batch)) + 1e-9 < need_r:
                    lot_short.append({"row_idx": r.idx, "item": item, "batch": r.batch,
                                      "batch_qty": flt(by_lot.get(r.batch)), "need_qty": need_r,
                                      "alternatives": [b for b, _q in lots if b != r.batch][:3]})
        return {"mismatches": mismatches, "ok": len(mismatches) == 0, "lot_short": lot_short}

    @frappe.whitelist()
    def get_dispensing_slip_data(self):
        """UC-21 step 6: data in phiếu cấp phát có barcode."""
        return {
            "name": self.name,
            "barcode": self.name,
            "request_date": str(self.request_date) if self.request_date else "",
            "department": self.department,
            "from_warehouse": self.from_warehouse,
            "encounter_id": self.encounter_id,
            "requested_by": self.requested_by,
            "purpose": self.purpose,
            "items": [{
                "item": r.item, "item_name": r.item_name, "uom": r.uom,
                "requested_qty": flt(r.requested_qty),
                "approved_qty": flt(r.approved_qty),
                "batch": r.batch,
                "shortage_note": r.shortage_note,
            } for r in self.items],
            "stock_entry": self.stock_entry,
            "status": self.status,
            "url": f"/app/sc-dispensing-request/{self.name}",
        }

    def _notify_department(self):
        """UC-21 step 8: email department head khi DR Issued."""
        if not self.department:
            return
        head = frappe.db.get_value("SC Department", self.department, "head_user")
        if not head:
            return
        email = frappe.db.get_value("User", head, "email")
        if not email:
            return
        try:
            frappe.sendmail(
                recipients=[email],
                subject=f"[SupplyCore] DR {self.name} — vật tư sẵn sàng",
                message=(f"<p>Phiếu cấp phát <b>{self.name}</b> đã được xử lý.</p>"
                         f"<p>Stock Entry: {self.stock_entry}</p>"
                         f"<p>Khoa: {self.department}</p>"
                         f"<p><a href='/app/sc-dispensing-request/{self.name}'>Mở phiếu</a></p>"),
                delayed=True,
            )
        except Exception as e:
            frappe.log_error(message=str(e)[:1000], title="UC-21 _notify_department")

    @frappe.whitelist()
    def make_patient_dispensing(self):
        """Tạo SC Patient Dispensing draft (chỉ khi purpose=Patient-Specific)."""
        frappe.has_permission("SC Patient Dispensing", "create", throw=True)  # UX-R2-G1-01
        if self.patient_dispensing and frappe.db.get_value("SC Patient Dispensing", self.patient_dispensing, "docstatus") == 2:
            self.db_set("patient_dispensing", None)
        if self.docstatus != 1 or self.status not in ("Issued",):
            frappe.throw(_("Chỉ lập phiếu cấp cho người bệnh khi yêu cầu đã xuất kho (Issued)"))
        if self.purpose != "Patient-Specific" or not (self.encounter_id or self.patient):
            frappe.throw(_("Chỉ áp dụng cho phiếu cấp theo người bệnh có mã lượt khám"))
        if self.patient_dispensing:
            if frappe.db.get_value("SC Patient Dispensing", self.patient_dispensing, "docstatus") == 0:
                return self.patient_dispensing  # UX-R2-G1-01: mở lại phiếu nháp đã lập
            frappe.throw(_("Yêu cầu đã có phiếu cấp cho người bệnh {0}").format(self.patient_dispensing))
        if not self.stock_entry or frappe.db.get_value("SC Stock Entry", self.stock_entry, "docstatus") != 1:
            frappe.throw(_("Ghi sổ phiếu xuất kho trước"))

        pd = frappe.new_doc("SC Patient Dispensing")
        pd.encounter_id = self.encounter_id
        pd.patient = self.patient if not self.encounter_id else None
        pd.dispensing_date = today()
        pd.dispensing_request = self.name
        pd.stock_entry = self.stock_entry
        pd.ward = self.department
        # UX-R3-G1-02: phiếu xuất tách nhiều lô (FEFO) → mỗi lô một dòng, SL theo lô, để truy xuất lô theo người bệnh
        # UX-R9-G1-03: lấy dòng + lô từ MỌI phiếu xuất đã ghi sổ (chưa hủy) của yêu cầu (cấp nhiều lần), không chỉ phiếu
        # gần nhất — trước đây phần của phiếu xuất trước bị gán lô của phiếu sau, truy xuất / thu hồi lô bỏ sót người bệnh
        se_rows, se_wh_of = {}, {}
        for x in frappe.db.sql("""SELECT i.item, i.batch, i.stock_qty, i.qty, se.name se, se.from_warehouse wh
                FROM `tabSC Stock Entry Item` i JOIN `tabSC Stock Entry` se ON se.name = i.parent
                WHERE se.docstatus = 1 AND (se.purpose = %s OR se.name = %s) ORDER BY se.creation, i.idx""",
                               (f"Dispensing Request {self.name}", self.stock_entry), as_dict=True):
            se_rows.setdefault(x.item, []).append(x)
            se_wh_of[x.se] = x.wh
        se_wh = frappe.db.get_value("SC Stock Entry", self.stock_entry, "from_warehouse") or self.from_warehouse
        for row in self.items:
            need = flt(row.approved_qty)
            if need <= 0:
                continue
            parts = []
            for x in se_rows.get(row.item) or []:
                if need <= 1e-9:
                    break
                avail = (flt(x.stock_qty) or flt(x.qty)) - flt(x.get("_used"))
                q = min(need, avail)
                if q > 1e-9:
                    x["_used"] = flt(x.get("_used")) + q  # dòng DR trùng vật tư không lấy lại phần đã chia
                    parts.append((x.batch, q, x.wh or se_wh))
                    need -= q
            if need > 1e-9 or not parts:
                parts.append((row.batch, need if parts else flt(row.approved_qty), se_wh))
            for batch, q, wh in parts:
                pd.append("items", {
                    "item": row.item,
                    "qty": q,
                    "uom": row.uom,
                    "batch": batch or row.batch,
                    "unit_cost": _last_purchase_rate(row.item),
                    "warehouse": wh,
                })
        pd.insert()
        # UX-R2-G1-01: yêu cầu chuyển "Dispensed" khi phiếu cấp người bệnh ghi sổ (on_submit), không phải lúc lập nháp
        self.db_set("patient_dispensing", pd.name)
        return pd.name


def patient_for_encounter(encounter_id, exclude=None):
    """UX-R9-G1-02: người bệnh đã gắn với mã lượt khám (yêu cầu cấp phát / phiếu cấp người bệnh gần nhất), nếu có."""
    enc = (encounter_id or "").strip()
    if not enc:
        return None
    for dt in ("SC Dispensing Request", "SC Patient Dispensing"):
        r = frappe.get_all(dt, filters={"encounter_id": enc, "patient": ["is", "set"], "docstatus": ["<", 2],
                                        "name": ["!=", exclude or ""]},
                           pluck="patient", order_by="creation desc", limit=1)
        if r:
            return r[0]
    return None


def dr_issued_by_item(dr, exclude=None):
    """UX-V31-Q4: SL đã xuất theo vật tư từ mọi phiếu xuất đã ghi sổ của yêu cầu cấp phát."""
    rows = frappe.db.sql("""SELECT i.item, SUM(i.qty) q FROM `tabSC Stock Entry Item` i JOIN `tabSC Stock Entry` se ON se.name = i.parent
        WHERE se.docstatus = 1 AND se.purpose = %s AND se.name != %s GROUP BY i.item""",
                         (f"Dispensing Request {dr}", exclude or ""), as_dict=True)
    return {r.item: flt(r.q) for r in rows}


def sync_dr_issue(dr):
    """UX-V31-Q4: tính lại Đã cấp / Lô / trạng thái của yêu cầu từ mọi phiếu xuất đã ghi sổ.
    Đủ SL duyệt mọi dòng → Issued ("Đã cấp đủ"); có xuất nhưng chưa đủ → Partially Issued ("Cấp một phần");
    chưa xuất gì → Approved. stock_entry = phiếu ghi sổ gần nhất."""
    purpose = f"Dispensing Request {dr}"
    lines = frappe.db.sql("""SELECT i.item, i.qty, i.batch, se.name se FROM `tabSC Stock Entry Item` i
        JOIN `tabSC Stock Entry` se ON se.name = i.parent WHERE se.docstatus = 1 AND se.purpose = %s
        ORDER BY se.creation, i.idx""", (purpose,), as_dict=True)
    qty, lots = {}, {}
    for l in lines:
        qty[l.item] = qty.get(l.item, 0) + flt(l.qty)
        if l.batch:
            lots.setdefault(l.item, []).append(l.batch)
    rows = frappe.get_all("SC DR Item", filters={"parent": dr}, fields=["name", "item", "approved_qty"], order_by="idx")
    full = True
    for row in rows:
        take = min(flt(row.approved_qty), qty.get(row.item, 0))
        qty[row.item] = qty.get(row.item, 0) - take
        if take + 1e-9 < flt(row.approved_qty):
            full = False
        b = lots.get(row.item) or []
        frappe.db.set_value("SC DR Item", row.name, {"issued_qty": take, "batch": b[0] if len(set(b)) == 1 else None},
                            update_modified=False)
    last = lines[-1].se if lines else None
    if frappe.db.get_value("SC Dispensing Request", dr, "docstatus") != 1:
        return
    status = "Approved" if not lines else ("Issued" if full else "Partially Issued")
    frappe.db.set_value("SC Dispensing Request", dr, {"status": status, "stock_entry": last})
    from supplycore.utils.urgent_request import sync_flags
    sync_flags("SC Dispensing Request", dr)  # UX-R7-G1-05: khẩn đã cấp đủ → hết ưu tiên đầu danh sách
    if status == "Issued":  # UX-R6-G1: phiếu khẩn đã cấp đủ → đóng cảnh báo quá hạn
        from supplycore.utils.urgent_request import resolve_done_alerts
        resolve_done_alerts("SC Dispensing Request", dr)


def _n(v):
    v = flt(v)
    return "{:,.0f}".format(v).replace(",", ".") if v == int(v) else "{:,.2f}".format(v).replace(",", "X").replace(".", ",").replace("X", ".")


def _last_purchase_rate(item_code) -> float:
    rate = frappe.db.sql("""
        SELECT poi.rate
        FROM `tabSC Purchase Order Item` poi
        JOIN `tabSC Purchase Order` po ON po.name = poi.parent
        WHERE poi.item = %s AND po.docstatus = 1
        ORDER BY po.transaction_date DESC LIMIT 1
    """, item_code)
    return flt(rate[0][0]) if rate else 0


def _usable_lots(item, warehouse):
    """UX-R8-G1-01: ([(lô, SL dương)] theo hạn dùng sớm nhất — chỉ lô dùng được tại kho, còn hạn; SL hàng không lô
    (chỉ tính cho vật tư không quản lý lô)). Cùng định nghĩa "dùng được" với usable_qty_at / FEFO."""
    rows = frappe.db.sql("""SELECT IFNULL(s.batch, '') batch, SUM(s.qty_change) q, b.expiry_date, b.creation bc
        FROM `tabSC Stock Ledger Entry` s LEFT JOIN `tabSC Batch` b ON b.name = s.batch
        WHERE s.item = %s AND s.warehouse = %s AND s.is_cancelled = 0
        GROUP BY IFNULL(s.batch, ''), b.expiry_date, b.creation""", (item, warehouse), as_dict=True)
    from frappe.utils import getdate
    t = getdate(today())
    loose = 0
    lots = []
    for r in rows:
        if flt(r.q) <= 0:
            continue
        if not r.batch:
            loose += flt(r.q)
            continue
        if r.expiry_date and getdate(r.expiry_date) < t:
            continue
        if batch_usable(r.batch, warehouse):
            lots.append(r)
    if frappe.get_cached_value("SC Item", item, "has_batch_no"):
        loose = 0
    lots.sort(key=lambda r: (str(r.expiry_date or "9999-12-31"), str(r.bc or "")))
    return [(r.batch, flt(r.q)) for r in lots], flt(loose)


def _allocate_lots(item, warehouse, qty, prefer=None, used=None):
    """UX-R8-G1-01: chia qty vào lô ghim (nếu còn dùng được) rồi các lô khác theo FEFO; trả ([(lô, SL)], SL còn thiếu lô).
    `used` cộng dồn SL đã chia trong cùng phiếu để hai dòng không lấy trùng một phần tồn."""
    used = used if used is not None else {}
    lots, _loose = _usable_lots(item, warehouse)
    if prefer:
        lots = sorted(lots, key=lambda x: 0 if x[0] == prefer else 1)
    out, left = [], flt(qty)
    for b, q in lots:
        if left <= 1e-9:
            break
        avail = q - used.get(b, 0)
        take = min(left, avail)
        if take > 1e-9:
            out.append((b, take))
            used[b] = used.get(b, 0) + take
            left -= take
    return out, left  # phần còn lại: hàng không lô (vật tư không quản lý lô)


def usable_qty_at(item, warehouse):
    """UX-V68-05 / V71: tồn dùng được tại kho cấp — hàng không lô + các lô dùng được tại đúng kho đó."""
    rows = frappe.db.sql("""SELECT IFNULL(batch, '') batch, SUM(qty_change) q FROM `tabSC Stock Ledger Entry`
        WHERE item = %s AND warehouse = %s AND is_cancelled = 0 GROUP BY IFNULL(batch, '')""", (item, warehouse), as_dict=True)
    # UX-V99-01: lô âm (dữ liệu sai) không trừ vào lô còn hàng — cùng cách tính với check_stock_match_for_dr
    return flt(sum(flt(r.q) for r in rows if flt(r.q) > 0 and (not r.batch or batch_usable(r.batch, warehouse))))


def batch_usable(batch, warehouse=None):
    """UX-V69-03 / V71: một định nghĩa "dùng được" chung (yêu cầu cấp phát, FEFO, phiếu xuất cấp phát).
    Trạng thái xét theo kho (lô biệt trữ một phần ở kho tạm thì phần ở kho thường vẫn dùng được)."""
    b = frappe.db.get_value("SC Batch", batch, ["blocked", "disabled", "qc_status", "sc_batch_status"], as_dict=True)
    if not b:
        return True
    from supplycore.utils.batch_status import qc_usable  # UX-R9-G2-01: định nghĩa QC dùng được chung
    if b.blocked or b.disabled or not qc_usable(b.qc_status):
        return False
    if warehouse:
        from supplycore.utils.batch_status import AVAILABLE, lot_status_at
        return lot_status_at(batch, warehouse, b.sc_batch_status or "") == AVAILABLE
    return (b.sc_batch_status or "") in ("", "Khả dụng")