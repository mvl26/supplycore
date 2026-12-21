<script setup>
import DateInput from '../components/DateInput.vue'
import { askConfirm } from '../stores/confirm'
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { users as usersApi } from '../api'
import { useAuthStore } from '../stores/auth'
import { useAccessStore } from '../stores/access'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Modal from '../components/Modal.vue'
import FieldInput from '../components/FieldInput.vue'
import Icon from '../components/Icon.vue'
import { ROLE_LABEL } from '../i18n'  // UX-V90: tên vai tiếng Việt
import { fmtDateTime } from '../utils'

const auth = useAuthStore()
const access = useAccessStore()
const toast = useToastStore()
const router = useRouter()

// L01: chỉ quyết định quyền SAU khi đã biết roles. Access store (access.menu)
// là source of truth (load ở router guard). Tránh hiện banner "cấm" lúc chưa
// boot xong rồi phải F5.
const accessReady = computed(() => access.loaded || auth.booted)
const isAdmin = computed(() => {
  if (access.loaded) {
    if (access.is_admin) return true
    return (access.roles || []).some(r => ['System Manager', 'SupplyCore Manager'].includes(r))
  }
  const r = (auth.user?.roles || []).map(x => x.role || x)
  return r.includes('System Manager') || r.includes('SupplyCore Manager')
})

// UX-V21-04 (F02): tạo user, đổi vai trò, bật/tắt chỉ Quản trị hệ thống; Quản lý chỉ gán phạm vi (server cũng chặn)
const isSysAdmin = computed(() => {
  const r = access.loaded ? (access.roles || []) : (auth.user?.roles || []).map(x => x.role || x)
  return r.includes('System Manager') || auth.user?.name === 'Administrator'
})
const me = computed(() => auth.user?.name || auth.user?.email || '')

const roleGuide = ref([])
const userList = ref([])
const loading = ref(false)
const search = ref('')

const editing = ref(null)        // null = closed | {} = create | {name, ...} = edit
const form = ref({ email: '', full_name: '', password: '', send_welcome: 1, roles: [] })
const formBusy = ref(false)

// === Load ===
async function loadAll() {
  loading.value = true
  try {
    const [g, u] = await Promise.all([
      usersApi.listRoles(),
      usersApi.list(search.value, 200, 1),
    ])
    roleGuide.value = g
    userList.value = u
  } catch (e) {
    toast.error(`Tải danh sách lỗi: ${e.message}`)
  } finally {
    loading.value = false
  }
}

let searchTimer = null
watch(search, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(loadAll, 300)
})

onMounted(async () => {
  // Đợi access store (source of truth) trước khi quyết định quyền & gọi API admin
  if (!access.loaded) { try { await access.load() } catch (e) {} }
  if (isAdmin.value) loadAll()
})

// Nếu access.load() đang chạy từ router guard (load() early-return khi đang
// loading) → onMounted có thể chưa thấy loaded. Khi loaded xong thì nạp danh sách.
watch(() => access.loaded, (v) => {
  if (v && isAdmin.value && !userList.value.length && !loading.value) loadAll()
})

// === Modal ===
function openCreate() {
  editing.value = {}
  form.value = { email: '', full_name: '', password: '', send_welcome: 1, roles: [] }
}
// ---- F02: tab Phạm vi ----
const modalTab = ref('roles')          // 'roles' | 'scope'
const scope = ref(null)
const scopeOpts = ref(null)
const scopeLoading = ref(false)
const EMPTY_SCOPE = { all_warehouses: 0, all_departments: 0, warehouses: [], departments: [],
  approval_item_groups: [], valid_from: '', valid_to: '' }
async function loadScope(name) {
  scopeLoading.value = true
  try {
    const [opts, sc] = await Promise.all([
      scopeOpts.value ? Promise.resolve(scopeOpts.value) : usersApi.scopeOptions(),
      usersApi.getScope(name),
    ])
    scopeOpts.value = opts
    scope.value = { ...EMPTY_SCOPE, ...sc, valid_from: sc.valid_from || '', valid_to: sc.valid_to || '' }
  } catch (e) { toast.error(e.message) } finally { scopeLoading.value = false }
}
function toggleIn(list, v) {
  const i = list.indexOf(v)
  if (i >= 0) list.splice(i, 1); else list.push(v)
}
// BR02: kho thuộc khoa đã chọn — tự vào phạm vi (chỉ để hiển thị)
const autoWarehouses = computed(() => {
  if (!scope.value || scope.value.all_warehouses || scope.value.all_departments) return []
  return (scopeOpts.value?.warehouses || []).filter(w => w.department && scope.value.departments.includes(w.department)).map(w => w.name)
})
async function saveScope() {
  formBusy.value = true
  try {
    const r = await usersApi.saveScope(editing.value.name, scope.value)
    scope.value = { ...EMPTY_SCOPE, ...r, valid_from: r.valid_from || '', valid_to: r.valid_to || '' }
    toast.success(`Đã lưu phạm vi · ${r.synced_summary || ''}`)
    loadAll()
  } catch (e) { toast.error(e.message) } finally { formBusy.value = false }
}

