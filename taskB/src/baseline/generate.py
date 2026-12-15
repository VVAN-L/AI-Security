"""generate.py —— V0 标准 PCFG 的惰性全局降序枚举、流式输出与断点恢复。

被 smoke_check.py 与命令行调用；只依赖标准库和同目录的 parse.py / train.py。

枚举模型
--------
模型里每个结构（如 ``L8D3S1``）的候选空间是若干“槽”的笛卡尔积：第 j 个槽是该
preterminal 下的字段实例，已按 (logP 降序, 文本 ASCII 升序) 排好。候选的分数是
``logP(structure) + Σ logP(inst_j)``。

* 结构内部：用一棵“父->子”树惰性展开索引元组（不建 visited 集合）。父节点把
  **第一个非零**坐标减 1 得到；子节点只在“前面坐标全为 0”的位置上把该坐标加 1。
  每个元组恰有一个父节点，树覆盖全部候选各一次，且父到子的键
  (分数降序, 口令字符串升序) 单调不变差，所以用最小堆做 best-first 得到的出流
  顺序正好是全局 (分数降序, 口令 ASCII 升序)。
* 结构之间：一个全局最小堆，每个结构只放它当前的“下一条候选”，取出后换成该结构
  流的下一条，等价于 k 路归并，因此输出是**全局**降序。

重复性
------
字符类别由字符本身唯一决定，所以“口令字符串 -> 结构串 + 各槽实例”是单射；槽内
每个实例又是不同字符串。于是同一个口令不可能由两个不同结构或两组不同实例生成，
**V0 的生成结果天然无重复**，不需要额外去重集合（省掉 1 亿级的 hash 表）。

断点恢复
--------
``Generator`` 的全部状态就是每个结构内部的堆（前沿）加上已输出条数。定期把这些
前沿与已写字节数快照到 ``state.pkl``（并写一份人看的 ``manifest.json``）；重启时
恢复前沿、把输出文件截到快照的字节数后继续追加，得到与一次跑完逐字节相同的结果。
"""

from __future__ import annotations

import argparse
import heapq
import json
import os
import pickle
import sys
import time
from typing import Dict, Iterator, List, Optional, Tuple

try:
    import psutil  # 可选：仅用于记录峰值内存
except Exception:  # pragma: no cover
    psutil = None

import parse as P
from train import PCFGModel, config_hash, file_sha256

FORMAT_VERSION = 1


class SlotTable:
    """一个 preterminal 的字段表（按 logP 降序、文本 ASCII 升序排好），多个结构共享。"""

    __slots__ = ("scores", "texts")

    def __init__(self, items: List[Tuple[float, str]]):
        self.scores = tuple(x[0] for x in items)
        self.texts = tuple(x[1] for x in items)


class StructureStream:
    """单个结构内部的惰性枚举器：按 (分数降序, 口令 ASCII 升序) 产出候选。"""

    __slots__ = ("base", "scores", "texts", "k", "heap")

    def __init__(self, base: float, tables: List[SlotTable]):
        """tables：每个槽一个 SlotTable（多个结构可共享同一张表，不复制）。"""
        self.base = base
        self.k = len(tables)
        self.scores = [t.scores for t in tables]
        self.texts = [t.texts for t in tables]
        k = self.k
        idx0 = (0,) * k
        # 求和次序与 PCFGModel.logp 保持一致（base 先加、再按槽顺序累加），
        # 否则数学上相等的分数可能差最后一位，打乱并列项的稳定顺序
        score0 = base
        for j in range(k):
            score0 += self.scores[j][0]
        pw0 = "".join(self.texts[j][0] for j in range(k))
        # 初始前沿只有一个根节点（全 0 索引）
        self.heap: List[Tuple[float, str, Tuple[int, ...]]] = [(-score0, pw0, idx0)]

    def pop(self) -> Tuple[float, str]:
        """弹出当前最优候选，并把它的子节点压入前沿；返回 (score, 口令)。"""
        neg, pw, idx = heapq.heappop(self.heap)
        score = -neg
        self._push_children(idx, score)
        return score, pw

    def _push_children(self, idx: Tuple[int, ...], score: float) -> None:
        """按父子树规则展开 idx 的子节点（见模块文档的树定义）。"""
        texts = self.texts
        scores = self.scores
        k = self.k
        zero_prefix = True
        for m in range(k):
            if not zero_prefix:
                break
            nxt = idx[m] + 1
            if nxt < len(texts[m]):
                ni = list(idx)
                ni[m] = nxt
                ni = tuple(ni)
                # 整条重算而不是做增量，保证与暴力穷举使用的是同一组浮点运算顺序，
                # 否则数学上相等的分数可能因最后一位误差导致并列顺序不稳定
                ns = self.base
                for r in range(k):
                    ns += scores[r][ni[r]]
                npw = "".join(texts[r][ni[r]] for r in range(k))
                heapq.heappush(self.heap, (-ns, npw, ni))
            # 之后的坐标只有在 idx[m] == 0 时才有资格做子节点
            if idx[m] != 0:
                zero_prefix = False

    def top(self) -> Optional[Tuple[float, str]]:
        """返回当前最优候选而不弹出；空流返回 None。"""
        if not self.heap:
            return None
        neg, pw, _ = self.heap[0]
        return -neg, pw


