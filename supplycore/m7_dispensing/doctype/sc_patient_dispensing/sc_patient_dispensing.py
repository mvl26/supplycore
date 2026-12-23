"""SC Patient Dispensing — UC-22 ghi nhận sử dụng VT cho BN + BHYT calc."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class SCPatientDispensing(Document):

    def validate(self):
        self._fill_from_request()  # UX-R2-G1-01
        # F31-BR01 / UX-B02: định danh bằng mã lượt khám; trường patient chỉ còn cho dữ liệu cũ
        if self.encounter_id:
            self.encounter_id = self.encounter_id.strip()
        if not (self.encounter_id or self.patient):
            frappe.throw(_("Nhập Mã lượt khám (HIS)"))
        for r in self.items:
            # UX-V31-D20-01: mọi dòng phải có kho xuất — không kho thì không trừ kho, không kiểm tồn, đơn giá gõ tay lọt vào BHYT
            if r.item and not r.warehouse and not self.flags.get("from_his_import"):
                frappe.throw(_("Dòng {0} ({1}): chọn Kho xuất").format(r.idx, r.item), title=_("Thiếu kho"))
            if flt(r.qty) <= 0:  # UX-D3-07
                frappe.throw(_("Dòng {0} ({1}): số lượng phải lớn hơn 0").format(r.idx, r.item), title=_("Số lượng không hợp lệ"))
            # UX-D3-06: vật tư quản lý lô phải ghi lô (trừ khi đã xuất qua phiếu xuất kho của yêu cầu cấp phát)
            if (r.item and not r.batch and not self._issued_by_stock_entry()
                    and frappe.get_cached_value("SC Item", r.item, "has_batch_no")):
                frappe.throw(_("Dòng {0}: {1} quản lý theo lô — chọn lô cấp cho người bệnh.").format(r.idx, r.item), title=_("Thiếu lô"))
        self._enforce_no_blocked_batch()
        self._enforce_no_negative_stock()
        self._set_unit_cost()
        self._calculate_bhyt()
        self._compute_totals()

    def _fill_from_request(self):
        """UX-R2-G1-01: phiếu lấy từ Yêu cầu cấp phát — chép mã lượt khám, phiếu xuất, kho xuất (và lô khi phiếu xuất
        chỉ có một lô cho vật tư) để không phải gõ lại và lấy được giá vốn."""
        if self.docstatus != 0 or not self.get("dispensing_request"):
            return
        dr = frappe.db.get_value("SC Dispensing Request", self.dispensing_request,
                                 ["encounter_id", "patient", "stock_entry", "from_warehouse", "department"], as_dict=True)
        if not dr:
            return
        if not self.encounter_id and not self.patient:
            self.encounter_id, self.patient = dr.encounter_id, (dr.patient if not dr.encounter_id else None)
        if not self.ward and dr.department:
            self.ward = dr.department
        # UX-R4-G1-01: có mã lượt khám thì không lưu người bệnh (F31-BR01) nhưng vẫn phải giữ quyền lợi BHYT:
        # chỉ chép loại thẻ + tỷ lệ chi trả (không phải thông tin định danh) từ người bệnh của yêu cầu.
        # UX-R9-G1-02 (tạm, chờ BA chốt cách tính BHYT cho phiếu từ yêu cầu): yêu cầu không gắn người bệnh thì lấy người
        # bệnh của lượt khám (yêu cầu / phiếu cấp trước cùng mã lượt khám)
        src_patient = dr.patient
        if not src_patient and self.encounter_id:
            from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import patient_for_encounter
            src_patient = patient_for_encounter(self.encounter_id)
        self.flags.bhyt_patient_known = bool(src_patient)
        if self.encounter_id and not self.patient and src_patient and not self.get("bhyt_payment_rate"):
            p = frappe.db.get_value("SC Patient", src_patient, ["bhyt_card_no", "bhyt_type", "bhyt_payment_rate"], as_dict=True)
            if p and (p.bhyt_card_no or "").strip() and flt(p.bhyt_payment_rate) > 0:
                self.bhyt_type, self.bhyt_payment_rate = p.bhyt_type, p.bhyt_payment_rate
        se = None
        if dr.stock_entry and frappe.db.get_value("SC Stock Entry", dr.stock_entry, "docstatus") == 1:
            se = dr.stock_entry
        if se and not self.get("stock_entry"):
            self.stock_entry = se
        se_rows, se_wh = {}, None
        if se:
            se_wh = frappe.db.get_value("SC Stock Entry", se, "from_warehouse")
            # UX-R9-G1-03: lô từ mọi phiếu xuất đã ghi sổ của yêu cầu (cấp nhiều lần), không chỉ phiếu gần nhất
            ses = [x[0] for x in frappe.db.sql("""SELECT name FROM `tabSC Stock Entry` WHERE docstatus = 1 AND purpose = %s
                ORDER BY creation""", (f"Dispensing Request {self.dispensing_request}",))]
            if se not in ses:
                ses.append(se)
            order = {n: i for i, n in enumerate(ses)}
            items = frappe.get_all("SC Stock Entry Item", filters={"parent": ["in", ses]},
                                   fields=["parent", "item", "batch", "stock_qty", "qty", "idx"], order_by="idx asc")
            for x in sorted(items, key=lambda x: (order.get(x.get("parent"), 0), x.get("idx") or 0)):
                se_rows.setdefault(x.item, []).append(x)
        new_rows = []
        for r in self.items:
            rows = se_rows.get(r.item) or []
            if not r.warehouse:
                r.warehouse = se_wh or dr.from_warehouse
            if not r.batch:
                batches = [x for x in rows if x.batch]
                if len({x.batch for x in batches}) == 1:
                    r.batch = batches[0].batch
                elif batches:
                    # UX-R3-G1-02: phiếu xuất nhiều lô → tách dòng theo lô (SL theo lô của phiếu xuất)
                    need = flt(r.qty)
                    for x in batches:
                        if need <= 1e-9:
                            break
                        q = min(need, flt(x.stock_qty) or flt(x.qty))
                        if q <= 0:
                            continue
                        d = r.as_dict(no_default_fields=True)
                        d.update({"batch": x.batch, "qty": q, "name": None})
                        new_rows.append(d)
                        need -= q
                    if need > 1e-9:
                        d = r.as_dict(no_default_fields=True)
                        d.update({"qty": need, "name": None})
                        new_rows.append(d)
                    continue
            new_rows.append(r)
        if any(isinstance(x, dict) for x in new_rows):
            self.set("items", [])
            for x in new_rows:
                self.append("items", x if isinstance(x, dict) else x.as_dict(no_default_fields=True))

    def _set_unit_cost(self):
        """UX-V55-01: đơn giá = giá vốn của lô tại kho (không cho sửa tay) — dùng để tính BHYT và giá trị xuất kho."""
        if self.docstatus != 0 or self.flags.get("from_his_import"):
            return
        from supplycore.utils.disposal import _valuation
        # UX-V31-D20-01: đã xuất qua phiếu xuất kho → lấy đúng giá vốn đã xuất của phiếu đó
        se_rate = {}
        if self._issued_by_stock_entry():
            se = self.get("stock_entry") or frappe.db.get_value("SC Dispensing Request", self.dispensing_request, "stock_entry")
            for x in frappe.get_all("SC Stock Entry Item", filters={"parent": se}, fields=["item", "batch", "valuation_rate"]):
                if flt(x.valuation_rate) > 0:
                    se_rate.setdefault((x.item, x.batch or None), flt(x.valuation_rate))
                    se_rate.setdefault((x.item, None), flt(x.valuation_rate))
        for row in self.items:
            if not row.item:
                continue
            rate = se_rate.get((row.item, row.batch or None)) or se_rate.get((row.item, None)) or (
                _valuation(row.item, row.warehouse, row.batch or None) if row.warehouse else 0)
            if rate <= 0:  # UX-V31-D20-01: không có giá vốn → không cho ghi nhận theo giá gõ tay
                frappe.throw(_("Dòng {0} ({1}): chưa có giá vốn tại kho {2} — không ghi nhận được. Kiểm tra phiếu nhập / tồn kho.").format(
                    row.idx, row.item, row.warehouse or "—"), title=_("Thiếu giá vốn"))
            row.unit_cost = rate

    def _enforce_no_blocked_batch(self):
        """UC-30 step 4: PD không được dùng batch đang bị recall (blocked)."""
        for row in self.items:
            if not row.batch:
                continue
            b = frappe.db.get_value("SC Batch", row.batch,
                                     ["blocked", "block_reason"], as_dict=True)
            if b and b.blocked:
                frappe.throw(_(  # UX-R10-G2-08: câu báo tiếng Việt, mã để cuối
                    "Lô {0} đang bị thu hồi / khóa{1} — không cấp phát cho người bệnh được. "
                    "Chọn lô khác. (Mã: SC-E-RCL-BATCH-RECALLED)"
                ).format(row.batch, (" — " + b.block_reason) if b.block_reason else ""), title=_("Lô đang bị khóa"))

    def _issued_by_stock_entry(self):
        """UX-D3-04: phiếu cấp cho người bệnh lập từ yêu cầu cấp phát đã có phiếu xuất kho ghi sổ → hàng đã trừ kho
        ở phiếu xuất; phiếu này chỉ ghi nhận cấp cho người bệnh / BHYT, không trừ kho lần hai."""
        if self.get("stock_entry") and frappe.db.get_value("SC Stock Entry", self.stock_entry, "docstatus") == 1:
            return True
        # UX-RT-G1-04: lập tay nhưng yêu cầu cấp phát đã xuất kho bằng phiếu xuất ghi sổ
        if self.get("dispensing_request"):
            se = frappe.db.get_value("SC Dispensing Request", self.dispensing_request, "stock_entry")
            return bool(se) and frappe.db.get_value("SC Stock Entry", se, "docstatus") == 1
        return False

    def _enforce_no_negative_stock(self):
        """BUG-001: Chặn cấp phát vượt tồn khả dụng (loại QC Pending/Rejected)."""
        # UX-D13-01: kiểm cả lúc ghi sổ, có khóa theo mặt hàng
        if self.docstatus == 2 or self._issued_by_stock_entry():
            return
        if self.docstatus == 1:
            items = sorted({r.item for r in self.items if r.item})
            if items:
                frappe.db.sql("SELECT name FROM `tabSC Item` WHERE name IN %s ORDER BY name FOR UPDATE", (tuple(items),))
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        demand = {}
        for r in self.items:
            if not (r.item and r.qty and r.warehouse):
                continue
            key = (r.item, r.warehouse, r.batch or None)
            demand[key] = demand.get(key, 0) + flt(r.qty)
        for (item, warehouse, batch), need in demand.items():
            avail = SCStockLedgerEntry.get_available_qty(item, warehouse, batch)
            if need > avail:
                batch_label = f" lô {batch}" if batch else ""
                frappe.throw(_(
                    "Không đủ tồn khả dụng cho {0}{1} tại kho {2}: "
                    "cần {3}, còn {4} (không tính lô chờ kiểm nhập, không đạt hoặc bị khóa)."
                ).format(item, batch_label, warehouse,
                         *[__import__("supplycore.utils.printing", fromlist=["fmt_qty"]).fmt_qty(x) for x in (need, avail)]),  # UX-R9-G2-08: 15,5
                    title=_("Không đủ tồn kho (Mã: SC-E010)"))  # UX-R10-G2-08

    def on_submit(self):
        self._post_stock_ledger()
        if self.dispensing_request and frappe.db.exists("SC Dispensing Request", self.dispensing_request):
            frappe.db.set_value("SC Dispensing Request", self.dispensing_request,
                                 {"status": "Dispensed", "patient_dispensing": self.name})  # UX-R2-G1-01
            from supplycore.utils.urgent_request import sync_flags
            sync_flags("SC Dispensing Request", self.dispensing_request)  # UX-R7-G1-05

    def on_cancel(self):
        self._reverse_stock_ledger()
        if self.dispensing_request and frappe.db.get_value("SC Dispensing Request", self.dispensing_request,
                                                           "patient_dispensing") in (self.name, None):
            frappe.db.set_value("SC Dispensing Request", self.dispensing_request,
                                {"status": "Issued", "patient_dispensing": None})  # UX-R2-G1-01
            from supplycore.utils.urgent_request import sync_flags
            sync_flags("SC Dispensing Request", self.dispensing_request)  # UX-R7-G1-05

    def _post_stock_ledger(self):
        """UC-22: PD submit → SLE âm để giảm tồn kho per item+batch+warehouse."""
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        if self._issued_by_stock_entry():  # UX-D3-04: đã trừ kho ở phiếu xuất của yêu cầu cấp phát
            return
        for r in self.items:
            if not (r.item and r.qty and r.warehouse):
                continue
            SCStockLedgerEntry.post(
                item=r.item, warehouse=r.warehouse,
                qty_change=-flt(r.qty),
                valuation_rate=flt(r.unit_cost),
                voucher_type="SC Patient Dispensing",
                voucher_no=self.name, voucher_detail_no=r.name,
                batch=r.batch,
                posting_date=self.dispensing_date,
                remarks=f"Cấp phát lượt khám {self.encounter_id or self.name}",
            )

    def _reverse_stock_ledger(self):
        """Cancel PD → post SLE đảo dấu."""
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        sles = frappe.get_all("SC Stock Ledger Entry",
            filters={"voucher_type": "SC Patient Dispensing", "voucher_no": self.name,
                      "is_cancelled": 0},
            fields=["name", "item", "warehouse", "batch", "qty_change", "valuation_rate"])
        for s in sles:
            SCStockLedgerEntry.post(
                item=s.item, warehouse=s.warehouse,
                qty_change=-flt(s.qty_change),
                valuation_rate=flt(s.valuation_rate),
                voucher_type="SC Patient Dispensing", voucher_no=self.name,
                voucher_detail_no=s.name + "-CANCEL",
                batch=s.batch,
                remarks=f"Cancel PD {self.name}",
            )
            frappe.db.set_value("SC Stock Ledger Entry", s.name, "is_cancelled", 1)
            # Cặp gốc + đối ứng cùng is_cancelled = 1: tổng (lọc is_cancelled = 0) không bị trừ hai lần
            frappe.db.sql("UPDATE `tabSC Stock Ledger Entry` SET is_cancelled = 1 WHERE voucher_detail_no = %s",
                          (s.name + "-CANCEL",))

    def _calculate_bhyt(self):
        """Per-row BHYT calc với UC-22 luồng 2a + ngoại lệ config thay đổi."""
        from supplycore.api.bhyt import get_active_config

        no_bhyt_card = not (self.bhyt_card_no and str(self.bhyt_card_no).strip())
        if no_bhyt_card and self.encounter_id and not self.patient and flt(self.bhyt_payment_rate) > 0:
            no_bhyt_card = False  # UX-R4-G1-01: quyền lợi BHYT chép từ yêu cầu (lượt khám), không lưu số thẻ
        if no_bhyt_card:
            self.bhyt_payment_rate = 0  # UX-V35-08: không thẻ BHYT → tỷ lệ 0%, khớp "tự trả 100%"
        patient_rate = flt(self.bhyt_payment_rate) if self.bhyt_payment_rate else None

        any_config_changed = False

        for row in self.items:
            row.total_cost = flt(row.qty) * flt(row.unit_cost)

            # UC-22 2a: BN không thẻ BHYT → tự trả 100%
            if no_bhyt_card:
                row.bhyt_code = None
                row.bhyt_group = None
                row.bhyt_rate = 0
                row.ceiling_price = 0
                row.bhyt_amount = 0
                row.ceiling_overage = 0
                row.patient_pays = row.total_cost
                row.bhyt_config_changed = 0
                continue

            cfg = get_active_config(row.item, on_date=str(self.dispensing_date) if self.dispensing_date else None)
            if not cfg:
                # UC-22 3a: VT không có BHYT config → BN trả 100%
                row.bhyt_code = None
                row.bhyt_group = None
                row.bhyt_rate = 0
                row.ceiling_price = 0
                row.bhyt_amount = 0
                row.ceiling_overage = 0
                row.patient_pays = row.total_cost
                row.bhyt_config_changed = 0
                continue

            row.bhyt_code = cfg.get("bhyt_code")
            row.bhyt_group = cfg.get("bhyt_group")
            cfg_rate = flt(cfg.get("payment_rate") or 0)
            effective_rate = cfg_rate
            if patient_rate is not None and patient_rate < cfg_rate:
                effective_rate = patient_rate
            row.bhyt_rate = effective_rate

            # UX-R10-G1-09 (RT-G1-09): trần ≤ 0 (âm / dữ liệu cũ không hợp lệ) = không áp trần như trần trống;
            # phần vượt trần không âm và không quá thành tiền
            ceiling = max(flt(cfg.get("ceiling_price") or 0), 0)
            row.ceiling_price = ceiling
            cap_unit = flt(row.unit_cost)
            ceiling_overage = 0
            if ceiling > 0 and flt(row.unit_cost) > ceiling:
                cap_unit = ceiling
                ceiling_overage = flt(row.qty) * (flt(row.unit_cost) - ceiling)
            ceiling_overage = min(max(ceiling_overage, 0), max(flt(row.total_cost), 0))

            effective_rate = min(max(effective_rate, 0), 100)  # UX-D3-05
            bhyt_eligible = flt(row.qty) * max(cap_unit, 0)
            bhyt_amount = bhyt_eligible * effective_rate / 100.0
            bhyt_amount = min(max(bhyt_amount, 0), max(flt(row.total_cost), 0))  # UX-D3-05: BHYT trả trong [0, thành tiền]
            row.bhyt_amount = round(bhyt_amount, 2)
            row.ceiling_overage = round(ceiling_overage, 2)
            row.patient_pays = round(flt(row.total_cost) - bhyt_amount, 2)

            # UC-22 ngoại lệ: detect config change
            # UX-R5-G1-02: so cấu hình BHYT áp cho phiếu trước với cấu hình hiện tại — không so với tỷ lệ
            # của người bệnh trên phiếu trước (dòng PD lưu tỷ lệ đã giới hạn theo thẻ, ví dụ 95% < 100% của mã)
            last = frappe.db.sql("""
                SELECT i.ceiling_price, p.dispensing_date FROM `tabSC PD Item` i
                JOIN `tabSC Patient Dispensing` p ON p.name = i.parent
                WHERE i.item = %s AND i.parent != %s AND IFNULL(i.bhyt_code, '') != ''
                ORDER BY i.creation DESC LIMIT 1
            """, (row.item, self.name or ""), as_dict=True)
            row.bhyt_config_changed = 0
            if last:
                prev_cfg = get_active_config(row.item, on_date=str(last[0]["dispensing_date"])) if last[0]["dispensing_date"] else None
                if prev_cfg:
                    changed = (flt(prev_cfg.get("payment_rate") or 0) != cfg_rate
                               or flt(prev_cfg.get("ceiling_price") or 0) != ceiling)
                else:
                    prev_ceiling = flt(last[0]["ceiling_price"])
                    changed = bool(prev_ceiling and prev_ceiling != ceiling)
                if changed:
                    row.bhyt_config_changed = 1
                    any_config_changed = True

        # Warnings
        if no_bhyt_card and self.is_new():
            # UX-R9-G1-02: chưa xác định người bệnh thì không khẳng định "không có thẻ" (tạm, chờ BA chốt cách tính BHYT
            # cho phiếu từ yêu cầu)
            if not self.patient and not self.flags.get("bhyt_patient_known"):
                msg = _("⚠ Chưa chọn bệnh nhân — chưa xác định được thẻ BHYT, tạm tính người bệnh tự trả 100%. "
                        "Chọn Bệnh nhân trên yêu cầu cấp phát để tính BHYT.")
            else:
                msg = _("⚠ BN không có thẻ BHYT — chi phí tự trả 100%")
            frappe.msgprint(msg, indicator="orange", alert=True)
        if any_config_changed and self.is_new():
            frappe.msgprint(
                _("⚠ Mã BHYT có thay đổi quy định — kiểm tra cấu hình trước khi tiếp tục"),
                indicator="orange", alert=True,
            )

    def _compute_totals(self):
        self.total_cost = sum(flt(r.total_cost) for r in self.items)
        self.bhyt_covered = sum(flt(r.bhyt_amount) for r in self.items)
        self.patient_pays = sum(flt(r.patient_pays) for r in self.items)
        self.ceiling_overage = sum(flt(r.ceiling_overage) for r in self.items)


class SCPDItem(Document):
    pass


# ----------------------------------------------------------------------
# UC-22 helpers (whitelisted)
# ----------------------------------------------------------------------

@frappe.whitelist()
def lookup_patient_by_bhyt(card_no: str) -> dict:
    # F31-BR01: SupplyCore không tra người bệnh theo số thẻ BHYT nữa — tra trên HIS
    frappe.throw(_("SupplyCore không lưu thông tin người bệnh; tra cứu theo số thẻ BHYT trên HIS."))
    """UC-22 step 2: search SC Patient by bhyt_card_no LIKE."""
    if not card_no:
        return {"patients": []}
    rows = frappe.db.sql("""
        SELECT name, patient_id, patient_name, bhyt_card_no,
               bhyt_type, bhyt_payment_rate
        FROM `tabSC Patient`
        WHERE disabled = 0 AND bhyt_card_no LIKE %s
        LIMIT 10
    """, f"%{card_no}%", as_dict=True)
    return {"patients": rows}


@frappe.whitelist()
def get_dispensed_items_for_dr(dr_name: str) -> list:
    """UC-22 step 3: list items đã cấp từ DR (qua SE linked)."""
    dr = frappe.db.get_value("SC Dispensing Request", dr_name,
                               ["stock_entry"], as_dict=True)
    if not dr or not dr.stock_entry:
        return []
    return frappe.db.sql("""
        SELECT sei.item, i.item_name, sei.uom,
               sei.qty AS dispensed_qty, sei.batch,
               sei.valuation_rate AS unit_cost
        FROM `tabSC Stock Entry Item` sei
        JOIN `tabSC Item` i ON i.name = sei.item
        WHERE sei.parent = %s
    """, dr.stock_entry, as_dict=True)


@frappe.whitelist()
def get_patient_dispense_history(patient: str, from_date: str = None,
                                   to_date: str = None) -> dict:
    """UC-22 step 7: summary chi phí của BN per period."""
    cond = []
    params = {"patient": patient}
    if from_date:
        cond.append("pd.dispensing_date >= %(fd)s")
        params["fd"] = from_date
    if to_date:
        cond.append("pd.dispensing_date <= %(td)s")
        params["td"] = to_date
    where = "AND " + " AND ".join(cond) if cond else ""
    rows = frappe.db.sql(f"""
        SELECT pd.name, pd.dispensing_date,
               pd.total_cost, pd.bhyt_covered, pd.patient_pays,
               pd.docstatus
        FROM `tabSC Patient Dispensing` pd
        WHERE pd.patient = %(patient)s AND pd.docstatus != 2 {where}
        ORDER BY pd.dispensing_date DESC
    """, params, as_dict=True)
    return {
        "patient": patient,
        "count": len(rows),
        "total_cost": sum(flt(r["total_cost"]) for r in rows),
        "bhyt_covered": sum(flt(r["bhyt_covered"]) for r in rows),
        "patient_pays": sum(flt(r["patient_pays"]) for r in rows),
        "records": rows,
    }
