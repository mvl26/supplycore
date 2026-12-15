// F03 — số chứng từ "Chờ tôi duyệt" (badge trên sidebar / topbar / app di động)
import { defineStore } from 'pinia'
import { approval } from '../api'

export const useApprovalStore = defineStore('approval', {
  state: () => ({ count: 0, overdue: 0, loadedAt: 0 }),
  actions: {
    set(count, overdue = 0) { this.count = count; this.overdue = overdue; this.loadedAt = Date.now() },
    async refresh() {
      try {
        const r = await approval.myPendingCount()
        this.set(r?.count || 0, r?.overdue || 0)
      } catch { /* không có quyền / offline — giữ số cũ */ }
    },
  },
})
