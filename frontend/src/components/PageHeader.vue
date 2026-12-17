<script setup>
import { computed } from 'vue'
import Icon from './Icon.vue'

const props = defineProps({
  title:    String,
  subtitle: String,
  icon:     String,
  code:     String,
  sticky:   Boolean,  // UX-V26-03: ghim thanh tiêu đề + nút khi cuộn form dài
})
// U-04: không hiện mã kỹ thuật (SC PURCHASE ORDER, SCR-13, UC-26, M10…) — chỉ nhãn tiếng Việt
// U-07: tiêu đề xuống dòng theo từ nhưng không cắt ngang số chứng từ (SC-PR-2026-01363)
const titleParts = computed(() => String(props.title || '').split(/(\b[A-Z]{2,}(?:-[A-Z0-9]+)+\b)/).filter(Boolean)
  .map(t => ({ t, code: /^[A-Z]{2,}(?:-[A-Z0-9]+)+$/.test(t) })))
const shownCode = computed(() => (props.code && /[^\x00-\x7F]/.test(props.code)) ? props.code : '')
</script>

<template>
  <div class="sc-rise flex flex-col sm:flex-row sm:flex-wrap sm:items-start gap-3 sm:gap-4 mb-6 pb-5 border-b border-sc-border"
    :class="{ 'sc-head-sticky': sticky }">
    <!-- UX-T03: tiêu đề giữ tối thiểu ~22rem; không đủ chỗ thì nhóm nút xuống dòng thay vì bóp tiêu đề -->
    <div class="flex items-start gap-3 sm:gap-4 flex-1 min-w-0 sm:min-w-[22rem]">
      <div v-if="icon"
        class="h-11 w-11 sm:h-12 sm:w-12 rounded-xl bg-gradient-to-br from-sc-royal to-sc-navy
               text-white flex items-center justify-center shadow-sc-md flex-shrink-0">
        <Icon :name="icon" :size="24" :stroke-width="1.7" />
      </div>

      <div class="flex-1 min-w-0">
        <div v-if="shownCode" class="mb-1">
          <span class="font-mono text-[10.5px] font-bold tracking-wide uppercase
            text-sc-royal bg-sc-royal-50 rounded px-1.5 py-0.5">{{ shownCode }}</span>
        </div>
        <h1 class="text-lg sm:text-xl md:text-2xl font-bold text-sc-navy leading-tight break-words" :title="title"><template
          v-for="(p, i) in titleParts" :key="i"><span v-if="p.code" class="whitespace-nowrap">{{ p.t }}</span><template v-else>{{ p.t }}</template></template></h1>
        <p v-if="subtitle" class="text-[13px] text-sc-text-muted mt-1">{{ subtitle }}</p>
      </div>
    </div>

    <div class="flex items-center gap-2 flex-wrap sc-no-print sm:ml-auto">
      <slot name="actions" />
    </div>
  </div>
</template>

<style scoped>
.sc-head-sticky { position: sticky; top: 52px; z-index: 20; background: rgb(var(--c-bg, 255 255 255)); padding-top: 10px; }
@media print { .sc-head-sticky { position: static; } }
</style>
