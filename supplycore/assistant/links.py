"""Đường link trợ lý gắn vào câu trả lời (UX-R6-AL): chứng từ, màn hình, tài liệu hướng dẫn, tệp trợ lý tạo.

Mọi link là URL tương đối mở được trong giao diện SupplyCore (/supplycore/...), riêng tệp riêng tư là /private/files/...
"""

import os
import re
from urllib.parse import quote, urlencode

import frappe

from supplycore.assistant import kb

SPA = "/supplycore"


def _q(s):
    return quote(str(s or ""), safe="")


def is_app_doctype(doctype):
    if doctype in kb.ui_map().get("doctypes", {}):
        return True
    module = frappe.db.get_value("DocType", doctype, "module") if doctype else None
    return bool(module) and frappe.db.get_value("Module Def", module, "app_name") == "supplycore"


def doc_link(doctype, name):
    """Chi tiết một chứng từ / bản ghi. SupplyCore → trang SPA /supplycore/doc/<loại>/<số>; loại khác → bàn làm việc /app."""
    if not doctype or not name:
        return None
    if doctype == "File":
        return frappe.db.get_value("File", name, "file_url")
    if is_app_doctype(doctype):
        return f"{SPA}/doc/{_q(doctype)}/{_q(name)}"
    return f"/app/{frappe.scrub(doctype).replace('_', '-')}/{_q(name)}"


def _route(r):
    # ui_map lưu route có khoảng trắng ("/list/SC Item") → mã hóa từng đoạn
    return SPA + "/".join(quote(p, safe="") for p in r.split("/")) if r else None


def list_link(doctype):
    e = kb.ui_map().get("doctypes", {}).get(doctype) or {}
    if e.get("list_route"):
        return _route(e["list_route"])
    return f"{SPA}/list/{_q(doctype)}" if is_app_doctype(doctype) else None


def new_link(doctype):
    e = kb.ui_map().get("doctypes", {}).get(doctype) or {}
    return _route(e["new_route"]) if e.get("new_route") else None


# UX-R10-G4-04: chuẩn hóa link Markdown trong câu trả lời — URL trong <...> (có dấu cách) → mã hóa %20;
# ngoặc vuông trong chữ link ("Găng tay [A]") → ngoặc tròn, để khung trợ lý nhận ra link
_MD_LINK = re.compile(r"\[((?:[^\[\]\n]|\[[^\[\]\n]*\])+)\]\((?:<([^<>\n]+)>|([^()\s]+))\)")


def normalize_md_links(text):
    if not text or "](" not in text:
        return text

    def fix(m):
        label = m.group(1).replace("[", "(").replace("]", ")")
        url = quote(m.group(2).strip(), safe="/?&=%#:;,+@!$*~-._") if m.group(2) else m.group(3)
        url = match_label_target(label, url)  # UX-R11-G4-05
        return f"[{label}]({url})" if url else label
    return _MD_LINK.sub(fix, text)


# ---------------------------------------------------------------------------
# UX-R11-G4-05: chữ link và đích link phải khớp — chữ là mã chứng từ (SC-TR-2026-…) mà đích là chứng từ khác (cảnh báo
# SC-ALR-…) → đổi đích sang đúng chứng từ theo tiền tố mã; không xác định được thì bỏ link (giữ chữ)
# ---------------------------------------------------------------------------
_CODE = re.compile(r"(?<![A-Za-z0-9])[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+(?![A-Za-z0-9])")
_DOC_URL = re.compile(r"^" + re.escape(SPA) + r"/doc/([^/?#]+)/([^/?#]+)")


