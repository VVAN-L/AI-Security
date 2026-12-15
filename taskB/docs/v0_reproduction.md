# V0 标准 PCFG 复现说明

本文件说明 B 岗 V0 基线（标准 PCFG）的实现来源、运行环境、复现步骤、预期输出和常见失败判定。
本实现为**自研**，未复用任何第三方 PCFG 代码（未引入外部库；仅使用 Python 标准库；
`psutil` 为可选的峰值内存记录工具，不装也能运行）。

## 1. 环境与依赖

| 项 | 值 |
|---|---|
| Python | 3.12.10（`py -3.12`；仅标准库） |
| 操作系统 | Windows 11 10.0.26200（x64） |
| CPU / 内存 | Intel(R) Core(TM) Ultra 9 185H / 33.9 GB |
| 第三方依赖 | 无（`psutil` 可选，仅用于资源记录中的峰值内存） |
| 复用的外部代码 | 无；`parse.py / train.py / generate.py / score.py` 均为本组自写 |

## 2. 代码结构

| 文件 | 作用 |
|---|---|
| `src/baseline/parse.py` | 口令切分（L/D/S）、结构串、合法性校验、按字节读语料 |
| `src/baseline/train.py` | 统计 Σ1/Σ2、`PCFGModel`（只存整数计数、载入算 log）、`logp()`、可达候选数估计 |
| `src/baseline/generate.py` | 惰性全局降序枚举、流式写盘、断点恢复 |
| `src/baseline/score.py` | B 自用的单遍四测试集命中计数（最终以 D 的评测口径为准） |
| `src/baseline/smoke_check.py` | 人工小语法穷举 + A 岗夹具检查，生成 `results/v0_smoke_check.md` |
| `config/v0_default.json` | V0 冻结配置（类别定义、长度、排序规则、预算） |

模型口径（方案 §5.1）：
- 连续同类段 `L`(A–Za–z) / `D`(0–9) / `S`(其余 0x20–0x7E)；结构串如 `password123!` → `L8D3S1`。
- Σ1：`P(structure) = count(structure) / N行`；Σ2：`P(inst | preterminal) = count(preterm, inst) / count(preterm)`，
  preterminal 如 `L8`、`D3`、`S1`（按长度分表）。
- 候选分数 `logP = logP(structure) + Σ logP(inst_i)`；输出按 `logP` 全局严格降序，
  并列按口令 ASCII 升序（稳定、确定）。
- 按行计频，等价于按出现频次加权，训练集保留重复频次。

## 3. 输入数据与来源

### 3.1 来源（课件第 3 页）

数据来自 MAYA 仓库 <https://github.com/williamcorrias/MAYA-Password-Benchmarking>，
按其 README 的 Datasets 说明用 `script/utils/download_raw_data.py` 的 Google Drive 链接
下载四个 `.7z`、解压到课件第 3 页给出的路径。四个数据集的元数据为 `"format": "formatted"`，
脚本在解压后只做改名（`os.rename`）生成 `.pickle`，没有额外预处理；`.pickle` 内容为
`list[str]`，每条口令以 `\n` 结尾。

| 来源 | MAYA 路径 | Google Drive 文件 ID | 获取日期 | 原始 pickle SHA-256 | 原始条数 |
|---|---|---|---|---|---:|
| RockYou | `datasets/en/gaming/rockyou.pickle` | `1XEsAf99H3DmH4ichbH-4yXkb0mSwoADY` | 2026-12-14 | `ae57d53ea3b05da6b26339b36b2071048144e361d1f2dde9810c3c9c5bb6710c` | 32,602,874 |
| 000webhost | `datasets/en/forum/000webhost.pickle` | `1vZEY2FajxIgRsfVtzkVXdTcU99QCs3Mn` | 2026-12-14 | `9ab1bc94e88e62dd0555ff439622b532728322e6ca19297d100667884edb4d31` | 15,270,702 |
| Taobao | `datasets/zh/e-commerce/taobao.pickle` | `1Bm7jqUIXLzOd6eX0D9yE98Klkma6_tbw` | 2026-12-14 | `7e002a28c59b5bde54740633bf9ca978e81f42623f56903522fd6b6c441ac1c3` | 7,492,029 |
| Libero | `datasets/it/mail/libero.pickle` | `1fVmlvbhAbc5J4PZ3iHqJ2moJoHljz1_U` | 2026-12-14 | `95c95b2e8d99a7ce36e87b6e21a0852151884dee2d805afa368ff5458a8c8e97` | 667,635 |

> 下载说明：本次因本机网络无法直连 Google Drive，由组员从同一组链接用浏览器下载了
> 四个 `.7z` 并解压到 `../.local/raw/datasets/...`（路径与课件第 3 页一致）；四个
> pickle 的 SHA-256 与原始台账记录一致。

### 3.2 清洗与划分（课件第 4 页，`src/prep_data.py`）

1. 清洗：`rstrip("\r\n")` 只去行尾 CR/LF；不做 strip（保留首尾普通空格）；
   长度 1–32；每个字符 ∈ U+0020–U+007E；不合法记录丢弃。
