import { createRouter, createWebHistory } from 'vue-router'
import Dashboard from './pages/Dashboard.vue'
import Workspace from './pages/Workspace.vue'
import Settings from './pages/Settings.vue'
import MyApprovals from './pages/MyApprovals.vue'
import { WORKSPACE_BY_ID, canSeeWorkspace } from './workspaces'
import { DT, MODULES } from './modules'
import { doctypeLabel } from './i18n'
import AlertCenter from './pages/AlertCenter.vue'
import ModuleHub from './pages/ModuleHub.vue'
import DocList from './pages/DocList.vue'
import DocView from './pages/DocView.vue'
import Login from './pages/Login.vue'
import NotFound from './pages/NotFound.vue'
import StockBalance from './pages/StockBalance.vue'
import WarehouseList from './pages/WarehouseList.vue'
import Putaway from './pages/Putaway.vue'
import Users from './pages/Users.vue'
import FinancialReports from './pages/FinancialReports.vue'
import BatchTrace from './pages/BatchTrace.vue'
import WarehouseMapPage from './pages/WarehouseMapPage.vue'
import MapEditor from './pages/MapEditor.vue'
import HISImport from './pages/HISImport.vue'
import Forbidden from './pages/Forbidden.vue'
import { useAuthStore } from './stores/auth'
import { useAccessStore } from './stores/access'
import { mobileRoutes } from './mobile/mobileRoutes'
import { isNative, getServerUrl, getToken } from './platform'

