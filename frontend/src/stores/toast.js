import { defineStore } from 'pinia'

let _id = 0

// UX-U02: mã kỹ thuật (SC-E-PR-MISSING-EXPIRY:, (Mã: SC-E103)) không hiện cho người dùng — chỉ ghi console
export function cleanMessage(msg) {
  if (msg == null) return ''
  const raw = String(msg)
  const txt = raw
    .replace(/\(\s*Mã(?: lỗi)?:\s*SC-E[\w-]*\s*\)/gi, '')
    .replace(/(^|\n|[.;]\s+)\s*\[?SC-E[\w-]*\]?\s*[:—-]\s*/g, '$1')
    .replace(/[ \t]+\n/g, '\n').replace(/\n{2,}/g, '\n').trim()
  if (txt !== raw.trim()) { try { console.warn('[SupplyCore]', raw) } catch (e) {} }
  return txt
}

export const useToastStore = defineStore('toast', {
  state: () => ({ toasts: [] }),
  actions: {
    // timeout 0 = giữ đến khi người dùng đóng. items = danh sách lỗi hiển thị một lần.
    push(msg, variant = 'info', timeout = 4000, items = null) {
      const text = cleanMessage(msg)
      const list = (items || []).map(cleanMessage).filter(Boolean)
      // Cùng một lỗi bấm Lưu nhiều lần → không chồng thêm thẻ
      const dup = this.toasts.find(t => t.msg === text && t.variant === variant && JSON.stringify(t.items) === JSON.stringify(list))
      if (dup) return dup.id
      const id = ++_id
      this.toasts.push({ id, msg: text, variant, items: list })
      if (timeout) setTimeout(() => this.dismiss(id), timeout)
      return id
    },
    // UX-V28-06: thao tác thành công thì lỗi cũ không còn đúng — dọn các thẻ lỗi đang mở
    success(msg) { this.toasts = this.toasts.filter(t => t.variant !== 'error'); return this.push(msg, 'success') },
    warning(msg) { return this.push(msg, 'warning', 8000) },
    // Lỗi không tự tắt; nhiều dòng (server trả nhiều thông báo) → hiện thành danh sách
    error(msg, items = null) {
      const lines = cleanMessage(msg).split('\n').map(s => s.trim()).filter(Boolean)
      if (!items && lines.length > 1) return this.push('Chưa lưu được:', 'error', 0, lines)
      return this.push(msg, 'error', 0, items)
    },
    dismiss(id)  { this.toasts = this.toasts.filter(t => t.id !== id) },
    clearErrors() { this.toasts = this.toasts.filter(t => t.variant !== 'error') },
  },
})