class Generator:
    """全局惰性降序枚举器；支持快照/恢复与迭代。"""

    def __init__(self, model: PCFGModel, limit: Optional[int] = None):
        self.model = model
        self.limit = limit
        self.emitted = 0

        # 结构键排序，保证 sid 稳定，也是恢复时的对齐依据
        self.keys: List[str] = sorted(model.log_struct)
        self.streams: List[Optional[StructureStream]] = [None] * len(self.keys)
        self.gheap: List[Tuple[float, str, int]] = []

        # 每个 preterminal 只排序一次；多个结构共用同一张 SlotTable，避免重复排序大表
        sorted_tables: Dict[str, SlotTable] = {}
        for pre, tbl in model.log_term.items():
            # 槽内顺序：logP 降序，并列按文本 ASCII 升序（决定并列时的确定性顺序）
            items = sorted(tbl.items(), key=lambda kv: (-kv[1], kv[0]))
            sorted_tables[pre] = SlotTable([(lp, txt) for txt, lp in items])

        for sid, s in enumerate(self.keys):
            base = model.log_struct[s]
            preterms = P.split_structure(s)
            tables: List[SlotTable] = []
            ok = True
            for pre in preterms:
                t = sorted_tables.get(pre)
                if t is None or not t.texts:
                    ok = False
                    break
                tables.append(t)
            if not ok:
                continue
            st = StructureStream(base, tables)
            self.streams[sid] = st
            neg, pw, _ = st.heap[0]
            heapq.heappush(self.gheap, (neg, pw, sid))

    # ---------- 迭代 ----------

    def __iter__(self) -> Iterator[Tuple[float, str]]:
        while self.gheap:
            if self.limit is not None and self.emitted >= self.limit:
                return
            neg, pw, sid = heapq.heappop(self.gheap)
            st = self.streams[sid]
            assert st is not None
            score, out_pw = st.pop()
            self.emitted += 1
            yield score, out_pw
            top = st.top()
            if top is not None:
                heapq.heappush(self.gheap, (-top[0], top[1], sid))

    # ---------- 快照 / 恢复 ----------

    def snapshot(self) -> dict:
        """把每个结构的剩余前沿与已输出条数拍成可序列化的 dict。"""
        frontiers = {}
        for sid, st in enumerate(self.streams):
            if st is None or not st.heap:
                continue
            # 只存 (负分数, 索引元组)，口令字符串恢复时按文本表重算
            frontiers[sid] = [(neg, idx) for neg, _pw, idx in st.heap]
        return {
            "format": FORMAT_VERSION,
            "config_hash": self.model.meta.get("config_hash"),
            "train_sha256": self.model.meta.get("train_sha256"),
            "limit": self.limit,
            "emitted": self.emitted,
            "frontiers": frontiers,
        }

    def restore(self, snap: dict) -> None:
        """从 snapshot() 的结果恢复所有结构的前沿，并重建全局堆。"""
        if snap.get("format") != FORMAT_VERSION:
            raise ValueError("快照格式版本不符: %r" % snap.get("format"))
        self.emitted = int(snap["emitted"])
        cur_ch = self.model.meta.get("config_hash")
        cur_sha = self.model.meta.get("train_sha256")
        if snap.get("config_hash") != cur_ch or snap.get("train_sha256") != cur_sha:
            raise ValueError("快照与当前模型不匹配（config_hash / train_sha256 不同）")

        self.gheap = []
        for sid_s, entries in snap["frontiers"].items():
            sid = int(sid_s)
            st = self.streams[sid]
            if st is None:
                continue
            k = st.k
            texts = st.texts
            heap = []
            for neg, idx in entries:
                idx = tuple(idx)
                pw = "".join(texts[r][idx[r]] for r in range(k))
                heap.append((neg, pw, idx))
            heapq.heapify(heap)
            st.heap = heap
            if heap:
                neg, pw, _ = heap[0]
                heapq.heappush(self.gheap, (neg, pw, sid))


def _peak_memory_mb() -> Optional[float]:
    """返回当前进程的峰值常驻内存（MB）；无 psutil 时返回 None。"""
    if psutil is None:
        return None
    try:
        mi = psutil.Process().memory_info()
        peak = getattr(mi, "peak_wset", None) or mi.rss
        return round(peak / 1e6, 1)
    except Exception:
        return None


