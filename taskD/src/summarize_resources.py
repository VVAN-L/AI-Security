#!/usr/bin/env python3
"""D 岗资源账单合并脚本。

输入：
- taskB/results/v0_resources.csv
- taskC/results/v4_resources.csv
输出：
- taskD/results/resources.csv        （统一字段、每版本+配置+训练来源一行；NA 原因见 notes 列）

约定（taskD/docs/evaluation_protocol.md 第 9、10.3 节）：
- 时间统一为秒（s），内存为 MB，表内数值保留来源精度；
- 版本：V0/V4；训练来源统一为 RockYou / 000webhost；
- 同一 version + config_hash + train_site 只保留一行，重复则报错；
- 来源未提供的字段填 NA，并在 notes 列写明原因；
- 不修改 taskB/taskC 原文件。仅使用 Python 标准库。
"""
from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK_D = HERE.parent
ROOT = TASK_D.parent

B_RES = ROOT / "taskB" / "results" / "v0_resources.csv"
C_RES = ROOT / "taskC" / "results" / "v4_resources.csv"
OUT_CSV = TASK_D / "results" / "resources.csv"

HEADER = [
    "version",
    "config_hash",
    "train_site",
    "cpu",
    "ram_total_gb",
    "disk_free_gb",
    "python",
    "os",
    "train_rows",
    "train_seconds",
    "generate_seconds",
    "write_seconds",
    "eval_seconds",
    "postprocess_seconds",
    "peak_memory_mb",
    "raw_candidates",
    "valid_unique_candidates",
    "emitted",
    "duplicate_ratio",
    "duplicate_denominator",
    "status",
    "notes",
]

VERSION_CONFIG = {"V0": "dd55a14cbc7ecb07", "V4": "3669a4542477741c"}
SITE_CANON = {"rockyou": "RockYou", "000webhost": "000webhost"}
VERSION_ORDER = {"V0": 0, "V4": 1}
SITE_ORDER = {"RockYou": 0, "000webhost": 1}


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def val(row: dict, key: str) -> str:
    v = (row.get(key) or "").strip()
    return v if v else "NA"


def canon_site(s: str) -> str:
    k = (s or "").strip().lower()
    if k not in SITE_CANON:
        raise ValueError(f"unknown site: {s!r}")
    return SITE_CANON[k]


def map_v0(row: dict, errors: list[str]) -> dict:
    site = canon_site(row["train_site"])
    raw = val(row, "raw_candidates")
    valid = val(row, "valid_unique_candidates")
    notes_parts = [
        val(row, "notes"),
        "generate_seconds includes write_seconds",
        "raw_candidates/valid_unique_candidates are reachable-candidate-space estimates, not generated counts; emitted is actual generated lines",
        "postprocess_seconds=NA: V0 has no postprocessing stage",
    ]
    return {
        "version": "V0",
        "config_hash": val(row, "config_hash"),
        "train_site": site,
        "cpu": val(row, "cpu"),
        "ram_total_gb": val(row, "ram_total_gb"),
        "disk_free_gb": val(row, "disk_free_gb"),
        "python": val(row, "python"),
        "os": val(row, "os"),
        "train_rows": val(row, "n_lines_train"),
        "train_seconds": val(row, "train_seconds"),
        "generate_seconds": val(row, "generate_seconds"),
        "write_seconds": val(row, "write_seconds"),
        "eval_seconds": val(row, "eval_seconds"),
        "postprocess_seconds": "NA",
        "peak_memory_mb": val(row, "peak_memory_mb"),
        "raw_candidates": raw,
        "valid_unique_candidates": valid,
        "emitted": val(row, "emitted"),
        "duplicate_ratio": val(row, "duplicate_ratio"),
        "duplicate_denominator": val(row, "duplicate_denominator"),
        "status": val(row, "status"),
        "notes": "; ".join(p for p in notes_parts if p and p != "NA"),
    }


