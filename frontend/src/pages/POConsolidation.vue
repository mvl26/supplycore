<script setup>
// F19 — Gộp yêu cầu vật tư thành đơn hàng (mỗi NCC + kho nhận một PO, cộng cùng vật tư) và báo cáo đơn chưa giao đúng hẹn.
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { call, getList } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtNumber, fmtDate } from '../utils'
import { vnNumbers } from '../i18n'

const router = useRouter()
const route = useRoute()
const toast = useToastStore()
const tab = ref(route.query.tab === 'late' ? 'late' : 'merge')
const rows = ref([])
const late = ref([])
const loading = ref(false)
const busy = ref(false)
const f = ref({ warehouse: '', item_group: '', supplier: '' })
const warehouses = ref([])
const groups = ref([])
const suppliers = ref([])

async function load() {
  loading.value = true
  try {
    if (tab.value === 'merge') {
      const data = await call('supplycore.utils.po_dispatch.pending_lines', { ...f.value })
      // UX-V7-01: đặt lần này mặc định không vượt số còn lại của HĐ gợi ý
      rows.value = data.map((r) => ({ ...r, pick: false, qtyToOrder: r.suggest_qty ?? r.remaining_qty, chosen: r.supplier || '' }))
    } else {
      late.value = await call('supplycore.utils.po_dispatch.late_deliveries', { supplier: f.value.supplier || undefined })
    }
  } catch (e) { toast.error(e.message) } finally { loading.value = false }
}
onMounted(async () => {
  // UX-V22-01: một danh mục bị từ chối không làm trống các bộ lọc khác; báo rõ danh mục nào không đọc được
  const res = await Promise.allSettled([
    // UX-V7-02: chỉ kho dùng được (bỏ kho con Biệt trữ / Chờ hủy / Chờ kiểm nhập / Đang chuyển)
    getList('SC Warehouse', { fields: ['name'], filters: [['is_group', '=', 0], ['sc_is_usable', '=', 1]], limit: 200 }),
    getList('SC Item Group', { fields: ['name'], limit: 200 }),
    getList('SC Supplier', { fields: ['name', 'supplier_name'], filters: [['sc_supplier_status', '=', 'Đã duyệt']], limit: 500 }),
  ])
  ;[warehouses.value, groups.value, suppliers.value] = res.map(r => (r.status === 'fulfilled' ? r.value : []))
  const denied = ['Kho', 'Nhóm vật tư', 'Nhà cung cấp'].filter((_, i) => res[i].status === 'rejected')
  if (denied.length) toast.error(`Tài khoản chưa được đọc danh mục: ${denied.join(', ')} — báo quản trị hệ thống.`)
  load()
})
watch(tab, () => { router.replace({ query: tab.value === 'late' ? { tab: 'late' } : {} }); load() })

const picked = computed(() => rows.value.filter((r) => r.pick))
// Xem trước: số PO sẽ tạo (BR01: không gộp khác NCC hoặc khác kho nhận)
const preview = computed(() => {
  const m = new Map()
  for (const r of picked.value) {
    const k = `${r.chosen || '?'}|${r.warehouse}`
    const g = m.get(k) || { supplier: r.chosen, warehouse: r.warehouse, items: new Set(), lines: 0 }
    g.items.add(r.item); g.lines++; m.set(k, g)
  }
  return [...m.values()]
})
const allPicked = computed({
  get: () => rows.value.length > 0 && rows.value.every((r) => r.pick),
  set: (v) => rows.value.forEach((r) => { r.pick = v }),
})
const supName = (s) => suppliers.value.find((x) => x.name === s)?.supplier_name || s

// UX-V7-01: kết quả từng đơn hiện cố định trên trang (không phải toast tự tắt); đơn lỗi không chặn đơn khác
const outcome = ref(null)
async function makePOs() {
  if (picked.value.some((r) => !r.chosen)) return toast.error('Có dòng chưa chọn NCC')
  busy.value = true
  outcome.value = null
  try {
    const res = await call('supplycore.utils.po_dispatch.make_pos', {
      lines: JSON.stringify(picked.value.map((r) => ({ mr_item: r.mr_item, qty: r.qtyToOrder, supplier: r.chosen,
        fc: r.chosen === r.supplier ? r.fc : undefined }))),
      partial: 1,
    })
    outcome.value = res
    if (res.created.length) toast.success(`Đã tạo ${res.created.length} đơn hàng nháp`)
    // UX-R5-G1-03: đơn có ghi chú (thiếu nguồn mua, vật tư ngoài nhóm hàng NCC…) thì ở lại trang kết quả để đọc ghi chú
    const notes1 = res.created.length === 1 ? (res.notes?.[res.created[0]] || []) : []
    if (notes1.length) toast.warning(`Đơn ${res.created[0]}: ${notes1.join(' · ')}`)
    if (res.created.length === 1 && !res.errors.length && !notes1.length) return router.push(`/doc/SC Purchase Order/${res.created[0]}`)
    load()
  } catch (e) { toast.error(e.message) } finally { busy.value = false }
}
</script>

