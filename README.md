# SENSAAS 2026 迁移版（sensaas26）

把 [SENSAAS](https://github.com/SENSAAS) 家族的 4 个工具（`sensaas`、`sensaas-bioisostere`、`sensaas-py`、`sensaas-flex`）
迁移到 **Python 3.13 + RDKit 2026.09.2 + NumPy 2.5.5 + Open3D 0.20.0** 的版本，附带环境配方（`env/`）与改动补丁（`patches/`）。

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
└── sensaas_extras/         # 可选：并行加速封装（不改上游源码）
    ├── meta-sensaas-par.py # 按 source 片段并行的 meta-sensaas 封装
    └── README.md
```

## 2. 安装环境（两步）

要求：Linux x86_64（glibc ≥ 2.35）、[miniforge/mamba](https://github.com/conda-forge/miniforge)。

```bash
mamba env create -n sensaas26 -f env/environment.yml -y    # 约 1–2 min
mamba activate sensaas26
bash env/install.sh                                        # pip 装 open3d==0.20.0 + 自检（断言版本）
```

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
# 2) 筛 db/test.sdf 的 9 个片段（AZ20 -> AD1058），约 80 s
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

### 3.1 并行加速（可选，`sensaas_extras/meta-sensaas-par.py`）

`meta-sensaas.py` 的数据库模式（`-l`）按 source 分子串行循环，而单次 `sensaas.py` 调用内部已由 Open3D 多线程
（128 核机上单次 `optim` wall 5.6 s、占 ~70 核）。`sensaas_extras/meta-sensaas-par.py` 在不改上游源码的前提下，
把 source 拆成单分子、为每个分子建独立工作目录并发调用 `meta-sensaas.py`，再按原顺序合并
`catsensaas.sdf` / `matrix-sensaas.txt` / `bestsensaas.sdf`：

```bash
python sensaas_extras/meta-sensaas-par.py referencex.sdf filterx.sdf -s mean -l 2 -p 16
```

实测（6 片段，`-s mean -l 2`）：串行 44.5 s → `-p 6` 8.0 s（5.6×）；`-p 24` 吞吐等效 11.2×（128 核机）。
推荐 `-p 16~24`（每 worker ~0.25 GB 内存）。分数随 `randomizesdf` 随机流有小幅波动，属预期。详见 `sensaas_extras/README.md`。

## 4. 相对上游的改动

### 4.1 源码补丁（旧环境 3 条 + 新环境 4 条）

| # | 位置 | 问题 | 修改 |
|---|---|---|---|
| A | `meta-sensaas.py`、`meta-sensaasflex.py`、`sensaasflex.py` | 子进程直接调 `sensaas.py`/`.pl`，shebang 为绝对路径 `#!/usr/bin/python3.7` | 拼命令时加 `"python "` / `"perl "`；并 `chmod +x *.py *.pl` |
| B | `sensaas-bioisostere.pl` L62 | `–s mean` 是 en-dash(U+2013)，不是 ASCII `-` | 改 `-s mean`（否则 `screening` 的 `-s mean` 静默失效） |
| C | `sensaas/nsc` | git 中无执行位 | `chmod +x` |
| D | `SaveSDFtran.py`、`SavePDBtran.py`（4 仓库 × 2 文件，共 24 处） | NumPy 2 不再允许 `arr[compt2, [k]]` 这种带 list 的标量索引（报 `only 0-dimensional arrays can be converted to Python scalars`） | 改为 `arr[compt2, k]` |
| E | `GCICP.py`、`CICP.py`（6 个文件） | Open3D ≥ 0.15 的 `registration_colored_icp` 在无对应点时由“返回恒等变换”变为 `LogError` 抛 `RuntimeError`（0.12 行为） | `try/except RuntimeError` → 返回 `transformation = globaltran`（与原行为一致）；并 `set_verbosity_level(Error)` 压掉空点云/对应点不足的告警 |
| F | `utils/rdkit-symmFitRMSD.py`（bioisostere、flex 各一份） | RDKit 2026 下 `GetAlignmentTransform(mol, mol, atomMap=None)` 报 `ValueError: sequence does not support length query` | `amap is None` 时不传 `atomMap` |
| G | 环境级 | Python 3.13 对 94 处非 raw 正则字面量告警 | `activate.d` 里设 `PYTHONWARNINGS=ignore::SyntaxWarning` |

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
| `sensaas-bioisostere` 官方示例 | 4 个结果，top-1 稳定 **1.54–1.55**（`C[C@@H]1COCCN1c1cc(S(C)(=O)=O)nc(-c2cccc3[nH]ccc23)n1`），其余随 `randomizesdf` 波动 | top-1/top-2 结构一致（80 s） |
| `rdkit-confs.py` / `rdkit-min-iter(-long).py` / `CalcLigRMSD.py` / `rdkit-symmFitRMSD.py` | 通过 | 通过 |

## 6. 许可与致谢

代码来自 SENSAAS 团队公开仓库（`SENSAAS/sensaas`、`SENSAAS/sensaas-bioisostere`、`SENSAAS/sensaas-py`、`SENSAAS/sensaas-flex`），
请遵循上游各自许可（`LICENSE` / `LICENSE.pdf`）。本仓库的补丁同样按上游许可分发。
