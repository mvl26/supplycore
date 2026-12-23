"""Tài liệu trợ lý soạn cho người dùng (UX-R6-AL): Markdown → .md hoặc .docx (tự dựng OOXML, không cần thư viện ngoài)."""

import io
import re
import zipfile
from xml.sax.saxutils import escape

_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_BOLD = re.compile(r"\*\*([^*]+)\*\*")


def _runs(text, base_url=""):
    """Một dòng Markdown → các <w:r>: **đậm**, [chữ](link) → chữ (link đầy đủ trong ngoặc)."""
    def link_sub(m):
        url = m.group(2)
        if url.startswith("/") and base_url:
            url = base_url.rstrip("/") + url
        return f"{m.group(1)} ({url})"
    text = _LINK.sub(link_sub, text)
    out, pos = [], 0
    for m in _BOLD.finditer(text):
        if m.start() > pos:
            out.append((text[pos:m.start()], False))
        out.append((m.group(1), True))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], False))
    xml = ""
    for t, b in out:
        t = t.replace("`", "")
        rpr = "<w:rPr><w:b/></w:rPr>" if b else ""
        xml += f'<w:r>{rpr}<w:t xml:space="preserve">{escape(t)}</w:t></w:r>'
    return xml


def _p(text, size=None, bold=False, indent=None, base_url=""):
    ppr = f'<w:pPr><w:ind w:left="{indent}"/></w:pPr>' if indent else ""
    if size or bold:
        rpr = ("<w:b/>" if bold else "") + (f'<w:sz w:val="{size}"/>' if size else "")
        plain = _LINK.sub(lambda m: m.group(1), text).replace("**", "")
        body = f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{escape(plain)}</w:t></w:r>'
    else:
        body = _runs(text, base_url)
    return f"<w:p>{ppr}{body}</w:p>"


def _table(rows, base_url=""):
    cells = lambda r: "".join(f'<w:tc><w:tcPr><w:tcW w:w="0" w:type="auto"/></w:tcPr>{_p(c.strip(), base_url=base_url)}</w:tc>' for c in r)
    border = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="999999"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    return (f'<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>{border}</w:tblBorders></w:tblPr>'
            + "".join(f"<w:tr>{cells(r)}</w:tr>" for r in rows) + "</w:tbl>")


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


def markdown_to_docx(title, text, base_url=""):
    body, table = [], []
    text = strip_leading_title(title, text)  # UX-R7-G4-06

    def flush():
        if table:
            body.append(_table(table, base_url))
            table.clear()
    body.append(_p(title, size=36, bold=True))
    for raw in (text or "").splitlines():
        line = raw.rstrip()
        if re.match(r"^\|.*\|$", line):
            if not re.match(r"^\|[\s:|-]+\|$", line):
                table.append(line[1:-1].split("|"))
            continue
        flush()
        m = re.match(r"^(#{1,4})\s+(.*)", line)
        if m:
            body.append(_p(m.group(2), size={1: 32, 2: 28, 3: 26}.get(len(m.group(1)), 24), bold=True))
        elif re.match(r"^\s*[-*•]\s+", line):
            body.append(_p("• " + re.sub(r"^\s*[-*•]\s+", "", line), indent=360, base_url=base_url))
        elif re.match(r"^\s*\d+[.)]\s+", line):
            body.append(_p(line.strip(), indent=360, base_url=base_url))
        else:
            body.append(_p(line, base_url=base_url))
    flush()
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                + "".join(body) + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1418" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>'
                "</w:body></w:document>")
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr>'
              '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman"/><w:sz w:val="26"/></w:rPr></w:rPrDefault>'
              '<w:pPrDefault><w:pPr><w:spacing w:after="80" w:line="300" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults></w:styles>')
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
            "</Relationships>",
        "word/document.xml": document,
        "word/styles.xml": styles,
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, c in files.items():
            z.writestr(n, c)
    return buf.getvalue()
