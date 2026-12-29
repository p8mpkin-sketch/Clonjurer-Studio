"""Offline dynamic entry selection, window coverage and local filtering."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from core.cloner_engine import ClonerEngine
from core.clone.windowed import (
    COLLECT_GRID_JS,
    MATERIALIZE_GRID_JS,
    COLLECTION_FILTER_JS,
)
from tests._env import has_modules


class RuntimeGate(unittest.TestCase):
    def test_page_errors_text_and_height_can_all_veto(self):
        accept = ClonerEngine._runtime_acceptable
        good = dict(score=98, text_recall=0.99, text_precision=0.97, height_ratio=1)
        self.assertTrue(accept(98.5, good, []))
        self.assertFalse(accept(98.6, good, []))
        self.assertFalse(accept(98, good, ["Error"]))
        self.assertFalse(accept(97, {}, []))
        for key in ("text_recall", "text_precision", "height_ratio"):
            self.assertFalse(accept(96, dict(good, **{key: 0.8}), []))
        self.assertFalse(accept(75, dict(good, score=76), []))
        self.assertTrue(accept(75, dict(good, score=82), []))

    def test_module_alias_requires_unambiguous_local_asset(self):
        with tempfile.TemporaryDirectory() as folder:
            engine = ClonerEngine(1, None, None, None)
            engine.ws = Path(folder)
            engine._target = "https://example.org/"
            existing = engine.ws / "app.js"
            existing.touch()
            files = {}
            for i, url in enumerate(
                [
                    "app.js",
                    "chunks/1.mjs",
                    "other.js?a",
                    "other.js?b",
                    "../bad.js",
                    "/other.example/lib.js",
                ]
            ):
                files[engine._target + url] = dict(
                    ext=".js", abs_path=engine.ws / str(i)
                )
            files["https://other.example/extra.js"] = dict(ext=".js", abs_path=existing)
            self.assertEqual(
                engine._runtime_modules(files), {"/chunks/1.mjs": engine.ws / "1"}
            )


@unittest.skipUnless(has_modules("playwright"), "requires Playwright")
class WindowedGrid(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright

        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser = cls.pw.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        ctx = self.browser.new_context(viewport=dict(width=900, height=600))
        self.addCleanup(ctx.close)
        self.page = ctx.new_page()
        self.page.set_content(
            '<main><input type=search><div id=g style="height:1600px"></div></main>'
        )

    def sample(self, start, corrupt=False):
        self.page.evaluate(
            """([start,corrupt])=>{
            const g=document.querySelector('#g');
            g.style.marginTop=(start*80)+'px';
            g.style.height=(1600-start*80)+'px';
            g.replaceChildren();
            for(let i=start;i<start+10;i++){
              const row=document.createElement('div');
              row.style.cssText="display:grid;grid-template-columns:1fr 1fr;height:80px";
              for(const j of [0,1]){
                const tile=document.createElement('a');
                tile.setAttribute('aria-label',(corrupt?'other':'tile')+(2*i+j));
                tile.textContent=tile.getAttribute('aria-label');
                row.append(tile);
              }
              g.append(row);
            }
            scrollTo(0,start*80);
        }""",
            [start, corrupt],
        )
        self.page.evaluate(COLLECT_GRID_JS)

    def test_partial_coverage_preserves_original_nodes(self):
        self.sample(0)
        self.sample(8)
        self.assertEqual(self.page.evaluate(MATERIALIZE_GRID_JS), 0)
        self.assertEqual(self.page.locator("#g > div").count(), 10)

    def test_unknown_or_reordered_rows_never_filled_in(self):
        self.sample(0)
        self.sample(8, True)
        self.sample(10)
        self.assertEqual(self.page.evaluate(MATERIALIZE_GRID_JS), 0)

    def test_complete_collection_scroll_filter_restore(self):
        for start in [0, 8, 10]:
            self.sample(start)
        self.assertEqual(self.page.evaluate(MATERIALIZE_GRID_JS), 20)
        doc = self.page.content()
        self.page.goto("about:blank")
        self.page.set_content(doc.replace("<head>", "<head>" + COLLECTION_FILTER_JS))
        self.assertEqual(self.page.locator("#g > div").count(), 10)
        self.page.evaluate("scrollTo(0,800)")
        self.page.locator('[aria-label="tile39"]').wait_for(timeout=2000)
        box = self.page.locator("input")
        box.fill("TILE38")
        self.assertEqual(
            self.page.locator("#g a:visible").all_text_contents(), ["tile38"]
        )
        box.fill("")
        self.assertEqual(self.page.locator("#g a:visible").count(), 20)
        self.assertEqual(
            self.page.locator("#g").evaluate(
                "g=>g.offsetHeight+parseFloat(g.style.marginTop)"
            ),
            1600,
        )

    def test_card_filter_skips_ambiguous_inputs_and_preserves_navigation(self):
        cards = (
            "<ul>"
            + "".join(f'<li><h4><a href="/">{i}</a></h4></li>' for i in range(8))
            + "</ul>"
        )
        self.page.set_content(
            COLLECTION_FILTER_JS
            + "<main><input type=search><input type=search>"
            + cards
            + "<nav>"
            + cards
            + "</nav></main>"
        )
        self.page.locator("input").first.fill("4")
        self.assertEqual(self.page.locator("li:visible").count(), 16)
        self.page.locator("input").last.evaluate("x=>x.remove()")
        self.page.locator("input").fill("3")
        self.assertEqual(self.page.locator("li:visible").count(), 9)
        self.page.locator("input").fill("")
        self.assertEqual(self.page.locator("li:visible").count(), 16)

    def test_failed_script_preserves_files_and_successful_trial_serves_dependencies(
        self,
    ):
        with tempfile.TemporaryDirectory() as folder:
            engine = ClonerEngine(1, None, None, None)
            engine.ws = Path(folder)
            engine._target = "https://example.org/"
            engine.log = Mock()
            engine._load_clone = lambda page, base: page.goto(base)
            engine._full_shot = lambda page, path, _: page.screenshot(path=path)
            main = engine.ws / "index.html"
            main.write_text("fallback")
            self.page.set_content("<p>Saved</p>")
            self.page.screenshot(path=engine.ws / "original_preview.png")
            (engine.ws / "original_text.txt").write_text("Saved")
            module = engine.ws / "bundle.js"
            manifest = {
                "https://example.org/chunk.js": dict(ext=".js", abs_path=module)
            }
            for failing in [True, False]:
                module.write_text(
                    'throw Error("startup")'
                    if failing
                    else 'document.body.dataset.ready="1"'
                )
                engine._runtime_entry = '<p>Saved</p><script src="/chunk.js"></script>'
                out = engine._try_runtime(self.page.context, 98, manifest)
                self.assertEqual(out is None, failing, engine._runtime_test)
                self.assertEqual(main.read_text() == "fallback", failing)
                self.assertEqual((engine.ws / "chunk.js").exists(), not failing)
                self.assertFalse((engine.ws / ".trial.png").exists())

    def test_deck_reversible_and_respects_bounds(self):
        from core.clone.offline_controls import DECK_JS

        self.page.set_content(
            DECK_JS
            + """
          <div role=application>
           <div class=slides>
            <section class=present>First</section>
            <section hidden inert class=future>Second</section>
           </div>
           <aside class=controls><button disabled class=navigate-left>Prev</button>
           <button class=navigate-right>Next</button></aside>
          </div>"""
        )
        self.page.locator(".navigate-right").click()
        self.assertEqual(
            self.page.locator("section:visible").all_text_contents(), ["Second"]
        )
        self.assertTrue(self.page.locator(".navigate-right").is_disabled())
        self.page.locator(".navigate-left").click()
        self.assertEqual(
            self.page.locator("section:visible").all_text_contents(), ["First"]
        )

    def test_table_preserves_initially_hidden_records(self):
        from core.clone.offline_controls import TABLE_JS

        self.page.set_content(
            TABLE_JS
            + """
          <main><div role=group aria-label="Filter rows">
          <button aria-pressed=true>All</button><button aria-pressed=false>Archived</button>
          <button aria-pressed=false>Open</button></div>
          <table><tbody><tr><td>One</td><td>Open</td></tr>
          <tr><td>Two</td><td>Archived</td></tr>
          <tr hidden><td>Three</td><td>Archived</td></tr></tbody></table></main>"""
        )
        self.page.get_by_text("Archived", exact=True).first.click()
        self.assertEqual(
            self.page.locator("tr:visible td:first-child").all_text_contents(), ["Two"]
        )
        self.page.get_by_text("All", exact=True).click()
        self.assertEqual(
            self.page.locator("tr:visible td:first-child").all_text_contents(),
            ["One", "Two"],
        )

    def test_theme_requires_a_real_style_change(self):
        from core.clone.offline_controls import THEME_JS

        self.page.set_content(
            THEME_JS + '<button aria-label="Use dark mode">Change</button>'
        )
        button = self.page.locator("button")
        button.click()
        self.page.wait_for_timeout(400)
        self.assertFalse(self.page.locator("html.dark").count())
        self.page.add_style_tag(
            content="html.dark body {background-color:rgb(4,5,6);color:white}"
        )
        button.click()
        self.page.wait_for_timeout(400)
        self.assertEqual(
            self.page.locator("body").evaluate(
                "e=>getComputedStyle(e).backgroundColor"
            ),
            "rgb(4, 5, 6)",
        )
        button.click()
        self.page.wait_for_timeout(400)
        self.assertFalse(self.page.locator("html.dark").count())
