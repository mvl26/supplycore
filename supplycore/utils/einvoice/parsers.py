"""F33-BR03: bộ đọc hóa đơn điện tử theo phiên bản định dạng — thêm lớp mới khi cơ quan thuế đổi chuẩn,
đăng ký vào PARSERS (lớp đầu tiên nhận diện được sẽ dùng)."""

from decimal import Decimal, InvalidOperation

from lxml import etree


def _ln(el):
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def child(el, *path):
    for name in path:
        if el is None:
            return None
        el = next((c for c in el if _ln(c) == name), None)
    return el


def text(el, *path):
    c = child(el, *path) if path else el
    return (c.text or "").strip() if c is not None and c.text else ""


def num(v):
    v = (v or "").strip().replace(" ", "")
    if not v:
        return 0.0
    if v.count(",") and not v.count("."):
        v = v.replace(",", ".")
    try:
        return float(Decimal(v))
    except InvalidOperation:
        return 0.0


def vat(v):
    v = (v or "").strip().upper()
    if not v or v in ("KCT", "KKKNT", "KHAC", "KHÁC"):
        return 0.0
    return num(v.rstrip("%"))


def vat_category(v):
    """UX-V31-C1: KCT (không chịu thuế) / KKKNT (không kê khai, tính nộp thuế) — thuế = 0 nhưng phải giữ nhãn."""
    v = (v or "").strip().upper()
    return v if v in ("KCT", "KKKNT") else ""


def find_first(root, name):
    if _ln(root) == name:
        return root
    for el in root.iter():
        if _ln(el) == name:
            return el
    return None


class TCTv2:
    """Định dạng XML hóa đơn điện tử của Tổng cục Thuế (HDon/DLHDon/TTChung …, có MCCQT, DSCKS)."""
    version = "TCT-HDon/2"

    @staticmethod
    def detect(root):
        h = find_first(root, "HDon")
        return h is not None and child(h, "DLHDon", "TTChung") is not None

    @staticmethod
    def parse(root):
        h = find_first(root, "HDon")
        dl = child(h, "DLHDon")
        tt = child(dl, "TTChung")
        nd = child(dl, "NDHDon")
        lq = child(tt, "TTHDLQuan")
        kind = {"1": "Thay thế", "2": "Điều chỉnh"}.get(text(lq, "TCHDon"), "Gốc") if lq is not None else "Gốc"
        lines = []
        for i, hh in enumerate([c for c in (child(nd, "DSHHDVu") or []) if _ln(c) == "HHDVu"], 1):
            lines.append({"line_no": int(num(text(hh, "STT"))) or i, "nature": text(hh, "TChat") or "1",
                          "seller_item_code": text(hh, "MHHDVu"), "item_name": text(hh, "THHDVu"), "uom": text(hh, "DVTinh"),
                          "qty": num(text(hh, "SLuong")), "rate": num(text(hh, "DGia")), "amount": num(text(hh, "ThTien")),
                          "vat_pct": vat(text(hh, "TSuat")), "vat_category": vat_category(text(hh, "TSuat"))})
        pay = child(nd, "TToan")
        return {
            "parser_version": TCTv2.version,
            "invoice_template": text(tt, "KHMSHDon"), "invoice_series": text(tt, "KHHDon"), "invoice_no": text(tt, "SHDon"),
            "invoice_date": text(tt, "NLap")[:10], "currency": text(tt, "DVTTe") or "VND",
            "invoice_kind": kind,
            "original_ref": (f"{text(lq, 'KHMSHDCLQuan')}{text(lq, 'KHHDCLQuan')}/{text(lq, 'SHDCLQuan')}" if kind != "Gốc" else ""),
            "seller_name": text(nd, "NBan", "Ten"), "seller_tax_id": text(nd, "NBan", "MST"),
            "buyer_tax_id": text(nd, "NMua", "MST"),
            "tax_authority_code": text(h, "MCCQT"),
            "total_before_tax": num(text(pay, "TgTCThue")), "vat_amount": num(text(pay, "TgTThue")),
            "total": num(text(pay, "TgTTTBSo")),
            "lines": lines,
        }


PARSERS = [TCTv2]


def parse_xml(content: bytes):
    parser = etree.XMLParser(resolve_entities=False, no_network=True, remove_blank_text=False, huge_tree=False)
    root = etree.fromstring(content, parser)
    for p in PARSERS:
        if p.detect(root):
            return p.parse(root), root
    raise ValueError("Định dạng XML hóa đơn chưa được hỗ trợ")
