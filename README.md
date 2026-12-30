<div align="center">

<img src="static_vendor/brand/icon-192.png" width="80" alt="Clonjurer paper plane" />

# Clonjurer Studio

**Turn a live JavaScript page into a local project you can run and interact with offline.**

Capture a page you have permission to copy. Clonjurer Studio runs Chromium, bundles scripts and assets into a Flask project, and shows you what changed. Test controls in the exported copy or reopen an earlier version by date. **Cloning needs no AI key.**

[**20-site download benchmark**](#benchmarks) · **98.10 / 100** visual similarity · **120 / 120** matching action outcomes · **92.23 s** summed cold export time

[**简体中文**](README.zh-CN.md) · **English** · [Website cloning](#website-cloning) · [Benchmarks](#benchmarks) · [Quick start](#quick-start) · [AI Studio](#ai-studio)

![Preview](https://img.shields.io/badge/V4-developer%20preview-127353?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.13-244e43?style=flat-square)
![Chromium](https://img.shields.io/badge/browser-Playwright%20%2B%20Chromium-244e43?style=flat-square)
[![GitHub stars](https://img.shields.io/github/stars/p8mpkin-sketch/Clonjurer-Studio?style=flat-square)](https://github.com/p8mpkin-sketch/Clonjurer-Studio/stargazers)

<img src="docs/assets/comparison.jpg" width="100%" alt="Ridge compared with the locally cloned page" />

<sub>Ridge, one of four local demos. The score describes this capture only. The UI is in Simplified Chinese.</sub>

</div>

## Website cloning

Imagine your team is replacing a homepage tomorrow. Capture the desktop and phone layouts today. Check the hero image, fonts and mobile menu, then hand off a runnable copy. After the redesign, open the earlier prototype by date.

| Job | Workflow | What you get |
| --- | --- | --- |
| Save a dynamic page | Choose a viewport. Chromium runs scripts, scrolls for lazy content and collects rendered markup, styles, fonts and media. | A local page with rewritten references, a source screenshot and a preview. |
| Capture a group of pages | Paste one URL per line. The workspace removes duplicates and accepts up to 50 unique URLs per batch. Multi-page mode follows same-site pages up to a configurable limit of 20 including the start page. | Per-job progress, project grouping and retries for individual failures. |
| Find visual regressions | Drag the divider, open the heatmap and expand the resource details. | Evidence of layout shifts, text differences and missing assets. |
| Check behavior | Compare sampled buttons, tabs and expandable controls. Try critical flows in the preview. | A separate record of which controls responded. A passing sample covers only the tested behavior. |
| Repair layout issues | Optionally send screenshots to a configured vision model. Render and score the proposed patch again. | Only changes that improve the score are kept. Model calls can incur charges. |
| Hand off a site | Download the ZIP. In a trusted, extracted project run `bash run.sh` or `run.bat` on Windows. | Local assets, templates, a Flask entry point and a dependency list. First launch requires Python and may need internet access for installation. |
| Follow a redesign | Schedule another capture from the result and filter by date, project or site. | Dated prototypes, individual downloads and indexed batch exports. |

### Keep interactions in the download

1. Use an authorized, public HTTPS page that needs no sign-in. Choose single page (**单页克隆**) and website project (**网站工程**). Under advanced settings (**高级设置**), leave network fallback and script disabling off.
2. Enable screenshot scoring (**对比原站截图并计算还原度**), local replay (**附加本地交互演示**) and fast archiving (**优先快速归档**). Studio checks the first viewport over local HTTP while packaging. A failed fast capture triggers the full builder.
3. Confirm that the result includes local replay. Extract your trusted ZIP, then run `bash run.sh` or `run.bat` from the folder containing `app.py`. Initial dependency installation needs a connection. Open the printed loopback address, disconnect from the internet and try the controls.

**Test the downloaded project.** Interactive replay runs locally. Studio previews, history and remote sharing use snapshots. Re-export older downloads to get the new behavior. [Replay options and limitations](docs/STUDIO.md#本机交互演示)

Cloning preserves what a browser can observe. Server source, databases, accounts and payment services stay with the original site. Unvisited states, live data and modules that never loaded can be missing offline.

<details>
<summary><strong>Follow a page through the engine</strong></summary>

1. [Capture](core/clone/capture.py) records rendered content and resources observed by the browser.
2. [Download](core/clone/download.py) and [localization](core/clone/localize.py) reuse identical content through a shared cache and rewrite references in HTML, CSS and scripts.
3. [Visual scoring](core/clone/scoring.py) compares rendered candidates with the source. [Interaction checks](core/clone/interaction_check.py) compare control responses separately. The standard workflow can make a download available before scoring ends. The fast archive checks local HTTP before publishing the interactive project.
4. [Packaging](core/flask_generator.py) bundles the page, assets and available response data. [History](core/history.py) keeps dated versions. [Prototype preview](core/prototype.py) reads files directly from each archive.

[Workspace guide](docs/STUDIO.md) · [Deployment and history](docs/DEPLOYMENT.md) · [API map](docs/UI-CONTRACT.md)

</details>

## Benchmarks

### 20 dynamic sites, tested from the exported ZIPs

| Metric | Current export | Earlier export | Browsertrix archive replay |
| --- | ---: | ---: | ---: |
| First viewport vs. fixed reference, out of 100 | **98.10** | 97.43 | 95.94 |
| Summed cold export time | **92.23 s** | 102.25 s | 212.72 s |
| Actions that responded | **120/120** | 120/120 | 114/120 |
| Outcomes matching the source | **120/120** | 120/120 | 99/120 |

Each of 20 ZIPs was extracted and started three times. Chromium opened the HTTP root with external requests blocked. Two actions per site gave 40 distinct actions and 120 checks. The visual score weights full first viewports equally. Times sum the individual exports with two workers and include build-time validation. We reused the previous Browsertrix WARC captures, timings and fixed reference images.

- **Delivery.** Summed cold export time fell 9.8%. All 274 Docusaurus previews rendered locally. The 64 newly covered images include 59 bitmaps and five original SVG placeholders. Leaflet passed seven zoom checks with the same local tiles for both tools.
- **Variation.** Round means were 98.11, 97.93 and 98.26. Fourteen sites averaged at least 98. Random charts, rotating sponsors and animation timing affected the remaining six. Vite improved from 91.27 to 96.87 while export time rose from 4.06 to 7.27 seconds. A separate comparison with the source seen during capture scored 99.70.

[Per-site results and verification](docs/engine-timing/README.en.md) · [All iterations](docs/engine-timing/iterations.csv) · [Raw replays](docs/engine-timing/replays.csv) · [Method in Chinese](docs/engine-timing/method.md)

### Earlier benchmark · 10 local fixtures

This separate test counts passes using pixel differences at two viewport sizes and interaction checks.

**Clonjurer with scoring passed 9 of 10 distinct pages in all three rounds.** The other exporters passed 8 each. Monolith was fastest. The extra pass came from a schedule that fetches JSON after the page opens. Clonjurer's standalone project could switch days offline.

We tested four bundled landing pages and six small JavaScript fixtures on one Mac. Each tool ran in a fresh process. A full pass required less than 1% changed pixels on both initial views and every applicable interaction to work.

| Export | Median per page | Views passed | Steps passed | Full passes |
| --- | ---: | ---: | ---: | ---: |
| [Monolith](https://github.com/Y2Z/monolith/releases/tag/v2.12.0) | 0.075 s | 48/60 | 48/72 | 24/30 |
| [website-scraper](https://github.com/website-scraper/node-website-scraper) | 0.236 s | 48/60 | 48/72 | 24/30 |
| [website-scraper + Puppeteer](https://github.com/website-scraper/website-scraper-puppeteer) | 1.516 s | 54/60 | 48/72 | 24/30 |
| [SingleFile CLI](https://github.com/gildas-lormeau/single-file-cli) | 4.546 s | 54/60 | 48/72 | 24/30 |
| Clonjurer · scoring off | 8.479 s | 42/60 | 48/72 | 12/30 |
| Clonjurer · scoring on | 11.126 s | 57/60 | 60/72 | 27/30 |

The gallery failed on every path. Clonjurer's static fallback matched the wide screenshot but lost the image switcher. The history viewer also missed the schedule's recorded response. These local measurements cover the listed configurations only.

[Per-page results, similar projects and reproduction steps](engine_bench/offline/README.md) · [All 180 measurements](engine_bench/offline/results.csv)

## Quick start

Use Python 3.13 and a virtual environment. The commands below work in a macOS or Linux shell. On Linux, Playwright may also need system packages. Use `python -m playwright install --with-deps chromium` for that installation step.

```bash
git clone https://github.com/p8mpkin-sketch/Clonjurer-Studio.git
cd Clonjurer-Studio
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
python app.py
```

Open [the workspace](http://127.0.0.1:8899/). Keep port `8900` available for previews.

<img src="docs/assets/workspace.jpg" width="100%" alt="The capture workspace with a URL field and four built-in demo sites" />

<sub>The four examples run locally. The current interface is in Simplified Chinese.</sub>

**Try the first capture without a model key**

1. Under **Ridge**, choose **克隆**. The demo goes through browser capture, local asset packaging and scoring.
2. Open **查看结果**. Drag the divider across the two screenshots. Select **差异热图** to find changed regions.
3. Choose **打开预览** to try the page, then download its ZIP. Use **历史库** to reopen saved versions by date.

<details>
<summary><strong>Run with Docker Compose</strong></summary>

From the cloned project, with Docker Engine and Compose installed, run

```bash
docker compose up --build -d
docker compose ps
curl -fsS http://127.0.0.1:8899/healthz
```

The first build downloads dependencies. The two ports bind to the host loopback interface. If initialization requires a code, check `docker compose logs studio` privately. A named volume persists the contents of `/data`. Use `docker compose down` to stop the service and keep that volume.

</details>

## AI Studio

<img src="docs/assets/studio.jpg" width="100%" alt="The AI Studio prompt editor, creation categories and example gallery" />

Open [AI 创作](http://127.0.0.1:8899/#studio) and select an example or enter a brief. **预览计划** shows the proposed formats and providers before generation. For example, try this in the restaurant menu scene.

> 为「松间」设计一张手机可用的中文菜单。把六道菜按凉菜、热菜和甜品分类，显示价格。点击菜名可查看食材和口味，关闭后回到原位置。

The catalog covers **14 output types and 174 scenarios**. These counts describe available workflows. Quality validation is still in progress.

| Output family | Types |
| --- | --- |
| Interactive | Websites, product prototypes, live tools, apps, charts, games and WebGL |
| Visual and editorial | Images, slides, documents and brand design |
| Media and spatial | Audio, video and 3D models |

Text and image generation require configured providers. Professional video and 3D use fal. Original music requires a connected Sound worker. Provider accounts, keys and paid credits are separate. Planning does not submit a generation request. Confirming a task can incur charges.

## Development

```bash
python -m unittest tests.test_engine_e2e tests.test_history
python -m unittest tests.test_studio4 tests.test_studio4_composition tests.test_studio4_providers
```

| Directory | Responsibility |
| --- | --- |
| [core/clone](core/clone) | Capture, localization, scoring and offline behavior |
| [core/uir](core/uir) | Page generation, browser observations and iterative repairs |
| [core/studio4](core/studio4) | Scene catalog, components, media providers and file generation |
| [static/v2](static/v2) and [templates](templates) | Workspace navigation and the Studio interface |
| [tests](tests) and [engine_bench](engine_bench) | Regression tests and benchmarks |

[Workspace guide](docs/STUDIO.md) · [Generation and providers](docs/STUDIO-V4.md) · [Deployment and history](docs/DEPLOYMENT.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

Use sites and assets you own or have permission to archive. Keep previews private, check exported content before sharing, and keep credentials, workspaces, logs and databases out of Git. If you enable external models, relevant inputs may be sent to those providers.

**Status** · V4 is a public development preview. Production acceptance is still open. This repository is maintained separately from [Clonjurer Engine](https://github.com/p8mpkin-sketch/Clonjurer-Engine).
