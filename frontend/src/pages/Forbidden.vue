<script setup>
import { doctypeLabel } from '../i18n'
import { computed, ref, onMounted } from 'vue'
import { roleLabel } from '../i18n'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { useAccessStore } from '../stores/access'
import Icon from '../components/Icon.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const access = useAccessStore()

const reason = computed(() => route.query.r || 'Anh/chị không có phận sự để truy cập khu vực này')
// UX-V40-08: hiện tên chứng từ tiếng Việt thay cho tên DocType trong đường dẫn
const target = computed(() => {
  const t = decodeURIComponent(String(route.query.from || ''))
  return t
})
const PAGE_NAMES = { '/stock-balance': 'Tồn kho', '/stock-reports': 'Báo cáo kho', '/financial-reports': 'Báo cáo tài chính',
  '/payment-schedule': 'Lịch thanh toán', '/alerts': 'Cảnh báo', '/approvals': 'Phê duyệt', '/disposal': 'Hủy vật tư', '/contract-execution': 'Tình hình thực hiện hợp đồng' }
// UX-V55-11: diễn đạt thành câu, không ghép thành đường dẫn giả
const targetLabel = computed(() => {
  const t = target.value
  const m = t.match(/^\/(list|doc)\/([^/?]+)(?:\/([^/?]+))?/)
  if (!m) {
    // UX-V56-09: trang chức năng → tên trang theo menu
    const page = t.split('?')[0]
    const hit = router.getRoutes().find(r => r.path === page)
    return hit?.meta?.title || PAGE_NAMES[page] || t
  }
  const dt = doctypeLabel(m[2])
  if (m[1] === 'list') return `danh sách ${dt}`
  return m[3] === 'new' ? `tạo mới ${dt}` : `${dt} ${m[3] || ''}`.trim()
})
// UX-V30-01: chưa tải được quyền (máy chủ chậm) → không phải thiếu quyền: tự thử lại rồi quay về trang cần mở
const loading = computed(() => route.query.loading === '1')
const busy = ref(false)
const failed = ref(false)
async function retry() {
  busy.value = true
  failed.value = false
  try { await access.load(true) } finally { busy.value = false }
  if (access.loaded && target.value) router.replace(target.value)
  else failed.value = true
}
onMounted(() => { if (loading.value) retry() })
</script>

<template>
  <div class="sc-card p-10 text-center max-w-lg mx-auto mt-10">
    <div class="text-6xl mb-3"><Icon name="shield-alert" :size="64" /></div>
    <h2 class="text-xl font-bold text-sc-navy mb-2">{{ loading ? (failed ? 'Không tải được quyền của tài khoản' : 'Đang tải quyền của tài khoản…') : 'Không có quyền truy cập' }}</h2>
    <p class="text-sm text-sc-text-muted mb-4">{{ loading && failed ? 'Máy chủ không phản hồi hoặc mất kết nối. Kiểm tra mạng rồi bấm Thử lại; nếu vẫn lỗi, báo quản trị hệ thống.' : reason }}</p>
    <p v-if="target" class="text-xs text-sc-text-muted mb-4">
      Trang cần mở: {{ targetLabel }}
    </p>

    <div class="text-xs text-left bg-sc-bg rounded-lg p-3 mb-4 border border-sc-border">
      <div class="font-semibold mb-1">Vai trò hiện tại:</div>
      <div class="flex flex-wrap gap-1">
        <span v-for="r in access.roles.filter(x => x.startsWith('SupplyCore') || ['QC Officer','Pharmacy Officer','Warehouse Officer','BHYT Officer','Department Requester','System Manager'].includes(x))"
          :key="r"
          class="px-1.5 py-0.5 rounded bg-sc-royal/10 text-sc-royal font-medium">
          {{ roleLabel(r) }}
        </span>
        <span v-if="!access.roles.length" class="text-sc-text-muted">— chưa tải được —</span>
      </div>
      <div class="mt-2 text-sc-text-muted">
        Liên hệ <b>Quản trị hệ thống</b> để xin thêm vai trò nếu cần.
      </div>
    </div>

    <div class="flex justify-center gap-2">
      <button v-if="target" @click="retry" :disabled="busy" class="sc-btn-secondary text-sm">
        <Icon name="rotate-cw" :size="14" /> {{ busy ? 'Đang thử lại…' : 'Thử lại' }}
      </button>
      <button @click="router.back()" class="sc-btn-secondary text-sm">
        <Icon name="chevron-left" :size="14" /> Quay lại
      </button>
      <router-link to="/dashboard" class="sc-btn-primary text-sm">
        <Icon name="home" :size="14" /> Về Tổng quan
      </router-link>
    </div>
  </div>
</template>
