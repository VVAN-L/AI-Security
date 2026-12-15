"""parse.py —— 口令切分、结构串与语料读写（V0 标准 PCFG 的公共底座）。

本文件被 train.py / generate.py / smoke_check.py 调用，不依赖第三方库。
关键概念：
  - 字段（segment）：按字符类别切出的连续段，类别为 L 字母 / D 数字 / S 其余可打印 ASCII。
  - preterminal：字段的“类别+长度”，如 ``L8``、``D3``、``S1``。
  - 结构串（structure）：口令所有字段的类别与长度拼起来，如 ``password123!`` -> ``L8D3S1``。
  - Σ1 是结构概率表，Σ2 是“给定 preterminal 时字段实例的条件概率表”，二者都在 train.py 统计。

切分是确定性的：字符属于哪一类只由字符本身决定，所以一个字符串到“结构串 + 各字段实例”
是单射。由此可推出 V0 生成的候选不会重复（见 generate.py 顶部说明）。
"""

from __future__ import annotations

from typing import Iterator, List, Tuple

# 课件规定的合法口令范围：长度 1–32，字符为可打印 ASCII（U+0020–U+007E）
MIN_LEN = 1
MAX_LEN = 32
MIN_CHAR = 0x20
MAX_CHAR = 0x7E


def char_class(ch: str) -> str:
    """返回单个字符的类别代号：'L' 字母、'D' 数字、'S' 其他可打印字符。"""
    if ("a" <= ch <= "z") or ("A" <= ch <= "Z"):
        return "L"
    if "0" <= ch <= "9":
        return "D"
    return "S"


def valid(pw: str) -> bool:
    """判断口令是否满足课件口径：长度 1–32，且每个字符都在 U+0020–U+007E。"""
    if not (MIN_LEN <= len(pw) <= MAX_LEN):
        return False
    for ch in pw:
        o = ord(ch)
        if o < MIN_CHAR or o > MAX_CHAR:
            return False
    return True


def segment(pw: str) -> List[Tuple[str, str]]:
    """把口令切成连续同类字段，返回 [(类别, 文本), ...]；空串返回空列表。"""
    if not pw:
        return []
    out: List[Tuple[str, str]] = []
    start = 0
    cur = char_class(pw[0])
    for i in range(1, len(pw)):
        c = char_class(pw[i])
        if c != cur:
            out.append((cur, pw[start:i]))
            cur = c
            start = i
    out.append((cur, pw[start:]))
    return out


def preterminal(cls: str, text: str) -> str:
    """字段的 preterminal 表示，如 ('L', 'password') -> 'L8'。"""
    return "%s%d" % (cls, len(text))


def slot_plan(pw: str) -> List[Tuple[str, str]]:
    """返回口令的 [(preterminal, 实例文本), ...]，供查 Σ2 条件概率表。"""
    return [(preterminal(c, t), t) for c, t in segment(pw)]


def structure_key(parts: List[Tuple[str, str]]) -> str:
    """由切分结果拼出结构串，如 [('L','password'),('D','123')] -> 'L8D3'。"""
    return "".join(preterminal(c, t) for c, t in parts)


def structure_of(pw: str) -> str:
    """口令的结构串；空串返回空字符串。"""
    return structure_key(segment(pw))


def split_structure(structure: str) -> List[str]:
    """把结构串拆回 preterminal 列表，如 'L8D3S1' -> ['L8', 'D3', 'S1']。"""
    out: List[str] = []
    i = 0
    n = len(structure)
    while i < n:
        if structure[i] not in "LDS":
            raise ValueError("非法结构串: %r" % structure)
        j = i + 1
        while j < n and structure[j].isdigit():
            j += 1
        if j == i + 1:
            raise ValueError("结构串缺少长度: %r" % structure)
        out.append(structure[i:j])
        i = j
    return out


def decode_line(raw: bytes) -> str | None:
    """把一行原始字节解成口令；非法行返回 None（供直接校验时用）。

    只去掉行尾的 CR/LF，不做 strip：首尾普通空格属于合法字符，必须保留。
    非 ASCII 字节按解码失败处理（返回 None），不静默替换。
    """
    line = raw.rstrip(b"\r\n")
    try:
        pw = line.decode("ascii")
    except UnicodeDecodeError:
        return None
    return pw


def iter_passwords(path: str, limit: int | None = None) -> Iterator[str]:
    """按行读取口令语料（二进制读，逐条做合法性与字符解码检查）。

    规则：
      - 只剥掉行尾的 CR/LF，保留大小写与首尾空格（不 strip）；
      - 保留重复行（训练需要按出现频次计权）；
      - 非法行（非 ASCII、长度越界、空行）跳过并在下游统计里体现。
    参数 limit 仅用于抽样查看，正式训练传 None。
    """
    with open(path, "rb") as fh:
        n = 0
        for raw in fh:
            pw = decode_line(raw)
            if pw is None or not valid(pw):
                continue
            yield pw
            n += 1
            if limit is not None and n >= limit:
                return


def main(argv: List[str] | None = None) -> int:
    """命令行入口：查看一份语料的结构分布与重复率（自查用）。"""
    import argparse
    from collections import Counter

    ap = argparse.ArgumentParser(description="查看口令语料的结构分布")
    ap.add_argument("--input", required=True, help="语料文件路径（每行一个口令）")
    ap.add_argument("--limit", type=int, default=None, help="只读前 N 行")
    ap.add_argument("--top", type=int, default=10, help="打印前 K 个结构")
    args = ap.parse_args(argv)

    total = 0
    bad = 0
    struct = Counter()
    distinct = set()
    with open(args.input, "rb") as fh:
        for i, raw in enumerate(fh):
            if args.limit is not None and i >= args.limit:
                break
            total += 1
            pw = decode_line(raw)
            if pw is None or not valid(pw):
                bad += 1
                continue
            struct[structure_of(pw)] += 1
            distinct.add(pw)
    print("总行数=%d 合法=%d 非法=%d 不同口令=%d" % (total, total - bad, bad, len(distinct)))
    if total:
        dup = total - len(distinct)
        print("重复行=%d 重复率=%.2f%%" % (dup, 100.0 * dup / total))
    for s, c in struct.most_common(args.top):
        print("  %-16s %d" % (s, c))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
