#!/usr/bin/env python3
"""D 岗汇总与校验脚本。

读取：
- taskB/results/v0_scores.csv            （V0，24 行）
- taskC/results/v4_handoff/scores.csv    （V0+V4，48 行）
- taskC/results/v4_eval_v0v4/V4_*_scan.json（补 V4 候选文件哈希）
- taskD/config/scene_map.csv             （场景编号 ↔ 训练/测试来源、分母）

校验：场景编号与来源对应、每档命中单调、无重复行/缺档/预算越界、
两表 V0 是否一致、config_hash 与版本一致、success_rate = hits/分母×100。
缺档场景行按协议填 hits/success_rate=NA、status=MISSING，对应均值记 NA。

输出：
- taskD/results/scores.csv   规范表头（方案 §9 + 协议 §10.1）
- taskD/results/means.csv    八场景/同站/跨站均值与 V4-V0 百分点差

仅写 taskD/；仅读取其他成员目录。仅使用 Python 标准库。
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK_D = HERE.parent
ROOT = TASK_D.parent

B_SCORES = ROOT / "taskB" / "results" / "v0_scores.csv"
C_HANDOFF = ROOT / "taskC" / "results" / "v4_handoff" / "scores.csv"
C_EVAL_DIR = ROOT / "taskC" / "results" / "v4_eval_v0v4"
SCENE_MAP = TASK_D / "config" / "scene_map.csv"
OUT_SCORES = TASK_D / "results" / "scores.csv"
OUT_MEANS = TASK_D / "results" / "means.csv"

BUDGETS = (1_000_000, 10_000_000, 100_000_000)
VERSION_ORDER = ("V0", "V4")
VERSION_CONFIG = {"V0": "dd55a14cbc7ecb07", "V4": "3669a4542477741c"}
SITE_CANON = {
    "rockyou": "RockYou",
    "000webhost": "000webhost",
    "taobao": "Taobao",
    "libero": "Libero",
}
STATUS_CANON = {
    "ok": "OK",
    "covered": "OK",
    "under_budget": "UNDER_BUDGET",
    "failed": "FAILED",
    "missing": "MISSING",
}
STATUS_ORDER = {v: i for i, v in enumerate(["OK", "UNDER_BUDGET", "FAILED", "MISSING"])}
SCORES_HEADER = [
    "version",
    "config_hash",
    "train_site",
    "test_site",
    "scenario_id",
    "budget",
    "actual_guesses",
    "hits",
    "success_rate",
    "alpha",
    "guess_file_hash",
    "status",
]
MEANS_HEADER = [
    "version",
    "budget",
    "group",
    "scenarios",
    "n_scenarios",
    "mean_success_rate",
    "status",
    "delta_vs_v0_pp",
]


def canon_site(s: str) -> str:
    key = (s or "").strip().lower()
    if key not in SITE_CANON:
        raise ValueError(f"unknown site name: {s!r}")
    return SITE_CANON[key]


def norm_status(s: str) -> str:
    key = (s or "").strip().lower()
    if key not in STATUS_CANON:
        raise ValueError(f"unknown status: {s!r}")
    return STATUS_CANON[key]


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def load_scene_map() -> dict[int, dict]:
    rows = read_csv(SCENE_MAP)
    out: dict[int, dict] = {}
    for r in rows:
        sid = int(r["scenario_id"])
        out[sid] = {
            "scenario_id": sid,
            "train_site": canon_site(r["train_site"]),
            "test_site": canon_site(r["test_site"]),
            "same_site": r["same_site"].strip().lower() == "true",
            "test_rows": int(r["test_rows"]),
            "denominator": int(r["success_rate_denominator"]),
        }
    if sorted(out) != list(range(1, 9)):
        raise ValueError(f"scene_map must define scenarios 1-8, got {sorted(out)}")
    return out


def load_v4_hashes(errors: list[str]) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for site, fname in (
        ("RockYou", "V4_rockyou_scan.json"),
        ("000webhost", "V4_000webhost_scan.json"),
    ):
        p = C_EVAL_DIR / fname
        if not p.exists():
            errors.append(f"missing V4 scan metadata: {p}")
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        sha = data.get("sha256")
        if not sha:
            errors.append(f"sha256 missing in {p}")
            continue
        hashes[site] = sha
    return hashes


def normalize_rows(
    raw_rows: list[dict],
    source_name: str,
    scene_map: dict[int, dict],
    v4_hashes: dict[str, str],
    errors: list[str],
) -> dict[tuple, dict]:
    """按 (version, scenario_id, budget) 归一化；检测重复与非法值。"""
    out: dict[tuple, dict] = {}
    for idx, r in enumerate(raw_rows, 2):
        try:
            version = r["version"].strip().upper()
            sid = int(r["scenario_id"])
            budget = int(r["budget"])
            train_site = canon_site(r["train_site"])
            test_site = canon_site(r["test_site"])
            status = norm_status(r.get("status", ""))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"[{source_name}] row {idx}: parse error: {exc}")
            continue

        if version not in VERSION_CONFIG:
            errors.append(f"[{source_name}] row {idx}: unexpected version {version!r}")
            continue
        if budget not in BUDGETS:
            errors.append(f"[{source_name}] row {idx}: budget out of range: {budget}")
            continue
        sm = scene_map.get(sid)
        if sm is None:
            errors.append(f"[{source_name}] row {idx}: unknown scenario_id {sid}")
            continue
        if (train_site, test_site) != (sm["train_site"], sm["test_site"]):
            errors.append(
                f"[{source_name}] row {idx}: scenario {sid} maps to "
                f"{sm['train_site']}->{sm['test_site']}, got {train_site}->{test_site}"
            )

        key = (version, sid, budget)
        if key in out:
            errors.append(f"[{source_name}] row {idx}: duplicate row for {key}")
            continue

        config_hash = (r.get("config_hash") or "").strip()
        if config_hash != VERSION_CONFIG[version]:
            errors.append(
                f"[{source_name}] row {idx}: config_hash {config_hash!r} != expected "
                f"{VERSION_CONFIG[version]!r} for {version}"
            )

        actual_raw = (r.get("actual_guesses") or "").strip()
        hits_raw = (r.get("hits") or "").strip()
        actual = int(actual_raw) if actual_raw not in ("", "NA") else None
        hits = int(hits_raw) if hits_raw not in ("", "NA") else None

        if status in ("UNDER_BUDGET", "FAILED", "MISSING"):
            # 缺档/失败：不进入均值，成功率记 NA
            success_rate = "NA"
        else:
            if actual is None or hits is None:
                errors.append(f"[{source_name}] row {idx}: missing actual_guesses/hits")
                success_rate = "NA"
            else:
                if actual > budget:
                    errors.append(
                        f"[{source_name}] row {idx}: actual_guesses {actual} > budget {budget}"
                    )
                if actual != budget:
                    errors.append(
                        f"[{source_name}] row {idx}: OK row but actual_guesses {actual} != budget {budget}"
                    )
                if hits < 0 or hits > sm["denominator"]:
                    errors.append(
                        f"[{source_name}] row {idx}: hits {hits} outside [0, {sm['denominator']}]"
                    )
                # 以 hits 重算（精确 3 位小数）
                calc = (Decimal(hits) * Decimal(100) / Decimal(sm["denominator"])).quantize(
                    Decimal("0.001"), rounding=ROUND_HALF_UP
                )
                src_rate = (r.get("success_rate") or "").strip()
                try:
                    if src_rate not in ("", "NA"):
                        if abs(float(src_rate) - float(calc)) > 1e-9:
                            errors.append(
                                f"[{source_name}] row {idx}: success_rate {src_rate} != "
                                f"hits/denominator*100 = {calc}"
                            )
                except ValueError:
                    errors.append(f"[{source_name}] row {idx}: bad success_rate {src_rate!r}")
                success_rate = str(calc)

        alpha = (r.get("alpha") or "").strip() or "NA"
        guess_hash = (r.get("guess_file_hash") or "").strip()
        if version == "V4" and not guess_hash:
            guess_hash = v4_hashes.get(train_site, "NA")

        out[key] = {
            "version": version,
            "config_hash": config_hash,
            "train_site": train_site,
            "test_site": test_site,
            "scenario_id": sid,
            "budget": budget,
            "actual_guesses": "NA" if actual is None else actual,
            "hits": "NA" if hits is None else hits,
            "success_rate": success_rate,
            "alpha": alpha,
            "guess_file_hash": guess_hash or "NA",
            "status": status,
        }
    return out


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []
    checks: list[tuple[str, bool, str]] = []

    scene_map = load_scene_map()
    v4_hashes = load_v4_hashes(errors)

    b_rows = read_csv(B_SCORES)
    c_rows = read_csv(C_HANDOFF)

    b_map = normalize_rows(b_rows, "taskB/v0_scores.csv", scene_map, v4_hashes, errors)
    c_map = normalize_rows(c_rows, "taskC/v4_handoff/scores.csv", scene_map, v4_hashes, errors)

    # 1) V0 两表一致性
    c_v0 = {k: v for k, v in c_map.items() if k[0] == "V0"}
    b_keys, c_keys = set(b_map), set(c_v0)
    v0_mismatch: list[str] = []
    if b_keys != c_keys:
        only_b = sorted(b_keys - c_keys)
        only_c = sorted(c_keys - b_keys)
        v0_mismatch.append(f"key sets differ: only_taskB={only_b}, only_taskC_V0={only_c}")
    for k in sorted(b_keys & c_keys):
        for field in ("config_hash", "actual_guesses", "hits", "success_rate", "status"):
            if str(b_map[k][field]) != str(c_v0[k][field]):
                v0_mismatch.append(f"{k} {field}: B={b_map[k][field]!r} C={c_v0[k][field]!r}")
    checks.append((
        "V0 两表一致性（taskB vs taskC 交接表 V0 行）",
        len(b_map) == 24 and not v0_mismatch,
        f"B {len(b_map)} 行，C(V0) {len(c_v0)} 行，键集合一致={b_keys == c_keys}，字段不一致 {len(v0_mismatch)} 项",
    ))
    errors.extend(f"[V0 consistency] {m}" for m in v0_mismatch)

    # 2) 重复行（已 source 内检测）+ 行数统计
    checks.append((
        "源表无重复行",
        not any("duplicate row" in e for e in errors),
        f"B {len(b_rows)} 行 → {len(b_map)} 键；C {len(c_rows)} 行 → {len(c_map)} 键",
    ))

    # 3) 合并行集：V0 取 taskB 表（已与 C 核对），V4 取 C 表
    merged: dict[tuple, dict] = {}
    merged.update({k: v for k, v in b_map.items() if k[0] == "V0"})
    merged.update({k: v for k, v in c_map.items() if k[0] == "V4"})

    # 4) 缺档检查：补齐 MISSING 行
    missing: list[tuple] = []
    for version in VERSION_ORDER:
        for sid in range(1, 9):
            sm = scene_map[sid]
            for budget in BUDGETS:
                key = (version, sid, budget)
                if key not in merged:
                    missing.append(key)
                    known = next(
                        (v for k, v in merged.items() if k[0] == version and v["train_site"] == sm["train_site"]),
                        None,
                    )
                    guess_hash = "NA"
                    if known and known.get("guess_file_hash", "NA") != "NA":
                        guess_hash = known["guess_file_hash"]
                    elif version == "V4":
                        guess_hash = v4_hashes.get(sm["train_site"], "NA")
                    merged[key] = {
                        "version": version,
                        "config_hash": VERSION_CONFIG[version],
                        "train_site": sm["train_site"],
                        "test_site": sm["test_site"],
                        "scenario_id": sid,
                        "budget": budget,
                        "actual_guesses": "NA",
                        "hits": "NA",
                        "success_rate": "NA",
                        "alpha": "NA",
                        "guess_file_hash": guess_hash,
                        "status": "MISSING",
                    }
    checks.append((
        "无缺档（V0/V4 × 8 场景 × 3 档 = 48 行）",
        not missing,
        "缺失 0 行" if not missing else f"缺失 {len(missing)} 行：{missing}",
    ))

    # 5) 每档命中单调（对每个版本 × 场景）
    mono_bad = []
    by_group = defaultdict(dict)
    for (version, sid, budget), row in merged.items():
        if row["status"] == "OK" and row["hits"] != "NA":
            by_group[(version, sid)][budget] = int(row["hits"])
    for (version, sid), d in sorted(by_group.items()):
        vals = [d.get(b) for b in BUDGETS]
        if None not in vals and not (vals[0] <= vals[1] <= vals[2]):
            mono_bad.append(f"{version} 场景{sid}: {vals}")
    checks.append((
        "每档累计命中单调不减（@1e6 ≤ @1e7 ≤ @1e8）",
        not mono_bad,
        f"检查 {len(by_group)} 组（版本×场景），违规 {len(mono_bad)} 组"
        + (f"：{mono_bad}" if mono_bad else ""),
    ))

    # 6) 预算越界 / actual_guesses 等错误汇总
    budget_errors = [
        e for e in errors
        if any(t in e for t in ("budget out of range", "actual_guesses", "hits ", "success_rate", "scenario", "config_hash", "parse error", "unknown"))
    ]
    checks.append((
        "预算与数值边界（budget ∈ {1e6,1e7,1e8}、actual_guesses ≤ budget 且 OK 时相等、hits ∈ [0,100000]、success_rate 公式一致、场景映射）",
        not budget_errors,
        f"违规 {len(budget_errors)} 项" + (f"：{budget_errors[:5]}" if budget_errors else ""),
    ))

    # 7) 状态分布
    status_counts = defaultdict(int)
    for row in merged.values():
        status_counts[row["status"]] += 1
    checks.append((
        "状态词表（OK/UNDER_BUDGET/FAILED/MISSING）",
        set(status_counts) <= {"OK", "UNDER_BUDGET", "FAILED", "MISSING"},
        ", ".join(f"{k}={v}" for k, v in sorted(status_counts.items())),
    ))

    if errors:
        print("VALIDATION FAILED:", file=sys.stderr)
        for e in errors:
            print("  -", e, file=sys.stderr)
        return 1

    # 写 scores.csv（排序：version, scenario_id, budget）
    sorted_rows = sorted(
        merged.values(),
        key=lambda r: (VERSION_ORDER.index(r["version"]), r["scenario_id"], r["budget"]),
    )
    OUT_SCORES.parent.mkdir(parents=True, exist_ok=True)
    with OUT_SCORES.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=SCORES_HEADER, lineterminator="\n")
        w.writeheader()
        for r in sorted_rows:
            w.writerow({k: r[k] for k in SCORES_HEADER})

    # 计算均值（先用精确 Fraction，再 ROUND_HALF_UP 到 4 位小数）
    groups = {
        "all8": list(range(1, 9)),
        "same_site": [1, 6],
        "cross_site": [2, 3, 4, 5, 7, 8],
    }

    def mean_fraction(version: str, budget: int, sids: list[int]) -> Fraction | None:
        vals = []
        for sid in sids:
            r = merged[(version, sid, budget)]
            if r["status"] != "OK" or r["hits"] == "NA":
                return None
            vals.append(r["hits"] * 100)
        return Fraction(sum(vals), len(sids) * scene_map[sids[0]]["denominator"])

    def q4(fr: Fraction | None) -> str:
        if fr is None:
            return "NA"
        dec = Decimal(fr.numerator) / Decimal(fr.denominator)
        return str(dec.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))

    means_rows: list[dict] = []
    mean_cache: dict[tuple, Fraction | None] = {}
    for version in VERSION_ORDER:
        for budget in BUDGETS:
            for gname, sids in groups.items():
                fr = mean_fraction(version, budget, sids)
                mean_cache[(version, budget, gname)] = fr
                status = "OK" if fr is not None else "MISSING"
                means_rows.append({
                    "version": version,
                    "budget": budget,
                    "group": gname,
                    "scenarios": ";".join(str(s) for s in sids),
                    "n_scenarios": len(sids),
                    "mean_success_rate": q4(fr),
                    "status": status,
                    "delta_vs_v0_pp": "NA",
                })

    # 填 delta_vs_v0_pp（精确差值后四舍五入）
    for row in means_rows:
        key = (row["version"], row["budget"], row["group"])
        fr = mean_cache[key]
        v0 = mean_cache[("V0", row["budget"], row["group"])]
        if row["version"] == "V0":
            row["delta_vs_v0_pp"] = "0.0000" if fr is not None else "NA"
        else:
            row["delta_vs_v0_pp"] = "NA" if (fr is None or v0 is None) else q4(fr - v0)

    with OUT_MEANS.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=MEANS_HEADER, lineterminator="\n")
        w.writeheader()
        for r in means_rows:
            w.writerow(r)

    print("VALIDATION PASS")
    for name, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    print(f"wrote {OUT_SCORES} ({len(sorted_rows)} rows)")
    print(f"wrote {OUT_MEANS} ({len(means_rows)} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
