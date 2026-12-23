<script setup>
// UX-R6-AL: xem tài liệu hướng dẫn mà Trợ lý AI dẫn nguồn (/help-doc?path=docs/...&h=<mục>)
import { ref, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { call, friendlyError } from '../api'
import { setPageTitle } from '../router'

const route = useRoute()
const doc = ref(null)
const err = ref('')
const loading = ref(false)
const box = ref(null)

function norm(s) { return (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase().replace(/\s+/g, ' ').trim() }

async function load() {
  const path = route.query.path
  doc.value = null; err.value = ''
  if (!path) { err.value = 'Thiếu tên tài liệu.'; return }
  loading.value = true
  try {
    doc.value = await call('supplycore.api.assistant.kb_doc', { path })
    setPageTitle(doc.value.title)
    await nextTick()
    jump()
  } catch (e) { err.value = friendlyError(e.message) } finally { loading.value = false }
}
// cuộn tới mục (tiêu đề hoặc đoạn) khớp tham số h
function jump() {
  const h = norm(route.query.h)
  if (!h || !box.value) return
  const els = [...box.value.querySelectorAll('h1,h2,h3,h4,h5,h6')]
  const el = els.find(x => norm(x.textContent) === h) || els.find(x => norm(x.textContent).includes(h))
    || [...box.value.querySelectorAll('p,li')].find(x => norm(x.textContent).startsWith(h))
  if (el) { el.scrollIntoView({ behavior: 'smooth', block: 'start' }); el.classList.add('sc-hd-hit') }
}
watch(() => [route.query.path, route.query.h], load, { immediate: true })
</script>

<template>
  <div class="sc-hd">
    <div class="sc-hd-top">
      <h1>{{ doc?.title || 'Tài liệu hướng dẫn' }}</h1>
      <a v-if="doc?.download_url" class="sc-btn" :href="doc.download_url" target="_blank" rel="noopener">Tải tệp gốc</a>
    </div>
    <div v-if="loading" class="sc-hd-muted">Đang tải tài liệu…</div>
    <div v-else-if="err" class="sc-hd-err">{{ err }}</div>
    <!-- nội dung đã được máy chủ làm sạch (sanitize_html) -->
    <article v-else-if="doc" ref="box" class="sc-hd-body" v-html="doc.html" />
  </div>
</template>

<style scoped>
.sc-hd { max-width: 920px; margin: 0 auto; padding: 16px; }
.sc-hd-top { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px; }
.sc-hd-top h1 { font-size: 20px; font-weight: 700; }
.sc-hd-muted { color: rgb(var(--c-text-muted)); }
.sc-hd-err { color: #b42318; background: #fef3f2; border: 1px solid #fecdca; padding: 10px; border-radius: 8px; }
.sc-hd-body { background: var(--sc-surface); border: 1px solid var(--sc-border); border-radius: 12px; padding: 20px; line-height: 1.6; overflow-wrap: anywhere; }
.sc-hd-body :deep(h1), .sc-hd-body :deep(h2), .sc-hd-body :deep(h3), .sc-hd-body :deep(h4) { font-weight: 700; margin: 16px 0 8px; scroll-margin-top: 80px; }
.sc-hd-body :deep(h1) { font-size: 20px; } .sc-hd-body :deep(h2) { font-size: 18px; } .sc-hd-body :deep(h3) { font-size: 16px; }
.sc-hd-body :deep(p) { margin: 0 0 8px; scroll-margin-top: 80px; }
.sc-hd-body :deep(ul) { list-style: disc; padding-left: 22px; margin: 0 0 8px; }
.sc-hd-body :deep(ol) { list-style: decimal; padding-left: 22px; margin: 0 0 8px; }
.sc-hd-body :deep(table) { border-collapse: collapse; margin: 8px 0; font-size: 13px; }
.sc-hd-body :deep(td), .sc-hd-body :deep(th) { border: 1px solid var(--sc-border); padding: 4px 8px; }
.sc-hd-body :deep(code) { background: rgba(0,0,0,.06); padding: 0 4px; border-radius: 4px; }
.sc-hd-body :deep(.sc-hd-hit) { background: #fff6d5; border-radius: 4px; }
/* UX-R7-G4-03: tài liệu HDSD dựng từ .dsl — bảng, khung gợi ý / lưu ý, ảnh minh họa */
.sc-hd-body :deep(h2) { border-bottom: 1px solid var(--sc-border); padding-bottom: 4px; }
.sc-hd-body :deep(h4) { font-size: 15px; }
.sc-hd-body :deep(li) { margin: 2px 0; }
.sc-hd-body :deep(table) { width: 100%; }
.sc-hd-body :deep(th) { background: rgba(0,0,0,.04); text-align: left; font-weight: 600; }
.sc-hd-body :deep(blockquote) { margin: 8px 0; padding: 8px 12px; border-left: 4px solid #1e8449; background: #eaf7ef; border-radius: 6px; }
.sc-hd-body :deep(blockquote.sc-hd-warn) { border-left-color: #c0392b; background: #fdedec; }
.sc-hd-body :deep(figure) { margin: 10px 0; text-align: center; }
.sc-hd-body :deep(figure img) { max-width: 100%; height: auto; border: 1px solid var(--sc-border); border-radius: 8px; }
.sc-hd-body :deep(figcaption) { font-size: 12px; color: rgb(var(--c-text-muted)); margin-top: 4px; font-style: italic; }
</style>