def map_v4(row: dict, errors: list[str]) -> dict:
    site = canon_site(row["train_site"])
    kept = val(row, "kept")
    train_filtered = val(row, "train_filtered")
    notes_parts = [
        val(row, "notes"),
        "generate_seconds=guess_seconds (raw generation, excludes postprocessing)",
        f"emitted=kept={kept} (after valid+dedupe+train-vocab filter); train_filtered={train_filtered}",
        "write_seconds=NA: not separately recorded (included in guesser/生成阶段)",
        "eval_seconds=NA: not recorded in taskC resource table; compare.py scan seconds exist in V4_*_scan.json but scope differs from V0 eval_seconds",
        "postprocess_seconds=NA: build_v4.py postprocessing not separately timed in taskC resource table",
        "peak_memory_mb=NA, disk_free_gb=NA: not recorded in taskC resource table",
        "valid_unique_candidates=NA: taskC table does not separate valid+dedupe unique count before train-vocab filter",
    ]
    return {
        "version": "V4",
        "config_hash": val(row, "config_hash"),
        "train_site": site,
        "cpu": val(row, "cpu"),
        "ram_total_gb": val(row, "ram_total_gb"),
        "disk_free_gb": "NA",
        "python": val(row, "python"),
        "os": val(row, "os"),
        "train_rows": val(row, "train_rows"),
        "train_seconds": val(row, "train_seconds"),
        "generate_seconds": val(row, "guess_seconds"),
        "write_seconds": "NA",
        "eval_seconds": "NA",
        "postprocess_seconds": val(row, "postprocess_seconds"),
        "peak_memory_mb": val(row, "peak_memory_mb"),
        "raw_candidates": val(row, "guess_raw_lines"),
        "valid_unique_candidates": "NA",
        "emitted": kept,
        "duplicate_ratio": val(row, "duplicate_ratio"),
        "duplicate_denominator": val(row, "duplicate_denominator"),
        "status": val(row, "status"),
        "notes": "; ".join(p for p in notes_parts if p and p != "NA"),
    }


def main() -> int:
    errors: list[str] = []
    b_rows = read_csv(B_RES)
    c_rows = read_csv(C_RES)

    merged: dict[tuple, dict] = {}
    for src_name, rows, mapper in (
        ("taskB/v0_resources.csv", b_rows, map_v0),
        ("taskC/v4_resources.csv", c_rows, map_v4),
    ):
        for idx, row in enumerate(rows, 2):
            try:
                rec = mapper(row, errors)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"[{src_name}] row {idx}: {exc}")
                continue
            version = rec["version"]
            if rec["config_hash"] != VERSION_CONFIG[version]:
                errors.append(
                    f"[{src_name}] row {idx}: config_hash {rec['config_hash']!r} != "
                    f"{VERSION_CONFIG[version]!r} for {version}"
                )
            if rec["train_rows"] != "1000000":
                errors.append(
                    f"[{src_name}] row {idx}: train_rows {rec['train_rows']!r} != '1000000'"
                )
            key = (version, rec["config_hash"], rec["train_site"])
            if key in merged:
                errors.append(f"[{src_name}] row {idx}: duplicate model resource row {key}")
                continue
            merged[key] = rec

    # 期望 2 版本 × 2 训练来源 = 4 行；缺行报错（资源表粒度固定，不做插值）
    expected_keys = {
        (v, VERSION_CONFIG[v], s)
        for v in ("V0", "V4")
        for s in ("RockYou", "000webhost")
    }
    missing = sorted(expected_keys - set(merged))
    if missing:
        errors.append(f"missing model resource rows: {missing}")

    if errors:
        print("VALIDATION FAILED:")
        for e in errors:
            print("  -", e)
        return 1

    rows = sorted(
        merged.values(),
        key=lambda r: (VERSION_ORDER[r["version"]], SITE_ORDER[r["train_site"]]),
    )

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=HEADER, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "NA") for k in HEADER})

    print(f"VALIDATION PASS: merged {len(rows)} rows (unique V0/V4 x RockYou/000webhost)")
    for r in rows:
        print(
            f"  {r['version']} {r['train_site']}: train={r['train_seconds']}s "
            f"gen={r['generate_seconds']}s emitted={r['emitted']} "
            f"dup={r['duplicate_ratio']}/{r['duplicate_denominator']}"
        )
    print(f"wrote {OUT_CSV}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
