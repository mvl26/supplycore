<script setup>
// F36 — Ánh xạ tài khoản SupplyCore → phần mềm kế toán theo chế độ (TT 24/2024 HCSN, TT 99/2025 DN). KT nhập, KTT xác nhận.
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'

const router = useRouter()
const toast = useToastStore()
const REGIMES = ['TT 24/2024/TT-BTC', 'TT 99/2025/TT-BTC', 'Khác']
const regime = ref('')
const rows = ref([])
const edits = ref({})
const picked = ref(new Set())
const onlyUsed = ref(false)

async function load() {
  try {
    const r = await call('supplycore.utils.journal_export.mapping_overview', { regime: regime.value || undefined })
    regime.value = r.regime
    rows.value = r.rows
    edits.value = Object.fromEntries(r.rows.map(x => [x.name, {
      code: x.mapping?.external_account_code || '', sub: x.mapping?.external_sub_code || '', dim: x.mapping?.dimension_rules || '' }]))
    picked.value = new Set()
  } catch (e) { toast.error(e.message) }
}
const shown = computed(() => rows.value.filter(r => !onlyUsed.value || r.used))
const dirty = (r) => { const e = edits.value[r.name] || {}; const m = r.mapping || {}
  return (e.code || '') !== (m.external_account_code || '') || (e.sub || '') !== (m.external_sub_code || '') || (e.dim || '') !== (m.dimension_rules || '') }
const missingUsed = computed(() => rows.value.filter(r => r.used && !r.mapping).length)
const unconfirmed = computed(() => rows.value.filter(r => r.mapping && !r.mapping.confirmed).length)

async function save(r) {
  const e = edits.value[r.name]
  if (!e.code) { toast.warning('Nhập số hiệu tài khoản'); return }
  try {
    await call('supplycore.utils.journal_export.save_mapping', { regime: regime.value, sc_account: r.name,
      external_account_code: e.code, external_sub_code: e.sub || null, dimension_rules: e.dim || null })
    toast.success(`Đã lưu ánh xạ ${r.name} — chờ KTT xác nhận`)
    await load()
  } catch (err) { toast.error(err.message) }
}
function toggle(r) { const s = new Set(picked.value); s.has(r.mapping.name) ? s.delete(r.mapping.name) : s.add(r.mapping.name); picked.value = s }
function pickAllUnconfirmed() { picked.value = new Set(rows.value.filter(r => r.mapping && !r.mapping.confirmed).map(r => r.mapping.name)) }
async function confirmPicked() {
  try {
    const r = await call('supplycore.utils.journal_export.confirm_mappings', { names: JSON.stringify([...picked.value]) })
    toast.success(`KTT đã xác nhận ${r.confirmed} ánh xạ`)
    await load()
  } catch (e) { toast.error(e.message) }
}
watch(regime, (v, o) => { if (o) load() })
onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Ánh xạ tài khoản kế toán" icon="layers"
      subtitle="Đổi số hiệu tài khoản SupplyCore sang hệ thống tài khoản của phần mềm kế toán khi xuất bút toán. Kế toán nhập, kế toán trưởng xác nhận; sửa sau khi xác nhận phải xác nhận lại." />
    <div class="sc-card p-4 flex flex-wrap items-end gap-3">
      <label class="text-xs">Chế độ kế toán
        <select v-model="regime" class="sc-input block mt-1"><option v-for="r in REGIMES" :key="r">{{ r }}</option></select>
      </label>
      <label class="text-sm flex items-center gap-1"><input v-model="onlyUsed" type="checkbox" /> Chỉ tài khoản đã phát sinh</label>
      <div class="flex-1"></div>
      <span v-if="missingUsed" class="sc-badge sc-badge-critical">{{ missingUsed }} TK phát sinh chưa ánh xạ</span>
      <span v-if="unconfirmed" class="sc-badge sc-badge-warning">{{ unconfirmed }} ánh xạ chờ KTT</span>
      <button class="sc-btn-secondary" @click="pickAllUnconfirmed">Chọn tất cả chờ xác nhận</button>
      <button class="sc-btn-primary" :disabled="!picked.size" @click="confirmPicked">KTT xác nhận ({{ picked.size }})</button>
    </div>
    <div class="sc-card overflow-x-auto">
      <table class="w-full text-sm">
        <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50">
          <th class="p-2 w-8"></th><th>TK SupplyCore</th><th>Tên</th><th>Số hiệu TK đích</th><th>Mã chi tiết (nguồn KP, MLNS)</th>
          <th>Chiều phân tích</th><th>Trạng thái</th><th class="pr-3"></th></tr></thead>
        <tbody>
          <tr v-for="r in shown" :key="r.name" class="border-t border-sc-border align-top">
            <td class="p-2"><input v-if="r.mapping && !r.mapping.confirmed" type="checkbox" :checked="picked.has(r.mapping.name)" @change="toggle(r)" /></td>
            <td class="p-2 font-mono">{{ r.name }}<span v-if="r.used" class="ml-1 text-[10px] text-sc-royal">● phát sinh</span></td>
            <td class="p-2">{{ r.account_name }}</td>
            <td class="p-1"><input v-model="edits[r.name].code" class="sc-input w-28 font-mono" /></td>
            <td class="p-1"><input v-model="edits[r.name].sub" class="sc-input w-40" /></td>
            <td class="p-1"><textarea v-model="edits[r.name].dim" rows="1" class="sc-input w-56 text-xs" placeholder="khoa:Khoa Nội=NOI"></textarea></td>
            <td class="p-2">
              <span v-if="!r.mapping" class="sc-badge" :class="r.used ? 'sc-badge-critical' : 'sc-badge-neutral'">Chưa ánh xạ</span>
              <span v-else-if="r.mapping.confirmed" class="sc-badge sc-badge-success" :title="r.mapping.confirmed_by">KTT đã xác nhận</span>
              <span v-else class="sc-badge sc-badge-warning" :title="r.mapping.note">Chờ KTT</span>
              <div v-if="r.mapping?.note && !r.mapping.confirmed" class="text-[11px] text-sc-text-muted mt-1 max-w-xs">{{ r.mapping.note }}</div>
            </td>
            <td class="p-1 pr-3"><button v-if="dirty(r)" class="sc-btn-primary text-xs" @click="save(r)">Lưu</button></td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="text-xs text-sc-text-muted">Xuất bút toán theo kỳ: <a class="text-sc-royal hover:underline cursor-pointer" @click="router.push('/list/SC Journal Export')">Phiếu xuất bút toán</a>.</div>
  </div>
</template>
