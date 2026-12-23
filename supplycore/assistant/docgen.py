"""Tài liệu trợ lý soạn cho người dùng (UX-R6-AL): Markdown → .md hoặc .docx (tự dựng OOXML, không cần thư viện ngoài)."""

import io
import re
import zipfile
from xml.sax.saxutils import escape

_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_BOLD = re.compile(r"\*\*([^*]+)\*\*")
# UX-R8-G4-03: định dạng trong dòng — link, ***đậm nghiêng***, **đậm**, __đậm__, *nghiêng*, _nghiêng_, `mã`, ~~gạch~~, <https://…>
_INLINE = re.compile(
    r"\[(?P<lt>[^\]]+)\]\((?P<lu>[^)\s]+)(?:\s+\"[^\"]*\")?\)"
    r"|<(?P<au>https?://[^>\s]+)>"
    r"|\*\*\*(?P<bi>[^*]+?)\*\*\*"
    r"|\*\*(?P<b>[^*]+?)\*\*"
    r"|(?<![\w])__(?P<b2>[^_]+?)__(?![\w])"
    r"|(?<![\w*])\*(?P<i>[^*\s](?:[^*]*?[^*\s])?)\*(?![\w*])"
    r"|(?<![\w])_(?P<i2>[^_\s](?:[^_]*?[^_\s])?)_(?![\w])"
    r"|`(?P<c>[^`]+)`"
    r"|~~(?P<s>[^~]+)~~")


class _Ctx:
    """Thu thập quan hệ hyperlink của document.xml (rId2…; rId1 là styles)."""

    def __init__(self, base_url=""):
        self.base_url = base_url
        self.links = []

    def rel(self, url):
        if url not in self.links:
            self.links.append(url)
        return f"rId{self.links.index(url) + 2}"


def _abs(url, base_url):
    if url.startswith("/") and base_url:
        return base_url.rstrip("/") + url
    return url


def _r(t, b=False, i=False, code=False, strike=False, link=False):
    if not t:
        return ""
    rpr = ("<w:b/>" if b else "") + ("<w:i/>" if i else "") + ("<w:strike/>" if strike else "")
    if code:
        rpr = '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/>' + rpr + '<w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/>'
    if link:
        rpr += '<w:color w:val="0563C1"/><w:u w:val="single"/>'
    rpr = f"<w:rPr>{rpr}</w:rPr>" if rpr else ""
    return f'<w:r>{rpr}<w:t xml:space="preserve">{escape(t)}</w:t></w:r>'


def _runs(text, base_url="", italic=False, ctx=None):
    """Một dòng Markdown → các <w:r>. Link [chữ](url) → chữ (url đầy đủ), bấm được (w:hyperlink) khi có ctx."""
    if ctx is None:
        ctx = _Ctx(base_url)
    base_url = base_url or ctx.base_url
    xml, pos = "", 0
    for m in _INLINE.finditer(text):
        xml += _r(text[pos:m.start()], i=italic)
        pos = m.end()
        g = m.groupdict()
        if g["lt"] is not None or g["au"] is not None:
            label = g["lt"] if g["lt"] is not None else g["au"]
            url = _abs(g["lu"] or g["au"], base_url)
            label = re.sub(r"[*_`]{1,3}([^*_`]+)[*_`]{1,3}", r"\1", label)
            shown = label if label == url else f"{label} ({url})"
            if re.match(r"^(https?://|mailto:)", url):
                xml += f'<w:hyperlink r:id="{ctx.rel(url)}">{_r(shown, i=italic, link=True)}</w:hyperlink>'
            else:
                xml += _r(shown, i=italic)
        elif g["bi"] is not None:
            xml += _r(g["bi"], b=True, i=True)
        elif g["b"] is not None or g["b2"] is not None:
            xml += _r(g["b"] if g["b"] is not None else g["b2"], b=True, i=italic)
        elif g["i"] is not None or g["i2"] is not None:
            xml += _r(g["i"] if g["i"] is not None else g["i2"], i=True)
        elif g["c"] is not None:
            xml += _r(g["c"], code=True, i=italic)
        elif g["s"] is not None:
            xml += _r(g["s"], strike=True, i=italic)
    xml += _r(text[pos:], i=italic)
    return xml


