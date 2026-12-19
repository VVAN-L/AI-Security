# taskB 离线评测（V0 vs V4）

入口为 `taskC/src/compare.py`，只读取已有最终候选文件进行计分，不训练模型或生成候选。
测试数据来自 `taskB/data`。

准备一个候选目录，包含以下两个文件（V4 候选由 `build_v4.py` 生成，不进 git）：

```text
V4_rockyou.txt
V4_000webhost.txt
```

在仓库根目录运行：

```powershell
python taskC/src/compare.py --guesses "D:/candidate_files" --versions V0 V4 --out taskC/results/v4_eval_v0v4
```

- 预算：100 万、1000 万、1 亿；V0 与 V4 各 8 场景 × 3 档 = 48 行。
- V0：候选目录没有 `V0_rockyou.txt` / `V0_000webhost.txt` 时，先核验六份 taskB 数据与
  `taskB/results/v0_data_manifest.csv` 的哈希，全部一致后复用 `taskB/results/v0_scores.csv` 的 24 条
  基线成绩；数据不一致则拒绝复用。audit.json 记录基线来源及成绩文件哈希。
- V4：需要提供 `V4_rockyou.txt`、`V4_000webhost.txt`。
- 程序先核验六份数据的合法性、测试唯一性及训练测试隔离，记录哈希及与 taskB 原台账是否一致。
  每个候选文件只扫描一次，同时评测四测试集；重复与非法行均占次数，同一测试口令只命中一次。
  不会把口令明文写进结果报告。
- 结果写入 `--out` 指定目录，包含 `scores.csv`、`summary.json`、`comparison.csv`、`audit.json`、
  `V4_rockyou_scan.json`、`V4_000webhost_scan.json` 与 `COMPLETE.json`。候选不足预算时标为
  `under_budget`，汇总均值留空，不推断候选空间已经穷尽。scan.json 记录实际行数、非法行数、文件
  哈希、扫描耗时和首次命中位置。仅 `COMPLETE.json` 存在时视为本轮全部完成。
- 评测器不能仅凭候选文本证明训练数据来源，audit.json 中 `training_provenance` 固定为
  `not_verified`；后续检查仍需对应模型与训练日志（V4 的 ruleset 在 `taskC/models/v4/`）。
- 程序只依赖 Python 标准库。可用
  `python -m unittest discover -s taskC/src -p test_compare.py -v` 复核计分边界。
