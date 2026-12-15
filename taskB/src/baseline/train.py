"""train.py —— 统计 Σ1 / Σ2 并保存 V0 标准 PCFG 模型。

被 generate.py 与 smoke_check.py 导入使用；只依赖标准库和同目录的 parse.py。

模型口径（方案 §5.1）：
  - 遍历训练语料一遍，按**行**计频（重复行重复计），等价于按出现频次加权，
    因此“训练集保留重复频次”这一要求自动满足。
  - Σ1：P(structure) = count(structure) / N，N 为参与统计的合法行数。
  - Σ2：P(inst | preterminal) = count(preterm, inst) / count(preterm)，
    即每个 preterminal（如 L8、D3、S1）各自一张条件概率表，按长度分表。
  - 候选分数：logP(pw) = log P(structure) + Σ log P(inst_i | preterm_i)。

模型文件为 JSON，只保存整数计数，log 概率在载入时计算（避免浮点漂移）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import sys
import time
from collections import Counter
from typing import Dict, List

import parse as P

MODEL_VERSION = "v0"


def config_hash(cfg: dict) -> str:
    """对配置字典做规范化 JSON 后取 SHA-256 前 16 位，作为配置标识。"""
    blob = json.dumps(cfg, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("ascii")).hexdigest()[:16]


class PCFGModel:
    """V0 标准 PCFG 模型：结构概率表 Σ1 + 字段条件概率表 Σ2（均为对数概率）。"""

    def __init__(self, structures: Dict[str, int], terminals: Dict[str, Dict[str, int]],
                 meta: dict | None = None):
        self.structures = dict(structures)
        self.terminals = {k: dict(v) for k, v in terminals.items()}
        self.meta = dict(meta or {})

        # 参与统计的总行数 = 所有结构计数之和
        self.n_lines = sum(self.structures.values())
        if self.n_lines <= 0:
            raise ValueError("模型为空：没有任何结构计数")

        log_n = math.log(self.n_lines)
        # Σ1 的对数概率
        self.log_struct = {s: math.log(c) - log_n for s, c in self.structures.items()
                           if c > 0}

        # Σ2：先求每个 preterminal 的总计数，再逐实例取对数
        self.term_totals: Dict[str, int] = {}
        self.log_term: Dict[str, Dict[str, float]] = {}
        for pre, table in self.terminals.items():
            total = sum(table.values())
            self.term_totals[pre] = total
            lt = math.log(total)
            self.log_term[pre] = {inst: math.log(c) - lt for inst, c in table.items() if c > 0}

        # 载入时自检：Σ1 与每个 preterminal 内的 Σ2 都必须归一化到 1
        s1 = sum(math.exp(v) for v in self.log_struct.values())
        assert math.isclose(s1, 1.0, rel_tol=1e-9, abs_tol=1e-9), "Σ1 未归一: %r" % s1
        for pre, table in self.log_term.items():
            s2 = sum(math.exp(v) for v in table.values())
            assert math.isclose(s2, 1.0, rel_tol=1e-9, abs_tol=1e-9), (
                "Σ2 未归一: %s -> %r" % (pre, s2))

    # ---------- 打分 ----------

    def logp(self, pw: str) -> float:
        """返回口令的 logP；结构或任一字段实例未见过时返回 -inf。"""
        if not pw:
            return float("-inf")
        parts = P.segment(pw)
        s = P.structure_key(parts)
        base = self.log_struct.get(s)
        if base is None:
            return float("-inf")
        total = base
        for pre, inst in P.slot_plan(pw):
            tbl = self.log_term.get(pre)
            if tbl is None:
                return float("-inf")
            v = tbl.get(inst)
            if v is None:
                return float("-inf")
            total += v
        return total

    # ---------- 可达候选数估计 ----------

    def reachable_candidates(self) -> int:
        """估计模型能生成的不同候选总数：Σ_structure Π_槽 (该槽可用字段数)。

        槽内字段数取自训练统计，不含未见字段；用于判断候选池能否填满 1 亿预算。
        """
        total = 0
        for s in self.structures:
            preterms = P.split_structure(s)
            prod = 1
            for pre in preterms:
                prod *= len(self.terminals.get(pre, ()))
                if prod == 0:
                    break
            total += prod
        return total

    # ---------- 存取 ----------

    def save(self, out_dir: str) -> None:
        """把模型原子写到目录：先写临时文件再 os.replace，避免半截文件。"""
        os.makedirs(out_dir, exist_ok=True)
        obj = {
            "version": MODEL_VERSION,
            "meta": self.meta,
            "structures": self.structures,
            "terminals": self.terminals,
        }
        path = os.path.join(out_dir, "model.json")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(obj, fh, ensure_ascii=True, sort_keys=True)
        os.replace(tmp, path)

    @classmethod
    def load(cls, model_dir: str) -> "PCFGModel":
        """从目录读取 model.json 并构造模型（同时触发归一化自检）。"""
        path = os.path.join(model_dir, "model.json")
        with open(path, "r", encoding="utf-8") as fh:
            obj = json.load(fh)
        if obj.get("version") != MODEL_VERSION:
            raise ValueError("模型版本不符: %r" % obj.get("version"))
        return cls(obj["structures"], obj["terminals"], obj.get("meta", {}))


def file_sha256(path: str) -> str:
    """计算文件的 SHA-256（十六进制）。"""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_model(train_path: str, cfg: dict) -> PCFGModel:
    """遍历训练语料一遍，统计 Σ1 与 Σ2，返回模型对象。"""
    struct_counter: Counter = Counter()
    term_counter: Dict[str, Counter] = {}
    n_lines = 0
    n_skipped = 0

    with open(train_path, "rb") as fh:
        for raw in fh:
            pw = P.decode_line(raw)
            if pw is None or not P.valid(pw):
                n_skipped += 1
                continue
            n_lines += 1
            parts = P.segment(pw)
            struct_counter[P.structure_key(parts)] += 1
            # 按字段计次：key 为 preterminal，value 为该 preterminal 下各实例的计数
            for cls, text in parts:
                pre = P.preterminal(cls, text)
                tbl = term_counter.get(pre)
                if tbl is None:
                    tbl = Counter()
                    term_counter[pre] = tbl
                tbl[text] += 1

    meta = {
        "version": MODEL_VERSION,
        "config_hash": config_hash(cfg),
        "train_file": os.path.basename(train_path),
        "train_sha256": file_sha256(train_path),
        "n_lines": n_lines,
        "n_skipped_invalid": n_skipped,
        "n_structures": len(struct_counter),
        "n_preterms": len(term_counter),
        "n_instances": sum(len(t) for t in term_counter.values()),
        "python": platform.python_version(),
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    return PCFGModel(struct_counter, term_counter, meta)


def load_config(path: str | None) -> dict:
    """读取 V0 配置文件；为 None 时返回内置默认配置。"""
    if path is None:
        return {"version": "V0", "order": "logp_desc_then_password_ascii_asc"}
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def main(argv: List[str] | None = None) -> int:
    """命令行入口：训练模型并写盘。"""
    ap = argparse.ArgumentParser(description="训练 V0 标准 PCFG 模型")
    ap.add_argument("--train", required=True, help="训练语料（UTF-8，每行一个口令）")
    ap.add_argument("--out", required=True, help="模型输出目录（写 model.json）")
    ap.add_argument("--config", default=None, help="V0 配置文件路径")
    ap.add_argument("--dry-run", action="store_true", help="只统计打印，不写模型文件")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    t0 = time.perf_counter()
    model = build_model(args.train, cfg)
    dt = time.perf_counter() - t0

    meta = model.meta
    reach = model.reachable_candidates()
    print("训练完成：行数=%d 跳过非法=%d 结构数=%d preterm数=%d 实例数=%d 耗时=%.2fs" % (
        meta["n_lines"], meta["n_skipped_invalid"], meta["n_structures"],
        meta["n_preterms"], meta["n_instances"], dt))
    print("可达候选数估计 = %d（%.3e）" % (reach, reach))
    if reach < 3 * 10 ** 8:
        print("警告：可达候选数 < 3e8，可能无法填满 1 亿预算", file=sys.stderr)

    top_s = sorted(model.structures.items(), key=lambda kv: (-kv[1], kv[0]))[:20]
    print("top 结构：")
    for s, c in top_s:
        print("  %-16s %d" % (s, c))
    top_t = sorted(((pre, inst, c) for pre, tbl in model.terminals.items()
                    for inst, c in tbl.items()), key=lambda x: (-x[2], x[0], x[1]))[:20]
    print("top 字段：")
    for pre, inst, c in top_t:
        print("  %-6s %-20r %d" % (pre, inst, c))

    if not args.dry_run:
        model.save(args.out)
        # 写一份训练阶段统计，供资源记录/复现使用
        stats = {
            "train_seconds": round(dt, 3),
            "n_lines": meta["n_lines"],
            "n_skipped_invalid": meta["n_skipped_invalid"],
            "n_structures": meta["n_structures"],
            "n_preterms": meta["n_preterms"],
            "n_instances": meta["n_instances"],
            "raw_candidates": reach,
            "valid_unique_candidates": reach,
            "config_hash": meta["config_hash"],
            "train_sha256": meta["train_sha256"],
        }
        with open(os.path.join(args.out, "train_stats.json"), "w", encoding="utf-8",
                  newline="\n") as fh:
            json.dump(stats, fh, ensure_ascii=False, indent=2)
        print("模型已写入 %s" % os.path.join(args.out, "model.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
