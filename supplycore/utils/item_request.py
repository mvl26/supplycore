"""F09 — Quy trình đề nghị và duyệt mã vật tư (SC Item Request)."""

import re
import unicodedata
from difflib import SequenceMatcher

import frappe
from frappe import _
from frappe.utils import add_days, cint, getdate, now, nowdate

from supplycore.utils import settings

DRAFT, STD, COUNCIL, MORE, APPROVED, REJECTED, EXISTING = (
    "Nháp", "Chờ chuẩn hóa", "Chờ hội đồng", "Yêu cầu bổ sung", "Đã duyệt", "Từ chối", "Dùng mã hiện có")
ITEM_MASTER = "SupplyCore Item Master"
STD_ROLES = {ITEM_MASTER, "SupplyCore Manager", "System Manager"}
COUNCIL_ROLES = {"SupplyCore Council Member", "SupplyCore Manager", "System Manager"}
THRESHOLD, DUP = 0.8, 0.95
IMPORTANT = ("uom", "common_code", "specification")


def norm(s):
    s = unicodedata.normalize("NFKD", (s or "").replace("đ", "d").replace("Đ", "D"))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]", "", s)


def score(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def find_similar(name, brand=None, model=None, reg_no=None, exclude=None, limit=5):
    """(2): so khớp mờ tên (+ hãng, model), số lưu hành trùng = 1."""
    key = f"{name} {brand or ''} {model or ''}"
    out = []
    for it in frappe.get_all("SC Item", filters={"disabled": 0}, fields=["name", "item_name", "brand_name", "manufacturer",
                                                                        "model", "registration_no"]):
        if it.name == exclude:
            continue
        if reg_no and it.registration_no and norm(reg_no) == norm(it.registration_no):
            out.append({"item": it.name, "item_name": it.item_name, "score": 1.0, "matched_on": _("Số lưu hành")})
            continue
        s_name = score(name, it.item_name)
        s_full = score(key, f"{it.item_name} {it.brand_name or it.manufacturer or ''} {it.model or ''}") if (brand or model) else 0
        s = max(s_name, s_full)
        if s >= THRESHOLD - 0.15:
            # UX-V12-04: ghi đúng tiêu chí đã khớp (phiếu không có hãng / model thì chỉ khớp theo tên)
            on = _("Tên") if s_name >= s_full else ", ".join([_("Tên")] + ([_("hãng")] if brand else []) + ([_("model")] if model else []))
            out.append({"item": it.name, "item_name": it.item_name, "score": round(s, 3), "matched_on": on})
    out.sort(key=lambda r: -r["score"])
    return out[:limit]


@frappe.whitelist()
def similar(name, brand=None, model=None, reg_no=None):
    return find_similar(name, brand, model, reg_no)


# ---------------------------------------------------------------------------
# Phiếu
# ---------------------------------------------------------------------------
@frappe.whitelist()
def item_defaults(item):
    """UX-V62-04: đề nghị Sửa thông tin / Ngừng sử dụng — điền sẵn từ vật tư đã chọn."""
    it = frappe.get_doc("SC Item", item)
    it.check_permission("read")
    out = {"proposed_name": it.item_name, "technical_spec": it.get("specification") or it.get("description"),
           "brand": it.get("brand_name") or it.get("manufacturer"), "model": it.get("model"), "item_group": it.item_group,
           "uom": it.uom, "reg_no": it.get("registration_no"), "common_code": it.get("common_code"), "item_type": it.get("item_type"),
           "tbyt_class": it.get("risk_class")}
    return {k: v for k, v in out.items() if v not in (None, "")}


def _fill_from_item(doc):
    if doc.request_type == "Mã mới" or not doc.ref_item:
        return
    for k, v in item_defaults(doc.ref_item).items():
        if doc.meta.has_field(k) and not doc.get(k):
            doc.set(k, v)


def validate(doc):
    if doc.request_type != "Mã mới" and not doc.ref_item:
        frappe.throw(_("Chọn mã hiện có cần sửa / ngừng"))
    _fill_from_item(doc)
    # UX-V62-12: mã đã vô hiệu — không sửa thông tin; ngừng thì đã ngừng sẵn
    if doc.docstatus == 0 and doc.ref_item and doc.request_type != "Mã mới":
        dis, disc = frappe.db.get_value("SC Item", doc.ref_item, ["disabled", "is_discontinued"]) or (0, 0)
        if doc.request_type == "Sửa thông tin" and dis:
            frappe.throw(_("Mã {0} đang bị vô hiệu — bật lại mã ở danh mục vật tư trước khi đề nghị sửa thông tin").format(doc.ref_item))
        if doc.request_type == "Ngừng sử dụng" and disc:
            frappe.throw(_("Mã {0} đã ngừng sử dụng").format(doc.ref_item))
    if doc.request_type == "Mã mới" and (doc.est_annual_qty or 0) <= 0:
        frappe.throw(_("Dự kiến số lượng/năm phải lớn hơn 0"))
    if doc.docstatus == 0:
        doc.set("duplicate_check", [])
        if doc.request_type == "Mã mới":
            for m in find_similar(doc.proposed_name, doc.brand, doc.model, doc.reg_no):
                if m["score"] >= THRESHOLD:
                    doc.append("duplicate_check", m)
        doc.max_score = max((r.score for r in doc.duplicate_check), default=0)
        if doc.duplicate_check:  # UX-V12-04: báo ngay khi lưu, không để người lập tự tìm bảng cuối phiếu
            top = doc.duplicate_check[0]
            frappe.msgprint(_("Có {0} mã gần giống, giống nhất: {1} — {2} ({3:.0f}%). Xem bảng \"Mã gần giống\" cuối phiếu; "
                              "nếu đúng là cùng vật tư, bộ phận chuẩn hóa sẽ chọn \"Dùng mã hiện có\".").format(
                len(doc.duplicate_check), top.item, top.item_name, top.score * 100), indicator="orange", alert=True)
        if doc.is_new() or not doc.status:
            doc.status = DRAFT


def _roles():
    return set(frappe.get_roles())


def _not_requester(doc):
    if frappe.session.user == doc.owner and frappe.session.user != "Administrator":  # BR04
        frappe.throw(_("Người đề nghị không duyệt phiếu của mình (F09-BR04)"), frappe.PermissionError)


def send(doc):
    """(1) Gửi chuẩn hóa (cả khi bổ sung xong)."""
    if doc.status not in (DRAFT, MORE):
        frappe.throw(_("Phiếu đang ở {0}").format(doc.status))
    if frappe.session.user not in (doc.owner, "Administrator"):  # UX-V65-12
        frappe.throw(_("Chỉ người lập gửi chuẩn hóa phiếu của mình"), frappe.PermissionError)
    doc.status = STD
    if doc.decision == "Bổ sung":  # UX-V62-09: gửi lại sau bổ sung — bỏ quyết định cũ
        doc.decision = None
    doc.save()
    return doc.status


def standardize(doc, use_existing=None, note=None):
    """(3)(4) Chuyên viên danh mục chuẩn hóa → hội đồng; E1: dùng mã hiện có thì đóng phiếu."""
    if not (STD_ROLES & _roles()) and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ chuyên viên danh mục chuẩn hóa"), frappe.PermissionError)
    if doc.status != STD:
        frappe.throw(_("Phiếu không ở bước Chờ chuẩn hóa"))
    doc.standardized_by = frappe.session.user
    if use_existing:
        if not frappe.db.exists("SC Item", use_existing):
            frappe.throw(_("Không có mã {0}").format(use_existing))
        doc.created_item, doc.decision, doc.decision_note, doc.status = use_existing, EXISTING, note, EXISTING
        doc.flags.ignore_permissions = True
        doc.submit()
        return doc.status
    if doc.request_type == "Mã mới" and doc.max_score >= DUP and not note:
        frappe.throw(_("Trùng mã hiện có (độ giống {0:.2f}). Chọn \"Dùng mã hiện có\" hoặc ghi lý do vẫn tạo mã mới").format(doc.max_score))
    doc.status = COUNCIL
    doc.decision_note = note
    doc.save()
    return doc.status


def decide(doc, decision, note=None):
    """(5) Hội đồng quyết định; E4 khẩn cấp: Trưởng phòng VT duyệt tạm."""
    if decision not in ("Đồng ý", "Không đồng ý", "Bổ sung"):
        frappe.throw(_("Quyết định không hợp lệ"))
    _not_requester(doc)
    roles = _roles()
    # UX-V62-02: kiểm quyền trước, câu báo nêu đúng lý do
    if not (COUNCIL_ROLES & roles) and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ hội đồng hoặc Trưởng phòng VT (phiếu khẩn cấp) được quyết định đề nghị mã"), frappe.PermissionError)
    urgent_ok = doc.is_urgent and bool({"SupplyCore Manager", "System Manager"} & roles or frappe.session.user == "Administrator")
    if doc.status != COUNCIL and not (urgent_ok and doc.status == STD):
        frappe.throw(_("Phiếu chưa tới bước hội đồng"))
    doc.decision_note = note
    if decision == "Bổ sung":
        doc.decision, doc.status = decision, MORE
        doc.flags.ignore_permissions = True
        doc.save()
        frappe.get_doc({"doctype": "ToDo", "allocated_to": doc.owner, "reference_type": doc.doctype, "reference_name": doc.name,
                        "description": _("Bổ sung đề nghị mã {0}: {1}").format(doc.name, note or "")}).insert(ignore_permissions=True)
        return doc.status
    if decision == "Đồng ý" and doc.request_type == "Mã mới":
        from supplycore.utils.chemical import check_request
        check_request(doc)  # F37 (1)
    doc.decision = decision
    doc.status = APPROVED if decision == "Đồng ý" else REJECTED
    if decision == "Đồng ý" and doc.is_urgent and "SupplyCore Council Member" not in roles:
        doc.provisional_by = frappe.session.user
    elif decision == "Đồng ý" and doc.is_urgent:
        doc.ratified_on = now()
    doc.flags.ignore_permissions = True
    doc.submit()
    return doc.status


def ratify(doc):
    """E4: hội đồng phê chuẩn phiếu khẩn cấp đã duyệt tạm."""
    if "SupplyCore Council Member" not in _roles() and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ hội đồng phê chuẩn"), frappe.PermissionError)
    doc.db_set("ratified_on", now())
    return doc.ratified_on


def before_submit(doc):
    if doc.status not in (APPROVED, REJECTED, EXISTING):
        frappe.throw(_("Phiếu chỉ kết thúc qua quyết định của hội đồng hoặc chuyên viên"))


def on_submit(doc):
    """(6) Đồng ý → tạo / sửa / ngừng mã, liên kết hai chiều (AC02, BR03), báo người đề nghị."""
    if doc.status == APPROVED:
        if doc.request_type == "Mã mới":
            from supplycore.utils.chemical import item_extra
            item = _create_item(doc, extra=item_extra(doc))
        elif doc.request_type == "Sửa thông tin":
            item = _update_item(doc)
        else:
            item = _discontinue(doc)
        doc.db_set("created_item", item)
    _link_award_rows(doc)  # HDND-A-07
    frappe.get_doc({"doctype": "ToDo", "allocated_to": doc.owner, "reference_type": doc.doctype, "reference_name": doc.name,
                    "description": _("Đề nghị mã {0}: {1}{2}").format(
                        doc.name, doc.status, f" — {doc.created_item}" if doc.created_item else "")}).insert(ignore_permissions=True)


def _link_award_rows(doc):
    """HDND-A-07 (F15-E2): đề nghị mã lập từ dòng kết quả trúng thầu được duyệt (mã mới hoặc dùng mã hiện có)
    → dòng kết quả chưa có mã tự nhận mã; báo trên kết quả LCNT."""
    if not doc.get("created_item") or doc.status not in (APPROVED, EXISTING):
        return
    rows = frappe.db.sql("""SELECT name, parent, lot_no FROM `tabSC Award Decision Item`
        WHERE item_request = %s AND IFNULL(item, '') = '' AND parenttype = 'SC Award Decision'""", doc.name, as_dict=True)
    for r in rows:
        if frappe.db.get_value("SC Award Decision", r.parent, "docstatus") == 2:
            continue
        frappe.db.set_value("SC Award Decision Item", r.name, "item", doc.created_item, update_modified=False)
        try:
            frappe.get_doc("SC Award Decision", r.parent).add_comment("Info", _("Phần {0}: nhận mã {1} từ đề nghị mã {2}").format(
                r.lot_no, doc.created_item, doc.name))
        except Exception:
            frappe.log_error(title="HDND-A-07 award comment")


def _item_values(doc):
    risk = doc.tbyt_class if doc.tbyt_class in ("A", "B", "C", "D") else None
    return {"item_name": doc.proposed_name, "item_group": doc.item_group, "uom": doc.uom, "description": doc.technical_spec,
            "specification": doc.technical_spec, "brand_name": doc.brand, "manufacturer": doc.brand, "model": doc.model,
            "registration_no": doc.reg_no, "risk_class": risk, "common_code": doc.common_code, "item_image": doc.photo}


def _create_item(doc, extra=None):
    code = doc.proposed_code or frappe.model.naming.make_autoname("VT-.YYYY.-.#####")
    vals = {k: v for k, v in _item_values(doc).items() if v}
    vals.update(extra or {})
    country = doc.origin and frappe.db.get_value("Country", {"name": ["like", doc.origin]})
    if country:
        vals["country_of_origin"] = country
    it = frappe.get_doc({"doctype": "SC Item", "item_code": code, "is_stock_item": 1, "is_purchase_item": 1,
                         "sc_item_request": doc.name, **vals})
    it.flags.from_item_request = True
    it.flags.ignore_permissions = True
    it.insert()
    if it.flags.get("legal_missing"):  # UX-R3-G1-03: nhắc bổ sung thông tin pháp lý
        note = _("Mã {0} tạo từ đề nghị {1} còn thiếu thông tin pháp lý: {2} — chuyên viên danh mục bổ sung trên vật tư.").format(
            it.name, doc.name, ", ".join(it.flags.legal_missing))
        it.add_comment("Comment", note)
        doc.add_comment("Comment", note)
    if doc.replaces_item:
        frappe.db.set_value("SC Item", doc.replaces_item, "replaced_by", it.name)
    return it.name


def _has_txn(item):
    return bool(frappe.db.exists("SC Stock Ledger Entry", {"item": item, "is_cancelled": 0}))


def _update_item(doc):
    """E3: sửa thông tin quan trọng khi đã có giao dịch → tạo mã mới, liên kết thay thế, ngừng mã cũ."""
    item = frappe.get_doc("SC Item", doc.ref_item)
    vals = {k: v for k, v in _item_values(doc).items() if v}
    important = [k for k in IMPORTANT if vals.get(k) and str(vals[k]) != str(item.get(k) or "")]
    if important and _has_txn(item.name):
        new = _create_item(doc, {"item_name": vals.get("item_name") or item.item_name})
        frappe.db.set_value("SC Item", item.name, {"replaced_by": new, "is_discontinued": 1, "discontinue_from": nowdate()})
        return new
    item.update(vals)
    item.sc_item_request = doc.name
    item.flags.from_item_request = True
    item.flags.ignore_permissions = True
    item.save()
    return item.name


def _discontinue(doc):
    """E2: ngừng — chặn đặt mới; tự disable khi hết tồn hoặc tới ngày hiệu lực (job ngày)."""
    frappe.db.set_value("SC Item", doc.ref_item, {"is_discontinued": 1, "discontinue_from": doc.discontinue_from or nowdate(),
                                                  "sc_item_request": doc.name, "replaced_by": doc.replaces_item})
    return doc.ref_item


# ---------------------------------------------------------------------------
# Hook, job
# ---------------------------------------------------------------------------
def guard_item_insert(doc, method=None):
    """AC03: bật bắt buộc duyệt → chỉ System Manager / Item Master tạo SC Item trực tiếp."""
    if doc.flags.from_item_request or not cint(settings.get("require_item_approval")):
        return
    if frappe.session.user == "Administrator" or {"System Manager", ITEM_MASTER} & _roles():
        return
    frappe.throw(_("Tạo mã vật tư mới qua Phiếu đề nghị mã (cấu hình bắt buộc duyệt đang bật)"), frappe.PermissionError,
                 title=_("F09"))


def validate_unique(doc, method=None):
    """BR01: không có hai SC Item cùng hãng, model, quy cách, đơn vị."""
    brand = doc.get("brand_name") or doc.get("manufacturer")
    if not (brand and doc.get("model") and doc.get("specification") and doc.uom):
        return
    for o in frappe.get_all("SC Item", filters={"name": ["!=", doc.name], "model": doc.model, "uom": doc.uom, "disabled": 0},
                            fields=["name", "brand_name", "manufacturer", "specification"]):
        if norm(o.brand_name or o.manufacturer) == norm(brand) and norm(o.specification) == norm(doc.specification):
            frappe.throw(_("Trùng mã {0} (cùng hãng, model, quy cách, đơn vị) — F09-BR01").format(o.name))


# HDND-A-06: chứng từ mua chặn mã ngừng — đơn mua kiểm mọi dòng (như cũ); chứng từ khác chỉ kiểm dòng mới / đổi mã
# (hợp đồng, báo giá, lệnh gọi hàng đang có không bị khóa khi lưu lại vì một mã ngừng sau khi lập)
DISCONTINUED_CHECK_ALL = {"SC Purchase Order", "SC Material Request"}


def block_discontinued(doc, method=None):
    """E2: chặn đặt hàng mới vật tư ngừng sử dụng / đã vô hiệu (PO, yêu cầu vật tư, báo giá, hợp đồng, lệnh gọi hàng)."""
    dt = doc.get("doctype")
    if (doc.get("docstatus") or 0) != 0 and dt != "SC Purchase Order":
        return
    # HDND-A-06: đề nghị chuyển kho nội bộ được dùng nốt tồn của mã ngừng — chỉ chặn yêu cầu vật tư (thường / khẩn)
    if dt == "SC Material Request" and doc.get("request_type") == "Internal Transfer":
        return
    old = set()
    if dt and dt not in DISCONTINUED_CHECK_ALL and hasattr(doc, "is_new") and not doc.is_new():
        before = doc.get_doc_before_save()
        if before:
            old = {(r.get("name"), r.get("item") or r.get("item_code")) for r in before.get("items") or []}
    for r in doc.get("items") or []:
        code = r.get("item") or r.get("item_code")
        if not code or (r.get("name"), code) in old:
            continue
        disc, dis, rep = frappe.get_cached_value("SC Item", code, ["is_discontinued", "disabled", "replaced_by"]) or (0, 0, None)
        if disc or dis:
            frappe.throw(_("Dòng {0}: {1} đã ngừng sử dụng{2}").format(
                r.idx, code, _(" — dùng mã thay thế {0}").format(rep) if rep else ""), title=_("Vật tư ngừng sử dụng (F09)"))


def daily_check():
    """E2: disable mã ngừng khi hết tồn / tới ngày; E4: phiếu khẩn cấp quá 30 ngày chưa phê chuẩn → alert."""
    for it in frappe.get_all("SC Item", filters={"is_discontinued": 1, "disabled": 0}, fields=["name", "discontinue_from"]):
        qty = frappe.db.sql("SELECT COALESCE(SUM(qty_change), 0) FROM `tabSC Stock Ledger Entry` WHERE item = %s AND is_cancelled = 0",
                            it.name)[0][0]
        if qty <= 0 or (it.discontinue_from and getdate(it.discontinue_from) < getdate(add_days(nowdate(), -365))):
            frappe.db.set_value("SC Item", it.name, "disabled", 1)
    for r in frappe.get_all("SC Item Request", filters={"docstatus": 1, "is_urgent": 1, "status": APPROVED,
                                                         "ratified_on": ["is", "not set"], "modified": ["<", add_days(nowdate(), -30)]},
                            fields=["name", "proposed_name"]):
        if not frappe.db.exists("SC Alert", {"alert_type": "item_request_unratified", "reference_name": r.name, "resolved": 0}):
            frappe.get_doc({"doctype": "SC Alert", "alert_type": "item_request_unratified", "severity": "Warning", "alert_date": now(),
                            "reference_doctype": "SC Item Request", "reference_name": r.name,
                            "title": _("Mã khẩn cấp {0} quá 30 ngày chưa được hội đồng phê chuẩn").format(r.proposed_name)[:140]
                            }).insert(ignore_permissions=True)


@frappe.whitelist()
def decide_batch(names, decision, note=None):
    """(5) Phiên họp hội đồng: quyết định nhiều phiếu một lần."""
    import json
    names = json.loads(names) if isinstance(names, str) else names
    out = {}
    for n in names:
        try:
            out[n] = decide(frappe.get_doc("SC Item Request", n), decision, note)
        except frappe.ValidationError as e:
            out[n] = str(e)
    return out


@frappe.whitelist()
def print_list(names=None, status=None):
    """PF-18 Danh sách đề nghị bổ sung danh mục."""
    import json
    filters = {"status": status or COUNCIL}
    if names:
        filters = {"name": ["in", json.loads(names) if isinstance(names, str) else names]}
    rows = frappe.get_all("SC Item Request", filters=filters, fields=["*"], order_by="creation")
    doc = frappe._dict(name=_("DS-{0}").format(nowdate()), docstatus=1, creation=now())
    return frappe.render_template("templates/sc_print/pf18_item_requests.html", {"rows": rows, "doc": doc, "frappe": frappe})
