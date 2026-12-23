<script setup>
// UX-R6-G2-07 (Q13): gán lô cho tồn cũ "không lô" của vật tư quản lý theo lô — Trưởng phòng VT.
// Lập phiếu điều chỉnh tồn NHÁP (ghi giảm phần không lô, ghi tăng lô chỉ định); người khác ghi sổ theo Q5.
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import LinkAutocomplete from '../components/LinkAutocomplete.vue'
import { fmtNumber } from '../utils'

const router = useRouter()
const toast = useToastStore()
const rows = ref([])
const loading = ref(false)
const making = ref('')
const wh = ref('')
const form = ref({})  // key → { batch, qty }
const key = (r) => `${r.item}|${r.warehouse}`

async function load() {
  loading.value = true
  try {
    rows.value = await call('supplycore.utils.loose_stock.loose_stock_list', { warehouse: wh.value || undefined }) || []
    for (const r of rows.value) form.value[key(r)] = form.value[key(r)] || { batch: '', qty: r.qty }
  } catch (e) { toast.error(e.message) } finally { loading.value = false }
}
onMounted(load)

async function make(r) {
  const f = form.value[key(r)] || {}
  if (!f.batch) { toast.error('Chọn lô cần gán cho ' + r.item); return }
  making.value = key(r)
  try {
    const res = await call('supplycore.utils.loose_stock.make_assign_batch_adjustment',
      { item: r.item, warehouse: r.warehouse, batch: f.batch, qty: f.qty || undefined })
    toast.success(`Đã lập phiếu điều chỉnh tồn nháp ${res.stock_reconciliation} — bấm "Trình duyệt" để chuyển người khác ghi sổ`)
    router.push(`/doc/SC Stock Reconciliation/${res.stock_reconciliation}`)
  } catch (e) { toast.error(e.message) } finally { making.value = '' }
}
</script>

<template>
  <div>
    <PageHeader title="Gán lô cho tồn cũ không lô" icon="tag"
      subtitle="Vật tư quản lý theo lô còn tồn nhập trước khi bật quản lý lô. Chọn lô thật → hệ thống lập phiếu điều chỉnh tồn nháp (giảm phần không lô, tăng lô đã chọn, cùng đơn giá). Người lập không tự ghi sổ: bấm Trình duyệt để Kế toán / người khác ghi sổ.">
      <template #actions>
        <button class="sc-btn-secondary text-sm" @click="load"><Icon name="rotate-cw" :size="14" /> Tải lại</button>
      </template>
    </PageHeader>
    <div class="sc-card p-4 mb-4 flex flex-wrap items-end gap-3 text-sm">
      <label class="w-72">Kho<LinkAutocomplete v-model="wh" link-to="SC Warehouse" class="mt-1" placeholder="Tất cả kho" /></label>
      <button class="sc-btn-primary text-sm" @click="load"><Icon name="search" :size="14" /> Lọc</button>
    </div>
    <div class="sc-card overflow-x-auto">
      <table class="sc-table text-sm w-full">
        <thead><tr><th>Vật tư</th><th>Kho</th><th class="text-right">Tồn không lô</th><th>Gán vào lô</th>
          <th class="text-right">SL gán</th><th></th></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="key(r)">
            <td><div class="font-medium">{{ r.item_name }}</div><div class="text-xs font-mono text-sc-text-muted">{{ r.item }}</div></td>
            <td>{{ r.warehouse }}</td>
            <td class="text-right font-mono">{{ fmtNumber(r.qty) }}</td>
            <td class="min-w-[220px]"><LinkAutocomplete v-model="form[key(r)].batch" link-to="SC Batch" size="sm"
              :extra-filters="[['item', '=', r.item]]" placeholder="Chọn lô" /></td>
            <td class="text-right"><input v-model.number="form[key(r)].qty" type="number" min="0" step="any"
              class="sc-input w-24 text-right font-mono" /></td>
            <td><button class="sc-btn-primary text-xs" :disabled="making === key(r)" @click="make(r)">
              <Icon name="file-text" :size="14" /> Lập phiếu điều chỉnh</button></td>
          </tr>
        </tbody>
      </table>
      <div v-if="!loading && !rows.length" class="text-center py-8 text-sc-text-muted text-sm">
        Không còn tồn "không lô" nào của vật tư quản lý theo lô — không cần gán lô.</div>
      <div v-if="loading" class="text-center py-8 text-sc-text-muted text-sm">Đang tải…</div>
    </div>
  </div>
</template>
