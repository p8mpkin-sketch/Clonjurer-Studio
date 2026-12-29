"""Local preflight and completed asset checks. Never submit paid requests."""

import argparse
from playwright.sync_api import sync_playwright, expect


def run(port, music_id):
    origin = f"http://127.0.0.1:{port}"
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome", headless=True)
        p = b.new_page()
        p.set_default_timeout(6000)
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on(
            "request",
            lambda r: errors.append("unexpected submit") if r.url.endswith("/studio/create") else None,
        )
        p.goto(origin + "/#studio")
        el = p.locator
        el(".s4-gallery button").first.wait_for()
        for w in (1280, 390, 320):
            p.set_viewport_size(dict(width=w, height=840))
            for kind, route, prompt, required in [
                ("视频", "fal", "为自然馆制作十二秒竖屏视频", "Veo"),
                ("三维", "fal", "做一个高精度 3D 模型", "Hunyuan"),
                ("音频", "sound", "原创音乐，18秒，无人声", "Sound"),
            ]:
                el(".s4-prompt textarea").fill(prompt)
                s = p.get_by_label(kind + "生成引擎")
                s.wait_for()
                s.select_option(route)
                el(".s4-engines small").first.wait_for()
                el(".s4-go").first.click()
                dialog = el(".s4-dialog[open]")
                expect(dialog).to_contain_text(required)
                if kind == "视频":
                    expect(dialog).to_contain_text("2 次生成")
                if kind == "音频":
                    expect(dialog).to_contain_text("18 秒")
                assert dialog.evaluate(
                    "e=>e.scrollWidth<=e.clientWidth+2 && e.getBoundingClientRect().right<=innerWidth+1"
                )
                p.keyboard.press("Escape")
                assert el(".s4-page").evaluate("e=>e.scrollWidth<=e.clientWidth+2")
                if w == 390 and kind == "视频":
                    p.screenshot(path="dist/studio4-validation/media-preview.png")
                el(".s4-hint button").first.click()
        print("3 engines × 3 widths")
        if music_id:
            p.goto(origin + f"/?task={music_id}")
            audio = el(".s4-sound audio")
            audio.wait_for()
            p.wait_for_function("document.querySelector('.s4-sound audio')?.duration>0")
            assert abs(audio.evaluate("a=>a.duration") - 18) < 0.15
            assert el(".s4-files").get_by_text("Sound", exact=False).count()
            p.get_by_role("button", name="用此要求再创作").first.click()
            el(".s4-go").first.click()
            expect(el(".s4-dialog[open]")).to_contain_text("18 秒")
            print("Sound 18s")
        assert not errors, errors
        b.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--port", type=int, default=8899)
    cli.add_argument("--sound", type=int)
    args = cli.parse_args()
    run(args.port, args.sound)