2. 测试集：按 RockYou → 000webhost → Taobao → Libero 顺序；每个来源先去重，
   排除此前已选测试口令，`sort()` 后 `random.Random(20261106).shuffle()`，取前 100,000 种。
3. 训练集：RockYou、000webhost 各自排除四份测试集全部口令（记录级过滤，**保留重复频次**），
   同样 `sort()` → `shuffle()` → 取前 1,000,000 条；两个训练集之间允许重叠。
4. 输出 UTF-8、每行一个口令、LF 结尾（含末行）。

清洗统计（每条原始记录只归入首个不合法原因之前统一计“不合法”）：

| 来源 | 原始条数 | 不合法条数 | 清洗后不同口令数 | 测试集取数 | 训练集取数 |
|---|---:|---:|---:|---:|---:|
| RockYou | 32,602,874 | 20,028 | 14,298,243 | 100,000 | 1,000,000（不同 707,677） |
| 000webhost | 15,270,702 | 19,419 | 10,575,821 | 100,000 | 1,000,000（不同 896,666） |
| Taobao | 7,492,029 | 24 | 6,165,915 | 100,000 | — |
| Libero | 667,635 | 334 | 418,069 | 100,000 | — |

六份输出文件（完整台账见 `results/v0_data_manifest.csv`）：

| 文件 | 行数 | 不同记录数 | SHA-256 |
|---|---:|---:|---|
| `train_rockyou.txt` | 1,000,000 | 707,677 | `bd3938b7d9b8845ab6371d14a7a98de02b9d9c0c6fbb21412ee083147a500b18` |
| `train_000webhost.txt` | 1,000,000 | 896,666 | `b814f35a1a8edd67659796115d96c32748e7338490655009df032c51e9ace161` |
| `test_rockyou.txt` | 100,000 | 100,000 | `a20e735775aaf893e5fb9eec9ae3b360f185103f478e25cbd51b667c94179210` |
| `test_000webhost.txt` | 100,000 | 100,000 | `646011ed2a54f73a33e22cb470cc37317aedec48d01b119abccff006843c4711` |
| `test_taobao.txt` | 100,000 | 100,000 | `eb809c2765ea9e78a2e9064956eafaa259d236aa0199bf0b41b4292d946bf6d0` |
| `test_libero.txt` | 100,000 | 100,000 | `9e46867540830b5c5283e827ac0cfd8bdedb741a6b72b27576c38db13b904c8a` |

自检：四测试并集 400,000、两两交集 0、训练∩测试 = 0、长度 1–32、无 CR、末行均有 LF。
六份文件本身放在 `taskB/data/`（原 `.local/` 副本仅本地用）；来源、口径与“为什么不用 taskA 数据”的详细说明见 `taskB/data/README.md`。

## 4. 复现步骤（在 `taskB/` 目录下执行）

### 4.0 数据准备（若手里只有原始 pickle）

```bash
py -3.12 src/prep_data.py --raw ../.local/raw --out data \
    --manifest results/v0_data_manifest.csv
```

预期输出：四份测试各 100,000 种、两份训练各 1,000,000 条（不同记录数 707,677 / 896,666），
六份文件的 SHA-256 与上表一致（重复运行结果字节相同）。

### 4.1 人工小样例检查（秒级）

```bash
py -3.12 src/baseline/smoke_check.py
```

预期输出（`results/v0_smoke_check.md` 同步生成）：

```
S1  PASS 概率数值与手算一致
S2  PASS 排序：生成流与穷举排序逐条一致
S3  PASS 无漏项：生成集合 == 穷举集合
S4  PASS 并列项按口令 ASCII 升序
S5  PASS 同配置两次运行 SHA-256 一致
S6  PASS 断点续跑与一次跑完 SHA-256 一致
S7  PASS 输出格式：无 CR、每行 LF、末行有 LF
S8  PASS 计分：测试集全命中时 hits=候选数
A1  PASS 夹具 train_rockyou：6 行、重复行保留
A2  PASS 夹具：内部空格保留
A3  PASS 夹具 bad_test_fail：前导/尾随空格合法，非 ASCII/超长非法
```

### 4.2 训练两个模型

```bash
py -3.12 src/baseline/train.py --train data/train_rockyou.txt \
    --config config/v0_default.json --out ../.local/models/pcfg_rockyou
py -3.12 src/baseline/train.py --train data/train_000webhost.txt \
    --config config/v0_default.json --out ../.local/models/pcfg_000webhost
```

预期输出（摘要）：

| 训练来源 | 行数 | 结构数 | preterm 数 | 实例数 | 可达候选数 | 耗时 |
|---|---:|---:|---:|---:|---:|---:|
| RockYou | 1,000,000 | 9,914 | 83 | 515,444 | 1.46e34 | 5.2 s |
| 000webhost | 1,000,000 | 28,929 | 72 | 708,313 | 1.98e44 | 6.9 s |

`config_hash = dd55a14cbc7ecb07`（两个模型相同，因为配置相同）。

