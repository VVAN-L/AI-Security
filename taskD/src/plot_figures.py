#!/usr/bin/env python3
"""D 岗绘图脚本：仅从 taskD/results/ 下的 CSV 读数据、输出 4 张图并逐点核对图中数值。

输入（只读）：
- taskD/results/scores.csv
- taskD/results/means.csv
输出：
- taskD/results/figures/fig1_scene_curves_V0.png
- taskD/results/figures/fig1_scene_curves_V4.png
- taskD/results/figures/fig2_same_vs_cross.png
- taskD/results/figures/fig3_V0_vs_V4.png

约定：
- 缺档/NA 不画（status != OK 或数值为 NA 的点跳过）；
- 图中标注版本、预算、单位（%）、数据来源；
- 8 个场景固定顺序配色（已用 dataviz 调色板校验），并配不同 marker、图例与 CSV 表格可查。
仅使用 Python 标准库 + matplotlib。
"""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import NullFormatter, NullLocator  # noqa: E402

HERE = Path(__file__).resolve().parent
TASK_D = HERE.parent
RESULTS = TASK_D / "results"
FIG_DIR = RESULTS / "figures"
SCORES_CSV = RESULTS / "scores.csv"
MEANS_CSV = RESULTS / "means.csv"

BUDGETS = (1_000_000, 10_000_000, 100_000_000)
BUDGET_LABELS = {
    1_000_000: "100万\n(@1e6)",
    10_000_000: "1000万\n(@1e7)",
    100_000_000: "1亿\n(@1e8)",
}
VERSION_CONFIG_HASH = {"V0": "dd55a14cbc7ecb07", "V4": "3669a4542477741c"}
VERSION_TITLE = {"V0": "V0（标准 PCFG 基线）", "V4": "V4（完整 PCFG 实现 + 后处理）"}

# dataviz 参考调色板（浅色底，固定顺序、不循环）；已通过 validate_palette.js
CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "*"]
TEXT_SECONDARY = "#666666"
GRID_COLOR = "#e3e3e3"

plt.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "figure.dpi": 150,
    "savefig.dpi": 150,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#9a9a9a",
    "axes.linewidth": 0.8,
    "grid.color": GRID_COLOR,
    "grid.linewidth": 0.7,
    "text.color": "#191919",
    "axes.labelcolor": "#333333",
    "xtick.color": "#555555",
    "ytick.color": "#555555",
})


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def parse_num(s: str):
    s = (s or "").strip()
    if s in ("", "NA"):
        return None
    return float(s)


def parse_int(s: str):
    s = (s or "").strip()
    if s in ("", "NA"):
        return None
    return int(s)


def load_scores():
    rows = read_csv(SCORES_CSV)
    points = {}  # (version, scenario_id, budget) -> value
    skipped = []
    scenario_meta = {}
    for r in rows:
        version = r["version"].strip()
        sid = int(r["scenario_id"])
        budget = int(r["budget"])
        scenario_meta[sid] = (r["train_site"].strip(), r["test_site"].strip())
        val = parse_num(r.get("success_rate", ""))
        status = (r.get("status") or "").strip().upper()
        if status != "OK" or val is None:
            skipped.append({
                "version": version, "series": f"场景{sid}", "budget": budget,
                "reason": f"status={status}, success_rate={r.get('success_rate')}",
            })
            continue
        points[(version, sid, budget)] = val
    return points, scenario_meta, skipped


def load_means():
    rows = read_csv(MEANS_CSV)
    points = {}  # (version, budget, group) -> value
    deltas = {}  # (budget, group) -> delta value (V4-V0)
    skipped = []
    for r in rows:
        version = r["version"].strip()
        budget = int(r["budget"])
        group = r["group"].strip()
        val = parse_num(r.get("mean_success_rate", ""))
        status = (r.get("status") or "").strip().upper()
        if status != "OK" or val is None:
            skipped.append({
                "version": version, "series": group, "budget": budget,
                "reason": f"status={status}, mean_success_rate={r.get('mean_success_rate')}",
            })
        else:
            points[(version, budget, group)] = val
        if version == "V4":
            d = parse_num(r.get("delta_vs_v0_pp", ""))
            if d is not None:
                deltas[(budget, group)] = d
    return points, deltas, skipped


