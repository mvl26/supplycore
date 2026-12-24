// Frappe REST API client — standalone SupplyCore

import { isNative, getServerUrl, getToken, clearToken } from './platform'
import { doctypeLabel, humanizeDoctypes, vnNumbers, stripBaCodes, fieldLabel, decodeEntities } from './i18n'

const getCsrf = () => {
  if (typeof window === 'undefined') return null
  if (window.sc_csrf && window.sc_csrf !== '{{ csrf_token }}') return window.sc_csrf
  const meta = document.querySelector('meta[name="csrf-token"]')
  return (meta && meta.content && meta.content !== '{{ csrf_token }}') ? meta.content : null
}

let _csrf = getCsrf()
export const setCsrf = (v) => { _csrf = v; if (typeof window !== 'undefined') window.sc_csrf = v }

// Timeout cho native fetch (CapacitorHttp có thể bỏ qua AbortSignal → dùng
// Promise.race đáng tin hơn). Chỉ áp trên native để không phá export web lớn.
const _TIMEOUT_MS = 25_000
const _timeout = (ms) => new Promise((_, reject) =>
  setTimeout(() => reject(new Error('Hết thời gian kết nối (network timeout)')), ms)
)

// Native: prefix base URL đã cấu hình. Web: giữ path tương đối (same-origin).
export async function resolveUrl(path) {
  if (!isNative()) return path
  const base = await getServerUrl()
  if (!base) return path
  return `${base}${path.startsWith('/') ? '' : '/'}${path}`
}

async function authHeaders() {
  if (!isNative()) return {} // web dùng CSRF như cũ
  const t = await getToken()
  return t ? { Authorization: `token ${t.key}:${t.secret}` } : {}
}

async function request(path, options = {}) {
  const isForm = options.body instanceof FormData
  const headers = {
    'Accept': 'application/json',
    // Web: gửi CSRF. Native: không cần CSRF (token auth) — vẫn vô hại nếu rỗng.
    'X-Frappe-CSRF-Token': isNative() ? '' : (_csrf || getCsrf() || ''),
    ...(await authHeaders()),
    ...(options.headers || {}),
  }
  if (!isForm) headers['Content-Type'] = 'application/json'
  const url = await resolveUrl(path)
  const fetchPromise = fetch(url, {
    // Native dùng token (không cookie); web giữ 'include' để gửi session cookie.
    credentials: isNative() ? 'omit' : 'include',
    ...options,
    headers,
  })
  // Timeout chỉ trên native: CapacitorHttp có thể bỏ qua AbortSignal → Promise.race.
  // Web không cần timeout (export lớn có thể chạy >25s, đừng phá).
  const res = isNative()
    ? await Promise.race([fetchPromise, _timeout(_TIMEOUT_MS)])
    : await fetchPromise
  // Khởi tạo {} để tránh null crash khi body rỗng/non-JSON (204, HTML 200, v.v.)
  // hoặc khi JSON.parse trả null (body là literal "null").
  let body = {}
  try { body = (await res.json()) ?? {} } catch (e) { /* ignore */ }
  // Native: CHỈ 401 (token hết hạn/sai) → xoá token + về màn đăng nhập.
  // KHÔNG xử lý 403 ở đây: 403 = đã đăng nhập nhưng thiếu quyền đọc 1 doctype
  // (vd Storekeeper không đọc được HĐ khung) — phải để màn hình tự xử lý, không
  // được đá user ra đăng nhập.
  if (res.status === 401 && isNative()) {
    try { await clearToken() } catch (e) {}
    if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent('sc:unauth'))
  }
  if (!res.ok) {
    // UX-R2-G3 RT-G3-10: lỗi quyền không có nội dung (403 trống) → câu tiếng Việt thay "HTTP 403"
    const msg = parseFrappeError(body) || (res.status === 403 || body.exc_type === 'PermissionError'
      ? 'Anh/chị không có quyền thực hiện thao tác này (vai trò hiện tại không được lập / sửa loại chứng từ này). (Mã: SC-E106)'
      : `HTTP ${res.status}`)
    const err = new Error(msg)
    err.status = res.status
    err.body = body
    throw err
  }
  // UX-R03: msgprint của server khi gọi thành công (vd "đơn giá lấy theo hợp đồng") — trước đây bị bỏ qua
  if (body._server_messages && typeof window !== 'undefined') {
    try {
      const msgs = JSON.parse(body._server_messages).map(m => { try { return JSON.parse(m) } catch (e) { return { message: m } } })
      const shown = msgs.filter(m => m && m.message && !m.raise_exception)
      if (shown.length) window.dispatchEvent(new CustomEvent('sc:server-messages', { detail: shown }))
    } catch (e) { /* ignore */ }
  }
  return body
}

