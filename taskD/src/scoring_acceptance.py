#!/usr/bin/env python3
"""计分验收与手算抽查（D 岗）。

内容：
1. 五类计分边界人工小样本：首条命中、重复占次数、同一测试口令只计一次、
   档位边界、输入提前结束；逐项给出预期值、脚本值与 PASS/FAIL。
2. 手算抽查：场景 2 @1e7、场景 6 @1e8、@1e7 八场景均值（V0/V4 与差值），
   与 taskD/results/scores.csv、means.csv 比对。

输出：taskD/results/scoring_acceptance.md
仅使用 Python 标准库。运行前需已生成 results/scores.csv 与 means.csv。
"""
from __future__ import annotations

import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK_D = HERE.parent
SCORES = TASK_D / "results" / "scores.csv"
MEANS = TASK_D / "results" / "means.csv"
OUT_MD = TASK_D / "results" / "scoring_acceptance.md"

BUDGETS = (1_000_000, 10_000_000, 100_000_000)


def score_sequence(test, guesses, budgets):
    """按首次命中计分：重复/非法行占次数；同一测试口令只命中一次；提前结束记 NA。"""
    test_set = set(test)
    if len(test_set) != len(test) or not test_set:
        raise ValueError("test set must be non-empty and unique")
    denom = len(test_set)
    ordered_budgets = sorted(set(budgets))
    budget_set = set(ordered_budgets)
    hit = set()
    hits = 0
    rows = {}
    total = 0
    for g in guesses:
        total += 1
        if g in test_set and g not in hit:
            hit.add(g)
            hits += 1
        if total in budget_set:
            rows[total] = {
                "budget": total,
                "actual_guesses": total,
                "hits": hits,
                "success_rate": round(hits * 100.0 / denom, 6),
                "status": "OK",
            }
    out = []
    for b in ordered_budgets:
        if b in rows:
            out.append(rows[b])
        else:
            out.append({
                "budget": b,
                "actual_guesses": total,
                "hits": hits,
                "success_rate": "NA",
                "status": "UNDER_BUDGET",
            })
    return out


