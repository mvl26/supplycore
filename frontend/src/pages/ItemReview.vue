<script setup>
// F08 — Rà soát danh mục: vật tư thiếu lô, thiếu điều kiện bảo quản, thiếu nhóm, thiếu pháp lý (F06),
// ĐVT trùng, mã vạch trùng. Xuất Excel để sửa rồi nhập lại qua Nhập/Xuất dữ liệu.
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'

const router = useRouter()
const toast = useToastStore()
const data = ref(null)
const tab = ref('no_batch')
const TABS = [
  { key: 'no_batch', label: 'Thiếu quản lý lô' },
  { key: 'no_storage', label: 'Thiếu điều kiện bảo quản' },
  { key: 'missing_legal', label: 'Thiếu thông tin pháp lý' },
  { key: 'missing_bhyt', label: 'BHYT thiếu mã dùng chung' },
  { key: 'no_group', label: 'Thiếu nhóm hàng' },
  { key: 'dup_uoms', label: 'ĐVT trùng' },
  { key: 'dup_barcodes', label: 'Mã vạch trùng' },
]
async function load() {
  try { data.value = await call('supplycore.utils.item_master.review') } catch (e) { toast.error(e.message) }
}
onMounted(load)
const rows = computed(() => data.value?.[tab.value] || [])
const isItemTab = computed(() => !['dup_uoms', 'dup_barcodes'].includes(tab.value))
function open(r) { if (r.item) router.push(`/doc/SC%20Item/${encodeURIComponent(r.item)}`) }
function xlsx() { window.open('/api/method/supplycore.utils.item_master.review_xlsx', '_blank') }
</script>

<template>
  <div>
    <PageHeader title="Rà soát danh mục" icon="search"
      :subtitle="data ? `${data.total_items} vật tư đang dùng. Sửa trên form vật tư hoặc xuất Excel, sửa và nhập lại.` : 'Đang tải…'">
      <template #actions>
        <button class="sc-btn-secondary text-sm" @click="load"><Icon name="rotate-cw" :size="14" /> Tải lại</button>
        <button class="sc-btn-primary text-sm" @click="xlsx"><Icon name="download" :size="14" /> Xuất Excel</button>
      </template>
    </PageHeader>
    <div v-if="data" class="flex flex-wrap gap-2 mb-4" role="tablist">
      <button v-for="t in TABS" :key="t.key" role="tab" :aria-selected="tab === t.key"
        class="px-3 py-1.5 rounded-full text-sm border"
        :class="tab === t.key ? 'bg-sc-royal text-white border-sc-royal' : 'bg-sc-surface border-sc-border hover:bg-sc-bg'"
        @click="tab = t.key">
        {{ t.label }} <span class="ml-1 font-semibold">{{ data[t.key].length }}</span>
      </button>
    </div>
    <div v-if="data" class="sc-card p-0 overflow-hidden">
      <div v-if="!rows.length" class="p-6 text-sm text-sc-text-muted">Không có vấn đề nào.</div>
      <table v-else-if="isItemTab" class="sc-table">
        <thead><tr><th>Mã</th><th>Tên vật tư</th><th>Nhóm</th><th>Loại hàng</th><th v-if="['missing_legal', 'missing_bhyt'].includes(tab)">Còn thiếu</th></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="r.item" class="cursor-pointer hover:bg-sc-bg" @click="open(r)">
            <td class="font-mono text-xs">{{ r.item }}</td><td>{{ r.item_name }}</td><td>{{ r.item_group || '—' }}</td>
            <td>{{ r.item_type || '—' }}</td><td v-if="['missing_legal', 'missing_bhyt'].includes(tab)" class="text-sc-critical">{{ r.missing }}</td>
          </tr>
        </tbody>
      </table>
      <table v-else-if="tab === 'dup_uoms'" class="sc-table">
        <thead><tr><th>Chuẩn hóa</th><th>Các ĐVT trùng</th></tr></thead>
        <tbody><tr v-for="r in rows" :key="r.key"><td>{{ r.key }}</td><td>{{ r.uoms }}</td></tr></tbody>
      </table>
      <table v-else class="sc-table">
        <thead><tr><th>Mã vạch</th><th>Vật tư</th></tr></thead>
        <tbody><tr v-for="r in rows" :key="r.barcode"><td class="font-mono">{{ r.barcode }}</td><td>{{ r.items }}</td></tr></tbody>
      </table>
    </div>
  </div>
</template>