def _write_manifest(work_dir: str, meta: dict) -> None:
    """写入一份给人看的 manifest.json（原子替换）。"""
    path = os.path.join(work_dir, "manifest.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(meta, fh, ensure_ascii=True, indent=2, sort_keys=True)
    os.replace(tmp, path)


def run(model_dir: str, out_path: str, limit: int, work_dir: Optional[str] = None,
        resume: bool = False, checkpoint_every: int = 2_000_000,
        flush_every: int = 65536) -> dict:
    """生成主流程：流式写盘、周期快照、可选断点续跑。返回统计信息。"""
    t0 = time.perf_counter()
    model = PCFGModel.load(model_dir)
    cfg_hash = model.meta.get("config_hash", "NA")
    train_sha = model.meta.get("train_sha256", "NA")

    if work_dir is None:
        work_dir = os.path.dirname(os.path.abspath(out_path)) or "."
    os.makedirs(work_dir, exist_ok=True)
    state_path = os.path.join(work_dir, "state.pkl")

    gen = Generator(model, limit=limit)
    out_bytes = 0
    resumed = False
    if resume and os.path.exists(state_path):
        with open(state_path, "rb") as fh:
            snap = pickle.load(fh)
        gen.restore(snap)
        out_bytes = int(snap.get("out_bytes", 0))
        resumed = True
        print("断点续跑：从第 %d 条继续，输出截到 %d 字节" % (gen.emitted, out_bytes),
              file=sys.stderr)

    # 二进制写：口令按 ascii 字节 + '\n'，绕开 Windows 文本模式的 CRLF 转换。
    # 续跑时必须用 "r+b" 打开（"wb" 会立刻把已有输出截成 0 字节）。
    if resumed:
        fh = open(out_path, "r+b")
        fh.truncate(out_bytes)
        fh.seek(out_bytes)
    else:
        fh = open(out_path, "wb")
    try:
        buf: List[bytes] = []
        last_ckpt = gen.emitted
        start_emitted = gen.emitted
        write_sec = 0.0  # 累计写盘耗时，供资源记录区分“生成”与“写盘”

        for score, pw in gen:
            buf.append(pw.encode("ascii") + b"\n")
            if len(buf) >= flush_every:
                tw = time.perf_counter()
                fh.write(b"".join(buf))
                write_sec += time.perf_counter() - tw
                buf.clear()
                out_bytes = fh.tell()
            if gen.emitted - last_ckpt >= checkpoint_every:
                if buf:
                    tw = time.perf_counter()
                    fh.write(b"".join(buf))
                    write_sec += time.perf_counter() - tw
                    buf.clear()
                fh.flush()
                out_bytes = fh.tell()
                _save_state(state_path, gen, work_dir, out_bytes, limit, cfg_hash,
                            train_sha)
                last_ckpt = gen.emitted
        if buf:
            tw = time.perf_counter()
            fh.write(b"".join(buf))
            write_sec += time.perf_counter() - tw
            buf.clear()
        fh.flush()
        out_bytes = fh.tell()
    finally:
        fh.close()

    elapsed = time.perf_counter() - t0
    new = gen.emitted - start_emitted
    stats = {
        "out": os.path.abspath(out_path),
        "out_bytes": out_bytes,
        "emitted": gen.emitted,
        "this_run": new,
        "resumed": resumed,
        "elapsed_sec": round(elapsed, 3),
        "write_seconds": round(write_sec, 3),
        "peak_memory_mb": _peak_memory_mb(),
        "candidates_per_sec": round(new / elapsed, 1) if elapsed > 0 else 0.0,
        "limit": limit,
        "config_hash": cfg_hash,
        "train_sha256": train_sha,
        "guess_sha256": file_sha256(out_path),
        "model": os.path.abspath(model_dir),
    }
    with open(out_path + ".stats.json", "w", encoding="utf-8", newline="\n") as fh:
        json.dump(stats, fh, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    # 真正跑完时清理快照，避免下次误以为可续
    if state_path and os.path.exists(state_path) and gen.emitted >= limit:
        os.remove(state_path)
    return stats


def _save_state(path: str, gen: Generator, work_dir: str, out_bytes: int,
                limit: int, cfg_hash: str, train_sha: str) -> None:
    """写 state.pkl（先临时文件再替换）与 manifest.json。"""
    snap = gen.snapshot()
    snap["out_bytes"] = out_bytes
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        pickle.dump(snap, fh, protocol=4)
    os.replace(tmp, path)
    _write_manifest(work_dir, {
        "config_hash": cfg_hash,
        "train_sha256": train_sha,
        "limit": limit,
        "emitted": gen.emitted,
        "out_bytes": out_bytes,
        "note": "state.pkl 为机器可读快照；续跑时把输出文件截到 out_bytes 再追加",
    })


def main(argv: Optional[List[str]] = None) -> int:
    """命令行入口：按模型生成有序猜测流到文件。"""
    ap = argparse.ArgumentParser(description="生成 V0 PCFG 有序猜测流（全局 logP 降序）")
    ap.add_argument("--model", required=True, help="模型目录（含 model.json）")
    ap.add_argument("--out", required=True, help="输出猜测文件")
    ap.add_argument("--max", type=int, required=True, help="最多输出多少条猜测")
    ap.add_argument("--work", default=None, help="快照目录（默认取输出文件所在目录）")
    ap.add_argument("--resume", action="store_true", help="从 work 目录的 state.pkl 续跑")
    ap.add_argument("--checkpoint-every", type=int, default=2_000_000,
                    help="每输出多少条写一次快照")
    args = ap.parse_args(argv)
    run(args.model, args.out, args.max, args.work, args.resume, args.checkpoint_every)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