def _p(text, size=None, bold=False, indent=None, base_url="", italic=False, quote=False, hanging=None, ctx=None,
       code=False, style=None):
    ppr = ""
    if indent or hanging:
        ppr += f'<w:ind w:left="{indent or 0}"' + (f' w:hanging="{hanging}"' if hanging else "") + "/>"
    if quote:  # UX-R8-G4-03: đoạn trích dẫn — viền trái xám, thụt lề, chữ nghiêng
        ppr = ('<w:pBdr><w:left w:val="single" w:sz="18" w:space="8" w:color="A6A6A6"/></w:pBdr>'
               '<w:shd w:val="clear" w:color="auto" w:fill="F7F7F7"/>' + ppr)
    if style:  # UX-R9-G4-08: kiểu đoạn (Title / Heading1..3) — Word có Navigation Pane, mục lục
        ppr = f'<w:pStyle w:val="{style}"/>' + ppr
    ppr = f"<w:pPr>{ppr}</w:pPr>" if ppr else ""
    if code:
        body = _r(text, code=True)
    elif size or bold or style:
        rpr = ("<w:b/>" if bold else "") + (f'<w:sz w:val="{size}"/>' if size else "")
        plain = _INLINE.sub(lambda m: next(v for k, v in m.groupdict().items() if v is not None and k != "lu"), text)
        rpr = f"<w:rPr>{rpr}</w:rPr>" if rpr else ""
        body = f'<w:r>{rpr}<w:t xml:space="preserve">{escape(plain)}</w:t></w:r>'
    else:
        body = _runs(text, base_url, italic=italic or quote, ctx=ctx)
    return f"<w:p>{ppr}{body}</w:p>"


def _cells(line):
    """Dòng bảng Markdown → các ô (cho phép thiếu | đầu/cuối, \\| là ký tự |)."""
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", line)]


TEXT_WIDTH = 11906 - 1134 - 1418  # khổ A4 trừ lề trái / phải (twip)


