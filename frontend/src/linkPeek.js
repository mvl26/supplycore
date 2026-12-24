// UX-LINKPEEK: xem nhanh bản ghi liên kết — trạng thái panel bên phải (một instance trong App.vue),
// route chung tới màn hình chứng từ và bộ nhớ đệm "trường nào là Link" theo doctype (supplycore.api.peek.link_meta).
import { reactive } from 'vue'
import { call, getList } from './api'
import { LINK_NAME_FIELD } from './utils'

// Doctype không mở xem nhanh (tài khoản người dùng, cấu hình hệ thống)
export const NO_PEEK = new Set(['User', 'DocType', 'Role', 'Module Def', 'Report', 'Print Format', 'File', 'Version', 'Comment'])
export const canPeek = (dt, name) => !!dt && !!name && typeof name === 'string' && !NO_PEEK.has(dt)

// Route chung tới màn hình chi tiết của một bản ghi (doctype có trang riêng thêm ở đây)
const SPECIAL_ROUTE = {}
export function docRoute(dt, name) {
  if (SPECIAL_ROUTE[dt]) return SPECIAL_ROUTE[dt](name)
  return `/doc/${encodeURIComponent(dt)}/${encodeURIComponent(name)}`
}

export const peekState = reactive({ open: false, doctype: '', name: '', data: null, loading: false, error: '' })
let _seq = 0
export async function openPeek(doctype, name) {
  if (!canPeek(doctype, name)) return
  const my = ++_seq
  Object.assign(peekState, { open: true, doctype, name, data: null, loading: true, error: '' })
  try {
    const d = await call('supplycore.api.peek.peek', { doctype, name })
    if (my !== _seq) return
    peekState.data = d
  } catch (e) {
    if (my !== _seq) return
    peekState.error = e?.status === 403 || /PermissionError|quyền/i.test(String(e?.message || '')) ? 'Không có quyền xem'
      : e?.status === 404 ? 'Không tìm thấy bản ghi' : 'Không tải được thông tin — thử lại sau'
  } finally {
    if (my === _seq) peekState.loading = false
  }
}
export function closePeek() { _seq++; peekState.open = false }

// {doctype: {fields: {fn: dt | '@trường_loại'}, tables: {bảng: {...}}}}
export const LINK_META = reactive({})
const _pending = {}
export function ensureLinkMeta(doctype) {
  if (!doctype || LINK_META[doctype] || _pending[doctype]) return _pending[doctype]
  _pending[doctype] = call('supplycore.api.peek.link_meta', { doctype })
    .then(m => { LINK_META[doctype] = m || { fields: {}, tables: {} } })
    .catch(() => { LINK_META[doctype] = { fields: {}, tables: {} } })
    .finally(() => { delete _pending[doctype] })
  return _pending[doctype]
}
// Doctype đích của ô `field` (bảng con: table = tên trường bảng); row để giải Dynamic Link
export function linkTarget(doctype, field, row = null, table = null) {
  const m = LINK_META[doctype]
  if (!m) return null
  const t = table ? (m.tables?.[table] || {})[field] : m.fields?.[field]
  if (!t) return null
  if (t.startsWith('@')) return row?.[t.slice(1)] || null
  return t
}

// Ô danh sách: chính trường Link, hoặc cột "<x>_name" hiện tên của trường Link <x> (vd NCC: supplier_name → supplier)
export function listLink(doctype, row, key) {
  let v = row?.[key], t = linkTarget(doctype, key, row)
  if (!t && /_name$/.test(key)) {
    const base = key.slice(0, -5)
    t = linkTarget(doctype, base, row); v = row?.[base]
  }
  return t && typeof v === 'string' && canPeek(t, v) ? { dt: t, name: v } : null
}

// Nhãn "Tên (mã)" của bản ghi liên kết — gom yêu cầu theo doctype (một lượt gọi cho cả bảng), nhớ theo phiên
const _labels = reactive({})      // `${dt}\u0001${name}` → nhãn
const _queue = {}                 // dt → Set(name)
const _asked = new Set()
let _timer = null
function _flush() {
  _timer = null
  const q = { ..._queue }
  for (const k of Object.keys(_queue)) delete _queue[k]
  for (const [dt, set] of Object.entries(q)) {
    const nf = LINK_NAME_FIELD[dt]
    const names = [...set]
    for (let i = 0; i < names.length; i += 200) {
      const chunk = names.slice(i, i + 200)
      getList(dt, { fields: ['name', nf], filters: [['name', 'in', chunk]], limit: chunk.length })
        .then(rows => { for (const r of rows || []) if (r[nf] && r[nf] !== r.name) _labels[`${dt}\u0001${r.name}`] = `${r[nf]} (${r.name})` })
        .catch(() => {})
    }
  }
}
export function linkLabel(dt, name) {
  if (!dt || name == null || name === '') return name
  const key = `${dt}\u0001${name}`
  if (_labels[key]) return _labels[key]
  if (LINK_NAME_FIELD[dt] && dt !== 'User' && !_asked.has(key)) {
    _asked.add(key)
    ;(_queue[dt] = _queue[dt] || new Set()).add(String(name))
    if (!_timer) _timer = setTimeout(_flush, 30)
  }
  return name
}
