"""F04 — Hàm dùng chung cho biểu mẫu in tiếng Việt (đăng ký jinja methods trong hooks.py)."""

import frappe
from frappe.utils import cint, flt, formatdate, getdate, today

_DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
_SCALES = ["", "nghìn", "triệu", "tỷ"]


def _read_triple(n, full):
    """Đọc 0..999. full=True: đọc đủ 'không trăm' (nhóm không đứng đầu)."""
    h, t, u = n // 100, (n // 10) % 10, n % 10
    words = []
    if h or full:
        words += [_DIGITS[h], "trăm"]
    if t == 0:
        if u and (h or full):
            words.append("lẻ")
    elif t == 1:
        words.append("mười")
    else:
        words += [_DIGITS[t], "mươi"]
    if u:
        if u == 1 and t > 1:
            words.append("mốt")
        elif u == 4 and t > 1:
            words.append("tư")
        elif u == 5 and t >= 1:
            words.append("lăm")
        else:
            words.append(_DIGITS[u])
    return words


def number_in_words_vi(n) -> str:
    n = int(round(flt(n)))
    if n == 0:
        return "không"
    neg, n = n < 0, abs(n)
    groups = []
    while n:
        groups.append(n % 1000)
        n //= 1000
    words = []
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if g == 0:
            continue
        words += _read_triple(g, full=bool(words))
        scale = " ".join(x for x in [_SCALES[i % 3]] + ["tỷ"] * (i // 3) if x)
        if scale:
            words.append(scale)
    out = " ".join(w for w in words if w)
    return ("âm " if neg else "") + out


def money_in_words_vi(amount, currency="đồng") -> str:
    """F04-BR01: 1234567 → 'Một triệu hai trăm ba mươi tư nghìn năm trăm sáu mươi bảy đồng'."""
    v = flt(amount)
    whole = int(abs(v) + 1e-9) * (1 if v >= 0 else -1)
    frac = round(abs(v) - abs(whole), 2)
    words = number_in_words_vi(whole)
    if frac >= 0.005:  # UX-V43-05: 37,5 → "Ba mươi bảy phẩy năm đồng" (khớp số in trên phiếu)
        digits = f"{frac:.2f}"[2:].rstrip("0")
        names = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
        words = f"{words} phẩy " + (number_in_words_vi(int(digits)) if len(digits) == 2 and digits[0] != "0"
                                    else " ".join(names[int(c)] for c in digits))
    s = f"{words} {currency}".strip()
    return s[:1].upper() + s[1:]


def fmt_money(v) -> str:
    """Tiền VND: số nguyên dùng dấu chấm ngăn nghìn; UX-V42-02: có phần lẻ (đơn giá 12,5) thì in tối đa 2 chữ số
    thập phân với dấu phẩy — để đơn giá × SL trên phiếu khớp thành tiền."""
    v = flt(v)
    if abs(v - round(v)) < 0.005:
        return f"{v:,.0f}".replace(",", ".")
    s = f"{v:,.2f}".rstrip("0").rstrip(".")
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_qty(v) -> str:
    v = flt(v, 3)
    s = f"{v:,.3f}".rstrip("0").rstrip(".")
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_date(d) -> str:
    return formatdate(d, "dd/MM/yyyy") if d else ""


def date_line(d=None, place=None) -> str:
    d = getdate(d or today())
    p = place or (get_settings_value("site_address") or "").split(",")[-1].strip()
    return f"{p + ', ' if p else ''}ngày {d.day:02d} tháng {d.month:02d} năm {d.year}"


def get_settings_value(field):
    try:
        return frappe.get_cached_doc("SupplyCore Settings").get(field)
    except Exception:
        return None


def print_header():
    s = frappe.get_cached_doc("SupplyCore Settings")
    return {
        "parent_agency": s.get("parent_agency") or "",
        "hospital_name": s.get("site_name") or "",
        "short_name": s.get("hospital_short_name") or "",
        "address": s.get("site_address") or "",
        "tax_id": s.get("hospital_tax_id") or "",
        "logo": s.get("hospital_logo") or "",
    }


def signer(chuc_danh, fallback_user=None) -> str:
    """Họ tên người ký theo chức danh trong Cấu hình (F01) — rỗng nếu chưa khai."""
    for r in frappe.get_cached_doc("SupplyCore Settings").get("signers") or []:
        if (r.chuc_danh or "").lower() == (chuc_danh or "").lower():
            return r.ho_ten or (frappe.db.get_value("User", r.user, "full_name") if r.user else "")
    if fallback_user:
        return frappe.db.get_value("User", fallback_user, "full_name") or ""
    return ""


def watermark(doc) -> str:
    """F04-BR02."""
    # UX-R12-G2-04: chỉ chứng từ có ghi sổ (submittable) mới có trạng thái NHÁP / ĐÃ HỦY (lô, vật tư… docstatus luôn 0)
    try:
        if doc.get("doctype") and not frappe.get_meta(doc.get("doctype")).is_submittable:
            return ""
    except Exception:
        pass
    ds = cint(doc.get("docstatus"))
    return "NHÁP" if ds == 0 else ("ĐÃ HỦY" if ds == 2 else "")


def qty_with_conversion(row, qty_field="qty") -> str:
    """F04-BR03 / F08-AC01: '2 Thùng (2.000 Cái)' khi ĐVT dòng khác ĐVT gốc của vật tư."""
    qty, uom = flt(row.get(qty_field)), row.get("uom")
    text = f"{fmt_qty(qty)}"
    item = row.get("item") or row.get("item_code")
    if not item or not uom:
        return text
    base = frappe.get_cached_value("SC Item", item, "uom")
    if not base or uom == base:
        return text
    f = flt(row.get("conversion_factor"))
    if not f or f == 1:
        from supplycore.utils.item_master import conversion_map
        f = flt(conversion_map(item).get(uom))
    if f and f != 1:
        text += f" {uom} ({fmt_qty(qty * f)} {base})"
    return text


def item_attr(item, field):
    return frappe.get_cached_value("SC Item", item, field) if item else ""


# ---------------------------------------------------------------------------
# Code 128-B dạng SVG (nhãn lô PF-14) — không phụ thuộc thư viện ngoài
# ---------------------------------------------------------------------------
_C128 = [
    "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312", "132212", "221213",
    "221312", "231212", "112232", "122132", "122231", "113222", "123122", "123221", "223211", "221132",
    "221231", "213212", "223112", "312131", "311222", "321122", "321221", "312212", "322112", "322211",
    "212123", "212321", "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
    "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121", "313121", "211331",
    "231131", "213113", "213311", "213131", "311123", "311321", "331121", "312113", "312311", "332111",
    "314111", "221411", "431111", "111224", "111422", "121124", "121421", "141122", "141221", "112214",
    "112412", "122114", "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
    "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112", "421211", "212141",
    "214121", "412121", "111143", "111341", "131141", "114113", "114311", "411113", "411311", "113141",
    "114131", "311141", "411131", "211412", "211214", "211232", "2331112",
]


def code128_svg(value, height=40, module=1.4, show_text=True) -> str:
    value = "".join(ch for ch in str(value or "") if 32 <= ord(ch) <= 126)
    if not value:
        return ""
    codes = [104] + [ord(ch) - 32 for ch in value]
    check = (codes[0] + sum(i * c for i, c in enumerate(codes[1:], 1))) % 103
    codes += [check, 106]
    x, bars = 10 * module, []
    for c in codes:
        for i, w in enumerate(_C128[c]):
            width = int(w) * module
            if i % 2 == 0:
                bars.append(f'<rect x="{x:.2f}" y="0" width="{width:.2f}" height="{height}"/>')
            x += width
    total = x + 10 * module
    text = (f'<text x="{total / 2:.1f}" y="{height + 11}" font-size="10" text-anchor="middle" '
            f'font-family="monospace">{frappe.utils.escape_html(value)}</text>') if show_text else ""
    h = height + (14 if show_text else 0)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="none" width="{total:.0f}" height="{h}" '
            f'viewBox="0 0 {total:.2f} {h}"><g fill="#000">{"".join(bars)}</g>{text}</svg>')


# ---------------------------------------------------------------------------
# Tên dùng trong Jinja (hooks.jinja.methods) — tiền tố sc_ để không trùng hàm của Frappe
# ---------------------------------------------------------------------------
def sc_money_in_words(amount):
    return money_in_words_vi(amount)


def sc_fmt_money(v):
    return fmt_money(v)


def sc_fmt_qty(v):
    return fmt_qty(v)


def sc_fmt_date(d):
    return fmt_date(d)


def sc_date_line(d=None):
    return date_line(d)


def sc_print_header():
    return frappe._dict(print_header())


def sc_signer(chuc_danh, fallback_user=None):
    return signer(chuc_danh, fallback_user)


def sc_watermark(doc):
    return watermark(doc)


def sc_qty(row, qty_field="qty"):
    return qty_with_conversion(row, qty_field)


def sc_item(item, field):
    return item_attr(item, field)


def sc_setting(field):
    return get_settings_value(field)


def sc_code128(value):
    return code128_svg(value)


# F37-BR03: hình đồ cảnh báo GHS trên nhãn lô (khung thoi viền đỏ + mã hình đồ + tên nhóm)
_GHS_SYMBOL = {"GHS01": "💥", "GHS02": "🔥", "GHS03": "⭕", "GHS04": "⬭", "GHS05": "⚗", "GHS06": "☠", "GHS07": "!",
               "GHS08": "✸", "GHS09": "♣"}


def sc_ghs(item, size_mm=7):
    """HTML các hình đồ GHS + từ cảnh báo của vật tư hóa chất; rỗng nếu không phải hóa chất."""
    if not item or not frappe.db.get_value("SC Item", item, "sc_is_chemical"):
        return ""
    from markupsafe import Markup, escape

    from supplycore.utils.chemical import label_pictograms
    pics = [p for p in label_pictograms(item) if p.get("pictogram")]
    word = frappe.db.get_value("SC Item", item, "sc_signal_word")
    parts = []
    seen = set()
    for p in pics:
        if p["pictogram"] in seen:
            continue
        seen.add(p["pictogram"])
        sym = _GHS_SYMBOL.get(p["pictogram"], "!")
        parts.append(
            f'<svg viewBox="0 0 100 100" style="width:{size_mm}mm;height:{size_mm}mm" aria-label="{escape(p["pictogram"])} {escape(p["class"])}">'
            '<polygon points="50,3 97,50 50,97 3,50" fill="#fff" stroke="#d00" stroke-width="7"/>'
            f'<text x="50" y="60" font-size="34" text-anchor="middle">{escape(sym)}</text>'
            f'<text x="50" y="84" font-size="13" text-anchor="middle" font-family="Arial">{escape(p["pictogram"])}</text></svg>')
    if not parts and not word:
        return ""
    w = f'<b style="font-size:8pt;margin-left:1mm">{escape(word.upper())}</b>' if word and word != "Không" else ""
    return Markup(f'<div class="ghs" style="display:flex;align-items:center;gap:0.5mm">{"".join(parts)}{w}</div>')


def sc_period_label(d):
    """UX-V14-06: kỳ của phiếu lĩnh — tháng/năm và quý."""
    d = getdate(d) if d else getdate()
    return f"Tháng {d.month:02d}/{d.year} (Quý {(d.month - 1) // 3 + 1})"


def sc_forecast_left(department, item, on=None):
    """UX-V14-06 (PF-04): dự trù còn lại của khoa cho vật tư trong năm = SL duyệt ở các phiếu dự trù đã duyệt
    (năm + bổ sung) − SL đã duyệt lĩnh trong năm. None khi khoa chưa có dự trù cho vật tư."""
    if not (department and item):
        return None
    d = getdate(on) if on else getdate()
    planned = frappe.db.sql("""SELECT SUM(COALESCE(i.approved_qty, i.requested_qty)) FROM `tabSC Department Forecast Item` i
        JOIN `tabSC Department Forecast` f ON f.name = i.parent
        WHERE f.department = %s AND f.fiscal_year = %s AND f.docstatus = 1 AND i.item = %s""", (department, d.year, item))[0][0]
    if planned is None:
        return None
    used = frappe.db.sql("""SELECT SUM(COALESCE(i.approved_qty, i.requested_qty)) FROM `tabSC DR Item` i
        JOIN `tabSC Dispensing Request` r ON r.name = i.parent
        WHERE r.department = %s AND YEAR(r.request_date) = %s AND r.docstatus = 1 AND i.item = %s""", (department, d.year, item))[0][0]
    return flt(planned) - flt(used)


_ENTRY_TYPE = {"Material Issue": "Xuất kho", "Material Receipt": "Nhập kho", "Material Transfer": "Chuyển kho"}


def sc_entry_type(v):
    """UX-V14-06 (PF-02): loại phiếu kho bằng tiếng Việt."""
    return _ENTRY_TYPE.get(v or "", v or "")


def sc_open_invoices(supplier, upto):
    from supplycore.utils.supplier_recon import open_invoices
    return open_invoices(supplier, upto)


def sc_forecast_matrix(doc):
    """UX-V16-03 (PF-22): ma trận vật tư × khoa từ các phiếu dự trù trong bảng tổng hợp.
    Trả {"depts": [(forecast, tên khoa)], "qty": {item: {forecast: SL duyệt (hoặc dự trù nếu chưa duyệt)}}}."""
    depts, qty = [], {}
    for f in (doc.get("forecasts") or []):
        if not f.forecast:
            continue
        depts.append((f.forecast, frappe.db.get_value("SC Department", f.department, "department_name") or f.department))
        for r in frappe.get_all("SC Department Forecast Item", filters={"parent": f.forecast, "parenttype": "SC Department Forecast"},
                                fields=["item", "requested_qty", "approved_qty"]):
            q = r.approved_qty if r.approved_qty not in (None, 0) else r.requested_qty
            qty.setdefault(r.item, {})[f.forecast] = qty.get(r.item, {}).get(f.forecast, 0) + (q or 0)
    used = {f for per in qty.values() for f, q in per.items() if q}
    return {"depts": [d for d in depts if d[0] in used], "qty": qty}  # chỉ in khoa có dự trù


def sc_pr_inspection(doc):
    """UX-V33-04: kết quả biên bản kiểm nhập đã ký cho từng dòng phiếu nhập → {receipt_item: (đạt, không đạt)}; {} nếu chưa ký."""
    rec = doc.get("inspection_record")
    if not rec or frappe.db.get_value("SC Receiving Inspection Record", rec, "docstatus") != 1:
        return {}
    out = {}
    for r in frappe.get_all("SC Inspection Record Item", filters={"parent": rec, "purchase_receipt": doc.name},
                            fields=["receipt_item", "qty_accepted", "qty_rejected"]):
        a, j = out.get(r.receipt_item, (0, 0))
        out[r.receipt_item] = (a + flt(r.qty_accepted), j + flt(r.qty_rejected))
    return out


def sc_pi_links(doc):
    """UX-R9-G4-09: hóa đơn mua gộp nhiều PO / phiếu nhập (HĐĐT nhiều PO) → đủ danh sách {"pos": [...], "prs": [...]}
    theo đầu phiếu và theo từng dòng (po_item_ref / pr_item_ref), thứ tự: đầu phiếu trước rồi theo dòng."""
    if isinstance(doc, str):
        doc = frappe.get_doc("SC Purchase Invoice", doc)
    pos, prs = [], []

    def _add(lst, v):
        if v and v not in lst:
            lst.append(v)
    _add(pos, doc.get("purchase_order"))
    _add(prs, doc.get("purchase_receipt") or doc.get("return_against_pr"))
    items = doc.get("items") or []
    po_refs = [r.get("po_item_ref") for r in items if r.get("po_item_ref")]
    pr_refs = [r.get("pr_item_ref") for r in items if r.get("pr_item_ref")]
    po_par = dict(frappe.get_all("SC Purchase Order Item", filters={"name": ["in", po_refs]}, fields=["name", "parent"],
                                 as_list=True)) if po_refs else {}
    pr_par = {r.name: r for r in frappe.get_all("SC Purchase Receipt Item", filters={"name": ["in", pr_refs]},
                                               fields=["name", "parent"])} if pr_refs else {}
    pr_po = dict(frappe.get_all("SC Purchase Receipt", filters={"name": ["in", list({r.parent for r in pr_par.values()})]},
                                fields=["name", "purchase_order"], as_list=True)) if pr_par else {}
    for r in items:
        _add(pos, po_par.get(r.get("po_item_ref")))
        pr = pr_par.get(r.get("pr_item_ref"))
        if pr:
            _add(prs, pr.parent)
            _add(pos, pr_po.get(pr.parent))
    return frappe._dict(pos=pos, prs=prs, **pi_vat_summary(doc))  # UX-R12-G3-06: + nhãn / chi tiết thuế GTGT


def pi_vat_summary(doc):
    """UX-R12-G3-02/06: nhãn dòng "Thuế GTGT" của hóa đơn mua — VAT theo từng dòng (sc_vat_by_line) thì liệt kê theo
    thuế suất. → {"vat_label": str, "vat_lines": [{"rate": "5%"|"KCT", "base": số, "vat": số}], "vat_by_line": bool}."""
    by_line = bool(doc.get("sc_vat_by_line"))
    if not by_line:
        cat = doc.get("vat_category")
        lab = f"Thuế GTGT ({cat})" if cat in ("KCT", "KKKNT") else f"Thuế GTGT {fmt_qty(doc.get('vat_rate') or 0)}%"
        return {"vat_label": lab, "vat_lines": [], "vat_by_line": False}
    groups = {}
    for r in doc.get("items") or []:
        cat = r.get("vat_category")
        key = cat if cat in ("KCT", "KKKNT") else f"{fmt_qty(r.get('vat_rate') or 0)}%"
        g = groups.setdefault(key, {"rate": key, "base": 0.0, "vat": 0.0,
                                    "_o": 1000 if cat in ("KCT", "KKKNT") else flt(r.get("vat_rate"))})
        g["base"] += flt(r.get("amount"))
        g["vat"] += 0 if cat in ("KCT", "KKKNT") else flt(r.get("vat_amount"))
    lines = sorted(groups.values(), key=lambda g: g["_o"])
    for g in lines:
        g.pop("_o")
    if len(lines) == 1:
        lab = f"Thuế GTGT ({lines[0]['rate']})" if lines[0]["rate"] in ("KCT", "KKKNT") else f"Thuế GTGT {lines[0]['rate']}"
    else:
        lab = "Thuế GTGT: theo từng dòng (nhiều thuế suất: " + ", ".join(g["rate"] for g in lines) + ")"
    return {"vat_label": lab, "vat_lines": lines, "vat_by_line": True}