const router = createRouter({
  history: createWebHistory(isNative() ? '/' : '/supplycore/'),
  // U-08: "#chung-tu" → cuộn tới khối chứng từ (đợi trang tải xong)
  scrollBehavior(to, from, saved) {
    if (to.hash) return new Promise(res => setTimeout(() => res({ el: to.hash, top: 80, behavior: 'smooth' }), 600))
    return saved || undefined
  },
  routes: [
    { path: '/login',  name: 'login', component: Login, meta: { public: true, layout: 'blank', title: 'Đăng nhập' } },
    { path: '/',       name: 'home', component: Dashboard, meta: { title: 'Tổng quan' } },
    { path: '/dashboard', name: 'dashboard', component: Dashboard, meta: { title: 'Tổng quan' } },
    { path: '/alerts', name: 'alerts', component: AlertCenter, meta: { title: 'Cảnh báo', requireFeature: 'alerts' } },

    { path: '/ws/:ws', name: 'workspace', component: Workspace, meta: { title: 'Phân hệ', requireWorkspace: true } },
    { path: '/m:n(\\d+)', name: 'module', component: ModuleHub, meta: { title: 'Module', requireModule: true } },
    { path: '/stock-balance', name: 'stockBalance', component: StockBalance, meta: { title: 'Tồn kho', requireFeature: 'stock_balance' } },

    { path: '/warehouses', name: 'warehouseList', component: WarehouseList, meta: { title: 'Kho', requireFeature: 'warehouses' } },
    { path: '/putaway', name: 'putaway', component: Putaway, meta: { title: 'Phiếu xếp hàng', requireFeature: 'putaway' } },
    { path: '/list/:dt', name: 'docList', component: DocList, meta: { title: 'Danh sách', requireDoctype: true } },
    { path: '/doc/:dt/:name', name: 'docView', component: DocView, meta: { title: 'Chi tiết', requireDoctype: true } },
    { path: '/contract-execution', name: 'contractExecution', component: () => import('./pages/ContractExecution.vue'), meta: { title: 'Tình hình thực hiện hợp đồng', requireDoctypeRead: 'Framework Contract' } },  // UX-R12-G4-07
    { path: '/abc-analysis', name: 'abcAnalysis', component: () => import('./pages/AbcAnalysis.vue'), meta: { title: 'Phân tích ABC-VEN', requireDoctypeRead: 'SC ABC Analysis' } },  // UX-R13-G4-04
    { path: '/chemical-register', name: 'chemicalRegister', component: () => import('./pages/ChemicalRegister.vue'), meta: { title: 'Sổ theo dõi hóa chất' } },
    { path: '/account-mapping', name: 'accountMapping', component: () => import('./pages/AccountMapping.vue'), meta: { title: 'Ánh xạ tài khoản kế toán' } },
    { path: '/his-consumption', name: 'hisConsumption', component: () => import('./pages/HisConsumption.vue'), meta: { title: 'Tiêu hao từ HIS', requireFeature: 'his_consumption' } },  // UX-R13-G4-04
    { path: '/norm-report', name: 'normReport', component: () => import('./pages/NormReport.vue'), meta: { title: 'Tiêu hao thực so với định mức' } },
    { path: '/supplier-scorecards', name: 'supplierScorecards', component: () => import('./pages/SupplierScorecards.vue'), meta: { title: 'Đánh giá nhà cung cấp' } },
    { path: '/supplier-recon', name: 'supplierRecon', component: () => import('./pages/SupplierRecon.vue'), meta: { title: 'Đối chiếu công nợ NCC', requireDoctypeRead: 'SC Supplier Reconciliation' } },  // UX-R13-G4-04
    { path: '/payment-schedule', name: 'paymentSchedule', component: () => import('./pages/PaymentSchedule.vue'), meta: { title: 'Lịch thanh toán',
      // UX-R4-G4-12: cùng nhóm vai với API schedule (guards.PAYMENT) — vai khác vào thẳng URL thấy trang "Không có quyền"
      requireRoles: ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'SupplyCore Executive', 'SupplyCore Manager', 'System Manager'] } },
    { path: '/einvoice', name: 'einvoice', component: () => import('./pages/EInvoiceInbox.vue'), meta: { title: 'Hóa đơn điện tử đầu vào', requireDoctypeRead: 'SC E-Invoice Inbox' } },  // UX-R12-G4-07
    { path: '/dept-cost', name: 'deptCost', component: () => import('./pages/DeptCost.vue'), meta: { title: 'Chi phí vật tư theo khoa', requireFeature: 'dept_cost' } },  // UX-R13-G4-04
    { path: '/ward-cabinets', name: 'wardCabinets', component: () => import('./pages/WardCabinets.vue'), meta: { title: 'Tủ trực tại khoa' } },
    { path: '/env-monitoring', name: 'envMonitoring', component: () => import('./pages/EnvMonitoring.vue'), meta: { title: 'Nhiệt độ, độ ẩm kho' } },
    { path: '/po-consolidation', name: 'poConsolidation', component: () => import('./pages/POConsolidation.vue'), meta: { title: 'Gộp yêu cầu vật tư' } },
    { path: '/forecast-matrix', name: 'forecastMatrix', component: () => import('./pages/ForecastMatrix.vue'), meta: { title: 'Bảng tổng hợp dự trù' } },
    { path: '/award-prices', name: 'awardPrices', component: () => import('./pages/AwardPrices.vue'), meta: { title: 'So sánh giá trúng thầu' } },
    { path: '/tender-plans', name: 'tenderPlans', component: () => import('./pages/TenderPlans.vue'), meta: { title: 'Kế hoạch lựa chọn nhà thầu' } },
    { path: '/item-requests', name: 'itemRequests', component: () => import('./pages/ItemRequestCouncil.vue'), meta: { title: 'Duyệt danh mục vật tư' } },
    { path: '/transfer-receiving', name: 'transferReceiving', component: () => import('./pages/TransferReceiving.vue'), meta: { title: 'Hàng chuyển đến chờ nhận' } },
    { path: '/stock-reports', name: 'stockReports', component: () => import('./pages/StockReports.vue'), meta: { title: 'Báo cáo kho', denyOnlyRoles: ['SupplyCore Integration'], requireDoctypeRead: 'SC Stock Ledger Entry' } },  // UX-R13-G4-04
    // UX-R6-G2-07 (Q13): gán lô cho tồn cũ không lô — Trưởng phòng VT (máy chủ cũng chặn vai)
    { path: '/loose-stock', name: 'looseStock', component: () => import('./pages/LooseStock.vue'),
      meta: { title: 'Gán lô cho tồn cũ không lô', requireRoles: ['SupplyCore Manager', 'System Manager'] } },
    { path: '/disposal', name: 'disposal', component: () => import('./pages/DisposalSuggestions.vue'), meta: { title: 'Hủy vật tư' } },
    { path: '/inspection-pending', name: 'inspectionPending', component: () => import('./pages/InspectionPending.vue'), meta: { title: 'Chờ kiểm nhập' } },
    { path: '/receipt-docs', name: 'receiptDocs', component: () => import('./pages/ReceiptDocs.vue'), meta: { title: 'Chứng từ nhận hàng còn thiếu' } },
    { path: '/supplier-docs', name: 'supplierDocs', component: () => import('./pages/SupplierDocs.vue'), meta: { title: 'Hồ sơ NCC' } },
    { path: '/item-review', name: 'itemReview', component: () => import('./pages/ItemReview.vue'), meta: { title: 'Rà soát danh mục' } },
    { path: '/bhyt-catalog', name: 'bhytCatalog', component: () => import('./pages/BhytCatalog.vue'), meta: { title: 'Xuất danh mục BHYT' } },
    { path: '/my-approvals', redirect: '/approvals' },  // UX-V34-14: dấu trang cũ
  { path: '/approvals', name: 'approvals', component: MyApprovals, meta: { title: 'Chờ tôi duyệt' } },
    { path: '/settings', name: 'settings', component: Settings, meta: { title: 'Cấu hình hệ thống', requireFeature: 'settings' } },
    // PRINT-CFG: Mẫu in tự cấu hình
    { path: '/print-templates', name: 'printTemplates', component: () => import('./pages/PrintTemplates.vue'), meta: { title: 'Mẫu in', requireFeature: 'settings' } },
    { path: '/users', name: 'users', component: Users, meta: { title: 'Người dùng & Phân quyền', requireFeature: 'users' } },
    { path: '/financial-reports', name: 'financialReports', component: FinancialReports, meta: { title: 'Báo cáo Tài chính', requireFeature: ['financial_reports', 'bhyt_settlement'] } },
    { path: '/batch-trace', name: 'batchTrace', component: BatchTrace, meta: { title: 'Truy xuất lô', requireFeature: 'batch_trace' } },
    { path: '/warehouse-map', name: 'warehouseMap', component: WarehouseMapPage, meta: { title: 'Bản đồ kho', requireFeature: 'warehouse_map' } },
    { path: '/map-editor', name: 'mapEditor', component: MapEditor, meta: { title: 'Thiết kế bản đồ', requireFeature: 'map_editor' } },
    { path: '/his-import', name: 'hisImport', component: HISImport, meta: { title: 'Nhập phiếu HIS' } },
    { path: '/help-doc', name: 'helpDoc', component: () => import('./pages/HelpDoc.vue'), meta: { title: 'Tài liệu hướng dẫn' } },  // UX-R6-AL
    { path: '/403', name: 'forbidden', component: Forbidden, meta: { title: 'Không có quyền' } },

    // T01: alias URL ngữ nghĩa → redirect tới route chuẩn (dễ nhớ/chia sẻ)
    { path: '/contracts', redirect: '/list/Framework%20Contract' },
    { path: '/suppliers', redirect: '/list/SC%20Supplier' },
    { path: '/items', redirect: '/list/SC%20Item' },
    { path: '/purchase-orders', redirect: '/list/SC%20Purchase%20Order' },
    { path: '/material-requests', redirect: '/list/SC%20Material%20Request' },
    { path: '/receipts', redirect: '/list/SC%20Purchase%20Receipt' },
    { path: '/transfers', redirect: '/list/SC%20Transfer%20Request' },
    { path: '/dispensing', redirect: '/list/SC%20Patient%20Dispensing' },
    { path: '/quality', redirect: '/list/SC%20Quality%20Inspection' },
    { path: '/stocktake', redirect: '/list/SC%20Inventory%20Count%20Sheet' },
    { path: '/inventory', redirect: '/stock-balance' },

    ...mobileRoutes,

    { path: '/:catch(.*)*', name: 'notfound', component: NotFound, meta: { title: '404' } },
  ],
})

