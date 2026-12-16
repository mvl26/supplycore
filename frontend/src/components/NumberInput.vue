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
function onInput(e) {
  raw.value = e.target.value
  const s = raw.value.replace(/\s/g, '').replace(/\./g, '').replace(',', '.')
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
