<script setup>
import DateInput from '../components/DateInput.vue'
// F07 — Xuất danh mục BHYT (04/DM, 06/DM): Kiểm tra → còn lỗi thì liệt kê, không cho xuất (BR03) → Xuất Excel.
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtVND , todayISO } from '../utils'

const router = useRouter()
const toast = useToastStore()
const listType = ref('04')
const onDate = ref(todayISO())
const result = ref(null)
const busy = ref(false)

async function check() {
  busy.value = true
  try {
    result.value = await call('supplycore.utils.bhyt_catalog.check', { list_type: listType.value, on_date: onDate.value })
  } catch (e) { toast.error(e.message) } finally { busy.value = false }
}
const canExport = computed(() => result.value && !result.value.errors.length && result.value.rows > 0)
function exportXlsx() {
  const q = new URLSearchParams({ list_type: listType.value, on_date: onDate.value })
  window.open(`/api/method/supplycore.utils.bhyt_catalog.export_xlsx?${q}`, '_blank')
}
function reset() { result.value = null }
</script>

<template>
  <div>
    <PageHeader title="Xuất danh mục BHYT" icon="file-text"
      subtitle="Danh mục TBYT gửi HIS để lập XML giám định. Hệ thống kiểm tra mã dùng chung, giá trúng thầu, hợp đồng hiệu lực trước khi xuất." />

    <div class="sc-card p-5 mb-4 flex flex-wrap items-end gap-4">
      <label class="text-sm">
        <span class="block text-sc-text-muted mb-1">Mẫu danh mục</span>
        <select v-model="listType" class="sc-input w-80" @change="reset">
          <option value="04">04/DM — TBYT dùng trong thanh toán</option>
          <option value="06">06/DM — TBYT dùng cho DVKT</option>
        </select>
      </label>
      <label class="text-sm">
        <span class="block text-sc-text-muted mb-1">Ngày hiệu lực</span>
        <DateInput v-model="onDate" input-class="sc-input" @update:model-value="reset" />
      </label>
      <button class="sc-btn-secondary text-sm" :disabled="busy" @click="check"><Icon name="check" :size="14" /> Kiểm tra</button>
      <button class="sc-btn-primary text-sm" :disabled="!canExport" @click="exportXlsx"
        :title="canExport ? '' : 'Bấm Kiểm tra; chỉ xuất được khi không còn lỗi'">
        <Icon name="download" :size="14" /> Xuất Excel</button>
    </div>

    <template v-if="result">
      <div v-if="result.errors.length" class="sc-card p-0 mb-4 overflow-hidden">
        <div class="px-5 py-3 border-b border-sc-border bg-red-50 text-sc-critical text-sm font-medium">
          {{ result.errors.length }} vật tư còn lỗi — sửa xong mới xuất được (F07-BR03)
        </div>
        <table class="sc-table w-full text-sm">
          <thead><tr><th>Vật tư</th><th>Mã dùng chung</th><th>Lỗi</th></tr></thead>
          <tbody>
            <tr v-for="e in result.errors" :key="e.item" class="cursor-pointer hover:bg-sc-bg"
                @click="router.push(`/doc/SC%20Item/${encodeURIComponent(e.item)}`)">
              <td><div class="font-medium">{{ e.item_name }}</div><div class="text-xs font-mono text-sc-text-muted">{{ e.item }}</div></td>
              <td class="font-mono">{{ e.common_code || '—' }}</td>
              <td class="text-sc-critical">{{ e.errors }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else-if="!result.rows" class="sc-card p-6 text-sm text-sc-text-muted">
        Không có vật tư BHYT nào gán mẫu này. Gán "Mẫu danh mục" ở tab BHYT trên form vật tư.
        <!-- UX-V61-03: gợi ý các vật tư có BHYT chưa gán mẫu -->
        <div v-if="result.unassigned?.length" class="mt-3">
          <div class="font-medium text-sc-text">Vật tư có BHYT chưa gán mẫu danh mục ({{ result.unassigned.length }}):</div>
          <ul class="mt-1 space-y-0.5">
            <li v-for="it in result.unassigned" :key="it.name">
              <router-link :to="`/doc/SC Item/${encodeURIComponent(it.name)}`" class="text-sc-royal hover:underline font-mono">{{ it.name }}</router-link>
              — {{ it.item_name }}<span v-if="it.bhyt_code" class="text-xs"> ({{ it.bhyt_code }})</span>
            </li>
          </ul>
        </div>
      </div>
      <div v-else class="sc-card p-0 overflow-hidden">
        <div class="px-5 py-3 border-b border-sc-border bg-emerald-50 text-sm text-emerald-800">
          Hợp lệ: {{ result.items }} vật tư, {{ result.rows }} dòng (mỗi hợp đồng một dòng). Xem trước 20 dòng đầu.
        </div>
        <div class="overflow-x-auto">
          <table class="sc-table w-full text-sm">
            <thead><tr><th>STT</th><th>Mã dùng chung</th><th>Tên BHYT</th><th>ĐVT</th><th class="text-right">Giá thầu</th><th>Nhà thầu</th><th>Hợp đồng</th></tr></thead>
            <tbody>
              <tr v-for="r in result.preview" :key="r.stt">
                <td>{{ r.stt }}</td><td class="font-mono">{{ r.common_code }}</td><td>{{ r.bhyt_name }}</td><td>{{ r.uom }}</td>
                <td class="text-right">{{ fmtVND(r.contract_price) }}</td><td>{{ r.supplier_name }}</td><td>{{ r.contract_number }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </div>
</template>