<template>
  <div>
    <PageHeader title="Gộp yêu cầu vật tư" icon="layers"
      subtitle="Dòng đề nghị đã duyệt chưa đặt hàng. Chọn dòng, kiểm tra NCC gợi ý rồi tạo PO: mỗi NCC và kho nhận một đơn, cùng vật tư được cộng dồn.">
      <template #actions><button class="sc-btn-secondary text-sm" @click="load"><Icon name="rotate-cw" :size="14" /> Tải lại</button></template>
    </PageHeader>

    <div class="flex gap-2 mb-4">
      <button :class="tab === 'merge' ? 'sc-btn-primary' : 'sc-btn-secondary'" class="text-sm" @click="tab = 'merge'">Dòng chờ đặt</button>
      <button :class="tab === 'late' ? 'sc-btn-primary' : 'sc-btn-secondary'" class="text-sm" @click="tab = 'late'">Đơn hàng chưa giao đúng hẹn</button>
    </div>

    <div class="sc-card p-4 mb-4 flex flex-wrap gap-3 items-end">
      <label v-if="tab === 'merge'" class="text-sm">Kho nhận
        <select v-model="f.warehouse" class="sc-input block min-w-[200px]" @change="load"><option value="">Tất cả</option>
          <option v-for="w in warehouses" :key="w.name" :value="w.name">{{ w.name }}</option></select></label>
      <label v-if="tab === 'merge'" class="text-sm">Nhóm vật tư
        <select v-model="f.item_group" class="sc-input block min-w-[180px]" @change="load"><option value="">Tất cả</option>
          <option v-for="g in groups" :key="g.name" :value="g.name">{{ g.name }}</option></select></label>
      <label class="text-sm">NCC
        <select v-model="f.supplier" class="sc-input block min-w-[220px]" @change="load"><option value="">Tất cả</option>
          <option v-for="s in suppliers" :key="s.name" :value="s.name">{{ s.supplier_name }}</option></select></label>
    </div>

    <template v-if="tab === 'merge'">
      <div class="sc-card overflow-x-auto">
        <table class="sc-table w-full text-sm">
          <thead><tr><th><input v-model="allPicked" type="checkbox" /></th><th>Yêu cầu vật tư</th><th>Khoa / kho</th><th>Vật tư</th>
            <th class="text-right">SL yêu cầu</th><th class="text-right">Đã đặt</th><th class="text-right">Đặt lần này</th><th>Cần ngày</th><th>NCC</th><th>HĐ gợi ý</th><th class="text-right">HĐ còn</th></tr></thead>
          <tbody>
            <tr v-if="loading"><td colspan="11" class="text-center py-6 text-sc-text-muted">Đang tải…</td></tr>
            <tr v-else-if="!rows.length"><td colspan="11" class="text-center py-6 text-sc-text-muted">Không có dòng đề nghị chờ đặt</td></tr>
            <tr v-for="r in rows" :key="r.mr_item" :class="r.pick ? 'bg-sc-primary/5' : ''">
              <td><input v-model="r.pick" type="checkbox" /></td>
              <td><a class="font-mono text-xs text-sc-primary hover:underline cursor-pointer" @click="router.push(`/doc/SC Material Request/${r.material_request}`)">{{ r.material_request }}</a></td>
              <td>{{ r.department || '—' }}<div class="text-xs text-sc-text-muted">{{ r.warehouse }}</div></td>
              <td><span class="font-mono text-xs">{{ r.item }}</span> {{ r.item_name }}
                <div v-for="n in r.notes || []" :key="n" class="text-xs text-amber-700">{{ n }}</div></td>
              <td class="text-right">{{ fmtNumber(r.qty) }} {{ r.uom }}</td>
              <td class="text-right">{{ fmtNumber(r.ordered_qty) }}</td>
              <td class="text-right"><input v-model.number="r.qtyToOrder" type="number" min="0" :max="r.remaining_qty" step="any" class="sc-input w-24 text-right" /></td>
              <td>{{ fmtDate(r.schedule_date) }}</td>
              <td><select v-model="r.chosen" class="sc-input min-w-[180px]"><option value="">— chọn —</option>
                <option v-for="s in suppliers" :key="s.name" :value="s.name">{{ s.supplier_name }}</option></select></td>
              <td class="font-mono text-xs">{{ r.chosen === r.supplier ? (r.fc || '—') : '—' }}</td>
              <td class="text-right">{{ r.chosen === r.supplier && r.fc_remaining != null ? fmtNumber(r.fc_remaining) : '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="outcome" class="sc-card p-4 mt-4 space-y-2 text-sm">
        <div class="flex items-center"><b class="flex-1">Kết quả tạo đơn</b>
          <button class="sc-btn-ghost text-xs" @click="outcome = null">Đóng</button></div>
        <div v-for="n in outcome.created" :key="n" class="border-l-4 border-green-500 pl-3">
          <a class="font-mono text-sc-primary hover:underline cursor-pointer" @click="router.push(`/doc/SC Purchase Order/${n}`)">{{ n }}</a> — đã tạo nháp
          <div v-for="m in outcome.notes?.[n] || []" :key="m" class="text-xs text-sc-text-muted">{{ vnNumbers(m) }}</div>
        </div>
        <div v-for="e in outcome.errors" :key="e.supplier + e.warehouse" class="border-l-4 border-red-500 pl-3">
          <b>{{ e.supplier_name }}</b> · {{ e.warehouse }} — không tạo được ({{ e.items.join(', ') }})
          <div class="text-red-700">{{ vnNumbers(e.message) }}</div>
          <div v-for="m in e.notes || []" :key="m" class="text-xs text-sc-text-muted">{{ vnNumbers(m) }}</div>
        </div>
      </div>
      <!-- UX-V81-02: chừa chỗ bên phải cho nút nổi Trợ lý AI để nút Tạo PO không bị che -->
      <div v-if="picked.length" class="sc-card p-4 mt-4 flex flex-wrap items-center gap-4 sticky bottom-2" style="margin-right: 170px">
        <div class="text-sm flex-1">Đã chọn <b>{{ picked.length }}</b> dòng → sẽ tạo <b>{{ preview.length }}</b> đơn hàng:
          <span v-for="g in preview" :key="g.supplier + g.warehouse" class="sc-badge-info ml-1">{{ supName(g.supplier) || '?' }} · {{ g.warehouse }} ({{ g.items.size }} VT)</span></div>
        <button class="sc-btn-primary" :disabled="busy" @click="makePOs"><Icon name="shopping-cart" :size="14" /> Tạo PO</button>
      </div>
    </template>

    <div v-else class="sc-card overflow-x-auto">
      <table class="sc-table w-full text-sm">
        <thead><tr><th>Đơn hàng</th><th>NCC</th><th>Vật tư</th><th class="text-right">Đặt</th><th class="text-right">NCC xác nhận</th>
          <th class="text-right">Đã nhận</th><th>Hẹn giao</th><th class="text-right">Trễ (ngày)</th><th>Phản hồi</th></tr></thead>
        <tbody>
          <tr v-if="loading"><td colspan="9" class="text-center py-6 text-sc-text-muted">Đang tải…</td></tr>
          <tr v-else-if="!late.length"><td colspan="9" class="text-center py-6 text-sc-text-muted">Không có đơn trễ hẹn</td></tr>
          <tr v-for="r in late" :key="r.po + r.item">
            <td><a class="font-mono text-xs text-sc-primary hover:underline cursor-pointer" @click="router.push(`/doc/SC Purchase Order/${r.po}`)">{{ r.po }}</a></td>
            <td>{{ r.supplier_name || r.supplier }}</td>
            <td><span class="font-mono text-xs">{{ r.item }}</span> {{ r.item_name }}</td>
            <td class="text-right">{{ fmtNumber(r.qty) }}</td><td class="text-right">{{ r.confirmed_qty ? fmtNumber(r.confirmed_qty) : '—' }}</td>
            <td class="text-right">{{ fmtNumber(r.received_qty) }}</td><td>{{ fmtDate(r.due_date) }}</td>
            <td class="text-right font-semibold text-red-700">{{ r.days_late }}</td><td>{{ r.supplier_ack || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
