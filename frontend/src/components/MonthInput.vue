<script setup>
// UX-V13-05: chọn tháng tiếng Việt (ô type="month" của trình duyệt hiện theo ngôn ngữ máy, vd "January 2026")
import { computed } from 'vue'
const props = defineProps({ modelValue: { type: String, default: '' } })
const emit = defineEmits(['update:modelValue'])
const now = new Date()
const parts = computed(() => {
  const m = /^(\d{4})-(\d{2})/.exec(props.modelValue || '')
  return m ? { y: +m[1], m: +m[2] } : { y: now.getFullYear(), m: now.getMonth() + 1 }
})
const years = computed(() => { const c = now.getFullYear(); const s = new Set([c - 3, c - 2, c - 1, c, c + 1, parts.value.y]); return [...s].sort() })
const set = (y, m) => emit('update:modelValue', `${y}-${String(m).padStart(2, '0')}`)
</script>

<template>
  <span class="inline-flex gap-1">
    <select class="sc-input" :value="parts.m" @change="e => set(parts.y, +e.target.value)" aria-label="Tháng">
      <option v-for="m in 12" :key="m" :value="m">Tháng {{ m }}</option>
    </select>
    <select class="sc-input" :value="parts.y" @change="e => set(+e.target.value, parts.m)" aria-label="Năm">
      <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
    </select>
  </span>
</template>
