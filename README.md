# SENSAAS 2026 迁移版（sensaas26）

把 [SENSAAS](https://github.com/SENSAAS) 家族的 4 个工具（`sensaas`、`sensaas-bioisostere`、`sensaas-py`、`sensaas-flex`）
迁移到 **Python 3.13 + RDKit 2026.09.2 + NumPy 2.5.5 + Open3D 0.20.0** 的版本，附带环境配方（`env/`）、改动补丁（`patches/`）
以及一个骨架跃迁 skill（`cadd_skills/sensaas_scaffold_hop`，见 §3.2）。

- 原始项目作者：SENSAAS 团队（Univ. Côte d'Azur / IPMC / I3S），DOI: 10.1016/j.ejmech.2026.119041 等。
  本仓库**仅提供兼容性修改**（环境配方 + 小补丁），原始代码版权归原作者。
- **Perl 脚本保持上游原样，未做任何迁移/重写**（conda-forge 的 perl 5.44 已在环境中）。
- 旧环境（Python 3.7 / rdkit-pypi 2022.9.5 / Open3D 0.12）不再需要；本仓库版本在功能上与之等价（数值结果见 §5）。

## 1. 目录结构

```
sensaas26/
├── env/                    # 新环境配方
│   ├── environment.yml     # conda-forge: python=3.13, rdkit=2026.09.2, numpy=2.5.5, perl, pip: open3d==0.20.0
│   ├── requirements.txt    # pip 部分（open3d==0.20.0）
│   ├── install.sh          # pip 安装 + 写 activate.d 噪声过滤 + 自检
│   └── README.md           # 新旧环境对照、补丁缘由、验证记录（详细版）
├── sensaas/                # 原始 SENSAAS（nsc 生成 vdW 点云 + FPFH/RANSAC + Colored-ICP），已打补丁
├── sensaas-bioisostere/    # 生物电子等排体流程（Perl 驱动 + Python 组件），已打补丁，*.pl 全部原样保留
├── sensaas-py/             # 纯 Python 版 SENSAAS，已打补丁
├── sensaas-flex/           # 柔性/片段重组版 SENSAAS，已打补丁
├── patches/                # 4 个仓库相对上游 main 的 `git apply` 可用 diff
├── sensaas_extras/         # 可选：并行加速封装（不改上游源码）
│   ├── meta-sensaas-par.py # 按 source 片段并行的 meta-sensaas 封装
│   └── README.md
└── cadd_skills/            # 可选：CADD skill（agent / 命令行用）
    └── sensaas_scaffold_hop/  # 骨架跃迁（scaffold hopping）skill，见 §3.2
        ├── SKILL.md          # 用法、输入约定、流程、输出、坑
        ├── meta.json         # skill 元数据
        ├── scripts/scaffold_hop.py  (+ run_scaffold_hop.sh)
        └── references/7jjg_example.md
```

## 2. 安装环境（两步）

要求：Linux x86_64（glibc ≥ 2.35）、[miniforge/mamba](https://github.com/conda-forge/miniforge)。

```bash
mamba env create -n sensaas26 -f env/environment.yml -y    # 约 1–2 min
mamba activate sensaas26
bash env/install.sh                                        # pip 装 open3d==0.20.0 + 自检（断言版本）
```

**Windows 10/11 x64** 用同一份 `env/environment.yml` 重建即可（conda-forge 的 rdkit 2026.09.2 / numpy 2.5.5 / perl 5.44
均有 win-64 包；open3d 0.20.0 有 cp313-win_amd64 wheel，由 yml 的 pip 段自动装）。已在 Win11 16 核实测通过（见 §5、`env/README.md` §7）：

```bat
conda env create -n sensaas26 -f env\environment.yml -y
call <miniforge>\condabin\conda.bat activate sensaas26
```

- Windows 下 python 在 `<env>\python.exe`、perl 在 `<env>\bin\perl.exe`（`perl544.dll` 同目录，需保持在 PATH 上），`conda activate` 后即可直接 `perl` / `python`；
- `install.sh` 的 `activate.d` 片段只对 bash 生效：Windows 把其第 2b 步写的 `zz_sensaas_silence.pth` 放到 `<env>\Lib\site-packages\` 即可（或直接在 git-bash 里 `bash env/install.sh`）；
- 已建好的 Linux 环境目录本身是 linux-64 二进制，不能拷给 Windows/macOS，需按 yml 重建。

`install.sh` 会向 `$CONDA_PREFIX/etc/conda/activate.d/` 写一个 `sensaas_py313_compat.sh`，
设 `PYTHONWARNINGS=ignore::SyntaxWarning`，用来静音旧脚本里 94 处非 raw 正则字符串（`'\s+'` 等）在
Python ≥ 3.12 下的告警（只影响告警，不影响行为）。

> 不需要 `--no-deps`：Open3D 0.12 时代的元数据依赖问题在 0.20 已修复。
> 注意 `mamba env create` 遇到同名环境会**先删后建**，别对已装好的环境重复执行。

## 3. 运行（bioisostere 官方示例，与上游用法一致，仍是 perl 驱动）

```bash
cd sensaas-bioisostere
# 1) 把参考分子拆成片段 -> 生成 lib1.sdf / make_fgts_aggreg.sdf
perl lea3d-MAKE_FGTS_LIB.pl examples/7jjg_B_VCD.sdf examples/list-atoms-7jjg_B_VCD
# 2) 筛 db/test.sdf 的 9 个片段（AZ20 -> AD1058），约 80 s（并行后 ~22 s）
perl sensaas-bioisostere.pl examples/7jjg_B_VCD.sdf lib1.sdf 2 db/test.sdf
```

- 第 1 步输出 `lib1.sdf`（4 个片段，第 2 个即要替换的片段）。
- 结果写入 `db/test.sdf`，每条记录带 `> <SENSAAS-SCORE>` 数据块；同时输出
  `bioisosteres-lib-score.txt`、`ordered-bioisosteres-lib-score.txt` 等排序文件。
- 所有 `*.pl` 与上游逐字节一致（只改了 1 处编码 bug，见 §4.1 B）。

其余工具照常：

```bash
cd sensaas-py    && python sensaas.py sdf examples/IMATINIB.sdf sdf examples/IMATINIB_mv.sdf
cd sensaas-flex  && python sensaasflex.py examples/P04035-7.sdf examples/P04035-7-confs1.sdf
cd sensaas       && python sensaas.py ...   # 需要可执行的 ./nsc
```

### 3.1 并行加速（`meta-sensaas.py` 内置 `-p`，bioisostere 全流程自动生效）

单次 `sensaas.py` 调用内部已由 Open3D 多线程（128 核机上单次 `optim` wall 5.6 s、占 ~70 核）；但
`meta-sensaas.py` 的数据库模式（`-l`）原来按 source 分子逐个串行循环（平均只用到 ~20 核）。
现已给 `meta-sensaas.py` 的数据库模式加了 `-p n`（见 §4.1 H），**默认自动开启**：

| 写法 | 并发的 source 分子数 |
|---|---|
| 不写 `-p` | `$SENSAAS_PARALLEL`（若为整数），否则自动 = `min(16, CPU核数//8)`（≥1；128 核 → 16） |
| `-p n` | 恰好 n 个（`-p 1` 强制串行；`-p 0` 同"不写"，即自动） |

并发只在「1 target × 多 source × `-l` 数据库模式」生效；`-r`（repeat）、单 source、多 target 走原串行分支。

`sensaas-bioisostere.pl` 本身**无需改动**（仍与上游逐字节一致）：它两次调用的 `meta-sensaas.py … -s mean -l 2`
与 `meta-sensaas.py <target> build-bioisostereH-min.sdf -l 2` 会自动走并行。要改并发数就设环境变量：

```bash
SENSAAS_PARALLEL=1 perl sensaas-bioisostere.pl examples/7jjg_B_VCD.sdf lib1.sdf 2 db/test.sdf   # 强制串行
SENSAAS_PARALLEL=24 perl sensaas-bioisostere.pl ...                                           # 24 路
```

做法：把 source 拆成单分子，每个分子在自己的工作目录里跑一个 `meta-sensaas.py -p 1` 子进程（`sensaas.py` 会写固定名
`slog` / `tran.txt` / `Source_tran.sdf` 等中间文件，必须各自独立 cwd），再按原 source 顺序合并
`catsensaas.sdf` / `matrix-sensaas.txt` / `bestsensaas.sdf`，并打印同格式末行摘要。

实测（128 核机）：
- `meta-sensaas.py referencex.sdf filterx.sdf -s mean -l 2`（6 片段）：**44.5 s → 8.2 s（5.4×）**；`-p 24` 吞吐等效 11.2×。
- 7jjg 官方示例全流程 `sensaas-bioisostere.pl`：**78 s → 22 s**（筛选段 6 片段 8.2 s、重排段 4 分子 9.7 s，其余阶段不变）。
- 分数随 `randomizesdf` 的随机流有小幅波动（与多跑几次同量级，top-1 不变）。

`-p` 之前的旧写法是把并发放在外围：`sensaas_extras/meta-sensaas-par.py`（不改上游、用法相同）仍保留可用，但已不必需。

### 3.2 骨架跃迁 skill（`cadd_skills/sensaas_scaffold_hop`）

把上面的流程封成一个可复用的 skill（给 AI agent 或命令行用，规格见 `cadd_skills/sensaas_scaffold_hop/SKILL.md`）：
**输入参比分子 SDF + 要替换的母核原子索引（1-based，含显式 H）+ 片段库（默认 `all` = 全部内置库）**，
自动拆片段定位母核（`lea3d-MAKE_FGTS_LIB.pl` → `lib1.sdf fgt N`）→ 逐库跑 `sensaas-bioisostere.pl` 全流程（内部已走 `-p` 并行）
→ 跨库按 canonical SMILES 去重、按 `SENSAAS-SCORE = gfit + hfit` 降序，输出对齐到参比坐标系的候选 SDF / TSV / Markdown 报告。

```bash
export SENSAAS_DIR=$PWD/sensaas-bioisostere     # 本仓库自带；不设则用作者服务器路径
python cadd_skills/sensaas_scaffold_hop/scripts/scaffold_hop.py \
    -ref sensaas-bioisostere/examples/7jjg_B_VCD.sdf \
    -atoms "2 3 4 5 22 23 18 20 21" -db all -o out_all
```

| 参数 | 说明 |
|---|---|
| `-ref` | 参比分子 SDF（多记录只取第一条；V2000，建议带显式 H） |
| `-atoms` | 要替换的母核原子编号：`"2 3 4 5 22 23 18 20 21"`、`2,3,4`、`1-5` 或 `@atoms.txt`；**1-based，按 SDF atom block 顺序，含显式氢** |
| `-db` | 片段库：默认 `all`（`db/*.sdf` 全部 7 个库），或 `drug,pdb3` 等子集；`--list-db` 列出可用库 |
| `-o` / `-p` / `-l` / `--top` / `--force` | 输出目录 / 并行 worker 数（默认 `min(24, cpu//4)`，经 `SENSAAS_PARALLEL` 传给 `meta-sensaas.py`） / `meta-sensaas.py -l`（默认 2） / Top 条数（默认 20） / 忽略 `status.json` 强制重跑 |

输出（`out_all/`）：`merged_bioisosteres.sdf`（属性 `HOP_RANK/HOP_SCORE/HOP_DB/HOP_DB_SOURCE_NUMBER/HOP_SMILES/HOP_FORMULA/HOP_MW/HOP_FOUND_IN/SENSAAS-SCORE`）、
`top_hits.sdf`、`summary.tsv`、`summary.md`、`run_info.json`、`list-atoms.txt`、`step1_make_fgts_lib.log`，每库中间产物在 `db_<name>/`；
每库完成后写 `status.json`，重跑同一命令自动续跑（`--force` 重跑）。脚本会自动把 `SENSAAS_ENV`（默认作者服务器 sensaas26）
的 python / perl 加到子进程 PATH，找不到 RDKit 时会自动用该 env 的 python 重新执行自己。

实测（7jjg 母核 `2 3 4 5 22 23 18 20 21` → `lib1.sdf fgt 2` = `*c1cc(C2(*)CC2)nc(*)n1`）：
- `-db test`（9 分子 → 过滤 6 → 重建/命中 4）：Linux 128 核机 **21 s**；Windows 11 16 核机 **1 min 49 s ~ 1 min 57 s**（`-p` 自动 4）；
  top-1 恒为去环丙基嘧啶 `C[C@@H]1COCCN1c1cc(S(C)(=O)=O)nc(-c2cccc3[nH]ccc23)n1`（1.54–1.55），其余 1.40 / 0.6–0.75 / 0.55–0.65；
- `-db drug`（4378 → 过滤 854 → 重建/命中 225 → 去重 211）：**17 min**（`-p 24`），best 1.557；top-2 单环嘧啶 1.483、
  top-3 噁唑 1.469、top-4/5 稠合氮杂环 1.465/1.434（前 20 均保留 `SO2Me` + 吲哚侧链）；
- 全库（7 个库合计）估算约 5–6 h。详细记录见 `cadd_skills/sensaas_scaffold_hop/references/7jjg_example.md`。

## 4. 相对上游的改动

### 4.1 源码补丁（旧环境 3 条 + 新环境 4 条 + 并行 1 条）

| # | 位置 | 问题 | 修改 |
|---|---|---|---|
| A | `meta-sensaas.py`、`meta-sensaasflex.py`、`sensaasflex.py` | 子进程直接调 `sensaas.py`/`.pl`，shebang 为绝对路径 `#!/usr/bin/python3.7` | 拼命令时加 `"python "` / `"perl "`；并 `chmod +x *.py *.pl` |
| B | `sensaas-bioisostere.pl` L62 | `–s mean` 是 en-dash(U+2013)，不是 ASCII `-` | 改 `-s mean`（否则 `screening` 的 `-s mean` 静默失效） |
| C | `sensaas/nsc` | git 中无执行位 | `chmod +x` |
| D | `SaveSDFtran.py`、`SavePDBtran.py`（4 仓库 × 2 文件，共 24 处） | NumPy 2 不再允许 `arr[compt2, [k]]` 这种带 list 的标量索引（报 `only 0-dimensional arrays can be converted to Python scalars`） | 改为 `arr[compt2, k]` |
| E | `GCICP.py`、`CICP.py`（6 个文件） | Open3D ≥ 0.15 的 `registration_colored_icp` 在无对应点时由“返回恒等变换”变为 `LogError` 抛 `RuntimeError`（0.12 行为） | `try/except RuntimeError` → 返回 `transformation = globaltran`（与原行为一致）；并 `set_verbosity_level(Error)` 压掉空点云/对应点不足的告警 |
| F | `utils/rdkit-symmFitRMSD.py`（bioisostere、flex 各一份） | RDKit 2026 下 `GetAlignmentTransform(mol, mol, atomMap=None)` 报 `ValueError: sequence does not support length query` | `amap is None` 时不传 `atomMap` |
| G | 环境级 | Python 3.13 对 94 处非 raw 正则字面量告警 | `activate.d` 里设 `PYTHONWARNINGS=ignore::SyntaxWarning` |
| H | `meta-sensaas.py`（`sensaas-bioisostere` / `sensaas-py` / `sensaas-flex` 三份同源文件一起打） | 数据库模式（`-l`）按 source 分子串行循环，128 核机平均只用到 ~20 核 | 参数解析改为通用 key-value 循环，新增 `-p n`（并发 worker 数，默认自动 / `$SENSAAS_PARALLEL`）；`run_parallel()` 把 source 拆单分子、各在独立 cwd 起子进程，再按原顺序合并 `catsensaas.sdf`/`matrix-sensaas.txt`/`bestsensaas.sdf`；`-p 1` 或非数据库模式走原串行分支，输出不变 |

细节与逐条原因见 `env/README.md`。4 个仓库的补丁都在 `patches/`（`sensaas.patch`、`sensaas-py.patch`、`sensaas-flex.patch`、
`sensaas-bioisostere.patch`，均可 `git apply` 回放到上游 `main`）。`sensaas-bioisostere.patch` 对应上游 `3e07223`（2026-06-12），
回放前先 `git apply --check`。

### 4.2 Perl 部分

**未改动**：所有 `*.pl`（含碎片拆分/重组引擎 `lea3d-MAKE_FGTS.pl`、`lea3d-LINK_2MOL.pl` 等 11 个文件）保持上游原样，
唯一改动是 §4.1 B 那一处 en-dash → `-` 的字符 bug。运行依赖 conda-forge 的 `perl`（5.44，已写入 `environment.yml`）。

## 5. 验证结果（sensaas26 实测，perl 脚本原样）

| 测试 | 结果 | 旧环境 |
|---|---|---|
| `sensaas-py` IMATINIB | gfit+hfit = **1.987** | 1.987 |
| `sensaas`（nsc）IMATINIB | **1.996** | 1.996（README 1.996） |
| `sensaasCICP` | **0.296** | 0.296 |
| `sensaas-flex` P04035-7 | 0.589 → **0.888** | 0.588 → 0.899（轮次随机，初值相同） |
| `sensaas-bioisostere` 官方示例 | 4 个结果，top-1 稳定 **1.54–1.55**（`C[C@@H]1COCCN1c1cc(S(C)(=O)=O)nc(-c2cccc3[nH]ccc23)n1`），其余随 `randomizesdf` 波动；并行后全流程 22 s | top-1/top-2 结构一致（80 s） |
| `rdkit-confs.py` / `rdkit-min-iter(-long).py` / `CalcLigRMSD.py` / `rdkit-symmFitRMSD.py` | 通过 | 通过 |
| skill `sensaas_scaffold_hop -db test`（7jjg） | Linux 21 s；Windows 11（16 核）1 min 49 s ~ 1 min 57 s；4 个命中，top-1 同上，数值与 Linux 一致 | — |
| skill `sensaas_scaffold_hop -db drug`（7jjg） | 4378 → 854 → 225 → 去重 211，best 1.557，17 min（`-p 24`，128 核） | — |

## 6. 许可与致谢

代码来自 SENSAAS 团队公开仓库（`SENSAAS/sensaas`、`SENSAAS/sensaas-bioisostere`、`SENSAAS/sensaas-py`、`SENSAAS/sensaas-flex`），
请遵循上游各自许可（`LICENSE` / `LICENSE.pdf`）。本仓库的补丁同样按上游许可分发。
