<script setup>
// F28 — Hàng chuyển đến chờ nhận: bên nhận kiểm, nhập số thực nhận / hỏng → xác nhận (hàng từ kho Đang chuyển vào kho nhận).
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtNumber } from '../utils'

const router = useRouter()
const toast = useToastStore()
const rows = ref([])
const loading = ref(false)
async function load() {
  loading.value = true
  try { rows.value = await call('supplycore.utils.transfer_receipt.waiting_list') }
  catch (e) { toast.error(e.message) } finally { loading.value = false }
}
onMounted(load)
async function receive(r) {
  try {
    const name = await call('supplycore.utils.transfer_receipt.make_receipt', { transfer: r.name })
    router.push(`/doc/SC Transfer Receipt/${name}`)
  } catch (e) { toast.error(e.message) }
}
</script>

<template>
  <div>
    <PageHeader title="Hàng chuyển đến chờ nhận" icon="check"
      subtitle="Hàng đang ở kho Đang chuyển, chưa tính khả dụng cho bên nào. Kiểm hàng, nhập số thực nhận và hỏng rồi xác nhận.">
      <template #actions><button class="sc-btn-secondary text-sm" @click="load"><Icon name="rotate-cw" :size="14" /> Tải lại</button></template>
    </PageHeader>
    <div class="sc-card overflow-x-auto">
      <table class="sc-table w-full">
        <thead><tr><th>Phiếu chuyển</th><th>Kho xuất</th><th>Kho nhận</th><th class="text-right">SL</th><th>Đã gửi</th><th></th></tr></thead>
        <tbody>
          <tr v-if="loading"><td colspan="6" class="text-center py-6 text-sc-text-muted">Đang tải…</td></tr>
          <tr v-else-if="!rows.length"><td colspan="6" class="text-center py-6 text-sc-text-muted">Không có hàng chờ nhận</td></tr>
          <tr v-for="r in rows" :key="r.name">
            <td class="font-mono text-xs text-sc-royal cursor-pointer" @click="router.push(`/doc/SC Transfer Request/${r.name}`)">{{ r.name }}</td>
            <td>{{ r.from_warehouse }}</td><td>{{ r.to_warehouse }}</td><td class="text-right">{{ fmtNumber(r.total_qty) }}</td>
            <td :class="r.hours >= 72 ? 'text-sc-critical font-semibold' : r.hours >= 24 ? 'text-amber-600' : ''">{{ r.hours }} giờ trước</td>
            <td><button class="sc-btn-primary text-xs" @click="receive(r)"><Icon name="check" :size="12" /> Nhận hàng</button></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
