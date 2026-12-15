# taskB/data —— V0 实验所用的六份数据（按课件第 3–4 页生成）

> **给后续接手的人 / agent 看的第一句话：**
> B 岗 V0 的 24 条计分记录都是用**本目录**的六份文件跑的，**不是** `taskA/` 台账里登记的
> 那六份（`formal.zip` 的“试跑”版）。两者来自**同一批 MAYA 原始 pickle**（原始哈希一致），
> 区别只在清洗与划分口径：`taskA/` 的那版有 6 处不符合课件第 4 页 / 方案 §3，本目录这版
> 是逐条照课件做的。详细对照见 §4，复现见 §5。

---

## 1. 本目录内容

| 文件 | 角色 | 来源站点 | 行数 | 不同记录数 | 字节数 | SHA-256 |
|---|---|---|---:|---:|---:|---|
| `train_rockyou.txt` | 训练 | RockYou | 1,000,000 | 707,677 | 8,908,437 | `bd3938b7d9b8845ab6371d14a7a98de02b9d9c0c6fbb21412ee083147a500b18` |
| `train_000webhost.txt` | 训练 | 000webhost | 1,000,000 | 896,666 | 11,054,004 | `b814f35a1a8edd67659796115d96c32748e7338490655009df032c51e9ace161` |
| `test_rockyou.txt` | 测试 | RockYou | 100,000 | 100,000 | 973,083 | `a20e735775aaf893e5fb9eec9ae3b360f185103f478e25cbd51b667c94179210` |
| `test_000webhost.txt` | 测试 | 000webhost | 100,000 | 100,000 | 1,139,492 | `646011ed2a54f73a33e22cb470cc37317aedec48d01b119abccff006843c4711` |
| `test_taobao.txt` | 测试 | Taobao | 100,000 | 100,000 | 1,042,001 | `eb809c2765ea9e78a2e9064956eafaa259d236aa0199bf0b41b4292d946bf6d0` |
| `test_libero.txt` | 测试 | Libero | 100,000 | 100,000 | 995,177 | `9e46867540830b5c5283e827ac0cfd8bdedb741a6b72b27576c38db13b904c8a` |

格式：UTF-8（纯 ASCII）、每行一个口令、LF 结尾（末行也有 LF）、无 CR；长度 1–32、
字符 U+0020–U+007E；训练集**保留重复行**（按行计频 = 频次加权）。

自检（已实测）：四份测试并集 = 400,000 种；两两交集均为 0；两份训练与测试并集交集均为 0；
两份训练之间允许重叠（未做限制）。

---

## 2. 来源（课件第 3 页）

课件第 3 页写明数据来自 MAYA 仓库
<https://github.com/williamcorrias/MAYA-Password-Benchmarking>，四个路径如下：
`datasets/en/gaming/rockyou.pickle`、`datasets/en/forum/000webhost.pickle`、
`datasets/zh/e-commerce/taobao.pickle`、`datasets/it/mail/libero.pickle`。

按 MAYA README 的 Datasets 说明，`script/utils/download_raw_data.py` 从 Google Drive
下载四个 `.7z` 并解压到上述路径；这四个数据集的元数据是 `"format": "formatted"`，
脚本解压后只做 `os.rename` 改名为 `.pickle`，没有其他预处理；`.pickle` 是 `list[str]`，
每条口令以 `\n` 结尾。

| 来源 | MAYA 路径 | Google Drive 文件 ID | 获取日期 | 原始 pickle SHA-256 | 原始条数 |
|---|---|---|---|---|---:|
| RockYou | `datasets/en/gaming/rockyou.pickle` | `1XEsAf99H3DmH4ichbH-4yXkb0mSwoADY` | 2026-12-14 | `ae57d53ea3b05da6b26339b36b2071048144e361d1f2dde9810c3c9c5bb6710c` | 32,602,874 |
| 000webhost | `datasets/en/forum/000webhost.pickle` | `1vZEY2FajxIgRsfVtzkVXdTcU99QCs3Mn` | 2026-12-14 | `9ab1bc94e88e62dd0555ff439622b532728322e6ca19297d100667884edb4d31` | 15,270,702 |
| Taobao | `datasets/zh/e-commerce/taobao.pickle` | `1Bm7jqUIXLzOd6eX0D9yE98Klkma6_tbw` | 2026-12-14 | `7e002a28c59b5bde54740633bf9ca978e81f42623f56903522fd6b6c441ac1c3` | 7,492,029 |
| Libero | `datasets/it/mail/libero.pickle` | `1fVmlvbhAbc5J4PZ3iHqJ2moJoHljz1_U` | 2026-12-14 | `95c95b2e8d99a7ce36e87b6e21a0852151884dee2d805afa368ff5458a8c8e97` | 667,635 |

