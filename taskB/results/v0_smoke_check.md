# V0 冒烟与人工小语法检查（results/v0_smoke_check.md）

本文件由 `src/baseline/smoke_check.py` 自动生成；样例为自造小语料 + A 岗人工联调夹具。
全部检查项通过与否见下表（供 C 复核）。

| 样例编号 | 检查项 | 预期结果 | 实际结果 | 通过 |
|---|---|---|---|---|
| S1 | 概率数值与手算一致 | a1=b1=2/9; a2=ab1=b2=x1=1/9; ab2=x2=1/18 | a1:0.222222 b1:0.222222 a2:0.111111 ab1:0.111111 b2:0.111111 x1:0.111111 ab2:0.055556 x2:0.055556 | PASS |
| S2 | 排序：生成流与穷举排序逐条一致 | ['a1', 'b1', 'a2', 'ab1', 'b2', 'x1', 'ab2', 'x2'] | ['a1', 'b1', 'a2', 'ab1', 'b2', 'x1', 'ab2', 'x2'] | PASS |
| S3 | 无漏项：生成集合 == 穷举集合 | 8 | 8 | PASS |
| S4 | 并列项按口令 ASCII 升序 | ['a2', 'ab1', 'b2', 'x1'] | ['a2', 'ab1', 'b2', 'x1'] | PASS |
| S5 | 同配置两次运行 SHA-256 一致 | cfac1bb979b937ddcc922e70c14e2601062533548e7f7183ecdf1ccfe1eb62d9 | cfac1bb979b937ddcc922e70c14e2601062533548e7f7183ecdf1ccfe1eb62d9 | PASS |
| S6 | 断点续跑与一次跑完 SHA-256 一致 | cfac1bb979b937ddcc922e70c14e2601062533548e7f7183ecdf1ccfe1eb62d9 | cfac1bb979b937ddcc922e70c14e2601062533548e7f7183ecdf1ccfe1eb62d9 | PASS |
| S7 | 输出格式：无 CR、每行 LF、末行有 LF | CR=0, ends_with_LF=True | CR=0, ends_with_LF=True | PASS |
| S8 | 计分：测试集全命中时 hits=候选数 | 8 | 8 | PASS |
| A1 | 夹具 train_rockyou：6 行、重复行保留 | 6 行且 '123456' 出现 2 次 | 行数=6, '123456'x2 | PASS |
| A2 | 夹具：内部空格保留 | 'hello world' 存在 | 'hello world' in 列表=True | PASS |
| A3 | 夹具 bad_test_fail：前导/尾随空格合法，非 ASCII/超长非法 | 合法,合法,合法,合法,非法,非法 | 合法,合法,合法,合法,非法(解码失败),非法(valid=False) | PASS |

**总判定：PASS**（11/11 通过）
