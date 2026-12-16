<script setup>
// U-05: ô ngày luôn hiện dd/mm/yyyy (ô date gốc của trình duyệt theo ngôn ngữ máy → 12/16/2026).
// Gõ tay "16/12/2026", "16-12-26", "16122026" đều được; nút lịch mở bộ chọn ngày gốc.
import { ref, watch, computed } from 'vue'
import Icon from './Icon.vue'

const props = defineProps({
  modelValue: { type: String, default: '' },
  withTime: Boolean,
  readonly: Boolean,
  required: Boolean,
  inputClass: { type: [String, Array], default: 'sc-input' },
  ariaLabel: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])
const pad = (n) => String(n).padStart(2, '0')

function toText(v) {
  if (!v) return ''
  const m = String(v).match(/^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/)
  if (!m) return String(v)
  return `${m[3]}/${m[2]}/${m[1]}` + (props.withTime ? ` ${m[4] || '00'}:${m[5] || '00'}` : '')
}
// "d/m/yyyy [hh:mm]" → ISO; null nếu không hợp lệ
function parse(t) {
  const s = String(t || '').trim()
  if (!s) return ''
  let m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T](\d{1,2}):(\d{2}))?/)
  let y, mo, d, hh = 0, mi = 0
  if (m) { [, y, mo, d] = m; hh = m[4] || 0; mi = m[5] || 0 }
  else if ((m = s.match(/^(\d{1,2})[\/.\-](\d{1,2})[\/.\-](\d{2}|\d{4})(?:\s+(\d{1,2})[:h](\d{2}))?$/))) { [, d, mo, y] = m; hh = m[4] || 0; mi = m[5] || 0 }
  else if ((m = s.match(/^(\d{2})(\d{2})(\d{4})$/))) { [, d, mo, y] = m }
  else return null
  y = Number(y); if (y < 100) y += 2000
  const dt = new Date(y, Number(mo) - 1, Number(d))
  if (dt.getFullYear() !== y || dt.getMonth() !== Number(mo) - 1 || dt.getDate() !== Number(d)) return null
  const iso = `${y}-${pad(mo)}-${pad(d)}`
  return props.withTime ? `${iso} ${pad(hh)}:${pad(mi)}:00` : iso
}

const text = ref(toText(props.modelValue))
const bad = ref(false)
watch(() => props.modelValue, (v) => { text.value = toText(v); bad.value = false })

function commit() {
  const iso = parse(text.value)
  if (iso === null) { bad.value = true; return }
  bad.value = false
  if (iso !== (props.modelValue || '')) emit('update:modelValue', iso || null)
  text.value = toText(iso)
}

const picker = ref(null)
const nativeValue = computed(() => props.withTime
  ? (props.modelValue ? String(props.modelValue).replace(' ', 'T').slice(0, 16) : '')
  : (props.modelValue ? String(props.modelValue).slice(0, 10) : ''))
function openPicker() {
  const el = picker.value
  if (!el) return
  try { el.showPicker() } catch (e) { el.focus(); el.click() }
}
function onPick(e) {
  const v = e.target.value
  if (!v) return
  emit('update:modelValue', props.withTime ? v.replace('T', ' ') + ':00' : v)
}
</script>

<template>
  <div class="relative">
    <input type="text" :value="text" :readonly="readonly" :required="required" inputmode="numeric"
      :placeholder="withTime ? 'dd/mm/yyyy hh:mm' : 'dd/mm/yyyy'" :aria-label="ariaLabel || undefined"
      :aria-invalid="bad || undefined"
      :class="[inputClass, 'pr-9', readonly && 'bg-gray-50', bad && 'border-sc-danger']"
      @input="e => { text = e.target.value; bad = false }" @blur="commit" @keydown.enter.prevent="commit" />
    <button v-if="!readonly" type="button" tabindex="-1" aria-label="Chọn ngày" @click="openPicker"
      class="absolute right-1.5 top-1/2 -translate-y-1/2 p-1 text-sc-text-muted hover:text-sc-royal">
      <Icon name="calendar" :size="15" />
    </button>
    <input ref="picker" :type="withTime ? 'datetime-local' : 'date'" :value="nativeValue" tabindex="-1" aria-hidden="true"
      class="absolute right-0 bottom-0 w-px h-px opacity-0 pointer-events-none" @change="onPick" />
    <p v-if="bad" class="text-xs text-sc-danger mt-1">Ngày không hợp lệ — nhập theo dạng dd/mm/yyyy</p>
  </div>
</template>
