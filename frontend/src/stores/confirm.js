import { defineStore } from 'pinia'

// U-10: một kiểu hộp xác nhận cho cả app (thay confirm() của trình duyệt).
// ask({ title, message, details: [..], confirmText, danger, reasonLabel }) → Promise<false | { reason }>
export const useConfirmStore = defineStore('confirm', {
  state: () => ({ open: false, opts: {}, reason: '', _resolve: null }),
  actions: {
    ask(opts) {
      if (this._resolve) this._resolve(false)
      this.opts = { confirmText: 'Đồng ý', cancelText: 'Quay lại', ...opts }
      this.reason = ''
      this.open = true
      return new Promise(res => { this._resolve = res })
    },
    accept() {
      if (this.opts.reasonLabel && this.reason.trim().length < (this.opts.reasonMin ?? 5)) return
      this.open = false
      this._resolve?.({ reason: this.reason.trim() }); this._resolve = null
    },
    dismiss() { this.open = false; this._resolve?.(false); this._resolve = null },
  },
})

export const askConfirm = (opts) => useConfirmStore().ask(opts)