# ---------- 图 1：八场景三档成功率曲线（V0、V4 各一组） ----------

def plot_fig1(points, scenario_meta, records, annotations):
    paths = []
    for version in ("V0", "V4"):
        fig, ax = plt.subplots(figsize=(11.5, 6.2))
        any_line = False
        max_val = 0.0
        for sid in range(1, 9):
            xs, ys = [], []
            for b in BUDGETS:
                v = points.get((version, sid, b))
                if v is None:
                    continue
                xs.append(b)
                ys.append(v)
                records.append({"figure": f"fig1_{version}", "series": f"场景{sid}", "budget": b, "value": v})
            if not xs:
                continue
            any_line = True
            max_val = max(max_val, max(ys))
            train, test = scenario_meta.get(sid, ("?", "?"))
            same = "（同站）" if sid in (1, 6) else ""
            label = f"场景{sid}  {train}→{test}{same}"
            ax.plot(
                xs,
                ys,
                color=CAT[sid - 1],
                marker=MARKERS[sid - 1],
                markersize=7.5,
                linewidth=2.0,
                markeredgecolor="white",
                markeredgewidth=0.8,
                label=label,
                zorder=3,
            )
            # 端点直接标注场景号，便于与图例/表格对应
            ax.annotate(
                f"{sid}",
                xy=(xs[-1], ys[-1]),
                xytext=(7, 0),
                textcoords="offset points",
                va="center",
                fontsize=8.5,
                color="#333333",
            )
        if not any_line:
            plt.close(fig)
            continue
        ax.set_xscale("log")
        ax.set_xticks(list(BUDGETS))
        ax.set_xticklabels([BUDGET_LABELS[b] for b in BUDGETS])
        ax.xaxis.set_minor_locator(NullLocator())
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.set_xlim(0.78e6, 1.35e8)
        ax.set_ylim(0, max_val * 1.18)
        ax.set_xlabel("猜测预算（次，对数刻度）")
        ax.set_ylabel("成功率（%）")
        ax.grid(axis="y", linestyle="-", alpha=0.9,zorder=0)
        ax.set_axisbelow(True)
        fig.suptitle(
            f"图1 八场景三档成功率曲线 — {VERSION_TITLE[version]}", fontsize=13.5, y=0.975
        )
        fig.text(
            0.5, 0.925,
            f"版本: {version}  |  配置 config_hash: {VERSION_CONFIG_HASH[version]}  |  "
            f"预算: 1e6 / 1e7 / 1e8 次（横轴对数刻度）  |  单位: %（成功率）",
            ha="center", fontsize=9.5, color=TEXT_SECONDARY,
        )
        ax.legend(
            loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False, fontsize=8.8,
            title="场景（训练→测试）", title_fontsize=9,
        )
        fig.text(
            0.01, 0.012,
            "数据来源: taskD/results/scores.csv（D 岗汇总；源自 taskB/v0_scores.csv 与 taskC/v4_handoff/scores.csv）"
            "  |  未命中数不画  |  完整数值见 CSV 表格",
            fontsize=8, color=TEXT_SECONDARY,
        )
        fig.subplots_adjust(left=0.07, right=0.74, top=0.88, bottom=0.14)
        path = FIG_DIR / f"fig1_scene_curves_{version}.png"
        fig.savefig(path, facecolor="white", bbox_inches="tight", pad_inches=0.15)
        plt.close(fig)
        paths.append(path)
        annotations.append({
            "figure": path.name,
            "version": version,
            "budget": "1e6 / 1e7 / 1e8 次（对数刻度）",
            "unit": "%",
            "source": "taskD/results/scores.csv",
        })
    return paths


# ---------- 图 2：同站 vs 跨站均值对比 ----------

