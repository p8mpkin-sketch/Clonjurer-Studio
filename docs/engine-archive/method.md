# New 快速归档的使用与复测

## 如何选择

在 New 的高级选项选择 HTTPS 单页，保持截图评分开启，关闭回源、禁用脚本和 AI 修复选项，勾选「附加本地交互演示」及「优先快速归档」。该模式适用于已获授权、无需登录的公开示例。完整工程仍为默认路径。批量任务可以对每个单页使用相同配置。

```json
{
  "mode": "single",
  "viewport": "laptop",
  "offline_demo": true,
  "archive_first": true,
  "proxy_fallback": false,
  "similarity": true,
  "interaction_sim": false,
  "ai_vision_repair": false
}
```

完成后查看任务详情的 `stats.archive_first` 与 `stats.archive_probe`。后者包括实收响应数、视口、已打包的瓦片级别以及 `first_viewport` 评分口径。仅在指定视口打分。下载 ZIP 后可直接在 New 目录中播放。

```bash
.venv/bin/python tools/play_demo.py /path/to/site.zip
.venv/bin/python tools/play_demo.py --loopback /path/to/site.zip
```

第一条命令使用独立 Chromium，地址栏保留归档中的原网址，页面右下角标记 Offline。请求由本地归档响应，未命中即中止。禁用服务工作线程、下载、表单提交与 WebSocket，另用拒绝连接的回环代理兜底。使用空白上下文，关闭即丢弃。仅打开可信的本地项目。第二条命令通过本机端口播放。也可以解压 ZIP，运行工程内的 run.sh 或 run.bat，按提示在本机打开。部分应用依赖原始域名、资源路径或工作线程，本机 HTTP 版与归档播放器的效果可能不同。在线分享使用无交互快照。登录、付费、外部提交及服务端业务逻辑不在验收范围内。

## 实现边界