// UX-001: ánh xạ raw exception → thông báo nghiệp vụ thân thiện + mã lỗi.
// Mọi lỗi không khớp sẽ giữ nguyên (để dev dễ debug), nhưng các lỗi điển hình
// (AttributeError, TimestampMismatch, MandatoryError, Permission…) được dịch
// sang câu tiếng Việt + error code SC-Exxx ngắn gọn cho người dùng cuối.
const ERROR_MAP = [
  // UX-V51-01: liên kết tới chứng từ đã hủy
  { re: /Cannot link cancelled document:?\s*(?:Row #(\d+):\s*)?[^:]*:\s*(\S+)/i,
    code: 'SC-E104', msg: (m) => `${m[1] ? 'Dòng ' + m[1] + ': ' : ''}${m[2]} đã hủy — không chọn được; chọn chứng từ còn hiệu lực.` },
  { re: /['"]?\w+['"]?\s+object has no attribute ['"](lft|rgt|old_parent|parent_group|parent_warehouse)['"]/i,
    code: 'SC-E101',
    msg: 'Lỗi cấu trúc dữ liệu phân cấp. Vui lòng liên hệ quản trị viên để chạy lại migration.' },
  // UX-V16-04: xóa ngay sau khi trang tự lưu / tải lại — bản ghi đang bị khóa ghi trong chốc lát
  { re: /can not be deleted right now as it's being modified by another user|QueryDeadlockError|Document Locked/i,
    code: 'SC-E103',
    msg: 'Bản ghi đang được lưu dở — chờ vài giây rồi thử lại.' },
  { re: /TimestampMismatchError|has been modified after you have opened it/i,
    code: 'SC-E102',
    msg: 'Bản ghi đã được người khác cập nhật. Vui lòng tải lại trang và thử lại.' },
  { re: /PdfReadError|startxref not found|EOF marker not found|Stream has ended unexpectedly/i, code: 'SC-E121', msg: 'Tệp PDF bị hỏng hoặc không đọc được — xuất lại tệp PDF (hoặc chụp lại) rồi tải lên.' },
  { re: /Data missing in table:\s*(Items|Chi tiết)/i, code: 'SC-E120', msg: 'Chưa có dòng hàng nào — thêm ít nhất một dòng vào bảng chi tiết.' },
  { re: /MandatoryError|Value missing for/i,
    code: 'SC-E103',
    msg: 'Thiếu trường bắt buộc. Vui lòng kiểm tra các ô có dấu * trên form.' },
  // UX-V19-01: trùng tên tệp trên máy chủ — nói rõ là tệp, không phải "bản ghi"
  { re: /FileExistsError|A file with same name/i, code: 'SC-E104',
    msg: 'Máy chủ đã có một tệp khác cùng tên — đổi tên tệp rồi tải lên lại.' },
  { re: /DuplicateEntryError|already exists|Duplicate entry/i,
    code: 'SC-E104',
    msg: 'Bản ghi đã tồn tại (mã hoặc khoá duy nhất bị trùng).' },
  { re: /LinkValidationError|Could not find/i,
    code: 'SC-E105',
    msg: 'Tham chiếu không hợp lệ — bản ghi liên kết không tồn tại.' },
  { re: /PermissionError|Not permitted|No permission|no permission/i,
    code: 'SC-E106',
    msg: 'Anh/chị không có quyền thực hiện thao tác này. Vui lòng liên hệ quản trị viên.' },
  { re: /ValidationError|Invalid|không hợp lệ/i,
    code: 'SC-E107',
    msg: null /* giữ message gốc nếu là ValidationError có message rõ ràng */ },
  { re: /CSRFTokenError|Invalid CSRF/i,
    code: 'SC-E108',
    msg: 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.' },
  { re: /AttributeError|TypeError|KeyError|InternalServerError/i,
    code: 'SC-E999',
    msg: 'Đã xảy ra lỗi hệ thống. Vui lòng liên hệ quản trị viên.' },
]

// UX-R10-G3-13: tên quyền Frappe (tiếng Anh / bản dịch máy) → động từ nghiệp vụ
const PERM_VERB = { create: 'lập', 'tạo': 'lập', write: 'sửa', 'ghi': 'sửa', submit: 'ghi sổ', 'gửi': 'ghi sổ', cancel: 'hủy', 'hủy': 'hủy',
  delete: 'xóa', 'xóa': 'xóa', read: 'xem', 'đọc': 'xem', amend: 'sửa đổi', 'sửa đổi': 'sửa đổi' }

export function friendlyError(rawMsg) {
  if (!rawMsg) return rawMsg
  let txt = decodeEntities(String(rawMsg))  // UX-R8-G2-05
  // UX-P06: câu báo phạm vi đã đủ ý — giữ nguyên, không thay bằng câu "không có quyền" chung chung
  if (/ngoài phạm vi|Không tìm thấy chứng từ/.test(txt)) return vnNumbers(humanizeDoctypes(txt))
  // UX-R07: câu liên kết của Frappe bằng tiếng Anh → tiếng Việt, giữ số chứng từ
  // UX-Q03: số chứng từ luôn có chữ số (tên doctype như "SC Tender Plan" thì không) — tránh cắt sai "SC Tender" + "Plan"
  txt = txt.replace(/\s+at Row:?\s*\d+/gi, '')  // UX-V62-03: bỏ "at Row: 1" của Frappe
  txt = txt.replace(/Cannot (delete or )?cancel because ([A-Za-z ]+?) ([\w.\-/]*\d[\w.\-/]*) is linked with ([A-Za-z ]+?) ([\w.\-/]*\d[\w.\-/]*)\.?/g,
    (_m, del, dt1, n1, dt2, n2) => `Không ${del ? 'xóa / hủy' : 'hủy'} được ${doctypeLabel(dt1)} ${n1} vì ${doctypeLabel(dt2)} ${n2} đang liên kết — xử lý chứng từ đó trước.`)
  // UX-V42-01: MandatoryError "[SC Purchase Invoice, new-…]: supplier_invoice_no, due_date" → nêu tên ô
  const mand = txt.match(/MandatoryError[^\n]*?\]:\s*([a-z0-9_ ,]+)/i) || txt.match(/Value missing for [^:]+:\s*([^\n<]+)/i)
  if (mand) {
    const names = mand[1].split(',').map(x => x.trim()).filter(Boolean).map(f => fieldLabel(f))
    if (names.length) return `Chưa nhập ô bắt buộc: ${names.join(', ')}.`
  }
  // UX-V37-09: "Item Row #1: Value cannot be negative for SL nhận"
  txt = txt.replace(/(?:[\w ]+ )?Row #?(\d+):\s*Value cannot be negative for ([^\n<]+)/gi,
    (_m, n, f) => `Dòng ${n}: ${f.trim()} không được âm.`)
  // UX-R5-G4-07: sửa trường sau khi ghi sổ (UpdateAfterSubmitError) — tiếng Anh / bản dịch máy
  txt = txt.replace(/\s*Not allowed to change (.+?) after submission(?: from .+? to [^\n<]+)?\.?/gi,
    (_m, f) => `${fieldLabel(f.trim()) || f.trim()} không sửa được sau khi ghi sổ.`)
  txt = txt.replace(/\s*Không được phép thay đổi (.+?) sau khi (?:gửi|nộp|duyệt)(?: từ .+? thành [^\n<]+)?\.?/gi,
    (_m, f) => `${f.trim()} không sửa được sau khi ghi sổ.`)
  // UX-R10-G3-13: "You need the 'cancel' permission on SC Purchase Invoice X to perform this action." (và bản dịch máy
  // "Bạn cần có quyền 'hủy' trên …") → câu tiếng Việt nêu đúng thao tác và loại chứng từ
  txt = txt.replace(/(?:You need the|Bạn cần có quyền) '([^']+)'(?: permission)? (?:on|trên) ((?:SC |Framework |Procurement )?[A-Z][A-Za-z -]*?[A-Za-z])\s*([\w.\-/]*\d[\w.\-/]*)?\s*(?:to perform this action|để thực hiện hành động này)\.?/g,
    (_m, p, dt, n) => `Vai trò của anh/chị không được ${PERM_VERB[p.trim().toLowerCase()] || 'thực hiện thao tác này với'} ${doctypeLabel(dt.trim())}${n ? ' ' + n : ''} — nhờ người có thẩm quyền thực hiện, hoặc quản trị cấp quyền nếu đây là việc của anh/chị.`)
  txt = txt.replace(/(?:Insufficient Permission for|No permission for|Not permitted:?\s*insufficient permission for) ((?:SC |Framework |Procurement )?[A-Z][A-Za-z -]*[A-Za-z])/g,
    (_m, dt) => `Vai trò của anh/chị không có quyền với ${doctypeLabel(dt.trim())} — nhờ người có thẩm quyền thực hiện`)
  // UX-V37-06: lỗi quyền Frappe tiếng Anh → tiếng Việt
  txt = txt.replace(/User \S+ does not have doctype access via role permission for document ([A-Za-z][A-Za-z -]*[A-Za-z])/g,
    (_m, dt) => `Tài khoản của anh/chị không có quyền xem ${doctypeLabel(dt.trim())} — trang này không thuộc phạm vi vai trò.`)
  // UX-R2-G3 RT-G3-10: chứng từ liên kết tới kho / khoa ngoài phạm vi (User Permission của Frappe)
  txt = txt.replace(/You are not allowed to access this ([A-Za-z][A-Za-z -]*?) record because it is linked to ([A-Za-z][A-Za-z -]*?) '([^']+)'(?: in field [^.\n]+)?\.?/g,
    (_m, dt, ldt, lname) => `Không lập / xem được ${doctypeLabel(dt.trim())} này: ${doctypeLabel(ldt.trim())} "${lname}" không thuộc phạm vi kho / khoa của anh/chị.`)
  // UX-R2-G3 RT-G3-10: "User not allowed to delete SC Purchase Invoice: SC-PI-…"
  txt = txt.replace(/User (?:\S+ )?not allowed to delete ([A-Za-z][A-Za-z -]*?):\s*([\w.\-/]+)/g,
    (_m, dt, n) => `Không xóa được ${doctypeLabel(dt.trim())} ${n}: chỉ người lập (hoặc quản trị) được xóa bản nháp này.`)
  // UX-R3-G3 RT-G3-10: từ khi ngôn ngữ hệ thống là tiếng Việt, Frappe trả bản dịch máy (vẫn tên doctype tiếng Anh) —
  // đổi sang câu rõ nghĩa, tên chứng từ tiếng Việt
  txt = txt.replace(/Người dùng \S+ không có quyền truy cập loại tài liệu thông qua quyền vai trò đối với tài liệu ([A-Za-z][A-Za-z -]*[A-Za-z])/g,
    (_m, dt) => `Tài khoản của anh/chị không có quyền với ${doctypeLabel(dt.trim())} — thao tác này không thuộc vai trò được giao.`)
  txt = txt.replace(/Bạn không được phép truy cập bản ghi ([A-Za-z][A-Za-z -]*?) này vì nó được liên kết với ([A-Za-z][A-Za-z -]*?) '([^']+)'(?: trong trường [^.\n<]+)?\.?/g,
    (_m, dt, ldt, lname) => `Không lập / xem được ${doctypeLabel(dt.trim())} này: ${doctypeLabel(ldt.trim())} "${lname}" không thuộc phạm vi kho / khoa của anh/chị.`)
  txt = txt.replace(/Người (?:sử )?dùng (?:\S+ )?không được phép xóa ([A-Za-z][A-Za-z -]*?):\s*([\w.\-/]+)/g,
    (_m, dt, n) => `Không xóa được ${doctypeLabel(dt.trim())} ${n}: chỉ người lập (hoặc quản trị) được xóa bản nháp này.`)
  txt = txt.replace(/(?:Không đủ quyền cho|Không được phép đối với) ([A-Za-z][A-Za-z -]*[A-Za-z])/g,
    (_m, dt) => `Không đủ quyền với ${doctypeLabel(dt.trim())}`)
  // bỏ đuôi "<Doctype> - None" Frappe nối sau lỗi quyền khi chứng từ chưa lưu
  txt = txt.replace(/\s*(?:SC [A-Za-z ]+|Framework Contract|Procurement Plan) - None\b/g, '')
  // UX-V33-07: câu gợi ý tiếng Anh Frappe nối sau lỗi liên kết
  txt = txt.replace(/\s*You can disable this .+? instead of deleting it\.?/g, ' Có thể ngừng sử dụng thay vì xóa.')
  // UX-V14-09: "Data missing in table: <bảng>" cho mọi bảng (không chỉ Chi tiết)
  const miss = txt.match(/Data missing in table:\s*([^\n<.]+)/i)
  if (miss && !/^(Items|Chi tiết)$/i.test(miss[1].trim())) return `Bảng "${miss[1].trim()}" chưa có dòng nào — thêm ít nhất một dòng rồi lưu lại.`
  for (const rule of ERROR_MAP) {
    if (rule.re.test(txt)) {
      // ValidationError không có msg cố định → giữ original (chỉ thêm prefix code nếu cần)
      if (!rule.msg) return stripBaCodes(txt)
      // Log raw để dev debug ở console
      try { console.warn(`[${rule.code}] ${txt}`) } catch (e) {}
      return `${typeof rule.msg === 'function' ? rule.msg(txt.match(rule.re)) : rule.msg} (Mã: ${rule.code})`
    }
  }
  return vnNumbers(humanizeDoctypes(txt))
}

