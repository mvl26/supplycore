import { useAuthStore } from '../stores/auth'
// frontend/src/mobile/mobileRoutes.js
export const mobileRoutes = [
  {
    path: '/m/setup',
    name: 'mSetup',
    component: () => import('./ServerLogin.vue'),
    meta: { public: true, mobile: true, layout: 'mobile-blank' },
  },
  {
    path: '/m',
    component: () => import('./MobileShell.vue'),
    meta: { mobile: true },
    children: [
      // UX-V48-09: kế toán / mua sắm / lãnh đạo mở vào Duyệt; vai kho / khoa mở vào Tra cứu
      { path: '', redirect: () => {
        try {
          const roles = (useAuthStore().user?.roles || []).map(r => r.role || r)
          const office = ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'SupplyCore Purchaser', 'SupplyCore Executive']
          const floor = ['SupplyCore Storekeeper', 'Warehouse Officer', 'SupplyCore Ward Staff', 'Pharmacy Officer', 'QC Officer']
          if (roles.some(r => office.includes(r)) && !roles.some(r => floor.includes(r))) return '/m/approve'
        } catch (e) {}
        return '/m/lookup'
      } },
      {
        path: 'lookup',
        name: 'mLookup',
        component: () => import('./screens/StockLookup.vue'),
        meta: { mobile: true, title: 'Tra cứu' },
      },
      {
        path: 'approve',
        name: 'mApprove',
        component: () => import('./screens/ApproveDocs.vue'),
        meta: { mobile: true, title: 'Duyệt phiếu' },
      },
      {
        path: 'receiving',
        name: 'mReceiving',
        component: () => import('./screens/Receiving.vue'),
        meta: { mobile: true, title: 'Tiếp nhận' },
      },
      // UX-V06 (mục 0.3 điểm 7): nhận chuyển kho, ghi nhiệt độ trên app di động
      {
        path: 'transfer-in',
        name: 'mTransferIn',
        component: () => import('./screens/TransferIn.vue'),
        meta: { mobile: true, title: 'Chuyển đến' },
      },
      {
        path: 'temperature',
        name: 'mTemperature',
        component: () => import('./screens/Temperature.vue'),
        meta: { mobile: true, title: 'Nhiệt độ' },
      },
      {
        path: 'dashboard',
        name: 'mDashboard',
        component: () => import('./screens/MobileDashboard.vue'),
        meta: { mobile: true, title: 'Bảng tin' },
      },
    ],
  },
]
