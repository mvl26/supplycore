<!-- UX-V06: tab "Tiếp nhận" gom các thao tác hiện trường (mục 0.3 điểm 7): hàng NCC, nhận chuyển kho, ghi nhiệt độ -->
<template>
  <div class="m-chips" style="margin-bottom:12px">
    <router-link v-for="t in tabs" :key="t.to" :to="t.to" class="m-chip" :class="{ 'm-chip--on': route.path === t.to }">
      {{ t.label }}
    </router-link>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useAccessStore } from '../../stores/access'
const route = useRoute()
const access = useAccessStore()
// UX-V34-06: vai không đọc được phiếu nhập (khoa) không thấy tab Hàng NCC
const tabs = computed(() => [
  access.canDoctype('SC Purchase Receipt') && { to: '/m/receiving', label: 'Hàng NCC' },
  { to: '/m/transfer-in', label: 'Chuyển đến' },
  { to: '/m/temperature', label: 'Nhiệt độ' },
].filter(Boolean))
</script>
