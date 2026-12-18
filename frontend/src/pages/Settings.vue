<script setup>
// F01 — Cấu hình hệ thống (SupplyCore Settings). Dựng từ meta: mỗi Tab Break là một nhóm.
// Chỉ QT, QL (feature 'settings'). Kiểm tra nghiệp vụ (BR02–BR04) nằm ở server; ở đây chỉ nhắc trước.
import { ref, computed, onMounted } from 'vue'
import { call, uploadFile } from '../api'
import { useToastStore } from '../stores/toast'
import { useAccessStore } from '../stores/access'
import Icon from '../components/Icon.vue'
import LinkAutocomplete from '../components/LinkAutocomplete.vue'
import AssistantKeyCard from '../components/AssistantKeyCard.vue'

const toast = useToastStore()
const access = useAccessStore()

const REASON_FIELDS = ['apply_procurement_law', 'has_bhyt', 'accounting_mode', 'chart_of_accounts_template']
const LAYOUT = ['Section Break', 'Column Break', 'Tab Break']

const loading = ref(true)
const saving = ref(false)
const meta = ref(null)          // { fields, signer_fields, presets, has_gl_entries, can_write }
const original = ref({})
const form = ref({})
const activeTab = ref(0)
const err = ref('')

// Tab → section → fields
const tabs = computed(() => {
  if (!meta.value) return []
  const out = []
  let tab = null, sec = null
  for (const f of meta.value.fields) {
    if (f.fieldtype === 'Tab Break') { tab = { label: f.label, sections: [] }; out.push(tab); sec = null; continue }
    if (!tab) { tab = { label: 'Chung', sections: [] }; out.push(tab) }
    if (f.fieldtype === 'Section Break') { sec = { label: f.label, description: f.description, fields: [] }; tab.sections.push(sec); continue }
    if (f.fieldtype === 'Column Break') continue
    if (!sec) { sec = { label: '', fields: [] }; tab.sections.push(sec) }
    sec.fields.push(f)
  }
  return out.map(t => ({ ...t, sections: t.sections.filter(s => s.fields.length) }))
})

function visible(f) {
  if (f.fieldname === 'change_reason') return reasonNeeded.value.length > 0
  if (!f.depends_on) return true
  const dep = f.depends_on.replace(/^eval:doc\./, '')
  return /^\w+$/.test(dep) ? !!Number(form.value[dep]) : true
}

const changed = computed(() => Object.keys(form.value).filter(k =>
  JSON.stringify(form.value[k] ?? '') !== JSON.stringify(original.value[k] ?? '')))
const reasonNeeded = computed(() => REASON_FIELDS.filter(f => changed.value.includes(f)))
const labelOf = (fn) => meta.value?.fields.find(f => f.fieldname === fn)?.label || fn

const optionsOf = (f) => (f.options || '').split('\n').filter(o => o !== '')
const isDisabled = (f) => !meta.value?.can_write || f.read_only
  || (f.fieldname === 'chart_of_accounts_template' && meta.value?.has_gl_entries)