router.beforeEach(async (to, from, next) => {
  const auth = useAuthStore()
  if (to.meta.public) return next()
  // Mobile routes bypass web auth guard — handled by the mobile guard below.
  // Gate on isNative() so web users hitting /m/* still go through web auth checks.
  if (to.meta.mobile && isNative()) return next()
  if (auth.isGuest) {
    if (to.path !== '/login') {
      return next({ path: '/login', query: { redirect: to.fullPath } })
    }
    return next()
  }

  // Access store load lần đầu (auth.boot đã load nhưng phòng race)
  const access = useAccessStore()
  if (!access.loaded) {
    // UX-V32-06: chỉ thử một lần ở đây; lỗi thì sang màn "Đang tải quyền" (tự thử lại, báo lỗi rõ) thay vì trang trắng
    try { await access.load(false, 1) } catch (e) {}
  }

  // Allow Forbidden / Dashboard / Login
  if (to.name === 'forbidden' || to.name === 'dashboard' || to.name === 'home') {
    return next()
  }
  // UX-V30-01: chưa tải được quyền (máy chủ chậm, lỗi mạng) → màn "Đang tải" tự thử lại, không báo thiếu quyền
  if (!access.loaded) {
    return next({ name: 'forbidden', query: { from: to.fullPath, loading: '1',
      r: 'Máy chủ phản hồi chậm nên chưa tải được quyền của tài khoản. Hệ thống đang thử lại…' } })
  }

  // Feature flag check
  // UX-V36-07: requireFeature có thể là danh sách — có một trong các tính năng là vào được
  const _rf = to.meta.requireFeature
  if (_rf && !(Array.isArray(_rf) ? _rf.some(f => access.canFeature(f)) : access.canFeature(_rf))) {
    return next({ name: 'forbidden', query: {
      from: to.fullPath,
      r: `Tính năng "${to.meta.title}" không nằm trong phạm vi quyền của anh/chị`,
    }})
  }

  // UX-R12-G4-07: trang công cụ dựa trên một loại chứng từ — không có quyền đọc thì sang trang 403 (không hiện trang trống)
  const _rd = to.meta.requireDoctypeRead
  if (_rd && !access.canDoctype(_rd, 'read')) {
    return next({ name: 'forbidden', query: { from: to.fullPath, r: `Vai trò của anh/chị không được xem "${to.meta.title}"` } })
  }

  // UX-R4-G4-12: trang chỉ dành cho một số vai
  const _rr = to.meta.requireRoles
  if (_rr && !(access.roles || []).some((r) => _rr.includes(r))) {
    return next({ name: 'forbidden', query: { from: to.fullPath, r: `Vai trò của anh/chị không được xem "${to.meta.title}"` } })
  }

  // UX-R4-G2-10: tài khoản chỉ mang vai tích hợp (không có vai nghiệp vụ SupplyCore khác) không vào các trang này
  const _dr = to.meta.denyOnlyRoles
  if (_dr) {
    const biz = (access.roles || []).filter((r) => r.startsWith('SupplyCore ') && r !== 'SupplyCore User' && !_dr.includes(r))
    const admin = (access.roles || []).includes('System Manager')
    if (!admin && !biz.length && (access.roles || []).some((r) => _dr.includes(r))) {
      return next({ name: 'forbidden', query: { from: to.fullPath, r: `Vai trò của anh/chị không được xem "${to.meta.title}"` } })
    }
  }

  // Phân hệ: phải có quyền với ít nhất một danh sách / màn hình trong phân hệ
  if (to.meta.requireWorkspace) {
    const ws = WORKSPACE_BY_ID[to.params.ws]
    if (!canSeeWorkspace(access, ws)) {
      return next({ name: 'forbidden', query: {
        from: to.fullPath,
        r: ws ? `Phân hệ "${ws.title}" không nằm trong phạm vi quyền của anh/chị` : 'Không tìm thấy phân hệ',
      }})
    }
  }

  // Module check qua URL :n
  if (to.meta.requireModule) {
    const mid = `m${to.params.n}`
    if (!access.canModule(mid)) {
      return next({ name: 'forbidden', query: {
        from: to.fullPath,
        r: `Module ${mid.toUpperCase()} không nằm trong phạm vi quyền của anh/chị`,
      }})
    }
  }

  // Doctype check
  if (to.meta.requireDoctype) {
    const dt = decodeURIComponent(to.params.dt || '')
    // Nếu doctype không nằm trong tracked list → cho qua (Frappe REST sẽ tự reject)
    if (dt && access.doctypes[dt] !== undefined && !access.canDoctype(dt, 'read')) {
      return next({ name: 'forbidden', query: {
        from: to.fullPath,
        r: `Vai trò của anh/chị không được xem "${doctypeLabel(dt) || DT[dt]?.label || dt}"`,
      }})
    }
  }

  next()
})