function parseFrappeError(body) {
  if (!body) return null
  // _server_messages = nguồn đầy đủ nhất (frappe.throw / msgprint), ưu tiên.
  if (body._server_messages) {
    try {
      const arr = JSON.parse(body._server_messages)
      const objs = arr.map(m => { try { return typeof m === 'string' ? JSON.parse(m) : m } catch (e) { return { message: String(m) } } })
      // UX-V10-06: tách lời nhắc (msgprint không chặn) khỏi lỗi chặn — lời nhắc hiện riêng dạng cảnh báo
      const blocking = objs.filter(o => o && o.raise_exception)
      const notes = objs.filter(o => o && !o.raise_exception && o.message)
      if (blocking.length && notes.length && typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('sc:server-messages', { detail: notes }))
      }
      const use = blocking.length ? blocking : objs
      const msgs = use.map(o => (o && o.message != null) ? o.message : String(o))
      const txt = msgs.join('\n').replace(/<[^>]+>/g, '').trim()
      if (txt) return friendlyError(txt)
    } catch (e) { /* fall through */ }
  }
  // exception: có thể là "module.path.XxxError: message" HOẶC message thuần.
  // Chỉ cắt prefix khi khớp đúng dạng class path — tránh nuốt mất message
  // không có dấu ':' (vd "Tick FEFO Override + ghi lý do") hoặc message
  // chứa dấu ':' của riêng nó.
  // UX-R10-G3-13: lỗi quyền Frappe "trần" (exception chỉ có tên lớp) — nội dung nằm ở _error_message
  // ("Bạn cần có quyền 'tạo' trên Framework Contract…") → dùng nó thay câu chung
  if (body.exception) {
    const ex = String(body.exception).trim()
    const m = ex.match(/^([\w.]+(?:Error|Exception)):\s*([\s\S]+)$/)
    if (!m && body._error_message) return friendlyError(String(body._error_message).replace(/<[^>]+>/g, '').trim())
    const txt = (m ? m[2] : ex).trim()
    if (txt) return friendlyError(txt)
  }
  if (body._error_message) {
    return friendlyError(String(body._error_message).replace(/<[^>]+>/g, '').trim())
  }
  if (typeof body.message === 'string') return friendlyError(body.message)
  if (body.message?.message) return friendlyError(body.message.message)
  return null
}

