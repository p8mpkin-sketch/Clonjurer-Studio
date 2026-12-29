# Website cloning benchmark · 网站克隆同页对照

[English overview](../../README.md#benchmarks) · [中文概览](../../README.zh-CN.md#同页实测) · [Raw observations / 原始记录](results.csv) · [Fixtures / 样本](cases.py) · [Reproduce](#reproduce)

**Clonjurer with scoring passed 27 of 30 exports, the highest count in this small test. Monolith was fastest.** The other four exporter configurations each passed 24 of 30. The gap comes from one distinct page, the delayed JSON schedule, tested three times. The pages were built for this project. No result establishes a GitHub-wide ranking.

**本轮比的是本机冷启动单页导出。** 开启评分的 Clonjurer 在 10 个样本中有 9 个连续三轮完整通过，四个外部配置各有 8 个。差距来自一个异步日程页。Monolith 导出中位耗时最短，每分钟合格成品数也最高。只比较本轮配置和样本，不能据此给 GitHub 上所有工具排名。

### What changed the outcome · 影响结果的三个细节

- **Schedule / 异步日程。** Both Clonjurer Flask configurations replayed all 12 changes of day using a recorded JSON response. The same ZIPs in history preview passed 0/12. The Puppeteer and SingleFile exports reproduced the opening image at both widths but passed 0/12 changes. 首屏画面一致时，仍要检查点开后的数据。独立工程的接口回放是本例通过的关键。
- **Gallery / 图库。** No tested export passed the image switches. Scored Clonjurer selected a static version that scored 100 internally at capture width. The independent check found 0% changed pixels at 1440 px, 36.64% at 390 px and 0/12 successful switches. 第二张图片需要点击才会加载。交付静态版前应明确提示交互损失，并单独复查窄屏。
- **Small pages / 小型动态页。** In the two Clonjurer configurations, 30 of 60 jobs triggered the [short-page retry](../../core/clone/capture.py#L2266-L2296). None returned longer markup. Each retry includes a 2.5 s wait, totaling 75 s across both configurations. Five of six scripted fixtures are short enough to hit the guard. 这些样本放大了二次导航的开销。值得先验证页面内容和控件是否稳定，再决定是否重试。75 秒是累计等待时间，实际可节省多少仍需另测。

With scoring enabled, the median Clonjurer export took 11.126 s versus 8.479 s without scoring. The median DOM stage on scripted pages alone took 8.1 s in both settings. Disabling scoring also changed the selected output, with lost chart interactions and additional narrow-layout differences. **开启评分后每分钟完整通过的成品从 3.35 份增至 5.45 份。** 这一指标仅表示导出期间的合格产出率，未计独立验收耗时。

## Reading the results · 如何读表

The captures ran on 2026-12-29. We replayed the 180 exports twice. The two measurement CSVs were byte-for-byte identical. Capture times were recorded once for each export.

Every configuration exports the same ten local pages three times. **30 exports, 60 opening screenshots and 72 expected button responses per configuration.** A successful export only means that the process succeeded and produced an entry file. Browser checks happen separately.

每种配置导出同一组十个本机页面三轮。每轮六个动态页各有两步操作，在宽、窄两个窗口分别测试。72 次检查来自 **12 个不同的动作**，包含两种宽度和三次重复。静态页只验首屏画面。首屏通过不能证明整页或所有交互都能用。

### Speed · 导出耗时

| Path | Exports | Median | Static median | JS median | Total | Passes/min |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Monolith](https://github.com/Y2Z/monolith/releases/tag/v2.12.0) | 30/30 | 0.075 s | 0.074 s | 0.075 s | 2.63 s | 548.03 |
| [website-scraper](https://github.com/website-scraper/node-website-scraper) | 30/30 | 0.236 s | 0.235 s | 0.237 s | 7.26 s | 198.48 |
| [website-scraper + Puppeteer](https://github.com/website-scraper/website-scraper-puppeteer) | 30/30 | 1.516 s | 1.522 s | 1.515 s | 45.55 s | 31.61 |
| [SingleFile CLI](https://github.com/gildas-lormeau/single-file-cli) | 30/30 | 4.546 s | 6.597 s | 4.513 s | 160.07 s | 9.00 |
| Clonjurer · scoring off | 30/30 | 8.479 s | 4.672 s | 8.586 s | 214.87 s | 3.35 |
| Clonjurer · scoring on | 30/30 | 11.126 s | 6.652 s | 11.454 s | 297.49 s | 5.45 |

### Replay quality · 离线回放

| Path | 1440 × 900 | 390 × 844 | Steps passed | Full passes |
| --- | ---: | ---: | ---: | ---: |
| Monolith | 24/30 | 24/30 | 48/72 | 24/30 |
| website-scraper | 24/30 | 24/30 | 48/72 | 24/30 |
| website-scraper + Puppeteer | 27/30 | 27/30 | 48/72 | 24/30 |
| SingleFile CLI | 27/30 | 27/30 | 48/72 | 24/30 |
| Clonjurer · scoring off | 27/30 | 15/30 | 48/72 | 12/30 |
| Clonjurer · scoring on | 30/30 | 27/30 | 60/72 | 27/30 |
| Clonjurer · scoring off (history) | 27/30 | 15/30 | 36/72 | 12/30 |
| Clonjurer · scoring on (history) | 27/30 | 24/30 | 48/72 | 24/30 |

The last two rows open the same Clonjurer ZIPs in the history viewer. They add no new exports.

### Per-page results · 逐页结果

Each cell shows **views passed out of 6 · steps passed out of 12**. A dash means there were no steps. The last two columns use the standalone Flask project.

每格显示三轮共六个首屏中通过的数量，以及十二次操作中通过的数量。横线表示该页面没有设置操作。最后两列均测试独立工程。

| Page | Monolith | Scraper | + Puppeteer | SingleFile | Clonjurer off | Clonjurer on |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| forma | 6/6 · – | 6/6 · – | 6/6 · – | 6/6 · – | 6/6 · – | 6/6 · – |
| matcha | 6/6 · – | 6/6 · – | 6/6 · – | 6/6 · – | 6/6 · – | 6/6 · – |
| pulse | 6/6 · – | 6/6 · – | 6/6 · – | 6/6 · – | 6/6 · – | 6/6 · – |
| ridge | 6/6 · – | 6/6 · – | 6/6 · – | 6/6 · – | 6/6 · – | 6/6 · – |
| cart | 6/6 · 12/12 | 6/6 · 12/12 | 6/6 · 12/12 | 6/6 · 12/12 | 3/6 · 12/12 | 6/6 · 12/12 |
| tabs | 6/6 · 12/12 | 6/6 · 12/12 | 6/6 · 12/12 | 6/6 · 12/12 | 3/6 · 12/12 | 6/6 · 12/12 |
| canvas | 6/6 · 12/12 | 6/6 · 12/12 | 6/6 · 12/12 | 6/6 · 12/12 | 6/6 · 0/12 | 6/6 · 12/12 |
| gallery | 0/6 · 0/12 | 0/6 · 0/12 | 0/6 · 0/12 | 0/6 · 0/12 | 0/6 · 0/12 | 3/6 · 0/12 |
| catalog | 6/6 · 12/12 | 6/6 · 12/12 | 6/6 · 12/12 | 6/6 · 12/12 | 3/6 · 12/12 | 6/6 · 12/12 |
| feed | 0/6 · 0/12 | 0/6 · 0/12 | 6/6 · 0/12 | 6/6 · 0/12 | 3/6 · 12/12 | 6/6 · 12/12 |

<details>
<summary>Per-page median export times in seconds · 逐页导出耗时中位数（秒）</summary>

| Page | Monolith | Scraper | + Puppeteer | SingleFile | Clonjurer off | Clonjurer on |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| forma | 0.074 | 0.236 | 1.530 | 6.590 | 4.677 | 6.658 |
| matcha | 0.074 | 0.242 | 1.527 | 6.601 | 4.619 | 6.646 |
| pulse | 0.127 | 0.234 | 1.510 | 6.648 | 4.617 | 6.567 |
| ridge | 0.072 | 0.232 | 1.524 | 6.592 | 4.797 | 6.896 |
| cart | 0.073 | 0.236 | 1.514 | 4.552 | 8.488 | 11.111 |
| tabs | 0.081 | 0.244 | 1.500 | 4.496 | 8.600 | 11.381 |
| canvas | 0.084 | 0.245 | 1.510 | 4.354 | 10.048 | 12.674 |
| gallery | 0.075 | 0.238 | 1.513 | 4.510 | 8.573 | 14.585 |
| catalog | 0.074 | 0.234 | 1.522 | 4.516 | 8.470 | 11.149 |
| feed | 0.079 | 0.238 | 1.524 | 4.512 | 8.719 | 11.504 |

</details>

## What the tests cover · 样本

| Fixture | Source behavior | Checks after opening the export |
| --- | --- | --- |
| [Forma](../../static/studio/examples/forma.html), [Ridge](../../static/studio/examples/ridge.html), [Pulse](../../static/studio/examples/pulse.html), [Matcha](../../static/studio/examples/matcha.html) | Four bundled landing pages with local images and responsive styling | Compare the two initial viewports only |
| cart | Local basket state | Add one item, then remove it |
| tabs | A script and a linked photograph | Switch from travel notes to a studio visit |
| canvas | Draw a chart in JavaScript | Select April, then May and check the displayed totals |
| gallery | Load a second image only after input | Advance and return, checking each image's load confirmation |
| catalog | Filter and repopulate a list | Show two green teas, then all four teas |
| feed | A delayed request for JSON | Change the schedule to tomorrow and back to today |

The browser first verifies all expected changes on each source page. A step passes only if the control is clickable, the visible status text changes and the expected new text appears. A button that leaves the original status unchanged fails, including on a return step. The canvas check tests its reported value, not the redrawn geometry. The image check uses the page's own load event. All sources and expected states are in [cases.py](cases.py).

### Measure capture time

- Tested on an Apple M3 Max, macOS 26.5.1, arm64, Python 3.13.14, Playwright 1.63.0, Chromium headless shell 153.0.8010.12, Node 26.14.0. The Clonjurer engine is from [2515166](https://github.com/p8mpkin-sketch/Clonjurer-Studio/tree/251516698a0ee470318b35a376d5036131436b14).
- [capture.py](capture.py) starts a fresh process for every export. One job runs at a time. Page and tool order are shuffled using seed 73. Each page and round shares one loopback source across all tools. Each job starts with an empty output directory. The application cache and browser sessions are fresh, while the OS file cache may be warm.
- Elapsed time runs from process launch to exit, including interpreter and browser startup, local database initialization where applicable, rendering, any requested scoring, packaging and shutdown. Setup, dependency installation, starting the source server and independent replay are excluded. The timeout is 90 seconds. Medians use successful outputs. The throughput denominator includes all attempts.
- This is a **cold, single-page** comparison. It does not estimate a running server's warm browser pool, concurrent throughput, external network latency, crawl depth, CPU, peak memory, model usage or the performance of a complex production site. Output formats differ. The CSV records bytes on disk for the delivered HTML, file tree or compressed ZIP. These sizes cannot be compared as equivalent payloads.

### Export settings

| CSV ID | Tested path | Delivery under test |
| --- | --- | --- |
| `monolith` | [Monolith 2.12.0](https://github.com/Y2Z/monolith/releases/tag/v2.12.0), plain `-o`, no browser pre-render | Single HTML |
| `scraper` | [website-scraper 6.1.1](https://github.com/website-scraper/node-website-scraper), non-recursive | HTML and local files |
| `puppeteer` | Same library plus [website-scraper-puppeteer 2.1.1](https://github.com/website-scraper/website-scraper-puppeteer) and Puppeteer 26.3.0, `networkidle0` | Rendered HTML and local files |
| `singlefile` | [SingleFile CLI 2.42.1](https://github.com/gildas-lormeau/single-file-cli), `--block-scripts=false`, other wait settings at defaults | Single HTML with scripts allowed |
| `clonjurer` | [Clonjurer](clone.py) with similarity scoring off | Standalone Flask ZIP |
| `verified` | Same Clonjurer export with similarity scoring on | Standalone Flask ZIP |

Browser captures use the same Chromium build at 1440 × 900. The two non-rendering exporters can still save JavaScript that runs later. The run covers only the options listed above. In particular, other versions or browser modes of Monolith are outside this comparison.

Both Clonjurer variants use a single page, local response recording and a new browser pool. AI, external fallback, separate phone editions, the optional offline demo and the built-in post-export interaction sampler are disabled. The same independent action plan runs for every tool. Enabling scoring can change the selected output. The `verified` label identifies a setting and makes no claim that replay passed.

### Measure replay quality

1. [replay.py](replay.py) opens the source and delivered artifact separately. A fresh browser context at 1440 × 900 and another at 390 × 844 each use a device scale factor of one. Narrow width is a viewport test, without phone user-agent or touch emulation. Only GET and HEAD requests to the current loopback origin are allowed. WebSockets and service workers are blocked.
2. The single-file and directory exports are served over loopback HTTP. For a Clonjurer ZIP, [delivery.py](delivery.py) rebuilds the trusted server template from repository source and requires it to match the delivered server byte for byte. It serves the fixture assets and stored responses with external fallback disabled. It never imports Python from the archive. [History preview](../../core/prototype.py) opens the same ZIP separately. Its results appear only in the `history_*` columns.
3. After page load and font readiness, the browser waits 100 ms for landing pages or 350 ms for scripted pages. Screenshots cover the initial viewport with animations disabled. A pixel differs when **any** RGB channel differs by more than 16 on a 0–255 scale. A view passes below 1% changed pixels. This is an independent test threshold, separate from Studio's internal score.
4. A complete pass requires both views and every applicable step to pass. Passing exports per minute equal 60 times the number of complete passes divided by the total export seconds for that configuration. The time spent checking the output is excluded. A fast tool can score well on this throughput measure while failing some page types. Check the per-page table before choosing one.

`wide_pct` and `narrow_pct` store changed pixels as percentages. Step fields are two-character strings in click order, such as `10` for first success and second failure. Static rows leave them empty. `dom_s` is Clonjurer's DOM stage time, `serialize_s` is a nested phase. Do not add them. `thin_retries` counts page-size-triggered retries and `larger_retries` counts longer serialized results, which need not be visually better. The `static_selected` flag records selection of a static fallback. `interactive_score` and `static_score` are internal diagnostics only. No built-in scores contribute to this benchmark.

## Related projects · 其他相近项目

These are feature comparisons based on each project's documentation. They were **not timed** in this run.

| Project | Closest use case | How to interpret the comparison |
| --- | --- | --- |
| [MaxWeb Cloner](https://github.com/max123-dot/maxweb-cloner) | Web UI, parallel crawling, JavaScript rendering, offline checks and ZIP or single-file delivery | A close peer for the capture workflow. Its offline score has a different definition. |
| [webEmbedding](https://github.com/jongko54/webEmbedding#measured-checkpoints) | Playwright capture, snapshot verification at several widths and MCP integration | Its published checks cover four live pages, three widths and scaled screenshots. Those timings cannot establish a lead over this local test. |
| [HTTrack](https://github.com/xroche/httrack) | Maintaining browsable, recursive site mirrors | A fair comparison would include updates and repeated visits across many URLs. |
| [Browsertrix Crawler](https://github.com/webrecorder/browsertrix-crawler) | High-fidelity browser crawling for archival replay | Archive coverage and replay quality matter alongside crawl speed. |
| [ArchiveBox](https://github.com/ArchiveBox/ArchiveBox) | Managing a long-term, multi-format collection | Storage, indexing and retrieval matter for this use case. |

## Reproduce

Read the recorded results with Python alone, from the repository root.

```bash
python3 engine_bench/offline/report.py
python3 engine_bench/offline/report.py --detail
python3 engine_bench/offline/report.py --history
```

For a fresh run use an isolated checkout with the [project dependencies](../../README.md#quick-start), Playwright 1.63.0, its Chromium headless shell, Node 26 and [Monolith 2.12.0](https://github.com/Y2Z/monolith/releases/tag/v2.12.0). Set `CHROME` to the absolute path of the matching headless shell. Set `MONOLITH` to the absolute path of the binary if it is outside `PATH`. Use a new output directory for each capture. The local test requires permission to start Chromium and bind loopback ports.

```bash
cd engine_bench/offline
npm ci --ignore-scripts --no-audit --no-fund
export CHROME="/absolute/path/to/chrome-headless-shell"
export MONOLITH="/absolute/path/to/monolith"
python capture.py ../../dist/benchmark
python replay.py ../../dist/benchmark --workers 5
python report.py ../../dist/benchmark/results.csv --detail
python report.py ../../dist/benchmark/results.csv --history
```

Keep the run directory private. Publish only the reviewed measurement CSV. Playwright browser binaries, application databases, archives, logs, screenshots of fixtures and Node modules are not required to read the published data.
