<div align="center">

<img src="static_vendor/brand/icon-192.png" width="80" alt="Clonjurer 纸飞机" />

# Clonjurer Studio

**把动态网页带到离线环境。解压工程，打开本机网址，继续操作。**

Clonjurer Studio 用 Chromium 采集获授权的网页，把脚本、样式和资源打包成独立的 Flask 工程。你可以对照原站查看差异，测试菜单和图表，也可以按日期打开改版前的原型。**网站克隆无需 AI 密钥。**

[**20 站下载包实测**](#同页实测)　固定图均分 **98.10 / 100** · 交互状态一致 **120 / 120** · 累计冷构建 **92.23 秒**

**简体中文** · [English](README.md) · [网站克隆](#网站克隆) · [同页实测](#同页实测) · [快速开始](#快速开始) · [AI 创作](#ai-创作)

![开发预览](https://img.shields.io/badge/V4-开发预览-127353?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.13-244e43?style=flat-square)
![Chromium](https://img.shields.io/badge/浏览器-Playwright%20%2B%20Chromium-244e43?style=flat-square)
[![GitHub stars](https://img.shields.io/github/stars/p8mpkin-sketch/Clonjurer-Studio?style=flat-square)](https://github.com/p8mpkin-sketch/Clonjurer-Studio/stargazers)

<img src="docs/assets/comparison.jpg" width="100%" alt="内置 Ridge 原站与克隆页面的滑动对比" />

<sub>Ridge 实机对比。图中的分数只代表这一页、这一次采集。</sub>

</div>

## 网站克隆

假设明天就要改版。今天分别克隆桌面和手机页面，核对首屏图片、字体和移动菜单，把工程交给同事离线演示。下周再按日期打开历史原型，就能查到改版前的布局和文案。

| 你要做什么 | 在 Clonjurer 中怎么做 | 能拿到什么 |
| --- | --- | --- |
| 留住一个动态页面 | 选择单页和设备。浏览器执行脚本、滚动触发懒加载，收集渲染后的页面、样式、字体和媒体 | 本地资源与改写后的引用、原站截图、可预览的页面 |
| 保存一组页面 | 每行粘贴一个网址，工作台自动去重，每批最多 50 个入口。选「多页克隆」可为每个入口设置同站页数上限，含首页最多 20 页 | 按项目归类的任务、逐项进度和可单独重试的失败记录 |
| 查清哪里有差异 | 拖动对比线，看「差异热图」，展开「还原度明细与资源」 | 定位丢图、错位和缺字的线索，另有资源清单和交互抽检结果 |
| 验证页面能否操作 | 对照原站抽检按钮、页签和折叠菜单，再打开预览走一遍关键流程 | 哪些控件有反应、哪些需要复核。抽检通过不代表完整业务可用 |
| 修复局部错位 | 可选「视觉修复」把截图交给已配置的模型，重新渲染并复评候选补丁 | 只保留带来评分提升的修改。模型调用可能产生费用 |
| 交给同事在本机运行 | 下载网站工程 ZIP，解压可信工程后运行 `bash run.sh` 或 Windows 的 `run.bat` | 含本地资源、页面、Flask 入口和依赖清单的工程。首次运行需 Python，可能需联网安装依赖 |
| 追踪网站改版 | 在结果中点「定时克隆」，按日期、项目和站点查找历史版本 | 可按时间打开原型，单独下载或批量导出带索引的版本包 |

### 让下载包保留交互

1. 对已获授权且无需登录的公开 HTTPS 页面，选择「单页克隆」和「网站工程」。进入「高级设置」，关闭联网回源和「保留静态页面，停用原站脚本」。
2. 勾选「对比原站截图并计算还原度」「附加本地交互演示」和「优先快速归档」。引擎在压缩工程时通过本机 HTTP 检查首屏。快速归档未通过时自动尝试完整构建。
3. 在任务结果中确认已附带演示。解压可信 ZIP，在包含 `app.py` 的目录运行 `bash run.sh` 或 Windows 的 `run.bat`。首次安装依赖需要联网。按终端提示打开本机地址，断开外网后试用菜单、筛选或图表。

**验收入口**　交互版仅供本机使用。工作台预览、历史库和远程共享使用快照。旧下载包需要重新生成。[回放方式和限制](docs/STUDIO.md#本机交互演示)

克隆范围限于浏览器能看到的前端内容。原站的后端源码、数据库、账号和支付系统仍在原服务。未触发的图片切换、实时数据和未加载的模块可能无法离线使用。

<details>
<summary><strong>引擎如何处理同一份页面</strong></summary>

1. [浏览器采集](core/clone/capture.py)记录页面渲染结果与加载过的网络资源。动态内容需要留出加载时间。
2. [下载](core/clone/download.py)与[本地化](core/clone/localize.py)利用内容寻址缓存复用相同资源，重写页面、CSS 和脚本中的引用。
3. [视觉评分](core/clone/scoring.py)比较候选页面和原图。[交互检查](core/clone/interaction_check.py)另行比对控件操作前后的状态。工程可能先于抽检完成，结果页会更新。
4. [工程生成](core/flask_generator.py)把页面、资源和可用的响应数据打进 ZIP。[历史库](core/history.py)保存带时间的版本，[原型预览](core/prototype.py)直接读取归档文件。

[工作台指南](docs/STUDIO.md) · [部署和历史库](docs/DEPLOYMENT.md) · [接口地图](docs/UI-CONTRACT.md)

</details>

## 同页实测

### 20 个动态网站，直接测试解压后的工程

| 指标 | 当前下载版 | 上轮下载版 | Browsertrix 存档回放 |
| --- | ---: | ---: | ---: |
| 固定参考图相似度，满分 100 | **98.10** | 97.43 | 95.94 |
| 累计冷构建秒数 | **92.23** | 102.25 | 212.72 |
| 操作产生响应 | **120/120** | 120/120 | 114/120 |
| 操作后状态与原站一致 | **120/120** | 120/120 | 99/120 |

20 个 ZIP 各自解压启动 3 次，从本机 HTTP 根路径进入，浏览器禁止回源。每站检查 2 项操作，共 40 项不同操作、120 次验证。图像评分使用完整首屏，按站点等权。计时取各站耗时之和，两路并发，包含构建时核验。Browsertrix 沿用上轮同组 WARC 归档及计时，使用同一批固定参考图。

- **交付效果**　累计构建耗时下降 9.8%。Docusaurus 的 274 张预览全部能离线显示，其中新增的 64 张包括 59 张位图和 5 张原站 SVG 占位图。Leaflet 使用双方相同的本地底图，连续缩放 7 步全部通过。
- **波动与限制**　三轮均分为 98.11、97.93、98.26。14 站均分达到 98，另外 6 站受随机图表、轮换赞助内容和动画时序影响。Vite 从 91.27 提高到 96.87，构建从 4.06 秒增至 7.27 秒。对照本次采集画面，整组均分为 99.70，单独作为诊断指标。

[逐站对比](docs/engine-timing/README.md) · [全部批次](docs/engine-timing/iterations.csv) · [回放数据](docs/engine-timing/replays.csv) · [复测方法](docs/engine-timing/method.md) · [校验说明](docs/engine-timing/README.en.md)

### 历史基准 · 10 个本地示例

下面采用双视口像素差异和交互通过率，与上表的首屏评分分开统计。

**开启评分后，Clonjurer 的独立工程有 9 个页面连续三轮完整通过，其余四种外部配置各有 8 个。** 多通过的是一个异步加载 JSON 的日程页，断开原站后依然可以切换日期。Monolith 导出速度最快。

同一台 Mac，4 个内置展示页和 6 个小型动态页面，每次冷启动，重复三轮。完整通过要求宽窄两个窗口的首屏差异像素均低于 1%，且指定操作全部成功。

| 导出方式 | 单页中位耗时 | 首屏通过 | 操作通过 | 完整通过 |
| --- | ---: | ---: | ---: | ---: |
| [Monolith](https://github.com/Y2Z/monolith/releases/tag/v2.12.0) | 0.075 s | 48/60 | 48/72 | 24/30 |
| [website-scraper](https://github.com/website-scraper/node-website-scraper) | 0.236 s | 48/60 | 48/72 | 24/30 |
| [website-scraper + Puppeteer](https://github.com/website-scraper/website-scraper-puppeteer) | 1.516 s | 54/60 | 48/72 | 24/30 |
| [SingleFile CLI](https://github.com/gildas-lormeau/single-file-cli) | 4.546 s | 54/60 | 48/72 | 24/30 |
| Clonjurer · 关闭评分 | 8.479 s | 42/60 | 48/72 | 12/30 |
| Clonjurer · 开启评分 | 11.126 s | 57/60 | 60/72 | 27/30 |

图库页的切图操作在所有配置下都失败了。Clonjurer 选择的静态版在宽屏上画面一致，但切不了图。历史预览也没能复现日程切换。这些结果只适用于本组本机样本和配置。

[逐页结果、同类项目与复测方法](engine_bench/offline/README.md) · [180 条原始记录](engine_bench/offline/results.csv)

## 快速开始

推荐 Python 3.13。以下命令适用于 macOS 和 Linux。Linux 若缺少浏览器系统依赖，可在安装 Chromium 时执行 `python -m playwright install --with-deps chromium`。

```bash
git clone https://github.com/p8mpkin-sketch/Clonjurer-Studio.git
cd Clonjurer-Studio
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
python app.py
```

打开[工作台](http://127.0.0.1:8899/)，为独立预览保留 `8900` 端口。也可以使用 [Docker Compose 启动](docs/DEPLOYMENT.md)。

<img src="docs/assets/workspace.jpg" width="100%" alt="网址输入区和四个本地示例" />

<sub>空白工作区实机截图。四个内置网站均由本机提供。</sub>

**第一次克隆，用内置的 Ridge 试试**

1. 点击 **Ridge** 下方的「克隆」，观察采集、打包和评分进度。
2. 打开「查看结果」，拖动分界线对照原页和本地页面。点击「差异热图」定位变化区域。
3. 点击「打开预览」检查交互，再下载 ZIP。在「历史库」可以按日期重新打开已保存的版本。

## AI 创作

<img src="docs/assets/studio.jpg" width="100%" alt="AI 创作输入区、场景筛选和示例作品" />

打开 [AI 创作](http://127.0.0.1:8899/#studio)，选择一个示例，或直接输入描述。可以在「餐厅菜单」场景中试试这条需求。

> 为「松间」设计一张手机可用的中文菜单。把六道菜按凉菜、热菜和甜品分类，显示价格。点击菜名可查看食材和口味，关闭后回到原位置。

点击「预览计划」可以看到拟生成的格式和模型。预览计划不提交生成请求，确认生成后可能产生费用。

| 类别 | 生成类型 |
| --- | --- |
| 交互体验 | 网站、产品原型、实时工具、应用程序、数据可视化、游戏、WebGL |
| 视觉与内容 | 图像、幻灯片、文档、品牌设计 |
| 媒体与空间 | 音频、视频、3D 模型 |

**14 种类型、174 个场景**表示当前可选的创作范围。各场景的质量验收仍在进行。文本和图像需要配置相应模型。专业视频和 3D 使用 fal，原创音乐需要连接 Sound 工作端。仓库不包含服务账号、密钥或付费额度。

## 开发与验证

```bash
python -m unittest tests.test_engine_e2e tests.test_history
python -m unittest tests.test_studio4 tests.test_studio4_composition tests.test_studio4_providers
```

| 目录 | 用途 |
| --- | --- |
| [core/clone](core/clone) | 网页采集、资源本地化、评分和离线行为 |
| [core/uir](core/uir) | 网页生成、浏览器检查和迭代修复 |
| [core/studio4](core/studio4) | 场景路由、组件、专业模型和文件生成 |
| [static/v2](static/v2) 与 [templates](templates) | 工作台导航与创作界面 |
| [tests](tests) 与 [engine_bench](engine_bench) | 回归测试和性能基准 |

[工作台指南](docs/STUDIO.md) · [生成引擎与模型配置](docs/STUDIO-V4.md) · [部署和历史库](docs/DEPLOYMENT.md) · [第三方素材与许可](THIRD_PARTY_NOTICES.md)

请仅处理自己拥有或获准使用的网站和素材。保持预览环境私有，共享前检查导出内容。密钥、数据库、工作目录和日志请保留在本机。启用外部模型后，相关输入可能会发送给服务商。

**当前版本**　V4 公开开发预览版，生产验收尚未完成。本仓库与 [Clonjurer Engine 原版](https://github.com/p8mpkin-sketch/Clonjurer-Engine) 分开维护。