// === Auth ===

// Gọi endpoint vend token. Phải gọi TRƯỚC khi có token → tự dựng URL tuyệt đối.
export async function mobileLoginApi(serverUrl, usr, pwd) {
  const base = String(serverUrl).replace(/\/+$/, '')
  const res = await fetch(`${base}/api/method/supplycore.api.mobile.mobile_login`, {
    method: 'POST',
    credentials: 'omit',
    headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
    body: JSON.stringify({ usr, pwd }),
  })
  const body = await res.json().catch(() => null)
  if (!res.ok) throw new Error(parseFrappeError(body) || `HTTP ${res.status}`)
  return body?.message // Frappe bọc kết quả whitelisted trong .message
}

export async function login(usr, pwd) {
  const fd = new FormData()
  fd.append('usr', usr)
  fd.append('pwd', pwd)
  const data = await request('/api/method/login', { method: 'POST', body: fd })
  // Refresh CSRF
  const ses = await getSession()
  return { user: ses, raw: data }
}

export async function logout() {
  await request('/api/method/logout', { method: 'POST' })
  setCsrf(null)
}

export async function getSession() {
  try {
    const d = await request('/api/method/frappe.auth.get_logged_user')
    return d.message
  } catch (e) {
    return 'Guest'
  }
}

export async function getUserInfo(name) {
  try {
    // POST RPC thay vì GET /api/resource/User/<name>?fields=[...]: query có
    // ngoặc/khoảng trắng bị double-encode trên native → cold-start mất roles.
    const d = await call('supplycore.api.frontend.get_doc', { doctype: 'User', name })
    if (!d) return null
    return {
      name: d.name,
      full_name: d.full_name,
      email: d.email || d.name,
      user_image: d.user_image,
      roles: (d.roles || []).map((r) => r.role),
    }
  } catch (e) {
    return null
  }
}

