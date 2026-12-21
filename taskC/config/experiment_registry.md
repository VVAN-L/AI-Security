# 比较计划

2026-12-15 首次登记。已查阅 V0 成绩，V1 实施配置及哈希尚未冻结。计划交付时间沿用分工中的 W3。各版本固定数据台账、场景映射和计分口径，成本比较需统一环境及计时范围。

|版本|对照|比较因素|预算|
|---|---|---|---|
|V1-main|V0|补充来源的整体影响|三档|
|V1-alpha|V1-main|仅配比变化|100 万、1000 万|
|V1-rule|V1-main|仅规则族变化|100 万、1000 万|

## 2026-12-18 追加：V2（PCFG + LLM-LoRA）

|版本|对照|比较因素|预算|状态|
|---|---|---|---|---|
|V2-main（alpha=0.1）|V1-main / V0|补充源由规则换成 LLM-LoRA（Qwen2.5-0.5B，LoRA r=8，1 epoch，batch 32，无梯度检查点）|三档（先出 1000 万头部）|训练中|

- 训练：两训练来源各自独立 adapter，完整 1,000,000 行、1 epoch，seed 20261106；记录见各 adapter 的 `run.json`。
- 配置变更披露：原 `train` 默认 batch 8 + 梯度检查点；正式训练改为 batch 32 + 关闭梯度检查点（吞吐约 4 倍），并禁用 Hub kernels。语义未变，仅数值路径与资源占用不同。
- 原先 `docs/v2_design.md` 中 20 万原始候选只是探针规模；正式 V2 的 LLM 候选生成量以 `unique_gate`（≥10 万唯一）与头部配额（alpha×1000 万 = 100 万）为准。

## 2026-12-19 追加：V3（PCFG + 训练词表过滤）

|版本|对照|比较因素|预算|状态|
|---|---|---|---|---|
|V3-main|V0|V0 出流过滤训练词表（`train_rockyou ∪ train_000webhost`，1,588,699 条），预算不变、后续候选补位|三档（各 1 亿条）|已完成|

- 评测：`compare.py --guesses .local/v3/merged --versions V0 V3 --out taskC/results/v3_eval`（`compare.py` 的 `--versions` choices 已加 `V3`）
- 结果：@1e6 2.2855→**2.7991**（+0.5136）；@1e7 6.5716→**6.6584**（+0.0868）；@1e8 12.0115→**12.0276**（+0.0161）；**8 场景 × 3 档 24/24 全正**。见 `docs/v3_results.md`
- 已否决的候选改动（负结果）：两词拼接（top-1M 命中 0.78% vs 3.34%）、distinct 去重计数（更差）、D4 数字补全（中性略降）
- 机制说明：本改动利用 `train ∩ test = ∅` 的作业协议性质，报告中须明示，不算通用攻击技术提升

## 2026-12-19 追加：V1 正式结果 + V4（pcfg_cracker 开源实现）

|版本|对照|比较因素|预算|状态|
|---|---|---|---|---|
|V1-main|V0|PCFG + 轻量规则源，α=0.1（预注册）|三档（各 1 亿条）|已完成|
|V4-main|V0 / V3|换用 `lakiw/pcfg_cracker` trainer 4.7 + guesser 4.8，用 `taskB/data` 两个训练文件重训；coverage=0.6 默认；后处理=valid+去重+P0 训练词表过滤|三档|已完成|

- V1（`V1_rockyou.txt` 1e8、`V1_000webhost.txt` 1e8 → `taskC/results/v1b_eval2/`）：
  @1e6 **2.364625**、@1e7 **6.759625**、@1e8 **12.295625**。
- V4（`taskC/results/v4_eval2/`，三档）：@1e6 **3.3155**、@1e7 **9.17075**、@1e8 **17.525375**。
  见 `docs/v4_results.md`。V4 未用测试集调参；覆盖率/generative 参数均为开源实现默认值。
- 问题记录：V1 的 000webhost 合并曾被误停（45.76M/1e8），已用快路径（内存哈希去重）重跑补齐；
  快路径与旧 SQLite 路径前 1e6 行逐行一致（`docs/v3_results.md` 已记）。

## 2026-12-19 追加：V4 的 coverage 内部留出调参（不碰 test）

|版本|对照|比较因素|预算|状态|
|---|---|---|---|---|
|V4-coverage|V4-main（默认 0.6）|trainer 的 `coverage` ∈ {0.3..1.0}；在训练集 90/10 holdout 上选|holdout @1e6/@1e7|已完成|

- 切分：blake2b(pw)[0]%10 划 val（重复串不跨两侧）；fit 899,480/899,079 行；val 71,822/90,677 distinct。
- 结果：coverage=0.6 在 1e6（8.774%）与 1e7（17.912%）**均为最优**，与默认值一致 → V4 保持 0.6；
  cov=1.0（关 OMEN）@1e7 15.166%，说明 OMEN 是主要增益来源。详见 `docs/v4_results.md` §4。
- 注意：holdout val 与训练同分布、比官方 test 容易 → 绝对数值不能当测试分；只用于比较参数的相对优劣。

## 2026-12-21 追加：V4 的事后消融（最终版本，仅用于分析）

|版本|对照|比较因素|预算|状态|
|---|---|---|---|---|
|V4-nofilter|V4|唯一改动：build_v4 跳过 P0 训练词表过滤|三档|已完成|
|V4-omen-off|V4|唯一改动：trainer coverage=1.0（关闭 OMEN 的 M 基结构）|三档|已完成|
|V4-nomultiword|V4|唯一改动：关闭训练期 multiword 切分|三档|已完成|

- 原定 V1-alpha / V1-rule 两项消融未执行（V1 已降级为中间探索，结果是 NOT_RUN）。
- 这三项是最终版 V4 的事后消融：只用于解释 V4 的增益来源，不用于参数选择
  （V4 的 coverage 由训练集内部 holdout 选定，见上一节）。
- 结果位置：`taskC/results/v4_ablation_eval/`；数字见 `docs/v4_results.md` §9。
- 结果（@1e6/@1e7/@1e8 八场景均值）：V4 3.3155/9.1708/17.5254；V4-nofilter 2.7816/9.0643/17.5056；
  V4-omen-off 2.9570/7.0806/12.7931；V4-nomultiword 3.2459/9.0950/17.4635。
  即：OMEN 贡献最大（@1e7 −2.09pt），P0 过滤 −0.11pt，multiword −0.08pt。
