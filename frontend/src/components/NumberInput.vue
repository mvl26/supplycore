<script setup>
// U-05: số có dấu "." ngăn nghìn, "," thập phân; không hiện ".0" thừa. Khi đang gõ hiện số thô cho dễ sửa.
import { ref, computed } from 'vue'
import { fmtQty } from '../utils'

const props = defineProps({
  modelValue: { type: [Number, String], default: null },
  integer: Boolean,
  readonly: Boolean,
  required: Boolean,
  inputClass: { type: [String, Array], default: 'sc-input' },
})
const emit = defineEmits(['update:modelValue'])
const focused = ref(false)
const raw = ref('')

const shown = computed(() => {
  if (focused.value) return raw.value
  const v = props.modelValue
  return v === '' || v == null ? '' : fmtQty(v)
})
function onFocus() {
  if (props.readonly) return
  focused.value = true
  const v = props.modelValue
  raw.value = v === '' || v == null ? '' : String(v).replace('.', ',')
}
// UX-R8-G2-07: số kiểu Việt — "," là thập phân; "." nhóm 3 chữ số ("1.000", "12.500.000") là ngăn nghìn,
// còn lại ("2.5" dán từ nơi khác) là thập phân; có cả hai dấu thì dấu đứng sau là thập phân (cùng quy tắc ô tiền)
function parseVnNumber(txt) {
  let s = String(txt).replace(/\s/g, '')
  const neg = s.startsWith('-')
  s = s.replace(/[^\d.,]/g, '')
  if (!s) return neg ? '-' : ''
  if (s.includes('.') && s.includes(',')) {
    const dec = s.lastIndexOf('.') > s.lastIndexOf(',') ? '.' : ','
    s = s.split(dec === '.' ? ',' : '.').join('').replace(dec, '.')
  } else if (s.includes(',')) {
    s = s.replace(/,(?=.*,)/g, '').replace(',', '.')
  } else if (s.includes('.')) {
    s = /^\d{1,3}(\.\d{3})+$/.test(s) ? s.replace(/\./g, '') : s.replace(/\.(?=.*\.)/g, '')
  }
  return (neg ? '-' : '') + s
}
function onInput(e) {
  raw.value = e.target.value
  const s = parseVnNumber(raw.value)
  if (s === '' || s === '-') { emit('update:modelValue', null); return }
  const n = props.integer ? parseInt(s, 10) : Number(s)
  if (!isNaN(n)) emit('update:modelValue', n)
}
</script>

<template>
  <input type="text" :inputmode="integer ? 'numeric' : 'decimal'" :value="shown" :readonly="readonly" :required="required"
    :class="[inputClass, 'text-right', readonly && 'bg-gray-50']"
    @focus="onFocus" @blur="focused = false" @input="onInput" />
</template>
