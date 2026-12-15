"""smoke_check.py —— V0 基线在人工小样例上的验收检查（输出 results/v0_smoke_check.md）。

被命令行调用；依赖同目录的 parse.py / train.py / generate.py / score.py。

检查分两组：
  S 组（自造小语料，手算概率）：概率数值、全局排序、无漏项、并列稳定性、
        同配置两次运行逐字节一致、断点续跑逐字节一致。
  A 组（只读 taskA/fixtures/data/ 的人工联调夹具）：重复行保留、内部空格保留、
        首尾空格合法（课件 U+0020 允许）、非 ASCII 与超长判非法。

每个检查写一行：样例编号 / 检查项 / 预期 / 实际 / 通过。
"""

from __future__ import annotations

import hashlib
import itertools
import math
import os
import pickle
import shutil
import sys
import tempfile
from typing import List, Tuple

import generate as G
import parse as P
import score as S
import train as T

HERE = os.path.dirname(os.path.abspath(__file__))
TASK_B = os.path.abspath(os.path.join(HERE, "..", ".."))
FIXTURE_DIR = os.path.abspath(os.path.join(TASK_B, "..", "taskA", "fixtures", "data"))
OUT_MD = os.path.join(TASK_B, "results", "v0_smoke_check.md")

# 自造小语料：6 条口令，结构仅 L1D1(5) 与 L2D1(1)，手算概率见下
#   L1D1=5/6, L2D1=1/6; L1={a:2,b:2,x:1}/5; L2={ab:1}/1; D1={1:4,2:2}/6
#   P(a1)=P(b1)=2/9;  P(a2)=P(ab1)=P(b2)=P(x1)=1/9
SMALL_CORPUS = ["a1", "a2", "b1", "b2", "x1", "ab1"]


def _sha(path: str) -> str:
    """文件 SHA-256。"""
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def brute_force(model: T.PCFGModel) -> List[Tuple[float, str]]:
    """暴力穷举模型可生成的**全部**候选，按 (-logP, 口令 ASCII) 排序。"""
    rows: List[Tuple[float, str]] = []
    for s in model.log_struct:
        preterms = P.split_structure(s)
        slots = [sorted(model.log_term[p].items(), key=lambda kv: (-kv[1], kv[0]))
                 for p in preterms]
        # itertools.product 按槽顺序取第一个元素；combo 中每项是 (inst, logp)
        for combo in itertools.product(*slots):
            pw = "".join(inst for inst, _ in combo)
            rows.append((model.logp(pw), pw))
    rows.sort(key=lambda x: (-x[0], x[1]))
    return rows


