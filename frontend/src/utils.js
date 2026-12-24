// Util helpers

// Ngày theo giờ máy người dùng (toISOString là UTC → trước 7h sáng giờ VN ra ngày hôm qua)
export const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}` }

// UX-V44-02: giữ phần lẻ (tối đa 2 chữ số) khi có — 1.400,5 ₫ không bị làm tròn thành 1.401 ₫
export const fmtVND = (v) => new Intl.NumberFormat('vi-VN', {
  style: 'currency', currency: 'VND', minimumFractionDigits: 0, maximumFractionDigits: 2,
}).format(Math.round((Number(v) || 0) * 100) / 100)

// UX-V34-16: làm tròn số lẻ dấu phẩy động, không hiện "-0"
export const fmtNumber = (v) => { let n = Math.round((Number(v) || 0) * 1e6) / 1e6; if (Object.is(n, -0) || Math.abs(n) < 1e-9) n = 0; return new Intl.NumberFormat('vi-VN').format(n) }
// U-05: số lượng — "." ngăn nghìn, tối đa 3 chữ số thập phân, không ".0" thừa (96 chứ không 96.0)
export const fmtQty = (v) => (v === '' || v == null || isNaN(Number(v))) ? '' :
  new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 3 }).format(Number(v))
// Năm, mã số: không định dạng như số lượng (tránh "2.027")
export const fmtPlain = (v) => (v == null ? '' : String(v))

// UX-R3-G1-06: số rút gọn kiểu Việt — 4,4 tr (không 4.4 tr)
const _vdec = (x, d) => Number(x.toFixed(d)).toLocaleString('vi-VN', { maximumFractionDigits: d })
export const fmtShort = (v) => {
  const n = Number(v) || 0
  if (Math.abs(n) >= 1e9) return _vdec(n / 1e9, 2) + ' tỷ'
  if (Math.abs(n) >= 1e6) return _vdec(n / 1e6, 1) + ' tr'
  if (Math.abs(n) >= 1e3) return _vdec(n / 1e3, 1) + 'k'
  return n.toLocaleString('vi-VN')
}

// Tiền tệ rút gọn KÈM ký hiệu ₫ (tỷ / tr / k) — dùng cho tile dashboard/detail.
// < 1.000 → fmtVND đầy đủ (đã có ₫).
export const fmtVNDShort = (v) => {
  const n = Number(v)
  if (!Number.isFinite(n)) return fmtVND(0)
  if (Math.abs(n) >= 1e9) return _vdec(n / 1e9, 2) + ' tỷ ₫'
  if (Math.abs(n) >= 1e6) return _vdec(n / 1e6, 1) + ' tr ₫'
  // UX-V47-07: dưới 1 triệu ghi đủ số (trước đây 7.500 → "8k ₫", hai ô cùng trang lệch nhau)
  return fmtVND(n)
}

// T04: thống nhất dd/mm/yyyy (chuẩn VN, có số 0 đứng đầu). Parse thẳng chuỗi
// ISO yyyy-mm-dd để tránh lệch múi giờ.
export const fmtDate = (v) => {
  if (!v) return ''
  const s = String(v)
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (m) return `${m[3]}/${m[2]}/${m[1]}`
  const d = new Date(s)
  if (isNaN(d)) return ''
  return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`
}
export const fmtDateTime = (v) => {
  if (!v) return ''
  const d = new Date(v)
  if (isNaN(d)) return ''
  const date = `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`
  const time = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
  return `${date} ${time}`
}

// U-05: một bộ định dạng ô cho mọi bảng — ngày dd/mm/yyyy, số "." ngăn nghìn, năm/mã hiện thô
const PLAIN_KEY = /(^|_)(year|fiscal_year|nam|code|no|phone|tax_id)$/i
export function fmtCell(v, c = {}) {
  if (v === null || v === undefined || v === '') return ''
  const t = c.type
  if (t === 'date') return fmtDate(v)
  if (t === 'datetime') return fmtDateTime(v)
  // UX-V44-02 / UX-R4-G2-06: thành tiền tròn đồng; cột đơn giá giữ tối đa 2 số lẻ
  if (t === 'currency') return fmtNumber(/rate|price/i.test(c.key || '') ? Math.round((Number(v) || 0) * 100) / 100 : Math.round(Number(v) || 0)) + ' ₫'
  if (PLAIN_KEY.test(c.key || '') || /Năm/.test(c.label || '')) return String(v)
  if (t === 'int' || t === 'float' || t === 'number' || typeof v === 'number') return fmtQty(v)
  if (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}( \d{2}:\d{2})/.test(v)) return fmtDateTime(v)
  if (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v)) return fmtDate(v)
  return v
}

