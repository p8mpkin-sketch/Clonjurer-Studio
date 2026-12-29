<div align="center">

<img src="static_vendor/brand/icon-192.png" width="80" alt="Clonjurer paper plane" />

# Clonjurer Studio

**Save a page you own, compare it with the original, and open it again offline.**

Capture a URL in Chromium or start with a creative brief. Inspect the result in a browser, keep a dated version, and download the project.

[**简体中文**](README.zh-CN.md) · **English** · [Quick start](#quick-start) · [Studio guide](docs/STUDIO-V4.md) · [API map](docs/UI-CONTRACT.md)

![Preview](https://img.shields.io/badge/V4-developer%20preview-127353?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.13-244e43?style=flat-square)
![Chromium](https://img.shields.io/badge/browser-Playwright%20%2B%20Chromium-244e43?style=flat-square)
[![GitHub stars](https://img.shields.io/github/stars/p8mpkin-sketch/Clonjurer-Studio?style=flat-square)](https://github.com/p8mpkin-sketch/Clonjurer-Studio/stargazers)

<img src="docs/assets/workspace.jpg" width="100%" alt="The capture workspace with a URL field and four built-in demo sites" />

<sub>The four examples run locally. The current interface is in Simplified Chinese.</sub>

</div>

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

## What you can inspect

| Start with | What Studio does | What you can check |
| --- | --- | --- |
| An authorized URL | Renders the page, captures resources and rewrites references for local use | Screenshot comparison, text coverage, missing resources and a browser preview |
| A recurring capture | Stores dated snapshots and groups them by site or project | A particular point in time, a prototype ZIP or a batch export |
| A screenshot or brief | Creates a draft, opens it in a browser and records findings for revision | Layout at different widths, interaction evidence and earlier drafts |
| A set of deliverables | Plans multiple outputs with a shared brand name and palette | File formats, generation routes and task-level usage when available |

A page archive contains the rendered client experience. The source site's server code, accounts, database and payment processing stay on the original service. Dynamic behavior can vary offline.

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
