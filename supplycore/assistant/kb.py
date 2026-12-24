"""Kho tri thức của trợ lý AI SupplyCore.

Nguồn (tự gom khi dựng chỉ mục):
  1. Nội dung HDSD docs/_manual_build/content/*.dsl (UX-R13-G4-03: không nạp tài liệu dev / QA lịch sử trong docs/)
  2. Thư mục docs/kb/ — tài liệu BA / tài liệu kiểm thử anh bỏ thêm vào (md, txt, docx)
  3. Mô tả hệ thống sinh tự động từ phiên bản đang chạy: chứng từ, trường, trạng thái, nút thao tác, quyền theo vai

Chỉ mục lưu ở sites/<site>/private/assistant_kb.json; tìm kiếm theo từ khóa (không dấu) kiểu BM25, không cần thư viện ngoài.
"""

import json
import math
import os
import re
import unicodedata
import zipfile
from collections import Counter

import frappe

CHUNK_CHARS = 1800
APP_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # apps/supplycore
DOCS_DIR = os.path.join(APP_DIR, "docs")
KB_DIR = os.path.join(DOCS_DIR, "kb")
SKIP_FILES = {"SupplyCore_Master_Data_Import.xlsx", "AssetCore_HuongDanSuDung_v2.0.docx"}  # AssetCore là sản phẩm khác


def _index_path():
    return frappe.get_site_path("private", "assistant_kb.json")


def norm(text):
    """Bỏ dấu tiếng Việt, chữ thường — để tìm 'phieu nhap' khớp 'Phiếu nhập'."""
    t = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return t.lower()


def tokens(text):
    return [w for w in re.findall(r"[a-z0-9_\-]+", norm(text)) if len(w) > 1]


# ---------------------------------------------------------------------------
# Đọc tài liệu
# ---------------------------------------------------------------------------
def _docx_text(path):
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
    except Exception:
        return ""
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab/>", "\t", xml)
    text = re.sub(r"<[^>]+>", "", xml)
    import html
    return html.unescape(text)