def main() -> int:
    test4 = ["alpha", "bravo", "charlie", "delta"]
    cases = [
        {
            "name": "首条命中",
            "guesses": ["alpha", "xray", "delta"],
            "budgets": [1, 3],
            "expected": [(1, 1, 1, 25.0, "OK"), (3, 3, 2, 50.0, "OK")],
            "hand": "测试集 4 条；第 1 行 alpha 命中 → 1/4=25%；第 3 行 delta 命中 → 2/4=50%",
        },
        {
            "name": "重复占次数",
            "guesses": ["alpha", "alpha", "bravo"],
            "budgets": [1, 2, 3],
            "expected": [(1, 1, 1, 25.0, "OK"), (2, 2, 1, 25.0, "OK"), (3, 3, 2, 50.0, "OK")],
            "hand": "输入 alpha, alpha, bravo；重复 alpha 占第 2 次猜测但不新增命中 → 累计命中 1,1,2",
        },
        {
            "name": "同一测试口令只计一次",
            "guesses": ["alpha", "alpha", "alpha", "alpha"],
            "budgets": [1, 2, 4],
            "expected": [(1, 1, 1, 25.0, "OK"), (2, 2, 1, 25.0, "OK"), (4, 4, 1, 25.0, "OK")],
            "hand": "alpha 连续 4 次只计 1 次命中，成功率恒为 25%",
        },
        {
            "name": "档位边界",
            "guesses": ["xray", "alpha", "yankee", "bravo", "zulu", "charlie", "whiskey", "delta"],
            "budgets": [1, 2, 3, 4, 6, 8],
            "expected": [
                (1, 1, 0, 0.0, "OK"), (2, 2, 1, 25.0, "OK"), (3, 3, 1, 25.0, "OK"),
                (4, 4, 2, 50.0, "OK"), (6, 6, 3, 75.0, "OK"), (8, 8, 4, 100.0, "OK"),
            ],
            "hand": "命中位置 2,4,6,8；恰在第 B 行计入、第 B+1 行不计 → 0,25,25,50,75,100%",
        },
        {
            "name": "输入提前结束",
            "guesses": ["alpha", "bravo", "xray"],
            "budgets": [1, 3, 5],
            "expected": [
                (1, 1, 1, 25.0, "OK"), (3, 3, 2, 50.0, "OK"),
                (5, 3, 2, "NA", "UNDER_BUDGET"),
            ],
            "hand": "文件仅 3 行；@5 实际读取 3 行，已见命中 2，但未覆盖预算 → 成功率 NA、状态 UNDER_BUDGET",
        },
    ]

    all_pass = True
    md = [
        "# 计分验收与手算抽查记录（D 岗）",
        "",
        "- 脚本：`taskD/src/scoring_acceptance.py`",
        "- 口径：成功率 = 不同命中数 ÷ 测试集总数 × 100%；重复/非法行占次数；同一测试口令最多命中一次；缺档记 NA",
        "- 人工样例分母为 4（不进入正式结果）；正式分母为 100,000",
        "",
        "## 1. 人工小样本验收（五类边界）",
        "",
    ]
    checks = 0
    passed = 0
    for case in cases:
        rows = score_sequence(test4, case["guesses"], case["budgets"])
        md += [f"### {case['name']}", "", f"手算：{case['hand']}", "",
               "| 预算 | 预期 actual/hits/rate/status | 脚本结果 actual/hits/rate/status | 判定 |",
               "|---:|---|---|---|"]
        for exp, act in zip(case["expected"], rows):
            eb, ea, eh, er, es = exp
            got = (act["budget"], act["actual_guesses"], act["hits"], act["success_rate"], act["status"])
            if isinstance(er, float) and isinstance(got[3], float):
                ok = abs(er - got[3]) <= 1e-9
            else:
                ok = er == got[3]
            ok = ok and exp[:3] == got[:3] and es == got[4]
            checks += 1
            passed += int(ok)
            all_pass &= ok
            e_rate = "NA" if er == "NA" else f"{er:.3f}%"
            g_rate = "NA" if got[3] == "NA" else f"{got[3]:.3f}%"
            md.append(f"| {eb} | {ea}/{eh}/{e_rate}/{es} | {got[1]}/{got[2]}/{g_rate}/{got[4]} | {'PASS' if ok else 'FAIL'} |")
        md.append("")

    # 2. 手算抽查：与 results/scores.csv、means.csv 比对
    with SCORES.open(encoding="utf-8-sig", newline="") as fh:
        score_rows = list(csv.DictReader(fh))
    with MEANS.open(encoding="utf-8-sig", newline="") as fh:
        mean_rows = list(csv.DictReader(fh))
    S = {(r["version"], int(r["scenario_id"]), int(r["budget"])): float(r["success_rate"]) for r in score_rows}
    M = {(r["version"], int(r["budget"]), r["group"]): float(r["mean_success_rate"]) for r in mean_rows}
    deltas = {(int(r["budget"]), r["group"]): float(r["delta_vs_v0_pp"]) for r in mean_rows if r["version"] == "V4"}

    hand_checks = [
        ("场景 2（RockYou→000webhost）@1e7 V0", 6019 / 100000 * 100, S[("V0", 2, 10_000_000)]),
        ("场景 2 @1e7 V4", 4982 / 100000 * 100, S[("V4", 2, 10_000_000)]),
        ("场景 2 @1e7 差值 V4−V0（pt）", (4982 - 6019) / 1000, round(S[("V4", 2, 10_000_000)] - S[("V0", 2, 10_000_000)], 3)),
        ("场景 6（000webhost→000webhost）@1e8 V0", 12525 / 100000 * 100, S[("V0", 6, 100_000_000)]),
        ("场景 6 @1e8 V4", 13002 / 100000 * 100, S[("V4", 6, 100_000_000)]),
        ("@1e7 八场景均值 V0（52,573 / 8,000）", 52573 / 8000, M[("V0", 10_000_000, "all8")]),
        ("@1e7 八场景均值 V4（73,366 / 8,000）", 73366 / 8000, M[("V4", 10_000_000, "all8")]),
        ("@1e7 均值差 V4−V0（pt）", 73366 / 8000 - 52573 / 8000, deltas[(10_000_000, "all8")]),
    ]
    md += [
        "## 2. 手算抽查（与 results/scores.csv、means.csv 比对）",
        "",
        "| 项目 | 手算值 | CSV 值 | 判定 |",
        "|---|---:|---:|---|",
    ]
    for name, hand, csv_val in hand_checks:
        # 手算精确值与 CSV（成功率 3 位小数 / 均值 4 位小数）按显示精度比较
        ok = abs(hand - csv_val) <= 0.0001 + 1e-9
        checks += 1
        passed += int(ok)
        all_pass &= ok
        md.append(f"| {name} | {hand:.6f} | {csv_val:.4f} | {'PASS' if ok else 'FAIL'} |")
    md += [
        "",
        "## 3. 总判定",
        "",
        f"- 检查项：**{passed}/{checks} PASS**",
        f"- 总判定：**{'PASS' if all_pass else 'FAIL'}**",
        "",
    ]
    OUT_MD.write_text("\n".join(md), encoding="utf-8")
    print(f"SCORING ACCEPTANCE: {passed}/{checks} PASS={all_pass}; wrote {OUT_MD}")
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
