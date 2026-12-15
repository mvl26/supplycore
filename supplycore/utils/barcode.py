"""Tiện ích barcode — phân tích GS1-128 / GS1 DataMatrix (F22).

Hỗ trợ: dạng có ngoặc "(01)…(17)…(10)…", dạng thô có FNC1/GS (ASCII 29), tiền tố nhận dạng ký hiệu (]C1, ]d2, ]Q3, ]e0),
và các máy quét thay GS bằng "<GS>", "^", "|" hoặc "~". Không phụ thuộc thiết bị (F22-BR01).
"""

import calendar
import re
from datetime import date

GS = "\x1d"
# AI → (độ dài cố định hoặc None nếu thay đổi, độ dài tối đa, tên)
AI = {
    "00": (18, 18, "sscc"), "01": (14, 14, "gtin"), "02": (14, 14, "content_gtin"),
    "10": (None, 20, "batch"), "11": (6, 6, "mfg"), "12": (6, 6, "due"), "13": (6, 6, "pack_date"),
    "15": (6, 6, "best_before"), "16": (6, 6, "sell_by"), "17": (6, 6, "expiry"), "20": (2, 2, "variant"),
    "21": (None, 20, "serial"), "22": (None, 20, "cpv"), "235": (None, 28, "tpx"), "240": (None, 30, "additional_id"),
    "241": (None, 30, "customer_part"), "242": (None, 6, "mto_variant"), "243": (None, 20, "pcn"),
    "250": (None, 30, "secondary_serial"), "251": (None, 30, "ref_source"), "253": (None, 30, "gdti"),
    "254": (None, 20, "gln_ext"), "30": (None, 8, "count"), "37": (None, 8, "count_units"),
    "400": (None, 30, "order_no"), "410": (13, 13, "ship_to"), "414": (13, 13, "gln"), "422": (3, 3, "origin"),
    "7003": (10, 10, "expiry_time"), "710": (None, 20, "nhrn_de"), "711": (None, 20, "nhrn_fr"),
    "712": (None, 20, "nhrn_es"), "713": (None, 20, "nhrn_br"), "714": (None, 20, "nhrn_pt"),
    "8004": (None, 30, "giai"), "8006": (18, 18, "itip"), "8020": (None, 25, "ref_no"),
    "90": (None, 30, "internal_90"), "91": (None, 90, "internal_91"), "92": (None, 90, "internal_92"),
    "93": (None, 90, "internal_93"), "94": (None, 90, "internal_94"), "95": (None, 90, "internal_95"),
    "96": (None, 90, "internal_96"), "97": (None, 90, "internal_97"), "98": (None, 90, "internal_98"),
    "99": (None, 90, "internal_99"),
}
# AI 310n–369n (đo lường, 6 số, n = số chữ số thập phân)
for _p in range(310, 370):
    for _d in range(10):
        AI.setdefault(f"{_p}{_d}", (6, 6, f"measure_{_p}"))
DATE_AIS = {"11", "12", "13", "15", "16", "17"}
_SYMBOLOGY = re.compile(r"^\][A-Za-z][0-9A-Za-z]")
_GS_ALIASES = ("<GS>", "<gs>", "{GS}", "\\x1d", "^", "|", "~", "\x1e", "\x04")


def gs1_date(yymmdd):
    """YYMMDD → date; DD = 00 là ngày cuối tháng (F22-AC02). Thế kỷ: 2000 + YY (GS1 Gen Spec 7.12 đủ cho hạn dùng)."""
    if not yymmdd or not re.fullmatch(r"\d{6}", yymmdd):
        return None
    yy, mm, dd = int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:])
    year = 2000 + yy if yy < 70 else 1900 + yy
    if not 1 <= mm <= 12:
        return None
    if dd == 0:
        dd = calendar.monthrange(year, mm)[1]
    try:
        return date(year, mm, dd)
    except ValueError:
        return None


def gtin_check_digit_ok(gtin):
    if not gtin or not gtin.isdigit():
        return False
    body, check = gtin[:-1], int(gtin[-1])
    total = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(body)))
    return (10 - total % 10) % 10 == check


def gtin_variants(gtin):
    """GTIN-14 "0893…" ↔ GTIN-13 "893…" ↔ GTIN-12 — để tra bảng mã đã lưu dạng nào cũng thấy."""
    g = (gtin or "").strip()
    if not g.isdigit():
        return [g] if g else []
    g14 = g.zfill(14)
    out = [g14, g14.lstrip("0") or "0"]
    for n in (13, 12, 8):
        if g14[: 14 - n].strip("0") == "":
            out.append(g14[14 - n:])
    return list(dict.fromkeys(out))


def _normalise(code):
    s = (code or "").strip().replace("\r", "").replace("\n", "")
    s = _SYMBOLOGY.sub("", s)
    for a in _GS_ALIASES:
        s = s.replace(a, GS)
    return s


def looks_gs1(code):
    s = _normalise(code)
    if s.startswith("("):
        return bool(re.match(r"^\(\d{2,4}\)", s))
    return bool(re.match(r"^(01|02|00)\d{14}", s)) and (len(s) > 16 or GS in s) or (GS in s and s[:2].isdigit())


def parse_gs1(code: str) -> dict:
    """Parse GS1-128/DataMatrix → {gtin, batch, expiry, mfg, serial, ais, warnings}. Mã không phải GS1 → {}."""
    raw = code or ""
    s = _normalise(raw)
    if not looks_gs1(raw):
        return {}
    ais, warnings = {}, []
    if s.startswith("("):
        for ai, val in re.findall(r"\((\d{2,4})\)([^(]*)", s):
            ais[ai] = val.replace(GS, "").strip()
    else:
        i = 0
        while i < len(s):
            if s[i] == GS:
                i += 1
                continue
            ai = next((s[i:i + n] for n in (2, 3, 4) if s[i:i + n] in AI), None)
            if not ai:
                warnings.append(f"AI không nhận dạng được tại vị trí {i}: {s[i:i + 4]}")
                break
            fixed, maxlen, _ = AI[ai]
            i += len(ai)
            if fixed:
                val = s[i:i + fixed]
                i += fixed
                if len(val) < fixed:
                    warnings.append(f"AI ({ai}) thiếu ký tự")
            else:
                j = s.find(GS, i)
                j = len(s) if j == -1 else j
                val = s[i:j]
                if len(val) > maxlen:
                    warnings.append(f"AI ({ai}) dài hơn {maxlen} ký tự")
                i = j
            ais[ai] = val
    out = {"ais": ais, "warnings": warnings, "gtin": ais.get("01") or ais.get("02"), "batch": ais.get("10"),
           "serial": ais.get("21"), "expiry": None, "mfg": None}
    for ai in DATE_AIS & set(ais):
        d = gs1_date(ais[ai])
        if d is None:
            warnings.append(f"AI ({ai}) ngày không hợp lệ: {ais[ai]}")
        elif ai == "17":
            out["expiry"] = d
        elif ai == "11":
            out["mfg"] = d
    if not out["expiry"] and ais.get("7003"):
        out["expiry"] = gs1_date(ais["7003"][:6])
    if out["gtin"] and not gtin_check_digit_ok(out["gtin"]):
        warnings.append(f"GTIN {out['gtin']} sai số kiểm tra")
    return out
