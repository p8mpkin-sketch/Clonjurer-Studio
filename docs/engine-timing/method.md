# 如何复核这批结果

在 New 里用公开、无需身份信息、已获授权的 HTTPS 单页。选择笔记本视口，开启脚本、截图评分、附加本地交互演示和优先快速归档。关闭操作模拟、回源、AI 修复和移动版。将新下载的 ZIP 解压，在含有 app.py 的目录中运行启动脚本。有依赖时可以直接执行以下命令。

```sh
CLONER_LOCAL_ONLY=1 python app.py 8080
```

从 [本机 HTTP 根路径](http://127.0.0.1:8080/) 打开。已下载的旧工程需要重新导出才能使用本次改动。依赖安装用时未计入首启和导出耗时。本测试覆盖本机交互版，公网共享保留静态快照。原版服务和线上服务不参与本次测试。

## 数据怎么读

- 固定参考、两组对照原站、Browsertrix 归档和回放使用[上次测试](../engine-http/method.md)的原始记录。发布脚本比对 20 张固定图和 20 个 Browsertrix 归档的 SHA-256。只重新构建 New。19 个示例直接从公开原站采集，Leaflet 使用官方示例和双方一致的本地伦敦底图。[数据来源和授权说明](../engine-http/method.md)。
- 冷构建并发为 2，累计秒数取每站独立进程从启动到完成导出的耗时之和，含引擎内置 HTTP 验证和发生的回退。并行运行的实际墙钟时间会更短。每份下载 ZIP 逐文件核验后再解压启动 3 次，浏览器不能回源。每次操作含两项状态检查，合计 40 项不同操作、120 次验证。页面脚本错误另计。
- 以 1440 × 900 视口，DOMContentLoaded 后等待 2.4 秒，再由 Playwright 以禁用 CSS 动画的方式截图。画布和 JS 动画继续运行。保留全画面，沿用项目相似度函数与权重。固定图分数为 20 站 × 3 次回放的等权均值。随机图表、赞助卡和动画也参与评分。采集时对照用于区分内容变化与回放误差，不替代固定图。
- 重点复核上一轮低于 98 的 6 站。previous_http、previous_s 与 delta_http 分别代表上轮固定图分数、上轮累计口径单站耗时和本轮分差。更早的历史测量仍保留在 old_http 与 prior 字段。source_at_capture 比较两张原站首屏，包含访问时点和等待条件的差异。
- 动画另作独立诊断，记录首个可见画布 drawImage 相对 DOMContentLoaded 的时间，以及 2.4 到 4.9 秒的六帧哈希。该诊断可能与采集时页面不同。另用同一 ZIP 串行独立启动 7 次，记录菜单和搜索栏的实际状态，不改动主成绩。目录检查滚动完整列表，读取本机图片的解码和布局状态。外部资源表只发布哈希与类型，不包含原始页面或图片。
- [全部全量批次](iterations.csv)按实际顺序保留，包括慢速回退和低分结果。以最后一次完整批次为本次交付，不混用不同批次的 ZIP 或单站最高分。

## 复测命令

使用项目虚拟环境和 Playwright Chromium，准备 warcio 及上一轮保存在本机的原始测试目录。H 指向该目录，CLONER_XYZ_DIR 指向已准备的 XYZ 底图目录。仅对可信、由自己生成的工程运行测试。独立建立新参考集时，按[上轮方法](../engine-http/method.md)采集，切勿用它覆盖已经锁定的参考集。

```sh
set -e
D=engine_bench/dynamic
P=$(mktemp -d "$PWD/dist/http-run.XXXXXXXX")
export CLONER_DATA_DIR="$P/qa" CLONER_SECRET_FILE="$P/qa/key" CLONER_AI_ENV_FILE=""
export CLONER_BENCH_ARCHIVE=1
mkdir -p "$P/qa"
for name in source control2 control3 browsertrix comparison maps prior
do
  ln -s "$H/$name" "$P/$name"
done
python "$D/capture_live.py" "$P" new --workers 2
python "$D/http_integrity.py" "$P"
for i in 1 2 3
do
  if [ "$i" != 1 ]; then
    mkdir -p "$P/round$i"
    ln -s "$H/delivery/round$i/browsertrix" "$P/round$i/browsertrix"
  fi
  python "$D/delivered_http.py" "$P" "$P/round$i" --tools new --workers 4
done
python "$D/http_report.py" "$P" "$P/report"
python "$D/zoom_trace.py" "$P" --download
python "$D/http_detail.py" "$P"
python "$D/http_gallery.py" "$P"
python "$D/http_motion.py" "$P"
python "$D/http_motion_repeat.py" "$P"
python "$D/timing_report.py" "$P/completed" "$P"
```
