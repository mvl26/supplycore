<script setup>
// UX-LINKPEEK: giá trị Link bấm được — bấm thường mở panel xem nhanh bên phải;
// Ctrl/Cmd/Shift + bấm hoặc chuột giữa → mở thẳng màn hình chi tiết ở tab mới (hành vi gốc của thẻ <a href>).
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { openPeek, docRoute, canPeek, peekState } from '../linkPeek'

const props = defineProps({
  doctype: String,
  name: [String, Number],
  label: [String, Number],
})
const router = useRouter()
const ok = computed(() => canPeek(props.doctype, props.name == null ? '' : String(props.name)))
const href = computed(() => ok.value ? router.resolve(docRoute(props.doctype, String(props.name))).href : undefined)
const active = computed(() => peekState.open && peekState.doctype === props.doctype && peekState.name === String(props.name))

function onClick(e) {
  e.stopPropagation()  // không kích hoạt bấm cả dòng (danh sách, bảng tham chiếu)
  if (e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return  // để trình duyệt mở tab mới
  e.preventDefault()
  openPeek(props.doctype, String(props.name))
}
</script>

<template>
  <a v-if="ok" :href="href" class="sc-peek-link" :class="{ 'sc-peek-link-active': active }" data-sc-peek="1"
    :title="`Xem nhanh — Ctrl+bấm để mở trong tab mới`" @click="onClick" @auxclick.stop>
    <slot>{{ label ?? name }}</slot>
  </a>
  <span v-else><slot>{{ label ?? name }}</slot></span>
</template>