// === Whitelisted methods ===
export async function call(method, args = {}) {
  const data = await request(`/api/method/${method}`, {
    method: 'POST',
    body: JSON.stringify(args),
  })
  return data.message
}

// === REST resources ===
// Dùng custom backend API để bypass Frappe v15 field whitelist
export async function getList(doctype, params = {}) {
  const payload = {
    doctype,
    fields: params.fields || ['name'],
    filters: params.filters || {},
    order_by: params.order_by || 'modified desc',
    limit: params.limit || 20,
    start: params.start || 0,
  }
  if (params.or_filters) payload.or_filters = params.or_filters
  return call('supplycore.api.frontend.list_docs', payload)
}

export async function getDoc(doctype, name) {
  // POST RPC thay vì GET /api/resource/<doctype>/<name>: doctype "SC ..." có DẤU
  // CÁCH → encode thành %20; trên native, CapacitorHttp double-encode %20→%2520
  // → server 500 ("lỗi tải phiếu"). Đưa doctype/name vào BODY (URL không dấu
  // cách) né hẳn lỗi mã hoá. Backend get_doc trả as_dict() (giống .data cũ).
  return call('supplycore.api.frontend.get_doc', { doctype, name })
}

// CẢNH BÁO NATIVE (latent): doctype có dấu cách ('SC ...') trong URL path sẽ
// bị CapacitorHttp double-encode (%20→%2520) → server 500. Hiện không gọi từ
// màn native (4 screen dùng getDoc/getList/updateDoc/submitDoc). Nếu sau này
// cần native, phải chuyển sang backend RPC supplycore.api.frontend.insert_doc
// với doctype đưa vào body (không URL).
export async function createDoc(doctype, fields) {
  const data = await request(`/api/resource/${encodeURIComponent(doctype)}`, {
    method: 'POST', body: JSON.stringify(fields),
  })
  return data.data
}