def code_prefixes():
    """{tiền tố mã: DocType} từ cách đặt tên của các loại chứng từ SupplyCore (format:SC-PO-{YYYY}-…, naming_series BBKN-.YYYY.-…)."""
    cache = getattr(frappe.local, "sc_code_prefixes", None)
    if cache is not None:
        return cache
    out = {}
    try:
        mods = frappe.get_all("Module Def", filters={"app_name": "supplycore"}, pluck="name")
        for d in frappe.get_all("DocType", filters={"module": ["in", mods], "istable": 0}, fields=["name", "autoname"]):
            pats = []
            an = (d.autoname or "").strip()
            if an.startswith("naming_series:"):
                pats = (frappe.db.get_value("DocField", {"parent": d.name, "fieldname": "naming_series"}, "options") or "").split("\n")
            elif an and an not in ("hash", "Prompt", "autoincrement") and not an.startswith("field:"):
                pats = [an.replace("format:", "", 1)]
            for pat in pats:
                pre = re.split(r"[{.#]", pat.strip(), maxsplit=1)[0]
                if len(pre) >= 3 and pre.endswith("-") and re.fullmatch(r"[A-Z0-9-]+", pre):
                    out.setdefault(pre, d.name)
    except Exception:
        out = {}
    frappe.local.sc_code_prefixes = out
    return out


def doctype_of_code(code):
    """Mã chứng từ → DocType theo tiền tố dài nhất khớp, phần còn lại chỉ gồm số / gạch (SC-PO-2026-00001, BBKN-2026-0027)."""
    for pre in sorted(code_prefixes(), key=len, reverse=True):
        if code.startswith(pre) and re.fullmatch(r"[0-9-]+", code[len(pre):] or "x") and any(c.isdigit() for c in code[len(pre):]):
            return code_prefixes()[pre]
    return None


def match_label_target(label, url):
    """Trả URL đã sửa cho khớp chữ link, hoặc None để bỏ link. Link không phải /supplycore/doc/… giữ nguyên."""
    from urllib.parse import unquote
    m = _DOC_URL.match(url or "")
    if not m:
        return url
    dt, name = unquote(m.group(1)), unquote(m.group(2))
    codes = [c for c in _CODE.findall(label or "") if doctype_of_code(c)]
    if name in codes or (not codes and doctype_of_code(name) in (None, dt)):
        want = doctype_of_code(name)
        if want and want != dt and frappe.db.exists(want, name):  # đúng số nhưng sai loại chứng từ trong URL
            return doc_link(want, name)
        return url
    if not codes:  # chữ không phải mã chứng từ, đích có số thuộc loại khác loại trong URL
        want = doctype_of_code(name)
        return doc_link(want, name) if want and frappe.db.exists(want, name) else url
    code = codes[0]
    want = doctype_of_code(code)
    if want and frappe.db.exists(want, code):
        return doc_link(want, code)
    return None


def md(text, url):
    """Link Markdown; không có url thì trả chữ thường."""
    text = str(text or "").replace("[", "(").replace("]", ")")
    return f"[{text}]({url})" if url else text


# ---------------------------------------------------------------------------
# Tài liệu hướng dẫn trong apps/supplycore/docs
# ---------------------------------------------------------------------------
VIEW_EXT = (".md", ".txt", ".docx", ".dsl", ".html")


def _user_facing(rel):
    low = rel.lower().replace("_", "-")
    if "assetcore" in low:
        return False
    return "huongdansudung" in low.replace("-", "") or "huong-dan" in low or low.startswith(os.path.join("docs", "-manual-build", "content"))


def allowed_docs():
    """Tài liệu được mở cho người dùng: đúng các tệp kho tri thức đã gom (đã bỏ bug/, superpowers/plans, img, tệp bỏ qua),
    trừ ghi chép kiểm thử nội bộ. Khóa là đường dẫn tương đối kể từ apps/supplycore."""
    out = {}
    for path in kb._doc_files():
        rel = os.path.relpath(path, kb.APP_DIR)
        if rel == kb.TEST_DOC or not rel.startswith("docs" + os.sep) or not rel.lower().endswith(VIEW_EXT):
            continue
        if not _user_facing(rel):  # chỉ tài liệu hướng dẫn cho người dùng; báo cáo QA / bug / tiến độ nội bộ không mở
            continue
        out[rel] = path
    return out


