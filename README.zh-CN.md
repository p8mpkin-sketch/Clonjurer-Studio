<div align="center">

<img src="static_vendor/brand/icon-192.png" width="80" alt="Clonjurer 纸飞机" />

# Clonjurer Studio

**保存你有权使用的网页，逐处对比还原效果，随时离线打开。**

从一个网址开始归档，或用一句描述生成新作品。你可以在浏览器中检查结果，按日期回看历史版本，再下载独立工程。

**简体中文** · [English](README.md) · [快速开始](#快速开始) · [创作指南](docs/STUDIO-V4.md) · [接口地图](docs/UI-CONTRACT.md)

![开发预览](https://img.shields.io/badge/V4-开发预览-127353?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.13-244e43?style=flat-square)
![Chromium](https://img.shields.io/badge/浏览器-Playwright%20%2B%20Chromium-244e43?style=flat-square)
[![GitHub stars](https://img.shields.io/github/stars/p8mpkin-sketch/Clonjurer-Studio?style=flat-square)](https://github.com/p8mpkin-sketch/Clonjurer-Studio/stargazers)

<img src="docs/assets/workspace.jpg" width="100%" alt="网址输入区和四个本地示例" />

<sub>空白工作区实机截图。四个内置网站均由本机提供。</sub>

</div>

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

**不用模型密钥，先试一次网页归档**

1. 点击 **Ridge** 下方的「克隆」，观察采集、打包和评分进度。
2. 打开「查看结果」，拖动分界线对照原页和本地页面。点击「差异热图」定位变化区域。
3. 点击「打开预览」检查交互，再下载 ZIP。在「历史库」可以按日期重新打开已保存的版本。

## 适合做什么

| 起点 | Studio 处理的内容 | 你能检查的结果 |
| --- | --- | --- |
| 获得授权的网址 | 浏览器渲染、资源采集、本地路径改写 | 截图差异、文本覆盖、资源缺失和预览 |
| 每周更新的网站 | 定时采集，按站点和项目保存版本 | 某个时间点的原型、单版下载和批量导出 |
| 截图或创作描述 | 生成初稿，在真实浏览器检查，再根据结果精修 | 不同宽度的排版、操作记录和历次版本 |
| 一组品牌物料 | 让多种作品使用同一个品牌名和色板 | 文件格式、生成路径、模型返回的用量 |

网页存档保留浏览器端能呈现的内容。原网站的服务器代码、数据库、账号体系和支付能力仍由原服务提供。离线交互的可用程度取决于页面实现。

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
