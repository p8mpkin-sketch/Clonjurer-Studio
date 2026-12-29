"""静态采集的保守分流，含本机 Chromium 场景。"""

import unittest
from unittest.mock import Mock, patch

import config
from core.clone.capture import CaptureMixin
from core.clone.js import STATIC_READY_JS
from tests._env import has_modules


class StaticReady(unittest.TestCase):
    def setUp(self):
        self.engine = CaptureMixin()
        self.engine._nav_failed = []
        self.engine._src_html = "<html><body>text</body></html>"
        self.engine._unlock_scroll = Mock(return_value=0)
        self.page = Mock()
        self.page.evaluate.return_value = True

    def test_require_every_signal(self):
        check = self.engine._static_ready
        self.assertTrue(check(self.page, True, 0, 0))
        for args in [(False, 0, 0), (True, None, 0), (True, 1, 0), (True, 0, 1)]:
            self.assertFalse(check(self.page, *args))
        with patch.object(config, "STATIC_READY_FAST_PATH", False):
            self.assertFalse(check(self.page, True, 0, 0))
        self.engine._nav_failed = [("image", "url", "failed")]
        self.assertFalse(check(self.page, True, 0, 0))

    def test_unstable_or_unreadable_falls_back(self):
        for value in [
            None,
            "<SCRIPT>document.currentScript.remove()</SCRIPT>",
            '<body onload = "update()">',
            '<svg/onload="refresh()">',
            '<a href="javascript:go()">',
            '<meta http-equiv="refresh">',
        ]:
            self.engine._src_html = value
            self.assertFalse(self.engine._static_ready(self.page, True, 0, 0))
        self.assertFalse(self.page.evaluate.called)
        self.engine._src_html = "<p>OK</p>"
        self.engine._unlock_scroll.return_value = 1
        self.assertFalse(self.engine._static_ready(self.page, True, 0, 0))
        self.page.evaluate.side_effect = RuntimeError("page closed")
        self.assertFalse(self.engine._static_ready(self.page, True, 0, 0))

    @unittest.skipUnless(has_modules("playwright"), "需要本机浏览器")
    def test_native_browser_gate(self):
        from playwright.sync_api import sync_playwright, Error

        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Error as exc:
                if "Executable doesn't exist" in str(exc):
                    self.skipTest("本机未安装 Chromium")
                raise
            page = browser.new_page()
            page.set_content('<p style="height:3000px">long static content</p>')
            self.assertTrue(page.evaluate(STATIC_READY_JS))
            for html in [
                "<iframe></iframe>",
                "<img loading=lazy>",
                '<p data-src="abc"></p>',
                "<video></video>",
                '<p style="content-visibility:auto">below</p>',
                "<script>setTimeout(()=>{},1000)</script>",
                "<style>@keyframes a {to{opacity:0}} p{animation:a 1s infinite}</style><p>x</p>",
            ]:
                page.set_content(html)
                self.assertFalse(page.evaluate(STATIC_READY_JS), html)
            browser.close()