def plot_fig2(means, records, annotations):
    group_specs = [
        ("same_site", "同站均值（场景 1,6）", CAT[0]),
        ("cross_site", "跨站均值（其余 6 场景）", CAT[1]),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.4), sharey=True)
    max_val = 0.0
    bar_w = 0.36
    for ax, version in zip(axes, ("V0", "V4")):
        plotted_any = False
        for j, (group, label, color) in enumerate(group_specs):
            xs, ys = [], []
            for i, b in enumerate(BUDGETS):
                v = means.get((version, b, group))
                if v is None:
                    continue
                x = i + (j - 0.5) * bar_w
                xs.append(x)
                ys.append(v)
                max_val = max(max_val, v)
                records.append({"figure": "fig2_same_vs_cross", "series": f"{version}/{group}", "budget": b, "value": v})
            if xs:
                plotted_any = True
                bars = ax.bar(
                    xs, ys, width=bar_w - 0.04, color=color, label=label, zorder=3,
                    edgecolor="white", linewidth=1.0,
                )
                for x, y in zip(xs, ys):
                    ax.annotate(
                        f"{y:.4f}",
                        xy=(x, y), xytext=(0, 3), textcoords="offset points",
                        ha="center", va="bottom", fontsize=8.5, color="#333333",
                    )
        if not plotted_any:
            continue
        ax.set_xticks(range(len(BUDGETS)))
        ax.set_xticklabels([BUDGET_LABELS[b] for b in BUDGETS])
        ax.set_xlabel("猜测预算（次）")
        ax.set_title(
            f"{version}（config_hash {VERSION_CONFIG_HASH[version]}）", fontsize=10.5, pad=8
        )
        ax.grid(axis="y", linestyle="-", alpha=0.9, zorder=0)
        ax.set_axisbelow(True)
    axes[0].set_ylabel("成功率均值（%）")
    axes[0].set_ylim(0, max_val * 1.22 if max_val else 1)
    axes[1].legend(loc="upper left", frameon=False, fontsize=8.8)
    fig.suptitle("图2 同站 vs 跨站均值对比（V0、V4）", fontsize=13.5, y=0.975)
    fig.text(
        0.5, 0.925,
        "版本: V0 / V4  |  预算: 1e6 / 1e7 / 1e8 次  |  单位: %（成功率均值）  |  "
        "同站=场景1,6；跨站=场景2,3,4,5,7,8",
        ha="center", fontsize=9.5, color=TEXT_SECONDARY,
    )
    fig.text(
        0.01, 0.012,
        "数据来源: taskD/results/means.csv（D 岗汇总）  |  数值标签为成功率均值（%）  |  完整数值见 CSV 表格",
        fontsize=8, color=TEXT_SECONDARY,
    )
    fig.subplots_adjust(left=0.07, right=0.98, top=0.86, bottom=0.17, wspace=0.12)
    path = FIG_DIR / "fig2_same_vs_cross.png"
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    annotations.append({
        "figure": path.name,
        "version": "V0 / V4",
        "budget": "1e6 / 1e7 / 1e8 次",
        "unit": "%（成功率均值）",
        "source": "taskD/results/means.csv",
    })
    return [path]


# ---------- 图 3：V0 vs V4 版本对比 ----------