def main() -> int:
    """跑全部检查并把结果写成 markdown。"""
    tmp = tempfile.mkdtemp(prefix="v0_smoke_")
    rows: List[Tuple[str, str, str, str, bool]] = []

    def add(cid, name, expected, actual, ok):
        rows.append((cid, name, str(expected), str(actual), bool(ok)))

    try:
        # ---------- 构造语料与模型 ----------
        corpus_path = os.path.join(tmp, "train.txt")
        with open(corpus_path, "w", encoding="ascii", newline="\n") as fh:
            fh.write("\n".join(SMALL_CORPUS) + "\n")
        model_dir = os.path.join(tmp, "model")
        cfg = {"version": "V0", "order": "logp_desc_then_password_ascii_asc"}
        model = T.build_model(corpus_path, cfg)
        model.save(model_dir)

        # ---------- S1 概率：手算 vs 模型 ----------
        # 全部 8 个候选都手算一遍（L1D1=5/6, L2D1=1/6; D1={1:4,2:2}/6）
        expected_p = {"a1": 2 / 9, "b1": 2 / 9, "a2": 1 / 9, "ab1": 1 / 9,
                      "b2": 1 / 9, "x1": 1 / 9, "ab2": 1 / 18, "x2": 1 / 18}
        ok = True
        detail = []
        for pw, ep in expected_p.items():
            got = math.exp(model.logp(pw))
            if not math.isclose(got, ep, rel_tol=1e-9, abs_tol=1e-12):
                ok = False
            detail.append("%s:%.6f" % (pw, got))
        add("S1", "概率数值与手算一致",
            "a1=b1=2/9; a2=ab1=b2=x1=1/9; ab2=x2=1/18", " ".join(detail), ok)

        # ---------- S2/S3 排序与无漏项：生成流 vs 暴力穷举 ----------
        brute = brute_force(model)
        gen = G.Generator(model)
        gen_list = [pw for _, pw in gen]
        brute_pws = [pw for _, pw in brute]
        add("S2", "排序：生成流与穷举排序逐条一致", brute_pws, gen_list, gen_list == brute_pws)
        add("S3", "无漏项：生成集合 == 穷举集合", len(brute_pws), len(gen_list),
            sorted(gen_list) == sorted(brute_pws) and len(gen_list) == len(brute_pws))

        # ---------- S4 并列稳定性 ----------
        # 取分数等于 1/9 的那一组（按模型 logp 判定）
        target = model.logp("a2")
        tie = [pw for sc, pw in brute if sc == target]
        tie_expected = sorted(tie)
        add("S4", "并列项按口令 ASCII 升序", tie_expected, tie, tie == tie_expected)

        # ---------- S5 同配置两次运行逐字节一致 ----------
        out1 = os.path.join(tmp, "run1.txt")
        out2 = os.path.join(tmp, "run2.txt")
        G.run(model_dir, out1, limit=10_000, work_dir=os.path.join(tmp, "w1"),
              resume=False, checkpoint_every=100)
        G.run(model_dir, out2, limit=10_000, work_dir=os.path.join(tmp, "w2"),
              resume=False, checkpoint_every=100)
        add("S5", "同配置两次运行 SHA-256 一致", _sha(out1), _sha(out2), _sha(out1) == _sha(out2))

        # ---------- S6 断点续跑逐字节一致 ----------
        n_total = len(brute_pws)
        out_full = os.path.join(tmp, "full.txt")
        G.run(model_dir, out_full, limit=n_total, work_dir=os.path.join(tmp, "wf"),
              resume=False, checkpoint_every=n_total)
        # 模拟中断：先产出前 k 条并写文件，存快照，然后调 run(resume=True) 续完
        k = 3
        out_part = os.path.join(tmp, "part.txt")
        work = os.path.join(tmp, "wp")
        os.makedirs(work, exist_ok=True)
        g2 = G.Generator(model, limit=n_total)
        first = []
        for i, (sc, pw) in enumerate(g2):
            first.append(pw)
            if len(first) >= k:
                break
        with open(out_part, "wb") as fh:
            fh.write(("".join(p + "\n" for p in first)).encode("ascii"))
        snap = g2.snapshot()
        snap["out_bytes"] = os.path.getsize(out_part)
        with open(os.path.join(work, "state.pkl"), "wb") as fh:
            pickle.dump(snap, fh, protocol=4)
        G.run(model_dir, out_part, limit=n_total, work_dir=work, resume=True)
        add("S6", "断点续跑与一次跑完 SHA-256 一致", _sha(out_full), _sha(out_part),
            _sha(out_full) == _sha(out_part))

        # ---------- S7 输出格式 ----------
        raw = open(out_full, "rb").read()
        add("S7", "输出格式：无 CR、每行 LF、末行有 LF",
            "CR=0, ends_with_LF=True", "CR=%d, ends_with_LF=%s" % (
                raw.count(b"\r"), raw.endswith(b"\n")),
            raw.count(b"\r") == 0 and raw.endswith(b"\n"))

        # ---------- S8 score.py：第 1 条命中计 1 次，重复不重复计 ----------
        # 用生成流自身当猜测文件、把 6 条候选全部当测试集：全部命中 6 条
        sdir = os.path.join(tmp, "tests")
        os.makedirs(sdir, exist_ok=True)
        for site in S.SITES:
            with open(os.path.join(sdir, "test_%s.txt" % site), "w", encoding="ascii",
                      newline="\n") as fh:
                fh.write(("\n".join(brute_pws) + "\n") if site == "rockyou" else "")
        res = S.score_guess_file(out_full, sdir)
        got_hits = res["sites"]["rockyou"]["n_hits"]
        add("S8", "计分：测试集全命中时 hits=候选数", len(brute_pws), got_hits,
            got_hits == len(brute_pws))

        # ---------- A 组：A 的人工联调夹具 ----------
        fx_train = os.path.join(FIXTURE_DIR, "train_rockyou.txt")
        if os.path.exists(fx_train):
            with open(fx_train, "rb") as fh:
                lines = [P.decode_line(x) for x in fh]
            lines = [x for x in lines if x is not None]
            add("A1", "夹具 train_rockyou：6 行、重复行保留",
                "6 行且 '123456' 出现 2 次",
                "行数=%d, '123456'x%d" % (len(lines), lines.count("123456")),
                len(lines) == 6 and lines.count("123456") == 2)
            add("A2", "夹具：内部空格保留", "'hello world' 存在", "'hello world' in 列表=%s" % (
                "hello world" in lines), "hello world" in lines)

            fx_bad = os.path.join(FIXTURE_DIR, "bad_test_fail.txt")
            with open(fx_bad, "rb") as fh:
                bad_lines = [x for x in fh]
            # 逐行判定：非 ASCII 的 decode 为 None；长度越界与非法字符由 valid 判
            def verdict(raw: bytes):
                pw = P.decode_line(raw)
                if pw is None:
                    return "非法(解码失败)"
                return "合法" if P.valid(pw) else "非法(valid=False)"
            got = [verdict(x) for x in bad_lines]
            # 夹具顺序：dup_case, dup_case, " leading_space", "trailing_space ",
            #           中文非法字符, "a"*35
            exp_ok = (len(got) == 6
                      and all(got[i].startswith("合法") for i in range(4))
                      and got[4].startswith("非法")
                      and got[5].startswith("非法"))
            add("A3", "夹具 bad_test_fail：前导/尾随空格合法，非 ASCII/超长非法",
                "合法,合法,合法,合法,非法,非法", ",".join(got), exp_ok)
        else:
            add("A1", "A 夹具存在", "taskA/fixtures/data/train_rockyou.txt", "未找到", False)

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # ---------- 写 markdown ----------
    lines_md = [
        "# V0 冒烟与人工小语法检查（results/v0_smoke_check.md）",
        "",
        "本文件由 `src/baseline/smoke_check.py` 自动生成；样例为自造小语料 + A 岗人工联调夹具。",
        "全部检查项通过与否见下表（供 C 复核）。",
        "",
        "| 样例编号 | 检查项 | 预期结果 | 实际结果 | 通过 |",
        "|---|---|---|---|---|",
    ]
    for cid, name, exp, act, ok in rows:
        lines_md.append("| %s | %s | %s | %s | %s |" % (
            cid, name, str(exp).replace("|", "/"), str(act).replace("|", "/"),
            "PASS" if ok else "FAIL"))
    all_pass = all(r[4] for r in rows)
    lines_md.append("")
    lines_md.append("**总判定：%s**（%d/%d 通过）" % (
        "PASS" if all_pass else "FAIL", sum(1 for r in rows if r[4]), len(rows)))
    os.makedirs(os.path.dirname(OUT_MD), exist_ok=True)
    with open(OUT_MD, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines_md) + "\n")

    for cid, name, exp, act, ok in rows:
        print("%-3s %-4s %s" % (cid, "PASS" if ok else "FAIL", name))
    print("written:", OUT_MD)
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
