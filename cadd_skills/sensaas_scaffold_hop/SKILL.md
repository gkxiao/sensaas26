---
name: sensaas_scaffold_hop
description: SENSAAS-Bioisostere 骨架跃迁（scaffold hopping）。输入参比分子 SDF、要替换的母核原子索引（1-based，SDF 原子块顺序）和片段库（默认内置全部库），自动拆片段定位母核（lea3d-MAKE_FGTS_LIB.pl）→ 在片段库中筛选、重组、力场最小化、与参比分子重新对齐打分（sensaas-bioisostere.pl）→ 汇总去重排序，输出对齐后的生物电子等排体 SDF、TSV 与 Markdown 报告。支持多库（drug/drug2/drug3/pdb/pdb2/pdb3/test）与断点续跑。
agent_created: true
---

# sensaas_scaffold_hop

**本 skill 根目录**：`/public/gkxiao/software/cadd_skills/sensaas_scaffold_hop`

主程序：`scripts/scaffold_hop.py`（相对本 skill 根目录）；`scripts/run_scaffold_hop.sh` 是自动把 `sensaas26` 环境的 python 放进 PATH 的薄封装。

## 何时使用

- 给定一个参比分子和一块"要换掉的母核"（用原子编号指出），希望在 **SENSAAS 内置片段库**里找形状/药效团最相近的替代片段，得到一堆**对齐好、可直接看**的生物电子等排体候选；
- 想一次跑**全部内置库**（drug / drug2 / drug3 / pdb / pdb2 / pdb3 / test）并得到一个去重排序后的候选清单；
- 需要 SQL 式的"母核位置可被 N 个连接点取代"的库预筛（`filterx.py`）+ 重构完整分子 + MMFF 最小化 + 重新对齐打分的整套流程。

一句话：**输入 `ref.sdf` + 原子索引 → 输出 `merged_bioisosteres.sdf` / `summary.md`**。

## 环境

```bash
export PATH=/public/gkxiao/software/miniforge3/envs/sensaas26/bin:$PATH   # python 3.13 + rdkit 2026.09.2 + open3d 0.20 + perl 5.44
cd <你的数据工作目录>
python /public/gkxiao/software/cadd_skills/sensaas_scaffold_hop/scripts/scaffold_hop.py \
    -ref 7jjg_B_VCD.sdf -atoms "2 3 4 5 22 23 18 20 21" -db test -o out_test
```

或者用封装脚本（自动加 PATH）：

```bash
bash /public/gkxiao/software/cadd_skills/sensaas_scaffold_hop/scripts/run_scaffold_hop.sh \
    -ref 7jjg_B_VCD.sdf -atoms "2 3 4 5 22 23 18 20 21" -db all
```

- 如果忘了激活环境也没关系：脚本检测到 RDKit 不可用时会自动用 `sensaas26` 的 python 重新执行自己。
- 依赖的 SENSAAS 仓库：`$SENSAAS_DIR`（默认 `/public/gkxiao/software/sensaas-bioisostere`，内含 `db/*.sdf` 片段库、`*.pl`/`*.py` 工具）。
- 该仓库的 `meta-sensaas.py` 已内置 `-p n` 并行（见 `$SENSAAS_DIR/../sensaas26_upload/README.md` §3.1）；本 skill 通过环境变量 `SENSAAS_PARALLEL` 传并发数。

### Windows（在本机 Win11 + conda 实测通过，2026-12-22）

同一份 `environment.yml` 在 Windows 上直接建环境（conda-forge 的 rdkit 2026.09.2 / numpy 2.5.5 / perl 5.44 都有 win-64 包，open3d 0.20.0 有 cp313-win_amd64 wheel，由 environment.yml 的 pip 段自动装）。然后在 cmd / PowerShell 里：

