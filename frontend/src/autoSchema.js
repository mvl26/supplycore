// Schema form tự sinh từ DocType meta (supplycore.api.frontend.form_schema) cho doctype chưa có
// schema viết tay trong schemas.js — các doctype mới của F04–F38 mở được ngay trên SPA.
import { reactive } from 'vue'
import { call } from './api'
import { FORM_SCHEMAS } from './schemas'
import { registerLabels } from './i18n'

export const AUTO_SCHEMAS = reactive({})
const pending = {}

const labelsLoaded = new Set()

export function ensureSchema(doctype) {
  if (doctype && FORM_SCHEMAS[doctype] && !labelsLoaded.has(doctype)) {
    // Schema viết tay: vẫn nạp nhãn tiếng Việt từ meta cho khối "Chi tiết khác"
    labelsLoaded.add(doctype)
    call('supplycore.api.frontend.form_schema', { doctype }).then(registerLabels).catch(() => {})
  }
  if (!doctype || FORM_SCHEMAS[doctype] || AUTO_SCHEMAS[doctype] || pending[doctype]) return
  pending[doctype] = call('supplycore.api.frontend.form_schema', { doctype })
    .then((s) => { if (s) { registerLabels(s); AUTO_SCHEMAS[doctype] = s } })
    .catch(() => {})
    .finally(() => { delete pending[doctype] })
}

export function schemaFor(doctype) {
  return FORM_SCHEMAS[doctype] || AUTO_SCHEMAS[doctype]
}

// depends_on kiểu Frappe: "fieldname" hoặc "eval:doc.x == 'y'" (metadata do quản trị khai báo)
export function evalDepends(expr, doc) {
  if (!expr) return true
  const e = String(expr).trim()
  if (!e.startsWith('eval:')) return !!doc?.[e]
  try {
    // eslint-disable-next-line no-new-func
    return !!new Function('doc', `return (${e.slice(5)})`)(doc || {})
  } catch { return true }
}
