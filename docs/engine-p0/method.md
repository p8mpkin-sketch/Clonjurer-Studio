# 测量方法与复跑

## 三组检查分别回答什么问题

1. **受控回归**用 4 个本地展示页和 6 个可操作样例，随机交错、串行冷启动，各导出 3 次。用相同的 ZIP 分别运行导出项目和历史读取器，断网检查 1440 × 900 和 390 × 844。每个像素任意 RGB 通道差值大于 16 即视为变化。两个视口变化均小于 1%，且每个动作都得到可见的预期文字，才算这一份完整通过。两种读法不重复计导出时间。
2. **真实网页**使用 [固定清单](../../engine_bench/dynamic/sites.json)，每站两个预先指定的动作。源页面执行两遍，第一次留作统一基准，第二次估计原站波动。独立 Chromium 上下文使用 en-US、1440 × 900，在 DOMContentLoaded 后等待 2.4 秒，禁用截图动画。回放时禁用外联、WebSocket、Service Worker 和浏览器个人资料。只比较公开单页的首屏和 40 项动作，不推断全站、多页、登录后、后端、移动端或全部交互的完成度。
3. **内容复核**对地图和图标库另外操作一次。地图要求缩放变换发生，且变换前后视野内均存在成功解码的地图瓦片。图标库要求输入 camera 后可见 SVG 数量减少且大于零，清空后恢复。结果单列，不能用补测替换主表。

## 数据定义

- 首屏分来自同一份 [视觉算法](../../core/clone/support.py) 的 compute_visual_similarity，输入只包含两张首屏图。它与百分比像素差、引擎内部的全页分属于不同指标。changed_pct 列给出首屏变化像素百分比。
- [动作脚本](../../engine_bench/dynamic/interaction.py)读取按钮属性、弹层数量、过滤列表、图表、文本或地图变换等信号。actions 中每个加号表示相应信号在动作前后发生改变。match 中的加号还要求两次状态值分别和原站相同，数值或布尔值直接比较，长文本比较 SHA-256 前 10 位。视觉相似、动作可响应、状态完全匹配各自独立。状态变化不保证业务逻辑正确。
- 单页时间包括进程启动、采集、写出和结束。New 与改前均含评分、历史归档和打包。回放另计，不计安装或首次下载镜像。每个工具最多同时处理两页。不同工具、浏览器回归与容器运行存在时间重叠，公网响应、CPU 负载和站点内容会变化。真实站点主表每种配置仅一轮，时间是观测值。累计值为成功任务耗时之和，不是跑完整批的墙钟时间。失败用时保留在 CSV。
- 各工具交付形态不同。纯 HTML、静态镜像、WARC 归档和带评分的 Flask 项目在产物成本上不可等同。Browsertrix 用录制的 WARC HTTP 响应在原始 URL 上离线重放，未用完整的 ReplayWeb.page。ArchiveBox 只测 SingleFile 提取器。HTTrack 限制单页和 60 MB。MaxWeb 在当前环境因地址检查停止，没有绕过保护。超时和缺少入口均独立计数。主表不将未测动作当成失败或成功。
- 引擎使用 JS 单页、桌面视口、相似度评分、匿名离线演示、Mock 开启。关闭 AI 视觉修复、线上兜底、交互模拟和队列内二次检查。导出项目通过本机只读 ZIP 服务器加载，原站和副本的检查脚本相同。未调用计费模型。常规静态预览和共享服务不一定会启用本地交互版。
- [阶段数据](phases.csv)中导航、滚动、窄屏处理属于 DOM 采集的子阶段，有重叠，不能再与总耗时相加。包大小包含独立项目、素材和本地回放内容。离线地图放大沿用已捕获图层，新增的高分辨率细节与视野之外的地理区域不可用。

## 固定版本与依赖

