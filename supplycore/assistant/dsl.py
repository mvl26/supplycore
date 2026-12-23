"""UX-R7-G4-03: đọc ngôn ngữ đánh dấu .dsl của tài liệu Hướng dẫn sử dụng (docs/_manual_build/content/*.dsl).

Cú pháp theo docs/_manual_build/AUTHOR_GUIDE.md / build_docx.py: mỗi khối một dòng, TAB ngăn từ khóa và nội dung:
H1..H4 \\t số \\t tiêu đề; FIRST / BODY đoạn văn; UL / OL mục danh sách; NOTE / WARN khung gợi ý / lưu ý;
IMG mô tả ảnh (ảnh thật tra theo img/manifest.json); TABLE cột1|cột2 rồi các dòng ROW. Inline **đậm**.
Dòng trống và dòng bắt đầu bằng # (ghi chú nguồn của người soạn) bị bỏ qua."""

import html
import json
import os
import re
from urllib.parse import quote

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IMG_DIR = os.path.join(HERE, "docs", "_manual_build", "img")
IMG_URL = "/api/method/supplycore.api.assistant.kb_img?name="


def _manifest():
    try:
        with open(os.path.join(IMG_DIR, "manifest.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def image_file(name):
    """Đường dẫn ảnh an toàn trong thư mục img (chỉ tên tệp .png/.jpg có thật, không thư mục con)."""
    name = (name or "").strip()
    if not name or name != os.path.basename(name) or name.startswith("."):
        return None
    if os.path.splitext(name)[1].lower() not in (".png", ".jpg", ".jpeg"):
        return None
    try:
        if name not in os.listdir(IMG_DIR):
            return None
    except OSError:
        return None
    real = os.path.realpath(os.path.join(IMG_DIR, name))
    if not real.startswith(os.path.realpath(IMG_DIR) + os.sep) or not os.path.isfile(real):
        return None
    return real


def parse(text):
    """Danh sách khối: (loại, dữ liệu). Danh sách liên tiếp gộp: ("OL"|"UL", [mục]); bảng: ("TABLE", (đầu, [dòng]))."""
    blocks = []
    for raw in (text or "").split("\n"):
        line = raw.rstrip("\r")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        typ, _, payload = line.partition("\t")
        typ = typ.strip()
        payload = payload.strip()
        if typ in ("H1", "H2", "H3", "H4"):
            num, _, title = payload.partition("\t")
            heading = " ".join(x for x in (num.strip(), title.strip()) if x)
            blocks.append((typ, heading))
        elif typ in ("OL", "UL"):
            if blocks and blocks[-1][0] == typ:
                blocks[-1][1].append(payload)
            else:
                blocks.append((typ, [payload]))
        elif typ == "TABLE":
            blocks.append(("TABLE", ([c.strip() for c in payload.split("|")], [])))
        elif typ == "ROW":
            cells = [c.strip() for c in payload.split("|")]
            if blocks and blocks[-1][0] == "TABLE":
                blocks[-1][1][1].append(cells)
            else:
                blocks.append(("TABLE", ([], [cells])))
        elif typ in ("FIRST", "BODY", "NOTE", "WARN", "IMG"):
            blocks.append((typ, payload))
        else:  # như build_docx: từ khóa lạ → đoạn thường
            blocks.append(("BODY", line.strip()))
    return blocks


def title(text):
    """Tiêu đề tài liệu: H1 hoặc H2 đầu tiên."""
    for typ, data in parse(text):
        if typ in ("H1", "H2"):
            return data
    return None


def _inline(s):
    s = html.escape(s or "", quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return s


def _callout(text, default_lead, cls):
    m = re.match(r"^\s*(\*\*)?([^:*]{1,40}):(\*\*)?\s+(.*)$", text or "")
    lead, rest = (m.group(2) + ":", m.group(4)) if m else (default_lead, text)
    return f'<blockquote class="{cls}"><strong>{html.escape(lead, quote=False)}</strong> {_inline(rest)}</blockquote>'


def to_html(text):
    out = []
    manifest = _manifest()
    for typ, data in parse(text):
        if typ in ("H1", "H2", "H3", "H4"):
            lv = int(typ[1])
            out.append(f"<h{lv}>{_inline(data)}</h{lv}>")
        elif typ in ("FIRST", "BODY"):
            out.append(f"<p>{_inline(data)}</p>")
        elif typ in ("OL", "UL"):
            tag = typ.lower()
            out.append(f"<{tag}>" + "".join(f"<li>{_inline(x)}</li>" for x in data) + f"</{tag}>")
        elif typ == "NOTE":
            out.append(_callout(data, "Gợi ý:", "sc-hd-note"))
        elif typ == "WARN":
            out.append(_callout(data, "Lưu ý:", "sc-hd-warn"))
        elif typ == "IMG":  # ảnh thật nếu có trong img/manifest.json, không thì bỏ (chỉ là chỗ chờ ảnh của người soạn)
            img = manifest.get(data)
            if img and image_file(img):
                cap = html.escape(data, quote=True)
                out.append(f'<figure><img src="{IMG_URL}{quote(img)}" alt="{cap}">'
                           f"<figcaption>{_inline(data)}</figcaption></figure>")
        elif typ == "TABLE":
            head, rows = data
            t = "<table>"
            if head:
                t += "<thead><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in head) + "</tr></thead>"
            t += "<tbody>" + "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in rows) + "</tbody>"
            out.append(t + "</table>")
    return "".join(out)


def to_markdown(text):
    """Văn bản Markdown (đoạn cách dòng trống) cho kho tri thức: tiêu đề thật làm mục, bỏ từ khóa DSL và ghi chú #."""
    out = []
    for typ, data in parse(text):
        if typ in ("H1", "H2", "H3", "H4"):
            out.append("#" * int(typ[1]) + " " + data)
        elif typ in ("FIRST", "BODY"):
            out.append(data)
        elif typ == "OL":
            out.append("\n".join(f"{i}. {x}" for i, x in enumerate(data, 1)))
        elif typ == "UL":
            out.append("\n".join(f"- {x}" for x in data))
        elif typ == "NOTE":
            out.append(f"Gợi ý: {data}")
        elif typ == "WARN":
            out.append(f"Lưu ý: {data}")
        elif typ == "TABLE":
            head, rows = data
            lines = []
            if head:
                lines.append(" | ".join(head))
            lines += [" | ".join(r) for r in rows]
            out.append("\n".join(lines))
    return "\n\n".join(out)
