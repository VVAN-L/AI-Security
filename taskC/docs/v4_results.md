# V4 优化说明（pcfg_cracker 完整 PCFG 实现）

2026-12-19。数据口径 `taskB/data`；评测器 `taskC/src/compare.py`。

## 1. 一句话结论

用开源 `lakiw/pcfg_cracker` 的**完整 PCFG 实现**（multiword 切分 / OMEN 字符 n-gram / 大小写 mask /
键盘走位 / 年份 / context-leet）在**我们的两个训练文件**上重训，并沿用 P0 训练词表过滤，得到 V4。
V0 → V4 的八场景均值：**@1e6 2.2855 → 3.3155（+1.03pt）、@1e7 6.5716 → 9.1708（+2.60pt）、
@1e8 12.0115 → 17.5254（+5.51pt）**。7/8 场景为正，`RY→000webhost`（场景 2）为负（见 §3）。

## 2. 方法

### 2.1 与 V0 的关系

V4 不是"V0 + 小补丁"，而是**换用一个更完整的 PCFG 实现**：V0 是我们自研的 L/D/S 三段式 PCFG；
V4 的解析模型还有键盘段、年份段、context 段、大小写 mask、multiword 切分，以及 OMEN（字符 n-gram）
兜底候选。两者的结构集合不同，因此 V4 与 V0 的对比是"实现完备度"的对比（V0 仍是基线）。

### 2.2 具体做法

1. 下载 `lakiw/pcfg_cracker` 源码（master，2026-12-19；`trainer` **4.7**、`guesser` **4.8**）。
   **没有使用**它自带的 `Rules/Default`（那是别人的 100 万 RockYou 训练结果，既不是我们的训练文件，
   也可能与我们的测试集重叠）。只用代码，ruleset 用我们的数据从零训练。
2. 训练两个 ruleset（`trainer.py` 发布默认参数，未改）：
   - `our_rockyou` ← `taskB/data/train_rockyou.txt`
   - `our_000webhost` ← `taskB/data/train_000webhost.txt`
   - 参数：coverage=**0.6**、ngram=4、alphabet=100、encoding=ascii
   - multiword 检测默认由训练数据自身学习（不需要额外词典文件）
3. 生成（`pcfg_guesser.py` 默认 `true_prob_order`，不加 `--skip_brute`，即含 OMEN 候选）：
   每个模型 **1.2 亿**条原始猜测（够过滤后覆盖 1 亿预算）。
4. 后处理（`taskC/src/build_v4.py`，顺序固定）：
   1. 去掉 guesser 开头的空行；
   2. 只保留 `1 <= len <= 32` 且全为可打印 ASCII（32..126）；
   3. 去重（保留第一次出现的；guesser 自身会产生约 3–5% 重复）；
   4. **P0 训练词表过滤**：删掉 `train_rockyou ∪ train_000webhost`（1,588,699 条）。
      —— 这利用了作业协议性质 `train ∩ test = ∅`，**不是通用的口令攻击提升**，报告中须明示。
5. 最终候选序列（不在 git，见 §6）：`V4_rockyou.txt` 113,375,023 行、`V4_000webhost.txt` 115,848,118 行。

### 2.3 对上游的唯一改动

`lib_guesser/cracking_session.py` 的 `keypress()` 中 `input()` 加 `try/except EOFError`：非交互
（stdout/stdin 重定向）时原版会因状态线程 EOF 而退出（只生成约 1,875 条）。补丁见
`taskC/src/patches/pcfg_cracker_keypress_eof.patch`。其余代码未改。

### 2.4 参数选择

coverage=0.6 是开源默认值；**没有**按测试集调过。我们另做了训练集内部 90/10 holdout 的 coverage 扫描
（§5），0.6 在 @1e6/@1e7 都是最优，因此保持 0.6。

## 3. 结果（taskB 8 场景 × 3 档，V0 vs V4）

| 版本 | @1e6 | @1e7 | @1e8 |
|---|---:|---:|---:|
| V0（标准 PCFG） | 2.2855 | 6.5716 | 12.0115 |
| **V4（pcfg_cracker，我们数据）** | **3.3155** | **9.1708** | **17.5254** |
| 差值 | +1.03 | +2.60 | +5.51 |

逐场景（V0 → V4）：

