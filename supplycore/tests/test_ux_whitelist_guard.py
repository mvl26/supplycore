"""Chặn hồi quy: decorator @frappe.whitelist bị tách khỏi hàm khi chèn hàm phụ (R6-G2-01).
bench --site <site> run-tests --module supplycore.tests.test_ux_whitelist_guard"""

import ast
import os

import frappe
from frappe.tests.utils import FrappeTestCase

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestWhitelistGuard(FrappeTestCase):
    def test_no_private_function_whitelisted(self):
        bad = []
        for root, _d, files in os.walk(APP):
            for f in files:
                if not f.endswith(".py"):
                    continue
                p = os.path.join(root, f)
                for n in ast.walk(ast.parse(open(p, encoding="utf-8").read())):
                    if isinstance(n, ast.FunctionDef) and n.name.startswith("_") and \
                            any("whitelist" in ast.unparse(d) for d in n.decorator_list):
                        bad.append(f"{os.path.relpath(p, APP)}:{n.lineno} {n.name}")
        self.assertEqual(bad, [], "Hàm nội bộ bị whitelist — decorator có thể đã tách khỏi hàm API")

    def test_record_count_whitelisted(self):
        from supplycore.utils import stock_count
        self.assertIn(stock_count.record_count, frappe.whitelisted)