def plot_fig3(means, deltas, records, delta_records, annotations):
    panel_specs = [
        ("all8", "八场景均值（场景 1–8）"),
        ("same_site", "同站均值（场景 1,6）"),
        ("cross_site", "跨站均值（其余 6 场景）"),
    ]
    versions = [("V0", CAT[0]), ("V4", CAT[1])]
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 5.3), sharey=True)
    max_val = 0.0
    bar_w = 0.36
    for ax, (group, title) in zip(axes, panel_specs):
        plotted_any = False
        pair_tops = []
        for j, (version, color) in enumerate(versions):
            xs, ys = [], []
            for i, b in enumerate(BUDGETS):
                v = means.get((version, b, group))
                if v is None:
                    continue
                x = i + (j - 0.5) * bar_w
                xs.append(x)
                ys.append(v)
                max_val = max(max_val, v)
                records.append({"figure": "fig3_V0_vs_V4", "series": f"{group}/{version}", "budget": b, "value": v})
            if xs:
                plotted_any = True
                ax.bar(
                    xs, ys, width=bar_w - 0.04, color=color, label=version, zorder=3,
                    edgecolor="white", linewidth=1.0,
                )
                for x, y in zip(xs, ys):
                    ax.annotate(
                        f"{y:.4f}",
                        xy=(x, y), xytext=(0, 3), textcoords="offset points",
                        ha="center", va="bottom", fontsize=8, color="#333333",
                    )
        # 每组预算的 V4-V0 差（来自 means.csv 的 delta_vs_v0_pp）
        for i, b in enumerate(BUDGETS):
            v0 = means.get(("V0", b, group))
            v4 = means.get(("V4", b, group))
            d = deltas.get((b, group))
            if v0 is None or v4 is None or d is None:
                continue
            delta_records.append({"figure": "fig3_V0_vs_V4", "group": group, "budget": b, "delta": d})
            top = max(v0, v4)
            pair_tops.append((i, top))
            ax.annotate(
                f"Δ {d:+.4f}",
                xy=(i, top), xytext=(0, 20), textcoords="offset points",
                ha="center", va="bottom", fontsize=8.2, color="#333333",
            )
        if not plotted_any:
            continue
        ax.set_xticks(range(len(BUDGETS)))
        ax.set_xticklabels([BUDGET_LABELS[b] for b in BUDGETS])
        ax.set_xlabel("猜测预算（次）")
        ax.set_title(title, fontsize=11, pad=8)
        ax.grid(axis="y", linestyle="-", alpha=0.9, zorder=0)
        ax.set_axisbelow(True)
    axes[0].set_ylabel("成功率均值（%）")
    axes[0].set_ylim(0, max_val * 1.30 if max_val else 1)
    axes[0].legend(loc="upper left", frameon=False, fontsize=8.8, title="版本", title_fontsize=9)
    fig.suptitle("图3 V0 vs V4 版本对比（八场景 / 同站 / 跨站均值）", fontsize=13.5, y=0.975)
    fig.text(
        0.5, 0.925,
        "版本: V0 vs V4  |  预算: 1e6 / 1e7 / 1e8 次  |  单位: %（成功率均值）  |  Δ = V4 − V0（百分点）",
        ha="center", fontsize=9.5, color=TEXT_SECONDARY,
    )
    fig.text(
        0.01, 0.012,
        "数据来源: taskD/results/means.csv（D 岗汇总；delta_vs_v0_pp 列）  |  逐场景对比（含场景2负值）见 scores.csv 与图1",
        fontsize=8, color=TEXT_SECONDARY,
    )
    fig.subplots_adjust(left=0.06, right=0.985, top=0.86, bottom=0.17, wspace=0.10)
    path = FIG_DIR / "fig3_V0_vs_V4.png"
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    annotations.append({
        "figure": path.name,
        "version": "V0 vs V4",
        "budget": "1e6 / 1e7 / 1e8 次",
        "unit": "%（成功率均值）；Δ 为百分点",
        "source": "taskD/results/means.csv",
    })
    return [path]


# ---------- 核对并输出图表 ----------