- [采集和自检](../../core/clone/archive.py) 复用页面已经请求的公开资源，动态模块与图片分开等待。加载占位符、空白页面、缺少运行模块、归档缺少脚本或首屏过低会触发完整构建。首次导航等待 12 秒，仅在超时时释放上下文再尝试一次，二次上限 18 秒。生成中间文件使用独立暂存目录。公开快照剥离脚本、导航与提交能力，样式资源优先指向本地。
- [公开组件](../../core/clone/public_widgets.py) 只在搜索页面本身同时声明标签和分类词典时，补载同源公开词典。校验键集合、大小、格式及缓存属性。动态赞助栏只保留可核对的静态文字或位图，取消跳转、远程脚本和统计像素。不会额外请求第三方广告资源。
- [隔离回放](../../core/clone/demo.py) 维持单文件 12 MiB、资源总量 36 MiB 和最多 660 项的边界。第三方地址用摘要索引。仅对合法片段恢复锚点，启动前恢复采集视口。普通工程、离线归档和本地 HTTP 回放是不同交付路径。
- [地图图层](../../core/clone/xyz.py) 由管理员把 `CLONER_XYZ_DIR` 指向获授权的 `{z}/{x}/{y}.png` 目录。`CLONER_XYZ_HOST` 默认是 `tile.openstreetmap.org`，可指定自有的 HTTPS 图层主机。以地图视口和已观察到的图片位置确定中心。在本地向上查两级、向下查一级，每层最多 100 张，新增资源预算 14 MiB。逐层核验实际写入的全部坐标后才开放原生缩放。单层素材只能缩放已录到的图片。离开归档覆盖范围仍可能缺图。
- 本轮使用 [Leaflet 快速入门](https://leafletjs.com/examples/quick-start/example.html) 和自行渲染的伦敦底图。底图数据 © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)，ODbL 1.0，由 [Geofabrik](https://download.geofabrik.de/europe/united-kingdom/england/greater-london.html) 提供。遵守 [OSM 公共瓦片使用政策](https://operations.osmfoundation.org/policies/tiles/)，没有从公共瓦片服务器预取邻层。源 PBF 的 SHA-256 为 `bab4417f0422a8dc5c905a4d5e8853d775473dfffb0b29789ac128bfa1d74973`。图层准备时间未计入任一工具的单页时间。实测中直接向 New 采集进程传入本地目录，未修改机器全局配置。

## 测量口径

1. 使用[固定 20 站](../../engine_bench/dynamic/sites.json)和[原有动作脚本](../../engine_bench/dynamic/interaction.py)。19 个页面直接访问公网。地图保留真实 Leaflet 页面和交互，原站与 New 在浏览器路由上绑定本地瓦片，其他工具采集只更换瓦片基址及相对图标地址的同一示例。使用无登录 Chromium，1440 × 900，英文环境，DOMContentLoaded 后 2.4 秒截首屏，再执行两个预定动作。源站的 40 个动作均先通过。
2. [统一评分](../../core/clone/support.py) 使用同一源截图和实际播放截图，保留所有动态区域与离线标记。首屏分越高越好。changed_pct 是任一 RGB 通道的绝对差超过 16 的像素占比。动作响应检查操作是否产生变化。状态一致还要求前后读数与原站一致，部分读数是有长度上限的文本摘要。两项指标都无法覆盖所有脚本行为。地图另查真正加载的图片，目录另查标题数量和顺序。
3. 每个工具最多并行采集两页。计时包括冷进程、加载、导出与收尾，New 包含自检和打包。使用 JS，关闭 AI 修复、交互模拟、联网兜底、另建手机版和队列内追加检查。统一的外部交互验证单独计时。无模型调用。累计时间按任务求和，包含并发重叠，不能当作批次墙钟时间。不同工具的导出格式、进程和容器成本不同，部分测试与其他任务交叠。一个工具只测一次采集时间，不作总体性能推断。
4. [Browsertrix 配置](../../engine_bench/dynamic/compare_archives.py) 使用本地 Docker，单页、深度 0、1 个 worker、autoscroll、行为上限 8 秒、页面加载上限 35 秒、任务上限 75 秒、生成 WACZ。比较时用 warcio 读取该次采集生成的 WARC，在原 URL 上以 [Chromium](../../engine_bench/dynamic/compare_live.py) 回放录到的响应，禁用回源。未测试完整的 ReplayWeb.page。New 用与产品相同的隔离播放器。重复检查重开同一批归档两次，不重抓站点、不重复累计导出时间。测试结果仅代表这些配置。
5. 竞品与工具版本沿用[上一轮的依赖](../engine-p0/method.md#固定版本与依赖)。ArchiveBox 在第一次地图采集时遇到容器重名，修复运行器后单独重跑该站。MaxWeb 的地址检查拒绝当前环境，将对应条目标为 environment。没有放宽它的网络限制。其他导出失败及超时保留在矩阵中。覆盖不齐的工具只计算可测页均值。
6. CSV 中 `new` 表示隔离播放器，`before` 是历史脚本中保留的位置，本报告专指**同一份 New ZIP 的本机 HTTP 回放**。两者共用导出秒数。未运行原版服务，未改动 VPS。报告仅包含数值、URL 和摘要，未纳入站点副本、数据库、浏览器数据或密钥。

## 复跑

沿用上述版本并预先安装项目依赖、Playwright Chromium、warcio、osmium、Pillow 和竞品。使用空输出目录。将 `BENCH_TOOLS` 指向已安装的命令行工具目录，设置 `CHROME` 和 `MONOLITH` 的绝对路径。使用 Docker Desktop 的容器到宿主机回环桥接。仅在具备相应访问和归档许可时运行。

```bash
D=engine_bench/dynamic
B="$PWD/dist/new-archive-fresh"
OUT="$PWD/dist/new-archive-report"
mkdir -p "$B/maps" "$B/archivebox/db" "$OUT"
ln -s "$BENCH_TOOLS" "$B/tools"
touch "$B/archive-mode"
export CLONER_XYZ_DIR="$B/maps/tiles" CLONER_BENCH_ARCHIVE=1
export PYTHONPATH="$B/tools/warcio"
python "$D/london_tiles.py" "$LONDON_PBF" "$CLONER_XYZ_DIR"
python "$D/compare_live.py" "$B" source
docker run --rm --network none -e TELEMETRY=False -v "$B/archivebox/db:/data" archivebox/archivebox:stable init
python "$D/map_fixture.py" "$B"
for tool in browsertrix archivebox
do
  python "$D/compare_archives.py" "$B" "$tool"
  python "$D/compare_live.py" "$B" "$tool"
done
for tool in monolith scraper puppeteer singlefile maxweb httrack embedding
do
  python "$D/capture_live.py" "$B" "$tool" --workers 2
  python "$D/compare_live.py" "$B" "$tool"
done
python "$D/capture_live.py" "$B" new --workers 2
python "$D/compare_live.py" "$B" new --archive-player
for site in "$B"/new/*
do
  dest="$B/before/$(basename "$site")"
  mkdir -p "$dest"
  ln -s "$site/site.zip" "$dest/site.zip"
  ln -s "$site/result.json" "$dest/result.json"
done
python "$D/compare_live.py" "$B" before
python "$D/zoom_trace.py" "$B"
python "$D/catalog_trace.py" "$B"
python "$D/detail_checks.py" "$B"
python "$D/archive_repeats.py" "$B"
python "$D/compare_report.py" "$B" --target "$OUT" --require-complete
python "$D/archive_summary.py" "$B" "$OUT"
```