function openEdit(u) {
  modalTab.value = 'roles'
  scope.value = null
  editing.value = u
  form.value = {
    email: u.email,
    full_name: u.full_name,
    password: '',
    send_welcome: 0,
    roles: [...(u.sc_roles || [])],
  }
}
function closeModal() { editing.value = null }
function switchTab(t) {
  modalTab.value = t
  if (t === 'scope' && !scope.value && editing.value?.name) loadScope(editing.value.name)
}

async function submitForm() {
  formBusy.value = true
  try {
    if (editing.value.name) {
      // Edit roles
      await usersApi.updateRoles(editing.value.name, form.value.roles)
      toast.success(`Đã cập nhật quyền cho ${editing.value.name}`)
    } else {
      const row = await usersApi.create(form.value)
      // UX-S (vòng 6): tạo xong chuyển ngay sang thẻ Phạm vi — tài khoản mới không ở trạng thái "Chưa gán" mà không ai biết
      toast.success(`Đã tạo ${form.value.email} — chọn phạm vi kho / khoa rồi bấm Lưu phạm vi`)
      loadAll()
      if (row?.name) {
        openEdit(row)
        switchTab('scope')
        return
      }
    }
    closeModal()
    loadAll()
  } catch (e) {
    toast.error(`Lỗi: ${e.message}`)
  } finally {
    formBusy.value = false
  }
}

async function toggleEnabled(u) {
  if (!(await askConfirm({ title: `${u.enabled ? 'Vô hiệu hóa' : 'Kích hoạt'} ${u.name}?`, danger: !!u.enabled, confirmText: u.enabled ? 'Vô hiệu hóa' : 'Kích hoạt' }))) return
  try {
    await usersApi.setEnabled(u.name, !u.enabled)
    toast.success('Đã cập nhật trạng thái')
    loadAll()
  } catch (e) { toast.error(e.message) }
}

async function doReset(u) {
  if (!(await askConfirm({ title: `Gửi email đặt lại mật khẩu cho ${u.name}?`, confirmText: 'Gửi email' }))) return
  try {
    await usersApi.resetPassword(u.name)
    toast.success('Đã gửi email đặt lại mật khẩu')
  } catch (e) { toast.error(e.message) }
}

// === Helpers ===
function dangerColor(level) {
  return {
    high: 'bg-red-50 border-red-300 text-red-800',
    medium: 'bg-amber-50 border-amber-300 text-amber-800',
    low: 'bg-emerald-50 border-emerald-300 text-emerald-800',
  }[level] || 'bg-slate-50 border-slate-300'
}
function dangerDot(level) {
  return {
    high: 'bg-red-500',
    medium: 'bg-amber-500',
    low: 'bg-emerald-500',
  }[level] || 'bg-slate-400'
}

function isRoleTicked(role) {
  return form.value.roles.includes(role)
}
function toggleRole(role) {
  const i = form.value.roles.indexOf(role)
  if (i >= 0) form.value.roles.splice(i, 1)
  else form.value.roles.push(role)
}

const tickedRoleInfo = computed(() =>
  roleGuide.value.filter(g => form.value.roles.includes(g.role)))
</script>