def main() -> int:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    scores_points, scenario_meta, scores_skipped = load_scores()
    means_points, deltas, means_skipped = load_means()

    records: list[dict] = []
    delta_records: list[dict] = []
    annotations: list[dict] = []
    paths: list[Path] = []

    paths += plot_fig1(scores_points, scenario_meta, records, annotations)
    paths += plot_fig2(means_points, records, annotations)
    paths += plot_fig3(means_points, deltas, records, delta_records, annotations)

    # 逐点核对：绘图记录的每个值必须等于重新读取 CSV 的值
    score_csv = read_csv(SCORES_CSV)
    score_lookup = {}
    score_ok_rows = 0
    for r in score_csv:
        if (r.get("status") or "").strip().upper() == "OK" and parse_num(r.get("success_rate", "")) is not None:
            key = (r["version"].strip(), int(r["scenario_id"]), int(r["budget"]))
            score_lookup[key] = parse_num(r["success_rate"])
            score_ok_rows += 1
    means_csv = read_csv(MEANS_CSV)
    means_lookup = {}
    delta_lookup = {}
    means_ok_rows = 0
    for r in means_csv:
        if (r.get("status") or "").strip().upper() == "OK" and parse_num(r.get("mean_success_rate", "")) is not None:
            key = (r["version"].strip(), int(r["budget"]), r["group"].strip())
            means_lookup[key] = parse_num(r["mean_success_rate"])
            means_ok_rows += 1
        if r["version"].strip() == "V4":
            d = parse_num(r.get("delta_vs_v0_pp", ""))
            if d is not None:
                delta_lookup[(int(r["budget"]), r["group"].strip())] = d

    fails: list[str] = []
    # 图 1 记录核对
    fig1_records = [x for x in records if x["figure"].startswith("fig1_")]
    for rec in fig1_records:
        ver = rec["figure"].split("_")[1]
        sid = int(rec["series"].replace("场景", ""))
        key = (ver, sid, int(rec["budget"]))
        if key not in score_lookup or abs(score_lookup[key] - rec["value"]) > 1e-9:
            fails.append(f"fig1 mismatch {key}: plot={rec['value']} csv={score_lookup.get(key)}")
    if len(fig1_records) != score_ok_rows:
        fails.append(f"fig1 plotted {len(fig1_records)} points, CSV OK rows {score_ok_rows}")

    # 图 2 记录核对
    fig2_records = [x for x in records if x["figure"] == "fig2_same_vs_cross"]
    for rec in fig2_records:
        ver, group = rec["series"].split("/")
        key = (ver, int(rec["budget"]), group)
        if key not in means_lookup or abs(means_lookup[key] - rec["value"]) > 1e-9:
            fails.append(f"fig2 mismatch {key}: plot={rec['value']} csv={means_lookup.get(key)}")
    expected_fig2 = sum(
        1 for (v, b, g) in means_lookup if g in ("same_site", "cross_site")
    )
    if len(fig2_records) != expected_fig2:
        fails.append(f"fig2 plotted {len(fig2_records)} points, CSV expected {expected_fig2}")

    # 图 3 记录与差值核对
    fig3_records = [x for x in records if x["figure"] == "fig3_V0_vs_V4"]
    for rec in fig3_records:
        group, ver = rec["series"].split("/")
        key = (ver, int(rec["budget"]), group)
        if key not in means_lookup or abs(means_lookup[key] - rec["value"]) > 1e-9:
            fails.append(f"fig3 mismatch {key}: plot={rec['value']} csv={means_lookup.get(key)}")
    if len(fig3_records) != means_ok_rows:
        fails.append(f"fig3 plotted {len(fig3_records)} points, CSV OK rows {means_ok_rows}")
    for rec in delta_records:
        key = (int(rec["budget"]), rec["group"])
        if key not in delta_lookup or abs(delta_lookup[key] - rec["delta"]) > 1e-9:
            fails.append(f"fig3 delta mismatch {key}: plot={rec['delta']} csv={delta_lookup.get(key)}")
        # 同时核对 delta 与 means.csv 中 V4 - V0 一致；
        # 注意 means.csv 的均值和 delta 各自由精确值四舍五入到 4 位小数，
        # 因此用两个已舍入均值相减时允许 ≤0.0001 的舍入误差（如 2.5991 vs 2.5992）。
        v0 = means_lookup.get(("V0", key[0], key[1]))
        v4 = means_lookup.get(("V4", key[0], key[1]))
        if v0 is not None and v4 is not None and abs((v4 - v0) - rec["delta"]) > 0.0001 + 1e-9:
            fails.append(f"fig3 delta != V4-V0 {key}: {rec['delta']} vs {v4 - v0}")
    if len(delta_records) != len(delta_lookup):
        fails.append(f"fig3 plotted {len(delta_records)} deltas, CSV has {len(delta_lookup)}")

    if fails:
        print("FIGURE DATA CHECK FAILED:")
        for f in fails:
            print("  -", f)
        return 1

    n1 = len(fig1_records)
    n2 = len(fig2_records)
    n3 = len(fig3_records)
    nd = len(delta_records)
    print(f"FIGURE DATA CHECK PASS: fig1={n1}, fig2={n2}, fig3={n3}, delta={nd} -> {n1 + n2 + n3 + nd} points")
    for p in paths:
        print(f"  wrote {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
