// Xuất nhãn giao diện thật (form, nút thao tác, cột danh sách, menu, vai trò) cho Trợ lý AI.
// Chạy trước vite build: node scripts/export_ui_map.mjs → ../supplycore/assistant/ui_map.json
import { writeFileSync } from 'node:fs'
import { FORM_SCHEMAS } from '../src/schemas.js'
import { ACTIONS } from '../src/actions.js'
import { DT, STATUS_LABEL, SUBMIT_LABELS } from '../src/modules.js'
import { WORKSPACES, ADMIN_LINKS } from '../src/workspaces.js'
import { doctypeLabel, roleLabel } from '../src/i18n.js'

const txt = (v) => (typeof v === 'function' ? null : v)
const opts = (o) => Array.isArray(o) ? o.map(x => (typeof x === 'object' ? (x.label ?? x.value) : x)).filter(x => x !== '' && x != null) : null
const cond = (f) => f.dependsOn ? String(f.dependsOn).replace(/^eval:/, '') : null

const out = { doctypes: {}, menus: [], roles: {}, status_labels: STATUS_LABEL }
const names = new Set([...Object.keys(FORM_SCHEMAS), ...Object.keys(ACTIONS), ...Object.keys(DT)])
for (const dt of names) {
  const s = FORM_SCHEMAS[dt]
  const d = DT[dt]
  // UX-V65-05: nhãn đúng như menu / tiêu đề trang (DT.label), sau đó mới tới i18n
  const e = { label: d?.label || doctypeLabel(dt), list_route: `/list/${dt}`, new_route: `/doc/${dt}/new` }
  // cột danh sách: ghi rõ hiện tên hay mã (bot không suy từ dữ liệu thô)
  const LINKISH = /^(supplier|item|warehouse|from_warehouse|to_warehouse|department|customer|batch|purchase_order|framework_contract)$/
  if (d?.listColumns) e.list_columns = d.listColumns.filter(c => txt(c.label)).map(c =>
    /_name$/.test(c.key) ? `${c.label} (hiện tên)` : LINKISH.test(c.key) ? `${c.label} (hiện mã)` : c.label)
  if (s) {
    e.sections = (s.sections || []).map(sec => ({
      title: sec.title,
      fields: (sec.fields || []).map(f => ({
        label: f.label, name: f.name, type: f.type, ...(f.required ? { required: f.requiredWhen ? 'có điều kiện' : true } : {}),
        ...(f.readonly ? { readonly: true } : {}), ...(opts(f.options) ? { options: opts(f.options) } : {}),
        ...(cond(f) ? { shown_when: cond(f) } : {}), ...(f.hint ? { hint: f.hint } : {}),
      })),
    }))
    e.tables = (s.tables || []).map(t => ({ label: t.label, field: t.field, columns: (t.columns || []).map(c => c.label).filter(Boolean),
      column_fields: Object.fromEntries((t.columns || []).filter(c => c.label).map(c => [c.name, c.label])) }))
  }
  if (ACTIONS[dt]) e.buttons = ACTIONS[dt].map(a => ({ label: a.label, ...(a.roles ? { roles: a.roles.map(roleLabel) } : {}),
    ...(a.args && Array.isArray(a.args) ? { asks: a.args.map(x => x.label) } : {}) }))
  if (SUBMIT_LABELS?.[dt]) e.submit_button = SUBMIT_LABELS[dt]
  out.doctypes[dt] = e
}
for (const w of WORKSPACES) {
  out.menus.push({ menu: w.title, desc: w.desc, items: (w.items || []).map(i => DT[i.dt]?.label || doctypeLabel(i.dt)),
    tools: (w.tools || []).map(t => ({ label: t.label, route: t.to })) })
}
// UX-R12-G4-03: mục Quản trị cuối sidebar (Cấu hình hệ thống, Mẫu in, Người dùng…) → trợ lý có link màn hình
out.menus.push({ menu: 'Quản trị', desc: 'Mục quản trị cuối thanh bên', items: [],
  tools: ADMIN_LINKS.filter(t => !t.to.startsWith('/list/')).map(t => ({ label: t.label, route: t.to })) })
for (const r of ['System Manager', 'SupplyCore Manager', 'SupplyCore Executive', 'SupplyCore Purchaser', 'Purchase Officer', 'SupplyCore Storekeeper',
  'Warehouse Officer', 'SupplyCore Accountant', 'SupplyCore Chief Accountant', 'SupplyCore Ward Staff', 'Pharmacy Officer', 'QC Officer', 'BHYT Officer',
  'SupplyCore Tender Officer', 'SupplyCore Chemical Safety', 'SupplyCore Auditor', 'SupplyCore Item Master', 'SupplyCore Council Member', 'Department Requester'])
  out.roles[r] = roleLabel(r)
writeFileSync(new URL('../../supplycore/assistant/ui_map.json', import.meta.url), JSON.stringify(out))
console.log(`ui_map: ${Object.keys(out.doctypes).length} chứng từ, ${out.menus.length} nhóm menu`)
