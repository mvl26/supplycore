// Detail-view configs — per-doctype renderer description.
// Driven by DetailViewGeneric.vue. Each config follows FC pattern:
// hero + tiles + sections + optional approval timeline + items table.
//
// Field accessor `(d) => ...` runs against the loaded doc.

import { fmtDate, fmtDateTime, fmtNumber, fmtVND, userFullName } from './utils'
import { statusLabel } from './modules'
// UX-R6-G2-08: nhãn tiếng Việt cho giá trị đã lưu của bảng phát hiện (phiếu điều tra) — khớp FINDING_VI phía máy chủ
const FINDING_VI = { 'Large Qty Change': 'Biến động số lượng lớn', 'Off-Hours': 'Ngoài giờ làm việc',
  'Cancelled Without Reason': 'Hủy không ghi lý do', 'Modified After Submit': 'Sửa sau khi ghi sổ',
  'Repeated User Pattern': 'Một người thao tác lặp lại', 'Balance Mismatch': 'Lệch số dư', 'Backdated Entry': 'Ghi lùi ngày',
  'Negative Balance': 'Tồn âm', 'Zero Qty': 'Số lượng 0', 'Missing Batch': 'Thiếu lô' }
const SEVERITY_VI = { Low: 'Thấp', Medium: 'Trung bình', High: 'Cao', Critical: 'Nghiêm trọng' }
const ACTION_VI = { Locked: 'Đã khóa tài khoản', Adjusted: 'Đã điều chỉnh', Noted: 'Đã ghi nhận', Dismissed: 'Bỏ qua' }

// UX-R4-G1-04: không cộng lẫn số lượng khác ĐVT — một ĐVT thì trả số, nhiều ĐVT thì trả chuỗi "1.800 Cái + 1.200 Đôi"
function qtyByUom(items, field) {
  const m = new Map()
  for (const r of items || []) m.set(r.uom || '', (m.get(r.uom || '') || 0) + (Number(r[field]) || 0))
  if (m.size <= 1) return [...m.values()][0] || 0
  return [...m.entries()].map(([u, q]) => `${fmtNumber(q)} ${u}`.trim()).join(' + ')
}
const mixedUom = (items) => new Set((items || []).map((r) => r.uom || '')).size > 1
// UX-R3-G1-07: tên khoa đã có chữ "Khoa" thì không thêm ("Khoa Khoa Nội tổng hợp")
const _deptLabel = (n) => (/^khoa\s/i.test(String(n || '').trim()) ? String(n).trim() : `Khoa ${n}`)

// UX-V84: so ngày lịch (không lấy giờ hiện tại) — tránh lệch 1 ngày
const _ymd = (x) => { const d = x instanceof Date ? x : new Date(x); return x instanceof Date
  ? Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) : Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()) }
const today = () => new Date()
const daysBetween = (a, b) => Math.round((_ymd(b) - _ymd(a)) / 86400000)

// ---------- Shared status resolvers -----------------------------------------