export async function updateDoc(doctype, name, fields) {
  // POST RPC (như getDoc) để né double-encode %20 của doctype có dấu cách trên
  // native. save_doc set field + child table (vd items) rồi save (Draft).
  return call('supplycore.api.frontend.save_doc', { doctype, name, fields })
}

// CẢNH BÁO NATIVE (latent): cả doctype và name nằm trong URL path; doctype 'SC ...'
// sẽ double-encode qua CapacitorHttp → server 500. Hiện không gọi từ màn native.
// Nếu cần native: chuyển sang supplycore.api.frontend.delete_doc qua call() (body).
export async function deleteDoc(doctype, name) {
  await request(`/api/resource/${encodeURIComponent(doctype)}/${encodeURIComponent(name)}`, {
    method: 'DELETE',
  })
}

export async function count(doctype, filters = {}) {
  return call('supplycore.api.frontend.count_docs', { doctype, filters })
}

export async function submitDoc(doctype, name, backdateReason) {
  // Dùng backend wrapper để tránh TimestampMismatchError
  // UX-V31-Q12: KTT ghi lùi ngày quá giới hạn phải kèm lý do
  return call('supplycore.api.frontend.submit_doc', backdateReason ? { doctype, name, backdate_reason: backdateReason } : { doctype, name })
}


export async function cancelDoc(doctype, name, reason) {
  return call('supplycore.api.frontend.cancel_doc', { doctype, name, reason })
}