<template>
  <div v-if="!accessReady" class="sc-card p-10 text-center text-sc-text-muted">
    <div class="text-4xl mb-3 animate-spin inline-block"><Icon name="rotate-cw" :size="40" /></div>
    Đang kiểm tra quyền…
  </div>

  <div v-else-if="!isAdmin" class="sc-card p-10 text-center">
    <div class="text-4xl mb-3"><Icon name="shield" :size="40" /></div>
    <h2 class="text-lg font-bold text-sc-navy mb-2">Cần quyền quản lý người dùng</h2>
    <p class="text-sm text-sc-text-muted">
      Chỉ <b>System Manager</b> hoặc <b>SupplyCore Manager</b> mới truy cập được trang này.
    </p>
  </div>

  <div v-else>
    <PageHeader title="Người dùng & Phân quyền" icon="users"
      code="Quản trị người dùng · Phân quyền theo vai"
      :subtitle="`${userList.length} người dùng — ${roleGuide.length} vai trò có hướng dẫn`">
      <template #actions>
        <button @click="loadAll" class="sc-btn-secondary text-sm" title="Tải lại">
          <Icon name="rotate-cw" :size="14" />
        </button>
        <button v-if="isSysAdmin" @click="openCreate" class="sc-btn-primary text-sm">+ Tạo người dùng</button>
      </template>
    </PageHeader>

    <!-- Search + filter -->
    <div class="sc-card p-3 mb-4 flex items-center gap-3">
      <FieldInput v-model="search" placeholder="Tìm theo email / tên..."
        prefix-icon="search"
        class="flex-1 max-w-md" />
    </div>

    <!-- User table -->
    <div class="sc-card overflow-hidden">
      <table class="w-full text-sm">
        <thead class="bg-sc-bg">
          <tr>
            <th class="px-4 py-2 text-left text-xs font-medium text-sc-text-muted">Email / Username</th>
            <th class="px-4 py-2 text-left text-xs font-medium text-sc-text-muted">Họ tên</th>
            <th class="px-4 py-2 text-left text-xs font-medium text-sc-text-muted">Vai trò</th>
            <th class="px-4 py-2 text-left text-xs font-medium text-sc-text-muted">Phạm vi</th>
            <th class="px-4 py-2 text-left text-xs font-medium text-sc-text-muted">Trạng thái</th>
            <th class="px-4 py-2 text-left text-xs font-medium text-sc-text-muted">Đăng nhập gần nhất</th>
            <th class="px-4 py-2 text-right text-xs font-medium text-sc-text-muted">Thao tác</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-sc-border">
          <tr v-if="loading">
            <td colspan="7" class="px-4 py-6 text-center text-sc-text-muted">Đang tải…</td>
          </tr>
          <tr v-else-if="!userList.length">
            <td colspan="7" class="px-4 py-6 text-center text-sc-text-muted">Không có người dùng nào</td>
          </tr>
          <tr v-for="u in userList" :key="u.name" class="hover:bg-sc-bg">
            <td class="px-4 py-2 font-mono text-xs">{{ u.name }}</td>
            <td class="px-4 py-2">{{ u.full_name || '—' }}</td>
            <td class="px-4 py-2">
              <div class="flex flex-wrap gap-1">
                <span v-for="r in u.sc_roles" :key="r"
                  class="text-[10px] px-1.5 py-0.5 rounded bg-sc-royal/10 text-sc-royal font-medium">
                  {{ ROLE_LABEL[r] || r.replace(/^SupplyCore /, '') }}
                </span>
                <span v-if="!u.sc_roles.length" class="text-xs text-sc-text-muted">—</span>
              </div>
            </td>
            <td class="px-4 py-2 text-xs whitespace-nowrap"
              :class="u.scope === 'Chưa gán' ? 'text-sc-warning font-semibold' : 'text-sc-text-muted'">
              {{ u.scope || '—' }}
            </td>
            <td class="px-4 py-2">
              <span class="sc-badge"
                :class="u.enabled ? 'sc-badge-success' : 'sc-badge-neutral'">
                {{ u.enabled ? 'Bật' : 'Tắt' }}
              </span>
            </td>
            <td class="px-4 py-2 text-xs text-sc-text-muted">
              {{ u.last_login ? fmtDateTime(u.last_login) : '—' }}
            </td>
            <td class="px-4 py-2 text-right whitespace-nowrap">
              <button v-if="isSysAdmin" @click="openEdit(u)" class="sc-btn-secondary text-xs" :disabled="u.name === me">Sửa quyền</button>
              <button @click="openEdit(u); switchTab('scope')" class="sc-btn-secondary text-xs ml-1"
                :disabled="u.name === 'Administrator' || (u.name === me && !isSysAdmin)" title="Phạm vi kho, khoa, nhóm hàng">
                <Icon name="warehouse" :size="14" /> Phạm vi
              </button>
              <button v-if="isSysAdmin" @click="doReset(u)" class="sc-btn-secondary text-xs ml-1"
                :disabled="u.name === 'Administrator'" title="Gửi email đặt lại mật khẩu">
                <Icon name="mail" :size="14" />
              </button>
              <button v-if="isSysAdmin" @click="toggleEnabled(u)" class="sc-btn-secondary text-xs ml-1"
                :disabled="u.name === 'Administrator' || u.name === me">
                <Icon :name="u.enabled ? 'ban' : 'play'" :size="14" />
                {{ u.enabled ? 'Tắt' : 'Bật' }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Role legend (compact) -->
    <details class="sc-card mt-5 p-4">
      <summary class="cursor-pointer text-sm font-medium text-sc-navy">
        <Icon name="book" :size="16" /> Danh mục role + chức năng / giới hạn
      </summary>
      <div class="mt-3 grid grid-cols-1 md:grid-cols-2 gap-3">
        <div v-for="r in roleGuide" :key="r.role"
          class="border rounded-lg p-3" :class="dangerColor(r.danger_level)">
          <div class="flex items-start gap-2">
            <span class="w-2 h-2 rounded-full mt-1.5 flex-shrink-0" :class="dangerDot(r.danger_level)"></span>
            <div class="flex-1 min-w-0">
              <div class="font-semibold text-sm">{{ r.role }}</div>
              <div class="text-xs opacity-80">{{ r.vn_name }} · {{ r.scope }}</div>
              <div class="mt-1 text-xs">
                <b>Modules:</b> {{ r.modules.join(', ') }}
              </div>
            </div>
          </div>
        </div>
      </div>
    </details>

    <!-- =================== Modal: Create / Edit =================== -->
    <Modal :open="editing !== null" size="xl"
      :title="editing?.name ? `Phân quyền: ${editing.name}` : 'Tạo người dùng mới'"
      @close="closeModal">
      <div v-if="editing?.name" class="sc-utabs" role="tablist">
        <button v-if="isSysAdmin" role="tab" :aria-selected="modalTab === 'roles'" :class="{ on: modalTab === 'roles' }" @click="switchTab('roles')">Vai trò</button>
        <button role="tab" :aria-selected="modalTab === 'scope'" :class="{ on: modalTab === 'scope' }"
          :disabled="editing.name === 'Administrator'" @click="switchTab('scope')">Phạm vi</button>
      </div>

      <!-- ===== Tab Phạm vi (F02) ===== -->
      <div v-if="modalTab === 'scope'" class="space-y-5">
        <div v-if="scopeLoading || !scope" class="text-sm text-sc-text-muted py-8 text-center">Đang tải…</div>
        <template v-else>
          <p class="text-[13px] text-sc-text-muted">
            Người dùng chỉ thấy và thao tác trên kho, khoa được giao. Lưu thì hệ thống tạo/xóa User Permission tương ứng.
            <span v-if="scope.synced_summary" class="block mt-1">Lần đồng bộ gần nhất: {{ scope.synced_summary }}</span>
          </p>

          <section>
            <label class="sc-uswitch"><input type="checkbox" v-model="scope.all_warehouses" :true-value="1" :false-value="0" /> <b>Mọi kho</b></label>
            <div v-if="!scope.all_warehouses" class="sc-ugrid mt-2">
              <label v-for="w in scopeOpts.warehouses" :key="w.name" class="sc-uchk"
                :class="{ on: scope.warehouses.includes(w.name) || autoWarehouses.includes(w.name) }">
                <input type="checkbox" :checked="scope.warehouses.includes(w.name) || autoWarehouses.includes(w.name)"
                  :disabled="autoWarehouses.includes(w.name) && !scope.warehouses.includes(w.name)"
                  @change="toggleIn(scope.warehouses, w.name)" />
                <span>{{ w.warehouse_name || w.name }}
                  <small>{{ w.warehouse_type }}<template v-if="autoWarehouses.includes(w.name) && !scope.warehouses.includes(w.name)"> · theo khoa</template></small>
                </span>
              </label>
            </div>
          </section>

          <section>
            <label class="sc-uswitch"><input type="checkbox" v-model="scope.all_departments" :true-value="1" :false-value="0" /> <b>Mọi khoa</b></label>
            <div v-if="!scope.all_departments" class="sc-ugrid mt-2">
              <label v-for="d in scopeOpts.departments" :key="d.name" class="sc-uchk" :class="{ on: scope.departments.includes(d.name) }">
                <input type="checkbox" :checked="scope.departments.includes(d.name)" @change="toggleIn(scope.departments, d.name)" />
                <span>{{ d.name }}</span>
              </label>
            </div>
            <p v-if="!scope.all_departments" class="text-[12px] text-sc-text-muted mt-1">Kho thuộc khoa đã chọn tự vào phạm vi kho.</p>
          </section>

          <section>
            <div class="font-semibold text-[14px] mb-1">Nhóm hàng được duyệt</div>
            <p class="text-[12px] text-sc-text-muted mb-2">Để trống = mọi nhóm. Chỉ áp cho bước duyệt, không lọc danh sách.</p>
            <div class="sc-ugrid">
              <label v-for="g in scopeOpts.item_groups.filter(x => !x.is_group)" :key="g.name" class="sc-uchk" :class="{ on: scope.approval_item_groups.includes(g.name) }">
                <input type="checkbox" :checked="scope.approval_item_groups.includes(g.name)" @change="toggleIn(scope.approval_item_groups, g.name)" />
                <span>{{ g.name }}</span>
              </label>
            </div>
          </section>

          <section class="grid grid-cols-2 gap-4 max-w-md">
            <div>
              <label class="sc-label" for="sc-vf">Hiệu lực từ</label>
              <DateInput v-model="scope.valid_from" input-class="sc-input" id="sc-vf" />
            </div>
            <div>
              <label class="sc-label" for="sc-vt">Hiệu lực đến</label>
              <DateInput v-model="scope.valid_to" input-class="sc-input" id="sc-vt" />
            </div>
            <p class="col-span-2 text-[12px] text-sc-text-muted -mt-2">Dùng cho người thay thế khi nghỉ phép; hết hạn thì phạm vi tự thu hồi.</p>
          </section>
        </template>
      </div>

      <div v-else class="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <!-- LEFT: form -->
        <div class="space-y-3">
          <div v-if="!editing?.name">
            <label class="text-xs font-medium text-sc-text-muted block mb-1">
              Email <span class="text-red-500">*</span>
            </label>
            <input v-model="form.email" type="email" class="sc-input w-full"
              placeholder="ten.nv@miyano.com.vn" />
          </div>
          <div v-else class="text-sm">
            <b>{{ editing.name }}</b>
            <span class="text-xs text-sc-text-muted ml-2">(không sửa được email)</span>
          </div>

          <div>
            <label class="text-xs font-medium text-sc-text-muted block mb-1">Họ tên</label>
            <input v-model="form.full_name" type="text" class="sc-input w-full"
              :placeholder="editing?.name ? editing.full_name : 'Nguyễn Văn A'"
              :disabled="!!editing?.name" />
          </div>

          <div v-if="!editing?.name">
            <label class="text-xs font-medium text-sc-text-muted block mb-1">
              Mật khẩu khởi tạo (để trống → gửi welcome email)
            </label>
            <input v-model="form.password" type="text" class="sc-input w-full"
              placeholder="Tự sinh nếu để trống" />
            <label class="flex items-center gap-2 mt-2 text-sm">
              <input type="checkbox" v-model="form.send_welcome" :true-value="1" :false-value="0" />
              Gửi welcome email
            </label>
          </div>

          <hr class="border-sc-border" />

          <!-- LEGEND of ticked roles -->
          <div>
            <h4 class="text-sm font-semibold text-sc-navy mb-2">
              <Icon name="shield" :size="16" /> Giải thích quyền đang chọn ({{ tickedRoleInfo.length }})
            </h4>
            <div v-if="!tickedRoleInfo.length" class="text-xs text-sc-text-muted italic
              border border-dashed border-sc-border rounded-lg p-4 text-center">
              Tick vào role bên phải để xem chức năng + giới hạn ở đây
            </div>
            <div v-else class="space-y-3 max-h-[400px] overflow-y-auto">
              <div v-for="r in tickedRoleInfo" :key="r.role"
                class="border rounded-lg p-3" :class="dangerColor(r.danger_level)">
                <div class="flex items-center gap-2 mb-2">
                  <span class="w-2 h-2 rounded-full" :class="dangerDot(r.danger_level)"></span>
                  <span class="font-semibold text-sm">{{ r.role }}</span>
                  <span v-if="r.danger_level === 'high'"
                    class="text-[10px] px-1.5 py-0.5 rounded bg-red-200 text-red-800 font-bold">
                    <Icon name="alert-triangle" :size="12" /> SIÊU QUYỀN
                  </span>
                </div>
                <div class="text-xs mb-1"><b>{{ r.vn_name }}</b></div>
                <div class="text-xs mb-2 opacity-80"><b>Phạm vi:</b> {{ r.scope }}</div>
                <div class="text-xs mb-2">
                  <div class="font-medium mb-0.5"><Icon name="check-circle" :size="14" /> Chức năng:</div>
                  <ul class="list-disc list-inside space-y-0.5 opacity-90">
                    <li v-for="(d, i) in r.duties" :key="i">{{ d }}</li>
                  </ul>
                </div>
                <div class="text-xs">
                  <div class="font-medium mb-0.5"><Icon name="ban" :size="14" /> Giới hạn:</div>
                  <ul class="list-disc list-inside space-y-0.5 opacity-90">
                    <li v-for="(l, i) in r.limits" :key="i">{{ l }}</li>
                  </ul>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- RIGHT: role checkboxes -->
        <div>
          <h4 class="text-sm font-semibold text-sc-navy mb-2">
            Tick role để gán ({{ form.roles.length }} đã chọn)
          </h4>
          <p class="text-xs text-sc-text-muted mb-3">
            Mỗi role có chức năng + giới hạn riêng — xem giải thích bên trái sau khi tick.
            User có thể có <i>nhiều</i> role; quyền là <b>hợp</b> của tất cả role.
          </p>
          <div class="space-y-1.5 max-h-[480px] overflow-y-auto pr-1">
            <label v-for="r in roleGuide" :key="r.role"
              class="flex items-start gap-3 p-2.5 border rounded-lg cursor-pointer hover:bg-sc-bg transition"
              :class="isRoleTicked(r.role) ? 'border-sc-royal bg-sc-royal/5' : 'border-sc-border'">
              <input type="checkbox" :checked="isRoleTicked(r.role)"
                @change="toggleRole(r.role)" class="mt-1 flex-shrink-0" />
              <span class="w-2 h-2 rounded-full mt-2 flex-shrink-0" :class="dangerDot(r.danger_level)"></span>
              <div class="flex-1 min-w-0">
                <div class="text-sm font-medium text-sc-text">
                  {{ r.role }}
                  <span v-if="r.danger_level === 'high'"
                    class="text-[9px] px-1 py-0.5 rounded bg-red-200 text-red-800 font-bold ml-1"><Icon name="alert-triangle" :size="11" /> TỐI CAO</span>
                </div>
                <div class="text-xs text-sc-text-muted">{{ r.vn_name }}</div>
                <div class="text-[10px] text-sc-text-muted font-mono mt-0.5">
                  {{ r.modules.join(' · ') }}
                </div>
              </div>
            </label>
          </div>
        </div>
      </div>

      <template #footer>
        <button @click="closeModal" class="sc-btn-secondary text-sm" :disabled="formBusy">
          Hủy
        </button>
        <button v-if="modalTab === 'scope'" @click="saveScope" class="sc-btn-primary text-sm" :disabled="formBusy || !scope">
          <Icon name="save" :size="14" /> {{ formBusy ? 'Đang lưu…' : 'Lưu phạm vi' }}
        </button>
        <button v-else-if="isSysAdmin" @click="submitForm" class="sc-btn-primary text-sm" :disabled="formBusy">
          <Icon v-if="!formBusy && editing?.name" name="save" :size="14" />
          {{ formBusy ? 'Đang lưu…' : (editing?.name ? 'Lưu phân quyền' : '+ Tạo người dùng') }}
        </button>
      </template>
    </Modal>
  </div>
</template>

<style scoped>
.sc-utabs { display: flex; gap: 4px; border-bottom: 1px solid rgb(var(--c-border)); margin: -4px 0 16px; }
.sc-utabs button { padding: 8px 14px; font-size: 14px; color: rgb(var(--c-text-muted)); border-bottom: 2px solid transparent; background: none; }
.sc-utabs button.on { color: rgb(var(--c-text)); font-weight: 600; border-bottom-color: rgb(var(--c-royal)); }
.sc-utabs button:disabled { opacity: .4; }
.sc-uswitch { display: inline-flex; gap: 8px; align-items: center; font-size: 14px; cursor: pointer; }
.sc-ugrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 6px; max-height: 260px; overflow: auto; }
.sc-uchk { display: flex; gap: 8px; align-items: flex-start; padding: 7px 10px; border: 1px solid rgb(var(--c-border)); border-radius: 8px; font-size: 13px; cursor: pointer; }
.sc-uchk.on { border-color: rgb(var(--c-royal) / .6); background: rgb(var(--c-royal-50)); }
.sc-uchk small { display: block; color: rgb(var(--c-text-muted)); font-size: 11.5px; }
.sc-uchk input { margin-top: 2px; }
</style>