function approvalStatus(d, opts = {}) {
  const ds = d.docstatus
  if (ds === 2) return { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' }
  if (ds === 1) {
    if (opts.submittedLabel) return { label: opts.submittedLabel, cls: 'sc-badge-success', icon: 'check-circle-2' }
    return { label: 'Đã duyệt', cls: 'sc-badge-success', icon: 'check-circle-2' }
  }
  const stage = d.approval_stage
  if (stage === 'Approved') return { label: 'Đã duyệt — chờ kích hoạt', cls: 'sc-badge-info', icon: 'check' }
  if (stage === 'Executive Review') return { label: 'Chờ Lãnh đạo', cls: 'sc-badge-warning', icon: 'clock' }
  if (stage === 'Manager Review') return { label: 'Chờ Quản lý', cls: 'sc-badge-warning', icon: 'clock' }
  if (stage === 'Rejected') return { label: 'Đã từ chối', cls: 'sc-badge-critical', icon: 'x-circle' }
  return { label: 'Bản nháp', cls: 'sc-badge-neutral', icon: 'file' }
}

// UX-R10-G3-12: "Từ chối" do người duyệt / KTT TRẢ LẠI người lập sửa (dòng nhật ký cuối là "Trả lại") — ghi
// "Đã trả lại để sửa", không ghi "Bị từ chối" như bị bác hẳn
export function wasReturned(d) {
  const log = d?.approval_log
  return Array.isArray(log) && log.length > 0 && log[log.length - 1].action === 'Trả lại'
}
function rejectedBadge(d) {
  return wasReturned(d) ? { label: 'Đã trả lại để sửa', cls: 'sc-badge-warning', icon: 'rotate-cw' }
    : { label: 'Bị từ chối', cls: 'sc-badge-critical', icon: 'x-circle' }
}

// UX-V27-07: nhãn cho chứng từ chưa ghi sổ theo bước duyệt
function approvalDraft(d) {
  if (d.approval_status === 'Chờ duyệt') return { label: 'Chờ duyệt', cls: 'sc-badge-warning', icon: 'clock' }
  if (d.approval_status === 'Đã duyệt') return { label: 'Đã duyệt — chờ ghi sổ', cls: 'sc-badge-info', icon: 'check' }
  if (d.approval_status === 'Từ chối') return rejectedBadge(d)
  return { label: 'Bản nháp', cls: 'sc-badge-neutral', icon: 'file' }
}

function statusByField(d, map) {
  // UX-V27-07: nháp đang trong quy trình duyệt — không ghi "Bản nháp"
  if (d.docstatus === 0 && ['Draft', 'Nháp', ''].includes(d.status || '')) {
    if (d.approval_status === 'Chờ duyệt') return { label: 'Chờ duyệt', cls: 'sc-badge-warning', icon: 'clock' }
    if (d.approval_status === 'Đã duyệt') return { label: 'Đã duyệt — chờ ghi sổ', cls: 'sc-badge-info', icon: 'check' }
    if (d.approval_status === 'Từ chối') return rejectedBadge(d)
  }
  const v = d.status || ''
  return map[v] || { label: v || '—', cls: 'sc-badge-neutral', icon: 'circle' }
}

// ---------- Configs ---------------------------------------------------------

// UX-V80-02: số đếm chốt = lần 3 > lần 2 > lần 1 (giống final_count_qty phía máy chủ)
const _icsFinal = (r) => Number(r.final_qty) || Number(r.third_count_qty) || ((r.counted_by_2 || Number(r.recount_actual_qty)) ? Number(r.recount_actual_qty) : Number(r.actual_qty || 0))

export const DETAIL_CONFIGS = {

  // ===== Financial: PO ======================================================
  'SC Purchase Order': {
    icon: 'shopping-cart',
    accentLabel: 'Đơn đặt hàng',
    title: (d) => d.supplier_name || d.supplier || '—',
    subtitleMono: (d) => d.name,
    meta: [
      { icon: 'calendar', text: (d) => d.transaction_date ? `Ngày PO ${fmtDate(d.transaction_date)}` : null },
      { icon: 'truck', text: (d) => d.schedule_date ? `Hẹn giao ${fmtDate(d.schedule_date)}` : null },
      { icon: 'warehouse', text: (d) => d.to_warehouse ? `Kho nhận ${d.to_warehouse}` : null },
      { icon: 'file-text', text: (d) => d.framework_contract ? `HĐ ${d.framework_contract}` : null },
      // UX-V79: thẻ tóm tắt nói rõ đơn đã duyệt đã gửi NCC chưa (khớp nhãn đầu trang)
      { icon: 'mail', text: (d) => d.docstatus === 1 && !['Cancelled', 'Closed', 'Completed'].includes(d.status) ? (d.sent_to_supplier_at ? 'Đã gửi NCC' : 'Chưa gửi NCC') : null },
    ],
    status: (d) => {
      if (d.docstatus === 2) return { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' }
      if (d.docstatus === 1) {
        return statusByField(d, {
          'To Receive': { label: 'Đã gửi NCC — chờ nhận', cls: 'sc-badge-info', icon: 'send' },
          'Partially Received': { label: 'Nhận một phần', cls: 'sc-badge-warning', icon: 'package' },
          'Received': { label: 'Đã nhận đủ', cls: 'sc-badge-success', icon: 'check-circle-2' },
          'Closed': { label: 'Đóng', cls: 'sc-badge-neutral', icon: 'check' },
        })
      }
      // UX-V10-02: một tên cho bước sau duyệt — "Phát hành đơn"
      if (d.approval_status === 'Đã duyệt') return { label: 'Đã duyệt — chờ phát hành đơn', cls: 'sc-badge-info', icon: 'check' }
      if (d.approval_status === 'Chờ duyệt') return { label: 'Chờ duyệt', cls: 'sc-badge-warning', icon: 'clock' }
      if (d.approval_status === 'Từ chối') return rejectedBadge(d)
      return approvalStatus(d)
    },
    tiles: [
      { icon: 'wallet', label: 'Tổng giá trị', value: (d) => d.grand_total, fmt: 'moneyShort',
        sublabel: (d) => d.grand_total ? fmtVND(d.grand_total) : null },
      { icon: 'list', label: 'Số dòng vật tư', value: (d) => (d.items || []).length, fmt: 'number' },
      { icon: 'boxes', label: 'Tổng SL đặt', value: (d) => mixedUom(d.items) ? qtyByUom(d.items, 'qty') : d.total_qty, fmt: 'number' },
      { icon: 'package-check', label: 'Đã nhận',
        value: (d) => qtyByUom(d.items, 'received_qty'),
        fmt: 'number',
        sublabel: (d) => {
          if (mixedUom(d.items)) {  // UX-R4-G1-04: % theo từng dòng (mỗi dòng một ĐVT)
            const its = d.items || []
            const full = its.filter((r) => (Number(r.received_qty) || 0) >= (Number(r.qty) || 0)).length
            return `${full}/${its.length} dòng đã nhận đủ`
          }
          const total = Number(d.total_qty) || 0
          const got = (d.items || []).reduce((s, r) => s + (Number(r.received_qty) || 0), 0)
          return total > 0 ? `${((got / total) * 100).toFixed(1).replace('.', ',')}% tổng SL` : null
        },
        accent: (d) => {
          const its = d.items || []
          return its.length && its.every((r) => (Number(r.received_qty) || 0) >= (Number(r.qty) || 0)) ? 'emerald' : 'default'
        },
      },
    ],
    sections: [
      { title: 'Điều khoản & tham chiếu', icon: 'file-signature', fields: [
        { label: 'Thanh toán', value: (d) => d.payment_terms },
        { label: 'Giao hàng', value: (d) => d.delivery_terms, pre: true },
        { label: 'HĐ khung', value: (d) => d.framework_contract,
          link: (d) => d.framework_contract ? `/doc/Framework Contract/${d.framework_contract}` : null },
        { label: 'Lệnh xuất', value: (d) => d.release_order },
        { label: 'Yêu cầu vật tư', value: (d) => d.material_request,
          link: (d) => d.material_request ? `/doc/SC Material Request/${d.material_request}` : null },
        { label: 'Lệch giá', value: (d) => d.has_price_variance ? 'Có — kiểm tra dòng có cảnh báo' : '—' },
      ]},
    ],
    // UX-V10-02: các bậc duyệt thật nằm ở khối Phê duyệt (F03); ở đây chỉ còn các mốc sau duyệt
    approval: (d) => [
      { title: 'Phát hành đơn', by: null, at: null, done: d.docstatus === 1 },
      { title: 'Gửi NCC', by: null, at: d.sent_to_supplier_at, done: !!d.sent_to_supplier_at },
      { title: 'NCC xác nhận', by: null, at: null, done: !!d.supplier_confirmation_received },
    ],
    items: {
      field: 'items',
      label: 'Danh mục vật tư',
      icon: 'package',
      columns: [
        { label: 'Mã VT', accessor: 'item', mono: true, anchor: 'navy' },
        { label: 'Tên vật tư', accessor: 'item_name', max: true },
        { label: 'ĐVT', accessor: 'uom', align: 'center', anchor: 'muted' },
        { label: 'SL đặt', accessor: 'qty', align: 'right', fmt: 'number' },
        { label: 'Đã nhận', accessor: 'received_qty', align: 'right', fmt: 'number' },
        { label: 'Đơn giá', accessor: 'rate', align: 'right', fmt: 'money' },
        { label: 'Thành tiền', accessor: 'amount', align: 'right', fmt: 'money', anchor: 'navy' },
      ],
      totals: [null, null, null, 'qty', 'received_qty', null, 'amount'],
    },
  },

  // ===== Financial: PR ======================================================
  'SC Purchase Receipt': {
    icon: 'package-check',
    accentLabel: (d) => d?.is_return ? 'Phiếu trả NCC' : 'Phiếu nhập kho',  // UX-V36-10
    title: (d) => d.supplier_name || d.supplier || '—',
    subtitleMono: (d) => d.name,
    meta: [
      { icon: 'calendar', text: (d) => d.posting_date ? `${d.is_return ? 'Trả' : 'Nhập'} ${fmtDate(d.posting_date)}` : null },
      { icon: 'warehouse', text: (d) => d.to_warehouse ? (/^kho/i.test(d.to_warehouse) ? d.to_warehouse : `Kho ${d.to_warehouse}`) : null },  // UX-R2-G2-07: bỏ lặp "Kho Kho"
      { icon: 'file-text', text: (d) => d.purchase_order ? `PO ${d.purchase_order}` : null },
      { icon: 'undo-2', text: (d) => d.is_return ? 'Phiếu trả NCC' : null },
    ],
    status: (d) => {
      if (d.docstatus === 2) return { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' }
      if (d.docstatus === 0) return approvalDraft(d)
      if (d.qc_required && d.qc_status === 'Pending') return { label: 'Chờ KCS', cls: 'sc-badge-warning', icon: 'shield-alert' }
      if (d.qc_status === 'Rejected') return { label: 'QC từ chối', cls: 'sc-badge-critical', icon: 'shield-x' }
      if (d.is_return) return { label: 'Trả NCC', cls: 'sc-badge-info', icon: 'undo-2' }
      return { label: 'Đã nhập kho', cls: 'sc-badge-success', icon: 'check-circle-2' }
    },
    tiles: [
      { icon: 'wallet', label: 'Tổng giá trị', value: (d) => d.total_value, fmt: 'moneyShort' },
      { icon: 'boxes', label: 'Tổng SL', value: (d) => d.total_qty, fmt: 'number' },
      { icon: 'list', label: 'Số dòng', value: (d) => (d.items || []).length, fmt: 'number' },
      { icon: 'alert-triangle', label: 'Nhận vượt', when: (d) => !d.is_return,  // UX-V36-10
        value: (d) => d.has_over_receipt ? 'Có' : '—',
        sublabel: (d) => d.has_over_receipt
          ? (d.over_receipt_acknowledged ? 'Trưởng phòng VT đã xác nhận' : 'Chưa xác nhận')
          : null,
        accent: (d) => d.has_over_receipt && !d.over_receipt_acknowledged ? 'amber' : 'default' },
    ],
    sections: [
      { title: 'Tham chiếu & chứng từ', icon: 'link', fields: [
        { label: 'PO tham chiếu', value: (d) => d.purchase_order,
          link: (d) => d.purchase_order ? `/doc/SC Purchase Order/${d.purchase_order}` : null },
        { label: 'Lý do không PO', value: (d) => d.no_po_reason, pre: true },
        { label: 'Bản scan giao hàng', value: (d) => d.delivery_note_attachment ? 'Đã đính kèm' : '—' },
        { label: 'Đã nhập chính thức', value: (d) => d.officially_received_at ? fmtDateTime(d.officially_received_at) : '—', show: (d) => !d.is_return },  // UX-V70-12
      ]},
      { title: 'Phiếu trả NCC (nếu có)', icon: 'undo-2', fields: [
        // UX-V36-08: phiếu nhập gốc — các phiếu trả đã lập từ phiếu này
        { label: 'Đã lập phiếu trả', value: (d) => (d.sc_returns || []).length
            ? d.sc_returns.map(r => `${r.name} (${r.docstatus === 1 ? 'đã ghi sổ' : 'nháp'}, ${Number(r.total_qty || 0).toLocaleString('vi-VN')})`).join('; ') : '—' },
        { label: 'Trả phiếu', value: (d) => d.return_against,
          link: (d) => d.return_against ? `/doc/SC Purchase Receipt/${d.return_against}` : null },
        { label: 'Lý do trả', value: (d) => d.return_reason, pre: true },
        { label: 'Trạng thái', value: (d) => ({ 'Pending Supplier Response': 'Chờ NCC phản hồi', Refunded: 'Đã hoàn tiền', Replaced: 'Đã đổi hàng', Closed: 'Đã trừ nợ / đóng' })[d.return_status] || d.return_status },  // UX-V36-11
        { label: 'Giấy báo nợ', value: (d) => d.debit_note,
          link: (d) => d.debit_note ? `/doc/SC Purchase Invoice/${d.debit_note}` : null },
        { label: 'PR đổi hàng', value: (d) => d.replacement_pr,
          link: (d) => d.replacement_pr ? `/doc/SC Purchase Receipt/${d.replacement_pr}` : null },
      ]},
    ],
    items: {
      field: 'items',
      label: (d) => d?.is_return ? 'Vật tư trả NCC' : 'Vật tư nhập kho',
      icon: 'package-plus',
      columns: [
        { label: 'Mã VT', accessor: 'item', mono: true, anchor: 'navy' },
        { label: 'Tên vật tư', accessor: 'item_name', max: true },
        { label: 'ĐVT', accessor: 'uom', align: 'center', anchor: 'muted' },
        { label: 'SL', accessor: 'qty', align: 'right', fmt: 'number' },
        { label: 'Lô nội bộ', accessor: 'batch_no', mono: true },
        { label: 'Số lô NCC', accessor: 'supplier_batch_no', mono: true },  // U-11
        { label: 'Hạn dùng', accessor: 'expiry_date', fmt: 'date', align: 'center' },
        { label: 'Đơn giá', accessor: 'rate', align: 'right', fmt: 'money' },
        { label: 'Thành tiền', accessor: 'amount', align: 'right', fmt: 'money', anchor: 'navy' },
      ],
      totals: [null, null, null, 'qty', null, null, null, null, 'amount'],
    },
  },

  // ===== Financial: PI ======================================================
  'SC Purchase Invoice': {
    icon: 'receipt',
    accentLabel: (d) => d?.is_debit_note ? 'Giấy báo nợ NCC — giảm công nợ (trả hàng)' : d?.is_credit_note ? 'Hoàn tiền từ NCC' : 'Hoá đơn mua hàng',  // UX-V36-05
    title: (d) => d.supplier_name || d.supplier || '—',
    subtitleMono: (d) => d.name,
    meta: [
      { icon: 'calendar', text: (d) => d.invoice_date ? `Ngày HĐ ${fmtDate(d.invoice_date)}` : null },
      { icon: 'clock', text: (d) => {
        if (!d.due_date) return null
        const days = daysBetween(today(), d.due_date)
        if (d.outstanding_amount > 0 && days < 0) return `Quá hạn ${Math.abs(days)} ngày`
        return d.outstanding_amount > 0 ? `Đến hạn ${fmtDate(d.due_date)} (còn ${days} ngày)` : `Đến hạn ${fmtDate(d.due_date)}`
      } },
      { icon: 'hash', text: (d) => d.supplier_invoice_no ? `Số HĐ NCC ${d.supplier_invoice_no}` : null },
    ],
    status: (d) => {
      if (d.docstatus === 2) return { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' }
      if (d.docstatus === 0) return approvalDraft(d)
      // UX-V53-01: giấy báo nợ — khoản giảm công nợ, không phải đã / chờ thanh toán
      if (d.is_debit_note) return { label: 'Giảm công nợ', cls: 'sc-badge-info', icon: 'rotate-ccw' }
      const out = Number(d.outstanding_amount) || 0
      if (out <= 0) return { label: 'Đã thanh toán', cls: 'sc-badge-success', icon: 'check-circle-2' }
      if (d.payment_hold) return { label: 'Tạm giữ thanh toán', cls: 'sc-badge-warning', icon: 'pause-circle' }
      if (d.due_date && new Date(d.due_date) < today()) return { label: 'Quá hạn', cls: 'sc-badge-critical', icon: 'alert-circle' }
      // UX-V32-04: đã trả một phần — cùng nhãn với danh sách
      if (Number(d.paid_amount) > 0) return { label: 'Thanh toán một phần', cls: 'sc-badge-info', icon: 'hourglass' }
      return { label: 'Chờ thanh toán', cls: 'sc-badge-info', icon: 'hourglass' }
    },
    tiles: [
      { icon: 'wallet', label: 'Tổng cộng', value: (d) => d.grand_total, fmt: 'moneyShort', sublabel: (d) => fmtVND(d.grand_total) },  // UX-V29-03: kèm số chính xác
      { icon: 'rotate-ccw', label: 'Giảm công nợ NCC', when: (d) => !!d.is_debit_note,  // UX-V53-01
        value: (d) => Math.abs(Number(d.outstanding_amount) || Number(d.grand_total) || 0), fmt: 'moneyShort',
        sublabel: () => 'Trừ vào số phải trả NCC (lịch thanh toán, đề nghị)' },
      { icon: 'check', label: 'Đã trả', when: (d) => !d.is_debit_note, value: (d) => d.paid_amount, fmt: 'moneyShort',
        sublabel: (d) => {
          const g = Number(d.grand_total) || 0, p = Number(d.paid_amount) || 0
          return g > 0 ? `${((p / g) * 100).toFixed(1).replace('.', ',')}% tổng` : null
        } },
      { icon: 'hourglass', label: 'Còn phải trả', when: (d) => !d.is_debit_note, value: (d) => d.outstanding_amount, fmt: 'moneyShort',
        accent: (d) => Number(d.outstanding_amount) > 0 ? 'amber' : 'emerald' },
      { icon: 'scale', label: 'Đối chiếu 3 chiều',
        value: (d) => d.three_way_match_status ? statusLabel(d.three_way_match_status, 'three_way_match_status') : '—',
        sublabel: (d) => d.match_variance_amount ? `Lệch ${fmtVND(d.match_variance_amount)}` : null,
        accent: (d) => d.three_way_match_status === 'Mismatch' ? 'critical' :
                       d.three_way_match_status === 'Match' ? 'emerald' : 'default' },
    ],
    sections: [
      { title: 'Tham chiếu', icon: 'link', fields: [
        { label: 'Đơn mua', value: (d) => d.purchase_order,
          link: (d) => d.purchase_order ? `/doc/SC Purchase Order/${d.purchase_order}` : null },
        { label: 'Phiếu nhập', value: (d) => d.purchase_receipt,
          link: (d) => d.purchase_receipt ? `/doc/SC Purchase Receipt/${d.purchase_receipt}` : null },
        { label: 'Loại', value: (d) => d.is_debit_note ? 'Giấy báo nợ NCC (trả hàng — giảm công nợ)' : d.is_credit_note ? 'Hoàn tiền từ NCC' : 'Hóa đơn thường' },
        { label: 'Giải trình lệch', value: (d) => d.mismatch_explanation, pre: true },
        { label: 'KTT ghi nhận chênh lệch HĐĐT', value: (d) => d.sc_einvoice_ack_by ? `${userFullName(d.sc_einvoice_ack_by)}${d.sc_einvoice_ack_on ? ' — ' + fmtDateTime(d.sc_einvoice_ack_on) : ''}` : null },  // UX-V31-Q11
        { label: 'Hóa đơn dịch vụ không qua kho', value: (d) => d.service_invoice ? (d.service_invoice_reason || 'Có') : null, pre: true },  // UX-V31-Q9
        // UX-V83: ghi chú hệ thống (hàng không đạt không tính tiền, tách giá VAT) và tham chiếu hóa đơn gốc
        { label: 'Ghi chú', value: (d) => d.remarks, pre: true },
      ]},
      { title: 'Tiền hàng', icon: 'receipt', fields: [
        { label: 'Tiền chưa VAT', value: (d) => d.subtotal != null ? fmtVND(d.subtotal) : '—' },
        // UX-R11-G3-04: hóa đơn nhiều thuế suất (VAT theo dòng) — không ghi thuế suất đầu phiếu (số lớn nhất), xem cột dòng
        { label: 'Thuế suất VAT', value: (d) => d.sc_vat_by_line ? 'Theo từng dòng (xem bảng chi tiết)' : d.vat_category ? ({ KCT: 'KCT (không chịu thuế)', KKKNT: 'KKKNT (không kê khai, tính nộp thuế)' })[d.vat_category] : d.vat_rate != null ? `${d.vat_rate}%` : '—' },  // UX-V31-C1
        { label: 'Tiền VAT', value: (d) => d.vat_amount != null ? fmtVND(d.vat_amount) : '—' },
        { label: 'Tổng cộng', value: (d) => fmtVND(d.grand_total) },
      ]},
      { title: 'Thanh toán', icon: 'credit-card', fields: [
        { label: 'Điều khoản', value: (d) => d.payment_terms },
        { label: 'Cấp duyệt', value: (d) => ({ Executive: 'Giám đốc', Manager: 'Trưởng phòng VT / Trưởng khoa Dược', Auto: 'Không cần duyệt thêm' })[d.approval_required_by] || d.approval_required_by || '—' },
        { label: 'Đã duyệt', value: (d) => userFullName(d.approved_by) },
        { label: 'Lúc', value: (d) => d.approved_at ? fmtDateTime(d.approved_at) : '—' },
      ]},
    ],
    items: {
      field: 'items',
      label: 'Chi tiết hoá đơn',
      icon: 'list',
      columns: [
        { label: 'Mã VT', accessor: 'item', mono: true, anchor: 'navy' },
        { label: 'Tên', accessor: 'item_name', max: true },
        { label: 'ĐVT', accessor: 'uom', align: 'center', anchor: 'muted' },
        { label: 'SL', accessor: 'qty', align: 'right', fmt: 'number' },
        { label: 'Đơn giá', accessor: 'rate', align: 'right', fmt: 'money' },
        { label: 'Thành tiền', accessor: 'amount', align: 'right', fmt: 'money', anchor: 'navy' },
        // UX-R11-G3-04: hóa đơn VAT theo dòng — thuế suất / loại thuế từng dòng (chỉ đọc)
        { label: 'Thuế suất', align: 'center', when: (d) => !!d.sc_vat_by_line,
          accessor: (r) => r.vat_category ? r.vat_category : `${Number(r.vat_rate || 0)}%` },
      ],
      totals: [null, null, null, 'qty', null, 'amount', null],
    },
  },

  // ===== Operational: MR ====================================================
  'SC Material Request': {
    icon: 'clipboard-plus',
    accentLabel: 'Yêu cầu vật tư',
    title: (d) => d.department || d.name,
    subtitleMono: (d) => d.name,
    meta: [
      { icon: 'calendar', text: (d) => d.transaction_date ? `Yêu cầu ${fmtDate(d.transaction_date)}` : null },
      { icon: 'clock', text: (d) => d.schedule_date ? `Cần ${fmtDate(d.schedule_date)}` : null },
      { icon: 'warehouse', text: (d) => d.warehouse ? `Kho đích ${d.warehouse}` : null },
      { icon: 'user', text: (d) => d.requested_by ? `Bởi ${d.requested_by}` : null },
    ],
    status: (d) => {
      if (d.docstatus === 2) return { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' }
      return statusByField(d, {
        'Pending': { label: 'Chờ duyệt', cls: 'sc-badge-warning', icon: 'clock' },
        'Approved': { label: 'Đã duyệt', cls: 'sc-badge-success', icon: 'check-circle-2' },
        'Ordered': { label: 'Đã chuyển PO', cls: 'sc-badge-info', icon: 'shopping-cart' },
        'Received': { label: 'Đã hoàn tất', cls: 'sc-badge-success', icon: 'check-circle-2' },
        'Stopped': { label: 'Dừng', cls: 'sc-badge-neutral', icon: 'pause-circle' },
        'Rejected': { label: 'Đã từ chối', cls: 'sc-badge-critical', icon: 'x-circle' },
      })
    },
    tiles: [
      { icon: 'list', label: 'Số dòng', value: (d) => (d.items || []).length, fmt: 'number' },
      { icon: 'boxes', label: 'Tổng SL', value: (d) => d.total_qty, fmt: 'number' },
      { icon: 'wallet', label: 'Ước tính giá trị', value: (d) => d.total_estimated_cost, fmt: 'moneyShort' },
      { icon: 'tag', label: 'Loại', value: (d) => d.request_type ? statusLabel(d.request_type) : '—' },
    ],
    sections: [
      // UX-V44-07: đơn mua đã lập từ đề nghị này
      { title: 'Đơn mua đã lập', icon: 'shopping-cart', fields: [
        { label: 'Đơn mua', value: (d) => (d.sc_pos || []).map(p => `${p.name} (${p.status_label})`).join('; ') || '—',
          link: (d) => (d.sc_pos || []).length === 1 ? `/doc/SC Purchase Order/${d.sc_pos[0].name}` : null },
      ]},
      { title: 'Bối cảnh', icon: 'info', fields: [
        // L10: người yêu cầu hiển thị Tên (account), không để trống
        { label: 'Người yêu cầu', value: (d) => {
          const acc = d.requested_by || d.owner || '—'
          return d.requested_by_name ? `${d.requested_by_name} (${acc})` : acc
        } },
        { label: 'Khoa yêu cầu', value: (d) => d.department || '—' },
        { label: 'Kho đích', value: (d) => d.warehouse },
        { label: 'Kế hoạch mua sắm', value: (d) => d.procurement_plan,
          link: (d) => d.procurement_plan ? `/doc/Procurement Plan/${d.procurement_plan}` : null },
        { label: 'Lý do', value: (d) => d.reason, pre: true },
        { label: 'Lý do từ chối', value: (d) => d.rejection_reason, pre: true },
      ]},
    ],
    items: {
      field: 'items',
      label: 'Dòng yêu cầu',
      columns: [
        { label: 'Mã VT', accessor: 'item', mono: true, anchor: 'navy' },
        { label: 'Tên', accessor: 'item_name', max: true },
        { label: 'ĐVT', accessor: 'uom', align: 'center', anchor: 'muted' },
        { label: 'SL YC', accessor: 'qty', align: 'right', fmt: 'number' },
        { label: 'HĐ khung', accessor: 'framework_contract', mono: true },
        { label: 'Đơn giá ƯT', accessor: 'estimated_unit_cost', align: 'right', fmt: 'money' },
        { label: 'Cần lúc', accessor: 'schedule_date', fmt: 'date', align: 'center' },
      ],
      totals: [null, null, null, 'qty', null, null, null],
    },
  },

  // ===== Operational: SE ====================================================
  'SC Stock Entry': {
    icon: 'arrow-right-left',
    accentLabel: 'Giao dịch kho',
    // UX-V23-05: tiêu đề tiếng Việt theo loại phiếu
    title: (d) => ({ 'Material Issue': 'Phiếu xuất kho', 'Material Receipt': 'Phiếu nhập kho', 'Material Transfer': 'Phiếu chuyển kho' })[d.entry_type] || d.entry_type || d.name,
    subtitleMono: (d) => d.name,
    meta: [
      { icon: 'calendar', text: (d) => d.posting_date ? `Ngày ghi sổ ${fmtDate(d.posting_date)}` : null },
      { icon: 'clipboard', text: (d) => (d.purpose || '').startsWith('Dispensing Request ') ? `Theo yêu cầu cấp phát ${d.purpose.slice(19)}` : null },
      { icon: 'warehouse', text: (d) => {
        if (d.entry_type === 'Material Transfer') return `${d.from_warehouse || '?'} → ${d.to_warehouse || '?'}`
        if (d.entry_type === 'Material Receipt') return `Nhận về ${d.to_warehouse || '?'}`
        if (d.entry_type === 'Material Issue') return `Xuất từ ${d.from_warehouse || '?'}`
        return null
      } },
      { icon: 'link', text: (d) => d.transfer_request ? `Yêu cầu chuyển ${d.transfer_request}` : null },
      { icon: 'alert-circle', text: (d) => d.recall_notice ? `Thu hồi ${d.recall_notice}` : null },
    ],
    status: (d) => {
      if (d.docstatus === 2) return { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' }
      if (d.docstatus === 1) return { label: 'Đã hạch toán kho', cls: 'sc-badge-success', icon: 'check-circle-2' }
      return { label: 'Bản nháp', cls: 'sc-badge-neutral', icon: 'file' }
    },
    tiles: [
      { icon: 'list', label: 'Số dòng', value: (d) => (d.items || []).length, fmt: 'number' },
      { icon: 'boxes', label: 'Tổng SL', value: (d) => d.total_qty, fmt: 'number' },
      { icon: 'wallet', label: 'Tổng giá trị', value: (d) => d.total_value, fmt: 'moneyShort' },
      { icon: 'shield-alert', label: 'Bỏ qua FEFO',
        value: (d) => (d.items || []).filter(r => r.fefo_override).length,
        fmt: 'number',
        sublabel: (d) => (d.items || []).filter(r => r.fefo_override).length ? 'Có dòng override' : null,
        accent: (d) => (d.items || []).filter(r => r.fefo_override).length ? 'amber' : 'default' },
    ],
    sections: [
      { title: 'Lộ trình', icon: 'route', fields: [
        { label: 'Loại GD', value: (d) => ({ 'Material Issue': 'Xuất kho', 'Material Receipt': 'Nhập kho', 'Material Transfer': 'Chuyển kho' })[d.entry_type] || d.entry_type },  // UX-V39-06
        { label: 'Kho nguồn', value: (d) => d.from_warehouse || '—' },
        { label: 'Kho đích', value: (d) => d.to_warehouse || '—' },
        { label: 'Mục đích', value: (d) => !d.purpose ? '—' : d.purpose.startsWith('Dispensing Request ') ? `Yêu cầu cấp phát ${d.purpose.slice(19)}` : statusLabel(d.purpose) },
        { label: 'Phiên PDA', value: (d) => d.pda_session_id },
      ]},
    ],
    items: {
      field: 'items',
      label: 'Dòng giao dịch',
      icon: 'package',
      columns: [
        { label: 'Mã VT', accessor: 'item', mono: true, anchor: 'navy' },
        { label: 'Tên', accessor: 'item_name', max: true },
        { label: 'ĐVT', accessor: 'uom', align: 'center', anchor: 'muted' },
        { label: 'SL', accessor: 'qty', align: 'right', fmt: 'number' },
        { label: 'Lô', accessor: 'batch', mono: true },
        { label: 'Đơn giá', accessor: 'valuation_rate', align: 'right', fmt: 'money' },
        { label: 'Thành tiền', accessor: 'amount', align: 'right', fmt: 'money', anchor: 'navy' },
      ],
      totals: [null, null, null, 'qty', null, null, 'amount'],
    },
  },

  // ===== Operational: TR ====================================================
  'SC Transfer Request': {
    icon: 'arrow-right-left',
    accentLabel: 'Yêu cầu chuyển kho',
    title: (d) => `${d.from_warehouse || '?'} → ${d.to_warehouse || '?'}`,
    subtitleMono: (d) => d.name,
    meta: [
      { icon: 'calendar', text: (d) => d.request_date ? `Yêu cầu ${fmtDate(d.request_date)}` : null },
      { icon: 'clock', text: (d) => d.required_by ? `Cần ${fmtDate(d.required_by)}` : null },
      { icon: 'user', text: (d) => d.requested_by ? `Bởi ${d.requested_by}` : null },
      { icon: 'building-2', text: (d) => d.requested_for_department ? _deptLabel(d.requested_for_department) : null },
    ],
    status: (d) => {
      if (d.docstatus === 2) return { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' }
      return statusByField(d, {
        'Pending': { label: 'Chờ duyệt', cls: 'sc-badge-warning', icon: 'clock' },
        'Approved': { label: 'Đã duyệt', cls: 'sc-badge-info', icon: 'check' },
        'Transferred': { label: 'Đã chuyển kho', cls: 'sc-badge-success', icon: 'check-circle-2' },
        'Rejected': { label: 'Đã từ chối', cls: 'sc-badge-critical', icon: 'x-circle' },
      })
    },
    tiles: [
      { icon: 'list', label: 'Số dòng', value: (d) => (d.items || []).length, fmt: 'number' },
      { icon: 'boxes', label: 'Tổng SL yêu cầu', value: (d) => d.total_qty, fmt: 'number' },
      { icon: 'check', label: 'Đã chuyển',
        value: (d) => (d.items || []).reduce((s, r) => s + (Number(r.transferred_qty) || 0), 0),
        fmt: 'number',
        sublabel: (d) => {
          const t = Number(d.total_qty) || 0
          const got = (d.items || []).reduce((s, r) => s + (Number(r.transferred_qty) || 0), 0)
          return t > 0 ? `${((got / t) * 100).toFixed(1).replace('.', ',')}%` : null
        },
        accent: (d) => {
          const t = Number(d.total_qty) || 0
          const got = (d.items || []).reduce((s, r) => s + (Number(r.transferred_qty) || 0), 0)
          return t > 0 && got >= t ? 'emerald' : 'default'
        } },
      { icon: 'shield-check', label: 'Cần Trưởng phòng VT duyệt',
        value: (d) => d.requires_manager_approval ? 'Có' : '—',
        accent: (d) => d.requires_manager_approval ? 'amber' : 'default' },
    ],
    sections: [
      { title: 'Định tuyến kho', icon: 'route', fields: [
        { label: 'Loại', value: (d) => d.transfer_type ? statusLabel(d.transfer_type) : '—' },
        { label: 'Kho nguồn', value: (d) => d.from_warehouse },
        { label: 'Kho đích', value: (d) => d.to_warehouse },
        // UX-V40-04: cách chuyển và kho trung gian
        { label: 'Cách chuyển', value: (d) => d.sc_transfer_mode || 'Một bước' },
        { label: 'Kho đang chuyển', value: (d) => d.sc_transfer_mode === 'Hai bước' ? (d.sc_in_transit_wh || '—') : '—' },
        { label: 'Nhận hàng', value: (d) => d.sc_receive_status || '—',
          link: (d) => d.sc_transfer_receipt ? `/doc/SC Transfer Receipt/${d.sc_transfer_receipt}` : null },
        { label: 'Khoa', value: (d) => d.requested_for_department },
        { label: 'Phiếu kho', value: (d) => d.stock_entry,
          link: (d) => d.stock_entry ? `/doc/SC Stock Entry/${d.stock_entry}` : null },
      ]},
    ],
    approval: (d) => d.approved_by || d.approved_at ? [
      { title: 'Duyệt chuyển kho', by: d.approved_by, at: d.approved_at, done: !!d.approved_at },
      { title: 'Lập phiếu xuất chuyển', by: null, at: null, done: !!d.stock_entry, comment: d.stock_entry ? d.stock_entry : null },
    ] : [],
    items: {
      field: 'items',
      label: 'Vật tư chuyển',
      icon: 'package',
      columns: [
        { label: 'Mã VT', accessor: 'item', mono: true, anchor: 'navy' },
        { label: 'Tên', accessor: 'item_name', max: true },
        { label: 'ĐVT', accessor: 'uom', align: 'center', anchor: 'muted' },
        { label: 'SL YC', accessor: 'requested_qty', align: 'right', fmt: 'number' },
        { label: 'Duyệt', accessor: 'approved_qty', align: 'right', fmt: 'number' },
        { label: 'Đã chuyển', accessor: 'transferred_qty', align: 'right', fmt: 'number', anchor: 'navy' },
        { label: 'Lô', accessor: 'batch', mono: true },
      ],
      totals: [null, null, null, 'requested_qty', 'approved_qty', 'transferred_qty', null],
    },
  },

  // ===== Clinical: DR =======================================================
  'SC Dispensing Request': {
    icon: 'clipboard-list',
    accentLabel: 'Yêu cầu cấp phát',
    title: (d) => d.department || d.name,
    subtitleMono: (d) => d.name,
    meta: [
      { icon: 'calendar', text: (d) => d.request_date ? `Yêu cầu ${fmtDate(d.request_date)}` : null },
      { icon: 'clock', text: (d) => d.required_by ? `Cần ${fmtDate(d.required_by)}` : null },
      { icon: 'user', text: (d) => d.patient ? `BN ${d.patient}` : null },
      { icon: 'warehouse', text: (d) => d.from_warehouse ? `Kho cấp ${d.from_warehouse}` : null },
      { icon: 'tag', text: (d) => d.purpose ? statusLabel(d.purpose) : null },
    ],
    status: (d) => {
      if (d.docstatus === 2) return { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' }
      // UX-V24-03: nháp đang trong quy trình duyệt — không ghi "Bản nháp"
      if (d.docstatus === 0 && d.approval_status === 'Chờ duyệt') return { label: 'Chờ duyệt', cls: 'sc-badge-warning', icon: 'clock' }
      if (d.docstatus === 0 && d.approval_status === 'Từ chối') return rejectedBadge(d)
      return statusByField(d, {
        'Draft': { label: 'Bản nháp', cls: 'sc-badge-neutral', icon: 'file' },
        'Approved': { label: 'Đã duyệt', cls: 'sc-badge-info', icon: 'check' },
        'Partially Issued': { label: 'Cấp một phần', cls: 'sc-badge-warning', icon: 'package' },  // UX-V31-Q4
        'Issued': { label: 'Đã cấp đủ', cls: 'sc-badge-info', icon: 'package' },
        'Dispensed': { label: 'Đã cấp cho người bệnh', cls: 'sc-badge-success', icon: 'check-circle-2' },
        'Cancelled': { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' },
      })
    },
    tiles: [
      { icon: 'list', label: 'Số dòng', value: (d) => (d.items || []).length, fmt: 'number' },
      { icon: 'boxes', label: 'Tổng SL', value: (d) => d.total_qty, fmt: 'number' },
      { icon: 'wallet', label: 'Ước tính giá trị', value: (d) => d.total_estimated_value, fmt: 'moneyShort' },
      { icon: 'shield-check', label: 'Vượt hạn mức',
        // UX-V68-06: nêu rõ đang vượt / đã xác nhận và lý do
        value: (d) => d.quota_override_acknowledged ? `Trưởng phòng đã xác nhận${d.sc_quota_ack_reason ? ' — ' + d.sc_quota_ack_reason : ''}`
          : d.sc_quota_over ? 'Đang vượt — chờ Trưởng phòng xác nhận' : 'Không vượt',
        accent: (d) => d.quota_override_acknowledged || d.sc_quota_over ? 'amber' : 'default' },
    ],
    sections: [
      { title: 'Bối cảnh cấp phát', icon: 'info', fields: [
        { label: 'Khoa', value: (d) => d.department },
        { label: 'Bệnh nhân', value: (d) => d.patient,
          link: (d) => d.patient ? `/doc/SC Patient/${d.patient}` : null },
        { label: 'Mục đích', value: (d) => d.purpose ? statusLabel(d.purpose) : '—' },
        { label: 'Kho cấp', value: (d) => d.from_warehouse },
        { label: 'Người YC', value: (d) => d.requested_by },
        { label: 'Lý do', value: (d) => d.reason, pre: true },
      ]},
      { title: 'Sử dụng sau nhập', icon: 'arrow-right', fields: [
        { label: 'Phiếu kho', value: (d) => d.stock_entry,
          link: (d) => d.stock_entry ? `/doc/SC Stock Entry/${d.stock_entry}` : null },
        { label: 'Cấp phát BN', value: (d) => d.patient_dispensing,
          link: (d) => d.patient_dispensing ? `/doc/SC Patient Dispensing/${d.patient_dispensing}` : null },
      ]},
    ],
    items: {
      field: 'items',
      label: 'Vật tư yêu cầu',
      icon: 'syringe',
      columns: [
        { label: 'Mã VT', accessor: 'item', mono: true, anchor: 'navy' },
        { label: 'Tên', accessor: 'item_name', max: true },
        { label: 'ĐVT', accessor: 'uom', align: 'center', anchor: 'muted' },
        { label: 'SL YC', accessor: 'requested_qty', align: 'right', fmt: 'number' },
        { label: 'Duyệt', accessor: 'approved_qty', align: 'right', fmt: 'number' },
        { label: 'Đã cấp', accessor: 'issued_qty', align: 'right', fmt: 'number', anchor: 'navy' },
        { label: 'Kho cấp còn (dùng được)', accessor: 'available_at_source', align: 'right', fmt: 'number', anchor: 'muted' },  // UX-V24-02, V68-05
        { label: 'Biệt trữ / chưa đạt KCS (tại kho cấp)', accessor: 'blocked_at_source', align: 'right', fmt: 'number', anchor: 'muted' },
        { label: 'Lô', accessor: 'batch', mono: true },
        // UX-V30-06: lý do người duyệt giảm SL hiện cho người yêu cầu
        { label: 'Lý do điều chỉnh', accessor: 'shortage_note' },
      ],
      totals: [null, null, null, 'requested_qty', 'approved_qty', 'issued_qty', null, null, null],
    },
  },

  // ===== Clinical: PD =======================================================
  'SC Patient Dispensing': {
    icon: 'syringe',
    accentLabel: 'Cấp phát bệnh nhân',
    title: (d) => d.encounter_id ? `Lượt khám ${d.encounter_id}` : (d.patient_name || d.patient || '—'),  // UX-V35-08
    subtitleMono: (d) => d.name,
    meta: [
      { icon: 'calendar', text: (d) => d.dispensing_date ? `Cấp ${fmtDate(d.dispensing_date)}` : null },
      { icon: 'building-2', text: (d) => d.ward ? _deptLabel(d.ward) : null },
      { icon: 'shield', text: (d) => d.bhyt_card_no ? `BHYT ${d.bhyt_card_no}` : null },
      { icon: 'link', text: (d) => d.dispensing_request ? `DR ${d.dispensing_request}` : null },
    ],
    status: (d) => {
      if (d.docstatus === 2) return { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' }
      if (d.docstatus === 1) return { label: 'Đã cấp phát', cls: 'sc-badge-success', icon: 'check-circle-2' }
      return { label: 'Bản nháp', cls: 'sc-badge-neutral', icon: 'file' }
    },
    tiles: [
      { icon: 'wallet', label: 'Tổng chi phí', value: (d) => d.total_cost, fmt: 'moneyShort' },
      { icon: 'shield-check', label: 'BHYT chi trả', value: (d) => d.bhyt_covered, fmt: 'moneyShort',
        sublabel: (d) => Number(d.bhyt_covered) > 0 && d.bhyt_payment_rate ? `${d.bhyt_payment_rate}% theo BHYT` : (Number(d.bhyt_covered) > 0 ? null : 'Không có thẻ BHYT'),
        accent: 'emerald' },
      { icon: 'user', label: 'BN tự trả', value: (d) => d.patient_pays, fmt: 'moneyShort',
        sublabel: (d) => d.ceiling_overage ? `Vượt trần ${fmtVND(d.ceiling_overage)}` : null,
        accent: (d) => Number(d.ceiling_overage) > 0 ? 'amber' : 'default' },
      { icon: 'list', label: 'Số dòng', value: (d) => (d.items || []).length, fmt: 'number' },
    ],
    sections: [
      { title: 'Bệnh nhân', icon: 'user', fields: [
        { label: 'Mã lượt khám (HIS)', value: (d) => d.encounter_id },
        { label: 'Khoa', value: (d) => d.ward },
        { label: 'Ghi chú', value: (d) => d.remarks, pre: true },
        { label: 'Thẻ BHYT', value: (d) => d.bhyt_card_no },
        { label: 'Loại BHYT', value: (d) => d.bhyt_type },
        { label: 'Tỷ lệ BHYT', value: (d) => d.bhyt_payment_rate ? `${d.bhyt_payment_rate}%` : '—' },
      ]},
      { title: 'Nguồn cấp phát', icon: 'arrow-right', fields: [
        { label: 'DR liên quan', value: (d) => d.dispensing_request,
          link: (d) => d.dispensing_request ? `/doc/SC Dispensing Request/${d.dispensing_request}` : null },
        { label: 'Phiếu kho', value: (d) => d.stock_entry,
          link: (d) => d.stock_entry ? `/doc/SC Stock Entry/${d.stock_entry}` : null },
      ]},
    ],
    items: {
      field: 'items',
      label: 'Vật tư cấp phát',
      icon: 'pill',
      columns: [
        { label: 'Mã VT', accessor: 'item', mono: true, anchor: 'navy' },
        { label: 'Tên', accessor: 'item_name', max: true },
        { label: 'ĐVT', accessor: 'uom', align: 'center', anchor: 'muted' },
        { label: 'SL', accessor: 'qty', align: 'right', fmt: 'number' },
        { label: 'Lô', accessor: 'batch', mono: true },
        { label: 'Đơn giá', accessor: 'unit_cost', align: 'right', fmt: 'money' },
        { label: 'BHYT', accessor: 'bhyt_amount', align: 'right', fmt: 'money', anchor: 'navy' },
        { label: 'BN trả', accessor: 'patient_pays', align: 'right', fmt: 'money' },
        { label: 'Vượt trần', accessor: 'ceiling_overage', align: 'right', fmt: 'money', anchor: 'muted' },
      ],
      totals: [null, null, null, 'qty', null, null, 'bhyt_amount', 'patient_pays', 'ceiling_overage'],
    },
  },

  // ===== M10: Recall Notice =================================================
  'SC Recall Notice': {
    icon: 'alert-octagon',
    accentLabel: 'Thông báo thu hồi',
    title: (d) => d.batch_no ? `Lô ${d.batch_no}` : d.item ? `VT ${d.item}` : d.name,
    subtitleMono: (d) => d.name,
    meta: [
      { icon: 'calendar', text: (d) => d.recall_date ? `Thu hồi ${fmtDate(d.recall_date)}` : null },
      { icon: 'package', text: (d) => d.batch_no ? `Lô ${d.batch_no}` : null },
      { icon: 'building-2', text: (d) => d.supplier ? `NCC ${d.supplier}` : null },
      { icon: 'gavel', text: (d) => d.regulatory_reference ? d.regulatory_reference : null },
    ],
    status: (d) => {
      const sev = d.severity || ''
      if (d.docstatus === 2) return { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' }
      const sevMap = {
        'Class I': { label: 'Mức I — nguy cấp', cls: 'sc-badge-critical', icon: 'alert-octagon' },
        'Class II': { label: 'Mức II', cls: 'sc-badge-warning', icon: 'alert-triangle' },
        'Class III': { label: 'Mức III', cls: 'sc-badge-info', icon: 'info' },
      }
      const sk = Object.keys(sevMap).find(k => sev === k || sev.startsWith(k + ' '))  // UX-V34-12: "Class II (High)"
      if (sk) return sevMap[sk]
      return statusByField(d, {
        'Open': { label: 'Đang thu hồi', cls: 'sc-badge-warning', icon: 'alert-triangle' },
        'In Progress': { label: 'Đang xử lý', cls: 'sc-badge-info', icon: 'loader' },
        'Closed': { label: 'Đã đóng', cls: 'sc-badge-success', icon: 'check-circle-2' },
      })
    },
    tiles: [
      { icon: 'package', label: 'SL ảnh hưởng', value: (d) => d.total_affected_qty, fmt: 'number' },
      { icon: 'undo-2', label: 'Đã thu hồi', value: (d) => d.recovered_qty, fmt: 'number',
        sublabel: (d) => d.recall_resolution_pct ? `${d.recall_resolution_pct.toFixed(1).replace('.', ',')}% giải quyết` : null,
        accent: 'emerald' },
      { icon: 'trash-2', label: 'Đã hủy', value: (d) => d.destroyed_qty, fmt: 'number' },
      { icon: 'hourglass', label: 'Còn ngoài', value: (d) => d.outstanding_qty, fmt: 'number',
        accent: (d) => Number(d.outstanding_qty) > 0 ? 'amber' : 'emerald' },
    ],
    sections: [
      { title: 'Nguyên nhân & xử lý', icon: 'shield-alert', fields: [
        { label: 'Loại thu hồi', value: (d) => statusLabel(d.recall_type) },
        { label: 'Mức độ', value: (d) => statusLabel(d.severity) },
        { label: 'Lý do', value: (d) => d.recall_reason, pre: true },
        { label: 'Pháp lý', value: (d) => d.regulatory_reference },
        { label: 'Phương án', value: (d) => ({ 'Return to Supplier': 'Trả NCC', Destroy: 'Tiêu hủy', Quarantine: 'Biệt trữ', Pending: 'Chưa quyết định' })[d.resolution] || d.resolution || '—' },
        { label: 'Ngày xử lý', value: (d) => d.resolution_date ? fmtDate(d.resolution_date) : '—' },
      ]},
      { title: 'Tham chiếu & thông báo', icon: 'send', fields: [
        { label: 'Phiếu trả NCC', value: (d) => d.return_pr,
          link: (d) => d.return_pr ? `/doc/SC Purchase Receipt/${d.return_pr}` : null },
        { label: 'Phiếu hủy', value: (d) => d.write_off_entry,
          link: (d) => d.write_off_entry ? `/doc/SC Stock Entry/${d.write_off_entry}` : null },
        { label: 'Các phiếu hủy', value: (d) => (d.write_off_entries || '').split('\n').filter(Boolean).join(', ') || '—' },
        { label: 'Báo BS điều trị', value: (d) => d.clinical_notified_at ? fmtDateTime(d.clinical_notified_at) : '—' },
        { label: 'Người duyệt', value: (d) => userFullName(d.approved_by) },
        { label: 'Duyệt lúc', value: (d) => d.approved_at ? fmtDateTime(d.approved_at) : '—' },
      ]},
    ],
    items: {
      field: 'affected_items',
      label: 'Vị trí ảnh hưởng',
      icon: 'map-pin',
      columns: [
        { label: 'Loại', accessor: (r) => ({ Warehouse: 'Kho', Department: 'Khoa', Patient: 'Người bệnh', Supplier: 'NCC' })[r.location_type] || r.location_type, align: 'center' },
        { label: 'Kho/Khoa/BN', accessor: (r) => r.warehouse || r.department || r.patient || '—', mono: true },
        { label: 'Chứng từ', accessor: (r) => r.voucher_type === 'Stock Balance' ? 'Tồn kho hiện tại' : r.voucher_no, mono: true, anchor: 'navy' },
        { label: 'Ngày', accessor: 'voucher_date', fmt: 'date', align: 'center' },
        { label: 'SL phát', accessor: 'qty_dispensed', align: 'right', fmt: 'number' },
        { label: 'Đã thu', accessor: 'recovered_qty', align: 'right', fmt: 'number' },
        { label: 'Đã hủy', accessor: 'destroyed_qty', align: 'right', fmt: 'number' },
        { label: 'Còn', accessor: 'outstanding_qty', align: 'right', fmt: 'number', anchor: 'navy' },
        { label: 'Trạng thái', accessor: (r) => statusLabel(r.status) },
      ],
      totals: [null, null, null, null, null, 'qty_dispensed', 'recovered_qty', 'destroyed_qty', 'outstanding_qty', null],
    },
  },

  // ===== M10: Investigation Report ==========================================
  'SC Investigation Report': {
    icon: 'search',
    accentLabel: 'Báo cáo điều tra',
    // UX-R4-G2-07: loại sự cố hiện tiếng Việt (giá trị lưu tiếng Anh)
    title: (d) => ({ 'Stock Loss': 'Thất thoát kho', Discrepancy: 'Sai lệch', Fraud: 'Gian lận', 'System Error': 'Lỗi hệ thống',
                     Other: 'Khác' })[d.investigation_type] || d.investigation_type || d.name,
    subtitleMono: (d) => d.name,
    meta: [
      { icon: 'calendar', text: (d) => d.investigation_date ? `Mở ${fmtDate(d.investigation_date)}` : null },
      { icon: 'package', text: (d) => d.item ? `VT ${d.item}` : null },
      { icon: 'warehouse', text: (d) => d.warehouse ? (/^kho/i.test(d.warehouse) ? d.warehouse : `Kho ${d.warehouse}`) : null },  // UX-R2-G2-07
      { icon: 'package', text: (d) => d.batch ? `Lô ${d.batch}` : null },
      { icon: 'user', text: (d) => d.triggered_by ? `Mở bởi ${userFullName(d.triggered_by)}` : null },  // UX-R7-G2-06: họ tên, không email
    ],
    status: (d) => {
      if (d.docstatus === 2) return { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' }
      return statusByField(d, {
        'Open': { label: 'Đang điều tra', cls: 'sc-badge-warning', icon: 'search' },
        'Pending Review': { label: 'Chờ duyệt', cls: 'sc-badge-info', icon: 'hourglass' },
        'Closed': { label: 'Đã đóng', cls: 'sc-badge-success', icon: 'check-circle-2' },
        'Rejected': { label: 'Bác bỏ', cls: 'sc-badge-critical', icon: 'x-circle' },
      })
    },
    tiles: [
      { icon: 'trending-down', label: 'Δ SL', value: (d) => d.variance_qty, fmt: 'number',
        accent: (d) => Number(d.variance_qty) < 0 ? 'critical' :
                       Number(d.variance_qty) > 0 ? 'amber' : 'default' },
      { icon: 'wallet', label: 'Δ giá trị', value: (d) => d.variance_value == null ? null : Math.round(Number(d.variance_value) || 0), fmt: 'moneyShort' },  // UX-R7-G2-06: tròn đồng
      { icon: 'alert-triangle', label: 'Bất thường', value: (d) => d.anomalies_detected, fmt: 'number',
        accent: (d) => Number(d.anomalies_detected) > 0 ? 'critical' : 'default' },
      { icon: 'list', label: 'Phát hiện', value: (d) => (d.findings || []).length, fmt: 'number' },
    ],
    sections: [
      { title: 'Phạm vi điều tra', icon: 'scan-search', fields: [  // UX-R5-G2-06
        { label: 'Loại sự cố', value: (d) => ({ 'Stock Loss': 'Thất thoát kho', Discrepancy: 'Sai lệch', Fraud: 'Gian lận',
                                                'System Error': 'Lỗi hệ thống', Other: 'Khác' })[d.investigation_type] || d.investigation_type },
        { label: 'Vật tư', value: (d) => d.item,
          link: (d) => d.item ? `/doc/SC Item/${d.item}` : null },
        { label: 'Kho', value: (d) => d.warehouse },
        { label: 'Lô', value: (d) => d.batch },
        { label: 'Từ ngày', value: (d) => d.period_start ? fmtDate(d.period_start) : '—' },
        { label: 'Đến ngày', value: (d) => d.period_end ? fmtDate(d.period_end) : '—' },
        { label: 'Lọc người dùng', value: (d) => d.filter_user },
        { label: 'Mô tả', value: (d) => d.description, pre: true },
      ]},
      { title: 'Kết luận & khắc phục', icon: 'gavel', fields: [
        { label: 'Khuyến nghị', value: (d) => d.recommendation, pre: true },
        { label: 'Kết luận', value: (d) => d.conclusion, pre: true },
        { label: 'Người duyệt', value: (d) => userFullName(d.approved_by) },
        { label: 'Duyệt lúc', value: (d) => d.approved_at ? fmtDateTime(d.approved_at) : '—' },
        { label: 'Phiếu điều chỉnh', value: (d) => d.system_error_adjustment,
          link: (d) => d.system_error_adjustment ? `/doc/SC Stock Reconciliation/${d.system_error_adjustment}` : null },
      ]},
    ],
    items: {
      field: 'findings',
      label: 'Bất thường phát hiện',  // UX-R6-G2-08: dịch cả giá trị đã lưu (Off-Hours, Negative Balance…) khi hiển thị
      icon: 'alert-circle',
      columns: [
        { label: 'Loại', accessor: (r) => FINDING_VI[r.finding_type] || r.finding_type },
        { label: 'Mức độ', accessor: (r) => SEVERITY_VI[r.severity] || r.severity, align: 'center' },
        { label: 'Chứng từ', accessor: 'voucher_no', mono: true, anchor: 'navy' },
        { label: 'Ngày', accessor: 'voucher_date', fmt: 'date', align: 'center' },
        { label: 'Người nghi vấn', accessor: 'user_suspected', mono: true },
        { label: 'Δ SL', accessor: 'qty_change', align: 'right', fmt: 'number' },
        { label: 'Hành động', accessor: (r) => ACTION_VI[r.action_taken] || r.action_taken },
      ],
    },
  },

  // ===== M10: Inventory Count Sheet =========================================
  'SC Inventory Count Sheet': {
    icon: 'clipboard-check',
    accentLabel: 'Phiếu kiểm kê',
    title: (d) => d.warehouse || d.name,
    subtitleMono: (d) => d.name,
    meta: [
      { icon: 'calendar', text: (d) => d.count_date ? `Đếm ${fmtDate(d.count_date)}` : null },
      { icon: 'user', text: (d) => d.counted_by ? `Thủ kho ${d.counted_by}` : null },
      { icon: 'tag', text: (d) => d.count_scope ? `Phạm vi ${({ 'All Items': 'toàn bộ vật tư', 'By Item Group': 'theo nhóm vật tư', 'By Zone': 'theo khu' })[d.count_scope] || d.count_scope}` : null },
      { icon: 'package', text: (d) => d.item_group ? `Nhóm ${d.item_group}` : null },
    ],
    status: (d) => {
      if (d.docstatus === 2) return { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' }
      return statusByField(d, {
        'Planned': { label: 'Đã lên kế hoạch', cls: 'sc-badge-info', icon: 'clipboard-list' },
        'In Progress': { label: 'Đang đếm', cls: 'sc-badge-warning', icon: 'loader' },
        'Counted': { label: 'Đếm xong', cls: 'sc-badge-info', icon: 'check' },
        'Reconciled': { label: 'Đã điều chỉnh kho', cls: 'sc-badge-success', icon: 'check-circle-2' },
      })
    },
    tiles: [
      { icon: 'list', label: 'Tổng số dòng', value: (d) => d.total_items, fmt: 'number' },
      { icon: 'alert-triangle', label: 'Lệch', value: (d) => d.mismatched_items, fmt: 'number',
        sublabel: (d) => {
          const t = Number(d.total_items) || 0
          return t > 0 ? `${((Number(d.mismatched_items || 0) / t) * 100).toFixed(1).replace('.', ',')}% số dòng` : null
        },
        accent: (d) => Number(d.mismatched_items) > 0 ? 'amber' : 'emerald' },
      { icon: 'trending-down', label: 'Chênh lệch SL', value: (d) => d.total_variance_qty, fmt: 'number',
        accent: (d) => Number(d.total_variance_qty) < 0 ? 'critical' :
                       Number(d.total_variance_qty) > 0 ? 'amber' : 'default' },
      { icon: 'wallet', label: 'Chênh lệch giá trị', value: (d) => d.total_variance_value, fmt: 'moneyShort' },
    ],
    sections: [
      { title: 'Phạm vi kiểm kê', icon: 'crosshair', fields: [
        { label: 'Kho', value: (d) => d.warehouse },
        { label: 'Phạm vi', value: (d) => ({ 'All Items': 'Toàn bộ vật tư', 'By Item Group': 'Theo nhóm vật tư', 'By Zone': 'Theo khu' })[d.count_scope] || d.count_scope },
        { label: 'Nhóm vật tư', value: (d) => d.item_group },
        { label: 'Vị trí khu', value: (d) => d.bin_zone },
        { label: 'Ngưỡng đếm lại', value: (d) => d.recount_threshold_pct ? `${d.recount_threshold_pct}%` : '—' },
      ]},
      { title: 'Quá trình & điều chỉnh', icon: 'shield-check', fields: [
        { label: 'Lập kế hoạch', value: (d) => d.planned_by },
        { label: 'Thủ kho đếm', value: (d) => d.counted_by },
        { label: 'Trưởng phòng chứng kiến (lần 3)', value: (d) => d.manager_witness },
        { label: 'Phiếu điều chỉnh tồn', value: (d) => d.stock_reconciliation,
          link: (d) => d.stock_reconciliation ? `/doc/SC Stock Reconciliation/${d.stock_reconciliation}` : null },
      ]},
    ],
    items: {
      field: 'items',
      label: 'Dòng kiểm kê',
      icon: 'list-checks',
      columns: [
        { label: 'Mã VT', accessor: 'item', mono: true, anchor: 'navy' },
        { label: 'Tên', accessor: 'item_name', max: true },
        { label: 'ĐVT', accessor: 'uom', align: 'center', anchor: 'muted' },
        { label: 'Lô', accessor: 'batch', mono: true },
        { label: 'Vị trí', accessor: 'bin_location', mono: true },
        { label: 'Hệ thống', accessor: 'system_qty', align: 'right', fmt: 'number' },
        { label: 'Thực (chốt)', accessor: _icsFinal, align: 'right', fmt: 'number' },  // UX-V40-02
        { label: 'Δ', accessor: 'difference', align: 'right', fmt: 'number', anchor: 'navy' },
        { label: '%', accessor: 'variance_pct', align: 'right', fmt: 'pct' },
      ],
      totals: [null, null, null, null, null, 'system_qty',
        _icsFinal, 'difference', null],
    },
  },
}
