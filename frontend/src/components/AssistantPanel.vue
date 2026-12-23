<script setup>
// Trợ lý AI SupplyCore: hỏi cách dùng, tra cứu, đề xuất thao tác (chờ Đồng ý), lập phiếu đề nghị thay đổi phần mềm.
import { ref, computed, nextTick, onBeforeUnmount, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { call, friendlyError } from '../api'
import Icon from './Icon.vue'
import { doctypeLabel, fieldLabel } from '../i18n'

const props = defineProps({ mobile: { type: Boolean, default: false } })
const route = useRoute()
const router = useRouter()
const open = ref(false)
const info = ref(null)
const convs = ref([])
const conv = ref(null)
const input = ref('')
const sending = ref(false)
const err = ref('')
const showList = ref(false)
const scroller = ref(null)
let timer = null

const busy = computed(() => conv.value?.status === 'Đang trả lời')
const pendingById = computed(() => Object.fromEntries((conv.value?.pending || []).map(p => [p.id, p])))
const SUGGEST = [
  'Quy trình nhập kho từ khi có đơn mua đến khi ghi sổ gồm những bước nào?',
  'Tôi có những quyền gì trong hệ thống?',
  'Vì sao tôi không hủy được phiếu nhập kho đã ghi sổ?',
  'Tra tồn kho các lô sắp hết hạn trong 90 ngày',
]
const ACT = { create: 'Lập mới', update: 'Sửa', submit: 'Ghi sổ', cancel: 'Hủy chứng từ', run_method: 'Thao tác', change_request: 'Lập' }

async function toggle() {
  open.value = !open.value
  if (open.value && !info.value) {
    try { info.value = await call('supplycore.api.assistant.status') } catch (e) { err.value = friendlyError(e.message) }
    await loadList()
  }
}
async function loadList() {
  try { convs.value = await call('supplycore.api.assistant.conversations') } catch { /* bỏ qua */ }
}
async function openConv(name) {
  showList.value = false
  err.value = ''
  conv.value = await call('supplycore.api.assistant.get', { name })
  poll(); scrollEnd()
}
function newConv() { conv.value = null; showList.value = false; err.value = '' }

async function send(text) {
  const msg = (text ?? input.value).trim()
  if (!msg || sending.value || busy.value) return
  sending.value = true; err.value = ''
  try {
    const page = route?.fullPath && route.fullPath !== '/' ? `\n\n(Tôi đang ở màn hình: ${document.title || ''} — ${route.fullPath})` : ''
    conv.value = await call('supplycore.api.assistant.send', { message: msg + page, name: conv.value?.name || null })
    input.value = ''
    poll(); scrollEnd(); loadList()
  } catch (e) { err.value = friendlyError(e.message) } finally { sending.value = false }
}
async function decide(p, approve) {
  err.value = ''
  try {
    conv.value = await call('supplycore.api.assistant.decide', { name: conv.value.name, proposal_id: p.id, approve: approve ? 1 : 0 })
    poll(); scrollEnd()
  } catch (e) { err.value = friendlyError(e.message) }
}
function poll() {
  clearTimeout(timer)
  if (!busy.value || !conv.value) return
  timer = setTimeout(async () => {
    try {
      const before = conv.value.display.length
      conv.value = await call('supplycore.api.assistant.get', { name: conv.value.name })
      if (conv.value.display.length !== before) scrollEnd()
    } catch { /* thử lại lượt sau */ }
    poll()
  }, 1500)
}
function scrollEnd() { nextTick(() => { if (scroller.value) scroller.value.scrollTop = scroller.value.scrollHeight }) }
onBeforeUnmount(() => clearTimeout(timer))
watch(open, v => { if (!v) clearTimeout(timer); else poll() })

// Markdown tối giản, an toàn (escape trước rồi mới định dạng)
function esc(s) { return s.replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])) }
// UX-R6-AL: [chữ](url) → thẻ <a>. Chạy trên chuỗi ĐÃ escape; chỉ nhận URL tương đối "/..." (không "//") hoặc https://
function unesc(s) { return s.replace(/&(amp|lt|gt|quot|#39);/g, (m, c) => ({ amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'" }[c])) }
const SPA_BASE = '/supplycore'
function linkHtml(label, rawUrl) {
  const url = unesc(rawUrl).trim()
  if (!(/^\/(?!\/)/.test(url) || /^https:\/\//i.test(url)) || /[\s"'<>`\\]/.test(url)) return null
  const href = esc(url)
  if (url === SPA_BASE || url.startsWith(SPA_BASE + '/')) {
    const spa = url.slice(SPA_BASE.length) || '/'
    return `<a href="${href}" data-spa="${esc(spa)}" class="sc-as-a">${label}</a>`
  }
  return `<a href="${href}" target="_blank" rel="noopener noreferrer" class="sc-as-a">${label}</a>` // tệp tải / tài liệu: tab mới
}
function inline(s) {
  const keep = []
  // UX-R10-G4-04: nhận cả [chữ](<url có dấu cách>) (chuỗi đã escape: &lt;…&gt;) và chữ link có ngoặc vuông lồng một cấp
  s = s.replace(/\[((?:[^[\]\n]|\[[^[\]\n]*\])+)\]\((?:&lt;((?:(?!&gt;)[^\n])+)&gt;|([^)\s]+))\)/g, (m, label, angled, plain) => {
    const url = angled ? encodeURI(unesc(angled).trim()).replace(/%25([0-9A-Fa-f]{2})/g, '%$1').replace(/[()]/g, c => (c === '(' ? '%28' : '%29')) : plain
    const a = linkHtml(label, url)
    if (!a) return m
    keep.push(a)
    return `\u0000${keep.length - 1}\u0000`
  })
  s = s.replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/(^|[\s(])\*([^*\s][^*]*)\*/g, '$1<i>$2</i>')
  return s.replace(/\u0000(\d+)\u0000/g, (m, i) => keep[+i])
}
// link nội bộ → điều hướng SPA (không tải lại trang); Ctrl/Cmd+bấm vẫn mở tab mới như link thường
function onMsgClick(e) {
  const a = e.target.closest && e.target.closest('a[data-spa]')
  if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return
  e.preventDefault()
  router.push(a.dataset.spa)
  if (props.mobile) open.value = false
}
function md(text) {
  const lines = esc(text || '').split('\n')
  let html = '', list = null
  const close = () => { if (list) { html += `</${list}>`; list = null } }
  for (const raw of lines) {
    const l = raw.trimEnd()
    let m
    if ((m = l.match(/^\s*(\d+)[.)]\s+(.*)/))) { if (list !== 'ol') { close(); html += '<ol>'; list = 'ol' } html += `<li>${inline(m[2])}</li>`; continue }
    if ((m = l.match(/^\s*[-•*]\s+(.*)/))) { if (list !== 'ul') { close(); html += '<ul>'; list = 'ul' } html += `<li>${inline(m[1])}</li>`; continue }
    close()
    if ((m = l.match(/^#{1,4}\s+(.*)/))) { html += `<div class="sc-as-h">${inline(m[1])}</div>`; continue }
    if (/^\|.*\|$/.test(l)) { if (/^\|[\s:|-]+\|$/.test(l)) continue; html += `<div class="sc-as-tr">${l.slice(1, -1).split('|').map(c => `<span>${inline(c.trim())}</span>`).join('')}</div>`; continue }
    html += l ? `<p>${inline(l)}</p>` : ''
  }
  close()
  return html
}
function userText(t) { return t.replace(/\n\n\(Tôi đang ở màn hình:[^)]*\)$/, '') }
// UX-V64-05: dữ liệu sẽ ghi — nhãn ô tiếng Việt, không tên trường kỹ thuật
function fmtVals(v) {
  if (!v) return ''
  return Object.entries(v).map(([k, x]) => `${fieldLabel(k)}: ${Array.isArray(x) ? x.length + ' dòng' : typeof x === 'object' ? JSON.stringify(x) : x}`).join('\n').slice(0, 1200)
}
</script>

<template>
  <button v-if="!open" class="sc-as-fab" :class="{ 'sc-as-fab--m': mobile }" aria-label="Mở Trợ lý AI" title="Trợ lý AI — hỏi cách dùng hệ thống" @click="toggle">
    <Icon name="message-square" :size="22" />
    <span v-if="!mobile" class="sc-as-fab-l">Trợ lý AI</span>
  </button>

  <section v-else class="sc-as" :class="{ 'sc-as--m': mobile }" role="dialog" aria-label="Trợ lý AI SupplyCore">
    <header class="sc-as-top">
      <button class="sc-as-ib" title="Các hội thoại" aria-label="Các hội thoại" @click="showList = !showList; loadList()"><Icon name="history" :size="18" /></button>
      <div class="sc-as-title">
        <b>Trợ lý AI</b>
        <small>{{ conv?.title || 'Hỏi cách dùng · tra cứu · nhờ làm' }}</small>
      </div>
      <button class="sc-as-ib" title="Hội thoại mới" aria-label="Hội thoại mới" @click="newConv"><Icon name="plus" :size="18" /></button>
      <button class="sc-as-ib" title="Đóng" aria-label="Đóng" @click="toggle"><Icon name="x" :size="18" /></button>
    </header>

    <div v-if="showList" class="sc-as-list">
      <div v-if="!convs.length" class="sc-as-muted">Chưa có hội thoại nào.</div>
      <button v-for="c in convs" :key="c.name" class="sc-as-li" :class="{ on: conv?.name === c.name }" @click="openConv(c.name)">
        <span>{{ c.title || '(không tên)' }}</span><small>{{ (c.modified || '').slice(0, 16) }}</small>
      </button>
    </div>

    <div v-else ref="scroller" class="sc-as-body">
      <div v-if="info && !info.ready" class="sc-as-warn">
        <Icon name="alert-triangle" :size="16" />
        <span>Trợ lý chưa được bật: Quản trị hệ thống cần nhập khóa API Claude ở
          <router-link v-if="info.can_rebuild" to="/settings" class="underline font-semibold" @click="open = false">Cấu hình hệ thống → Trợ lý AI</router-link>
          <b v-else>Cấu hình hệ thống → Trợ lý AI</b>. Trong lúc chờ, anh/chị vẫn xem được các hội thoại cũ.</span>
      </div>
      <template v-if="!conv">
        <div class="sc-as-hello">
          <p><b>Em là trợ lý của SupplyCore.</b> Anh/chị có thể hỏi:</p>
          <ul>
            <li>cách làm một nghiệp vụ (từng bước, đúng tên màn hình, tên nút);</li>
            <li>vì sao một thao tác bị chặn, ai có quyền làm;</li>
            <li>tra tồn kho, tìm chứng từ;</li>
            <li>nhờ em làm thay — em sẽ <b>đề xuất kèm lý do, rủi ro</b>, chỉ thực hiện khi anh/chị bấm <b>Đồng ý</b>;</li>
            <li>đề nghị sửa phần mềm — em phân tích có nên làm không rồi lập <b>phiếu đề nghị thay đổi</b> cho đội phát triển.</li>
          </ul>
          <div class="sc-as-sugg">
            <button v-for="s in SUGGEST" :key="s" :disabled="info && !info.ready" @click="send(s)">{{ s }}</button>
          </div>
          <p class="sc-as-muted"><router-link to="/list/SC Change Request" class="underline" @click="open = false">Xem các phiếu đề nghị thay đổi phần mềm của anh/chị</router-link></p><!-- UX-V67-08 -->
          <p v-if="info" class="sc-as-muted">Kho tri thức: {{ info.kb_sources }} tài liệu, {{ info.kb_chunks }} đoạn (dựng lúc {{ (info.kb_built_at || '').slice(0, 16) }}).</p>
        </div>
      </template>
      <template v-else>
        <template v-for="(m, i) in conv.display" :key="i">
          <div v-if="m.role === 'user'" class="sc-as-msg sc-as-msg--u">{{ userText(m.text) }}</div>
          <div v-else-if="m.role === 'assistant'" class="sc-as-msg sc-as-msg--a" @click="onMsgClick" v-html="md(m.text)" />
          <a v-else-if="m.role === 'file' && /^\/(private\/)?files\//.test(m.url || '')" class="sc-as-file" :href="m.url" target="_blank" rel="noopener noreferrer" download>
            <Icon name="download" :size="14" /> {{ m.title }}
          </a>
          <div v-else-if="m.role === 'tool'" class="sc-as-tool"><Icon name="search" :size="12" /> {{ m.text }}</div>
          <div v-else-if="m.role === 'error'" class="sc-as-err">{{ m.text }}</div>
          <div v-else-if="m.role === 'proposal' && pendingById[m.id]" class="sc-as-prop" :class="'st-' + pendingById[m.id].status.replace(/\s/g, '')">
            <div class="sc-as-prop-h">
              <Icon name="zap" :size="15" />
              <b>Đề xuất: {{ ACT[pendingById[m.id].action] || pendingById[m.id].action }} — {{ pendingById[m.id].doctype_label || doctypeLabel(pendingById[m.id].doctype) }}{{ pendingById[m.id].name ? ' ' + pendingById[m.id].name : '' }}</b>
            </div>
            <p>{{ pendingById[m.id].summary }}</p>
            <p><span class="sc-as-k">Lý do:</span> {{ pendingById[m.id].reasoning }}</p>
            <p><span class="sc-as-k">Rủi ro:</span> {{ pendingById[m.id].risks }}</p>
            <details v-if="pendingById[m.id].values || pendingById[m.id].args">
              <summary>Dữ liệu sẽ ghi</summary>
              <pre>{{ pendingById[m.id].values_display ? pendingById[m.id].values_display.map(([k, v]) => `${k}: ${v}`).join('\n') : fmtVals(pendingById[m.id].values || pendingById[m.id].args) }}</pre>
            </details>
            <div v-if="pendingById[m.id].status === 'Chờ xác nhận'" class="sc-as-prop-a">
              <button class="sc-btn sc-btn-primary" :disabled="busy" @click="decide(pendingById[m.id], true)"><Icon name="check" :size="14" /> {{ pendingById[m.id].action === 'change_request' ? 'Đồng ý lập phiếu' : 'Đồng ý thực hiện' }}</button>
              <button class="sc-btn" :disabled="busy" @click="decide(pendingById[m.id], false)">Từ chối</button>
            </div>
            <div v-else class="sc-as-prop-s" @click="onMsgClick" v-html="md(pendingById[m.id].status + (pendingById[m.id].result ? ': ' + pendingById[m.id].result : ''))" />
          </div>
        </template>
        <div v-if="busy" class="sc-as-typing"><span /><span /><span /> Trợ lý đang suy nghĩ…</div>
      </template>
    </div>

    <div v-if="err" class="sc-as-err sc-as-err--bar">{{ err }}</div>
    <form class="sc-as-in" @submit.prevent="send()">
      <textarea v-model="input" rows="2" :disabled="sending || busy || (info && !info.ready)"
        placeholder="Hỏi trợ lý… (Enter để gửi, Shift+Enter xuống dòng)"
        @keydown.enter.exact.prevent="send()" />
      <button type="submit" class="sc-as-send" :disabled="!input.trim() || sending || busy" aria-label="Gửi"><Icon name="send" :size="18" /></button>
    </form>
  </section>
</template>

<style scoped>
.sc-as-fab { position: fixed; right: 20px; bottom: 20px; z-index: 60; display: flex; align-items: center; gap: 8px; padding: 12px 16px;
  border-radius: 999px; background: var(--sc-royal); color: #fff; box-shadow: 0 6px 20px rgba(0,0,0,.18); font-weight: 600; font-size: 14px; }
.sc-as-fab:hover { filter: brightness(1.08); }
.sc-as-fab--m { bottom: calc(76px + var(--m-safe-b, 0px)); right: 14px; padding: 13px; }
.sc-as { position: fixed; right: 20px; bottom: 20px; z-index: 60; width: min(440px, calc(100vw - 24px)); height: min(680px, calc(100vh - 90px));
  display: flex; flex-direction: column; background: var(--sc-surface); border: 1px solid var(--sc-border); border-radius: 14px;
  box-shadow: 0 12px 40px rgba(0,0,0,.22); overflow: hidden; font-size: 14px; color: var(--sc-text); }
.sc-as--m { right: 0; left: 0; bottom: 0; top: 0; width: 100%; height: 100%; border-radius: 0; padding-bottom: var(--m-safe-b, 0px); z-index: 120; }
.sc-as-top { display: flex; align-items: center; gap: 6px; padding: 10px 10px; border-bottom: 1px solid var(--sc-border); background: rgb(var(--c-topbar)); color: #fff; }
.sc-as-title { flex: 1; min-width: 0; display: flex; flex-direction: column; line-height: 1.2; }
.sc-as-title small { opacity: .85; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.sc-as-ib { padding: 6px; border-radius: 8px; color: inherit; }
.sc-as-ib:hover { background: rgba(255,255,255,.15); }
.sc-as-body, .sc-as-list { flex: 1; overflow-y: auto; padding: 12px; display: flex; flex-direction: column; gap: 8px; }
.sc-as-li { display: flex; justify-content: space-between; gap: 8px; text-align: left; padding: 9px 10px; border-radius: 8px; border: 1px solid var(--sc-border); }
.sc-as-li span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sc-as-li small { color: rgb(var(--c-text-muted)); flex-shrink: 0; }
.sc-as-li.on, .sc-as-li:hover { background: rgb(var(--c-bg-soft)); }
.sc-as-muted { color: rgb(var(--c-text-muted)); font-size: 12px; }
.sc-as-hello ul { list-style: disc; padding-left: 18px; margin: 6px 0 10px; }
.sc-as-hello li { margin: 3px 0; }
.sc-as-sugg { display: flex; flex-direction: column; gap: 6px; margin: 8px 0; }
.sc-as-sugg button { text-align: left; padding: 8px 10px; border-radius: 8px; border: 1px dashed var(--sc-border); font-size: 13px; }
.sc-as-sugg button:hover:not(:disabled) { background: rgb(var(--c-bg-soft)); }
.sc-as-msg { padding: 9px 12px; border-radius: 12px; max-width: 92%; line-height: 1.5; overflow-wrap: anywhere; }
.sc-as-msg--u { align-self: flex-end; background: var(--sc-royal); color: #fff; white-space: pre-wrap; }
.sc-as-msg--a { align-self: flex-start; background: rgb(var(--c-bg-soft)); }
.sc-as-msg--a :deep(p) { margin: 0 0 6px; }
.sc-as-msg--a :deep(ol) { list-style: decimal; padding-left: 20px; margin: 4px 0 6px; }
.sc-as-msg--a :deep(ul) { list-style: disc; padding-left: 18px; margin: 4px 0 6px; }
.sc-as-msg--a :deep(code) { background: rgba(0,0,0,.06); padding: 0 4px; border-radius: 4px; font-size: 12.5px; }
.sc-as-msg--a :deep(.sc-as-h) { font-weight: 700; margin: 6px 0 4px; }
.sc-as-msg--a :deep(.sc-as-tr) { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 6px; font-size: 12.5px; border-bottom: 1px solid rgba(0,0,0,.08); padding: 2px 0; }
.sc-as-msg--a :deep(.sc-as-a), .sc-as-prop-s :deep(.sc-as-a) { color: var(--sc-royal); text-decoration: underline; font-weight: 600; }
.sc-as-prop-s :deep(p) { margin: 0; }
.sc-as-file { align-self: flex-start; display: inline-flex; align-items: center; gap: 6px; padding: 6px 10px; border-radius: 8px;
  border: 1px solid var(--sc-border); background: var(--sc-surface); color: var(--sc-royal); font-size: 13px; font-weight: 600; }
.sc-as-file:hover { background: rgb(var(--c-bg-soft)); }
.sc-as-tool { align-self: flex-start; font-size: 12px; color: rgb(var(--c-text-muted)); display: flex; align-items: center; gap: 4px; }
.sc-as-err { color: #b42318; background: #fef3f2; border: 1px solid #fecdca; padding: 8px 10px; border-radius: 8px; font-size: 13px; }
.sc-as-err--bar { margin: 0 12px 6px; }
.sc-as-warn { display: flex; gap: 8px; align-items: flex-start; background: #fffaeb; border: 1px solid #fedf89; color: #93370d; padding: 8px 10px; border-radius: 8px; font-size: 13px; }
.sc-as-prop { border: 1px solid #f5c26b; background: #fffcf5; border-radius: 10px; padding: 10px 12px; font-size: 13px; }
.sc-as-prop p { margin: 4px 0; }
.sc-as-prop-h { display: flex; gap: 6px; align-items: center; color: #93370d; }
.sc-as-k { font-weight: 600; }
.sc-as-prop pre { white-space: pre-wrap; font-size: 11.5px; background: rgba(0,0,0,.04); padding: 6px; border-radius: 6px; max-height: 160px; overflow: auto; }
.sc-as-prop-a { display: flex; gap: 8px; margin-top: 8px; }
.sc-as-prop-s { margin-top: 6px; font-weight: 600; }
.sc-as-prop.st-Đãthựchiện { border-color: #a6e9c5; background: #f3fbf6; }
.sc-as-prop.st-Lỗi { border-color: #fecdca; background: #fef3f2; }
.sc-as-prop.st-Đãtừchối { opacity: .75; background: #f7f8fa; border-color: var(--sc-border); }
.sc-as-typing { display: flex; align-items: center; gap: 4px; color: rgb(var(--c-text-muted)); font-size: 12.5px; }
.sc-as-typing span { width: 6px; height: 6px; border-radius: 50%; background: currentColor; animation: sc-as-b 1s infinite; }
.sc-as-typing span:nth-child(2) { animation-delay: .15s } .sc-as-typing span:nth-child(3) { animation-delay: .3s; margin-right: 4px }
@keyframes sc-as-b { 0%, 80%, 100% { opacity: .25 } 40% { opacity: 1 } }
.sc-as-in { display: flex; gap: 8px; padding: 10px; border-top: 1px solid var(--sc-border); }
.sc-as-in textarea { flex: 1; resize: none; border: 1px solid var(--sc-border); border-radius: 10px; padding: 8px 10px; font-size: 14px; background: transparent; color: inherit; }
.sc-as-send { padding: 0 14px; border-radius: 10px; background: var(--sc-royal); color: #fff; }
.sc-as-send:disabled { opacity: .45; }
@media print { .sc-as-fab, .sc-as { display: none !important; } }
</style>

<style>
/* UX-V64-03: môi trường thử — thanh "Thao tác thay" ở đáy màn hình; đẩy nút trợ lý lên trên thanh (style không scoped) */
body.sc-impersonating .sc-as-fab { bottom: 76px !important; }
/* UX-V65-07: màn hẹp dùng giao diện thường — thanh môi trường thử cao hơn, nằm trên thanh tab */
@media (max-width: 640px) { body.sc-impersonating .sc-as-fab { bottom: calc(212px + var(--m-safe-b, 0px)) !important; z-index: 61; } }
body.sc-impersonating .sc-as-fab.sc-as-fab--m { bottom: calc(212px + var(--m-safe-b, 0px)) !important; z-index: 61; }
</style>