// U-06: danh sách kho cho bộ lọc — kho dùng được theo tên, kho tạm thụt lề ngay dưới kho cha,
// kho tạm dùng chung (không có kho cha) xếp cuối
export function groupWarehouses(list) {
  const usable = list.filter(w => w.sc_is_usable !== 0).sort((a, b) => a.name.localeCompare(b.name, 'vi'))
  const temps = list.filter(w => w.sc_is_usable === 0)
  const out = []
  for (const w of usable) {
    out.push({ ...w, label: w.name })
    for (const t of temps.filter(t => t.sc_parent_store === w.name).sort((a, b) => a.name.localeCompare(b.name, 'vi')))
      out.push({ ...t, label: '\u00A0\u00A0\u00A0↳ ' + (t.sc_warehouse_role || t.name) })
  }
  for (const t of temps.filter(t => !usable.some(u => u.name === t.sc_parent_store)))
    out.push({ ...t, label: t.name + (t.sc_warehouse_role ? ` (${t.sc_warehouse_role})` : '') })
  return out
}

// UX-V13-05: phần trăm kiểu Việt — 74,4% (không 74.4%)
export const fmtPct = (v, digits = 1) => (v == null || v === '' || isNaN(Number(v))) ? '—'
  : `${new Intl.NumberFormat('vi-VN', { maximumFractionDigits: digits }).format(Number(v))}%`
// "2026-12" → "12/2026"
export const fmtMonth = (v) => { const m = /^(\d{4})-(\d{2})/.exec(String(v || '')); return m ? `${m[2]}/${m[1]}` : (v || '') }

// L03/T05: tên hiển thị của bản ghi liên kết theo doctype (ô chọn và chế độ xem chứng từ — UX-V14-09)
export const LINK_NAME_FIELD = {
  'SC Item': 'item_name', 'SC Supplier': 'supplier_name', 
  'User': 'full_name', 'SC Warehouse': 'warehouse_name', 'SC Department': 'department_name',
  'SC Item Group': 'group_name', 'SC UOM': 'uom_name',
  'Framework Contract': 'contract_number',
  'SC Council': 'council_name',  // UX-V35-04: chọn hội đồng thấy tên
  'SC Tender Plan': 'plan_name', 'SC Tender Package': 'package_name',  // UX-Q10: chọn kế hoạch thấy tên
  'SC Medical Service': 'service_name',  // UX-V14-09
}

// UX-V48-09: ngày hôm nay theo giờ máy (toISOString là giờ UTC — trước 7h sáng ở VN ra ngày hôm qua)
export const todayISO = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

// UX-V52-12: hiện họ tên thay email người dùng (cache theo phiên)
import { reactive } from 'vue'
const _userNames = reactive({})
const _pendingUsers = new Set()
export function userFullName(email) {
  if (!email || typeof email !== 'string' || !email.includes('@')) return email
  if (_userNames[email]) return _userNames[email]
  if (!_pendingUsers.has(email)) {
    _pendingUsers.add(email)
    // UX-R13-G4-05: endpoint riêng chỉ trả họ tên — vai nghiệp vụ không đọc được User qua frappe.client.get_value
    fetch(`/api/method/supplycore.api.frontend.user_full_names?emails=${encodeURIComponent(JSON.stringify([email]))}`,
      { credentials: 'include', headers: { Accept: 'application/json' } })
      .then(r => r.ok ? r.json() : null)
      .then(j => { const n = j?.message?.[email]; if (n) _userNames[email] = n })
      .catch(() => {})
  }
  return email
}
// UX-R13-G4-05: danh sách email ngăn bởi dấu phẩy (người nhận cảnh báo…) → họ tên
export const userFullNames = (list) => String(list || '').split(',').map(x => x.trim()).filter(Boolean).map(userFullName).join(', ')

// UX-V31-D19-01: chống chèn công thức khi xuất CSV — ô chữ bắt đầu bằng = + - @ / tab / CR thêm tiền tố '.
// Ô số (number) và chuỗi chỉ là con số ("-100") giữ nguyên.
export function csvSafe(v) {
  if (v == null || typeof v !== 'string') return v
  return /^[=+\-@\t\r]/.test(v) && !/^[+-]?\d+([.,]\d+)*$/.test(v) ? "'" + v : v
}
