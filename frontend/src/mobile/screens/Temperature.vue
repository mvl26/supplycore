<!-- UX-V06 (mục 0.3 điểm 7, F25): ghi nhiệt độ / độ ẩm tại điểm đo trên app di động.
     Danh sách điểm đo trong phạm vi kho (overview) → chọn điểm → nhập số → Lưu (record_reading, cùng kiểm tra web:
     ngoài ngưỡng bắt buộc ghi hành động đã làm, tự mở sự cố + cảnh báo). -->
<template>
  <MPullRefresh :refreshing="loading" @refresh="load">
    <MTopBar title="Tiếp nhận" sub="Ghi nhiệt độ, độ ẩm" />
    <div class="m-page">
      <MReceiveTabs />
      <template v-if="!point">
        <MSkeleton v-if="loading" :count="3" />
        <MErrorState v-else-if="loadError" :message="loadError" @retry="load" />
        <MEmpty v-else-if="!points.length" icon="thermometer" title="Chưa có điểm đo trong phạm vi kho của anh/chị" />
        <ul v-else class="m-list">
          <li v-for="p in points" :key="p.name" class="m-card m-card--tap m-rise" @click="pick(p)">
            <div class="m-card__title">{{ p.point_name || p.name }}</div>
            <div class="m-card__row"><span>Kho</span><b>{{ p.warehouse }}</b></div>
            <div class="m-card__row"><span>Ngưỡng</span><b>{{ rangeText(p) }}</b></div>
            <div class="m-card__row"><span>Lần đo gần nhất</span>
              <b :style="p.last_out_of_range ? 'color:#b91c1c' : ''">
                {{ p.last_reading_time ? lastText(p) : 'Chưa có' }}</b></div>
            <div class="m-card__row"><span>Hôm nay</span><b>{{ p.today_count }} lần</b></div>
            <div v-if="p.open_incident" class="m-card__row"><span>Sự cố</span><b style="color:#b91c1c">{{ p.open_incident }} đang mở</b></div>
          </li>
        </ul>
      </template>

      <template v-else>
        <button class="m-btn m-btn--sm" style="margin-bottom:10px" @click="point = null">
          <Icon name="chevron-left" :size="16" /> Điểm đo
        </button>
        <div class="m-card">
          <div class="m-card__title">{{ point.point_name || point.name }}</div>
          <div class="m-card__row"><span>Kho</span><b>{{ point.warehouse }}</b></div>
          <div class="m-card__row"><span>Ngưỡng</span><b>{{ rangeText(point) }}</b></div>
          <label class="m-field"><span>Nhiệt độ (°C)</span>
            <input v-model="temp" type="number" inputmode="decimal" step="0.1" class="m-input" /></label>
          <label class="m-field"><span>Độ ẩm (%)</span>
            <input v-model="rh" type="number" inputmode="decimal" step="1" class="m-input" /></label>
          <div v-if="outOfRange" style="color:#b91c1c;font-size:13px;margin:4px 0">Ngoài ngưỡng — ghi hành động đã làm</div>
          <label class="m-field"><span>Hành động đã làm{{ outOfRange ? ' *' : '' }}</span>
            <textarea v-model="action" rows="2" class="m-input" placeholder="VD: chỉnh điều hòa, chuyển hàng sang tủ khác"></textarea></label>
          <button class="m-btn m-btn--ok" style="width:100%;margin-top:8px"
            :disabled="saving || (temp === '' && rh === '') || (outOfRange && !action.trim())" @click="save">
            {{ saving ? 'Đang lưu...' : 'Lưu lần đo' }}
          </button>
        </div>
      </template>
    </div>
  </MPullRefresh>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { call } from '../../api'
import { useToastStore } from '../../stores/toast'
import { fmtDateTime } from '../../utils'
import Icon from '../../components/Icon.vue'
import MTopBar from '../ui/MTopBar.vue'
import MSkeleton from '../ui/MSkeleton.vue'
import MEmpty from '../ui/MEmpty.vue'
import MErrorState from '../ui/MErrorState.vue'
import MPullRefresh from '../ui/MPullRefresh.vue'
import MReceiveTabs from '../ui/MReceiveTabs.vue'

const toast = useToastStore()
const points = ref([])
const loading = ref(false)
const loadError = ref('')
const point = ref(null)
const temp = ref('')
const rh = ref('')
const action = ref('')
const saving = ref(false)

const num = (v) => (v === null || v === undefined || v === '' ? null : Number(v))
function rangeText(p) {
  const t = (num(p.temp_min) !== null || num(p.temp_max) !== null) ? `${p.temp_min ?? ''}–${p.temp_max ?? ''} °C` : ''
  const h = (num(p.rh_max) || num(p.rh_min)) ? `RH ${p.rh_min ?? ''}–${p.rh_max ?? ''} %` : ''  // UX-V85: 0–0 = không theo dõi độ ẩm
  return [t, h].filter(Boolean).join(', ') || '—'
}
function lastText(p) {
  const v = [p.last_temperature != null ? `${p.last_temperature} °C` : '', p.last_humidity != null ? `${p.last_humidity} %` : '']
  return `${v.filter(Boolean).join(' · ')} lúc ${fmtDateTime(p.last_reading_time)}`
}
// Gợi ý trên máy; server vẫn là nơi quyết định (F25-AC01)
const outOfRange = computed(() => {
  const p = point.value; if (!p) return false
  const t = num(temp.value), h = num(rh.value)
  const bad = (v, lo, hi) => v !== null && ((num(lo) !== null && v < num(lo)) || (num(hi) !== null && v > num(hi)))
  return bad(t, p.temp_min, p.temp_max) || bad(h, p.rh_min, p.rh_max)
})

async function load() {
  loading.value = true; loadError.value = ''
  try { points.value = await call('supplycore.utils.env_monitor.overview') || [] }
  catch (e) { loadError.value = e.message }
  finally { loading.value = false }
}
function pick(p) { point.value = p; temp.value = ''; rh.value = ''; action.value = '' }

async function save() {
  saving.value = true
  try {
    const res = await call('supplycore.utils.env_monitor.record_reading', {
      point: point.value.name, temperature: temp.value, humidity: rh.value, action_taken: action.value,
    })
    if (res.out_of_range) toast.warning(`Đã lưu ${res.name} — ngoài ngưỡng (${res.range})${res.incident ? ', mở sự cố ' + res.incident : ''}`)
    else toast.success(`Đã lưu ${res.name}`)
    point.value = null
    await load()
  } catch (e) { toast.error(e.message) }
  finally { saving.value = false }
}

onMounted(load)
</script>