// Guard native: enforce server+token, redirect to /m/setup when missing.
// Runs after the web auth guard (which skips meta.mobile routes via the check above).
router.beforeEach(async (to) => {
  if (!isNative()) {
    // Web: let all routes through this guard — web auth guard already handled it.
    return true
  }
  if (to.meta.mobile) {
    if (to.name === 'mSetup') return true
    const ok = (await getServerUrl()) && (await getToken())
    return ok ? true : { name: 'mSetup' }
  }
  // Native but targeting a non-mobile route → redirect to mobile shell.
  return { path: '/m' }
})

// U-13: tiêu đề tab cụ thể — số chứng từ + loại, tên danh sách, tên phân hệ
export function setPageTitle(t) { document.title = t ? `${t} — SupplyCore` : 'SupplyCore' }
router.afterEach((to) => {
  const dt = to.params?.dt ? decodeURIComponent(to.params.dt) : ''
  const label = dt ? (DT[dt]?.label || doctypeLabel(dt)) : ''
  if (to.name === 'docView') setPageTitle(to.params.name === 'new' ? `Tạo ${label}` : `${to.params.name} — ${label}`)
  else if (to.name === 'docList') setPageTitle(label)
  else if (to.name === 'workspace') setPageTitle(WORKSPACE_BY_ID[to.params.ws]?.title || to.meta?.title)
  else if (to.name === 'module') setPageTitle(MODULES.find(m => m.route === to.path)?.name || to.meta?.title)
  else setPageTitle(to.meta?.title)
})

export default router
