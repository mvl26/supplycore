<script setup>
import { csvSafe } from '../utils.js'
import { fmtVND, userFullName } from '@/utils'
import { computed, ref } from 'vue'
import { runDocMethod } from '../api'
import { useToastStore } from '../stores/toast'
import Modal from './Modal.vue'
import Icon from './Icon.vue'
import { fmtNumber, fmtDate } from '../utils'

const props = defineProps({
  doc: Object,        // SC Inventory Count Sheet
  doctype: String,
})
const toast = useToastStore()
const printOpen = ref(false)
const printData = ref(null)

const items = computed(() => props.doc?.items || [])
// F26-BR01: đếm mù — tồn sổ chưa mở, không tính lệch ở client
const blind = computed(() => Number(props.doc?.blind_active) === 1)

const stats = computed(() => {
  const r = items.value
  let counted = 0, mismatch = 0, recount = 0, recounted2 = 0, recounted3 = 0
  let totalSysQty = 0, totalActualQty = 0, totalVarianceQty = 0, totalVarianceValue = 0
  for (const x of r) {
    const s = Number(x.system_qty || 0)
    // UX-V40-02: số chốt cuối (đếm lại / lần 3) khi đã có — khớp chênh lệch và phiếu điều chỉnh
    // UX-V71-03: lần 3 tính khi có số (nhập qua form không ghi counted_by_3), giống máy chủ
    const a = Number(x.final_qty) || Number(x.third_count_qty) || ((x.counted_by_2 || Number(x.recount_actual_qty)) && Number(x.recount_actual_qty)) || Number(x.actual_qty || 0)
    const isCounted = Number(x.is_counted) === 1
    if (isCounted) counted++
    if (isCounted && a !== s && !blind.value) {
      mismatch++
      totalVarianceQty += (a - s)
      totalVarianceValue += Math.round((a - s) * Number(x.valuation_rate || 0))  // UX-R5-G2-04: tròn đồng như variance_value phía máy chủ
    }
    // UX-V72-04: cờ "Đếm lại" tắt sau khi người khác đếm lần 2 → dòng "cần đếm lại" = còn cờ HOẶC đã có người đếm lần 2 / lần 3
    const done2 = !!x.counted_by_2, done3 = Number(x.third_count_qty) > 0 || !!x.counted_by_3
    if (x.needs_recount || done2 || done3) recount++
    if (done2) recounted2++
    if (done3) recounted3++
    totalSysQty += s
    totalActualQty += a
  }
  return { total: r.length, counted, mismatch, recount, recounted2, recounted3,
           totalSysQty, totalActualQty, totalVarianceQty, totalVarianceValue }
})

const isReady = computed(() => {
  // Sẵn sàng make SR: tất cả items đã đếm + items cần đếm lại đã có recount
  if (stats.value.total === 0) return false
  if (stats.value.counted < stats.value.total) return false
  if (stats.value.recount > stats.value.recounted2) return false
  return true
})

async function openPrintSheet() {
  try {
    const r = await runDocMethod(props.doctype, props.doc.name,
      'get_count_sheet_print_data', { hide_system_qty: 1 })
    printData.value = r?.message ?? r
    printOpen.value = true
  } catch (e) {
    toast.error(`Lỗi: ${e.message}`)
  }
}

