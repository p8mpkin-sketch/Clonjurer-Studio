"""Hold reference screenshots fixed while comparing the three saved delivery previews."""

import argparse
import sys
from statistics import mean
from pathlib import Path
from run import HERE, SITES, save

sys.path.insert(0, str(HERE.parents[1]))
from core.clone.support import compute_visual_similarity  # noqa: E402


def compare(a, b):
    return compute_visual_similarity(
        a / "original_preview.png",
        b / "cloned_preview.png",
        orig_text=(a / "original_text.txt").read_text(errors="replace"),
        clone_text=(b / "cloned_text.txt").read_text(errors="replace"),
    )["score"]


def main(root, dest):
    paths = ["trials/base", "trials/v2", "delivery/tuned"]
    versions = ["原版", "V2 初测", "V2 最终"]
    records = {}
    for n in SITES:
        work = [root / p / str(n) / "ws" / "1" for p in paths]
        records[n] = [[compare(a, b) for b in work] for a in work]
    save(
        dest / "crosscheck.json",
        dict(rows_reference=versions, columns_preview=versions, score_by_id=records),
    )
    summary = [
        [mean(r[i][j] for r in records.values()) for j in range(3)] for i in range(3)
    ]
    lines = [
        "# 固定参考截图的交叉复核",
        "",
        "同一行只使用一批原站截图和文字。把三版已留存的交付页预览都与它对比，统一采用当前的分段评分函数。没有再访问原站、运行应用或调用模型。各轮采集时间不同，跨轮分数会受到原站内容变化影响。此表用于判断结果对参考页面变化有多敏感。",
        "",
        "| 20 站均分所用参考 | 原版交付 | V2 初测交付 | V2 最终交付 |",
        "|---|---:|---:|---:|",
    ]
    for title, row in zip(versions, summary):
        lines.append(f"| {title} | " + " | ".join(f"{s:.3f}" for s in row) + " |")
    lines += [
        "",
        "下表使用同一行的原站参考，对照三版交付页的得分。完整的 180 个分数保存在 [交叉评分数据](crosscheck.json)。",
        "",
        "| 站点 | 原站参考 | 原版交付 | V2 初测交付 | V2 最终交付 |",
        "|---|---|---:|---:|---:|",
    ]
    for n, case in SITES.items():
        for title, row in zip(versions, records[n]):
            lines.append(
                f"| [{case['category']}]({case['url']}) | {title} | "
                + " | ".join(f"{s:.1f}" for s in row)
                + " |"
            )
    (dest / "CROSSCHECK.md").write_text("\n".join(lines) + "\n")
    print(*lines[6:9], sep="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    main(args.root, args.dest)
