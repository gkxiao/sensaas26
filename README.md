# SENSAAS 2026 迁移版（sensaas26）

把 [SENSAAS](https://github.com/SENSAAS) 家族的 4 个工具（`sensaas`、`sensaas-bioisostere`、`sensaas-py`、`sensaas-flex`）
迁移到 **Python 3.13 + RDKit 2026.09.2 + NumPy 2.5.5 + Open3D 0.20.0** 的版本，附带环境配方（`env/`）与改动补丁（`patches/`）。

- 原始项目作者：SENSAAS 团队（Univ. Côte d'Azur / IPMC / I3S），DOI: 10.1016/j.ejmech.2026.119041 等。
  本仓库**仅提供兼容性修改**（环境配方、小补丁、5 个 Perl 脚本的 Python 移植），原始代码版权归原作者。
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
├── sensaas-bioisostere/    # 生物电子等排体流程；含 5 个 Perl 脚本的 Python 移植（*.py），原 *.pl 保留
├── sensaas-py/             # 纯 Python 版 SENSAAS，已打补丁
├── sensaas-flex/           # 柔性/片段重组版 SENSAAS，已打补丁
└── patches/                # 3 个 git 仓库的 `git diff` 补丁（sensaas-bioisostere 上游无 .git，改动见 §4）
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

## 3. 运行

```bash
cd sensaas-bioisostere
# 1) 把参考分子拆成片段 -> 生成 lib1.sdf / make_fgts_aggreg.sdf（此步仍用 perl，尚未移植）
perl lea3d-MAKE_FGTS_LIB.pl examples/7jjg_B_VCD.sdf examples/list-atoms-7jjg_B_VCD
# 2) 官方示例（AZ20 -> AD1058，筛 db/test.sdf 的 9 个片段），约 80 s
python sensaas-bioisostere.py examples/7jjg_B_VCD.sdf lib1.sdf 2 db/test.sdf
```

- 第 1 步输出 `lib1.sdf`（4 个片段，第 2 个即要替换的片段）。
- 结果写入 `db/test.sdf`，每条记录带 `> <SENSAAS-SCORE>` 数据块；同时输出
  `bioisosteres-lib-score.txt`、`ordered-bioisosteres-lib-score.txt` 等排序文件。
- 本仓库的 `sensaas-bioisostere.py` 是 perl 驱动 `sensaas-bioisostere.pl` 的 Python 移植版：
  整条 bioisostere 主流程**除 `lea3d-MAKE_FGTS_LIB.pl`（生成 `lib1.sdf` 的步骤）外不再调用 Perl**。

其余工具照常：

```bash
cd sensaas-py    && python sensaas.py sdf examples/IMATINIB.sdf sdf examples/IMATINIB_mv.sdf
cd sensaas-flex  && python sensaasflex.py examples/P04035-7.sdf examples/P04035-7-confs1.sdf
cd sensaas       && python sensaas.py ...   # 需要可执行的 ./nsc
```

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
`sensaas-bioisostere.patch`，均为相对上游 `main` 的 `git apply` 可用 diff；新增的 5 个 `.py` 移植文件不含在 patch 里，已在目录中）。
`sensaas-bioisostere.patch` 对应上游 `3e07223`（2026-06-12），回放前先 `git apply --check`。

### 4.2 Perl → Python 移植（5 个脚本）

| Python 版 | 对应 Perl | 说明 |
|---|---|---|
| `sensaas-bioisostere.py` | `sensaas-bioisostere.pl` (154 行) | 驱动脚本；把 `perl $leaexe/xxx.pl` 全部换为 `[sys.executable, xxx.py]` |
| `ordered_catsensaas_filtered.py` | `lea3d-ordered-catsensaas-filtered.pl` (542 行) | 片段排序 + 锚点距离判据（单锚 `distmax=1.0 Å`，多锚 `3.5 Å`），重写 POINTS/ORIGIN |
| `lea3d_conformers.py` | `lea3d-conformers.pl` | 拆 SDF → 逐个 `rdkit-min-iter-long.py` / `rdkit-confs.py` → 合并 `<name>3D.sdf` |
| `adddatablocksensaas.py` | `adddatablocksensaas.pl` | 写 `> <SENSAAS-SCORE>` 数据块 |
| `stripsdf.py` | `stripsdf.pl` | 删除指定字段的数据块并输出 |

等价性验证（与 Perl 版**逐字节一致**）：`ordered-filter`（传 3 个 X 参数 / 缺省第 4 参数两种调用）、`stripsdf`、
`adddatablocksensaas`、`lea3d_conformers`（`rdkitmin` 与 `rdkit` 两种模式）。
端到端 `python sensaas-bioisostere.py` 与 Perl 驱动耗时相当（80 s vs 81 s），top-1 完全相同。

**仍保留 Perl 的部分**：碎片拆分/重组引擎共 6 个脚本
`lea3d-MAKE_FGTS_LIB.pl`、`lea3d-MAKE_FGTS_AGGREG.pl`、`lea3d-MAKE_FGTS.pl`(2629 行)、
`lea3d-LINK_2MOL.pl`(1161 行)、`lea3d-CYCLE_SDF.pl`、`lea3d-combination.pl`。
它们不依赖任何 CPAN 模块，被 `sensaas-flex` 的 `dotspdb2fgts()` / `scorerecombination()` 与生成 `lib1.sdf` 的步骤调用。
所以 **`perl` 仍在依赖列表里**（conda-forge 的 perl 5.44）。

## 5. 验证结果（sensaas26 实测）

| 测试 | 结果 | 旧环境 |
|---|---|---|
| `sensaas-py` IMATINIB | gfit+hfit = **1.987** | 1.987 |
| `sensaas`（nsc）IMATINIB | **1.996** | 1.996（README 1.996） |
| `sensaasCICP` | **0.296** | 0.296 |
| `sensaas-flex` P04035-7 | 0.589 → **0.888** | 0.588 → 0.899（轮次随机，初值相同） |
| `sensaas-bioisostere` 官方示例 | 4 个结果 **1.548 / 0.856 / 0.752 / 0.679**，top-1 = `C[C@@H]1COCCN1c1cc(S(C)(=O)=O)nc(-c2cccc3[nH]ccc23)n1` | 1 取 2 结构一致（80 s） |
| `rdkit-confs.py` / `rdkit-min-iter(-long).py` / `CalcLigRMSD.py` / `rdkit-symmFitRMSD.py` | 通过 | 通过 |

## 6. 许可与致谢

代码来自 SENSAAS 团队公开仓库（`SENSAAS/sensaas`、`SENSAAS/sensaas-bioisostere`、`SENSAAS/sensaas-py`、`SENSAAS/sensaas-flex`），
请遵循上游各自许可（`LICENSE` / `LICENSE.pdf`）。本仓库的补丁与移植脚本同样按上游许可分发。