def resolve_doc(rel):
    """Đường dẫn tài liệu an toàn hoặc None (chặn ../, đường dẫn tuyệt đối, tệp ngoài danh sách cho phép)."""
    rel = (rel or "").strip().replace("\\", "/")
    if not rel or rel.startswith("/") or ".." in rel.split("/") or "\x00" in rel:
        return None
    path = allowed_docs().get(os.path.normpath(rel))
    if not path:
        return None
    real = os.path.realpath(path)
    if not real.startswith(os.path.realpath(kb.DOCS_DIR) + os.sep):
        return None
    return real


def kb_doc_link(source, heading=None):
    """Link mở tài liệu nguồn của một kết quả search_knowledge (kèm mục nếu có)."""
    if source == kb.SYS_SOURCE:
        from supplycore.assistant.tools import resolve_screen
        dt = resolve_screen(heading or "") if heading else None
        if dt:
            return list_link(dt)
        e = find_tool_screen(heading, exact_only=True) if heading else None  # UX-R8-G4-04
        return e["link"] if e else None
    if source == kb.RULES_SOURCE or source == kb.TEST_DOC:
        return None
    if not resolve_doc(source):
        return None
    q = {"path": source}
    if heading and heading != os.path.basename(source):
        q["h"] = heading
    return f"{SPA}/help-doc?{urlencode(q, quote_via=quote)}"


# ---------------------------------------------------------------------------
# UX-R8-G4-04: màn hình công cụ (trang SPA không phải danh sách chứng từ) — ui_map.menus[].tools + trang chung của router
# ---------------------------------------------------------------------------
# Trang có trong frontend/src/router.js nhưng không nằm trong menus[].tools của ui_map, và tên gọi khác (meta.title) của trang công cụ
EXTRA_SCREENS = [
    ("Chờ tôi duyệt", "/approvals", None),
    ("Tổng quan", "/dashboard", None),
    ("Cảnh báo", "/alerts", "Báo cáo & cảnh báo"),
    ("Báo cáo kho", "/stock-reports", "Kho"),
    # UX-R9-G4-04: tên gọi theo mã báo cáo (R-01..R-07) → đúng màn hình công cụ
    ("R-01 Thẻ kho", "/stock-reports", "Kho"), ("R-02 Nhập xuất tồn", "/stock-reports", "Kho"),
    ("R-03 Sử dụng theo khoa", "/stock-reports", "Kho"), ("R-04 Tồn theo hạn dùng", "/stock-reports", "Kho"),
    ("Chi phí vật tư theo khoa", "/dept-cost", "Báo cáo & cảnh báo"),
    ("R-05 Chi phí theo khoa", "/dept-cost", "Báo cáo & cảnh báo"), ("R-06 Top 20 vật tư", "/dept-cost", "Báo cáo & cảnh báo"),
    ("R-07 So doanh thu BHYT", "/dept-cost", "Báo cáo & cảnh báo"), ("Báo cáo R-05 R-06 R-07", "/dept-cost", "Báo cáo & cảnh báo"),
    ("Phiếu xếp hàng", "/putaway", "Nhận hàng & chứng từ"),
    ("Hóa đơn điện tử đầu vào", "/einvoice", "Thanh toán & công nợ"),
    ("Hồ sơ NCC", "/supplier-docs", "Nhà cung cấp"),
    ("Đánh giá nhà cung cấp", "/supplier-scorecards", "Nhà cung cấp"),
    ("So sánh giá trúng thầu", "/award-prices", "Đấu thầu & HĐ khung"),
    ("Tiêu hao thực so với định mức", "/norm-report", "Dự trù & gọi hàng"),
    ("Tiêu hao từ HIS", "/his-consumption", "Cấp phát & tiêu hao"),
    ("Chờ kiểm nhập", "/inspection-pending", "Nhận hàng & chứng từ"),
    ("Sổ theo dõi hóa chất", "/chemical-register", "Kho"),
    ("Ánh xạ tài khoản kế toán", "/account-mapping", "Thanh toán & công nợ"),
    ("Báo cáo tài chính", "/financial-reports", "Thanh toán & công nợ"),
    ("Hủy vật tư", "/disposal", "Kho"),
    ("Cấu hình hệ thống", "/settings", None),
    ("Mẫu in", "/print-templates", "Quản trị"),  # UX-R12-G4-03: màn Mẫu in tự cấu hình
    ("Mẫu in tự cấu hình", "/print-templates", "Quản trị"), ("Cấu hình mẫu in", "/print-templates", "Quản trị"),
    ("Người dùng & Phân quyền", "/users", None),
]


