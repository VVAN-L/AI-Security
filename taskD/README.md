# taskD｜D 岗交付：评测、图表与提交检查

本目录是 D 岗（评测、图表与提交检查）最终交付，对应课件第 3–8 页与 `方案与分工/分工.md` D 岗要求。

## 1. 目录结构与文件用途

```text
taskD/
├─ README.md                          # 检查入口（结构、用途、验收、复现、缺项、ZIP/邮件、检查清单）
├─ config/
│  └─ scene_map.csv                   # 8 场景 ↔ 训练/测试来源、同站标记、分母 100000
├─ docs/
│  ├─ evaluation_protocol.md          # 评测口径：数据基准、版本配置、8 场景、预算、命中口径、公式、排名、NA、资源口径、CSV 表头
│  ├─ evaluation_report.md            # 「评测设置与结果汇总」正文：结果表、均值、图表、同站/跨站分析、V0/V4 结论、资源摘要
│  └─ ppt_d_content.md               # D 岗 4 页汇报 PPT 文案与完整讲稿
├─ src/
│  ├─ scoring_acceptance.py           # 五类计分人工样例 + 手算抽查，生成 scoring_acceptance.md
│  ├─ summarize_scores.py             # 读取 B/C 来源表 → 校验 → scores.csv / means.csv
│  ├─ summarize_resources.py          # 合并 B/C 资源表 → resources.csv
│  └─ plot_figures.py                 # 仅读 results CSV → 4 张图并逐点核对
└─ results/
   ├─ scores.csv                      # 48 行：V0/V4 × 8 场景 × 3 档（含 success_rate、guess_file_hash、status）
   ├─ means.csv                       # 18 行：八场景/同站/跨站均值与 delta_vs_v0_pp
   ├─ resources.csv                   # 4 行：V0/V4 × RockYou/000webhost 模型级资源
   ├─ scoring_acceptance.md           # 计分验收与手算记录（25/25 PASS）
   └─ figures/
      ├─ fig1_scene_curves_V0.png     # 图1 V0 八场景三档成功率曲线
      ├─ fig1_scene_curves_V4.png     # 图1 V4 八场景三档成功率曲线
      ├─ fig2_same_vs_cross.png       # 图2 同站 vs 跨站均值对比
      └─ fig3_V0_vs_V4.png            # 图3 V0 vs V4 版本对比（八场景/同站/跨站 + Δ）
```

## 2. 分工对应与验收状态

| 分工 D 要求 | 文件 | 状态 |
|---|---|---|
| 计分说明：8 场景映射、分母、三档预算、命中口径、均值公式、排名、NA、CSV 表头 | `docs/evaluation_protocol.md`、`config/scene_map.csv` | 完成 |
| 人工样本验收：首条命中、重复占次数、同一口令只计一次、档位边界、输入提前结束；手算抽查 | `src/scoring_acceptance.py`、`results/scoring_acceptance.md` | 完成（25/25 PASS） |
| 汇总与校验：计数转成功率、分组均值、缺档校验、V0 两表一致、单调、重复、预算边界 | `src/summarize_scores.py`、`results/scores.csv`、`results/means.csv` | 完成（全部 PASS） |
| 资源账单：统一单位/字段，每版本+配置+训练来源一行，缺失标 NA 并说明 | `src/summarize_resources.py`、`results/resources.csv` | 完成（4 行） |
| 输出场景表、曲线、同站/跨站、V0 vs V4 版本对比图 | `src/plot_figures.py`、`results/figures/` | 完成（4 张图，87 点核对 PASS） |
| 「评测设置与结果汇总」正文、PPT 页 | `docs/evaluation_report.md`、`docs/ppt_d_content.md` | 完成 |
| 本岗验收：48 条计分记录、可用汇总表重新出图且数字一致 | `scores.csv`、`means.csv`、`figures/` | 完成 |

核心结果（%）：V0 八场景均值 2.2855 / 6.5716 / 12.0115；V4 3.3155 / 9.1708 / 17.5254；V4−V0 +1.0300 / +2.5991 / +5.5139pt。7/8 场景为正，场景 2（RockYou→000webhost）三档为负（−0.041 / −1.037 / −1.275pt）。

## 3. 复现汇总与出图

依赖：Python 3 + matplotlib（中文字体 Microsoft YaHei/SimHei）。只读来源表与 `results/` 下 CSV。

```bash
python taskD/src/summarize_scores.py      # VALIDATION PASS → scores.csv（48 行）、means.csv（18 行）
python taskD/src/summarize_resources.py   # VALIDATION PASS → resources.csv（4 行）
python taskD/src/plot_figures.py          # FIGURE DATA CHECK PASS（87 点）→ results/figures/*.png
python taskD/src/scoring_acceptance.py    # SCORING ACCEPTANCE 25/25 PASS → results/scoring_acceptance.md
```

## 4. 当前缺项与负责人

| 缺项 | 负责人 | 影响 |
|---|---|---|
| 整合报告正文与正式课堂汇报 PPT 未形成 | 组长 | 提交材料整合、课堂汇报 |
| A 数据正文/自检记录仍用试跑口径，与正式实验数据 `taskB/data` 不一致；验收台账未关闭 | A | 数据正确性、方法介绍 |
| `taskB/data/*.txt` 工作区为 CRLF，重跑 `compare.py` 的哈希校验失败 | B | 运行说明与复现 |
| C 运行说明缺环境/依赖章节；V4 资源表部分字段缺失（D 已标 NA） | C | 运行说明与复现、成本分析 |
| 未生成 ZIP、未发送邮件 | 组长 | 提交规范（硬性） |

## 5. 检查清单

| 检查项 | 状态 | 依据 | 缺失影响的课程考核项 |
|---|---|---|---|
| 评测口径与 8 场景映射 | 可提交 | `docs/evaluation_protocol.md`、`config/scene_map.csv` | 实验设置正确性 |
| 八场景三档表（48 条） | 可提交 | `results/scores.csv` | 结果正确性、排名 |
| 八场景/同站/跨站均值与差值 | 可提交 | `results/means.csv`（18 行） | 结果分析 |
| 4 张图（曲线、同站/跨站、版本对比） | 可提交 | `results/figures/`，87 点核对 PASS | 曲线、课堂汇报 |
| 资源记录 | 可提交 | `results/resources.csv`（4 行，NA 已说明） | 成本分析 |
| 计分验收与手算记录 | 可提交 | `results/scoring_acceptance.md`（25/25 PASS） | 计分正确性 |
| 评测设置与结果汇总正文、PPT 页 | 可提交 | `docs/evaluation_report.md`、`docs/ppt_d_content.md` | 结果与分析、课堂汇报 |
| 整合报告正文 + 正式 PPT 成品 | 还缺（组长） | 仓库无整合稿/`.pptx` | 提交材料、课堂汇报 |
| A 数据正文与台账口径统一 | 还缺（A） | `taskA` 仍试跑口径/pending | 数据正确性、提交材料 |
| `taskB/data` 恢复 LF | 还缺（B） | 当前 CRLF | 运行说明与复现 |
| C 环境/依赖说明 | 还缺（C） | `taskC` 文档 | 运行说明与复现 |
| ZIP 与邮件 | 还缺（组长） | 仓库无 ZIP | 提交规范（硬性） |

**结论**：D 岗负责的评测口径、48 条计分表、均值、图表、资源记录、正文/PPT 文案与提交清单均已完成，可直接提交或被组长合稿；剩余缺项集中在整合报告/PPT、A/B/C 少量文档/复现事项与组长 ZIP/邮件。
