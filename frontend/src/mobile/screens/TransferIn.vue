<!-- UX-V06 (mục 0.3 điểm 7, F28): xác nhận nhận chuyển kho trên app di động.
     Danh sách Chờ nhận trong phạm vi kho (waiting_list) → mở phiếu → nhập Thực nhận / Hỏng → Xác nhận
     (confirm_on_mobile: tạo + ghi sổ SC Transfer Receipt, cùng kiểm tra như bản web). -->
<template>
  <MPullRefresh :refreshing="loading" @refresh="load">
    <MTopBar title="Tiếp nhận" sub="Hàng chuyển đến chờ nhận" />
    <div class="m-page">
      <MReceiveTabs />
      <template v-if="!current">
        <MSkeleton v-if="loading" :count="3" />
        <MErrorState v-else-if="loadError" :message="loadError" @retry="load" />
        <MEmpty v-else-if="!rows.length" icon="truck" title="Không có hàng chuyển đến chờ nhận"
          sub="Phiếu xuất chuyển hai bước sẽ hiện ở đây khi kho xuất đã gửi hàng" />
        <ul v-else class="m-list">
          <li v-for="r in rows" :key="r.name" class="m-card m-card--tap m-rise" @click="open(r)">
            <div class="m-card__title">{{ r.name }}</div>
            <div class="m-card__row"><span>Từ kho</span><b>{{ r.from_warehouse }}</b></div>
            <div class="m-card__row"><span>Đến kho</span><b>{{ r.to_warehouse }}</b></div>
            <div class="m-card__row"><span>Số lượng</span><b>{{ fmtQty(r.total_qty) }}</b></div>
            <div class="m-card__row"><span>Đã gửi</span>
              <b :style="r.hours >= 24 ? 'color:#b91c1c' : ''">{{ r.hours }} giờ trước</b></div>
          </li>
        </ul>
      </template>

      <template v-else>
        <button class="m-btn m-btn--sm" style="margin-bottom:10px" @click="current = null">
          <Icon name="chevron-left" :size="16" /> Danh sách
        </button>
        <div class="m-card">
          <div class="m-card__title">{{ current.name }}</div>
          <div class="m-card__row"><span>Từ kho</span><b>{{ current.from_warehouse }}</b></div>
          <div class="m-card__row"><span>Đến kho</span><b>{{ current.to_warehouse }}</b></div>
        </div>
        <MSkeleton v-if="opening" :count="2" />
        <ul v-else class="m-list">
          <li v-for="it in items" :key="it.idx" class="m-card">
            <div class="m-card__title">{{ it.item_name || it.item }}</div>
            <div class="m-muted" style="font-size:12px">{{ it.item }}{{ it.batch_no ? ' · lô ' + it.batch_no : '' }}</div>
            <div class="m-card__row"><span>SL gửi</span><b>{{ fmtQty(it.qty_sent) }} {{ it.uom || '' }}</b></div>
            <label class="m-field"><span>Thực nhận (còn tốt)</span>
              <input v-model.number="it.qty_received" type="number" inputmode="decimal" min="0" class="m-input" /></label>
            <label class="m-field"><span>Hỏng</span>
              <input v-model.number="it.qty_damaged" type="number" inputmode="decimal" min="0" class="m-input" /></label>
            <div v-if="over(it)" style="color:#b91c1c;font-size:12px">Nhận + hỏng vượt SL gửi ({{ fmtQty(it.qty_sent) }})</div>
            <div v-else-if="short(it) > 0" class="m-muted" style="font-size:12px">
              Thiếu {{ fmtQty(short(it)) }} — phần thiếu ở lại kho Đang chuyển, quản lý kho xử lý sau</div>
            <label v-if="it.qty_damaged > 0 || short(it) > 0" class="m-field"><span>Ghi chú</span>
              <input v-model="it.note" class="m-input" placeholder="Tình trạng hàng, nguyên nhân" /></label>
          </li>
        </ul>
        <button class="m-btn m-btn--ok" style="width:100%;margin-top:8px" :disabled="saving || opening || items.some(over)"
          @click="confirm">
          {{ saving ? 'Đang ghi...' : 'Xác nhận đã nhận hàng' }}
        </button>
      </template>
    </div>
  </MPullRefresh>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { call, getDoc } from '../../api'
import { useToastStore } from '../../stores/toast'
import { fmtQty } from '../../utils'
import Icon from '../../components/Icon.vue'
import MTopBar from '../ui/MTopBar.vue'
import MSkeleton from '../ui/MSkeleton.vue'
import MEmpty from '../ui/MEmpty.vue'
import MErrorState from '../ui/MErrorState.vue'
import MPullRefresh from '../ui/MPullRefresh.vue'
import MReceiveTabs from '../ui/MReceiveTabs.vue'
import { notifySuccess } from '../native'

const toast = useToastStore()
const rows = ref([])
const loading = ref(false)
const loadError = ref('')
const current = ref(null)
const items = ref([])
const opening = ref(false)
const saving = ref(false)

const over = (it) => Number(it.qty_received || 0) + Number(it.qty_damaged || 0) > Number(it.qty_sent || 0)
const short = (it) => Number(it.qty_sent || 0) - Number(it.qty_received || 0) - Number(it.qty_damaged || 0)

async function load() {
  loading.value = true; loadError.value = ''
  try { rows.value = await call('supplycore.utils.transfer_receipt.waiting_list') || [] }
  catch (e) { loadError.value = e.message }
  finally { loading.value = false }
}

async function open(r) {
  current.value = r; opening.value = true; items.value = []
  try {
    // Phiếu xác nhận nháp (SL thực nhận mặc định = SL gửi); xác nhận mới ghi sổ
    const name = await call('supplycore.utils.transfer_receipt.make_receipt', { transfer: r.name })
    const d = await getDoc('SC Transfer Receipt', name)
    items.value = (d.items || []).map(x => ({ idx: x.idx, item: x.item, item_name: x.item_name, batch_no: x.batch_no, uom: x.uom,
      qty_sent: x.qty_sent, qty_received: x.qty_received, qty_damaged: x.qty_damaged || 0, note: x.note || '' }))
  } catch (e) { toast.error(e.message); current.value = null }
  finally { opening.value = false }
}

async function confirm() {
  saving.value = true
  try {
    const res = await call('supplycore.utils.transfer_receipt.confirm_on_mobile', {
      transfer: current.value.name,
      rows: items.value.map(({ idx, qty_received, qty_damaged, note }) => ({ idx, qty_received, qty_damaged, note })),
    })
    notifySuccess?.()
    toast.success(`Đã xác nhận ${res.name}${res.result ? ' — ' + res.result : ''}`)
    current.value = null
    await load()
  } catch (e) { toast.error(e.message) }
  finally { saving.value = false }
}

onMounted(load)
</script>
