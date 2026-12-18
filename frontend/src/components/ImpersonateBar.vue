<script setup>
// Môi trường thử: Administrator thao tác thay một tài khoản (chỉ khi site bật sc_test_impersonation).
// Đang thao tác thay → dải báo cố định + nút trở lại Administrator.
import { ref, computed, onMounted } from 'vue'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import { roleLabel } from '../i18n'
import Modal from './Modal.vue'
import Icon from './Icon.vue'

const toast = useToastStore()
const st = ref(null)
const open = ref(false)
const pick = ref('')
const reason = ref('Kiểm thử luồng nghiệp vụ')
const busy = ref(false)
const q = ref('')

async function load() {
  try { st.value = await call('supplycore.api.test_mode.status') } catch { st.value = null }
}
onMounted(async () => {
  await load()
  // UX-V31-10: đẩy thông báo nổi lên trên dải báo đáy màn hình
  document.body.classList.toggle('sc-impersonating', !!st.value?.impersonated_by)
})

const list = computed(() => (st.value?.candidates || []).filter(c => c.user !== st.value?.user).filter(c =>
  !q.value || (c.user + ' ' + (c.full_name || '') + ' ' + c.roles.map(roleLabel).join(' ')).toLowerCase().includes(q.value.toLowerCase())))

async function start() {
  if (!pick.value) { toast.error('Chọn tài khoản cần thao tác thay'); return }
  busy.value = true
  try {
    await call('supplycore.api.test_mode.start', { user: pick.value, reason: reason.value })
    window.location.href = '/supplycore/dashboard'
  } catch (e) { toast.error(e.message); busy.value = false }
}
async function stop() {
  busy.value = true
  try {
    await call('supplycore.api.test_mode.stop')
    window.location.href = '/supplycore/dashboard'
  } catch (e) { toast.error(e.message); busy.value = false }
}
</script>

<template>
  <!-- Đang thao tác thay: dải báo cố định -->
  <div v-if="st?.impersonated_by" class="sc-imp-bar" role="status">
    <Icon name="alert-triangle" :size="16" />
    <span><b>Môi trường thử:</b> {{ st.impersonated_by }} đang thao tác thay cho <b>{{ st.user }}</b>.
      Mọi quy tắc tách vai áp như tài khoản thật; lịch sử duyệt ghi "thao tác thay".</span>
    <button v-if="st.candidates?.length" class="sc-btn-secondary text-xs" :disabled="busy" @click="open = true">
      <Icon name="users" :size="13" /> Đổi tài khoản
    </button>
    <button class="sc-btn-secondary text-xs" :disabled="busy" @click="stop">
      <Icon name="rotate-cw" :size="13" /> Trở lại Administrator
    </button>
  </div>
  <!-- Administrator, chức năng đang bật: nút chọn tài khoản -->
  <button v-else-if="st?.enabled && st?.candidates?.length" class="sc-imp-btn" title="Môi trường thử: thao tác thay một tài khoản"
    @click="open = true">
    <Icon name="users" :size="16" /> Thao tác thay
  </button>

  <Modal :open="open" title="Thao tác thay một tài khoản (môi trường thử)" size="md" @close="open = false">
    <div class="space-y-3 text-sm">
      <p class="text-sc-text-muted">Phiên làm việc chuyển sang tài khoản được chọn, không cần mật khẩu. Hệ thống ghi nhật ký khi bắt đầu và khi trở lại.</p>
      <input v-model="q" class="sc-input w-full" placeholder="Tìm theo tài khoản, tên, vai trò…" />
      <div class="max-h-72 overflow-y-auto border border-sc-border rounded-md">
        <label v-for="c in list" :key="c.user" class="flex items-start gap-2 px-3 py-2 border-b border-sc-border last:border-0 cursor-pointer hover:bg-sc-bg">
          <input type="radio" name="imp" :value="c.user" v-model="pick" class="mt-1" />
          <span><b>{{ c.full_name || c.user }}</b> <span class="text-sc-text-muted">{{ c.user }}</span><br>
            <small class="text-sc-text-muted">{{ c.roles.map(roleLabel).join(', ') }}</small></span>
        </label>
      </div>
      <label class="block">Lý do<input v-model="reason" class="sc-input w-full mt-1" /></label>
    </div>
    <template #footer>
      <button class="sc-btn-secondary text-sm" @click="open = false">Hủy</button>
      <button class="sc-btn-primary text-sm" :disabled="busy || !pick" @click="start">Bắt đầu thao tác thay</button>
    </template>
  </Modal>
</template>

<style scoped>
.sc-imp-bar { position: fixed; left: 0; right: 0; bottom: 0; z-index: 60; display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  padding: 8px 16px; background: #fff4e0; color: #7a4700; border-top: 2px solid #f2b45a; font-size: 13px; box-shadow: 0 -4px 16px rgba(0,0,0,.12); }
.sc-imp-bar span { flex: 1; min-width: 0; }
/* UX-V57-11: màn hẹp — chữ chiếm hết một dòng, nút xuống dòng dưới (không ép thành cột hẹp) */
@media (max-width: 640px) { .sc-imp-bar { padding: 6px 10px; font-size: 12px; bottom: 64px; } .sc-imp-bar span { flex: 1 1 100%; } }
.sc-imp-btn { position: fixed; left: 12px; bottom: 12px; z-index: 60; opacity: 1; box-shadow: 0 0 0 6px rgb(var(--c-surface)); transition: opacity .15s; display: inline-flex; align-items: center; gap: 6px; height: 34px; padding: 0 10px; border-radius: 8px;
  background: #fff4e0; color: #7a4700; font-size: 13px; font-weight: 600; border: 1px solid #f2b45a; white-space: nowrap; }
.sc-imp-btn:hover, .sc-imp-btn:focus-visible { opacity: 1; }
@media (max-width: 900px) { .sc-imp-btn { padding: 0 8px; font-size: 0; gap: 0; } .sc-imp-btn :deep(svg) { margin: 0; } }
</style>
<style>
body.sc-impersonating .sc-toasts { bottom: 64px; }
/* Di động: nút thao tác thay không đè tab dưới */
.m-app ~ .sc-imp-btn, body:has(.m-tabbar) .sc-imp-btn { bottom: calc(76px + var(--m-safe-b, 0px)); }
</style>