本地 Apple M3 Max，macOS 26.5.1，Python 3.13.14，Playwright 1.63.0，Chromium headless shell 153.0.8010.12，Node 26。改前引擎取自本地保留的 [cc3c302](https://github.com/p8mpkin-sketch/Clonjurer-Studio/tree/cc3c302)，运行前比对引擎源文件。受控改前数据取自该版本已保存的 30 行 verified 记录。

- Monolith 2.12，website-scraper 6.1.1，website-scraper-puppeteer 2.1.1，Puppeteer 26.3.0，SingleFile CLI 2.42.1。Node 依赖见 [锁文件](../../engine_bench/offline/package-lock.json)。
- [HTTrack](https://github.com/xroche/httrack) 3.52.0，[webEmbedding](https://github.com/jongko54/webEmbedding/tree/685ec50) 0.4.1，[MaxWeb](https://github.com/max123-dot/maxweb-cloner/tree/9bfc1af)。命令、路径、依赖位置和超时见 [采集器](../../engine_bench/dynamic/capture_live.py)。复跑需在输出目录的 tools 下准备这些 CLI 及各自的依赖，HTTrack 使用 macOS 目录布局。
- [Browsertrix](https://github.com/webrecorder/browsertrix-crawler) 与 [ArchiveBox](https://github.com/ArchiveBox/ArchiveBox) 使用本地 Docker。测试使用 latest 和 stable 标签，标签会变化。WARC 读取用 warcio 1.8.2。

## 复跑

在 New 根目录使用安装了项目依赖的 Python 环境。以下命令只在新的私有输出目录运行。先准备 Chromium、Monolith 和以上工具，把 CHROME、MONOLITH 和 BASELINE 分别指向浏览器可执行文件、Monolith 和只读改前代码目录。基准会跳过已完成的站点，重新采集需使用空目录。保留原始目录用于复核，避免公开分发站点副本、工作数据库和日志。

```bash
D=engine_bench/dynamic
O=engine_bench/offline
B="$PWD/dist/benchmark-fresh"
mkdir -p "$B"
npm ci --prefix "$O" --ignore-scripts
python "$O/capture.py" "$B/fixtures" --tools verified
python "$O/replay.py" "$B/fixtures"
python "$O/report.py" "$B/fixtures/results.csv" --tools verified
python "$O/report.py" "$B/fixtures/results.csv" --tools verified --history
python "$D/compare_live.py" "$B" source
python "$D/compare_live.py" "$B/repeat" source
python "$D/capture_live.py" "$B" before --root "$BASELINE"
python "$D/compare_live.py" "$B" before --root "$BASELINE"
for tool in new monolith scraper puppeteer singlefile maxweb httrack embedding
do
  python "$D/capture_live.py" "$B" "$tool" --workers 2
  python "$D/compare_live.py" "$B" "$tool" --workers 4
done
mkdir -p "$B/archivebox/db"
docker run --rm --network none -e TELEMETRY=False -v "$B/archivebox/db:/data" archivebox/archivebox:stable init
for tool in browsertrix archivebox
do
  python "$D/compare_archives.py" "$B" "$tool"
  python "$D/compare_live.py" "$B" "$tool" --workers 4
done
python "$D/detail_checks.py" "$B"
python "$D/compare_report.py" "$B" --require-complete
```

关闭自适应采集可在直接运行 New 服务时设置 `CLONER_ADAPTIVE_CAPTURE=0`。该开关仅回退新增等待策略。基准采集器使用隔离的环境，完整改前对照应使用独立的 BASELINE 源码。

附加验证也保留独立目录。配对复测按 10、11、8、29、30、21、20、4、5 的顺序，每次用两个命令同时采集同一个编号，输出目录设为 `$B/paired`，工具分别设为 before 与 new，均带 `--workers 1 --ids 编号`。随后回放两个目录。图标库专项复测在 `$B/facets` 下采集和回放 new 的编号 12。使用 `compare_report.py "$B" --followups-only` 单独统计。执行 `editor_state.py "$B"` 会另存编辑区截图和分数。执行 `compare_view.py 报告目录` 可用 CSV 重建可筛选的 HTML。

完整回归命令如下，运行时将 CLONER_DATA_DIR 指向独立的临时目录。

```bash
python -m unittest -v tests.test_clone_p0 tests.test_history tests.test_capture_guards tests.test_local_demo tests.test_portable tests.test_studio tests.test_static_ready tests.test_clone_scroll_feed tests.test_viewport_scope tests.test_variant_canvas_svg tests.test_variant_id_align tests.test_variant_root_vars tests.test_score_generality tests.test_score_padding tests.test_engine_e2e
```
