# taskB｜V0 基线（标准 PCFG）

本目录是 B 岗（V0 基线与复现）的交付目录，对应 `方案与分工/分工.md` 的 B 岗条目。
V0 是**自研**的标准 PCFG：按连续字母/数字/符号段切分，统计结构概率 Σ1 与字段条件
概率 Σ2，按 `logP = logP(structure) + Σ logP(inst)` 全局降序生成，惰性枚举、流式输出、
支持断点恢复。未复用任何第三方实现。

## 目录

| 路径 | 内容 |
|---|---|
| `data/` | **V0 实验所用的六份数据**（按课件 p3–p4 生成）+ `data/README.md`（来源与口径说明，含为什么不用 taskA 数据的详细对照） |
| `config/v0_default.json` | V0 冻结配置（类别定义、长度、排序规则、预算等） |
| `src/prep_data.py` | 按课件 p3–p4 从 MAYA 原始 pickle 生成六份数据 + 台账 |
| `src/baseline/parse.py` | 口令切分、结构串、合法性、按字节读语料 |
| `src/baseline/train.py` | 统计 Σ1/Σ2，PCFGModel 存取、`logp()`、可达候选数估计 |
| `src/baseline/generate.py` | 惰性全局降序枚举、流式写盘、断点恢复 |
| `src/baseline/score.py` | B 自用的单遍四测试集命中计数（D 的评测口径为准） |
| `src/baseline/smoke_check.py` | 人工小语法穷举 + A 岗夹具检查，生成 `results/v0_smoke_check.md` |
| `docs/v0_reproduction.md` | 环境、依赖、复现步骤、预期输出、常见失败判定 |
| `docs/refs/` | 参考材料（PCFG 原文获取情况见复现说明） |
| `results/v0_smoke_check.md` | 检查项 / 预期 / 实际 / 通过 |
| `results/v0_data_manifest.csv` | 六份输入数据的行数/不同数/哈希及原始 pickle 来源哈希 |
| `results/v0_scores.csv` | 2 训练来源 × 4 测试集 × 3 档 = 24 行计分记录（交 D） |
| `results/v0_resources.csv` | 两训练来源各一行的资源记录 |

## 运行环境

- Python 3.12.10（仅标准库：json / math / heapq / argparse / hashlib / pickle 等）
- 入口脚本都在 `src/baseline/` 下，直接以脚本方式运行（同目录 import）

## 复现命令（大致）

```bash
cd taskB
python src/prep_data.py --raw ../.local/raw --out data --manifest results/v0_data_manifest.csv
python src/baseline/smoke_check.py                    # 人工小语法 + 夹具检查
python src/baseline/train.py  --train data/train_rockyou.txt \
                              --config config/v0_default.json --out ../.local/models/pcfg_rockyou
python src/baseline/generate.py --model ../.local/models/pcfg_rockyou \
                              --out ../.local/guesses/v0_rockyou.txt --max 100000000
python src/baseline/score.py  --guesses ../.local/guesses/v0_rockyou.txt \
                              --tests data --curve
```

数据来源、生成口径以及“为什么用本目录这份而不是 `taskA/` 那份”的完整说明见 [`data/README.md`](data/README.md)。
原始 pickle（约 700 MB）与模型/猜测流在 `.local/`（已 gitignore，不入库）。
