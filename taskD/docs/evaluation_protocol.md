# 评测口径（D 岗）

## 1. 数据基准

- 正式实验数据：`taskB/data/` 六份文件（V0、V4 全部结果均基于此）。

| 文件 | 角色 | 行数 | 不同记录数 | 分母 |
|---|---|---:|---:|---:|
| `train_rockyou.txt` | 训练 | 1,000,000 | 707,677 | — |
| `train_000webhost.txt` | 训练 | 1,000,000 | 896,666 | — |
| `test_rockyou.txt` | 测试 | 100,000 | 100,000 | 100,000 |
| `test_000webhost.txt` | 测试 | 100,000 | 100,000 | 100,000 |
| `test_taobao.txt` | 测试 | 100,000 | 100,000 | 100,000 |
| `test_libero.txt` | 测试 | 100,000 | 100,000 | 100,000 |

隔离：测试并集 400,000 种；测试两两交集 0；训练∩测试并集 0；非法行 0；训练保留重复频次。

## 2. 版本与配置

| 版本 | 含义 | config_hash | 候选序列 SHA-256 |
|---|---|---|---|
| V0 | 标准 PCFG 基线（`taskB/config/v0_default.json`） | `dd55a14cbc7ecb07` | RockYou `5a51b397bef2aeabb01c8713bf26b07c304ab51880323103efe9b0b26d5d3e2d`；000webhost `3bd6c2d16f3882cfec0f2330b9a9126d54f68384130b34d04dbef05c7007c76b` |
| V4 | 完整 PCFG 实现 + 后处理（`taskC/config/v4_config.json`） | `3669a4542477741c` | RockYou `90adde9eaea5e0276997f44a4168f427fba9573693535e3478b0c2b500cc900f`；000webhost `f8332d98597f6fe075d83237b1a394b7e5e4a6727db8371c5d0fc825b3f028a6` |

## 3. 八场景与分母

| 训练来源＼测试来源 | RockYou | 000webhost | Taobao | Libero |
|---|---|---|---|---|
| RockYou | 场景 1（同站） | 场景 2 | 场景 3 | 场景 4 |
| 000webhost | 场景 5 | 场景 6（同站） | 场景 7 | 场景 8 |

- 同站：场景 1、6；跨站：其余 6 个场景。结构化映射见 `config/scene_map.csv`。
- 站点名统一：`RockYou`、`000webhost`、`Taobao`、`Libero`；分母固定 100,000。

## 4. 预算、命中口径与公式

- 三档预算：前 1,000,000（@1e6）、10,000,000（@1e7）、100,000,000（@1e8）次猜测。
- 每个版本每个训练来源一条有序序列，四测试集共享顺序；三档从同一序列截取。
- 按行计猜测次数；重复、空行、非法行均占次数；同一测试口令最多命中一次，按首次出现位置计。
- 成功率：`hits / 100000 × 100%`（保留 3 位小数）。
- 八场景均值：`Σ hits / 800000 × 100%`；同站均值：`(场景1 + 场景6) / 2`；跨站均值：其余 6 场景平均。
- 差值：`V4 − V0`（百分点）。
- 排名顺序：先 @1e7 八场景均值，相同比 @1e6，再相同比 @1e8。

## 5. 缺档 / NA 规则

- 缺档行保留：`hits=NA`、`success_rate=NA`、`status=MISSING`（预算不足为 `UNDER_BUDGET`，失败为 `FAILED`）。
- 某版本某预算任一场景缺档，该预算八场景/同站/跨站均值与差值均为 `NA`，不用已完成场景重算，不从不同序列拼三档。
- 状态词表：`OK`、`UNDER_BUDGET`、`FAILED`、`MISSING`；当前 48 行全部 `OK`，无缺档。
- V0/V4 均非融合版本，`alpha=NA`。

## 6. 资源口径

- 每个版本 × 配置 × 训练来源一行（V0/V4 × 两训练来源 = 4 行）；同一模型不按测试场景重复累计。
- 时间单位秒（s），内存 MB；缺失字段填 `NA`，原因写入 `notes`。
- V0 `generate_seconds` 含写盘；V4 `generate_seconds` 为 guesser 原始生成（不含后处理/写最终序列），二者范围不同。
- 重复率分母：V0 为最终输出 1e8；V4 为原始生成 120,000,000。分母不同，不直接比较。
- 环境：V0 Python 3.12.10 / RAM 33.9GB；V4 Python 3.13.7 / RAM 31.7GB；CPU 同为 Intel Core Ultra 9 185H。

## 7. CSV 表头

```text
scores.csv:
version,config_hash,train_site,test_site,scenario_id,budget,actual_guesses,hits,success_rate,alpha,guess_file_hash,status

means.csv:
version,budget,group,scenarios,n_scenarios,mean_success_rate,status,delta_vs_v0_pp

resources.csv:
version,config_hash,train_site,cpu,ram_total_gb,disk_free_gb,python,os,train_rows,train_seconds,generate_seconds,write_seconds,eval_seconds,postprocess_seconds,peak_memory_mb,raw_candidates,valid_unique_candidates,emitted,duplicate_ratio,duplicate_denominator,status,notes
```