### 4.3 分级扩容与生成

```bash
# 分级探针（10 万 → 100 万 → 1000 万，只看功能/吞吐/资源，不看测试命中）
py -3.12 src/baseline/generate.py --model ../.local/models/pcfg_rockyou \
    --out ../.local/guesses/probe_rockyou_100000.txt --max 100000
...
# 正式 1 亿
py -3.12 src/baseline/generate.py --model ../.local/models/pcfg_rockyou \
    --out ../.local/guesses/v0_rockyou_1e8.txt --max 100000000
py -3.12 src/baseline/generate.py --model ../.local/models/pcfg_000webhost \
    --out ../.local/guesses/v0_000webhost_1e8.txt --max 100000000
```

预期输出（摘要）：

- 前 5 条（RockYou 模型）：`123456`、`123456789`、`password`、`iloveyou`、`12345`；
- 单核吞吐（实测）：1e5 约 7.0–8.9 万条/秒（含加载），1e6 约 25–26 万条/秒，1e7 约 26–27 万条/秒；
  **1e8：RockYou 388 秒（25.7 万条/秒）、000webhost 372 秒（26.9 万条/秒）**（与 `v0_resources.csv` 一致）；
- 输出文件 1 亿行，RockYou 954 MB（SHA-256 `5a51b397…`），000webhost 1061 MB（`3bd6c2d1…`）；
  文件只有口令、不附分数，LF 结尾（末行也有 LF）、无 CR。

### 4.4 计分

```bash
py -3.12 src/baseline/score.py --guesses ../.local/guesses/v0_rockyou_1e8.txt \
    --tests data --budgets 1000000,10000000,100000000 --curve \
    --out ../.local/score/rockyou.json
py -3.12 src/baseline/score.py --guesses ../.local/guesses/v0_000webhost_1e8.txt \
    --tests data --budgets 1000000,10000000,100000000 --curve \
    --out ../.local/score/000webhost.json
```

预期结果（`results/v0_scores.csv`，24 行）：

| 场景 | 训练→测试 | @100万 | @1000万 | @1亿 |
|---|---|---:|---:|---:|
| 1 | RockYou→RockYou | 3.337% | 11.498% | 18.716% |
| 2 | RockYou→000webhost | 1.698% | 6.019% | 10.966% |
| 3 | RockYou→Taobao | 0.531% | 1.525% | 3.641% |
| 4 | RockYou→Libero | 4.991% | 10.204% | 15.981% |
| 5 | 000webhost→RockYou | 1.546% | 5.583% | 11.999% |
| 6 | 000webhost→000webhost | 2.613% | 7.398% | 12.525% |
| 7 | 000webhost→Taobao | 0.555% | 1.660% | 4.215% |
| 8 | 000webhost→Libero | 3.013% | 8.686% | 18.049% |

八场景均值：@100万 2.285%、@1000万 6.572%、@1亿 12.011%；
同站 @1000万 9.448%、跨站 5.613%。
（课程参考 PCFG 八场景均值 7.21%，**仅作量级参考，不作验收/调参依据**，见方案 §5.1。）

## 5. 计时口径（给 C 核对 V0/V1 对比条件用）

- **训练耗时**：`train.py` 从读训练文件到写完 `model.json` 的墙钟时间（含稀疏计数与 JSON 落盘）。
- **生成耗时**：`generate.py` 从加载模型、建流、到输出文件 flush 完毕的墙钟时间；
  其中 `write_seconds` 为写盘累计耗时（含在 `generate_seconds` 内）。
- **评测耗时**：`score.py` 读猜测量文件、读四份测试集并完成匹配的墙钟时间；不含把 JSON 写盘。
- **峰值内存**：`psutil.Process().memory_info().peak_wset`（Windows 峰值工作集）。
- 同一版本、配置和训练来源的模型只登记一次资源（`results/v0_resources.csv` 两行）。

## 6. 常见失败判定

| 现象 | 原因 / 处理 |
|---|---|
| 输出文件出现 CRLF 或行数多出空行 | 用了文本模式写文件（Windows 默认 `\n`→`\r\n`）。`generate.py` 用二进制写 `pw + b"\n"`，需确认未被改成文本模式 |
| 生成顺序不对 / 与穷举不一致 | 跑 `smoke_check.py`，重点看 S2/S4；检查槽表是否按 (logP 降序, ASCII 升序) 排序 |
| 中途中断后续跑产物不一致 | 检查 `--work` 目录的 `state.pkl` 是否对应同一模型（`config_hash/train_sha256`）与同一 `--max` |
| 生成条数达不到 `--max` | 可达候选数不足；`train.py` 会打印估计值并在 <3e8 时告警；V0 当前可达候选数 1e34 量级，不会触发 |
| 成功率量级明显偏低（如 <1%） | 检查训练是否按行计频（重复行未保留）、读语料是否误 `strip()`、测试集是否与课件口径一致 |
| `smoke_check` 的 A 组失败 | 检查 `taskA/fixtures/data/` 是否还在原路径；A 组只读该目录 |