```bat
call C:\Users\gkxiao\miniforge3\condabin\conda.bat activate sensaas26
set SENSAAS_DIR=C:\Users\gkxiao\WorkBuddy\2026-12-21-13-38-27\win_test\sensaas-bioisostere
set SENSAAS_ENV=C:\Users\gkxiao\miniforge3\envs\sensaas26
python C:\Users\gkxiao\WorkBuddy\2026-12-21-13-38-27\cadd_skills\sensaas_scaffold_hop\scripts\scaffold_hop.py ^
    -ref sensaas-bioisostere\examples\7jjg_B_VCD.sdf -atoms "2 3 4 5 22 23 18 20 21" -db test -o out_test
```

- 脚本自动处理 Windows 布局：python 在 `<env>\python.exe`、perl 在 `<env>\bin\perl.exe`；子进程 PATH 会前置 `<env>\bin;<env>;<env>\Scripts;<env>\Library\bin`，**无需手工改 PATH**。
- `run_scaffold_hop.sh` 需要 bash（Linux/macOS/git-bash）；cmd/PowerShell 下直接 `python scaffold_hop.py ...`。
- 在 git-bash 里跑时若看到 `perl: warning: Setting locale failed` 是 locale 变量（LANG/LC_ALL 是 unix 名）不被 Windows perl 识别，无害；`unset LC_ALL LANG` 或改在 cmd 里跑即可。
- Windows 实测（test 库，p 自动 = min(24, 16//4) = 4）：**1 min 49 s ~ 1 min 57 s**（Linux 128 核服务器 21 s）；3 次命中 4 条，分数 1.548/1.404/0.644/0.547、1.535/1.400/0.752/0.639、1.553/1.079/0.719/0.655（随机波动），top-1 恒为去环丙基嘧啶；`summary.md`、`merged_bioisosteres.sdf` 等输出与 Linux 一致、RDKit 回读正常。

## 输入参数

| 参数 | 说明 |
|---|---|
| `-ref FILE` | **参比分子**，3D SDF（建议带显式 H；见"原子索引"）。多记录文件只取第一条 |
| `-atoms STR` | **要替换的母核原子索引**：`"2 3 4 5 22 23 18 20 21"`，也支持 `2,3,4`、`1-5`、`@atoms.txt`（文件里写同样格式）。**1-based，按 SDF atom block 顺序数，含显式氢** |
| `-db LIST` | 片段库：`all`（默认，= `db/` 下所有 `.sdf`，即 drug,drug2,drug3,pdb,pdb2,pdb3,test）或逗号分隔的子集如 `drug,pdb3`。`--list-db` 可列出可用库 |
| `-o DIR` | 输出目录；默认 `<ref 文件名去后缀>_scaffold_hop` |
| `-p N` | 并行 worker 数（即 `meta-sensaas.py -p`），默认 auto = `min(24, max(1, cpu//4))`，本机（128 核）→ 24 |
| `-l N` | `meta-sensaas.py -l` 值（每对分子配准轮数，越大越稳/越慢），默认 2 |
| `--top N` | 报告表格与 `top_hits.sdf` 的条数，默认 20 |
| `--force` | 忽略 `db_<name>/status.json`，强制重跑已完成的库 |
| `--list-db` | 列出内置库及分子数后退出 |

### 原子索引怎么数（最容易踩的坑）

- 编号 = **SDF 文件 atom block 的行顺序，从 1 开始**，**包含显式氢**（如果文件里有 H）。这一点与 Perl 脚本的预期一致。
- 用 RDKit 核对（一定要 `removeHs=False`）：

```python
from rdkit import Chem
m = Chem.MolFromMolFile("7jjg_B_VCD.sdf", removeHs=False)   # 53 原子 = 29 重原子 + 24 H
print([(a.GetIdx()+1, a.GetSymbol()) for a in m.GetAtoms()][:12])
```

- 脚本会打印参比分子原子数与所选原子里的氢原子数；若文件**没有显式氢**会警告（lea3d 流程一般要求显式 H，建议先 `Chem.AddHs(mol, addCoords=True)` 再存 3D sdf）。
- 选中的原子应当**完整覆盖一个 `make_fgts_aggreg` 片段**（或数个相连片段的并集，最多 3 个会被连起来，见 `lea3d-MAKE_FGTS_LIB.pl` 的说明）。Step 1 的日志会给出 `Results: lib1.sdf fgt N`；
- 若给出的原子跨越了太多片段或未完整命中任何片段，step 1 会失败并打印完整日志（`step1_make_fgts_lib.log`）。

## 流程（脚本内部做了什么）

```
[1/3] perl lea3d-MAKE_FGTS_LIB.pl ref.sdf list-atoms.txt
        -> make_fgts_aggreg.sdf   (参比分子的碎片集合)
        -> lib1.sdf | fgt N       (含所选原子的"待替换片段"，N 为片段编号)
        -> 解析 Results 行，得到 fgt 文件与编号
[2/3] 对每个库 d（各在 db_<d>/ 独立目录，互不覆盖）：
      perl sensaas-bioisostere.pl ref.sdf fgt.sdf N db/<d>.sdf
        ① splitsdf.py        拆出 libfgt_i.sdf
        ② nbx.py             referencex 的取代位个数
        ③ filterx.py         库片段中取代位达标者 -> filterx.sdf
        ④ meta-sensaas.py referencex.sdf filterx.sdf -s mean -l 2   (母核片段 vs 库片段 配准预筛；
                              -p 并行 = SENSAAS_PARALLEL)
        ⑤ lea3d-ordered-catsensaas-filtered.pl  排序 + 连接点位置检查
        ⑥ build-bioisostere.py / replacex.py    重组完整分子、X→H
        ⑦ lea3d-conformers.pl rdkitmin 1        MMFF 最小化
        ⑧ meta-sensaas.py <ref> build-bioisostereH-min.sdf -l 2    完整分子 vs 参比分子重新对齐打分
        ⑨ ordered-catsensaas.py -> stripsdf.pl -> adddatablocksensaas.pl
        -> ordered-bioisosteres-lib.sdf  +  ordered-bioisosteres-lib-score.txt
[3/3] 合并所有库的 ordered 结果 -> 按 canonical SMILES 去重（保留最高分，记录所有出现）
        -> 按 SENSAAS-SCORE 降序 -> 写 merged_bioisosteres.sdf / top_hits.sdf / summary.tsv / summary.md
```

- **分数**：`SENSAAS-SCORE = gfit + hfit ∈ [0,2]`，gfit=形状几何拟合、hfit=药效团颜色拟合（各 0–1）。`-s mean` 取 source→target 和 target→source 双向平均。
- **输出分子已对齐到参比分子坐标系**（可直接与参比叠着看）。
- **低于 1 分也会输出**：`ordered-catsensaas.py` 默认 cutoff=0，报告里全部保留，由使用者按分数+化学合理性筛。
- **随机性**：`randomizesdf` 随机重取向 + RANSAC，重跑分数会小幅波动（±0.05 量级，个别可到 0.2~0.3）；top-1 结构通常稳定。想要更稳可 `-l 4`（耗时约翻倍）。

## 输出

```
<outdir>/
├── merged_bioisosteres.sdf    # ★ 全部去重后的分子（已对齐，按分数降序）
│       属性：HOP_RANK, HOP_SCORE, HOP_DB, HOP_DB_SOURCE_NUMBER, HOP_SMILES,
│             HOP_FORMULA, HOP_MW, HOP_FOUND_IN, SENSAAS-SCORE
│       名称：hop0001|<db>|<库内源编号>|<score>
├── top_hits.sdf               # 前 --top 名（同属性）
├── summary.tsv                # 全量汇总：rank score db db_source_number smiles formula mw found_in
├── summary.md                 # ★ 报告：各库统计 + Top-N 表 + 文件说明
├── run_info.json              # 参数、各库统计（过滤数/重建数/命中数/最高分/用时）、总耗时
├── list-atoms.txt             # 你传入的原子索引（"2 3 4 5 22 23 18 20 21"）
├── ref.sdf                    # 参比分子（第一条记录）
├── step1_make_fgts_lib.log    # 拆片段日志（含 "Results: lib1.sdf fgt N"）
├── lib1.sdf / make_fgts_aggreg.sdf / libfgt_*.sdf
└── db_<name>/                 # 每个库的完整中间产物
    ├── step2_bioisostere.log  ├── meta-sensaas_fgt.out  ├── meta-sensaas_bioisostere.out
    ├── ordered-bioisosteres-lib.sdf / -score.txt   ├── ordered-filtered-fragments-lib.sdf / -score.txt
    ├── fragments-lib.sdf / -score.txt              ├── build-bioisostere*.sdf
    └── status.json            # 断点标记（ref_md5 + atoms + fgt_no + loop）
```

- `HOP_FOUND_IN` 记录同一分子在哪些库里出现过：`drug#12:1.603;pdb3#57:1.598`（`库#库内源编号:分数`）。
- 同一库内 `summary.tsv` 的 `db_source_number` 就是 `ordered-bioisosteres-lib-score.txt` 的第一列（在该库 `ordered-bioisosteres-lib.sdf` 里的记录号）。
- 断点续跑：再次运行同样的命令会跳过 `status.json` 匹配（ref md5、原子列表、fgt 编号、loop 一致）的库；要重跑加 `--force`。

## 耗时与并行

单次 `sensaas.py` 调用内部本来就是 Open3D 多线程（128 核机上单次 `optim` 占 ~70 核），所以并行是按"库里的片段"铺开（`meta-sensaas.py -p`）。

| 库 | 分子数 | 取代位达标（进入配准） | 串行估算 | 并行（p=24，128 核机） |
|---|---|---|---|---|
| `test` | 9 | 6 | 78 s | **22 s（实测）** |
| `drug` | 4378 | 854 | ~2 h | **17 min（实测 1019 s）** |
| `drug2` | 2542 | 1223 | ~3 h | ~35 min |
| `drug3` | 2458 | 1181 | ~3 h | ~35 min |
| `pdb` | 7990 | 1538 | ~3.5 h | ~40 min |
| `pdb2` | 8678 | 4142 | ~10 h | ~1.9 h |
| `pdb3` | 10333 | 5231 | ~12 h | ~2.2 h |

> `drug` 实测：854 片段配准 ~9 min + 225 个重建分子再配准 ~8 min = **16 min 59 s**（`-p 24`，128 核机，load 很高时）；其余大库为按"过滤片段数 / 重建数 ≈ 25%"折算的估算，**全库合计 ~5–6 h**。
> 大库请在 `tmux`/`screen` 或后台运行；`-p` 24 已基本吃满 128 核（实测 p=16→24 只再快 ~15%，再高无收益）。
> 查看运行中的进度：`ps aux | grep sensaas.py | wc -l`（≈当前并行 worker 数）或 `ls db_<name>/.sensaas_par_*/w*/matrix-sensaas.txt | wc -l`（已完成片段数）。

## 验证清单（跑完必做）

1. `summary.md` 有内容，`run_info.json` 里每个目标库都有 `n_filtered / n_built / n_hits / best`。
2. `merged_bioisosteres.sdf` 可被 RDKit 读入，记录数 = `summary.tsv` 行数 = `run_info.json.n_unique`。
3. `HOP_RANK` 从 1 连续递增，分数单调不增；每条 `SENSAAS-SCORE` == `HOP_SCORE`。
4. `top_hits.sdf` 的记录是 `merged_bioisosteres.sdf` 的前 N 条。
5. `step1_make_fgts_lib.log` 的 `Results:` 段给出预期的 `lib1.sdf fgt N`，且 `lib1.sdf` 的该片段 SMILES 与你的母核一致。
6. 抽查 `db_<name>/ordered-bioisosteres-lib-score.txt` 与 `summary.tsv` 的分数一致。

## 常见坑

| 现象 | 原因 / 处理 |
|---|---|
| 原子索引"对不上" | 编号是 SDF atom block 的 1-based 序号，**含显式 H**；用 `MolFromMolFile(removeHs=False)` 数。没有显式 H 时先加 H |
| `read V3000 / 不支持` | 流程只支持 V2000 SDF；用 RDKit 默认写出（`SDWriter` 默认 V2000） |
| step 1 没有 `Results: ... fgt N` | 所选原子没有完整覆盖任何片段 / 跨了 >3 个片段；看 `step1_make_fgts_lib.log`，调整原子列表。必要时换用 `make_fgts_aggreg.sdf` 里的单个片段 |
| `db_xxx` 跑完没有命中 / 命中很少 | 这是小库或连接点数不够（`filterx.py` 按 `nbx` 过滤）；换大库或核对母核的取代位个数是否过多 |
| 结果里出现奇怪互变异构体（如亚胺式） | 库片段本身如此（例：MINOXIDIL）；下游用 RDKit 做互变异构规范化 / 电荷标准化 |
| 分数低于 1 的也列出 | `ordered-catsensaas.py` 默认 cutoff=0（原流程如此）；自己按 `SENSAAS-SCORE >= 1` 或化学合理性筛 |
| 重跑结果与上次不同 | `randomizesdf` 随机性；top-1 一般稳定。加 `-l 4` 或重跑取并集 |
| 中途 kill 后想接着跑 | 直接重跑同一命令：已完成的库会 `[resume]` 跳过；`--force` 强制重跑 |
| 换库名不在列表 | 只有 `$SENSAAS_DIR/db/*.sdf` 里的名字可用；`--list-db` 查看。要加自定义库：把 sdf 放到 `$SENSAAS_DIR/db/` |
| `n_built` 远小于 `n_filtered` | `lea3d-ordered-catsensaas-filtered.pl` 的连接点位置检查淘汰了一部分（需要取代位与母核的 `*` 位置匹配）；`-db drug` 实测 854 → 225（≈26%） |
| Windows 下 `perl: warning: Setting locale failed` | git-bash 的 `LANG/LC_ALL` 用了 unix locale 名，Windows perl 不识别（无害）；`unset LC_ALL LANG` 或在 cmd 里跑 |
| `db_<name>/step2_bioisostere.log` 里有成片 RDKit `molecule is tagged as 2D, but at least one Z coordinate is not zero` 警告 | 来自 `lea3d-conformers.pl` / `build-bioisostere.py` 阶段的 stderr（被收进日志），RDKit 自动改标 3D，属正常；正常结束的标志是日志里有 `N built bioisosteres` 与 `Visualize the N aligned bioisosteres ...` |

## 已验证的参考实例（7jjg 母核替换）

- 参比 `7jjg_B_VCD.sdf`（53 原子 = 29 重原子 + 24 H），`-atoms "2 3 4 5 22 23 18 20 21"`（嘧啶 + 环丙基 9 个重原子）
- step 1 → `lib1.sdf fgt 2`，待替换片段 SMILES `*c1cc(C2(*)CC2)nc(*)n1`（3 个取代位）
- `-db test`（9 分子，6 达标，4 重建）→ **21 s**：1.543 / 1.408 / 0.613 / 0.574；top-1 = 去环丙基嘧啶 `C[C@@H]1COCCN1c1cc(S(C)(=O)=O)nc(-c2cccc3[nH]ccc23)n1`，top-2 = 吡咯并[2,3-d]嘧啶（骨架跃迁，des-aza AD1058 类似物）。
- `-db drug`（4378 分子 → 854 达标 → 225 重建 → 211 去重）实测 **16 min 59 s**（`-p 24`），best 1.557，top-1 与 test 库相同（去环丙基嘧啶）；top 20 全部保留 `N–SO2Me` + 吲哚侧链。
- 详细命令/输出/波动范围见 `references/7jjg_example.md`。

## 本 skill 文件

| 路径 | 说明 |
|---|---|
| `scripts/scaffold_hop.py` | 主程序（单文件，参数解析 → step1 → 逐库 step2 → 合并报告） |
| `scripts/run_scaffold_hop.sh` | 自动把 sensaas26 python 放进 PATH 的薄封装 |
| `references/7jjg_example.md` | 7jjg 实例的命令、输出、统计与波动 |
| `meta.json` | skill 元数据 |
