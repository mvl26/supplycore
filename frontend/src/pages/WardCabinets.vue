<script setup>
// F29 — Tủ trực tại khoa: tồn so với cơ số (thanh màu), lập phiếu bù đột xuất (E2), phiếu bù đang mở.
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtDateTime } from '../utils'
import { useAccessStore } from '../stores/access'

const router = useRouter()
const toast = useToastStore()
// UX-V32-08: nút Bù tủ chỉ cho vai trò lập được phiếu bù
const _acc = useAccessStore()
const canReplenish = computed(() => !_acc.doctypes?.['SC Cabinet Replenishment'] || _acc.canDoctype('SC Cabinet Replenishment', 'create'))
const cabs = ref([])
const loading = ref(true)
const q = ref('')
const onlyIssues = ref(false)

const STATE = {
  low: { label: 'Dưới tối thiểu', bar: 'bg-red-600', text: 'text-red-700' },
  mid: { label: 'Dưới cơ số', bar: 'bg-amber-500', text: 'text-amber-700' },
  ok: { label: 'Đủ cơ số', bar: 'bg-teal-700', text: 'text-teal-800' },
  over: { label: 'Vượt tối đa', bar: 'bg-sky-700', text: 'text-sky-800' },
}

const shown = computed(() => cabs.value
  .map((c) => ({ ...c, lines: c.lines.filter((l) => !q.value || `${l.item} ${l.item_name}`.toLowerCase().includes(q.value.toLowerCase())) }))
  .filter((c) => !onlyIssues.value || c.low || c.over))

async function load() {
  loading.value = true
  try { cabs.value = await call('supplycore.utils.ward_cabinet.overview') || [] } catch (e) { toast.error(e.message) }
  loading.value = false
}
async function replenish(c) {
  try {
    const name = await call('supplycore.utils.ward_cabinet.make_manual', { cabinet: c.name })
    router.push(`/doc/SC Cabinet Replenishment/${name}`)
  } catch (e) { toast.error(e.message) }
}
const w = (l) => `${Math.min(100, l.max ? (l.current / l.max) * 100 : l.pct)}%`
const mark = (l, v) => `${Math.min(100, l.max ? (v / l.max) * 100 : 0)}%`
onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Tủ trực tại khoa" subtitle="Tồn tủ so với cơ số được duyệt; phiếu bù tạo tự động theo chu kỳ hoặc bù đột xuất khi dưới mức." icon="layers">
      <template #actions>
        <button class="sc-btn-secondary" @click="router.push('/list/SC Cabinet Par Level')"><Icon name="layers" :size="14" /> Cơ số</button>
        <button class="sc-btn-secondary" @click="load"><Icon name="refresh-ccw" :size="14" /> Tải lại</button>
      </template>
    </PageHeader>

    <div class="flex flex-wrap items-center gap-3">
      <input v-model="q" class="sc-input w-72" placeholder="Tìm vật tư…" aria-label="Tìm vật tư" />
      <label class="flex items-center gap-2 text-sm"><input type="checkbox" v-model="onlyIssues" /> Chỉ tủ dưới mức / dư tồn</label>
      <div class="flex items-center gap-3 text-xs text-sc-text-muted ml-auto">
        <span v-for="(s, k) in STATE" :key="k" class="flex items-center gap-1"><span class="inline-block w-3 h-2 rounded-sm" :class="s.bar"></span>{{ s.label }}</span>
        <span class="flex items-center gap-1"><span class="inline-block w-0.5 h-3 bg-slate-800"></span>Cơ số</span>
      </div>
    </div>

    <div v-if="loading" class="sc-card p-6 text-sm text-sc-text-muted">Đang tải…</div>
    <div v-else-if="!shown.length" class="sc-card p-6 text-sm text-sc-text-muted">
      Chưa có tủ trực. Đánh dấu "Là tủ trực tại khoa" trên kho của khoa, chọn kho cấp bù, rồi lập cơ số.
    </div>

    <div v-for="c in shown" :key="c.name" class="sc-card p-4">
      <div class="flex flex-wrap items-start gap-3 mb-3">
        <div>
          <div class="font-semibold text-base">{{ c.name }}</div>
          <div class="text-xs text-sc-text-muted">
            {{ c.department || '—' }} · cấp từ {{ c.sc_supplying_store || '—' }} · {{ c.sc_replenish_cycle || 'Hằng ngày' }}
            · bù lần cuối {{ c.sc_last_replenished ? fmtDateTime(c.sc_last_replenished) : '—' }}
          </div>
        </div>
        <span v-if="c.low" class="sc-badge sc-badge-critical">{{ c.low }} dưới tối thiểu</span>
        <span v-if="c.over" class="sc-badge sc-badge-info">{{ c.over }} vượt tối đa</span>
        <span v-if="!c.par_level" class="sc-badge sc-badge-warning">Chưa có cơ số hiệu lực</span>
        <div class="ml-auto flex gap-2">
          <button v-for="o in c.open" :key="o.name" class="sc-btn-secondary text-xs" @click="router.push(`/doc/SC Cabinet Replenishment/${o.name}`)">
            {{ o.name }} · {{ o.status }}
          </button>
          <button v-if="c.par_level && canReplenish" class="sc-btn-primary text-sm" @click="replenish(c)"><Icon name="plus" :size="14" /> Bù tủ</button>
        </div>
      </div>
      <table v-if="c.lines.length" class="w-full text-sm">
        <thead><tr class="text-left text-xs text-sc-text-muted">
          <th class="py-1 w-[32%]">Vật tư</th><th class="w-[36%]">Tồn / cơ số</th><th class="text-right">Tồn</th><th class="text-right">Cơ số</th>
          <th class="text-right">Min – max</th><th class="text-right">Sắp hết hạn</th></tr></thead>
        <tbody>
          <tr v-for="l in c.lines" :key="l.item" class="border-t border-sc-border">
            <td class="py-1.5"><div class="font-mono text-xs">{{ l.item }}</div><div class="truncate">{{ l.item_name }}</div></td>
            <td>
              <div class="relative h-2.5 rounded bg-slate-100" :title="`${STATE[l.state].label}: ${l.current} / ${l.par} ${l.uom || ''}`">
                <div class="absolute inset-y-0 left-0 rounded" :class="STATE[l.state].bar" :style="{ width: w(l) }"></div>
                <div class="absolute -top-0.5 -bottom-0.5 w-0.5 bg-slate-800" :style="{ left: mark(l, l.par) }"></div>
              </div>
              <div class="text-[11px] mt-0.5" :class="STATE[l.state].text">{{ STATE[l.state].label }} · {{ l.pct }}%</div>
            </td>
            <td class="text-right font-mono">{{ l.current }}</td>
            <td class="text-right font-mono">{{ l.par }}</td>
            <td class="text-right font-mono text-sc-text-muted">{{ l.min }} – {{ l.max }}</td>
            <td class="text-right font-mono" :class="l.near_expiry ? 'text-amber-700 font-semibold' : 'text-sc-text-muted'">{{ l.near_expiry || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
