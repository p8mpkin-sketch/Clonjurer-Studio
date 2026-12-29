"""检查 V2 页面事件、API 调用和接口说明是否同步。"""
import re
import tempfile
import unittest
from pathlib import Path

from tools import ui_contract as contract


class UiContractTests(unittest.TestCase):
    def test_contract_matches_frontend_and_backend(self):
        self.assertEqual(contract.document(), contract.DOCUMENT.read_text(encoding="utf8"),
                         "页面或接口有变更，请核对后运行 python tools/ui_contract.py")

    def test_route_parameter_types(self):
        self.assertTrue(contract.matches_path('/api/tasks/<int:task_id>', '/api/tasks/{}'))
        self.assertTrue(contract.matches_path('/api/tasks/<int:task_id>', '/api/tasks/42'))
        self.assertFalse(contract.matches_path('/api/tasks/<int:task_id>', '/api/tasks/batch'))
        self.assertFalse(contract.matches_path('/api/tasks/<int:task_id>', '/api/tasks/42/stats'))

    def test_request_verb_comes_from_javascript(self):
        with tempfile.TemporaryDirectory() as tmp:
            js = Path(tmp) / 'sample.js'
            js.write_text("""
                fetch('/api/v4/docker/' + id + '/logs');
                fetch('/api/tasks/' + id, {method: 'PATCH', body: JSON.stringify(args)});
                apiJson('/api/tasks/' + id, {method: 'DELETE'});
            """, encoding="utf8")
            self.assertEqual(list(contract.requests_in(js)), [
                ('GET', '/api/v4/docker/{}/logs'),
                ('PATCH', '/api/tasks/{}'),
                ('DELETE', '/api/tasks/{}'),
            ])

    def test_named_event_handlers(self):
        """静态检查直接绑定的方法名。内联赋值与复合表达式交给浏览器测试。"""
        root = contract.ROOT
        scripts = '\n'.join(f.read_text(encoding="utf8") for folder in ('studio', 'v2')
                            for f in (root / 'static' / folder).rglob('*.js'))
        names = set(re.findall(r'(?:function\s+|^ +(?:async )?)(\w+)\([^\n)]*\)\s*\{', scripts, re.M))
        names.update(re.findall(r'\bconst\s+(\w+)\s*=\s*(?:async\s+)?\(', scripts))
        names.update(re.findall(r'^\s*(\w+):\s*\([^)]*\)\s*=>', scripts, re.M))
        for file in (root / 'templates').rglob('*.html'):
            with self.subTest(file=file.name):
                refs = set(re.findall(r'@\w+(?:\.\w+)*="(\w+)(?:\(|")', file.read_text(encoding="utf8")))
                self.assertFalse(refs - names, f"找不到事件方法 {refs - names}")


if __name__ == '__main__':
    unittest.main()
