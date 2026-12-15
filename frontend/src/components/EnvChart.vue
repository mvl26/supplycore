<script setup>
// F25 — Biểu đồ đường 30 ngày của một đại lượng (nhiệt độ hoặc độ ẩm), dải ngưỡng nền, điểm ngoài ngưỡng có nhãn.
import { computed, ref } from 'vue'

const props = defineProps({
  rows: { type: Array, default: () => [] }, // [{reading_time, value, out_of_range}]
  lo: Number, hi: Number, unit: String, title: String,
})
const W = 720, H = 200, PL = 40, PR = 12, PT = 12, PB = 24
const hover = ref(null)
const pts = computed(() => props.rows.filter((r) => r.value !== null && r.value !== undefined))
const t0 = computed(() => pts.value.length ? new Date(pts.value[0].reading_time).getTime() : 0)
const t1 = computed(() => pts.value.length ? new Date(pts.value[pts.value.length - 1].reading_time).getTime() : 1)
const yr = computed(() => {
  const vals = pts.value.map((p) => p.value).concat([props.lo, props.hi].filter((v) => v !== null && v !== undefined))
  if (!vals.length) return [0, 1]
  let a = Math.min(...vals), b = Math.max(...vals)
  const pad = Math.max(1, (b - a) * 0.1); return [Math.floor(a - pad), Math.ceil(b + pad)]
})
const has = (v) => v !== null && v !== undefined
const band = computed(() => has(props.lo) || has(props.hi)
  ? [has(props.lo) ? props.lo : yr.value[0], has(props.hi) ? props.hi : yr.value[1]] : null)
const x = (t) => PL + ((new Date(t).getTime() - t0.value) / Math.max(1, t1.value - t0.value)) * (W - PL - PR)
const y = (v) => PT + (1 - (v - yr.value[0]) / (yr.value[1] - yr.value[0])) * (H - PT - PB)
const path = computed(() => pts.value.map((p, i) => `${i ? 'L' : 'M'}${x(p.reading_time).toFixed(1)},${y(p.value).toFixed(1)}`).join(''))
const ticks = computed(() => { const [a, b] = yr.value; const s = Math.max(1, Math.round((b - a) / 4)); const o = []; for (let v = a; v <= b; v += s) o.push(v); return o })
const fmt = (t) => new Date(t).toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
function onMove(e) {
  if (!pts.value.length) return
  const r = e.currentTarget.getBoundingClientRect(); const mx = (e.clientX - r.left) * (W / r.width)
  let best = pts.value[0]
  for (const p of pts.value) if (Math.abs(x(p.reading_time) - mx) < Math.abs(x(best.reading_time) - mx)) best = p
  hover.value = best
}
</script>

<template>
  <div>
    <div class="text-sm font-medium text-sc-navy mb-1">{{ title }}</div>
    <div v-if="!pts.length" class="text-sm text-sc-text-muted py-6 text-center">Chưa có số liệu</div>
    <div v-else class="relative">
      <svg :viewBox="`0 0 ${W} ${H}`" class="w-full h-auto" role="img" :aria-label="title" @mousemove="onMove" @mouseleave="hover = null">
        <rect v-if="band" :x="PL" :width="W - PL - PR" :y="y(band[1])" :height="Math.max(0, y(band[0]) - y(band[1]))"
          fill="#94a3b8" opacity="0.15" />
        <g class="text-slate-400">
          <line v-for="v in ticks" :key="v" :x1="PL" :x2="W - PR" :y1="y(v)" :y2="y(v)" stroke="currentColor" stroke-width="0.5" opacity="0.4" />
          <text v-for="v in ticks" :key="'t' + v" :x="PL - 6" :y="y(v) + 3" text-anchor="end" font-size="10" fill="currentColor">{{ v }}</text>
        </g>
        <text :x="PL" :y="H - 6" font-size="10" class="fill-slate-500">{{ fmt(pts[0].reading_time) }}</text>
        <text :x="W - PR" :y="H - 6" font-size="10" text-anchor="end" class="fill-slate-500">{{ fmt(pts[pts.length - 1].reading_time) }}</text>
        <path :d="path" fill="none" stroke="#0f766e" stroke-width="2" stroke-linejoin="round" />
        <g v-for="p in pts.filter((q) => q.out_of_range)" :key="p.reading_time">
          <circle :cx="x(p.reading_time)" :cy="y(p.value)" r="4.5" fill="#dc2626" stroke="white" stroke-width="2" />
        </g>
        <g v-if="hover">
          <line :x1="x(hover.reading_time)" :x2="x(hover.reading_time)" :y1="PT" :y2="H - PB" stroke="#94a3b8" stroke-width="1" />
          <circle :cx="x(hover.reading_time)" :cy="y(hover.value)" r="4" fill="white" stroke="#0f766e" stroke-width="2" />
        </g>
      </svg>
      <div v-if="hover" class="absolute top-0 right-0 sc-card px-2 py-1 text-xs shadow">
        {{ fmt(hover.reading_time) }} · <b>{{ hover.value }} {{ unit }}</b>
        <span v-if="hover.out_of_range" class="text-red-700"> ⚠ ngoài ngưỡng</span>
      </div>
      <div class="text-xs text-sc-text-muted mt-1">Dải xám: ngưỡng cho phép · <span class="text-red-700">●</span> lần đo ngoài ngưỡng</div>
    </div>
  </div>
</template>