> 下载说明：当时本机网络无法直连 Google Drive（DNS 被劫持），由组员用浏览器从上述同一组
> 链接下载了四个 `.7z`，解压到 `../.local/raw/datasets/...`（与课件第 3 页路径一致）。
> **原始 pickle 的 SHA-256 与 `taskA/results/acceptance_manifest.csv` 里 `raw` 行的记录
> 完全一致**（`ae57d53e…` / `9ab1bc94…` / `7e002a28…` / `95c95b2e…`），即两边用的是
> 同一批原始数据。

**原始 pickle 没有放进仓库**：共约 700 MB（大于 GitHub 单文件 100 MB 限制），且是明文口令；
它们在本机的 `AI-Security/.local/raw/datasets/`（`.local/` 已 gitignore）。需要重下时用
上表的 Drive ID 拼 `https://drive.google.com/file/d/<ID>/view`，下完必须核对 SHA-256。

---

## 3. 生成方法（课件第 4 页）——见 `../src/prep_data.py`

严格按课件第 4 页逐条实现，运行 `py -3.12 src/prep_data.py --raw ../.local/raw --out data --manifest results/v0_data_manifest.csv`：

1. **01 清洗原始记录**：读 `.pickle`，只去掉行尾 CR/LF（`rstrip("\r\n")`，实测原始记录均为
   单条以 `\n` 结尾，无 CR、无多行换行、无内嵌换行）；**不 strip**（保留首尾普通空格）；
   长度 1–32；每个字符 ∈ U+0020–U+007E；不合法丢弃。
2. **02 先取四份测试集**：按 **RockYou → 000webhost → Taobao → Libero** 顺序；每个来源
   先去重，排除此前已选测试口令，`sort()`（ASCII 升序）→ 新建 `random.Random(20261106)`
   → `shuffle()` → 取前 100,000 种。
3. **03 再取两份训练集**：分别处理 RockYou、000webhost；排除四份测试集全部口令
   （记录级过滤，**保留其余记录的重复频次**），同样 `sort()` → `Random(20261106).shuffle()`
   → 取前 1,000,000 条；两份训练之间允许重叠。
4. **输出**：UTF-8、每行一个口令、LF 结尾（末行也含 LF）。

清洗统计：

| 来源 | 原始条数 | 不合法条数 | 清洗后不同口令数 | 测试集取数 | 训练集取数 |
|---|---:|---:|---:|---:|---:|
| RockYou | 32,602,874 | 20,028 | 14,298,243 | 100,000 | 1,000,000（不同 707,677） |
| 000webhost | 15,270,702 | 19,419 | 10,575,821 | 100,000 | 1,000,000（不同 896,666） |
| Taobao | 7,492,029 | 24 | 6,165,915 | 100,000 | — |
| Libero | 667,635 | 334 | 418,069 | 100,000 | — |

六份输出的完整台账见 `../results/v0_data_manifest.csv`（含每份的 sha256、字节数、行数、
不同记录数，以及对应原始 pickle 的路径、原始条数、原始 sha256）。

---

## 4. 为什么不用 `taskA/` 的数据，而用本目录这份

### 4.1 两边的数据不是“两套来源”，是“同一批原始数据、两套口径”

- `taskA/` 的台账（`taskA/results/acceptance_manifest.csv` 的 `raw` 行）记录的四个原始
  pickle SHA-256 与本目录 §2 表格完全一致 → **原始数据是同一批**。
- 差别发生在清洗与划分：`taskA/` 交给组里的 `formal.zip` 六份文件是它自己文档里写的
  **“试跑”** 版本（`taskA/docs/data_protocol.md` 的“本目录试跑记录”一栏，以及
  `taskA/docs/check_data.md` 的“当前六份文件的实测值登记为试跑”）。
- 我们核对过：`formal.zip` 六份文件的 SHA-256 与 `taskA/results/data_manifest.csv`
  登记的哈希逐份一致 → 它就是那批试跑文件。

### 4.2 逐条对照：taskA 的试跑版 vs 课件第 4 页 / 方案 §3

