"""score.py —— B 自用的计数脚本：单遍扫描一条猜测流，同时匹配四份测试集。

被 smoke_check.py 与命令行调用；只依赖标准库。

计分口径（与方案 §6 / 分工一致，最终以 D 的评测为准）：
  - 猜测按文件行序计数，第 1 行算第 1 次猜测，重复猜测占次数；
  - 同一测试口令最多命中一次（命中后从候选集里删掉）；
  - 成功率 = 不同命中数 ÷ 测试集总数(100000) × 100%；
  - 保存每个场景的“首次命中位置”，可用于画 log 等距的预算-成功率曲线。

实现要点：把四份测试集合成一个 ``字节口令 -> 站点下标`` 的字典，扫一遍猜测流
只需一次字典查找（``pop`` 命中后自动删除，天然保证只计一次）。
"""

from __future__ import annotations

import argparse
import json
import os
import time
from typing import Dict, List, Optional, Sequence, Tuple

# 四份测试集的站点名（与文件名 test_<site>.txt 对应）
SITES = ("rockyou", "000webhost", "taobao", "libero")


def _read_target(path: str) -> List[bytes]:
    """按字节读测试集，只剥行尾 CR/LF，保留原样口令。"""
    out: List[bytes] = []
    with open(path, "rb") as fh:
        for raw in fh:
            pw = raw.rstrip(b"\r\n")
            if pw:
                out.append(pw)
    return out


def load_targets(tests_dir: str) -> Tuple[Dict[bytes, int], Dict[str, int]]:
    """读入四份测试集，返回 (口令字节 -> 站点下标字典, 各站点条数)。"""
    owner: Dict[bytes, int] = {}
    counts: Dict[str, int] = {}
    for idx, site in enumerate(SITES):
        path = os.path.join(tests_dir, "test_%s.txt" % site)
        pws = _read_target(path)
        counts[site] = len(pws)
        for pw in pws:
            prev = owner.get(pw)
            if prev is not None and prev != idx:
                raise ValueError("测试集不互斥：口令同时出现在 %s 和 %s" % (
                    SITES[prev], site))
            owner[pw] = idx
    return owner, counts


def score_guess_file(guess_path: str, tests_dir: str,
                     curve_points: Optional[Sequence[int]] = None) -> dict:
    """单遍扫描猜测文件，返回各站点的命中位置与给定预算处的命中数。

    curve_points 为要采样的预算点（猜测次数），None 表示不采样。
    """
    owner, totals = load_targets(tests_dir)
    hit_positions: List[List[int]] = [[] for _ in SITES]

    with open(guess_path, "rb") as fh:
        for idx, raw in enumerate(fh, 1):
            pw = raw.rstrip(b"\r\n")
            site = owner.pop(pw, None)
            if site is not None:
                hit_positions[site].append(idx)

    # 命中位置本身已按升序（因为猜测流按行递增扫描）
    def hits_at(site_idx: int, budget: int) -> int:
        # 二分找 <= budget 的最后一个位置
        import bisect
        return bisect.bisect_right(hit_positions[site_idx], budget)

    result = {
        "tests_dir": os.path.abspath(tests_dir),
        "guess_path": os.path.abspath(guess_path),
        "totals": totals,
        "sites": {},
    }
    for idx, site in enumerate(SITES):
        hp = hit_positions[idx]
        result["sites"][site] = {
            "total": totals[site],
            "n_hits": len(hp),
            "hit_positions": hp,
        }
    if curve_points:
        curve = {}
        for site_idx, site in enumerate(SITES):
            curve[site] = [{"budget": int(b),
                            "hits": hits_at(site_idx, int(b))}
                           for b in curve_points]
        result["curve"] = curve
    return result


def log_spaced_points(lo: int = 10 ** 3, hi: int = 10 ** 8, per_decade: int = 10) -> List[int]:
    """在 [lo, hi] 上按 log 等距取点（去重后升序），用于画预算-成功率曲线。"""
    import math
    pts = set()
    steps = int(round(math.log10(hi / lo) * per_decade))
    for k in range(steps + 1):
        v = int(round(lo * (hi / lo) ** (k / steps)))
        pts.add(min(max(v, lo), hi))
    return sorted(pts)


def hits_at_budget(hit_positions: Sequence[int], budget: int) -> int:
    """给定命中位置升序列表与预算，返回预算内的命中数（含该预算）。"""
    import bisect
    return bisect.bisect_right(hit_positions, budget)


def main(argv: Optional[List[str]] = None) -> int:
    """命令行入口：对一个猜测文件计分，输出 JSON。"""
    ap = argparse.ArgumentParser(description="单遍扫描猜测流，统计四测试集命中")
    ap.add_argument("--guesses", required=True, help="猜测文件（每行一个口令）")
    ap.add_argument("--tests", required=True, help="测试集目录（含 test_*.txt）")
    ap.add_argument("--budgets", default="1000000,10000000,100000000",
                    help="计分预算，逗号分隔")
    ap.add_argument("--curve", action="store_true", help="额外输出 log 等距曲线采样")
    ap.add_argument("--out", default=None, help="结果 JSON 路径（缺省打印到 stdout）")
    args = ap.parse_args(argv)

    budgets = [int(x) for x in args.budgets.split(",") if x.strip()]
    curve_pts = log_spaced_points(10 ** 3, max(budgets), 10) if args.curve else None
    t0 = time.perf_counter()
    res = score_guess_file(args.guesses, args.tests, curve_pts)
    res["elapsed_sec"] = round(time.perf_counter() - t0, 3)
    for site in SITES:
        hp = res["sites"][site]["hit_positions"]
        res["sites"][site]["hits_at"] = {str(b): hits_at_budget(hp, b) for b in budgets}

    blob = json.dumps(res, ensure_ascii=False)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(blob)
        print("已写入 %s" % args.out)
    else:
        print(blob)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
