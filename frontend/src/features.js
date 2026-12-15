// Cờ cấu hình theo loại bệnh viện (F01) — lấy từ access.features (api.access.menu).
// has_bhyt = 0 → ẩn mọi trường, cột, báo cáo BHYT (F01-BR05).
// Backend cũ chưa trả cờ (undefined) → coi như đang bật.

const BHYT_RE = /bhyt/i

export const bhytOn = (access) => access?.features?.bhyt !== false
export const procurementLawOn = (access) => access?.features?.procurement_law !== false

// Bỏ trường / cột BHYT khỏi schema form (FORM_SCHEMAS); bỏ section rỗng sau khi lọc
export function stripBhytSchema(schema) {
  if (!schema) return schema
  const keep = (f) => !BHYT_RE.test(f.name || f.key || '')
  const out = { ...schema }
  if (schema.sections) {
    out.sections = schema.sections
      .map(s => ({ ...s, fields: (s.fields || []).filter(keep) }))
      .filter(s => s.fields.length && !BHYT_RE.test(s.title || ''))
  }
  if (schema.items?.columns) out.items = { ...schema.items, columns: schema.items.columns.filter(keep) }
  return out
}

export const stripBhytColumns = (cols) => (cols || []).filter(c => !BHYT_RE.test(c.key || c.name || ''))