| 项 | 课件 p4 / 方案 §3 的要求 | taskA `formal.zip`（试跑） | 本目录 `taskB/data`（按课件重切） |
|---|---|---|---|
| 长度范围 | **1–32** | ❌ **4–32**（六份实测 minlen=4，len≤3 的行数全为 0） | ✅ 1–32（实测最短：train 两份 1、test_rockyou 1、test_000webhost 1、test_taobao 1、test_libero 3；测试集 len≤3 的行数 26 / 9 / 22 / 4） |
| 额外过滤 | **不得额外过滤**（只去行尾 CR/LF） | ❌ 额外过滤“疑似邮箱或哈希”，`taskA/results/cleaning_summary.csv` 自记：27,792 + 19,606 + 241 + 458 = **48,097 条** | ✅ 无额外过滤（只去行尾 CR/LF + 长度/字符校验） |
| 首尾空格 | **保留**（U+0020 合法） | ❌ 排除（实测六份 leading/trailing space 行数 = 0） | ✅ 未做 strip（口径允许） |
| 测试集来源顺序 | **RockYou → 000webhost → Taobao → Libero** | ❌ 反序：Libero → Taobao → 000webhost → RockYou（`data_protocol.md` 自记） | ✅ 课件顺序 |
| 随机种子 | **`random.Random(20261106)`** | ❌ 种子 **42**（`acceptance_manifest.csv` 记 `seed=42`） | ✅ 20261106 |
| Python 版本 | **3.12**（标准库随机数语义） | ❌ 3.13.7（`acceptance_manifest.csv` 记 `python_version=3.13.7`） | ✅ 3.12.10 |
| 取数方式 | 去重 → 排除前序 → `sort()` → `shuffle()` → 取前 N | ⚠️ `data_protocol.md` 自记“当前试跑的取数与随机数使用方式有差异” | ✅ 按上述实现 |
| 训练保留重复频次 | 是 | ✅ 是（不同 704,597 / 895,419） | ✅ 是（不同 707,677 / 896,666） |
| 隔离（并集 40 万、交集 0、训练∩测试 0） | 是 | ✅ 是 | ✅ 是 |
| UTF-8 / LF / 末行 LF / 无 CR | 是 | ✅ 是 | ✅ 是 |

补充：`taskA/results/acceptance_manifest.csv` 的 `course_status` 列全部是 `pending`，
`taskA/docs/check_data.md` 也写“正式验收待完成”。也就是说，taskA 自己的台账也承认那批
文件还不是课件口径下的正式数据，只是一次规模试跑。

### 4.3 为什么这些差异不能忽略

- 课件第 4 页是逐条硬规定（第 4 页原文：“清洗原始记录……口令长度为 1–32 个字符……
  先取四份测试集 按 RockYou、000webhost、Taobao、Libero 的顺序处理……用 Python 3.12
  标准库新建 rng = random.Random(20261106)……取前 N 条”），方案 §3 原样重申，方案 §10
  验收第 1 条是“数据数量、字符、频次、隔离、固定种子与重跑哈希全部通过”。
- 用 taskA 试跑版的话：**固定种子、字符范围（1–32）这两条直接过不了验收**；而且它随机
  抽样用的种子不同、顺序也不同，抽样结果与课件的规定划分不是同一笔数据，跟课件给的
  参考成绩没有可比性；测试集里也丢了长度 1–3 的口令（实测 0 条）以及被误删的含 `@`
  口令，分数会系统性偏低。
- 所以我们用**同一批原始 pickle**（哈希与 taskA 的 raw 台账一致）按课件 p3–p4 重新生成
  这六份文件，得到本目录的六份。B 的 `results/v0_scores.csv` 等全部结果都是基于本目录
  这六份算的。

### 4.4 如果未来要改回 taskA 的 `formal.zip`

要改的话必须**用它重跑全部版本**（V0、V1 的模型训练、1e8 猜测流、计分）并更新所有表，
不能只换数据不换数；并且那样会与课件第 4 页口径不一致，不建议。当前结论：
**正式结果用 `taskB/data/` 这六份。**

---

## 5. 复现与校验

```bash
# 在 taskB/ 目录下，重新生成到 data/（应得到与 §1 完全相同的 sha256）
py -3.12 src/prep_data.py --raw ../.local/raw --out data \
    --manifest results/v0_data_manifest.csv

# 校验本目录六份文件的哈希
py -3.12 - <<'EOF'
import hashlib, glob
for p in sorted(glob.glob("data/*.txt")):
    print(p, hashlib.sha256(open(p, "rb").read()).hexdigest())
EOF
```

预期：六份文件的 SHA-256 与 §1 表格一致；`prep_data.py` 重跑也得到同样的六份哈希
（该流程是确定性的：种子固定、排序稳定、无时间依赖）。

---

## 6. 注意事项

- 本目录是**明文口令数据**（MAYA 公开泄露数据集），仅用于本课程作业，不要再转发或公开；
  仓库应保持私有。
- 原始 pickle 不在仓库（约 700 MB），获取方式见 §2 的 Drive ID 与 SHA-256。
- 相关脚本与后台文件：`src/prep_data.py`（生成）、`results/v0_data_manifest.csv`（台账）；
  原始数据解压在 `../.local/raw/datasets/`（不提交）。