async function load() {
  loading.value = true
  err.value = ''
  try {
    const r = await call('supplycore.api.settings.get_for_edit')
    meta.value = r
    const vals = {}
    for (const f of r.fields) {
      if (LAYOUT.includes(f.fieldtype)) continue
      const v = r.doc[f.fieldname]
      vals[f.fieldname] = f.fieldtype === 'Table MultiSelect' ? (v || []).map(x => x.document_type)
        : f.fieldtype === 'Table' ? (v || []).map(x => ({ chuc_danh: x.chuc_danh, ho_ten: x.ho_ten, user: x.user }))
        : f.fieldtype === 'Check' ? (Number(v) ? 1 : 0) : (v ?? '')
    }
    form.value = vals
    original.value = JSON.parse(JSON.stringify(vals))
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

function applyPreset() {
  const p = meta.value?.presets?.[form.value.hospital_type]
  if (!p) return
  Object.assign(form.value, p)
  toast.success('Đã điền mặc định theo loại hình — kiểm tra rồi bấm Lưu')
}

async function onLogo(e) {
  const file = e.target.files?.[0]
  if (!file) return
  try {
    const r = await uploadFile(file, { isPrivate: false })
    form.value.hospital_logo = r.file_url
  } catch (x) { toast.error(x.message) }
}

const msPick = ref('')
function addMulti(fn) {
  const v = (msPick.value || '').trim()
  if (v && !form.value[fn].includes(v)) form.value[fn].push(v)
  msPick.value = ''
}
const addSigner = () => form.value.signers.push({ chuc_danh: '', ho_ten: '', user: '' })
const removeSigner = (i) => form.value.signers.splice(i, 1)

async function save() {
  if (reasonNeeded.value.length && !(form.value.change_reason || '').trim()) {
    toast.error(`Đổi ${reasonNeeded.value.map(labelOf).join(', ')} bắt buộc nhập Lý do thay đổi`)
    return
  }
  saving.value = true
  try {
    const values = {}
    for (const k of changed.value) {
      const f = meta.value.fields.find(x => x.fieldname === k)
      values[k] = f?.fieldtype === 'Table MultiSelect' ? form.value[k].map(v => ({ document_type: v })) : form.value[k]
    }
    await call('supplycore.api.settings.save', { values })
    toast.success('Đã lưu cấu hình')
    await load()
    await access.load(true)   // cập nhật cờ bhyt / procurement_law cho menu
  } catch (e) {
    toast.error(e.message)
  } finally {
    saving.value = false
  }
}
function reset() { form.value = JSON.parse(JSON.stringify(original.value)) }

onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-start gap-3">
      <div class="flex-1 min-w-0">
        <h1 class="text-[22px] font-bold text-sc-text">Cấu hình hệ thống</h1>
        <p class="text-sc-text-muted text-[14px] mt-1">
          Công tắc theo loại hình bệnh viện. Đổi cấu hình chỉ ảnh hưởng chứng từ tạo hoặc ghi sổ sau thời điểm đổi.
        </p>
      </div>
      <template v-if="meta?.can_write">
        <button class="sc-btn-secondary" :disabled="!changed.length || saving" @click="reset">Hoàn tác</button>
        <button class="sc-btn-primary" :disabled="!changed.length || saving" @click="save">
          <Icon name="save" :size="16" /> {{ saving ? 'Đang lưu…' : `Lưu${changed.length ? ` (${changed.length})` : ''}` }}
        </button>
      </template>
    </div>

    <div v-if="loading" class="sc-card p-6"><div class="sc-skeleton h-5 w-1/3 mb-3" /><div class="sc-skeleton h-4 w-2/3" /></div>
    <div v-else-if="err" class="sc-card p-6 text-sc-danger">{{ err }}</div>

    <template v-else>
      <AssistantKeyCard />
      <div class="sc-tabs" role="tablist">
        <button v-for="(t, i) in tabs" :key="t.label" role="tab" :aria-selected="activeTab === i"
          :class="{ on: activeTab === i }" @click="activeTab = i">{{ t.label }}</button>
      </div>

      <div v-if="reasonNeeded.length" class="sc-note">
        <Icon name="alert-triangle" :size="16" />
        <span>Đang đổi <b>{{ reasonNeeded.map(labelOf).join(', ') }}</b> — cần nhập Lý do thay đổi (tab Loại hình).</span>
      </div>

      <section v-for="sec in tabs[activeTab]?.sections" :key="sec.label" class="sc-card p-5">
        <h2 v-if="sec.label" class="sc-h2">{{ sec.label }}</h2>
        <p v-if="sec.description" class="text-[13px] text-sc-text-muted -mt-1 mb-3">{{ sec.description }}</p>

        <div class="grid gap-x-6 gap-y-4 md:grid-cols-2">
          <template v-for="f in sec.fields" :key="f.fieldname">
            <div v-if="visible(f)" :class="{ 'md:col-span-2': ['Table', 'Table MultiSelect', 'Small Text'].includes(f.fieldtype) }">
              <!-- Check = công tắc -->
              <label v-if="f.fieldtype === 'Check'" class="sc-switch-row">
                <input type="checkbox" class="sc-switch" :checked="!!form[f.fieldname]" :disabled="isDisabled(f)"
                  @change="form[f.fieldname] = $event.target.checked ? 1 : 0" />
                <span>
                  <b>{{ f.label }}</b>
                  <small v-if="f.description">{{ f.description }}</small>
                </span>
              </label>

              <!-- Danh sách loại chứng từ (Table MultiSelect) -->
              <div v-else-if="f.fieldtype === 'Table MultiSelect'">
                <div class="sc-label">{{ f.label }}</div>
                <div class="flex flex-wrap gap-2 mb-2">
                  <span v-for="v in form[f.fieldname]" :key="v" class="sc-pill b">
                    {{ v }}
                    <button v-if="!isDisabled(f)" :aria-label="`Bỏ ${v}`" @click="form[f.fieldname].splice(form[f.fieldname].indexOf(v), 1)">×</button>
                  </span>
                  <span v-if="!form[f.fieldname]?.length" class="text-[13px] text-sc-text-muted">Không có (mặc định)</span>
                </div>
                <div v-if="!isDisabled(f)" class="flex gap-2 max-w-md">
                  <LinkAutocomplete v-model="msPick" :link-to="meta.fields.find(x => x.fieldname === f.fieldname).options === 'SC Self Approval Doctype' ? 'DocType' : f.options" />
                  <button class="sc-btn-secondary" @click="addMulti(f.fieldname)">Thêm</button>
                </div>
                <p v-if="f.description" class="sc-help">{{ f.description }}</p>
              </div>

              <!-- Bảng người ký -->
              <div v-else-if="f.fieldtype === 'Table'">
                <div class="sc-label">{{ f.label }}</div>
                <div class="overflow-x-auto rounded-lg border border-sc-border">
                  <table class="sc-table">
                    <thead><tr><th>Chức danh</th><th>Họ tên</th><th>Tài khoản</th><th class="w-10"></th></tr></thead>
                    <tbody>
                      <tr v-for="(r, i) in form.signers" :key="i">
                        <td>
                          <select v-model="r.chuc_danh" class="sc-input" :disabled="isDisabled(f)">
                            <option value="" disabled>— Chọn —</option>
                            <option v-for="o in optionsOf(meta.signer_fields.find(x => x.fieldname === 'chuc_danh') || {})" :key="o">{{ o }}</option>
                          </select>
                        </td>
                        <td><input v-model="r.ho_ten" class="sc-input" :disabled="isDisabled(f)" /></td>
                        <td><LinkAutocomplete v-model="r.user" link-to="User" :readonly="isDisabled(f)" /></td>
                        <td>
                          <button v-if="!isDisabled(f)" class="sc-icon-btn" aria-label="Xóa dòng" @click="removeSigner(i)">
                            <Icon name="trash" :size="16" />
                          </button>
                        </td>
                      </tr>
                      <tr v-if="!form.signers?.length"><td colspan="4" class="text-sc-text-muted text-[13px]">Chưa có người ký mặc định.</td></tr>
                    </tbody>
                  </table>
                </div>
                <button v-if="!isDisabled(f)" class="sc-btn-ghost mt-2 text-[13px]" @click="addSigner">
                  <Icon name="plus" :size="15" /> Thêm người ký
                </button>
              </div>

              <!-- Các kiểu còn lại -->
              <template v-else>
                <label class="sc-label" :for="`f-${f.fieldname}`">
                  {{ f.label }}
                  <span v-if="f.reqd || (f.fieldname === 'change_reason')" class="text-sc-danger">*</span>
                </label>
                <select v-if="f.fieldtype === 'Select'" :id="`f-${f.fieldname}`" v-model="form[f.fieldname]"
                  class="sc-input" :disabled="isDisabled(f)">
                  <option v-for="o in optionsOf(f)" :key="o" :value="o">{{ o }}</option>
                </select>
                <textarea v-else-if="f.fieldtype === 'Small Text'" :id="`f-${f.fieldname}`" v-model="form[f.fieldname]"
                  rows="2" class="sc-input" :disabled="isDisabled(f)" />
                <LinkAutocomplete v-else-if="f.fieldtype === 'Link'" v-model="form[f.fieldname]" :link-to="f.options"
                  :readonly="isDisabled(f)" />
                <div v-else-if="f.fieldtype === 'Attach Image'" class="flex items-center gap-3">
                  <img v-if="form[f.fieldname]" :src="form[f.fieldname]" alt="Logo đơn vị" class="h-12 w-auto rounded border border-sc-border bg-white p-1" />
                  <input v-if="!isDisabled(f)" :id="`f-${f.fieldname}`" type="file" accept="image/*" class="text-[13px]" @change="onLogo" />
                  <button v-if="form[f.fieldname] && !isDisabled(f)" class="sc-btn-ghost text-[13px]" @click="form[f.fieldname] = ''">Bỏ logo</button>
                </div>
                <input v-else :id="`f-${f.fieldname}`" v-model="form[f.fieldname]" class="sc-input"
                  :type="['Int', 'Percent', 'Currency', 'Float'].includes(f.fieldtype) ? 'number' : 'text'"
                  :max="f.fieldname === 'option_purchase_max_pct' ? 30 : undefined" min="0"
                  :disabled="isDisabled(f)" />
                <p v-if="f.fieldname === 'chart_of_accounts_template' && meta.has_gl_entries" class="sc-help text-sc-warning">
                  Đã có bút toán — không đổi được hệ thống tài khoản.
                </p>
                <p v-else-if="f.fieldname === 'option_purchase_max_pct' && Number(form.option_purchase_max_pct) > 30" class="sc-help text-sc-danger">
                  Không được lớn hơn 30% (Luật Đấu thầu 2023, Điều 39 khoản 8).
                </p>
                <p v-else-if="f.description" class="sc-help">{{ f.description }}</p>
                <button v-if="f.fieldname === 'hospital_type' && meta.can_write" class="sc-btn-ghost mt-1 text-[13px]" @click="applyPreset">
                  <Icon name="zap" :size="14" /> Điền mặc định theo loại hình
                </button>
              </template>
            </div>
          </template>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.sc-tabs { display: flex; gap: 4px; border-bottom: 1px solid rgb(var(--c-border)); overflow-x: auto; }
.sc-tabs button { padding: 9px 14px; font-size: 14px; color: rgb(var(--c-text-muted)); border-bottom: 2px solid transparent; white-space: nowrap; background: none; }
.sc-tabs button.on { color: rgb(var(--c-text)); font-weight: 600; border-bottom-color: rgb(var(--c-royal)); }
.sc-tabs button:focus-visible { outline: 2px solid rgb(var(--c-royal)); outline-offset: -2px; }
.sc-note { display: flex; gap: 8px; align-items: center; padding: 10px 14px; border-radius: 10px; background: rgb(var(--c-warning) / .12); color: rgb(var(--c-warning)); font-size: 13.5px; }
.sc-help { font-size: 12.5px; color: rgb(var(--c-text-muted)); margin-top: 4px; }
.sc-switch-row { display: flex; gap: 12px; align-items: flex-start; cursor: pointer; }
.sc-switch-row b { display: block; font-size: 14px; font-weight: 600; color: rgb(var(--c-text)); }
.sc-switch-row small { display: block; font-size: 12.5px; color: rgb(var(--c-text-muted)); margin-top: 2px; }
.sc-switch { appearance: none; flex: none; width: 38px; height: 22px; border-radius: 999px; background: rgb(var(--c-border-strong)); position: relative; transition: background .15s; cursor: pointer; margin-top: 1px; }
.sc-switch::after { content: ''; position: absolute; top: 3px; left: 3px; width: 16px; height: 16px; border-radius: 50%; background: #fff; transition: transform .15s; }
.sc-switch:checked { background: rgb(var(--c-royal)); }
.sc-switch:checked::after { transform: translateX(16px); }
.sc-switch:focus-visible { outline: 2px solid rgb(var(--c-royal)); outline-offset: 2px; }
.sc-switch:disabled { opacity: .5; cursor: not-allowed; }
</style>
