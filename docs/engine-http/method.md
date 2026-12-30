# 独立工程 HTTP 验证方法

## 用户打开的版本

在 New 中选择公开、已获授权、无需登录的 HTTPS 单页。使用笔记本视口，开启截图评分、附加本地交互演示和优先快速归档，关闭回源、禁用脚本、操作模拟和 AI 修复。测试覆盖该组合。未启用交互演示的常规工程、移动版、公网分享和登录后页面均不在这组分数内。

下载后解压本次生成的 ZIP，在包含 `app.py` 的目录中运行 `bash run.sh`，Windows 使用 `run.bat`。首次启动需要 Python 和安装依赖的网络环境。已有依赖时也可以用下面的命令只在本机启动。

```sh
CLONER_LOCAL_ONLY=1 python app.py 8080
```

打开 [本机根路径](http://127.0.0.1:8080/)。标签标题带有「离线 Offline」，按 Alt + Shift + O 查看说明，按 Esc 返回。交互依赖已归档的脚本和资源。在线交易、外部表单、登录与实时数据不会随工程复制。共享访问保留快照。浏览器脚本仍应视为来自原站的代码，建议使用隔离的浏览器环境。

## 验收与边界

- [固定样本](../../engine_bench/dynamic/sites.json) 覆盖绘图、在线编辑、数据图表、地图、文档、组件、搜索、日历和幻灯片等。所有结果均采用 1440 × 900、Chromium、en-US。每站按[同一操作清单](../../engine_bench/dynamic/interaction.py)完成两个动作。先核对原站操作是否有效，再记录响应和前后状态摘要。不同状态摘要即使有响应也不算一致。
- 各站从新进程、独立工作区与独立缓存开始。导出计时包含本地工程构建和内部 HTTP 验证。两路并发，各站时长相加，和一批任务的墙钟耗时不同。Browsertrix 的计时包含 Docker 启动、页面采集、自动滚动和 WACZ 封装。只比较本次配置的端到端成本，不外推到其他设备、并发度或全站爬取。
- 新包校验 ZIP 中的 `app.py` 与构建目录一致，在独立临时目录解压，用已安装依赖的项目 Python 执行 `python -I app.py <临时端口>`，开启本机绑定。健康检查通过后由全新浏览器上下文访问 `/`，不预设片段、Cookie 或本地存储。关闭服务工作线程、WebSocket、下载，阻止访问临时端口之外的资源，限定 GET 和 HEAD。无 Clonjurer 播放器，无浏览器内响应替换。启动时间统计从解压前到健康检查成功，不含依赖安装或浏览器绘制。
- 旧 HTTP 原始成绩取自[上一轮 before 行](../engine-archive/measurements.csv)。旧 ZIP 另外按本轮独立参考重放一次，旧包缺少仅本机绑定开关，所以用 Waitress 在回环地址启动相同 Flask 应用。保留旧包原始导出时间。旧版与本轮参考时间、入口处理方式均有差异，两个数分列。
- Browsertrix 的 20 份归档在本轮新采。通过 warcio 读取 WARC 的响应，用隔离浏览器按 URL 回放。未命中禁止联网。结果反映这条 WARC 回放链路，不能代表 ReplayWeb.page 等其他播放器。Browsertrix 归档用于所有候选引擎，避免更换基准。
- 地图采用 [Leaflet 官方示例](https://leafletjs.com/examples/quick-start/example.html) 和同一套已在本机渲染的伦敦 XYZ 底图。Browsertrix 的入口由本地提供，保留原示例逻辑，仅调整图块基址与 favicon 地址。其他 19 站直接访问公开页面。底图数据 © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)，ODbL 1.0，来自 [Geofabrik Greater London](https://download.geofabrik.de/europe/united-kingdom/england/greater-london.html)。不对公共图块服务进行批量抓取。
- 首屏固定在入口 DOMContentLoaded 后等待 2.4 秒，截图时禁用 CSS 动画。使用项目原有[视觉相似度函数](../../core/clone/support.py)对比整张图，保留广告、赞助位、随机图表、动画和浮层，不裁切、不遮挡、不挑选最高分。分数是 0 到 100 的相似度分。每份成品独立启动三次，各站等权。
- `new_http` 和 `browsertrix` 使用相同的首轮独立原站截图。`new_paired` 对照采集该 ZIP 时浏览器实际看到的原站首屏，反映同一次访问的还原度。另列 `source_at_capture`，直接对比首次独立参考和制作 ZIP 当次访问的原站。两张都是原站首屏，拍摄时点和等待条件不同，反映访问和采集时机造成的综合差异。该值不参与主分数。另两轮原站访问用于量化自然波动，`control_2` 和 `control_3` 为原站与自身初次访问的对比分。三轮使用各自独立参考页的结果保存在 `new_other_sources` 与 `browsertrix_other_sources`，不用于替换主成绩。
- 测试记录只包含指标、状态和校验和。原始归档与截图保留在本机测试目录，不在报告中分发第三方页面。运行环境需具备对相应示例的访问和归档权限。只在可信、自己生成的测试目录运行解压启动脚本。

## 复测命令

使用项目虚拟环境、Playwright Chromium、warcio、Docker Desktop 和预先准备好的 XYZ 图层。创建新目录，将 prior 指向持有上一轮构建目录及 ZIP 的本机目录，避免覆盖已有记录。Browsertrix 沿用固定基准的命令行参数，详情见 [采集脚本](../../engine_bench/dynamic/compare_archives.py)。

```sh
set -e
D=engine_bench/dynamic
B=$(mktemp -d "$PWD/dist/replay.XXXXXXXX")
export CLONER_DATA_DIR="$B/qa" CLONER_SECRET_FILE="$B/qa/key" CLONER_AI_ENV_FILE=""
export CLONER_BENCH_ARCHIVE=1 CLONER_XYZ_DIR="$TILE_DIRECTORY"
mkdir -p "$B/qa" "$B/maps"
ln -s "$TILE_DIRECTORY" "$B/maps/tiles"
ln -s "$PREVIOUS_NEW_DIRECTORY" "$B/prior"
python "$D/compare_live.py" "$B" source
python "$D/browsertrix_map.py" "$B"
python "$D/compare_archives.py" "$B" browsertrix --ids 1 2 3 4 7 8 9 10 11 12 14 16 17 19 20 21 25 29 30
python "$D/compare_live.py" "$B" browsertrix
python "$D/delivered_http.py" "$B" "$B/comparison" --tools prior
python "$D/capture_live.py" "$B" new --workers 2
python "$D/http_integrity.py" "$B"
python "$D/delivered_http.py" "$B" "$B/round1" --tools new --workers 4
for i in 2 3
do
  python "$D/compare_live.py" "$B/control$i" source
  python "$D/delivered_http.py" "$B" "$B/round$i" --tools new browsertrix --workers 4
done
python "$D/zoom_trace.py" "$B" --download
python "$D/http_detail.py" "$B"
python "$D/http_gallery.py" "$B"
python "$D/http_motion.py" "$B"
python "$D/http_report.py" "$B" "$B/report"
cp "$B/zip-integrity.csv" "$B/gallery.csv" "$B/motion.csv" "$B/report/"
python "$D/http_publish.py" "$B/report"
```
