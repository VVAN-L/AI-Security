"""prep_data.py —— 按课件第 3–4 页从 MAYA 原始 pickle 生成六份正式数据文件。

流程严格照《人工智能数据与模型安全课程大作业与考核》第 3–4 页：

  第 3 页：数据来自 MAYA 仓库的四个路径（解压后）：
      datasets/en/gaming/rockyou.pickle
      datasets/en/forum/000webhost.pickle
      datasets/zh/e-commerce/taobao.pickle
      datasets/it/mail/libero.pickle
  第 4 页：
    01 清洗原始记录：读 .pickle，只去掉行尾 CR/LF；保留大小写和普通空格（含首尾空格）；
       口令长度 1–32，每个字符均为可打印 ASCII（U+0020–U+007E）。
    02 先取四份测试集：按 RockYou、000webhost、Taobao、Libero 顺序；每个来源先去重，
       排除此前测试集已选的口令，再按取数规则各取 10 万种。
    03 再取两份训练集：分别处理 RockYou 和 000webhost；排除四份测试集全部口令，
       保留其余记录的重复频次，再按相同规则各取 100 万条；两训练集之间允许重叠。
    每份数据独立取数：先按 ASCII 升序 sort()，用 Python 3.12 标准库新建
       rng = random.Random(20261106)，rng.shuffle(passwords)，取前 N 条。
    输出：UTF-8，每行一个口令，LF 结尾（末行也含 LF）。

用法（在 taskB 目录下）：
    py -3.12 src/prep_data.py --raw ../.local/raw --out ../.local/data \
        --manifest results/v0_data_manifest.csv
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pickle
import random
import sys
import time
from typing import Dict, List, Optional

# 课件第 3 页给出的四个 MAYA 相对路径（解压后）
RAW_RELPATHS = {
    "rockyou": "datasets/en/gaming/rockyou.pickle",
    "000webhost": "datasets/en/forum/000webhost.pickle",
    "taobao": "datasets/zh/e-commerce/taobao.pickle",
    "libero": "datasets/it/mail/libero.pickle",
}
# 课件第 4 页规定的处理顺序（先测试集，后训练集）
TEST_ORDER = ["rockyou", "000webhost", "taobao", "libero"]
TRAIN_ORDER = ["rockyou", "000webhost"]

SEED = 20261106
TEST_N = 100000
TRAIN_N = 1000000
MIN_LEN = 1
MAX_LEN = 32
MIN_CHAR = 0x20
MAX_CHAR = 0x7E


def clean_record(s: str) -> Optional[str]:
    """清洗一条记录：只去行尾 CR/LF，校验长度 1–32 与可打印 ASCII；不合法返回 None。"""
    s = s.rstrip("\r\n")
    if len(s) < MIN_LEN or len(s) > MAX_LEN:
        return None
    for ch in s:
        if not (MIN_CHAR <= ord(ch) <= MAX_CHAR):
            return None
    return s


def sha256_file(path: str) -> str:
    """整文件 SHA-256。"""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_lines(path: str, seq: List[str]) -> None:
    """UTF-8、每行一个口令、LF 结尾（末行也带 LF）。"""
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(seq) + "\n")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="按课件 p3–p4 生成六份正式数据")
    ap.add_argument("--raw", default="../.local/raw", help="含 datasets/ 的原始数据根目录")
    ap.add_argument("--out", default="../.local/data", help="六份文件的输出目录")
    ap.add_argument("--manifest", default="results/v0_data_manifest.csv",
                    help="输出台账 CSV 路径")
    args = ap.parse_args(argv)

    if sys.version_info[:2] != (3, 12):
        print("警告：课件指定 Python 3.12，当前为 %s；shuffle 结果可能与 3.12 不一致"
              % sys.version.split()[0], file=sys.stderr)

    os.makedirs(args.out, exist_ok=True)
    t0 = time.perf_counter()
    rows: List[dict] = []
    stats: Dict[str, dict] = {}

    # ---------------- 02 先取四份测试集 ----------------
    taken: set = set()
    for site in TEST_ORDER:
        rel = RAW_RELPATHS[site]
        raw_path = os.path.join(args.raw, rel)
        with open(raw_path, "rb") as fh:
            raw = pickle.load(fh)
        n_raw = len(raw)
        uniq = set()
        bad = 0
        for s in raw:
            c = clean_record(s)
            if c is None:
                bad += 1
            else:
                uniq.add(c)
        del raw
        # 先去重（上面 set），再排除此前测试集已选口令
        cand = [s for s in uniq if s not in taken]
        del uniq
        cand.sort()                              # ASCII 升序
        rng = random.Random(SEED)                # 每份独立新建
        rng.shuffle(cand)
        sel = cand[:TEST_N]
        del cand
        out_path = os.path.join(args.out, "test_%s.txt" % site)
        write_lines(out_path, sel)
        taken.update(sel)
        stats[site] = {"raw": n_raw, "bad": bad, "unique": None, "used": "test"}
        print("[test ] %-11s raw=%d bad=%d -> %d 种" % (site, n_raw, bad, len(sel)),
              flush=True)
        rows.append({"file": "test_%s.txt" % site, "role": "test", "site": site,
                     "rows": len(sel), "distinct_rows": len(set(sel)),
                     "source_raw": rel, "raw_rows": n_raw, "raw_sha256": sha256_file(raw_path)})
        del sel

    # ---------------- 03 再取两份训练集 ----------------
    for site in TRAIN_ORDER:
        rel = RAW_RELPATHS[site]
        raw_path = os.path.join(args.raw, rel)
        with open(raw_path, "rb") as fh:
            raw = pickle.load(fh)
        n_raw = len(raw)
        # 记录级过滤：排除四份测试集口令；保留其余记录的重复频次
        recs: List[str] = []
        bad = 0
        for s in raw:
            c = clean_record(s)
            if c is None:
                bad += 1
            elif c not in taken:
                recs.append(c)
        del raw
        recs.sort()                              # ASCII 升序（重复记录一起排）
        rng = random.Random(SEED)
        rng.shuffle(recs)
        sel = recs[:TRAIN_N]
        del recs
        out_path = os.path.join(args.out, "train_%s.txt" % site)
        write_lines(out_path, sel)
        print("[train] %-11s raw=%d bad=%d -> %d 条（不同 %d）" % (
            site, n_raw, bad, len(sel), len(set(sel))), flush=True)
        rows.append({"file": "train_%s.txt" % site, "role": "train", "site": site,
                     "rows": len(sel), "distinct_rows": len(set(sel)),
                     "source_raw": rel, "raw_rows": n_raw, "raw_sha256": sha256_file(raw_path)})
        del sel

    # ---------------- 台账 ----------------
    for r in rows:
        p = os.path.join(args.out, r["file"])
        r["bytes"] = os.path.getsize(p)
        r["sha256"] = sha256_file(p)

    cols = ["file", "role", "site", "rows", "distinct_rows", "bytes", "sha256",
            "source_raw", "raw_rows", "raw_sha256"]
    with open(args.manifest, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(",".join(cols) + "\n")
        for r in rows:
            fh.write(",".join(str(r[c]) for c in cols) + "\n")
    print("台账写入 %s" % args.manifest)
    print("完成，用时 %.1fs" % (time.perf_counter() - t0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