def _col_widths(rows, width):
    """UX-R9-G4-08: độ rộng cột theo độ dài nội dung (tối thiểu ~1,5 cm), tổng bằng khổ chữ."""
    lens = [max(4, min(40, max((len(re.sub(r"\]\([^)]*\)|[*_`\[]", "", r[i])) if i < len(r) else 0) for r in rows)))
            for i in range(width)]
    tot = sum(lens)
    ws = [max(850, TEXT_WIDTH * n // tot) for n in lens]
    k = TEXT_WIDTH / sum(ws)
    ws = [int(w * k) for w in ws]
    ws[-1] += TEXT_WIDTH - sum(ws)
    return ws


def _table(rows, base_url="", ctx=None, header=False):
    # UX-R8-G4-03: dòng tiêu đề bảng in đậm, có nền; số ô các dòng bằng nhau
    # UX-R9-G4-08: có w:tblGrid (bắt buộc theo OOXML) và độ rộng cột cố định
    width = max(len(r) for r in rows)
    ws = _col_widths(rows, width)

    def cell(c, head, w):
        body = _p(f"**{c}**" if head and c and "**" not in c else c, base_url=base_url, ctx=ctx)
        shd = '<w:shd w:val="clear" w:color="auto" w:fill="EDEDED"/>' if head else ""
        return f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{shd}</w:tcPr>{body}</w:tc>'
    border = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="999999"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    grid = "<w:tblGrid>" + "".join(f'<w:gridCol w:w="{w}"/>' for w in ws) + "</w:tblGrid>"
    return (f'<w:tbl><w:tblPr><w:tblW w:w="{TEXT_WIDTH}" w:type="dxa"/><w:tblBorders>{border}</w:tblBorders>'
            '<w:tblLayout w:type="fixed"/></w:tblPr>' + grid
            + "".join(("<w:tr><w:trPr><w:tblHeader/></w:trPr>" if header and n == 0 else "<w:tr>")
                      + "".join(cell(c, header and n == 0, ws[i]) for i, c in enumerate(r + [""] * (width - len(r)))) + "</w:tr>"
                      for n, r in enumerate(rows)) + "</w:tbl>")


def strip_leading_title(title, text):
    """UX-R7-G4-06: nội dung đã mở đầu bằng dòng tiêu đề trùng tiêu đề tệp → bỏ dòng đó (không lặp tiêu đề)."""
    lines = (text or "").splitlines()
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines):
        first = re.sub(r"^#{1,6}\s+", "", lines[i].strip()).strip("*_ ").strip()
        norm = lambda x: re.sub(r"\s+", " ", (x or "").strip().lower())
        if norm(first) == norm(title):
            return "\n".join(lines[i + 1:]).lstrip("\n")
    return text


_TBL_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _level(spaces):
    return min(len(spaces.replace("\t", "    ")) // 2, 4)


def _heading_style(sid, name, size, outline, before):
    """UX-R9-G4-08: kiểu tiêu đề chuẩn Word (tên "heading 1".. để Navigation Pane / mục lục nhận)."""
    lvl = f'<w:outlineLvl w:val="{outline}"/>' if outline is not None else ""
    return (f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{name}"/><w:basedOn w:val="Normal"/>'
            f'<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="{before}" w:after="120"/>{lvl}</w:pPr>'
            f'<w:rPr><w:b/><w:sz w:val="{size}"/></w:rPr></w:style>')


def markdown_to_docx(title, text, base_url=""):
    body, table = [], []
    text = strip_leading_title(title, text)  # UX-R7-G4-06
    ctx = _Ctx(base_url)
    state = {"header": False, "code": False}

    def flush():
        if table:
            body.append(_table(table, base_url, ctx, header=state["header"]))
            table.clear()
        state["header"] = False
    body.append(_p(title, style="Title"))  # UX-R9-G4-08
    lines = (text or "").splitlines()
    for n, raw in enumerate(lines):
        line = raw.rstrip()
        # khối mã ``` … ``` → chữ đơn cách, giữ nguyên ký tự
        if re.match(r"^\s*(```|~~~)", line):
            flush()
            state["code"] = not state["code"]
            continue
        if state["code"]:
            body.append(_p(line, code=True, indent=360))
            continue
        # bảng: dòng có | (có dòng phân cách --- ngay sau dòng đầu thì dòng đầu là tiêu đề)
        is_sep = bool(_TBL_SEP.match(line)) and "|" in line
        nxt = lines[n + 1].rstrip() if n + 1 < len(lines) else ""
        if is_sep and table:
            if len(table) == 1:
                state["header"] = True
            continue
        if "|" in line and (line.lstrip().startswith("|") or table or (_TBL_SEP.match(nxt) and "|" in nxt)):
            table.append(_cells(line))
            continue
        flush()
        quote = 0
        m = re.match(r"^\s{0,3}((?:>\s?)+)(.*)", line)
        if m:  # UX-R8-G4-03: trích dẫn "> …" (lồng "> >") → đoạn thụt lề, nghiêng, viền trái
            quote = m.group(1).count(">")
            line = m.group(2)
        qind = 567 * quote
        if not line.strip():
            if not quote:
                body.append("<w:p/>")
            continue
        m = re.match(r"^(#{1,6})\s+(.*?)\s*#*$", line)
        if m:
            body.append(_p(m.group(2), style=f"Heading{min(len(m.group(1)), 3)}"))  # UX-R9-G4-08: kiểu Heading 1/2/3
            continue
        if re.match(r"^\s*([-*_])(\s*\1){2,}\s*$", line):  # đường kẻ ngang --- / *** / ___
            body.append('<w:p><w:pPr><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="A6A6A6"/></w:pBdr></w:pPr></w:p>')
            continue
        m = re.match(r"^(\s*)[-*+•]\s+(?:\[( |x|X)\]\s+)?(.*)", line)
        if m:  # danh sách gạch đầu dòng, lồng theo số dấu cách; ô đánh dấu [ ] / [x]
            lv = _level(m.group(1))
            mark = ("☑ " if m.group(2) in ("x", "X") else "☐ ") if m.group(2) is not None else ("• ", "◦ ", "▪ ")[lv % 3]
            body.append(_p(mark + m.group(3), indent=qind + 360 * (lv + 1), hanging=240, base_url=base_url, quote=bool(quote), ctx=ctx))
            continue
        m = re.match(r"^(\s*)(\d+|[a-zA-Z])([.)])\s+(.*)", line)
        if m and (m.group(2).isdigit() or len(m.group(1)) >= 2):
            lv = _level(m.group(1))
            body.append(_p(f"{m.group(2)}{m.group(3)} {m.group(4)}", indent=qind + 360 * (lv + 1), hanging=300,
                           base_url=base_url, quote=bool(quote), ctx=ctx))
            continue
        line = re.sub(r"(\s{2,}|\\)$", "", line)  # ngắt dòng cứng của Markdown
        body.append(_p(line, base_url=base_url, indent=qind or None, quote=bool(quote), ctx=ctx))
    flush()
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
                ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><w:body>'
                + "".join(body) + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1418" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>'
                "</w:body></w:document>")
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr>'
              '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman"/><w:sz w:val="26"/></w:rPr></w:rPrDefault>'
              '<w:pPrDefault><w:pPr><w:spacing w:after="80" w:line="300" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
              + _heading_style("Title", "Title", 36, None, 240)
              + _heading_style("Heading1", "heading 1", 32, 0, 240)
              + _heading_style("Heading2", "heading 2", 28, 1, 200)
              + _heading_style("Heading3", "heading 3", 26, 2, 160)
              + '</w:styles>')
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
            "</Types>",
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            "</Relationships>",
        "word/_rels/document.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            + "".join(f'<Relationship Id="rId{i + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"'
                      f' Target="{escape(u, {chr(34): "&quot;"})}" TargetMode="External"/>' for i, u in enumerate(ctx.links))
            + "</Relationships>",
        "word/document.xml": document,
        "word/styles.xml": styles,
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, c in files.items():
            z.writestr(n, c)
    return buf.getvalue()
