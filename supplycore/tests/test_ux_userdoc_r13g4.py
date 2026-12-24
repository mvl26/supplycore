"""UX-R13-G4 — tài liệu xem nhanh, nhãn Yêu cầu vật tư, kho tri thức trợ lý, chặn trang theo quyền, cảnh báo, mẫu in.
bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_r13g4"""

import json
import os

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.assistant import kb

APP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # apps/supplycore
PO = "SC Purchase Order"


def _src(rel):
    with open(os.path.join(APP, rel), encoding="utf-8") as f:
        return f.read()


def _user(email, roles):
    if not frappe.db.exists("User", email):
        u = frappe.get_doc({"doctype": "User", "email": email, "first_name": "R13G4 " + email.split(".")[1], "send_welcome_email": 0,
                            "user_type": "System User", "roles": [{"role": r} for r in roles]})
        u.flags.ignore_permissions = True
        u.insert()
    return email


class TestR13G4(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ---------------- R13-G4-01: tài liệu xem nhanh ----------------
    def test_01_kb_and_manual_have_peek_section(self):
        doc = _src("docs/kb/huong-dan-xem-nhanh-chung-tu.md")
        for s in ("Xem chi tiết", "Ctrl", "chuột giữa", "Esc", "bấm ra ngoài", "Không có quyền xem", "phủ toàn màn hình",
                  "đếm mù", "phạm vi kho", "mã hoặc một phần tên", "Gộp nhiều yêu cầu vật tư thành PO"):
            self.assertIn(s, doc)
        dsl = _src("docs/_manual_build/content/10_ch1.dsl")
        self.assertIn("H3\t1.2.8\tXem nhanh bản ghi liên kết", dsl)

    def test_01_assistant_finds_peek_doc(self):
        kb.rebuild()
        for q in ("xem nhanh", "bấm vào mã", "cửa sổ bên phải mở tab mới"):
            srcs = [h["source"] for h in kb.search(q, 6)]
            self.assertTrue(any(s.endswith("huong-dan-xem-nhanh-chung-tu.md") or s.endswith("10_ch1.dsl") for s in srcs), (q, srcs))
        from supplycore.assistant import links
        self.assertIn("docs/kb/huong-dan-xem-nhanh-chung-tu.md", links.allowed_docs())

    # ---------------- R13-G4-02: nút gộp YCVT ----------------
    def test_02_merge_button_label(self):
        acts = _src("frontend/src/actions.js")
        self.assertIn("label: 'Gộp nhiều yêu cầu vật tư thành PO'", acts)
        self.assertNotIn("nhiều đề nghị thành PO", acts)
        um = _src("supplycore/assistant/ui_map.json")
        self.assertNotIn("Gộp nhiều đề nghị", um)

    # ---------------- R13-G4-03: kho tri thức chỉ tài liệu người dùng ----------------
    def test_03_kb_sources_user_docs_only(self):
        rels = [os.path.relpath(p, APP) for p in kb._doc_files()]
        self.assertTrue(rels)
        for r in rels:
            self.assertTrue(r.startswith(os.path.join("docs", "kb")) or r.startswith(os.path.join("docs", "_manual_build", "content")), r)
        for bad in ("E2E_MAIN_FLOW_SCENARIO.md", "E2E_MAIN_FLOW_LOG.md", "PHAN_TICH_YEUCAU_CAITIEN_CR_20260624.md",
                    "SupplyCore_QA_Report_25052026.md", "SupplyCore_HuongDanSuDung_v1.0.docx"):
            self.assertFalse(any(r.endswith(bad) for r in rels), bad)

    def test_03_no_old_name_in_user_sources(self):
        kb.rebuild()
        data = kb._load()
        bad = []
        for c in data["chunks"]:
            if c["source"] == kb.TEST_DOC:  # ghi chép kiểm thử nội bộ — không trích dẫn cho người dùng
                continue
            t = kb.norm(c["heading"] + " " + c["text"])
            for old in ("yeu cau mua", "gop nhieu de nghi"):
                if old in t and "truoc day goi la" not in t:
                    bad.append((c["source"], old))
        self.assertEqual(bad, [])
        from supplycore.assistant.agent import SYSTEM_PROMPT
        self.assertIn("Yêu cầu vật tư", SYSTEM_PROMPT)
        self.assertIn("không lặp lại chữ cũ", SYSTEM_PROMPT)

    # ---------------- R13-G4-04: chặn trang theo quyền, xưng hô ----------------
    def test_04_router_guards(self):
        src = _src("frontend/src/router.js")
        want = {"/supplier-recon": "requireDoctypeRead: 'SC Supplier Reconciliation'", "/abc-analysis": "requireDoctypeRead: 'SC ABC Analysis'",
                "/stock-reports": "requireDoctypeRead: 'SC Stock Ledger Entry'", "/dept-cost": "requireFeature: 'dept_cost'",
                "/his-consumption": "requireFeature: 'his_consumption'"}
        for route, guard in want.items():
            line = next(ln for ln in src.splitlines() if f"path: '{route}'" in ln)
            self.assertIn(guard, line)
        self.assertNotIn("của bạn", src)

    def test_04_features_match_server_guards(self):
        from supplycore.api.access import menu
        sk = _user("r13g4.sk.test@sc.local", ["SupplyCore Storekeeper"])
        ex = _user("r13g4.gd.test@sc.local", ["SupplyCore Executive"])
        frappe.set_user(sk)
        f = menu()["features"]
        self.assertFalse(f["dept_cost"])  # thủ kho: R-05 bị chặn
        self.assertTrue(f["his_consumption"])
        from supplycore.utils.dept_cost import _require_access
        with self.assertRaises(frappe.PermissionError) as cm:
            _require_access()
        self.assertIn("anh/chị", str(cm.exception))
        frappe.set_user(ex)
        f = menu()["features"]
        self.assertTrue(f["dept_cost"])
        self.assertFalse(f["his_consumption"])  # GĐ không thuộc nhóm vận hành HIS
        frappe.set_user("Administrator")
        f = menu()["features"]
        self.assertTrue(f["dept_cost"] and f["his_consumption"])

    def test_04_guard_wording(self):
        from supplycore.utils.guards import require
        frappe.set_user(_user("r13g4.sk.test@sc.local", ["SupplyCore Storekeeper"]))
        with self.assertRaises(frappe.PermissionError) as cm:
            require({"System Manager"}, "báo cáo X")
        self.assertIn("Vai trò của anh/chị", str(cm.exception))

    # ---------------- R13-G4-05: cảnh báo ----------------
    def test_05_alert_labels_and_names(self):
        self.assertEqual(frappe.get_meta("SC Alert").get_label("escalated_at"), "Thời điểm chuyển cấp trên")
        acts = _src("frontend/src/actions.js")
        self.assertNotIn("'Email user'", acts)
        self.assertIn("label: 'Người được phân công'", acts)
        from supplycore.api.frontend import user_full_names, _alert_assignees
        sk = _user("r13g4.sk.test@sc.local", ["SupplyCore Storekeeper"])
        frappe.set_user(sk)
        names = user_full_names(json.dumps([sk, "khongco@x.local"]))
        self.assertEqual(names, {sk: frappe.utils.get_fullname(sk)})
        frappe.set_user("Administrator")
        opts = _alert_assignees()
        self.assertTrue(any(o["value"] == sk and "R13G4" in o["label"] for o in opts))
        frappe.set_user("Guest")
        with self.assertRaises(frappe.PermissionError):
            user_full_names(json.dumps([sk]))

    def test_05_assistant_user_names(self):
        from supplycore.assistant.tools import _vi_values
        sk = _user("r13g4.sk.test@sc.local", ["SupplyCore Storekeeper"])
        out = _vi_values({"assigned_to": sk, "sc_recipients": f"{sk}, Administrator"})
        self.assertEqual(out["assigned_to_name"], frappe.utils.get_fullname(sk))
        self.assertIn(frappe.utils.get_fullname(sk), out["sc_recipients_name"])

    # ---------------- R13-G4-06: mẫu in ----------------
    def test_06_font_size_and_doctype_label(self):
        from supplycore.api import print_template as api
        from supplycore.utils import print_template as ptl
        d = api.new_config(PO, based_on="PF-05 Đơn đặt hàng")["doc"]
        d["template_name"] = "R13G4 test cỡ chữ"
        d["font_size"] = "12;}</style><script>alert(1)</script>"
        with self.assertRaises(frappe.ValidationError) as cm:
            api.save_template(json.dumps(d, ensure_ascii=False))
        self.assertIn("Cỡ chữ phải là số từ 6 đến 30", str(cm.exception))
        d["font_size"] = 99
        with self.assertRaises(frappe.ValidationError):
            api.save_template(json.dumps(d, ensure_ascii=False))
        d["font_size"] = 12
        d["header_fields"] = [{"fieldname": "khong_co_truong", "label": "X"}]
        frappe.local.lang = "en"  # câu báo vẫn dùng nhãn tiếng Việt dù phiên mang ngôn ngữ khác
        try:
            with self.assertRaises(frappe.ValidationError) as cm:
                api.save_template(json.dumps(d, ensure_ascii=False))
        finally:
            frappe.local.lang = "vi"
        self.assertIn("Đơn mua hàng", str(cm.exception))
        self.assertNotIn(PO, str(cm.exception))
        self.assertEqual(ptl._dt_vi(PO), "Đơn mua hàng")
