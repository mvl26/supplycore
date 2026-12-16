<script setup>
/**
 * ApproveDocs.vue — Màn hình Duyệt phiếu (mobile).
 *
 * F03: đọc cùng dữ liệu với trang "Chờ tôi duyệt" của SPA (supplycore.api.approval.my_pending):
 * chỉ liệt kê chứng từ đang ở bậc mà người dùng duyệt được (vai trò, ủy quyền, phạm vi F02,
 * không phải người lập, không vừa duyệt bậc trước). Duyệt / Từ chối qua ApprovalCard.
 */

import { ref, computed, watch, onUnmounted } from 'vue'
import { approval as approvalApi, getDoc } from '../../api'
import { pushBack, popBack } from '../backHandler'
import { useToastStore } from '../../stores/toast'
import { useApprovalStore } from '../../stores/approval'
import ApprovalCard from '../../components/ApprovalCard.vue'
import Icon from '../../components/Icon.vue'
import MTopBar from '../ui/MTopBar.vue'
import MBadge from '../ui/MBadge.vue'
import MSkeleton from '../ui/MSkeleton.vue'
import MEmpty from '../ui/MEmpty.vue'
import MErrorState from '../ui/MErrorState.vue'
import MPullRefresh from '../ui/MPullRefresh.vue'
import { tapLight, notifySuccess } from '../native'
import { fmtVND } from '../../utils'

const toast = useToastStore()
const badge = useApprovalStore()

// ── State ───────────────────────────────────────────────────────────────────
const allRows       = ref([])
const doctypes      = ref([])
const activeDoctype = ref('')       // '' = tất cả
const loading       = ref(false)
const hasError      = ref(false)

const activeDoc     = ref(null)     // { doctype, name, ...summary }
const detailLoading = ref(false)
let openDocSeq = 0

const rows = computed(() => allRows.value.filter(r => !activeDoctype.value || r.doctype === activeDoctype.value))
const countBy = computed(() => allRows.value.reduce((m, r) => ((m[r.doctype] = (m[r.doctype] || 0) + 1), m), {}))

// ── Methods ──────────────────────────────────────────────────────────────────
async function loadList() {
  loading.value = true
  hasError.value = false
  try {
    const r = await approvalApi.myPending()
    allRows.value = r.rows || []
    doctypes.value = (r.doctypes || []).filter(d => countBy.value[d.doctype])
    badge.set(allRows.value.length, allRows.value.filter(x => x.overdue).length)
  } catch (e) {
    hasError.value = true
    toast.error(e.message ?? 'Lỗi tải danh sách')
  } finally {
    loading.value = false
  }
}

function selectDoctype(dt) {
  tapLight()
  ++openDocSeq
  activeDoctype.value = dt
  activeDoc.value = null
}

async function openDoc(r) {
  tapLight()
  const tok = ++openDocSeq
  detailLoading.value = true
  activeDoc.value = { ...r }
  try {
    const doc = await getDoc(r.doctype, r.name)
    if (tok !== openDocSeq || !activeDoc.value || activeDoc.value.name !== r.name) return
    activeDoc.value = { ...r, doc }
  } catch (e) {
    if (tok !== openDocSeq) return
    toast.error(e.message ?? 'Lỗi tải chi tiết')
    activeDoc.value = null
  } finally {
    if (tok === openDocSeq) detailLoading.value = false
  }
}

function back() {
  ++openDocSeq
  activeDoc.value = null
}

async function onChanged(info) {
  // Duyệt xong bậc của mình / từ chối → về danh sách
  if (info?.can_approve) return
  notifySuccess()
  ++openDocSeq
  activeDoc.value = null
  await loadList()
}

watch(activeDoc, (v) => {
  if (v) pushBack(back)
  else popBack(back)
})
onUnmounted(() => popBack(back))

loadList()
</script>

<template>
  <MPullRefresh :refreshing="loading" @refresh="loadList">

    <MTopBar title="Duyệt phiếu" :sub="allRows.length ? `${allRows.length} phiếu chờ anh/chị duyệt` : 'Phiếu chờ phê duyệt'" />

    <div class="m-page">

      <div v-if="doctypes.length > 1" class="m-chips">
        <button :class="['m-chip', !activeDoctype ? 'm-chip--on' : '']" :disabled="detailLoading" @click="selectDoctype('')">
          Tất cả ({{ allRows.length }})
        </button>
        <button v-for="d in doctypes" :key="d.doctype" :class="['m-chip', d.doctype === activeDoctype ? 'm-chip--on' : '']"
          :disabled="detailLoading" @click="selectDoctype(d.doctype)">
          {{ d.label }} ({{ countBy[d.doctype] }})
        </button>
      </div>

      <!-- ── LIST VIEW ─────────────────────────────────────────────────── -->
      <template v-if="!activeDoc">
        <MSkeleton v-if="loading" :count="4" />
        <MErrorState v-else-if="hasError" @retry="loadList" />
        <ul v-else-if="rows.length" class="m-list">
          <li v-for="r in rows" :key="r.doctype + r.name" class="m-card m-card--tap m-rise" @click="openDoc(r)">
            <div class="m-card__title">{{ r.name }}</div>
            <div class="m-card__row"><span>Loại</span><b>{{ r.label }}</b></div>
            <div v-if="r.party" class="m-card__row"><span>Đối tượng</span><b>{{ r.party }}</b></div>
            <div v-if="r.amount != null" class="m-card__row"><span>Số tiền</span><b>{{ fmtVND(r.amount) }}</b></div>
            <div class="m-card__row"><span>Người lập</span><b>{{ r.owner_name }}</b></div>
            <div class="m-card__row" style="margin-top:4px">
              <MBadge :status="r.overdue ? 'Overdue' : 'Pending'" :label="r.overdue ? 'Quá hạn' : `Chờ bậc ${r.step_no}/${r.steps_total}`" />
              <Icon name="chevron-right" :size="16" class="m-card__chev" />
            </div>
          </li>
        </ul>
        <MEmpty v-else icon="clipboard-check" title="Không có phiếu chờ duyệt" sub="Tất cả phiếu đã được xử lý." />
      </template>

      <!-- ── DETAIL VIEW ───────────────────────────────────────────────── -->
      <template v-else>
        <button class="m-btn m-btn--ghost m-btn--sm" style="align-self:flex-start" @click="back">
          <Icon name="chevron-left" :size="16" />
          Quay lại
        </button>

        <div class="m-card">
          <div class="m-card__title" style="font-size:16px;margin-bottom:8px">{{ activeDoc.name }}</div>
          <div class="m-card__row"><span>Loại</span><b>{{ activeDoc.label }}</b></div>
          <div v-if="activeDoc.party" class="m-card__row"><span>Đối tượng</span><b>{{ activeDoc.party }}</b></div>
          <div v-if="activeDoc.warehouse" class="m-card__row"><span>Kho</span><b>{{ activeDoc.warehouse }}</b></div>
          <div v-if="activeDoc.amount != null" class="m-card__row"><span>Số tiền</span><b>{{ fmtVND(activeDoc.amount) }}</b></div>
          <div class="m-card__row"><span>Người lập</span><b>{{ activeDoc.owner_name }}</b></div>
          <div v-if="activeDoc.doc?.items?.length" class="m-card__row"><span>Số dòng hàng</span><b>{{ activeDoc.doc.items.length }}</b></div>
        </div>

        <MSkeleton v-if="detailLoading" :count="2" />
        <ApprovalCard v-else :doctype="activeDoc.doctype" :name="activeDoc.name" compact @changed="onChanged" />
      </template>

    </div>
  </MPullRefresh>
</template>