def tool_link(route):
    """Route SPA ("/payment-schedule", "/financial-reports?tab=bhyt") → URL /supplycore/..."""
    if not route:
        return None
    path, _, qs = route.partition("?")
    url = SPA + "/".join(quote(p, safe="") for p in path.split("/"))
    return url + ("?" + qs if qs else "")


def tool_screens():
    """Danh sách màn hình công cụ: [{label, route, link, menu, aliases}] (một route một mục, tên khác gộp vào aliases)."""
    out, by_route = [], {}
    for m in kb.ui_map().get("menus") or []:
        for t in m.get("tools") or []:
            r = t.get("route")
            if not r or not t.get("label"):
                continue
            if r in by_route:
                by_route[r]["aliases"].append(t["label"])
                continue
            e = {"label": t["label"], "route": r, "link": tool_link(r), "menu": m.get("menu"), "aliases": []}
            by_route[r] = e
            out.append(e)
    for label, r, menu in EXTRA_SCREENS:
        if r in by_route:
            if label not in by_route[r]["aliases"] and label != by_route[r]["label"]:
                by_route[r]["aliases"].append(label)
            continue
        e = {"label": label, "route": r, "link": tool_link(r), "menu": menu, "aliases": []}
        by_route[r] = e
        out.append(e)
    return out


def _names(e):
    return [e["label"], *e["aliases"]]


def _clean(s):
    import re
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", kb.norm(s or ""))).strip()


def find_tool_screen(name, exact_only=False):
    """Tên màn hình công cụ (tiếng Việt, gần đúng) → mục tool_screens() hoặc None.
    Cũng nhận route ("/payment-schedule", "payment-schedule")."""
    raw = (name or "").strip()
    if not raw:
        return None
    tools = tool_screens()
    r = raw.replace(SPA, "", 1) if raw.startswith(SPA + "/") else raw
    r = r if r.startswith("/") else "/" + r
    for e in tools:
        if e["route"] == r or e["route"].split("?")[0] == r:
            return e
    q = _clean(raw)
    if not q:
        return None
    for e in tools:
        if any(_clean(n) == q for n in _names(e)):
            return e
    if exact_only:
        return None
    # tên màn hình nằm trong câu ("mở lịch thanh toán của tháng") → lấy tên dài nhất; hoặc câu là một phần tên
    inside = [(len(_clean(n)), i) for i, e in enumerate(tools) for n in _names(e) if len(_clean(n)) >= 4 and f" {_clean(n)} " in f" {q} "]
    if inside:
        return tools[max(inside)[1]]
    wider = [(len(_clean(n)), i) for i, e in enumerate(tools) for n in _names(e) if len(q) >= 4 and q in _clean(n)]
    return tools[min(wider)[1]] if wider else None


def screen_link(name):
    """Link Markdown tới màn hình công cụ theo tên; không có thì None."""
    e = find_tool_screen(name)
    return md(e["label"], e["link"]) if e else None


def tools_overview():
    """Dòng tóm tắt đưa vào lời nhắc hệ thống: tên màn hình công cụ → URL (ổn định để cache)."""
    return "Màn hình công cụ (trang chức năng, không phải danh sách chứng từ) và link: " + "; ".join(
        f"{e['label']}" + (f" / {' / '.join(e['aliases'])}" if e["aliases"] else "") + f" = {e['link']}" for e in tool_screens())