// Run a doctype instance method (whitelisted via @frappe.whitelist on doc class)
export async function runDocMethod(doctype, name, method, args = {}) {
  // dt/dn/method đưa vào BODY (KHÔNG query string): doctype "SC ..." có dấu cách
  // → query bị CapacitorHttp double-encode %20→%2520 trên native → server
  // ImportError 'sc%20purchase%20order' → nút Duyệt hỏng. Body né hẳn (đã verify).
  // Dùng lại request() để có chung: timeout native, 401-handling, null-safe body.
  const payload = { method, dt: doctype, dn: name }
  if (Object.keys(args).length) payload.args = JSON.stringify(args)
  return request('/api/method/run_doc_method', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

// Get DocType meta (fields, options)
export async function getMeta(doctype) {
  return call('frappe.client.get_meta', { doctype }).catch(async () => {
    // Fallback: frappe.desk.form.load.getdoctype
    // Native: gửi qua POST body (doctype trong URL query → double-encode %20→%2520).
    // Web: dùng GET query string nguyên bản (an toàn, đã chạy ổn).
    if (isNative()) {
      const r = await request('/api/method/frappe.desk.form.load.getdoctype', {
        method: 'POST',
        body: JSON.stringify({ doctype }),
      })
      return r.docs?.[0] || null
    }
    const r = await request(`/api/method/frappe.desk.form.load.getdoctype?doctype=${encodeURIComponent(doctype)}`)
    return r.docs?.[0] || null
  })
}

// === Data I/O ===
export const dataIo = {
  listImportable: () => call('supplycore.api.data_io.list_importable'),
  getSchema: (doctype) => call('supplycore.api.data_io.get_doctype_schema', { doctype }),
  getTemplate: (doctype, opts = {}) => call('supplycore.api.data_io.get_template', {
    doctype,
    file_type: opts.file_type || 'csv',
    with_data: opts.with_data ? 1 : 0,
    limit: opts.limit || 100,
  }),
  exportData: (doctype, opts = {}) => call('supplycore.api.data_io.export_data', {
    doctype,
    fields: opts.fields ? JSON.stringify(opts.fields) : '',
    filters: opts.filters ? JSON.stringify(opts.filters) : '',
    file_type: opts.file_type || 'csv',
    limit: opts.limit || 10000,
    order_by: opts.order_by || 'modified desc',
  }),
  importData: (doctype, payload) => call('supplycore.api.data_io.import_data', {
    doctype,
    content_b64: payload.content_b64,
    file_type: payload.file_type || 'csv',
    update_existing: payload.update_existing ? 1 : 0,
    submit_after: payload.submit_after ? 1 : 0,
    dry_run: payload.dry_run === false ? 0 : 1,
    two_row_header: payload.two_row_header ? 1 : 0,
  }),
  // Inline list import/export — format 3-dòng (label / fieldname / data)
  getListColumns: (doctype) => call('supplycore.api.data_io.get_list_columns', { doctype }),
  exportList: (doctype, opts = {}) => call('supplycore.api.data_io.export_list', {
    doctype,
    columns: opts.columns ? JSON.stringify(opts.columns) : '',
    filters: opts.filters ? JSON.stringify(opts.filters) : '',
    file_type: opts.file_type || 'csv',
    limit: opts.limit || 10000,
    order_by: opts.order_by || 'modified desc',
  }),
  getListTemplate: (doctype, opts = {}) => call('supplycore.api.data_io.get_list_template', {
    doctype,
    columns: opts.columns ? JSON.stringify(opts.columns) : '',
    file_type: opts.file_type || 'csv',
    with_data: opts.with_data ? 1 : 0,
    limit: opts.limit || 50,
  }),
}

// === Phiếu cha-con — xuất/nhập Excel 2 sheet (engine chung, theo doctype) ===
// Hỗ trợ: Framework Contract, SC Material Request, SC Purchase Order,
//   SC Purchase Receipt, SC Transfer Request, SC Dispensing Request,
//   SC Patient Dispensing, SC Inventory Count Sheet.
export const voucherIo = {
  export: (doctype, opts = {}) => call('supplycore.api.voucher_io.export_voucher', {
    doctype,
    filters: opts.filters ? JSON.stringify(opts.filters) : '',
    order_by: opts.order_by || 'modified desc',
    limit: opts.limit || 10000,
  }),
  template: (doctype, opts = {}) => call('supplycore.api.voucher_io.voucher_template', {
    doctype,
    with_data: opts.with_data ? 1 : 0,
    limit: opts.limit || 50,
  }),
  import: (doctype, payload) => call('supplycore.api.voucher_io.import_voucher', {
    doctype,
    content_b64: payload.content_b64,
    dry_run: payload.dry_run === false ? 0 : 1,
    allow_create: payload.allow_create === false ? 0 : 1,
  }),
  // CR-02 — import/template ngay tại lưới trong form (parse, KHÔNG ghi DB)
  childTemplate: (doctype, opts = {}) => call('supplycore.api.voucher_io.child_template', {
    doctype, file_type: opts.file_type || 'xlsx',
  }),
  parseChild: (doctype, payload) => call('supplycore.api.voucher_io.parse_child_rows', {
    doctype, content_b64: payload.content_b64, file_type: payload.file_type || 'xlsx',
  }),
}

// Doctype hỗ trợ xuất/nhập phiếu cha-con (khớp voucher_io.CONFIGS).
export const VOUCHER_IO_DOCTYPES = [
  'Framework Contract', 'SC Material Request', 'SC Purchase Order',
  'SC Purchase Receipt', 'SC Transfer Request', 'SC Dispensing Request',
  'SC Patient Dispensing', 'SC Inventory Count Sheet', 'SC Stock Entry',  // UX-V41-04
  'SC Award Decision',  // HDND-A-01: kết quả LCNT nhập Excel 2 sheet (đầu phiếu + dòng trúng thầu) trên giao diện
]

// === Bản đồ kho — khuôn viên BV + sơ đồ bin ===
export const warehouseMap = {
  site: (targetWarehouse) => call('supplycore.api.warehouse_map.get_site_map',
    targetWarehouse ? { target_warehouse: targetWarehouse } : {}),
  warehouse: (warehouse, targetBin) => call('supplycore.api.warehouse_map.get_warehouse_map',
    { warehouse, ...(targetBin ? { target_bin: targetBin } : {}) }),
  route: (fromWarehouse, toWarehouse) => call('supplycore.api.warehouse_map.get_route',
    { from_warehouse: fromWarehouse, to_warehouse: toWarehouse }),
  listMapped: () => call('supplycore.api.warehouse_map.list_mapped_warehouses'),
}

// === Fetch upstream — pull data từ doc cha vào doc mới ===
export const fetchUpstream = {
  sourcesFor: (targetDoctype) =>
    call('supplycore.api.fetch_upstream.sources_for', { target_doctype: targetDoctype }),
  listCandidates: (sourceDoctype, targetDoctype, search = '', limit = 20) =>
    call('supplycore.api.fetch_upstream.list_candidates', {
      source_doctype: sourceDoctype, target_doctype: targetDoctype, search, limit,
    }),
  fetch: (sourceDoctype, sourceName, targetDoctype) =>
    call('supplycore.api.fetch_upstream.fetch', {
      source_doctype: sourceDoctype, source_name: sourceName, target_doctype: targetDoctype,
    }),
}

// === User management ===
// F03 — bộ máy phê duyệt
export const APPROVAL_DOCTYPES = ['Procurement Plan', 'SC Dispensing Request', 'SC Purchase Order', 'SC Supplier Quotation', 'SC Supplier Onboarding', 'SC Tender Plan', 'SC Contract Amendment', 'SC Forecast Consolidation', 'SC Stock Count Campaign', 'SC Cabinet Par Level', 'SC Payment Request', 'SC Supplier Reconciliation', 'SC VEN Review', 'SC Supplier Scorecard', 'SC Consumption Norm', 'SC Disposal Request', 'Framework Contract', 'SC Purchase Invoice',
  'SC Payment Entry', 'SC Material Request', 'SC Council', 'SC Transfer Request', 'SC Batch Status Change']
export const approval = {
  info: (doctype, name) => call('supplycore.api.approval.info', { doctype, name }),
  submit: (doctype, name) => call('supplycore.api.approval.submit_for_approval', { doctype, name }),
  // UX-D6-11: gửi kèm bậc đang thấy — người khác đã chuyển bậc thì máy chủ báo thay vì duyệt nhầm bậc sau
  approve: (doctype, name, comment, expected_step) => call('supplycore.api.approval.approve', { doctype, name, comment, expected_step }),
  reject: (doctype, name, comment, expected_step) => call('supplycore.api.approval.reject', { doctype, name, comment, expected_step }),
  withdraw: (doctype, name) => call('supplycore.api.approval.withdraw', { doctype, name }),
  returnToOwner: (doctype, name, comment) => call('supplycore.api.approval.return_to_owner', { doctype, name, comment }),
  myPending: (params = {}) => call('supplycore.api.approval.my_pending', params),
  myPendingCount: () => call('supplycore.api.approval.my_pending_count'),
  approvedButDraft: () => call('supplycore.api.approval.approved_but_draft'),  // UX-V31-D9-06
  // UX-R6-R6-G3-01: ghi sổ lùi ngày quá giới hạn qua Kế toán trưởng
  backdateQueue: () => call('supplycore.utils.backdate_post.backdate_queue'),
  backdatePost: (doctype, name, reason) => call('supplycore.utils.backdate_post.backdate_post', { doctype, name, reason }),
  backdatePreview: (doctype, name) => call('supplycore.utils.backdate_post.backdate_preview', { doctype, name }), // UX-R7-G3-02
  backdateReturn: (doctype, name, reason) => call('supplycore.utils.backdate_post.return_backdate_request', { doctype, name, reason }), // UX-R9-G3-03
  requestBackdatePost: (doctype, name, note) => call('supplycore.utils.backdate_post.request_backdate_post', { doctype, name, note }),
}

export const users = {
  listRoles: () => call('supplycore.api.users.list_roles'),
  list: (search = '', limit = 100, onlySC = 1) =>
    call('supplycore.api.users.list_users', { search, limit, only_supplycore: onlySC }),
  get: (name) => call('supplycore.api.users.get_user', { name }),
  create: (payload) => call('supplycore.api.users.create_user', {
    email: payload.email,
    full_name: payload.full_name,
    roles: JSON.stringify(payload.roles || []),
    password: payload.password || '',
    send_welcome: payload.send_welcome ? 1 : 0,
    user_type: payload.user_type || 'System User',
  }),
  updateRoles: (name, roles) =>
    call('supplycore.api.users.update_user_roles', { name, roles: JSON.stringify(roles || []) }),
  setEnabled: (name, enabled) =>
    call('supplycore.api.users.set_user_enabled', { name, enabled: enabled ? 1 : 0 }),
  resetPassword: (name) =>
    call('supplycore.api.users.reset_password', { name }),
  // F02: phạm vi kho / khoa / nhóm hàng
  scopeOptions: () => call('supplycore.api.users.scope_options'),
  getScope: (name) => call('supplycore.api.users.get_scope', { name }),
  saveScope: (name, scope) => call('supplycore.api.users.save_scope', { name, scope: JSON.stringify(scope) }),
}

// Trigger browser download từ {filename, content_b64, content_type}
export function downloadFile({ filename, content_b64, content_type }) {
  const bin = atob(content_b64)
  const len = bin.length
  const buf = new Uint8Array(len)
  for (let i = 0; i < len; i++) buf[i] = bin.charCodeAt(i)
  const blob = new Blob([buf], { type: content_type || 'application/octet-stream' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

// Đọc file local → base64 (bỏ data:..;base64, prefix)
export function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader()
    r.onload = () => {
      const s = String(r.result || '')
      const idx = s.indexOf('base64,')
      resolve(idx >= 0 ? s.slice(idx + 7) : s)
    }
    r.onerror = () => reject(r.error)
    r.readAsDataURL(file)
  })
}

// === Upload file (Frappe /api/method/upload_file) → trả {file_url, ...} ===
// Dùng cho UC-18B: upload PDF phiếu HIS rồi nhập tự động.
export async function uploadFile(file, { isPrivate = true, folder = 'Home' } = {}) {
  const fd = new FormData()
  fd.append('file', file, file.name)
  fd.append('is_private', isPrivate ? '1' : '0')
  fd.append('folder', folder)
  const data = await request('/api/method/upload_file', { method: 'POST', body: fd })
  return data.message  // { file_url, file_name, ... }
}
