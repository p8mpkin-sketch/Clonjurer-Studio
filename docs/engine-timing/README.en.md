# Interactive HTTP exports on 20 dynamic sites

[中文报告](README.md) · [Site data](comparison.csv) · [Raw replays](replays.csv) · [All five builds](iterations.csv) · [Integrity records](zip-integrity.csv)

The latest set of exports averaged **98.0983 out of 100** against fixed first-viewport images. The 20 cold export durations totaled **92.226 seconds**, down from 102.247 seconds. All 120 tested action outcomes matched the source. This run covers the opt-in local interactive project. The public snapshot and the history viewer have different behavior.

## Results by site

Each score averages three fresh starts of the same downloaded ZIP. **Earlier** identifies the [previous HTTP benchmark](../engine-http/README.md). **Same visit** compares the download with the source seen when creating that ZIP. Times are cold export seconds. Outcomes count two actions per site across three replays.

| Site | Earlier | Latest | Browsertrix | Same visit | Studio s | Browsertrix s | Studio outcomes | Browsertrix outcomes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Excalidraw](https://excalidraw.com/) | 100.00 | 100.00 | 100.00 | 100.00 | 3.01 | 7.84 | 6/6 | 6/6 |
| [Vue Playground](https://play.vuejs.org/) | 99.20 | 99.20 | 98.50 | 99.20 | 4.64 | 10.97 | 6/6 | 6/6 |
| [Prettier](https://prettier.io/playground/) | 99.80 | 99.80 | 70.60 | 99.80 | 6.77 | 9.58 | 6/6 | 6/6 |
| [Chart.js](https://www.chartjs.org/docs/latest/samples/line/line.html) | 75.40 | 81.30 | 81.27 | 99.90 | 4.19 | 7.16 | 6/6 | 6/6 |
| [Leaflet](https://leafletjs.com/examples/quick-start/example.html) | 100.00 | 100.00 | 100.00 | 100.00 | 2.61 | 7.12 | 6/6 | 3/6 |
| [PhotoSwipe](https://photoswipe.com/) | 100.00 | 100.00 | 100.00 | 100.00 | 2.98 | 7.84 | 6/6 | 6/6 |
| [Bootstrap](https://getbootstrap.com/docs/5.3/components/accordion/) | 96.80 | 96.60 | 98.50 | 100.00 | 2.95 | 8.56 | 6/6 | 6/6 |
| [MUI](https://mui.com/material-ui/react-switch/) | 96.60 | 96.60 | 100.00 | 100.00 | 5.11 | 8.83 | 6/6 | 6/6 |
| [Ant Design](https://ant.design/components/date-picker/) | 99.90 | 99.90 | 99.80 | 99.80 | 8.46 | 9.35 | 6/6 | 6/6 |
| [Docusaurus](https://docusaurus.io/showcase) | 100.00 | 100.00 | 100.00 | 100.00 | 7.69 | 8.53 | 6/6 | 0/6 |
| [Lucide](https://lucide.dev/icons/) | 94.80 | 94.20 | 94.80 | 99.90 | 6.85 | 15.94 | 6/6 | 0/6 |
| [FullCalendar](https://fullcalendar.io/) | 100.00 | 100.00 | 100.00 | 100.00 | 2.98 | 7.05 | 6/6 | 6/6 |
| [React](https://react.dev/learn/thinking-in-react) | 100.00 | 100.00 | 100.00 | 100.00 | 3.42 | 14.26 | 6/6 | 3/6 |
| [Vite](https://vite.dev/) | 91.27 | 96.87 | 91.87 | 96.87 | 7.27 | 6.80 | 6/6 | 3/6 |
| [Mermaid](https://mermaid.live/) | 99.13 | 100.00 | 99.70 | 99.10 | 4.98 | 8.22 | 6/6 | 6/6 |
| [TodoMVC](https://todomvc.com/examples/react/dist/) | 100.00 | 100.00 | 100.00 | 100.00 | 2.15 | 6.85 | 6/6 | 6/6 |
| [Radix UI](https://www.radix-ui.com/primitives/docs/components/tabs) | 100.00 | 100.00 | 100.00 | 100.00 | 3.03 | 11.30 | 6/6 | 6/6 |
| [TanStack Table](https://tanstack.com/table/latest) | 99.90 | 99.90 | 100.00 | 100.00 | 4.31 | 34.12 | 6/6 | 6/6 |
| [MathJax](https://www.mathjax.org/#demo) | 100.00 | 100.00 | 100.00 | 100.00 | 3.82 | 13.79 | 6/6 | 6/6 |
| [reveal.js](https://revealjs.com/) | 95.83 | 97.60 | 83.77 | 99.40 | 5.01 | 8.60 | 6/6 | 6/6 |

## What moved the scores

- **Fast archive.** The build checks the packaged page over loopback HTTP while compressing it. If the fast path fails, Studio tries the full builder. The final set checked 2,317 files across 20 ZIPs. See [cold timings](timings.csv) for slower attempts, including two navigation timeouts in the third set.
- **Animation.** Vite prioritizes the visible Rive artboard while allowing concurrent downloads. Input releases pending models. Parallel replays scored 97.1, 93.5 and 100. [Seven additional serial replays](motion-repeat.csv) scored 100 each. These are separate diagnostics. Vite took 7.27 seconds to export, up from 4.06 seconds.
- **Gallery.** All 274 Docusaurus cards displayed offline. The [64 externally hosted images](external.csv) comprised 59 bitmaps and five SVG placeholders returned by the original service. The filter reduced the list to 14 items and clearing it restored all 274.
- **Content variation.** Chart.js, Bootstrap, MUI, Lucide, Vite and reveal.js averaged below 98. Chart.js scored 81.30 against the fixed reference and 99.90 against the captured visit. Its sample data changes between visits. Sponsor rotation and animation timing also affect the images. All areas remain in the score.

## Test conditions

The two export workers processed 19 public pages and the official Leaflet example with matching local London tiles. Four replay workers opened the root of each extracted Flask project with external requests blocked. Each browser used a 1440 × 900 viewport and waited 2.4 seconds after DOMContentLoaded. CSS animations were disabled for screenshots. JavaScript and canvas playback continued. The resulting round means were 98.110, 97.930 and 98.255. The separate same-visit mean was 99.6983.

Browsertrix records came from the previous benchmark. The runner served archived WARC responses by URL in an isolated browser. The comparison reflects those versions, replay paths and test conditions. Studio led on seven sites, tied on nine and trailed on four for fixed-reference similarity. Export timing includes the tool-specific setup and packaging. The sum of individual durations differs from elapsed batch time. Dependencies were already installed.

## Verify the numbers offline

From the repository root, use Python 3.13 with the standard library.

```sh
python3 engine_bench/dynamic/verify_published.py
```

The [verification script](../../engine_bench/dynamic/verify_published.py) recalculates scores, times and action counts. It checks that the reference and Browsertrix hashes agree across reports and that each Studio replay identifies its recorded ZIP. This checks the published data for consistency. Third-party captures, screenshots and exported projects are kept out of the repository.

Open `docs/engine-timing/index.html` after cloning the repository for an offline sortable report in Chinese. The [method and commands](method.md) describe an independent run using your own authorized captures and tile set. New captures may produce different results. Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0.
