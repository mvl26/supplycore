<script setup>
// Khóa API Trợ lý AI — chỉ System Manager. Khóa lưu mã hóa ở máy chủ, không bao giờ hiện lại đầy đủ.
import { ref, computed, onMounted } from 'vue'
import { call, friendlyError } from '../api'
import { useAuthStore } from '../stores/auth'
import { useToastStore } from '../stores/toast'
import Icon from './Icon.vue'

const auth = useAuthStore()
const toast = useToastStore()
const isSys = computed(() => auth.user?.name === 'Administrator' || (auth.user?.roles || []).includes('System Manager'))
const st = ref(null)
const key = ref('')
const show = ref(false)
const busy = ref(false)
const testMsg = ref(null)

async function load() { if (isSys.value) try { st.value = await call('supplycore.api.assistant.key_status') } catch { st.value = null } }
async function save() {
  busy.value = true; testMsg.value = null
  try {
    st.value = await call('supplycore.api.assistant.set_key', { key: key.value })
    key.value = ''
    toast.success('Đã lưu khóa API (mã hóa)')
    await test()
  } catch (e) { toast.error(friendlyError(e.message)) } finally { busy.value = false }
}
async function clearKey() {
  if (!confirm('Xóa khóa API đã nhập? Trợ lý AI sẽ ngừng trả lời (trừ khi máy chủ có khóa trong site_config).')) return
  busy.value = true; testMsg.value = null
  try { st.value = await call('supplycore.api.assistant.set_key', { clear: 1 }); toast.success('Đã xóa khóa') }
  catch (e) { toast.error(friendlyError(e.message)) } finally { busy.value = false }
}
async function test() {
  busy.value = true
  try { testMsg.value = await call('supplycore.api.assistant.test_key') }
  catch (e) { testMsg.value = { ok: 0, message: friendlyError(e.message) } } finally { busy.value = false }
}
onMounted(load)
</script>

<template>
  <section v-if="isSys && st" class="sc-card p-5">
    <h2 class="sc-h2 flex items-center gap-2"><Icon name="message-square" :size="18" /> Trợ lý AI — khóa API Claude</h2>
    <p class="text-[13px] text-sc-text-muted -mt-1 mb-3">
      Chỉ Quản trị hệ thống thấy mục này. Khóa được lưu mã hóa trên máy chủ, không hiện lại sau khi lưu và không nằm trong file xuất dữ liệu.
      Tiền gọi API tính vào tổ chức trên Claude Console (platform.claude.com) đã cấp khóa.
    </p>
    <div class="flex flex-wrap items-center gap-2 mb-3 text-sm">
      <span v-if="st.configured" class="sc-badge sc-badge-success">Đã có khóa</span>
      <span v-else class="sc-badge sc-badge-warning">Chưa có khóa — trợ lý chưa trả lời được</span>
      <span v-if="st.hint" class="font-mono text-xs text-sc-text-muted">{{ st.hint }}</span>
      <span v-if="st.source === 'site_config'" class="text-xs text-sc-text-muted">(đặt trong site_config.json trên máy chủ — sửa ở đó, ô bên dưới không có tác dụng)</span>
    </div>
    <div v-if="st.source !== 'site_config'" class="flex flex-wrap gap-2 items-center">
      <input v-model="key" :type="show ? 'text' : 'password'" autocomplete="off" spellcheck="false"
        placeholder="Dán khóa API mới (sk-ant-…)" class="sc-input flex-1 min-w-[260px]" />
      <button class="sc-btn" type="button" :aria-label="show ? 'Ẩn khóa' : 'Hiện khóa'" @click="show = !show"><Icon :name="show ? 'eye-off' : 'eye'" :size="15" /></button>
      <button class="sc-btn sc-btn-primary" :disabled="busy || key.trim().length < 20" @click="save"><Icon name="save" :size="15" /> Lưu khóa</button>
      <button v-if="st.configured" class="sc-btn" :disabled="busy" @click="clearKey"><Icon name="trash" :size="15" /> Xóa khóa</button>
    </div>
    <div v-if="st.configured" class="mt-3 flex items-center gap-3">
      <button class="sc-btn" :disabled="busy" @click="test"><Icon name="zap" :size="15" /> Kiểm tra khóa</button>
      <span v-if="testMsg" class="text-sm" :class="testMsg.ok ? 'text-sc-success' : 'text-sc-danger'">{{ testMsg.message }}</span>
    </div>
  </section>
</template>
