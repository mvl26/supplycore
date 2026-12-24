"""SC Purchase Receipt — replaces ERPNext PR.

Submit:
  1. Tự tạo SC Batch nếu row có expiry_date + chưa có batch_no
  2. Ghi SC Stock Ledger Entry (+qty)
  3. Auto-tạo SC Quality Inspection cho mọi item nếu qc_required=1 (M3)
  4. Cập nhật received_qty cho SC Purchase Order Item
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, today, getdate

# 5 tiêu chí QC nhập kho mẫu — seed sẵn cho mỗi SC Quality Inspection auto-tạo (KCS thêm/bớt được).
# Giữ ĐỒNG BỘ với frontend schemas.js → 'SC Quality Inspection'.items.defaultRows
_DEFAULT_QI_CRITERIA = [
    "Bao bì, nhãn mác nguyên vẹn, đầy đủ thông tin",
    "Số lô khớp chứng từ",
    "Hạn sử dụng còn đủ theo quy định",
    "Quy cách, số lượng đúng đặt hàng",
    "Cảm quan đạt (màu sắc, hình thức, không hư hỏng/biến chất)",
]


def _n(v):
    """UX-V36-12: số trong câu báo — 8, 6 (không 8.0), phân cách kiểu Việt."""
    v = flt(v)
    return f"{v:,.3f}".rstrip("0").rstrip(".").replace(",", "X").replace(".", ",").replace("X", ".")


class SCPurchaseReceipt(Document):

    def _validate_links(self):
        # UX-R7-G1-03: v16 kiểm link trước before_validate → báo câu riêng về mã vật tư sai trước câu lõi
        from supplycore.utils.item_master import check_item_links
        check_item_links(self)
        super()._validate_links()


    def validate(self):
        from supplycore.utils.stock_count import check_doc_qty_max
        check_doc_qty_max(self)  # UX-R8-G2-03: SL quá lớn → câu tiếng Việt, không lỗi tràn cột 500
        from supplycore.utils.validators import validate_supplier, validate_warehouse
        validate_supplier(self.supplier)
        validate_warehouse(self.to_warehouse, label=_("Kho đích"))
        self._check_po_supplier()  # UX-V91-01
        self._lock_po_rates()
        self._validate_return()
        self._compute_totals()
        self._validate_expiry()
        self._validate_lines_on_save()  # UX-R2-G1 M23-06/07
        self._compute_over_receipt()
        self._check_over_receipt_ack()
        self._warn_over_confirmed()  # UX-R13-G1-06
        self._warn_no_po()
        if self.docstatus == 0 and not self.qc_status:
            self.qc_status = "Pending"

    def _validate_lines_on_save(self):
        """UX-R2-G1 M23-06: dòng SL 0 chặn ngay khi lưu (trước chỉ chặn khi ghi sổ).
        M23-07: ngày sản xuất không được sau ngày nhập của phiếu (cả phiếu lùi ngày)."""
        if self.docstatus == 2:
            return
        zero = [str(r.idx) for r in self.items if flt(r.qty) <= 0]
        if zero:
            frappe.throw(_("Dòng {0}: số lượng phải lớn hơn 0 — xóa dòng không nhận hoặc nhập số thực nhận.").format(", ".join(zero)),
                         title=_("Số lượng bằng 0"))
        if self.posting_date:
            from frappe.utils import getdate
            late = [r for r in self.items if r.get("manufacturing_date") and getdate(r.manufacturing_date) > getdate(self.posting_date)]
            if late:
                frappe.throw(_("Ngày sản xuất sau ngày nhập {0}: {1} — kiểm tra lại NSX trên bao bì.").format(
                    frappe.format(self.posting_date, {"fieldtype": "Date"}),
                    "; ".join(_("dòng {0} ({1}) NSX {2}").format(r.idx, r.item, frappe.format(r.manufacturing_date, {"fieldtype": "Date"}))
                              for r in late)), title=_("Ngày sản xuất không hợp lệ"))

    def _validate_return(self):
        """UX-V35-01: phiếu trả NCC — không qua KCS; theo phiếu nhập gốc thì đúng NCC, đúng lô, đơn giá gốc,
        SL trả không vượt SL đã nhập trừ phần đã trả."""
        if not self.is_return:
            return
        self.qc_required = 0
        if self.qc_status == "Pending":
            self.qc_status = None
        if not self.return_against:
            return
        src = frappe.get_doc("SC Purchase Receipt", self.return_against)
        if src.docstatus != 1 or src.is_return:
            frappe.throw(_("Phiếu nhập gốc {0} phải là phiếu nhập đã ghi sổ").format(src.name))
        if src.supplier != self.supplier:
            frappe.throw(_("Phiếu nhập gốc {0} thuộc NCC khác").format(src.name))
        got = {}
        for r in src.items:
            k = (r.item, r.batch_no)
            got.setdefault(k, {"qty": 0, "rate": flt(r.rate)})["qty"] += flt(r.qty)
        returned = {}
        for r in frappe.db.sql("""SELECT i.item, i.batch_no, SUM(i.qty) q FROM `tabSC Purchase Receipt Item` i
                JOIN `tabSC Purchase Receipt` p ON p.name = i.parent
                WHERE p.return_against = %s AND p.docstatus = 1 AND p.name != %s GROUP BY i.item, i.batch_no""",
                               (src.name, self.name or ""), as_dict=True):
            returned[(r.item, r.batch_no)] = flt(r.q)
        mine = {}
        for r in self.items:
            k = (r.item, r.batch_no)
            if k not in got:
                frappe.throw(_("Dòng {0}: {1} lô {2} không có trong phiếu nhập gốc {3}").format(
                    r.idx, r.item, r.batch_no or "—", src.name), title=_("Sai dòng trả"))
            if flt(r.rate) <= 0:
                r.rate = got[k]["rate"]
            mine[k] = mine.get(k, 0) + flt(r.qty)
        for k, q in mine.items():
            left = got[k]["qty"] - returned.get(k, 0)
            if q > left + 1e-9:
                frappe.throw(_("{0} lô {1}: trả {2} vượt số còn trả được {3} (đã nhập {4}, đã trả {5})").format(
                    k[0], k[1] or "—", _n(q), _n(left), _n(got[k]["qty"]), _n(returned.get(k, 0))), title=_("Vượt số đã nhập"))

    @frappe.whitelist()
    def make_return(self):
        """UX-V35-01: lập phiếu trả NCC nháp từ phiếu nhập này — mỗi lô theo nơi đang tồn."""
        if self.docstatus != 1 or self.is_return:
            frappe.throw(_("Chỉ lập phiếu trả từ phiếu nhập đã ghi sổ"))
        if not frappe.has_permission("SC Purchase Receipt", "create"):
            frappe.throw(_("Không có quyền lập phiếu trả NCC"), frappe.PermissionError)
        from supplycore.utils.batch_status import _pending_mode
        if _pending_mode() and self.qc_required and not self.inspection_record:  # UX-V96-03
            frappe.throw(_("Phiếu nhập {0} chưa có biên bản kiểm nhập. Lập biên bản trước; lô không đạt được tự lập phiếu trả NCC khi Chủ tịch hội đồng ký.").format(self.name),
                         title=_("Chưa có biên bản kiểm nhập"))
        # UX-V82-02: đã có phiếu trả nháp (kể cả phiếu tự lập khi ký biên bản) → mở phiếu đó, không lập phiếu thứ hai
        draft = frappe.db.get_value("SC Purchase Receipt", {"return_against": self.name, "is_return": 1, "docstatus": 0}, "name")
        if draft:
            return {"return_pr": draft}
        from supplycore.utils import batch_status as _bs
        rejected_lots = set()
        if self.get("inspection_record") and frappe.db.get_value("SC Receiving Inspection Record", self.inspection_record, "docstatus") == 1:
            rejected_lots = set(frappe.get_all("SC Inspection Record Item", filters={"parent": self.inspection_record,
                                "purchase_receipt": self.name, "qty_rejected": [">", 0]}, pluck="batch_no"))
            # UX-V83-02: lô không đạt đã trả hết khỏi kho tạm → cho trả các lô còn lại (kể cả lô đạt ở kho thường)
            rejected_lots = {b for b in rejected_lots if b and any(
                _bs.wh_role(x.warehouse) != _bs.NORMAL for x in _bs.stock_by_wh(b))}
        ret = frappe.new_doc("SC Purchase Receipt")
        ret.update({"supplier": self.supplier, "is_return": 1, "return_against": self.name, "posting_date": today(),
                    "purchase_order": None, "qc_required": 0,
                    "return_reason": _("Trả NCC theo phiếu nhập {0}").format(self.name)})
        for r in self.items:
            if not r.batch_no:
                continue
            # UX-V82-02: biên bản có lô không đạt → phiếu trả chỉ lấy lô không đạt ở kho tạm (biệt trữ); lô đạt trả sau thì xóa dòng
            if rejected_lots and r.batch_no not in rejected_lots:
                continue
            for s in frappe.db.sql("""SELECT warehouse, SUM(qty_change) q FROM `tabSC Stock Ledger Entry`
                    WHERE batch = %s AND item = %s AND is_cancelled = 0 GROUP BY warehouse HAVING q > 0""",
                                   (r.batch_no, r.item), as_dict=True):
                if rejected_lots and _bs.wh_role(s.warehouse) == _bs.NORMAL:
                    continue
                ret.append("items", {"item": r.item, "uom": r.uom, "conversion_factor": r.get("conversion_factor") or 1,
                                     "batch_no": r.batch_no, "supplier_batch_no": r.supplier_batch_no,
                                     "expiry_date": r.expiry_date, "warehouse": s.warehouse,
                                     "qty": min(flt(s.q) / flt(r.get("conversion_factor") or 1), flt(r.qty)),
                                     "rate": flt(r.rate)})
        if not ret.items:
            frappe.throw(_("Hàng của phiếu nhập {0} không còn tồn để trả").format(self.name))
        ret.to_warehouse = ret.items[0].warehouse
        ret.insert()
        return {"return_pr": ret.name}

    def _check_po_supplier(self):
        """UX-V91-01: phiếu nhập theo đơn mua phải cùng NCC với đơn (không ghi nhận / công nợ sai NCC)."""
        if self.is_return or not self.purchase_order or self.docstatus == 2:
            return
        po_sup = frappe.db.get_value("SC Purchase Order", self.purchase_order, "supplier")
        if po_sup and self.supplier and po_sup != self.supplier:
            names = {k: frappe.db.get_value("SC Supplier", k, "supplier_name") or k for k in (self.supplier, po_sup)}
            frappe.throw(_("NCC của phiếu nhập ({0}) khác NCC của đơn mua {1} ({2}). Chọn đúng NCC của đơn hoặc bỏ đơn mua tham chiếu.").format(
                names[self.supplier], self.purchase_order, names[po_sup]), title=_("Sai NCC so với đơn mua"))

    def _check_return_stock(self):
        """UX-V90-01: phiếu trả NCC không được xuất vượt tồn của lô tại kho xuất (tránh tồn âm)."""
        from supplycore.utils.batch_status import receiving_warehouse
        need = {}
        for r in self.items:
            wh = receiving_warehouse(self, r)
            k = (r.item, r.batch_no or "", wh)
            need[k] = need.get(k, 0) + flt(r.qty) * (flt(r.get("conversion_factor")) or 1)
        short = []
        for (item, batch, wh), q in need.items():
            bal = flt(frappe.db.sql("""SELECT COALESCE(SUM(qty_change), 0) FROM `tabSC Stock Ledger Entry`
                WHERE item = %s AND warehouse = %s AND COALESCE(batch, '') = %s AND is_cancelled = 0""", (item, wh, batch))[0][0])
            if q > bal + 1e-9:
                short.append(_("{0} lô {1} tại {2}: trả {3}, tồn {4}").format(item, batch or "—", wh, _n(q), _n(bal)))
        if short:
            frappe.throw(_("Không đủ tồn để trả NCC: {0}. Kiểm lại kho xuất / lô trên dòng.").format("; ".join(short)),
                         title=_("Vượt tồn"))

    def _check_over_receipt_ack(self):
        """UX-V26-04: chỉ Trưởng phòng VT / Trưởng khoa Dược (Quản lý) xác nhận nhận vượt."""
        if not self.over_receipt_acknowledged or not getattr(frappe.local, "request", None):
            return
        before = self.get_doc_before_save()
        if before and before.over_receipt_acknowledged:
            return
        if not ({"SupplyCore Manager", "System Manager"} & set(frappe.get_roles())):
            frappe.throw(_("Chỉ Trưởng phòng VT / Trưởng khoa Dược được xác nhận nhận vượt số lượng đơn"),
                         frappe.PermissionError)

    def _lock_po_rates(self):
        """UX-V26-01 (F17-BR02): đơn giá phiếu nhập theo đơn mua (giá hợp đồng / báo giá đã duyệt) — thủ kho không sửa giá.
        Dòng gắn dòng đơn (po_item_ref) lấy đúng dòng đó; không có thì lấy dòng cùng vật tư của đơn tham chiếu."""
        if self.is_return or self.docstatus != 0 or not self.purchase_order:
            return
        po_rows = frappe.get_all("SC Purchase Order Item", filters={"parent": self.purchase_order},
                                 fields=["name", "item", "rate", "uom", "conversion_factor"])
        by_name = {r.name: r for r in po_rows}
        by_item = {}
        for r in po_rows:
            by_item.setdefault(r.item, r)
        fixed = []
        for r in self.items:
            src = by_name.get(r.get("po_item_ref")) or by_item.get(r.item)
            if not src:
                continue
            # UX-V81-03: dòng thêm tay (tách lô) cùng vật tư → gắn vào dòng đơn mua và kho nhận như dòng gốc
            if not r.get("po_item_ref"):
                r.po_item_ref = src.name
            if not r.get("warehouse") and self.get("to_warehouse"):
                r.warehouse = self.to_warehouse
            want = flt(src.rate)
            if src.uom and r.uom and src.uom != r.uom:
                # HDND-A-05: dòng nhận khác ĐVT của dòng đơn (đơn theo Cái, nhận theo Hộp = 100 Cái) → đơn giá theo ĐVT
                # của dòng = đơn giá đơn ÷ hệ số ĐVT đơn × hệ số ĐVT dòng (750 đ/Cái → 75.000 đ/Hộp)
                from supplycore.utils.item_master import factor
                want = flt(want / (flt(src.conversion_factor) or factor(src.item, src.uom) or 1) * factor(r.item, r.uom), 6)
                if abs(flt(r.rate) - want) > 0.005:
                    r.rate = want
                continue
            if flt(r.rate) != want:
                if flt(r.rate):
                    fixed.append(_("dòng {0}: {1} → {2}").format(r.idx, _vnd(r.rate), _vnd(src.rate)))  # UX-R5-G1-04
                r.rate = want
        if fixed and getattr(frappe.local, "request", None):
            frappe.msgprint(_("Đơn giá phiếu nhập lấy theo đơn mua {0}, không sửa trên phiếu nhập ({1}). "
                              "Giá khác đơn mua xử lý ở hóa đơn / đối chiếu ba chiều.").format(self.purchase_order, "; ".join(fixed)),
                            title=_("Đơn giá theo đơn mua"), indicator="orange", alert=True)

    def _warn_over_confirmed(self):
        """UX-R13-G1-06: đơn NCC xác nhận một phần — nhận vượt SL NCC xác nhận thì cảnh báo (không chặn; vượt SL đặt
        vẫn theo quy tắc nhận vượt đơn ở before_submit)."""
        if self.docstatus != 0 or self.is_return or not self.purchase_order:
            return
        from supplycore.utils.po_dispatch import PARTIAL
        if frappe.db.get_value("SC Purchase Order", self.purchase_order, "sc_supplier_ack") != PARTIAL:
            return
        mine = {}
        for r in self.items:
            if r.get("po_item_ref"):
                mine[r.po_item_ref] = mine.get(r.po_item_ref, 0) + flt(r.qty)
        over = []
        for ref, q in mine.items():
            poi = frappe.db.get_value("SC Purchase Order Item", ref, ["item", "sc_confirmed_qty", "received_qty", "parent"], as_dict=True)
            if not poi or poi.parent != self.purchase_order:
                continue
            left = max(0.0, flt(poi.sc_confirmed_qty) - flt(poi.received_qty))
            if q > left + 1e-9:
                over.append(_("{0}: nhận {1}, NCC xác nhận {2} (đã nhận {3})").format(
                    poi.item, _n(q), _n(poi.sc_confirmed_qty), _n(poi.received_qty)))
        if over:
            frappe.msgprint(_("Nhận vượt SL nhà cung cấp đã xác nhận trên đơn {0}: {1}. Kiểm tra lại hàng thực giao "
                              "(vẫn lưu / ghi nhập được nếu không vượt SL đặt).").format(self.purchase_order, "; ".join(over)),
                            title=_("Vượt SL NCC xác nhận"), indicator="orange", alert=True)

    def _warn_no_po(self):
        """QAv3-BUG-M3-11: cảnh báo (không block) khi tạo PR không có PO.

        Kiểm soát nội bộ 3 chiều (PO-GR-Invoice) yêu cầu PO tham chiếu.
        Trường hợp đặc biệt (mua khẩn cấp, mẫu thử) phải nhập no_po_reason
        — đã có before_submit check. Đây là msgprint cảnh báo sớm.
        """
        if self.docstatus != 0:
            return
        if self.is_return:
            return
        # UX-V16-04: chỉ nhắc khi chưa nhập lý do; lời nhắc tiếng Việt, không viết tắt
        if not self.purchase_order and not (self.no_po_reason or "").strip():
            frappe.msgprint(
                _("Phiếu nhập chưa gắn đơn mua hàng. Hàng nhập nên có đơn mua để đối chiếu đơn mua – phiếu nhập – hóa đơn. "
                  "Nếu mua khẩn cấp hoặc không có đơn mua, nhập \"Lý do không có đơn mua\" trước khi ghi nhập kho."),
                indicator="orange", alert=True,
            )

    def before_submit(self):
        if self.is_return:
            self._check_return_stock()  # UX-V90-01
        # UX-V93-08: dòng số lượng 0 từng ghi sổ được và vẫn sinh phiếu KCS
        zero = [str(r.idx) for r in self.items if flt(r.qty) <= 0]
        if zero:
            frappe.throw(_("Dòng {0}: số lượng phải lớn hơn 0 — xóa dòng không nhận hoặc nhập số thực nhận.").format(", ".join(zero)),
                         title=_("Số lượng bằng 0"))
        # UX-R6-G1-02: không nhận vào phần đã "Đóng phần NCC không giao" (phần đó có thể đã đặt NCC khác) — chặn cả khi đã tích nhận vượt
        closed_rows = [r for r in self.items if not self.is_return and flt(r.over_received_qty) > 0 and flt(r.get("po_closed_qty")) > 0]
        if closed_rows:
            frappe.throw(_("Đơn mua {0} đã đóng phần NCC không giao — không nhận vào phần đã đóng ({1}). "
                           "Sửa SL nhận về đúng phần còn lại; hàng giao thêm thì nhận theo đơn mua mới.").format(
                self.purchase_order, "; ".join(_("dòng {0} ({1}): nhận {2}, đã đóng {3}, đơn còn được nhận {4}").format(
                    r.idx, r.item, _n(r.qty), _n(r.po_closed_qty), _n(r.po_qty)) for r in closed_rows)),
                title=_("Phần đơn đã đóng"))
        if self.has_over_receipt and not self.over_receipt_acknowledged:
            # UX-V26-04: nêu dòng vượt và đúng tên ô cần tích
            rows = "; ".join(_("dòng {0}: nhận {1}, đơn còn được nhận {2}").format(r.idx, _n(r.qty), _n(r.po_qty))  # UX-R3-G1-06
                             for r in self.items if flt(r.over_received_qty) > 0)
            frappe.throw(_("Nhận vượt số lượng đơn mua ({0}). Trưởng phòng VT / Trưởng khoa Dược tích ô "
                           "\"Xác nhận nhận vượt số lượng đơn\" rồi ghi nhập kho, hoặc sửa SL nhận về đúng đơn.").format(rows),
                         title=_("Nhận vượt đơn mua"))
        if not self.purchase_order and not self.is_return:
            if not (self.no_po_reason and str(self.no_po_reason).strip()):
                frappe.throw(_(
                    "Phiếu nhập không có đơn mua — nhập \"Lý do không có đơn mua\" trước khi ghi nhập kho"
                ))
        if self.is_return:
            if not (self.return_reason and str(self.return_reason).strip()):
                frappe.throw(_("Nhập \"Lý do trả hàng\". (Mã: SC-E-RETURN-REASON)"))  # UX-R11-G1-04
        # Mỗi dòng vật tư phải có Hạn dùng — phiếu nhập sinh 1 lô / 1 dòng item
        # (đơn N item → N lô). SC Batch bắt buộc expiry_date nên đây là tiền đề.
        # BUG-005: item có quản lý lô (has_batch_no=1) bắt buộc supplier_batch_no
        # để truy xuất nguồn gốc (Thông tư 22/2011/TT-BYT). Manufacturer là
        # thông tin nên có nhưng không bắt buộc — capture vào batch nếu nhập.
        missing_expiry, missing_supplier_batch = [], []
        for r in self.items:
            if r.batch_no:
                continue  # đã có lô — info đã ở batch, OK
            if not r.expiry_date:
                missing_expiry.append(r.idx)
            has_batch = frappe.db.get_value("SC Item", r.item, "has_batch_no")
            if has_batch:
                if not (r.supplier_batch_no and str(r.supplier_batch_no).strip()):
                    missing_supplier_batch.append(r.idx)
        if missing_expiry and not self.is_return:
            frappe.throw(_(  # UX-R11-G1-04: câu tiếng Việt, mã lỗi để cuối
                "Dòng {0} chưa nhập hạn dùng — mỗi dòng vật tư cần hạn dùng để phần mềm tự tạo lô khi nhập kho. (Mã: SC-E-PR-MISSING-EXPIRY)"
            ).format(", ".join(str(i) for i in missing_expiry)))
        if missing_supplier_batch and not self.is_return:
            frappe.throw(_(  # UX-R11-G1-04
                "Dòng {0} thiếu \"Số lô NCC\" — vật tư quản lý theo lô bắt buộc nhập số lô NCC để truy xuất nguồn gốc (Thông tư 22/2011/TT-BYT). (Mã: SC-E014)"
            ).format(", ".join(str(i) for i in missing_supplier_batch)), title=_("Thiếu số lô NCC"))

    def on_submit(self):
        self._create_batches_if_needed()
        # Audit: đảm bảo mọi item có has_batch_no=1 + expiry_date đều có batch_no
        # (sau khi _create_batches_if_needed chạy). Nếu thiếu → fail submit
        # để tránh stock entry không có batch reference.
        self.reload()
        missing_batch = []
        for r in self.items:
            if not r.expiry_date:
                continue
            if not r.batch_no:
                missing_batch.append(r.idx)
        if missing_batch:
            frappe.throw(_(  # UX-R11-G1-04
                "Dòng {0} chưa được gán lô tự động — lỗi hệ thống, báo quản trị phần mềm. (Mã: SC-E-PR-BATCH-MISSING)"
            ).format(", ".join(str(i) for i in missing_batch)), title=_("Chưa gán lô"))
        self._post_stock_ledger()
        if self.qc_required and not self.is_return:
            self._auto_create_qi()
        self._update_po_received_qty()
        if self.is_return:
            if not self.return_status:
                self.db_set("return_status", "Pending Supplier Response")
            self._send_return_notification()
            # Auto-tạo Debit Note (skip nếu đã có)
            # UX-R10-G2-04: trả NCC từ lệnh thu hồi khi phiếu nhập gốc chưa có hóa đơn → chưa có công nợ để ghi giảm:
            # báo đúng lý do và giao việc cho kế toán lập giấy báo nợ khi nhận hóa đơn (không trừ SL hội đồng không chấp nhận)
            if not self.debit_note and _recall_return_unbilled(self):
                pass
            elif not self.debit_note:
                try:
                    self.flags.auto_debit = True
                    self.make_debit_note()
                except Exception as e:
                    frappe.log_error(message=str(e)[:1000], title="UC-11 auto make_debit_note")
                    # UX-R9-G3-02: báo người dùng (không chỉ Error Log) — phiếu trả đã ghi sổ, giấy báo nợ cần lập lại
                    _msg = _("Đã ghi sổ phiếu trả nhưng chưa tự lập được giấy báo nợ NCC: {0} — Kế toán mở phiếu trả và bấm "
                             "\"Lập giấy báo nợ NCC\" sau khi xử lý.").format(frappe.utils.strip_html(str(e))[:300])
                    try:
                        self.add_comment("Comment", _msg)
                    except Exception:
                        pass
                    frappe.msgprint(_msg, title=_("Chưa lập được giấy báo nợ"), indicator="orange")

    def before_cancel(self):
        """UX-V36-01: không hủy phiếu nhập khi hàng đã đi khỏi kho nhập (chuyển, xuất, trả) — tồn sẽ âm.
        UX-V36-05: phiếu trả còn giấy báo nợ đã ghi sổ thì hủy giấy báo nợ trước."""
        if not self.is_return:
            rets = frappe.get_all("SC Purchase Receipt", filters={"return_against": self.name, "docstatus": 1}, pluck="name")
            if rets:
                frappe.throw(_("Phiếu nhập đã có phiếu trả NCC {0} — hủy phiếu trả trước.").format(", ".join(rets)),
                             title=_("Không hủy được"))
            # UX-V48-07: biên bản kiểm nhập còn hiệu lực đã chuyển hàng khỏi kho chờ → nêu tên, hủy biên bản trước
            rir = (frappe.db.sql("""SELECT r.name FROM `tabSC Receiving Inspection Record` r
                JOIN `tabSC Inspection Record Receipt` x ON x.parent = r.name
                WHERE x.purchase_receipt = %s AND r.docstatus = 1 LIMIT 1""", self.name) or [[None]])[0][0]
            if rir:
                frappe.throw(_("Phiếu nhập đã có biên bản kiểm nhập {0} (hàng đã chuyển vào kho sử dụng) — hủy biên bản {0} trước, "
                               "rồi mới hủy phiếu nhập.").format(rir), title=_("Không hủy được"))
            short = []
            for s in frappe.db.sql("""SELECT item, warehouse, batch, SUM(qty_change) q FROM `tabSC Stock Ledger Entry`
                    WHERE voucher_type = 'SC Purchase Receipt' AND voucher_no = %s AND is_cancelled = 0
                    GROUP BY item, warehouse, batch HAVING q > 0""", self.name, as_dict=True):
                bal = flt(frappe.db.sql("""SELECT COALESCE(SUM(qty_change), 0) FROM `tabSC Stock Ledger Entry`
                    WHERE item = %s AND warehouse = %s AND COALESCE(batch, '') = COALESCE(%s, '') AND is_cancelled = 0""",
                                        (s.item, s.warehouse, s.batch))[0][0])
                if bal + 1e-9 < flt(s.q):
                    short.append(_("{0} lô {1} tại {2}: nhập {3}, còn {4}").format(
                        s.item, s.batch or "—", s.warehouse, _n(s.q), _n(bal)))
            if short:
                frappe.throw(_("Hàng của phiếu nhập đã chuyển / xuất / trả một phần nên không đảo được: {0}. "
                               "Hủy các chứng từ phát sinh sau (chuyển kho, đổi trạng thái lô, trả NCC…) trước, "
                               "hoặc lập phiếu điều chỉnh.").format("; ".join(short)), title=_("Không hủy được"))
        elif self.debit_note and frappe.db.get_value("SC Purchase Invoice", self.debit_note, "docstatus") == 1:
            frappe.throw(_("Giấy báo nợ {0} đã ghi sổ — hủy giấy báo nợ trước.").format(self.debit_note),
                         title=_("Không hủy được"))
        if self.is_return:
            # UX-V83-01: biên bản kiểm nhập chỉ trỏ tới phiếu trả nó tự lập — không chặn hủy phiếu trả
            # (thứ tự hủy ngược: phiếu trả → biên bản → phiếu nhập)
            self.ignore_linked_doctypes = tuple(set(getattr(self, "ignore_linked_doctypes", ()) or ()) | {"SC Receiving Inspection Record"})

    def on_cancel(self):
        self._reverse_stock_ledger()
        self._update_po_received_qty()
        # UX-V60-05: lô do phiếu nhập này tạo, không còn tồn ở đâu → ghi chú, không còn hiện như đang chờ kiểm nhập
        if not self.is_return:
            from supplycore.utils import batch_status as bs
            for b in {r.batch_no for r in self.items if r.get("batch_no")}:
                if not bs.stock_by_wh(b) and frappe.db.get_value("SC Batch", b, "sc_batch_status") == bs.PENDING:
                    frappe.db.set_value("SC Batch", b, {"disabled": 1,
                                                        "sc_status_reason": _("Phiếu nhập {0} đã hủy — lô không còn tồn").format(self.name)})
        # UX-V49-03: phiếu QC chưa đánh giá của phiếu nhập này không còn việc để làm → xóa (đã đánh giá thì giữ làm hồ sơ)
        for qi in frappe.get_all("SC Quality Inspection", filters={"purchase_receipt": self.name, "overall_status": ["in", ["", "Pending"]]},
                                 pluck="name"):
            frappe.delete_doc("SC Quality Inspection", qi, ignore_permissions=True, force=True)
        # UX-V36-05: giấy báo nợ còn nháp của phiếu trả → xóa theo
        if self.is_return and self.debit_note and frappe.db.get_value("SC Purchase Invoice", self.debit_note, "docstatus") == 0:
            dn = self.debit_note
            self.db_set("debit_note", None)
            frappe.delete_doc("SC Purchase Invoice", dn, ignore_permissions=True, force=True)

    def _compute_totals(self):
        total_qty = 0; total_value = 0
        for r in self.items:
            r.amount = flt(r.qty) * flt(r.rate)
            total_qty += flt(r.qty); total_value += flt(r.amount)
        self.total_qty = total_qty
        self.total_value = total_value

    def _server_po_qty(self):
        """UX-D12-02: "SL đơn còn phải nhận" tính ở máy chủ = SL đặt − SL đã nhận ở các phiếu nhập khác đã ghi sổ
        (không tin số gửi từ trình duyệt). Lúc ghi sổ khóa đơn mua để hai phiếu nhận đồng thời không cùng vượt."""
        if self.is_return or not self.purchase_order or self.docstatus == 2:
            return
        if self.docstatus == 1:
            frappe.db.sql("SELECT name FROM `tabSC Purchase Order` WHERE name = %s FOR UPDATE", self.purchase_order)
        pois = frappe.get_all("SC Purchase Order Item", filters={"parent": self.purchase_order},
                              fields=["name", "item", "qty", "sc_closed_qty", "conversion_factor"], order_by="idx")
        by_name = {p.name: p for p in pois}
        returned = None
        for r in self.items:
            ref = r.get("po_item_ref")
            if not ref or ref not in by_name:
                ref = next((p.name for p in pois if p.item == r.item), None)
                if not ref:
                    continue
                r.po_item_ref = ref
            # HDND-A-05: cộng theo ĐVT gốc rồi quy về ĐVT của dòng đơn (phiếu nhận Hộp, đơn đặt Cái)
            po_cf = flt(by_name[ref].conversion_factor) or 1
            got = flt(frappe.db.sql("""SELECT COALESCE(SUM(IFNULL(NULLIF(pri.stock_qty, 0), pri.qty)), 0) / %s
                FROM `tabSC Purchase Receipt Item` pri
                JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
                WHERE pri.po_item_ref = %s AND pr.docstatus = 1 AND pr.is_return = 0 AND pr.name != %s"""
                                    + (" FOR UPDATE" if self.docstatus == 1 else ""),  # UX-RT-G4-01: locking read
                                    (po_cf, ref, self.name or ""))[0][0])
            if returned is None:
                returned = po_returned_by_ref(frappe.get_doc("SC Purchase Order", self.purchase_order))
            # UX-R6-G1-02: trừ phần "Đóng phần NCC không giao" — phần đó không còn nhận theo đơn này
            r.po_closed_qty = flt(by_name[ref].sc_closed_qty)
            r.po_qty = max(flt(by_name[ref].qty) - r.po_closed_qty - got + flt(returned.get(ref)), 0)  # UX-R4-G1-02: cộng phần đã trả NCC
            row_cf = flt(r.get("conversion_factor")) or 1
            if abs(row_cf - po_cf) > 1e-9:  # HDND-A-05: SL còn phải nhận / đã đóng theo ĐVT của dòng phiếu nhập
                r.po_qty = flt(r.po_qty * po_cf / row_cf, 6)
                r.po_closed_qty = flt(r.po_closed_qty * po_cf / row_cf, 6)

    def _compute_over_receipt(self):
        """UC-09 3a: flag per-row qty > po_qty, set parent has_over_receipt."""
        self._server_po_qty()
        has_any = False
        used = {}
        for r in self.items:
            po_qty = flt(r.po_qty)
            qty = flt(r.qty)
            ref = r.get("po_item_ref")
            if ref and not self.is_return:  # UX-D12-02: nhiều dòng cùng một dòng đơn → cộng dồn
                cf = flt(r.get("conversion_factor")) or 1  # HDND-A-05: cộng dồn theo ĐVT gốc (các dòng có thể khác ĐVT)
                used[ref] = used.get(ref, 0) + qty * cf
                over = max(0.0, used[ref] - po_qty * cf) / cf
            else:
                over = max(0.0, qty - po_qty) if po_qty > 0 else 0.0
            r.over_received_qty = over
            if over > 0:
                has_any = True
        self.has_over_receipt = 1 if has_any else 0
        closed = [r for r in self.items if flt(r.over_received_qty) > 0 and flt(r.get("po_closed_qty")) > 0]
        if closed and self.docstatus == 0:  # UX-R6-G1-02: báo ngay khi lưu
            frappe.msgprint(_("Dòng {0}: đơn mua đã đóng phần NCC không giao — chỉ còn được nhận {1}; phần vượt sẽ bị chặn khi ghi nhập kho.").format(
                ", ".join(str(r.idx) for r in closed), ", ".join(_n(r.po_qty) for r in closed)), indicator="orange", alert=True)
        elif has_any and self.docstatus == 0:
            frappe.msgprint(
                _("Có dòng nhận vượt số lượng đơn mua — cần Trưởng phòng VT / Trưởng khoa Dược xác nhận trước khi ghi nhập kho"),
                indicator="orange", alert=True,
            )

    # ------------------------------------------------------------------
    # UC-11 — Return handling
    # ------------------------------------------------------------------
    @frappe.whitelist()
    def make_debit_note(self):
        from supplycore.utils.guards import need_create, need_write  # UX-R4-G4: kiểm quyền ngay trong hàm
        if not self.flags.get("auto_debit"):
            need_create("SC Purchase Invoice", _("giấy báo nợ"))
        if self.docstatus != 1:
            frappe.throw(_("Phiếu trả hàng phải được ghi sổ trước"))
        if not self.is_return:
            frappe.throw(_("Chỉ phiếu trả hàng mới lập được giấy báo nợ"))
        if self.debit_note and frappe.db.get_value("SC Purchase Invoice", self.debit_note, "docstatus") != 2:
            frappe.throw(_("Phiếu trả đã có giấy báo nợ {0}").format(self.debit_note))
        # UX-RT-G3 D8-02: một phiếu trả chỉ một chứng từ ghi giảm — giấy báo nợ HOẶC giấy báo có (kể cả nháp, trừ đã hủy)
        if self.get("credit_note") and frappe.db.get_value("SC Purchase Invoice", self.credit_note, "docstatus") != 2:
            frappe.throw(_("Phiếu trả {0} đã có giấy báo có (NCC hoàn tiền) {1} — không lập thêm giấy báo nợ. Hủy / xóa giấy báo có "
                           "trước nếu lập nhầm.").format(self.name, self.credit_note), title=_("Đã có giấy báo có"))
        pi = frappe.new_doc("SC Purchase Invoice")
        pi.supplier = self.supplier
        pi.supplier_invoice_no = f"DN-{self.name}"
        pi.invoice_date = today()
        pi.due_date = today()
        pi.purchase_receipt = self.name
        pi.is_debit_note = 1
        pi.return_against_pr = self.name
        # UX-V55-02: theo hóa đơn gốc của phiếu nhập bị trả — cùng thuế suất và đơn giá chưa VAT
        src_pr = return_source_receipt(self)  # HDND-C-08: phiếu trả từ lệnh thu hồi (không ghi phiếu gốc) → suy theo lô
        # UX-R10-G3-02: hóa đơn gốc tìm theo DÒNG (dòng hóa đơn trỏ dòng phiếu nhập / vật tư + lô), không lấy hóa đơn đầu
        # tiên gắn phiếu nhập — một phiếu nhập có thể nằm trên nhiều hóa đơn (HĐĐT gộp / tách theo thuế suất)
        lines = _billed_lines(src_pr)
        orig = bool(lines)
        origs = []
        # UX-V82-01: chỉ ghi giảm công nợ phần hàng trả ĐÃ lên hóa đơn (theo lô); hàng hội đồng không chấp nhận
        # chưa tính tiền thì không sinh giấy báo nợ. Đơn giá / thuế suất theo dòng hóa đơn gốc.
        billed, debited = _billed_by_batch(src_pr, exclude_return=self.name)
        prior_ret = _returned_by_batch(src_pr, exclude_return=self.name) if orig else {}
        skipped = []
        for r in self.items:
            qty = flt(r.qty)
            if orig and r.batch_no:
                key = (r.item, r.batch_no) if (r.item, r.batch_no) in billed else \
                    next((k for k in ((r.item, None), (r.item, "")) if k in billed), (r.item, r.batch_no))  # hóa đơn nhập tay không ghi lô
                left = max(billed.get(key, 0) - debited.get(key, 0) - (debited.get((r.item, r.batch_no), 0) if key != (r.item, r.batch_no) else 0), 0)
                # UX-R10-G3-03: hàng hội đồng không chấp nhận (chưa từng lên hóa đơn) trả trước — không ghi giảm công nợ;
                # phiếu trả trước đó không sinh giấy báo nợ đã dùng phần này
                rej = _rejected_qty(src_pr, r.item, r.batch_no) if src_pr else 0
                if rej:
                    used = max(prior_ret.get((r.item, r.batch_no), 0) - debited.get((r.item, r.batch_no), 0), 0)
                    free = max(rej - used, 0)
                    left = min(left, max(qty - free, 0))
                if qty > left:
                    skipped.append(f"{r.batch_no}: {qty - left:g}")
                    qty = left
            elif not orig and r.batch_no and src_pr:
                rej = _rejected_qty(src_pr, r.item, r.batch_no)
                if rej:
                    skipped.append(f"{r.batch_no}: {min(rej, qty):g}")
                    qty = max(qty - rej, 0)
            if qty <= 0:
                continue
            src = _pick_orig_line(lines, r.item, r.batch_no)  # UX-R10-G3-02
            rate = flt(src.rate) if src else flt(r.rate)
            vat = _orig_line_vat(src) if src else None
            if src and src.pi not in origs:
                origs.append(src.pi)
            # HDND-XS-10: phiếu trả nhiều dòng cùng lô (thu hồi từ nhiều kho 705 / 559 / 60) → một dòng giấy báo nợ theo
            # dòng hóa đơn gốc (vật tư, lô, ĐVT, đơn giá); làm tròn một lần trên tổng SL, không cộng dồn làm tròn từng dòng kho
            same = next((x for x in pi.items if x.item == r.item and (x.batch_no or "") == (r.batch_no or "")
                         and (x.uom or "") == (r.uom or "") and abs(flt(x.rate) - flt(rate)) < 1e-9), None)
            if same:
                same.qty = flt(same.qty) + qty
                same.amount = flt(same.qty) * flt(rate)
                continue
            pi.append("items", {
                "item": r.item, "qty": qty, "uom": r.uom, "batch_no": r.batch_no,
                "rate": rate, "amount": qty * rate,
                **({"vat_rate": vat[0], "vat_category": vat[1]} if vat else {}),
            })
        if orig:
            _apply_orig_vat(pi)  # UX-R10-G3-02: thuế suất theo dòng hóa đơn gốc của từng dòng
        if not pi.items:
            msg = _("Không lập giấy báo nợ: hàng trả chưa được tính tiền trên hóa đơn (hàng hội đồng không chấp nhận) — không có công nợ để ghi giảm.")
            if self.flags.get("auto_debit"):
                self.add_comment("Comment", msg)
                frappe.msgprint(msg, indicator="blue", alert=True)  # UX-V98-05
                return None
            frappe.throw(msg, title=_("Không cần giấy báo nợ"))
        pi.remarks = _("Giấy báo nợ cho phiếu trả {0} — {1}").format(self.name, self.return_reason or "")
        if skipped:
            pi.remarks += " " + _("Không ghi giảm phần chưa tính tiền: {0}.").format("; ".join(skipped))
        if origs:  # UX-V83: tham chiếu hóa đơn gốc (UX-R10-G3-02: theo dòng — có thể nhiều hóa đơn)
            pi.remarks += " " + _("Hóa đơn gốc: {0}.").format(", ".join(origs))
        pi.flags.ignore_permissions = True
        pi.insert()
        self.db_set("debit_note", pi.name)
        return pi.name

    @frappe.whitelist()
    def make_credit_note(self):
        # UX-D8-02: chỉ kế toán / Trưởng phòng VT lập giấy báo có (giao diện đã ẩn nút với vai khác)
        if frappe.session.user != "Administrator" and not set(frappe.get_roles()) & {
                "SupplyCore Accountant", "SupplyCore Chief Accountant", "SupplyCore Manager", "System Manager"}:
            frappe.throw(_("Chỉ kế toán lập giấy báo có / hoàn tiền"), frappe.PermissionError)
        dn_ds = frappe.db.get_value("SC Purchase Invoice", self.debit_note, "docstatus") if self.get("debit_note") else None
        if dn_ds == 0 and self.docstatus == 1 and self.is_return:
            # UX-R2-G3-02: giấy báo nợ NHÁP do hệ thống tự sinh khi ghi sổ phiếu trả — NCC chọn hoàn tiền thay vì ghi giảm
            # công nợ → thay bằng giấy báo có (người khác người tạo không xóa được nháp nên hệ thống tự gỡ, có ghi vết)
            old = self.debit_note
            frappe.db.set_value("SC Purchase Receipt", self.name, "debit_note", None, update_modified=False)
            self.debit_note = None
            frappe.delete_doc("SC Purchase Invoice", old, ignore_permissions=True, force=True)
            self.add_comment("Info", _("NCC hoàn tiền: xóa giấy báo nợ nháp {0} (tự sinh), lập giấy báo có thay thế — {1}").format(
                old, frappe.session.user))
        elif dn_ds == 1:  # UX-RT-G3 D8-02
            frappe.throw(_("Phiếu trả {0} đã có giấy báo nợ {1} đã ghi sổ (ghi giảm công nợ) — không lập thêm giấy báo có. "
                           "Hủy giấy báo nợ trước nếu NCC hoàn tiền thay vì trừ nợ.").format(self.name, self.debit_note),
                         title=_("Đã có giấy báo nợ"))
        if self.docstatus != 1:
            frappe.throw(_("Phiếu trả hàng phải được ghi sổ trước"))
        if not self.is_return:
            frappe.throw(_("Chỉ phiếu trả hàng mới lập được giấy báo có"))
        if self.credit_note and frappe.db.get_value("SC Purchase Invoice", self.credit_note, "docstatus") != 2:
            frappe.throw(_("Phiếu trả đã có giấy báo có {0}").format(self.credit_note))
        # UX-V96-05: hàng trả chưa từng được tính tiền (phiếu nhập gốc chưa có hóa đơn) → không có gì để NCC hoàn
        # UX-R10-G3-02: "đã có hóa đơn" xét theo dòng hóa đơn (HĐĐT gộp nhiều phiếu nhập chỉ ghi phiếu đầu ở đầu phiếu)
        if self.return_against and not _billed_lines(self.return_against):
            frappe.throw(_("Phiếu nhập gốc {0} chưa có hóa đơn mua — hàng trả chưa được tính tiền nên không ghi nhận NCC hoàn tiền.").format(
                self.return_against), title=_("Chưa có hóa đơn gốc"))
        pi = frappe.new_doc("SC Purchase Invoice")
        pi.supplier = self.supplier
        pi.supplier_invoice_no = f"CN-{self.name}"
        pi.invoice_date = today()
        pi.due_date = today()
        pi.purchase_receipt = self.name
        pi.is_credit_note = 1
        pi.return_against_pr = self.name
        # UX-RT-G3 D8-02: đơn giá / thuế suất theo hóa đơn gốc (như giấy báo nợ), không theo phiếu nhập
        # UX-R10-G3-02: hóa đơn gốc theo dòng (vật tư + lô) — UX-R9-G3-02 / HDND-C-08
        lines = _billed_lines(return_source_receipt(self))
        origs = []
        for r in self.items:
            src = _pick_orig_line(lines, r.item, r.get("batch_no"))
            rate = flt(src.rate) if src else flt(r.rate)
            vat = _orig_line_vat(src) if src else None
            if src and src.pi not in origs:
                origs.append(src.pi)
            pi.append("items", {
                "item": r.item, "qty": flt(r.qty), "uom": r.uom, "batch_no": r.get("batch_no"),
                "rate": rate, "amount": flt(r.qty) * rate,
                **({"vat_rate": vat[0], "vat_category": vat[1]} if vat else {}),
            })
        if lines:
            _apply_orig_vat(pi)
        pi.remarks = _("Giấy báo có (NCC hoàn tiền) cho phiếu trả {0}").format(self.name) + \
            (" " + _("Hóa đơn gốc: {0}.").format(", ".join(origs)) if origs else "")
        pi.flags.ignore_permissions = True
        pi.insert()
        self.db_set("credit_note", pi.name)
        # UX-RT-G3 D8-02: "Đã hoàn tiền" chỉ khi giấy báo có được ghi sổ (SC Purchase Invoice.on_submit)
        return pi.name

    @frappe.whitelist()
    def link_replacement(self, replacement_pr_name: str):
        if self.docstatus != 1:
            frappe.throw(_("Phiếu trả hàng phải được ghi sổ trước"))
        if not self.is_return:
            frappe.throw(_("Chỉ phiếu trả hàng mới gắn được phiếu đổi hàng"))
        rep = frappe.get_doc("SC Purchase Receipt", replacement_pr_name)
        if rep.is_return:
            frappe.throw(_("Phiếu đổi hàng {0} phải là phiếu nhập thường, không phải phiếu trả.").format(replacement_pr_name),
                         title="SC-E-RETURN-REPLACE-INVALID")  # UX-R5-G1-04: câu thuần Việt, mã lỗi ở tiêu đề
        self.db_set("replacement_pr", replacement_pr_name)
        self.db_set("return_status", "Replaced")
        try:  # HDND-C-09: ghi vết ở phiếu nhập hàng đổi (liên kết ngược hiện ở mục "Phiếu trả / hàng đổi liên quan")
            rep.add_comment("Info", _("Hàng đổi cho phiếu trả NCC {0}").format(self.name))
        except Exception:
            pass
        return {"replacement_pr": replacement_pr_name, "return_status": "Replaced"}

    @frappe.whitelist()
    def send_return_notification(self):
        from supplycore.utils.guards import need_create, need_write  # UX-R4-G4: kiểm quyền ngay trong hàm
        need_write(self, _("phiếu nhập / trả"))
        self._send_return_notification(force=1)
        return {"sent_to": frappe.db.get_value("SC Supplier", self.supplier, "email_id")}

    def _send_return_notification(self, force: int = 0):
        if not self.is_return:
            return
        if self.notification_sent_at and not force:
            return
        email = frappe.db.get_value("SC Supplier", self.supplier, "email_id")
        if not email:
            return
        # UX-R2-G1-03: chưa cấu hình email gửi đi → không gọi sendmail (Frappe nhắc tiếng Anh), báo tiếng Việt
        if not frappe.db.exists("Email Account", {"enable_outgoing": 1}):
            frappe.msgprint(_("Chưa cấu hình email gửi đi — phiếu trả {0} chưa gửi NCC; in phiếu trả và báo NCC thủ công.")
                            .format(self.name), indicator="orange", alert=True)
            return
        items_html = "".join(
            f"<tr><td>{r.item}</td><td>{r.qty}</td><td>{r.uom}</td></tr>"
            for r in self.items
        )
        sup_name = frappe.db.get_value("SC Supplier", self.supplier, "supplier_name") or self.supplier
        msg = (f"<p>Kính gửi {sup_name},</p>"
               f"<p>Bệnh viện trả hàng theo Phiếu trả <b>{self.name}</b>:</p>"
               f"<table border='1' cellpadding='6'>"
               f"<tr><th>Mã VT</th><th>SL</th><th>UOM</th></tr>{items_html}</table>"
               f"<p><b>Lý do:</b> {frappe.utils.escape_html(self.return_reason or '—')}</p>"
               f"<p>Tổng giá trị hoàn trả: {frappe.format(self.total_value, {'fieldtype':'Currency'})}</p>"
               f"<p>Vui lòng xác nhận đổi hàng / hoàn tiền trong 7 ngày làm việc.</p>")
        # Set timestamp trước để track intent — sendmail có thể fail trong env không SMTP
        self.db_set("notification_sent_at", frappe.utils.now())
        try:
            frappe.sendmail(
                recipients=[email],
                subject=f"[SupplyCore] Phiếu trả hàng {self.name}",
                message=msg, delayed=True,
            )
        except Exception as e:
            frappe.log_error(message=str(e)[:1000], title="UC-11 _send_return_notification")

    # ------------------------------------------------------------------
    @frappe.whitelist()
    def make_quality_inspection(self):
        """UC-12 luồng 3: tạo QI Draft cho items chưa có QI (manual trigger).

        Auto được gọi qua _auto_create_qi trong on_submit, nhưng button này
        để user gọi lại nếu cần (vd: thêm item sau khi PR submit, hoặc auto failed).
        Idempotent: skip items đã có QI.
        """
        from supplycore.utils.guards import need_create, need_write  # UX-R4-G4: kiểm quyền ngay trong hàm
        need_create("SC Quality Inspection", _("phiếu kiểm tra chất lượng"))
        if self.docstatus != 1:
            frappe.throw(_("Phiếu nhập phải được ghi sổ trước khi lập phiếu kiểm định"))
        self._auto_create_qi()
        # Trả danh sách QI vừa tạo
        qis = frappe.get_all("SC Quality Inspection",
            filters={"purchase_receipt": self.name},
            fields=["name", "item", "batch", "overall_status", "docstatus"])
        return {"quality_inspections": qis, "count": len(qis)}

    @frappe.whitelist()
    def list_batches(self):
        """Trả danh sách lô đã tạo từ PR này."""
        batches = []
        for r in self.items:
            if r.batch_no:
                b = frappe.db.get_value("SC Batch", r.batch_no,
                    ["name", "item", "supplier_batch_no", "expiry_date", "qc_status", "blocked"],
                    as_dict=True)
                if b:
                    batches.append(b)
        return {"batches": batches, "count": len(batches)}

    @frappe.whitelist()
    def create_backorder(self):
        """UC-09 bước 8: tạo Draft PR mới cho phần còn thiếu."""
        if self.docstatus != 1:
            frappe.throw(_("Phiếu nhập phải được ghi sổ trước khi lập phiếu giao bù"))
        if self.is_return:
            frappe.throw(_("Phiếu trả không tạo backorder"))
        if not self.purchase_order:
            frappe.throw(_("Phiếu nhập không gắn đơn mua — không lập phiếu giao bù được"))

        short_rows = []
        for r in self.items:
            po_qty = flt(r.po_qty)
            recv_qty = flt(r.qty)
            if po_qty > 0 and recv_qty < po_qty:
                short_rows.append({
                    "item": r.item, "uom": r.uom, "rate": flt(r.rate),
                    "warehouse": r.warehouse or self.to_warehouse,
                    "remaining_qty": po_qty - recv_qty,
                    "po_qty": po_qty - recv_qty,  # backorder's po_qty = remaining
                })
        if not short_rows:
            frappe.throw(_("Không có vật tư nào nhận thiếu trên phiếu nhập này"))

        bo = frappe.new_doc("SC Purchase Receipt")
        bo.supplier = self.supplier
        bo.purchase_order = self.purchase_order
        bo.backorder_for = self.name
        bo.posting_date = today()
        bo.to_warehouse = self.to_warehouse
        bo.qc_required = self.qc_required
        bo.remarks = f"Backorder cho PR {self.name}"
        for r in short_rows:
            bo.append("items", {
                "item": r["item"],
                "qty": r["remaining_qty"],
                "uom": r["uom"],
                "rate": r["rate"],
                "warehouse": r["warehouse"],
                "po_qty": r["po_qty"],
            })
        bo.flags.ignore_permissions = True
        bo.insert()
        return bo.name

    def _validate_expiry(self):
        from frappe.utils import date_diff
        from supplycore.utils.settings import min_shelf_life_days

        if self.is_return:  # trả NCC hàng hết hạn / hỏng (F24-E1) là hợp lệ
            return
        min_shelf = min_shelf_life_days()
        for r in self.items:
            if r.expiry_date:
                days = date_diff(r.expiry_date, today())
                if days < 0:
                    frappe.throw(_("Dòng {0}: hạn dùng đã qua ({1})").format(r.idx, r.expiry_date),
                                 title="SC-E003 EXPIRY_TOO_CLOSE")
                if days < min_shelf:
                    frappe.msgprint(_("Dòng {0}: hạn dùng còn {1} ngày (dưới {2}). Cần xác nhận.")
                                     .format(r.idx, days, min_shelf), indicator="orange", alert=True)

    @frappe.whitelist()
    def create_batches(self):
        """Public wrapper: tạo SC Batch cho các row có expiry mà chưa có lô.
        Trả về list batch đã tạo."""
        before = {r.batch_no for r in self.items if r.batch_no}
        self._create_batches_if_needed()
        self.reload()
        after = {r.batch_no for r in self.items if r.batch_no}
        created = sorted(after - before)
        return {"created": created, "count": len(created)}

    def _create_batches_if_needed(self):
        """Sinh SC Batch cho MỌI dòng vật tư có expiry_date + chưa có batch_no
        (đơn N item → N lô). batch_id format `[item]-[YYYYMM]-[Seq]` (UC-15 step 3).

        Dùng seq cache local để tránh race condition khi nhiều row cùng
        (item, year-month): COUNT-based seq trong cùng transaction có thể
        không thấy uncommitted insert → duplicate batch_id → INSERT fail
        → row sau bị skip không gán lô.
        """
        from frappe.utils import getdate
        # seq_cache: key=(item, YYYYMM), value=next seq để dùng
        seq_cache = {}
        skipped_no_expiry = []

        for r in self.items:
            # Sinh lô cho MỌI dòng vật tư — đơn N item → N lô tương ứng.
            if r.batch_no:
                continue  # đã có lô, skip
            if not r.expiry_date:
                # Item bắt buộc batch nhưng thiếu expiry → ghi nhận để báo cho user
                skipped_no_expiry.append(r.idx)
                continue

            old = _reusable_batch(r.item, r.supplier_batch_no, r.expiry_date, self.supplier)
            if old:  # HDND-XS-09: nhận lần 2 cùng số lô NCC + hạn dùng của cùng mã, cùng NCC → dùng lại lô hệ thống đã có
                r.db_set("batch_no", old, update_modified=False)
                continue

            ym = getdate(r.expiry_date).strftime("%Y%m")
            key = (r.item, ym)
            if key not in seq_cache:
                # UX-D12-05: khóa vật tư để hai phiếu nhập ghi sổ cùng lúc không sinh trùng số lô; lấy số lớn nhất
                # (không đếm — đếm sai khi có lô bị xóa / đánh số tay)
                frappe.db.sql("SELECT name FROM `tabSC Item` WHERE name = %s FOR UPDATE", r.item)
                prefix = f"{r.item}-{ym}-"
                mx = frappe.db.sql("""SELECT MAX(CAST(SUBSTRING(batch_id, %s) AS UNSIGNED)) FROM `tabSC Batch`
                    WHERE batch_id LIKE %s""", (len(prefix) + 1, prefix.replace("%", "\\%").replace("_", "\\_") + "%"))[0][0]
                seq_cache[key] = int(mx or 0)
            seq_cache[key] += 1
            bid = f"{r.item}-{ym}-{seq_cache[key]:03d}"

            b = frappe.new_doc("SC Batch")
            b.batch_id = bid
            b.item = r.item
            b.expiry_date = r.expiry_date
            b.manufacturing_date = r.manufacturing_date
            b.supplier = self.supplier
            b.supplier_batch_no = r.supplier_batch_no
            # BUG-004: truy xuất nguồn gốc — manufacturer + country_of_origin
            b.manufacturer = r.get("manufacturer") or None
            b.country_of_origin = r.get("country_of_origin") or None
            b.flags.ignore_permissions = True
            b.flags.ignore_short_expiry = 1
            for attempt in range(6):  # UX-D12-05: trùng số lô (thao tác đồng thời) → thử số kế tiếp, tối đa 6 lần
                frappe.db.savepoint("sc_batch_name")
                try:
                    b.insert()
                    break
                except frappe.DuplicateEntryError:
                    frappe.db.rollback(save_point="sc_batch_name")
                    if attempt == 5:
                        frappe.throw(_("Không sinh được số lô cho dòng {0} (đang có người nhập cùng vật tư) — thử ghi sổ lại.")
                                     .format(r.idx), title=_("Đang có người thao tác"))
                    seq_cache[key] += 1
                    b.name = None
                    b.batch_id = f"{r.item}-{ym}-{seq_cache[key]:03d}"
            r.db_set("batch_no", b.name, update_modified=False)

        if skipped_no_expiry:
            frappe.msgprint(
                _("⚠ Các dòng {0} có vật tư yêu cầu lô nhưng thiếu Hạn dùng → "
                  "không tạo lô tự động. Vui lòng kiểm tra.").format(skipped_no_expiry),
                indicator="orange", alert=True, title="SC-W-PR-MISSING-EXPIRY",
            )

    def _post_stock_ledger(self):
        from supplycore.utils.item_master import base_rate, stock_qty
        from supplycore.utils.batch_status import receiving_warehouse
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        for r in self.items:
            qty_sign = -1 if self.is_return else 1
            # F23: nhập vào kho Chờ kiểm nhập khi cấu hình bật (vị trí kệ dùng khi chuyển sang kho chính)
            wh = receiving_warehouse(self, r)
            SCStockLedgerEntry.post(
                item=r.item, warehouse=wh,
                # F08-BR03: sổ kho theo ĐVT gốc — SL × hệ số, đơn giá ÷ hệ số
                qty_change=qty_sign * stock_qty(r), valuation_rate=base_rate(r),
                voucher_type="SC Purchase Receipt", voucher_no=self.name, voucher_detail_no=r.name,
                batch=r.batch_no, bin_location=r.target_bin if wh == (r.warehouse or self.to_warehouse) else None,
                posting_date=self.posting_date,
            )

    def _reverse_stock_ledger(self):
        sles = frappe.get_all("SC Stock Ledger Entry",
            filters={"voucher_type": "SC Purchase Receipt", "voucher_no": self.name, "is_cancelled": 0},
            fields=["name", "item", "warehouse", "batch", "bin_location", "qty_change", "valuation_rate"])
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        for s in sles:
            SCStockLedgerEntry.post(
                item=s.item, warehouse=s.warehouse, qty_change=-flt(s.qty_change),
                valuation_rate=flt(s.valuation_rate),
                voucher_type="SC Purchase Receipt", voucher_no=self.name,
                voucher_detail_no=s.name + "-CANCEL",
                batch=s.batch, bin_location=s.bin_location,
                remarks=f"Cancel SLE {s.name}",
            )
            frappe.db.set_value("SC Stock Ledger Entry", s.name, "is_cancelled", 1)
            # Cặp gốc + đối ứng cùng is_cancelled = 1: tổng (lọc is_cancelled = 0) không bị trừ hai lần
            frappe.db.sql("UPDATE `tabSC Stock Ledger Entry` SET is_cancelled = 1 WHERE voucher_detail_no = %s",
                          (s.name + "-CANCEL",))

    def _auto_create_qi(self):
        for r in self.items:
            existing = frappe.db.exists("SC Quality Inspection",
                                         {"purchase_receipt": self.name, "item": r.item, "pr_item_ref": r.name})
            if existing:
                continue
            qi = frappe.new_doc("SC Quality Inspection")
            qi.inspection_date = today()
            qi.purchase_receipt = self.name
            qi.pr_item_ref = r.name
            qi.item = r.item
            qi.supplier = self.supplier
            qi.batch = r.batch_no
            qi.received_qty = r.qty
            qi.inspected_by = frappe.session.user if frappe.session.user not in (None, "Guest") else "Administrator"
            # Bỏ QC Checklist Template: seed sẵn 5 tiêu chí QC nhập kho mẫu để KCS tick (thêm/bớt được).
            # Giữ ĐỒNG BỘ với frontend schemas.js → 'SC Quality Inspection'.items.defaultRows
            for spec in _DEFAULT_QI_CRITERIA:
                qi.append("readings", {"specification": spec, "status": ""})
            qi.flags.ignore_permissions = True
            try:
                qi.insert()
            except Exception as e:
                frappe.log_error(message=f"PR={self.name} item={r.item} QI auto failed: {e}",
                                  title="SC PR auto QI")

    def _update_po_received_qty(self):
        if not self.purchase_order:
            return
        po = frappe.get_doc("SC Purchase Order", self.purchase_order)
        returned = po_returned_by_ref(po)  # UX-R4-G1-02
        # received_qty per PO Item = SUM(qty) across all submitted PR linked
        for poi in po.items:
            # HDND-A-05: cộng theo ĐVT gốc rồi quy về ĐVT của dòng đơn
            received = frappe.db.sql("""
                SELECT COALESCE(SUM(IFNULL(NULLIF(pri.stock_qty, 0), pri.qty)), 0) / %s
                FROM `tabSC Purchase Receipt Item` pri
                JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
                WHERE pr.purchase_order = %s AND pri.item = %s
                  AND pr.docstatus = 1 AND pr.is_return = 0
            """, (flt(poi.get("conversion_factor")) or 1, self.purchase_order, poi.item))[0][0]
            # UX-R4-G1-02: "đã nhận" của đơn = nhận − hàng đã trả NCC (phiếu trả đã ghi sổ). Hàng trả về NCC coi như
            # NCC chưa giao xong → đơn còn phải nhận phần đó (NCC giao bù theo đơn, không bị coi là nhận vượt).
            # Trả để lấy tiền về (không giao bù) thì đóng phần còn lại của đơn ("Đóng phần còn lại").
            received = max(flt(received) - flt(returned.get(poi.name)), 0)
            frappe.db.set_value("SC Purchase Order Item", poi.name,
                                  "received_qty", flt(received), update_modified=False)
            # Cập nhật in-memory để compute status đúng
            poi.received_qty = flt(received)
        # Auto status — dùng giá trị received_qty vừa update
        # UX-R6-G1-02: đã nhận + phần đã đóng (NCC không giao) đủ SL đặt → đơn hoàn thành
        all_received = all(flt(p.received_qty) + flt(p.get("sc_closed_qty")) >= flt(p.qty) - 1e-9 for p in po.items)
        partial = any(flt(p.received_qty) > 0 for p in po.items)
        # UX-V28-05: hủy hết phiếu nhập → đơn trở lại trạng thái trước khi nhận (để lập lại phiếu nhập theo đơn)
        not_received = "Sent to Supplier" if po.get("sent_to_supplier_at") else "Approved"
        new_status = "Received" if (all_received and partial) else ("Partially Received" if partial else (
            not_received if po.status in ("Received", "Partially Received") else po.status))
        if po.status != new_status and po.docstatus == 1:
            frappe.db.set_value("SC Purchase Order", po.name, "status", new_status)


def _find_checklist_template(item_code):
    item_group = frappe.db.get_value("SC Item", item_code, "item_group")
    if item_group:
        tpl = frappe.db.get_value("QC Checklist Template",
                                    {"item_group": item_group, "is_default_for_group": 1, "enabled": 1}, "name")
        if tpl: return tpl
    # Fallback: global template (item_group IS NULL or empty)
    rows = frappe.db.sql("""
        SELECT name FROM `tabQC Checklist Template`
        WHERE enabled = 1
          AND (item_group IS NULL OR item_group = '')
        ORDER BY creation DESC LIMIT 1
    """)
    return rows[0][0] if rows else None


def _billed_lines(pr_name):
    """UX-R10-G3-02: dòng hóa đơn mua đã ghi sổ (không kể giấy báo nợ / có) của phiếu nhập — dòng trỏ tới dòng phiếu nhập
    (pr_item_ref, kể cả hóa đơn HĐĐT gộp mà đầu phiếu ghi phiếu nhập khác) và dòng không tham chiếu của hóa đơn cũ gắn
    phiếu nhập ở đầu phiếu. Kèm đơn giá, thuế suất / loại thuế áp cho dòng."""
    if not pr_name:
        return []
    return frappe.db.sql("""SELECT pi.name AS pi, pii.item, pii.batch_no, pii.qty, pii.rate,
            CASE WHEN COALESCE(pi.sc_vat_by_line, 0) = 1 THEN IFNULL(pii.vat_rate, 0) ELSE IFNULL(pi.vat_rate, 0) END AS vat_rate,
            CASE WHEN COALESCE(pi.sc_vat_by_line, 0) = 1 THEN pii.vat_category ELSE pi.vat_category END AS vat_category
        FROM `tabSC PI Item` pii JOIN `tabSC Purchase Invoice` pi ON pi.name = pii.parent
        LEFT JOIN `tabSC Purchase Receipt Item` pri ON pri.name = pii.pr_item_ref
        WHERE pi.docstatus = 1 AND COALESCE(pi.is_debit_note, 0) = 0 AND COALESCE(pi.is_credit_note, 0) = 0
          AND (pri.parent = %(pr)s OR (IFNULL(pii.pr_item_ref, '') = '' AND pi.purchase_receipt = %(pr)s))
        ORDER BY pi.creation, pi.name, pii.idx""", {"pr": pr_name}, as_dict=True)


def _pick_orig_line(lines, item, batch=None):
    """UX-R10-G3-02: dòng hóa đơn gốc của một dòng hàng trả — cùng vật tư + lô; hóa đơn không ghi lô thì cùng vật tư."""
    same = [l for l in lines if l.item == item]
    return (next((l for l in same if (l.batch_no or "") == (batch or "")), None)
            or next((l for l in same if not l.batch_no), None)
            or (same[0] if same else None))


def _orig_line_vat(line):
    """UX-R10-G3-02: (thuế suất, loại thuế) của dòng hóa đơn gốc. Hóa đơn cũ mang thuế suất bình quân lẻ (HĐĐT nhiều thuế
    suất trước khi có VAT theo dòng) → lấy theo dòng HĐĐT gốc (invoice_line_vat)."""
    from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import invoice_line_vat
    if line.vat_category in ("KCT", "KKKNT"):
        return 0.0, line.vat_category
    if flt(line.vat_rate) in (0, 5, 8, 10):
        return flt(line.vat_rate), line.vat_category or None
    cache = frappe.flags.setdefault("sc_inv_line_vat", {})
    if line.pi not in cache:
        cache[line.pi] = invoice_line_vat(line.pi)
    return cache[line.pi].get(line.item) or cache[line.pi].get("__header__") or (flt(line.vat_rate), None)


def _apply_orig_vat(pi):
    """UX-R10-G3-02: giấy báo nợ / có — một thuế suất thì ghi đầu phiếu; nhiều thuế suất thì tính VAT theo dòng."""
    vats = {(flt(r.get("vat_rate")), r.get("vat_category") or None) for r in pi.items}
    if len(vats) == 1:
        pi.vat_rate, pi.vat_category = vats.pop()
        pi.sc_vat_by_line = 0
    elif vats:
        pi.sc_vat_by_line = 1


def _returned_by_batch(orig_pr, exclude_return=None):
    """UX-R10-G3-03: SL đã trả NCC (phiếu trả đã ghi sổ, khác phiếu này) theo (vật tư, lô) của phiếu nhập gốc."""
    out = {}
    if not orig_pr:
        return out
    for r in frappe.db.sql("""SELECT i.item, i.batch_no, SUM(ABS(i.qty)) q FROM `tabSC Purchase Receipt Item` i
            JOIN `tabSC Purchase Receipt` ret ON ret.name = i.parent
            WHERE ret.return_against = %s AND ret.name != %s AND ret.docstatus = 1 AND ret.is_return = 1
            GROUP BY i.item, i.batch_no""", (orig_pr, exclude_return or ""), as_dict=True):
        out[(r.item, r.batch_no)] = flt(r.q)
    return out


def _billed_by_batch(orig_pr, exclude_return=None):
    """UX-V82-01: (số đã tính tiền, số đã ghi giảm) theo (vật tư, lô) của phiếu nhập gốc.
    UX-R10-G3-02: "đã tính tiền" theo dòng hóa đơn (_billed_lines), không chỉ hóa đơn ghi phiếu nhập ở đầu phiếu."""
    billed, debited = {}, {}
    if not orig_pr:
        return billed, debited
    for r in _billed_lines(orig_pr):
        billed[(r.item, r.batch_no)] = billed.get((r.item, r.batch_no), 0) + flt(r.qty)
    for r in frappe.db.sql("""SELECT i.item, i.batch_no, SUM(i.qty) q FROM `tabSC PI Item` i JOIN `tabSC Purchase Invoice` p ON p.name = i.parent
            JOIN `tabSC Purchase Receipt` ret ON ret.name = p.purchase_receipt
            WHERE ret.return_against = %s AND ret.name != %s AND p.docstatus < 2 AND IFNULL(p.is_debit_note, 0) = 1
            GROUP BY i.item, i.batch_no""", (orig_pr, exclude_return or ""), as_dict=True):
        debited[(r.item, r.batch_no)] = flt(r.q)
    return billed, debited


def _rejected_qty(orig_pr, item, batch):
    """Số hội đồng không chấp nhận của lô trên phiếu nhập gốc (biên bản đã ký)."""
    rec = frappe.db.get_value("SC Purchase Receipt", orig_pr, "inspection_record")
    if not rec or frappe.db.get_value("SC Receiving Inspection Record", rec, "docstatus") != 1:
        return 0
    return flt(frappe.db.sql("""SELECT COALESCE(SUM(qty_rejected), 0) FROM `tabSC Inspection Record Item`
        WHERE parent = %s AND purchase_receipt = %s AND item = %s AND batch_no = %s""", (rec, orig_pr, item, batch))[0][0])


def po_returned_by_ref(po):
    """UX-R4-G1-02: SL đã trả NCC (phiếu trả đã ghi sổ) theo dòng đơn mua. Dòng phiếu trả không có po_item_ref →
    lấy dòng đơn của dòng phiếu nhập gốc cùng vật tư (cùng lô nếu có), không thấy thì dòng đơn đầu tiên cùng vật tư."""
    rows = frappe.db.sql("""SELECT pr.return_against, pri.item, pri.batch_no, pri.qty, pri.po_item_ref,
            IFNULL(NULLIF(pri.stock_qty, 0), pri.qty) sq
        FROM `tabSC Purchase Receipt Item` pri JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
        WHERE pr.purchase_order = %s AND pr.docstatus = 1 AND pr.is_return = 1""", po.name, as_dict=True)
    out = {}
    if not rows:
        return out
    by_item, cf = {}, {}
    for p in po.items:
        by_item.setdefault(p.item, p.name)
        cf[p.name] = flt(p.get("conversion_factor")) or 1  # HDND-A-05
    for r in rows:
        ref = r.po_item_ref
        if not ref and r.return_against:
            src = frappe.db.sql("""SELECT po_item_ref FROM `tabSC Purchase Receipt Item`
                WHERE parent = %s AND item = %s AND IFNULL(po_item_ref, '') != ''
                ORDER BY (IFNULL(batch_no, '') = %s) DESC, idx LIMIT 1""", (r.return_against, r.item, r.batch_no or ""))
            ref = src[0][0] if src else None
        ref = ref or by_item.get(r.item)
        if ref:
            out[ref] = out.get(ref, 0) + abs(flt(r.sq)) / cf.get(ref, 1)  # HDND-A-05: theo ĐVT của dòng đơn
    return out


def _vnd(v):
    """UX-R5-G1-04: tiền VND không lẻ "1.400" (không "1.400,00")."""
    from frappe.utils import fmt_money
    return fmt_money(flt(v), precision=0)


def _orig_invoice_of(pr_name, items=None):
    """UX-R9-G3-02: hóa đơn mua gốc (đã ghi sổ) của phiếu nhập — theo đầu phiếu, không có thì theo dòng hóa đơn trỏ tới
    dòng phiếu nhập (pr_item_ref — hóa đơn HĐĐT gộp nhiều phiếu nhập chỉ ghi phiếu nhập đầu ở đầu phiếu).
    UX-R10-G3-02: items = [(vật tư, lô)] của phiếu trả → hóa đơn có dòng đúng vật tư / lô đó (phiếu nhập nhiều hóa đơn)."""
    if not pr_name:
        return None
    if items:
        lines = _billed_lines(pr_name)
        for it, b in items:
            src = _pick_orig_line(lines, it, b)
            if src:
                return frappe.db.get_value("SC Purchase Invoice", src.pi, ["name", "vat_rate"], as_dict=True)
    flt_ = {"docstatus": 1, "is_debit_note": 0, "is_credit_note": 0}
    orig = frappe.db.get_value("SC Purchase Invoice", {"purchase_receipt": pr_name, **flt_}, ["name", "vat_rate"], as_dict=True)
    if orig:
        return orig
    name = (frappe.db.sql("""SELECT pi.name FROM `tabSC PI Item` pii JOIN `tabSC Purchase Invoice` pi ON pi.name = pii.parent
        JOIN `tabSC Purchase Receipt Item` pri ON pri.name = pii.pr_item_ref
        WHERE pri.parent = %s AND pi.docstatus = 1 AND COALESCE(pi.is_debit_note, 0) = 0 AND COALESCE(pi.is_credit_note, 0) = 0
        ORDER BY pi.creation LIMIT 1""", pr_name) or [[None]])[0][0]
    return frappe.db.get_value("SC Purchase Invoice", name, ["name", "vat_rate"], as_dict=True) if name else None


def _copy_line_vat(pi, orig_name):
    """UX-R9-G3-02: giấy báo nợ / có lấy thuế suất theo dòng hóa đơn gốc (hóa đơn nhiều thuế suất); hóa đơn gốc một thuế
    suất thì giữ như cũ (thuế suất đầu phiếu)."""
    from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import invoice_line_vat
    vat = invoice_line_vat(orig_name)
    head = vat.pop("__header__", None)
    if not vat:
        return
    default = head or (flt(pi.vat_rate), None)
    lines = [vat.get(r.item, default) for r in pi.items]
    if len(set(lines)) <= 1 and lines:
        pi.vat_rate, pi.vat_category = lines[0][0], lines[0][1]
        pi.sc_vat_by_line = 0
        return
    pi.sc_vat_by_line = 1
    for r, (rate, cat) in zip(pi.items, lines):
        r.vat_rate, r.vat_category = rate, cat


def _reusable_batch(item, supplier_batch_no, expiry_date, supplier=None):
    """HDND-XS-09: lô hệ thống đã có của cùng mã, cùng số lô NCC, cùng hạn dùng (và cùng NCC nếu lô có ghi NCC) — không
    sinh lô mới cho lần nhận sau. Bỏ qua lô đã vô hiệu, đang bị khóa (Tạm khóa / Thu hồi / Chờ hủy / Đã hủy) hoặc bị KCS chặn."""
    sbn = (supplier_batch_no or "").strip()
    if not (item and sbn and expiry_date):
        return None
    from supplycore.utils.batch_status import LOCK_STATUSES
    rows = frappe.db.sql("""SELECT name FROM `tabSC Batch`
        WHERE item = %(i)s AND TRIM(supplier_batch_no) = %(b)s AND expiry_date = %(e)s
          AND (IFNULL(supplier, '') = '' OR %(s)s = '' OR supplier = %(s)s)
          AND IFNULL(disabled, 0) = 0 AND IFNULL(blocked, 0) = 0 AND IFNULL(sc_batch_status, '') NOT IN %(lk)s
        ORDER BY creation LIMIT 1""", {"i": item, "b": sbn, "e": getdate(expiry_date), "s": supplier or "",
                                       "lk": tuple(LOCK_STATUSES)})
    return rows[0][0] if rows else None


def batch_source_receipt(batch, supplier=None, qty=0, exclude=None):
    """HDND-C-08: phiếu nhập gốc (đã ghi sổ, không phải phiếu trả) của lô — phiếu còn đủ SL trả (đã nhập trừ đã trả)
    cho `qty`; nhiều phiếu thì phiếu còn nhiều nhất. Không phiếu nào đủ → None (phiếu trả không ghi phiếu gốc)."""
    if not batch:
        return None
    rows = frappe.db.sql("""SELECT p.name, SUM(i.qty * IFNULL(NULLIF(i.conversion_factor, 0), 1)) got,
            (SELECT COALESCE(SUM(ri.qty * IFNULL(NULLIF(ri.conversion_factor, 0), 1)), 0) FROM `tabSC Purchase Receipt Item` ri
              JOIN `tabSC Purchase Receipt` rp ON rp.name = ri.parent
              WHERE rp.return_against = p.name AND rp.docstatus = 1 AND rp.name != %(ex)s AND ri.batch_no = %(b)s) returned
        FROM `tabSC Purchase Receipt Item` i JOIN `tabSC Purchase Receipt` p ON p.name = i.parent
        WHERE i.batch_no = %(b)s AND p.docstatus = 1 AND IFNULL(p.is_return, 0) = 0
          AND (%(s)s = '' OR p.supplier = %(s)s)
        GROUP BY p.name ORDER BY p.posting_date, p.name""", {"b": batch, "s": supplier or "", "ex": exclude or ""}, as_dict=True)
    best = max(rows, key=lambda r: flt(r.got) - flt(r.returned), default=None)
    if not best or flt(best.got) - flt(best.returned) + 1e-9 < flt(qty):
        return None
    return best.name


def return_source_receipt(ret):
    """HDND-C-08: phiếu nhập gốc của phiếu trả — return_against; phiếu trả cũ không ghi (vd lập từ lệnh thu hồi) thì
    suy theo lô khi mọi dòng cùng một phiếu nhập gốc."""
    if ret.get("return_against"):
        return ret.return_against
    srcs = {batch_source_receipt(r.batch_no, ret.supplier) for r in ret.items if r.get("batch_no")}
    srcs.discard(None)
    return srcs.pop() if len(srcs) == 1 else None


def _recall_return_unbilled(ret) -> bool:
    """UX-R10-G2-04: phiếu trả lập từ lệnh thu hồi, phiếu nhập gốc của lô chưa có hóa đơn → không tự lập giấy báo nợ.

    Báo người dùng đúng lý do (hàng thu hồi, chưa có hóa đơn) và giao việc (ToDo) cho kế toán: khi nhận hóa đơn của NCC,
    mở phiếu trả và bấm "Lập giấy báo nợ NCC". Trả True khi đã xử lý theo nhánh này."""
    rcl = frappe.db.get_value("SC Recall Notice", {"return_pr": ret.name}, "name")
    if not rcl and not (ret.get("return_reason") or "").startswith("Thu hồi "):
        return False
    src = return_source_receipt(ret)
    if src and _billed_lines(src):
        return False
    rcl = rcl or (ret.return_reason or "")[len("Thu hồi "):].split(":")[0].strip()
    msg = _("Chưa lập giấy báo nợ: phiếu trả {0} là hàng thu hồi{1}, phiếu nhập gốc {2} chưa có hóa đơn của nhà cung cấp — "
            "chưa có công nợ để ghi giảm. Khi nhận hóa đơn, Kế toán mở phiếu trả này và bấm \"Lập giấy báo nợ NCC\".").format(
        ret.name, _(" (lệnh {0})").format(rcl) if rcl else "", src or _("(chưa xác định)"))
    try:
        ret.add_comment("Comment", msg)
    except Exception:
        pass
    # HDND-D-15 (UX-R11-G4-HDND-D-15): chỉ Kế toán / KTT được cấu hình phạm vi (nếu có) nhận việc
    from supplycore.utils.assign import role_recipients
    users = role_recipients(["SupplyCore Accountant", "SupplyCore Chief Accountant"])
    for u in users:
        if frappe.db.exists("ToDo", {"reference_type": ret.doctype, "reference_name": ret.name, "allocated_to": u,
                                     "status": "Open"}):
            continue
        frappe.get_doc({"doctype": "ToDo", "allocated_to": u, "reference_type": ret.doctype, "reference_name": ret.name,
                        "description": msg, "priority": "Medium", "assigned_by": frappe.session.user,
                        "date": frappe.utils.today()}).insert(ignore_permissions=True)
    frappe.msgprint(msg, title=_("Chưa cần giấy báo nợ"), indicator="blue")
    return True
