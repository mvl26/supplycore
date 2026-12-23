"""UX-V31-D19-01: chống chèn công thức (CSV / Excel injection) khi xuất file.

- CSV: ô chữ bắt đầu bằng = + - @ hoặc tab / CR → thêm tiền tố ' (Excel hiểu là chữ). Ô số (int/float/Decimal) giữ nguyên số;
  chuỗi chỉ là một con số (vd "-100", "+84") giữ nguyên — Excel đọc là số, không phải công thức.
- XLSX (openpyxl): ô chữ bắt đầu bằng "=" bị openpyxl ghi thành công thức → ép kiểu chuỗi (data_type "s"), giữ nguyên nội dung.
"""

import csv
import re

FORMULA_CHARS = ("=", "+", "-", "@", "\t", "\r")
_NUM = re.compile(r"^[+-]?\d+([.,]\d+)*$")


def csv_cell(v):
    if isinstance(v, str) and v.startswith(FORMULA_CHARS) and not _NUM.match(v):
        return "'" + v
    return v


def csv_row(row):
    return [csv_cell(v) for v in row]


class _SafeWriter:
    def __init__(self, w):
        self._w = w

    def writerow(self, row):
        return self._w.writerow(csv_row(row))

    def writerows(self, rows):
        for r in rows:
            self.writerow(r)

    def __getattr__(self, k):
        return getattr(self._w, k)


def writer(buf, **kw):
    """Thay cho csv.writer(buf, ...): mọi dòng ghi ra đều đã chặn công thức."""
    return _SafeWriter(csv.writer(buf, **kw))


def harden_wb(wb):
    """Workbook openpyxl (không phải write_only): ô chữ dạng công thức → chuỗi. Gọi ngay trước wb.save()."""
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.data_type == "f" or (isinstance(c.value, str) and c.value.startswith("=")):
                    c.data_type = "s"
    return wb