| 场景 | 训练→测试 | @1e6 | @1e7 |
|---:|---|---|---|
| 1 | RY→RY | 3.337→4.801 (+1.464) | 11.498→15.969 (+4.471) |
| 2 | RY→000webhost | 1.698→1.657 (**−0.041**) | 6.019→4.982 (**−1.037**) |
| 3 | RY→Taobao | 0.531→1.169 (+0.638) | 1.525→3.752 (+2.227) |
| 4 | RY→Libero | 4.991→8.554 (+3.563) | 10.204→16.605 (+6.401) |
| 5 | 000webhost→RY | 1.546→2.154 (+0.608) | 5.583→7.575 (+1.992) |
| 6 | 000webhost→000webhost | 2.613→3.066 (+0.453) | 7.398→7.502 (+0.104) |
| 7 | 000webhost→Taobao | 0.555→0.768 (+0.213) | 1.660→2.542 (+0.882) |
| 8 | 000webhost→Libero | 3.013→4.355 (+1.342) | 8.686→14.439 (+5.753) |

⚠️ **场景 2（RY→000webhost）是负的**（@1e6 −0.04、@1e7 −1.04），其余 7/8 为正；
均值提升不应掩盖这个代价。

## 4. 中间探索（V1–V3，不进入最终提交）

V1（轻量规则源，@1e7 +0.19pt）、V2（0.5B LLM，@1e7 +0.04pt 且 @1e6 为负）、V3（训练词表过滤，
@1e7 +0.09pt）的增益均不理想；它们只作为过程记录留在 `config/experiment_registry.md`，代码/模型/结果
不提交。最终只保留 V4。

## 5. coverage 的 holdout 调参（不用 test）

`coverage` 是 trainer 参数（`markov_instances = n/coverage − n`，即给语法加一个 `M` 基结构的计数；
1.0 关闭 OMEN）。切分：`blake2b(pw)[0] % 10 == 0` 划 val（重复串不跨两侧）；`fit_rockyou` 899,480 行 /
`val_rockyou` 71,822 distinct；`fit_000webhost` 899,079 行 / `val_000webhost` 90,677 distinct。
对 coverage ∈ {0.3…1.0} × 2 个训练源重训、生成 12M 原始猜测（约 1e7 唯一），在 4 个留出集上计算
（2 模型 × 2 val 集：同站 2 + 跨站 2）：

| coverage | @1e6 均值 | @1e7 均值 |
|---:|---:|---:|
| 0.3 | 7.787% | 17.124% |
| 0.4 | 8.224% | 17.229% |
| 0.5 | 8.625% | 17.588% |
| **0.6** | **8.774%** | **17.912%** |
| 0.7 | 8.774% | 17.301% |
| 0.8 | 8.616% | 17.301% |
| 0.9 | 8.438% | 16.426% |
| 1.0（关 OMEN） | 8.294% | 15.166% |

**结论**：0.6 在两个预算都是最优（与开源默认一致）→ V4 保持 0.6。对照组 cov=1.0 @1e7 掉 2.75pt，
说明 **OMEN/Markov 是 V4 增益的主要来源之一**。

⚠️ caveat：留出集是从训练文件里随机留出的 10% distinct（同分布、偏常见口令），比官方 test 容易得多
（holdout RY→RY @1e6 17.09% vs 官方 test 4.80%）。**绝对数值不能当测试分**，只用于比较不同 coverage 的
相对优劣。

## 9. V4 消融（2026-12-21，事后分析，不参与选参）

为解释 V4 的增益来源，做了三个"只改一处"的消融；其余设置与 V4 完全相同（taskB 两个训练文件、
coverage=0.6（除 omen-off）、1.2 亿原始猜测、valid→去重→P0 过滤（除 nofilter））。三个消融都是**事后**
做的，只用于分析，不用于 V4 的参数选择（V4 的 coverage 由 §5 的 holdout 选定）。

| 版本 | 唯一改动 | @1e6 | @1e7 | @1e8 |
|---|---:|---:|---:|---:|
| V4 | — | 3.3155 | 9.1708 | 17.5254 |
| V4-nofilter | `build_v4.py --no-filter`（跳过 P0 训练词表过滤） | 2.7816 | 9.0643 | 17.5056 |
| V4-omen-off | trainer `coverage=1.0`（不加 OMEN 的 M 基结构） | 2.9570 | 7.0806 | 12.7931 |
| V4-nomultiword | 关闭训练期 multiword 切分 | 3.2459 | 9.0950 | 17.4635 |