function downloadCsv() {
  const rows = items.value
  if (!rows.length) return
  const keys = ['item', 'item_name', 'batch', 'bin_codes', 'uom', 'system_qty', 'actual_qty', 'difference', 'variance_pct']  // UX-R9-G2-08: mã ô
  // UX-R7-G2-06: tiêu đề cột tiếng Việt (trước đây là tên trường tiếng Anh)
  const heads = ['Mã vật tư', 'Tên vật tư', 'Lô', 'Vị trí kệ', 'ĐVT', 'SL sổ sách', 'SL thực tế', 'Chênh lệch', '% chênh lệch']
  // UX-R10-G2-06: "SL thực tế" = số chốt cuối (lần 3 > lần 2 > lần 1, như tổng quan và phiếu điều chỉnh);
  // chênh lệch / % tính lại từ số chốt, % làm tròn 2 số kiểu Việt (-9,09)
  const finalOf = (x) => Number(x.final_qty) || Number(x.third_count_qty) ||
    ((x.counted_by_2 || Number(x.recount_actual_qty)) && Number(x.recount_actual_qty)) || Number(x.actual_qty || 0)
  const viNum = (n, d) => Number(n).toLocaleString('vi-VN', { minimumFractionDigits: 0, maximumFractionDigits: d, useGrouping: false })
  const out = (r) => {
    const counted = Number(r.is_counted) === 1 || Number(r.third_count_qty) || Number(r.recount_actual_qty) || Number(r.actual_qty)
    const sysKnown = r.system_qty != null && !blind.value
    const a = counted ? finalOf(r) : null
    const s = Number(r.system_qty || 0)
    const diff = (a != null && sysKnown) ? a - s : null
    const pct = diff == null ? null : (s > 0 ? diff / s * 100 : (diff ? (diff > 0 ? 100 : -100) : 0))
    return { ...r, actual_qty: a == null ? null : viNum(a, 3), difference: diff == null ? null : viNum(diff, 3),
             system_qty: sysKnown ? viNum(s, 3) : null, variance_pct: pct == null ? null : viNum(Math.round(pct * 100) / 100, 2) }
  }
  const csv = [
    heads.join(','),
    ...rows.map(out).map(r => keys.map(k => {
      const v = r[k]
      if (v == null) return ''
      const s = String(csvSafe(v)).replace(/"/g, '""')  // UX-V31-D19-01
      return /[",\n]/.test(s) ? `"${s}"` : s
    }).join(','))
  ].join('\n')
  const blob = new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `${props.doc.name}-count-sheet.csv`
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

function printNow() {
  window.print()
}

// UX-V47-07: ghi đủ số như các ô khác trên trang
const fmtVal = (v) => fmtVND(Math.round(Number(v) || 0))  // UX-R5-G2-04
</script>

<template>
  <div v-if="doc && items.length" class="sc-card p-5 mb-4">
    <div class="flex items-center justify-between mb-3">
      <h3 class="font-semibold text-sc-navy flex items-center gap-2">
        <Icon name="bar-chart" :size="18" /> Tổng quan kiểm kê
      </h3>
      <div class="flex gap-2">
        <button @click="openPrintSheet" class="sc-btn-secondary text-sm" title="Xem dữ liệu phiếu (ẩn SL hệ thống)">
          <Icon name="printer" :size="14" /> Phiếu đếm
        </button>
        <button @click="downloadCsv" class="sc-btn-secondary text-sm" title="Xuất CSV">
          <Icon name="download" :size="14" /> CSV
        </button>
      </div>
    </div>

    <div class="grid grid-cols-2 md:grid-cols-5 gap-3">
      <div class="border rounded p-3">
        <div class="text-xs text-sc-text-muted">Tổng số mặt hàng</div>
        <div class="text-2xl font-bold font-mono">{{ stats.total }}</div>
      </div>
      <div class="border rounded p-3"
        :class="stats.counted === stats.total ? 'border-green-300 bg-green-50' : 'border-amber-300 bg-amber-50'">
        <div class="text-xs text-sc-text-muted">Đã đếm</div>
        <div class="text-2xl font-bold font-mono"
          :class="stats.counted === stats.total ? 'text-green-700' : 'text-amber-700'">
          {{ stats.counted }} / {{ stats.total }}
        </div>
      </div>
      <div class="border rounded p-3"
        :class="stats.mismatch > 0 ? 'border-red-300 bg-red-50' : 'border-green-300 bg-green-50'">
        <div class="text-xs text-sc-text-muted">Số mặt hàng lệch</div>
        <div class="text-2xl font-bold font-mono"
          :class="stats.mismatch > 0 ? 'text-red-700' : 'text-green-700'">
          {{ blind ? '—' : stats.mismatch }}
        </div>
      </div>
      <div class="border rounded p-3"
        :class="stats.recount > stats.recounted2 ? 'border-amber-300 bg-amber-50' : ''">
        <!-- UX-V37-08: số dòng phải đếm lại; chỉ tô vàng khi còn dòng chưa đếm lại -->
        <!-- UX-V56-08: cùng nghĩa với cột "Chờ đếm lại" của đợt — số dòng còn chờ; dưới ghi đã đếm lại bao nhiêu -->
        <div class="text-xs text-sc-text-muted">Chờ đếm lại</div>
        <div class="text-2xl font-bold font-mono"
          :class="stats.recount > stats.recounted2 ? 'text-amber-700' : ''">
          {{ Math.max(0, stats.recount - stats.recounted2) }}
        </div>
        <div v-if="stats.recount > 0" class="text-xs">
          Đã đếm lại {{ stats.recounted2 }}/{{ stats.recount }} · lần 3: <strong>{{ stats.recounted3 }}</strong>
        </div>
      </div>
      <div class="border rounded p-3"
        :class="stats.totalVarianceValue < 0 ? 'border-red-300 bg-red-50' : (stats.totalVarianceValue > 0 ? 'border-blue-300 bg-blue-50' : '')">
        <div class="text-xs text-sc-text-muted">Tổng lệch giá trị</div>
        <div class="text-xl font-bold font-mono"
          :class="stats.totalVarianceValue < 0 ? 'text-red-700' : (stats.totalVarianceValue > 0 ? 'text-blue-700' : '')">
          <template v-if="blind">—</template>
          <template v-else>{{ stats.totalVarianceValue >= 0 ? '+' : '' }}{{ fmtVal(stats.totalVarianceValue) }}</template>
        </div>
        <div v-if="blind" class="text-xs">Đếm mù — mở khi chốt đếm</div>
      </div>
    </div>

    <!-- Workflow hint (UX-V59-06: phiếu đã hủy không nhắc đếm) -->
    <div v-if="doc.docstatus === 0 && doc.status !== 'Cancelled'" class="mt-4 text-sm">
      <div v-if="stats.counted === 0"
        class="bg-blue-50 border-l-4 border-blue-400 p-3 rounded">
        <!-- UX-V34-15: đã có vật tư (vd phiếu sinh từ đợt kiểm kê) thì chỉ nhắc nhập SL đếm -->
        <Icon name="info" :size="16" /> <strong>Bước 1:</strong>
        <template v-if="(doc.items || []).length">Nhập SL đếm vào bảng nhập nhanh bên dưới.</template>
        <template v-else>Bấm <em>"Nạp vật tư theo phạm vi"</em> để tải danh sách vật tư, rồi nhập SL đếm vào bảng dưới.</template>
      </div>
      <div v-else-if="!isReady"
        class="bg-amber-50 border-l-4 border-amber-400 p-3 rounded">
        <Icon name="clock" :size="16" /> <strong>Đang đếm:</strong>
        <span v-if="stats.counted < stats.total">
          Còn <strong>{{ stats.total - stats.counted }}</strong> mặt hàng chưa đếm.
        </span>
        <span v-if="stats.recount > stats.recounted2">
          Còn <strong>{{ stats.recount - stats.recounted2 }}</strong> mặt hàng cần đếm lại lần 2.
        </span>
      </div>
      <div v-else class="bg-green-50 border-l-4 border-green-400 p-3 rounded">
        <template v-if="doc.campaign"><Icon name="check" :size="16" /> <strong>Đã đếm xong</strong> — quản lý kho bấm <em>"Chốt đếm"</em> trên đợt kiểm kê {{ doc.campaign }}.</template>
        <template v-else><Icon name="check" :size="16" /> <strong>Đã đếm xong</strong> — Ghi sổ phiếu rồi bấm <em>"Tạo phiếu điều chỉnh tồn"</em> nếu có chênh lệch.</template>
      </div>
    </div>
    <div v-else-if="doc.docstatus === 1 && doc.status === 'Counted' && !doc.stock_reconciliation"
      class="mt-4 bg-green-50 border-l-4 border-green-400 p-3 rounded text-sm">
      <Icon name="check" :size="16" /> <strong>Phiếu đã ghi sổ</strong> —
      <template v-if="doc.campaign">phiếu điều chỉnh tồn do đợt kiểm kê {{ doc.campaign }} tự lập sau khi hội đồng ký biên bản và đợt được duyệt.</template>
      <template v-else>có chênh lệch thì bấm <em>"Tạo phiếu điều chỉnh tồn"</em> để điều chỉnh tồn kho theo kết quả đếm.</template>
    </div>
    <div v-else-if="doc.stock_reconciliation"
      class="mt-4 bg-blue-50 border-l-4 border-blue-400 p-3 rounded text-sm">
      <Icon name="settings" :size="16" /> Phiếu điều chỉnh tồn đã tạo:
      <router-link :to="`/doc/SC Stock Reconciliation/${encodeURIComponent(doc.stock_reconciliation)}`"
        class="text-sc-royal hover:underline font-mono">{{ doc.stock_reconciliation }}</router-link>
    </div>

    <!-- Print modal — hiển thị dạng phiếu để counter staff in/copy -->
    <Modal :open="printOpen" title="Phiếu đếm kiểm kê (ẩn SL hệ thống)" size="lg"
      @close="printOpen = false">
      <div v-if="printData" class="space-y-3 text-sm print:p-6">
        <div class="text-center font-semibold text-base mb-3">
          PHIẾU KIỂM KÊ KHO
          <div class="text-xs text-sc-text-muted font-normal">
            {{ doc.name }} · {{ doc.warehouse }} · {{ fmtDate(doc.count_date) }}
          </div>
        </div>
        <div class="grid grid-cols-2 gap-2 text-xs">
          <div>Người đếm: {{ doc.counted_by ? userFullName(doc.counted_by) : '___________' }}</div>
          <div>Ngày: {{ fmtDate(doc.count_date) }}</div>
        </div>
        <table class="text-xs w-full border-collapse">
          <thead>
            <tr class="bg-sc-bg">
              <th class="border p-1">#</th>
              <th class="border p-1 text-left">Mã VT</th>
              <th class="border p-1 text-left">Tên</th>
              <th class="border p-1 text-left">Lô</th>
              <th class="border p-1 text-left">Vị trí</th>
              <th class="border p-1 text-left">ĐVT</th>
              <th class="border p-1 text-center">SL đếm</th>
              <th class="border p-1 text-center">Ghi chú</th>
            </tr>
          </thead>
          <tbody>
            <!-- UX-R9-G2-08: dùng dòng máy chủ trả (có mã ô ở cột Vị trí) -->
            <tr v-for="(r, i) in (printData.items || printData.rows || items)" :key="i">
              <td class="border p-1 text-center">{{ i + 1 }}</td>
              <td class="border p-1 font-mono">{{ r.item }}</td>
              <td class="border p-1">{{ r.item_name }}</td>
              <td class="border p-1 font-mono">{{ r.batch || '' }}</td>
              <td class="border p-1 font-mono">{{ r.bin_location || '' }}</td>
              <td class="border p-1">{{ r.uom }}</td>
              <td class="border p-1 text-center" style="width: 80px;">_______</td>
              <td class="border p-1" style="width: 100px;"></td>
            </tr>
          </tbody>
        </table>
        <div class="grid grid-cols-2 gap-8 mt-6 text-xs">
          <div>
            <div class="font-semibold">Người đếm</div>
            <div class="border-t mt-12 pt-1 text-center">(Ký và ghi rõ họ tên)</div>
          </div>
          <div>
            <div class="font-semibold">Quản lý chứng kiến</div>
            <div class="border-t mt-12 pt-1 text-center">(Ký và ghi rõ họ tên)</div>
          </div>
        </div>
      </div>
      <template #footer>
        <button @click="printOpen = false" class="sc-btn-secondary text-sm">Đóng</button>
        <button @click="printNow" class="sc-btn-primary text-sm"><Icon name="printer" :size="14" /> In</button>
      </template>
    </Modal>
  </div>
</template>
