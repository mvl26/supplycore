<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import Modal from './Modal.vue'
import Icon from './Icon.vue'
import { useConfirmStore } from '../stores/confirm'

const c = useConfirmStore()
const box = ref(null)
const short = computed(() => c.opts.reasonLabel && c.reason.trim().length < (c.opts.reasonMin ?? 5))
watch(() => c.open, (v) => { if (v && c.opts.reasonLabel) nextTick(() => box.value?.focus()) })
</script>

<template>
  <Modal :open="c.open" :title="c.opts.title || 'Xác nhận'" size="sm" @close="c.dismiss()">
    <div class="space-y-3 text-sm">
      <p v-if="c.opts.message" class="text-sc-text whitespace-pre-line">{{ c.opts.message }}</p>
      <div v-if="c.opts.details?.length" :class="['rounded-md p-3 border', c.opts.danger ? 'bg-red-50 border-red-200' : 'bg-sc-bg border-sc-border']">
        <div class="text-xs font-semibold mb-1" :class="c.opts.danger ? 'text-sc-danger' : 'text-sc-text-muted'">
          <Icon name="alert-triangle" :size="13" /> Điều sẽ xảy ra
        </div>
        <ul class="list-disc pl-5 space-y-0.5">
          <li v-for="(d, i) in c.opts.details" :key="i">{{ d }}</li>
        </ul>
      </div>
      <label v-if="c.opts.reasonLabel" class="block">
        <span class="sc-label">{{ c.opts.reasonLabel }} <span class="text-sc-danger">*</span></span>
        <textarea ref="box" v-model="c.reason" rows="3" class="sc-input" :placeholder="c.opts.reasonPlaceholder || ''"
          @keydown.ctrl.enter="c.accept()"></textarea>
        <span v-if="short && c.reason" class="text-xs text-sc-text-muted">Ít nhất {{ c.opts.reasonMin ?? 5 }} ký tự</span>
      </label>
    </div>
    <template #footer>
      <button type="button" class="sc-btn-secondary text-sm" @click="c.dismiss()">{{ c.opts.cancelText }}</button>
      <button type="button" :disabled="short" @click="c.accept()"
        :class="[c.opts.danger ? 'bg-sc-danger hover:bg-red-700 text-white px-4 py-2 rounded-md font-medium text-sm' : 'sc-btn-primary text-sm', 'disabled:opacity-50']">
        {{ c.opts.confirmText }}
      </button>
    </template>
  </Modal>
</template>