- **OMEN 贡献最大**：关闭后 @1e7 **−2.09pt**、@1e8 −4.73pt（与 §5 holdout 上看到的 −2.75pt 方向一致）。
- **P0 训练词表过滤**：@1e6 −0.53pt、@1e7 −0.11pt、@1e8 −0.02pt——与 V3 相对 V0 的 +0.51/+0.09/+0.02 基本对称。
- **multiword**：@1e7 −0.08pt、@1e8 −0.06pt（数据里多词口令不算多，贡献小但为正）。
- 粗略归因（@1e7）：V0→V4 共 +2.60pt ≈ OMEN 2.09 + 过滤 0.11 + multiword 0.08 + 其余
  （keyboard / year / context / 大小写 mask / grammar 等）0.32。
- 候选文件同样不进 git（`.local/v2b/merged/V4-*_{site}.txt`）；评测输出在
  `taskC/results/v4_ablation_eval/`；交接表 `taskC/results/v4_ablation_scores.csv`
  （120 行 = 5 版本 × 8 场景 × 3 档）。
- 复现：`taskC/src/v4_ablation.py --ablation {nofilter,omen-off,nomultiword} --site {rockyou,000webhost}`；
  nomultiword 的补丁见 `src/patches/pcfg_cracker_nomultiword.patch`。

## 6. 交付物与交接

| 路径 | 内容 |
|---|---|
| `taskC/models/v4/our_rockyou/`、`our_000webhost/` | V4 模型（pcfg_cracker ruleset，147 / 140 个文件，19.1 / 37.2 MB） |
| `taskC/results/v4_eval_v0v4/` | compare.py 输出（只含 V0、V4） |
| `taskC/results/v4_handoff/scores.csv` | 给 D 的交接表：`version, config_hash, train_site, test_site, scenario_id, budget, actual_guesses, hits, status, success_rate`（48 行） |
| `taskC/results/v4_resources.csv` | 资源记录（训练 62.4/123.6 s；生成 212/225 s；重复率 4.96%/2.99%；等） |
| `taskC/config/v4_config.json` | V4 配置（config_hash = `3669a4542477741c`） |
| `taskC/src/compare.py`、`test_compare.py` | 评测器与单测（`--versions V0 V4`） |
| `taskC/src/v4_pipeline.py`、`build_v4.py` | 训练/生成驱动、候选后处理 |
| `taskC/src/patches/pcfg_cracker_keypress_eof.patch` | 对上游的唯一改动 |
| `taskC/results/v4_ablation_eval/` | V4 消融的 compare 输出（V0/V4/3 个消融） |
| `taskC/results/v4_ablation_scores.csv` | 消融交接表（120 行 = 5 版本 × 8 场景 × 3 档） |
| `taskC/src/v4_ablation.py`、`patches/pcfg_cracker_nomultiword.patch` | 消融驱动与 multiword 关闭补丁 |

**候选文件（`V4_rockyou.txt` 941.7MB、`V4_000webhost.txt` 1096.5MB）不进 git**：它们是评测的输入
序列（一行一个猜测），单文件 > GitHub 的 100MB 上限。需要复算时用 `compare.py` 对本地这两份文件重跑即可。

## 7. 复现步骤（仓库根目录）

```powershell
git clone https://github.com/lakiw/pcfg_cracker .local/pcfg_cracker
git apply taskC/src/patches/pcfg_cracker_keypress_eof.patch     # 在 .local/pcfg_cracker 目录内执行
python taskC/src/v4_pipeline.py train --site rockyou
python taskC/src/v4_pipeline.py train --site 000webhost
python taskC/src/v4_pipeline.py guess --site rockyou    --limit 120000000 --out .local/v4/raw_rockyou_120000000.txt
python taskC/src/v4_pipeline.py guess --site 000webhost --limit 120000000 --out .local/v4/raw_000webhost_120000000.txt
python taskC/src/build_v4.py --raw .local/v4/raw_rockyou_120000000.txt    --out .local/v2b/merged/V4_rockyou.txt
python taskC/src/build_v4.py --raw .local/v4/raw_000webhost_120000000.txt --out .local/v2b/merged/V4_000webhost.txt
python taskC/src/compare.py --guesses .local/v2b/merged --versions V0 V4 --out taskC/results/v4_eval_v0v4
```

## 8. 来源与许可

- 项目：`https://github.com/lakiw/pcfg_cracker`（master zip，sha256 `84ea7eda…d1d3898`）；
  仓库无独立 LICENSE 文件，`pcfg_guesser.py` 文件头含 MIT 风格许可声明。
- 训练只用了 `taskB/data` 的两个训练文件；测试集仅用于最终计分；coverage 的选择只用训练集内部 holdout。
- 数据哈希与评测审计见 `taskC/results/v4_eval_v0v4/audit.json`。
