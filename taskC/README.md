# taskC：V4 优化（pcfg_cracker 完整 PCFG 实现）

本目录是本组 C 岗（改进方法）的最终交付：**V4 = 开源 `lakiw/pcfg_cracker` 的完整 PCFG 实现，
用 `taskB/data` 的两个训练文件重新训练，并做 valid/去重/P0 训练词表过滤**。

八场景均值（taskB，`taskC/results/v4_eval_v0v4/`）：

| 版本 | @1e6 | @1e7 | @1e8 |
|---|---:|---:|---:|
| V0（标准 PCFG，taskB 基线） | 2.2855 | 6.5716 | 12.0115 |
| **V4** | **3.3155** | **9.1708** | **17.5254** |
| 差值 | +1.03 | +2.60 | +5.51 |

（7/8 场景为正；`RY→000webhost` 场景 2 为负，详见 `docs/v4_results.md` §3。）

详细的方法、逐场景表、coverage holdout 调参、局限与复现步骤见 **[docs/v4_results.md](docs/v4_results.md)**。
V1–V3 是中间探索（增益不理想，不进入最终提交，只在 `config/experiment_registry.md` 留有过程记录）。

V4 的三个消融（事后分析，用于解释增益来源）：
`V4-nofilter` @1e7 9.0643、`V4-omen-off` @1e7 7.0806、`V4-nomultiword` @1e7 9.0950（V4 为 9.1708）；
详见 `docs/v4_results.md` §9。

## 目录

| 路径 | 内容 |
|---|---|
| `docs/v4_results.md` | **优化内容说明报告**（方法 / 结果 / 逐场景 / holdout / 局限 / 复现 / 来源） |
| `docs/taskB_evaluation.md` | 评测器 `compare.py` 的用法与口径（只比较 V0 与 V4） |
| `models/v4/our_rockyou/`、`our_000webhost/` | V4 模型（pcfg_cracker ruleset；19.1MB + 37.2MB） |
| `results/v4_eval_v0v4/` | compare.py 输出（scores.csv / summary.json / comparison.csv / audit.json / scan.json） |
| `results/v4_handoff/scores.csv` | 给 D 的交接表（`version, config_hash, train_site, test_site, scenario_id, budget, actual_guesses, hits, status, success_rate`） |
| `results/v4_resources.csv` | 资源记录（训练/生成耗时、重复率、过滤量等） |
| `results/v4_ablation_eval/`、`results/v4_ablation_scores.csv` | V4 三个消融的评测结果（120 行交接表） |
| `src/compare.py`、`src/test_compare.py` | 评测器（`--versions V0 V4`）与单测 |
| `src/v4_pipeline.py` | V4 训练+生成驱动（调用 pcfg_cracker 的 trainer/guesser） |
| `src/build_v4.py` | V4 候选后处理（空行→valid→去重→P0 训练词表过滤） |
| `src/v4_ablation.py` | 消融驱动（nofilter / omen-off / nomultiword） |
| `src/patches/pcfg_cracker_keypress_eof.patch` | 对上游的唯一改动（非交互运行时的 EOF 处理） |
| `src/patches/pcfg_cracker_nomultiword.patch` | 消融用：关闭多词切分的补丁 |
| `config/v4_config.json` | V4 配置（config_hash `3669a4542477741c`） |
| `config/experiment_registry.md` | 实验登记（含 V1–V3 过程记录） |

## 复现

上游代码不 vendored，请先获取并打补丁（见 `docs/v4_results.md` §7 的完整命令）：

```powershell
git clone https://github.com/lakiw/pcfg_cracker .local/pcfg_cracker
# 在 .local/pcfg_cracker 内: git apply taskC/src/patches/pcfg_cracker_keypress_eof.patch
python taskC/src/v4_pipeline.py train --site rockyou
python taskC/src/v4_pipeline.py guess --site rockyou --limit 120000000 --out .local/v4/raw_rockyou_120000000.txt
python taskC/src/build_v4.py --raw .local/v4/raw_rockyou_120000000.txt --out .local/v2b/merged/V4_rockyou.txt
python taskC/src/compare.py --guesses .local/v2b/merged --versions V0 V4 --out taskC/results/v4_eval_v0v4
```

**候选文件不进 git**：`V4_rockyou.txt`（113,375,023 行，941.7MB）和 `V4_000webhost.txt`
（115,848,118 行，1096.5MB）是评测的输入序列，单文件超过 GitHub 的 100MB 限制；复算时用
`compare.py` 对本地这两份文件重跑即可（重跑会得到与 `results/v4_eval_v0v4/` 相同的结果）。

## 给 D 的交接

- 计分：`results/v4_handoff/scores.csv`（48 行 = 2 版本 × 8 场景 × 3 预算）。
  `scenario_id` 按分工表的 1–8 编号；`config_hash`：V0=`dd55a14cbc7ecb07`、V4=`3669a4542477741c`。
- 资源：`results/v4_resources.csv`（每训练来源一行）。
- 口径：预算 = 候选文件的行数；重复/非法行占次数；同一测试口令最多命中一次；成功率 = 不同命中数 ÷ 100000 × 100%。
- 数据哈希、评测审计在 `results/v4_eval_v0v4/audit.json`。

## 说明

- 训练只用 `taskB/data` 的两个训练文件；coverage 用训练集内部 holdout 选择（0.6 最优，与开源默认一致）；
  测试集只用于最终计分。
- P0 训练词表过滤依赖作业协议 `train ∩ test = ∅`，报告中须明示，不是通用攻击技术提升。
- 许可证：`pcfg_cracker` 仓库无独立 LICENSE 文件，`pcfg_guesser.py` 文件头为 MIT 风格许可声明；
  来源版本见 `config/v4_config.json`。
