<script setup>
import { statusLabel } from '../modules'
import Icon from './Icon.vue'
import { fmtCell } from '../utils'
import PeekLink from './PeekLink.vue'  // UX-LINKPEEK

const props = defineProps({
  rows:    { type: Array, default: () => [] },
  columns: { type: Array, required: true }, // [{key, label, type, format, width, align, sortable}]
  loading: Boolean,
  empty:   { type: String, default: 'Chưa có dữ liệu' },
  rowKey:  { type: String, default: 'name' },
  rowClickable: { type: Boolean, default: true },
  sortKey: { type: String, default: '' },     // current sort column key
  sortDir: { type: String, default: 'desc' }, // 'asc' | 'desc'
  linkFor: { type: Function, default: null },  // UX-LINKPEEK: (row, col) → {dt, name} của ô Link (bấm mở xem nhanh) | null
})

const emit = defineEmits(['rowClick', 'sort'])

function fmt(value, col) {
  if (value == null) return ''
  if (col.format) return col.format(value)
  if (col.type === 'badge') {
    const map = col.badgeMap || {}
    const cls = map[value] || 'sc-badge-neutral'
    // QA-BUG-M3-01: truyền col.key để statusLabel pick field-aware label
    // (vd qc_status='Pending' → 'Chờ QC' thay vì 'Chờ duyệt')
    const text = (col.labels && col.labels[value]) || statusLabel(value, col.key) || '—'  // UX-V30-07: nhãn riêng theo loại chứng từ
    // UX-V31-D19-02: không dựng HTML từ giá trị người dùng — template hiển thị {{ text }} (Vue tự escape)
    return { badge: true, cls, text }
  }
  // Cột enum dạng chữ (không badge) → Việt hoá giá trị
  if (col.translate && value !== '') return statusLabel(value, col.key)
  // UX-V30-07: giá trị lựa chọn tiếng Anh còn sót (Routine, In Transit, Bank Transfer…) → nhãn tiếng Việt nếu có
  if (typeof value === 'string' && /^[A-Z][A-Za-z /-]+$/.test(value)) {  // UX-R5-G2-06: cả giá trị có "/" (Expired/Discarded)
    const t = statusLabel(value, col.key)
    if (t && t !== value) return t
  }
  if (typeof value === 'string' && value.startsWith('Dispensing Request ')) return `Theo yêu cầu cấp phát ${value.slice(19)}`
  return fmtCell(value, col)
}

function onHeaderClick(c) {
  if (!c.sortable) return
  let dir = 'asc'
  if (props.sortKey === c.key) dir = props.sortDir === 'asc' ? 'desc' : 'asc'
  emit('sort', { key: c.key, dir })
}
</script>

<template>
  <div class="sc-card overflow-hidden">
    <!-- Loading skeleton -->
    <div v-if="loading" class="p-4 space-y-2.5">
      <div v-for="n in 6" :key="n" class="sc-skeleton h-9 w-full" :style="{ opacity: 1 - n * 0.12 }" />
    </div>

    <!-- Empty -->
    <div v-else-if="!rows.length" class="py-16 flex flex-col items-center gap-3 text-sc-text-muted">
      <div class="h-12 w-12 rounded-xl bg-sc-bg-soft flex items-center justify-center">
        <Icon name="inbox" :size="24" class="text-sc-text-muted/70" />
      </div>
      <span class="text-sm">{{ empty }}</span>
    </div>

    <!-- Table -->
    <div v-else class="overflow-x-auto">
      <table class="sc-table">
        <thead>
          <tr>
            <th v-for="c in columns" :key="c.key"
              :style="c.width ? { width: c.width } : {}"
              :class="[
                c.align === 'right' ? 'text-right' : '',
                c.sortable ? 'cursor-pointer select-none hover:text-sc-navy transition-colors' : '',
              ]"
              @click="onHeaderClick(c)">
              <span class="inline-flex items-center gap-1"
                :class="c.align === 'right' ? 'flex-row-reverse' : ''">
                {{ c.label }}
                <template v-if="c.sortable">
                  <Icon v-if="sortKey === c.key"
                    :name="sortDir === 'asc' ? 'chevron-up' : 'chevron-down'"
                    :size="13" class="text-sc-royal" />
                  <Icon v-else name="chevrons-up-down" :size="13" class="text-sc-border-strong" />
                </template>
              </span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rows" :key="r[rowKey]"
            :class="rowClickable ? 'cursor-pointer' : ''"
            @click="rowClickable && emit('rowClick', r)">
            <td v-for="c in columns" :key="c.key"
:class="[c.align === 'right' ? 'text-right' : '', c.mono ? 'font-mono text-xs' : '',
                (c.mono || c.key === 'name' || ['date', 'datetime', 'int', 'float', 'currency', 'badge'].includes(c.type)) ? 'whitespace-nowrap' : 'min-w-[10rem]']">
              <template v-if="c.type === 'badge'">
                <template v-for="b in [fmt(c.value ? c.value(r) : r[c.key], c)]" :key="'b'">
                  <span v-if="b && b.badge" :class="['sc-badge', b.cls]">{{ b.text }}</span>
                  <span v-else-if="typeof b === 'string'">{{ b }}</span>
                </template>
              </template>
              <template v-else-if="c.type === 'check'">
                <Icon v-if="r[c.key]" name="check" :size="16" class="text-sc-success" />
                <span v-else class="text-sc-border-strong">—</span>
              </template>
              <PeekLink v-else-if="linkFor && c.key !== rowKey && linkFor(r, c)" :doctype="linkFor(r, c).dt" :name="linkFor(r, c).name"
                :label="fmt(c.value ? c.value(r) : r[c.key], c)" />
              <template v-else>
                {{ fmt(c.value ? c.value(r) : r[c.key], c) }}
              </template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