def _read(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        return _docx_text(path)
    if ext == ".dsl":  # UX-R7-G4-03: DSL hướng dẫn sử dụng → Markdown (tiêu đề thật làm mục, bỏ từ khóa và ghi chú # của người soạn)
        try:
            from supplycore.assistant.dsl import to_markdown
            return to_markdown(open(path, encoding="utf-8", errors="ignore").read())
        except Exception:
            return ""
    if ext in (".md", ".txt", ".csv"):
        try:
            return open(path, encoding="utf-8", errors="ignore").read()
        except Exception:
            return ""
    if ext == ".html":
        try:
            raw = open(path, encoding="utf-8", errors="ignore").read()
        except Exception:
            return ""
        raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", raw)
        import html
        return html.unescape(re.sub(r"<[^>]+>", " ", raw))
    return ""


def _chunks(text, source, title=None):
    """Cắt theo đoạn / tiêu đề, mỗi khúc ≤ CHUNK_CHARS, giữ tiêu đề gần nhất làm ngữ cảnh."""
    out, buf, head = [], "", title or ""
    for para in re.split(r"\n\s*\n", text):
        p = para.strip()
        if not p:
            continue
        m = re.match(r"^(#{1,4})\s+(.+)", p)
        if m:
            if buf:
                out.append({"source": source, "heading": head, "text": buf.strip()})
                buf = ""
            head = m.group(2).strip()[:160]
        if len(buf) + len(p) > CHUNK_CHARS and buf:
            out.append({"source": source, "heading": head, "text": buf.strip()})
            buf = ""
        buf += p + "\n\n"
        while len(buf) > CHUNK_CHARS * 1.5:
            out.append({"source": source, "heading": head, "text": buf[:CHUNK_CHARS]})
            buf = buf[CHUNK_CHARS:]
    if buf.strip():
        out.append({"source": source, "heading": head, "text": buf.strip()})
    return out


# UX-R13-G4-03: chỉ nạp tài liệu cho người dùng — docs/kb/ và nội dung HDSD (docs/_manual_build/content/*.dsl).
# Tài liệu dev / QA / báo cáo kiểm thử lịch sử ở docs/ (E2E_*, *_QA_Report_*, PHAN_TICH_*, specs…) dùng tên gọi cũ
# ("Yêu cầu mua") → không nạp. Bản .docx HDSD là bản dựng từ .dsl (có thể cũ) → dùng .dsl làm nguồn.
DOC_SOURCE_DIRS = (KB_DIR, os.path.join(DOCS_DIR, "_manual_build", "content"))


def _doc_files():
    files = []
    for base in DOC_SOURCE_DIRS:
        files.extend(_walk_docs(base))
    return files


def _walk_docs(base):
    files = []
    for root, _dirs, names in os.walk(base):
        if "/img" in root or "/superpowers/plans" in root or "/bug" in root:
            continue
        for n in sorted(names):
            if n in SKIP_FILES:
                continue
            if os.path.splitext(n)[1].lower() in (".md", ".docx", ".dsl", ".txt", ".html"):
                files.append(os.path.join(root, n))
    return files


# ---------------------------------------------------------------------------
# Mô tả hệ thống sinh tự động
# ---------------------------------------------------------------------------
def _app_doctypes():
    mods = frappe.get_all("Module Def", filters={"app_name": "supplycore"}, pluck="name")
    return frappe.get_all("DocType", filters={"module": ["in", mods], "istable": 0}, fields=["name", "module", "is_submittable"],
                          order_by="name")


def _action_labels():
    """Nhãn nút thao tác theo chứng từ, đọc từ frontend/src/actions.js."""
    path = os.path.join(APP_DIR, "frontend", "src", "actions.js")
    try:
        src = open(path, encoding="utf-8").read()
    except Exception:
        return {}
    out, cur = {}, None
    for line in src.splitlines():
        m = re.match(r"\s*'((?:SC |Framework Contract|FC |Bin Location)[^']*)':\s*\[", line)
        if m:
            cur = m.group(1)
            out.setdefault(cur, [])
            continue
        if cur:
            for lab in re.findall(r"label:\s*'([^']+)'", line):
                if lab not in out[cur] and not lab.startswith(("Số ", "Lý do", "Ghi chú")) and len(out[cur]) < 25:
                    out[cur].append(lab)
    return out


UI_MAP_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui_map.json")
SYS_SOURCE = "Mô tả màn hình (tự sinh từ giao diện)"
TEST_DOC = "docs/kb/KIEM_THU_UX_VA_PHAN_HOI_DEV.md"


def ui_map():
    """Nhãn giao diện thật (xuất từ frontend lúc build: scripts/export_ui_map.mjs)."""
    data = frappe.cache().get_value("sc_assistant_ui_map")
    if data:
        return data
    try:
        with open(UI_MAP_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {"doctypes": {}, "menus": [], "roles": {}, "status_labels": {}}
    frappe.cache().set_value("sc_assistant_ui_map", data, expires_in_sec=3600)
    return data


def role_label(r):
    return ui_map().get("roles", {}).get(r, r)


def menu_of(dt_label):
    for m in ui_map().get("menus", []):
        if dt_label in (m.get("items") or []):
            return m["menu"]
    return None


def screen_text(dt):
    """Mô tả một màn hình bằng đúng nhãn tiếng Việt người dùng thấy."""
    e = ui_map().get("doctypes", {}).get(dt)
    if not e:
        return None
    lines = [f"Màn hình \"{e['label']}\"" + (f" (menu {menu_of(e['label'])})" if menu_of(e["label"]) else "")
             + f". Danh sách: {e['list_route']} — tạo mới bằng nút \"Tạo mới\" trên danh sách."]
    if e.get("list_columns"):
        lines.append("Cột trên danh sách: " + ", ".join(e["list_columns"]))
    for sec in e.get("sections") or []:
        fs = []
        for f in sec.get("fields") or []:
            t = f["label"]
            if f.get("options"):
                t += " [" + " / ".join(map(str, f["options"]))[:200] + "]"
            if f.get("required") is True:
                t += " (bắt buộc)"
            elif f.get("required"):
                t += " (bắt buộc tùy loại)"
            if f.get("readonly"):
                t += " (tự điền)"
            if f.get("hint"):
                t += f" — {f['hint']}"
            fs.append(t)
        if fs:
            lines.append(f"Phần \"{sec.get('title') or ''}\": " + "; ".join(fs))
    for t in e.get("tables") or []:
        lines.append(f"Bảng \"{t['label']}\": cột " + ", ".join(t.get("columns") or []))
    if not e.get("tables") and frappe.db.exists("DocType", dt):  # UX-V65-06: form tự sinh — lấy bảng dòng từ cấu trúc chứng từ
        for tf in frappe.get_meta(dt).get_table_fields():
            if tf.hidden or tf.fieldname in ("approval_log",):
                continue
            cols = [f.label for f in frappe.get_meta(tf.options).fields
                    if f.label and not f.hidden and f.fieldtype not in ("Section Break", "Column Break")][:10]
            tlabel = tf.label if tf.label and not re.match(r"^[A-Za-z ]+$", tf.label) else "Chi tiết"
            lines.append(f"Bảng \"{tlabel}\" (nút \"+ Thêm dòng\", có thể \"Nhập từ Excel\"): cột " + ", ".join(cols))
    if e.get("buttons"):
        lines.append("Nút thao tác riêng: " + "; ".join(
            b["label"] + (f" (chỉ {', '.join(b['roles'])})" if b.get("roles") else "") for b in e["buttons"]))
    meta = frappe.get_meta(dt) if frappe.db.exists("DocType", dt) else None
    if meta and meta.is_submittable:
        lines.append(f"Nút chung: Lưu; {e.get('submit_button') or 'Ghi sổ'} (chứng từ ghi sổ); Hủy; Xóa nháp. "
                     "Nếu chứng từ có quy trình duyệt thì có khung \"Phê duyệt\" với nút Trình duyệt / Rút lại để sửa / Duyệt / Từ chối.")
    if meta:
        roles = {}
        for p in meta.permissions:
            if p.permlevel:
                continue
            rights = [k for k, v in (("xem", p.read), ("lập", p.create), ("sửa", p.write), ("ghi sổ", p.submit),
                                     ("hủy", p.cancel), ("xóa", p.delete)) if v]
            if rights:  # UX-V65-02: một vai có thể có nhiều dòng quyền — gộp, không ghi đè
                lab = role_label(p.role)
                cur = roles.setdefault(lab, [])
                txt = ", ".join(rights) + (" (với chứng từ của mình)" if p.if_owner else "")
                if txt not in cur:
                    cur.append(txt)
        if roles:
            lines.append("Quyền theo vai: " + "; ".join(f"{r}: {' + '.join(v)}" for r, v in sorted(roles.items())))
    return "\n".join(lines)


def system_description():
    chunks = []
    for dt in sorted(ui_map().get("doctypes", {})):
        t = screen_text(dt)
        if t:
            chunks.append({"source": SYS_SOURCE, "heading": ui_map()["doctypes"][dt]["label"], "text": t})
    menus = ui_map().get("menus") or []
    if menus:
        chunks.append({"source": SYS_SOURCE, "heading": "Menu chính", "text": "\n".join(
            f"Menu {m['menu']}: {', '.join(m.get('items') or [])}" + (f"; công cụ: {', '.join(x['label'] for x in m.get('tools') or [])}" if m.get('tools') else "")
            for m in menus)})
    return chunks


RULES_SOURCE = "Quy tắc chặn của hệ thống (tự sinh từ mã)"
_THROW_RE = re.compile(r"frappe\.throw\(\s*_\(\s*((?:(?:\"(?:[^\"\\\\]|\\\\.)*\"|'(?:[^'\\\\]|\\\\.)*')\s*)+)\)", re.S)
_CODE_RE = re.compile(r"^SC-E[\w-]*(\s+[A-Z_]+)?:\s*")


def _throw_messages(src):
    """UX-V67-05: đọc frappe.throw(_("…")) bằng cú pháp Python (kể cả chuỗi có ngoặc kép thoát, chuỗi nối)."""
    import ast as _ast
    out = []
    try:
        tree = _ast.parse(src)
    except Exception:
        return out
    for node in _ast.walk(tree):
        if not (isinstance(node, _ast.Call) and isinstance(node.func, _ast.Attribute) and node.func.attr == "throw"
                and isinstance(node.func.value, _ast.Name) and node.func.value.id == "frappe" and node.args):
            continue
        a = node.args[0]
        if isinstance(a, _ast.Call) and isinstance(a.func, _ast.Attribute) and a.func.attr == "format":
            a = a.func.value
        if isinstance(a, _ast.Call) and isinstance(a.func, _ast.Name) and a.func.id == "_" and a.args:
            a = a.args[0]
        if isinstance(a, _ast.Constant) and isinstance(a.value, str):
            out.append(a.value)
    return out


def _link_block_rules(labels):
    """UX-V67-05: chặn hủy chuẩn của Frappe — chứng từ ghi sổ khác còn trỏ tới thì không hủy được."""
    chunks = []
    sub = {d.name for d in frappe.get_all("DocType", filters={"is_submittable": 1, "module": ["in", frappe.get_all(
        "Module Def", filters={"app_name": "supplycore"}, pluck="name")]}, fields=["name"])}
    for dt in sorted(sub):
        refs = set()
        for src in sub:
            if src == dt:
                continue
            m = frappe.get_meta(src)
            if any(f.fieldtype == "Link" and f.options == dt for f in m.fields):
                refs.add(src)
            for tf in m.get_table_fields():
                if any(f.fieldtype == "Link" and f.options == dt for f in frappe.get_meta(tf.options).fields):
                    refs.add(src)
        if refs:
            lab = labels.get(dt, {}).get("label") or dt
            names = ", ".join(sorted(labels.get(r, {}).get("label") or r for r in refs))
            chunks.append({"source": RULES_SOURCE, "heading": lab, "text":
                f"Hủy {lab} bị chặn nếu còn chứng từ đã ghi sổ trỏ tới nó: {names}. Phải hủy các chứng từ đó trước "
                f"(theo thứ tự ngược với lúc lập). Ví dụ: hủy phiếu nhập khi hóa đơn mua đã ghi sổ → hủy hóa đơn trước."})
    return chunks


def business_rules():
    """UX-V66-04: mọi câu hệ thống chặn (frappe.throw) gom theo chứng từ / tiện ích — luôn khớp mã đang chạy."""
    base = os.path.join(APP_DIR, "supplycore")
    labels = ui_map().get("doctypes", {})
    by_dt = {}
    for root, _d, files in os.walk(base):
        if "/tests" in root or "/patches" in root or "/setup" in root:
            continue
        for fn in files:
            if not fn.endswith(".py"):
                continue
            try:
                src = open(os.path.join(root, fn), encoding="utf-8").read()
            except Exception:
                continue
            msgs = []
            for txt in _throw_messages(src):
                txt = re.sub(r"\s*\(Mã:\s*SC-E[\w-]*\)", "", txt)  # UX-R11-G1-04: mã để cuối "(Mã: …)"
                txt = re.sub(r"\(?\bSC-E[\w-]*(\s+[A-Z][A-Z_]+)?\)?:?\s*", "", txt)  # bỏ mã lỗi kỹ thuật ở mọi vị trí
                txt = re.sub(r"\{\d*\}", "…", txt).strip()
                if len(txt) > 12 and txt not in msgs:
                    msgs.append(txt)
            if not msgs:
                continue
            key = os.path.splitext(fn)[0]
            dt = next((d for d in labels if frappe.scrub(d) == key), None)
            title = labels[dt]["label"] if dt else ("Tiện ích " + key.replace("_", " "))
            by_dt.setdefault(title, []).extend(msgs)
    chunks = []
    for title, msgs in sorted(by_dt.items()):
        for i in range(0, len(msgs), 25):
            chunks.append({"source": RULES_SOURCE, "heading": title,
                           "text": f"Các trường hợp hệ thống chặn / báo lỗi — {title}:\n- " + "\n- ".join(msgs[i:i + 25])})
    return chunks + _link_block_rules(labels)


# ---------------------------------------------------------------------------
# Dựng chỉ mục / tìm kiếm
# ---------------------------------------------------------------------------
def rebuild():
    frappe.cache().delete_value("sc_assistant_ui_map")  # UX-R13-G4-02: nhãn giao diện mới sau khi build frontend
    chunks = []
    for path in _doc_files():
        text = _read(path)
        if text.strip():
            rel = os.path.relpath(path, APP_DIR)
            chunks.extend(_chunks(text, rel, os.path.basename(path)))
    chunks.extend(system_description())
    chunks.extend(business_rules())
    df = Counter()
    for c in chunks:
        toks = tokens(c["heading"] + " " + c["text"])
        c["len"] = len(toks)
        c["tf"] = dict(Counter(toks))
        df.update(set(toks))
    data = {"chunks": chunks, "df": dict(df), "n": len(chunks),
            "avglen": (sum(c["len"] for c in chunks) / len(chunks)) if chunks else 1,
            "sources": sorted({c["source"] for c in chunks}), "built_at": frappe.utils.now()}
    os.makedirs(os.path.dirname(_index_path()), exist_ok=True)
    with open(_index_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    frappe.cache().delete_value("sc_assistant_kb")
    return {"chunks": len(chunks), "sources": len(data["sources"])}


def _load():
    data = frappe.cache().get_value("sc_assistant_kb")
    if data:
        return data
    if not os.path.exists(_index_path()):
        rebuild()
    with open(_index_path(), encoding="utf-8") as f:
        data = json.load(f)
    frappe.cache().set_value("sc_assistant_kb", data, expires_in_sec=3600)
    return data


def search(query, limit=6):
    data = _load()
    q = tokens(query)
    if not q:
        return []
    n, avg, df = data["n"], data["avglen"] or 1, data["df"]
    k1, b = 1.4, 0.75
    scored = []
    for i, c in enumerate(data["chunks"]):
        tf, s = c["tf"], 0.0
        for w in q:
            f = tf.get(w)
            if not f:
                continue
            idf = math.log(1 + (n - df.get(w, 0) + 0.5) / (df.get(w, 0) + 0.5))
            s += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * c["len"] / avg))
        if s > 0:
            # cụm từ khớp nguyên văn (không dấu) được cộng điểm
            if norm(query) in norm(c["heading"] + " " + c["text"]):
                s *= 1.5
            if c["source"] in (SYS_SOURCE, RULES_SOURCE):
                s *= 1.3  # nhãn giao diện thật / luật đang chạy ưu tiên
            elif c["source"] == TEST_DOC:
                s *= 0.4  # ghi chép kiểm thử nội bộ: chỉ tham khảo
            scored.append((s, i))
    scored.sort(reverse=True)
    out = []
    for s, i in scored[:max(1, min(int(limit or 6), 12))]:
        c = data["chunks"][i]
        out.append({"source": c["source"], "heading": c["heading"], "text": c["text"], "score": round(s, 2)})
    return out


def overview():
    """Tóm tắt ngắn đưa vào lời nhắc hệ thống (ổn định để cache)."""
    data = _load()
    dts = [c["heading"] for c in data["chunks"] if c["source"] == SYS_SOURCE]
    docs = [s for s in data["sources"] if s != SYS_SOURCE]
    return ("Tài liệu trong kho tri thức: " + "; ".join(docs[:80]) +
            "\nChứng từ / danh mục của hệ thống: " + ", ".join(dts))


def rebuild_safe():
    try:
        rebuild()
    except Exception:
        frappe.log_error(title="SC Assistant KB rebuild", message=frappe.get_traceback())
