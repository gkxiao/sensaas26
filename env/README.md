# SENSAAS 新环境 `sensaas26`（rdkit 2026.09.2 / Python 3.13 / Open3D 0.20.0）

服务器位置：`/public/gkxiao/software/miniforge3/envs/sensaas26`
交付文件：`/public/gkxiao/software/sensaas_env26/`（`environment.yml`、`requirements.txt`、`install.sh`、`README.md`）

## 1. 新旧环境对照

| 组件 | 旧环境 `sensaas`（保留，未删） | 新环境 `sensaas26` |
|---|---|---|
| python | 3.7.12 | **3.13.18** |
| rdkit | rdkit-pypi 2022.9.5 (pip) | **rdkit 2026.09.2**（conda-forge，与 `rdkit_dev` 同为 2026.09.2） |
| numpy | 1.21.6（conda） | **2.5.5**（conda） |
| open3d | 0.12.0（pip `--no-deps`） | **0.20.0**（pip，正常解析依赖） |
| perl | 5.44.0 | 5.44.0 |
| scipy / sklearn / pandas / matplotlib / addict / plyfile / PyYAML / tqdm | 装了但代码中**从未 import** | 不再安装（仅作为 open3d 的传递依赖存在：matplotlib、pandas 等） |
| 环境大小 | 1.5 GB | 2.0 GB |

> **为什么 python 是 3.13 而不是 `rdkit_dev` 的 3.15？**
> rdkit 2026.09.2 本身有 cp315 的 conda 构建（`rdkit_dev` 用的就是它），但 sensaas 的点云配准完全依赖 **Open3D**（FPFH 特征 + RANSAC 全局配准 + Colored-ICP + `evaluate_registration`），
> 而 Open3D 最新版 **0.20.0 的 wheel 只到 cp313**（cp310–cp313，manylinux_2_35；服务器 glibc 2.39 满足），没有 cp314/cp315 wheel。
> 若强行上 3.15，只能删掉 open3d 并用 numpy/scipy 重写 FPFH/RANSAC/ColoredICP——会改变数值行为，不值得。
> 所以取"能同时满足 rdkit 2026 与 open3d 0.20 的最高 python"= 3.13。rdkit 2026.09.2 与 rdkit_dev 完全同版本。

## 2. 安装（两步）

```bash
mamba env create -n sensaas26 -f environment.yml -y     # 约 1–2 min（conda-forge: python3.13 + rdkit 2026.09.2 + numpy + perl + pip）
mamba activate sensaas26
bash install.sh                                         # pip install open3d==0.20.0 + 写 activate.d 噪声过滤 + 自检
```

`environment.yml` 核心内容：

```yaml
name: sensaas26
channels: [conda-forge]
dependencies:
  - python=3.13
  - rdkit=2026.09.2
  - numpy=2.5.5
  - perl
  - pip
  - pip:
      - open3d==0.20.0
```

- 不需要 `--no-deps`（0.12 时代是因为元数据依赖已废弃的 `sklearn` 占位包；0.20 已修好）。
- **同 old 环境一样的警告**：`mamba env create` 遇到同名环境会先删后建，别对已装好的环境重复执行；只需重装 pip 部分时直接 `bash install.sh`。

## 3. 代码侧补丁（已全部打在 `/public/gkxiao/software/{sensaas,sensaas-bioisostere,sensaas-py,sensaas-flex}`，原文件保留 `*.orig`）

旧环境阶段就已打、继续需要的（A–C）：

- **A** shebang `#!/usr/bin/python3.7` 在 Linux 不可达 → `meta-sensaas.py`/`meta-sensaasflex.py`/`sensaasflex.py` 里拼命令时加 `"python "`（perl 加 `"perl "`），同时 `chmod +x *.py *.pl`。
- **B** `sensaas-bioisostere.pl` 第 62 行 `–s mean` 是 en-dash(U+2013) → 改为 ASCII `-s mean`（否则 screening 的 `-s mean` 静默失效）。
- **C** `chmod +x /public/gkxiao/software/sensaas/nsc`（原始 `sensaas` 仓库用 nsc 二进制生成表面；该文件在 git 里没有执行位）。

本次为 Python 3.13 / numpy 2 / Open3D 0.20 / rdkit 2026 新增的（1–4 为源码级，5 为环境级）：

1. **numpy 2.x 标量格式化**：`SaveSDFtran.py` 与 `SavePDBtran.py`（4 个仓库 × 2 = 8 个文件）中
   `'%5.3f' % (xyz_tran[compt2,[0]])` 这种 1 元素数组格式化在 numpy≥1.25 弃用、2.0 已移除（`TypeError: only 0-dimensional arrays can be converted to Python scalars`），
   在写 `Source_tran.sdf` 时必崩 → 改为 `xyz_tran[compt2,0]` 标量索引。
2. **Open3D ≥0.15 Colored-ICP 空对应点行为变化**：0.12 在无对应点时返回单位更新阵（`transformation = I * init`，等价于保持全局配准结果），
   0.20 直接 `LogError` 抛 `RuntimeError: [Open3D Error] ... No correspondences found between source and target pointcloud.`。
   某个体素尺寸下源/靶下采样后可能没有对应点，导致 bioisostere 筛选在 `sensaas.py` 内直接 traceback → 在 `GCICP.py`/`CICP.py`（`sensaas/GCICP.py`、`sensaas-bioisostere/{GCICP,CICP}.py`、`sensaas-py/GCICP.py`、`sensaas-flex/{GCICP,CICP}.py` 共 6 个）
   的 `colored_point_cloud()` 中 `try/except RuntimeError`，异常时返回 `transformation = globaltran`（与 0.12 语义一致）。
3. **Open3D 日志降噪**：同一批 6 个文件在 `import open3d` 后加 `o3d.utility.set_verbosity_level(o3d.utility.VerbosityLevel.Error)`，
   否则空 `label4` 点云与 RANSAC mutual-filter 会刷出大量无害的 `[Open3D WARNING]`（旧版不打印这些）。
4. **rdkit 2026 绑定语义**：`utils/rdkit-symmFitRMSD.py`（bioisostere 与 flex 各一份）里 `Chem.rdMolAlign.GetAlignmentTransform(prb, ref, atomMap=None)`
   在新版 rdkit 会把 `None` 当序列而报 `ValueError: sequence does not support length query` → 改为 `amap is None` 时**不传** `atomMap`。
5. **环境级噪声过滤（两道）**：老代码里有 94 处 `'\s+'`、`'\.'` 之类的非法转义（Python 3.12+ 每次 import 打印几十行 SyntaxWarning），不改源码、只在环境层面静音（用户自己设置了 `PYTHONWARNINGS` 则不覆盖）：
   - `$CONDA_PREFIX/etc/conda/activate.d/sensaas_py313_compat.sh` 设 `PYTHONWARNINGS=ignore::SyntaxWarning`（`mamba activate` 后生效）；
   - `site-packages/zz_sensaas_silence.pth` 里 `warnings.filterwarnings("ignore", category=SyntaxWarning)`（用绝对路径直接调 env python、`conda run -n sensaas26` 等不经过激活的调用也静音）。

补丁**向后兼容旧环境**：用旧环境 `sensaas` 复测 `sensaas-py`（1.987）与 `sensaasCICP.py`（0.296）结果与补丁前一致。

## 4. 验证结果（服务器实测，`/public/gkxiao/sensaas_test/n26_*`）

| 测试 | 旧环境 `sensaas` | 新环境 `sensaas26` |
|---|---|---|
| `sensaas-py`: IMATINIB vs IMATINIB_mv（`optim`） | 1.987 | **1.987**（完全一致，~4 s） |
| 原始 `sensaas`（nsc 二进制）同例 | README 期望 1.996 | **1.996** |
| `sensaas-flex`: P04035-7 vs P04035-7-confs1 | 0.588 → 0.899 | **0.589 → 0.888**（初值同、每轮随机重启故终值略有差异，~69 s） |
| `sensaasCICP.py`: IMATINIB（无全局配准，仅 CICP） | 0.296 | **0.296**（一致） |
| `sensaas-bioisostere` 官方例子：`7jjg_B_VCD.sdf` 片段 2 + `db/test.sdf`（6 片段→4 命中） | 4 个结果：1.542 / 1.404 / 0.606 / 0.647；top1 = AD1058 类似物，top2 = 同骨架类似物 | **4 个结果：1.542 / 1.416 / 0.695 / 0.628**；top1、top2 结构完全相同（top1 SMILES `C[C@@H]1COCCN1c1cc(S(C)(=O)=O)nc(-c2cccc3[nH]ccc23)n1`）；另一轮为 1.547 / 1.402 / 0.840 / 0.733（流程本身含随机 `randomizesdf` 重定向，故低分尾部每次略变） |
| `rdkit-confs.py`（3 构象）、`rdkit-min-iter.py`、`rdkit-min-iter-long.py` | — | 均正常（`Einit 110.61 → Eend 70.87`） |
| `utils/rdkit-CalcLigRMSD.py` | — | `RMSD= 11.64` |
| `utils/rdkit-symmFitRMSD.py`（裸 / `-s` / `-r -s`） | 裸跑报错（rdkit 2026 不兼容） | `0.00` / `5.01` / `11.61` |

耗时：bioisostere 全流程 78–81 s（旧环境 48–75 s，新环境略慢 10–30%，主要来自 Open3D 0.20 在 128 核上 OpenMP 线程开销；如嫌慢可 `export OMP_NUM_THREADS=16` 再试）。
输出日志已干净：无 SyntaxWarning、无 Open3D WARNING，只剩 rdkit 自己的 2D/3D 标记提示。

## 5. 使用

```bash
mamba activate sensaas26          # 或 export PATH=/public/gkxiao/software/miniforge3/envs/sensaas26/bin:$PATH

# 刚性
python /public/gkxiao/software/sensaas-py/sensaas.py sdf examples/IMATINIB.sdf sdf examples/IMATINIB_mv.sdf slog.txt optim

# 柔性
python /public/gkxiao/software/sensaas-flex/sensaasflex.py P04035-7.sdf P04035-7-confs1.sdf

# bioisostere 全流程（在干净工作目录里跑，会产生大量中间文件）
cd /public/gkxiao/sensaas_test/n26_ex5
REPO=/public/gkxiao/software/sensaas-bioisostere
perl $REPO/lea3d-MAKE_FGTS_LIB.pl $REPO/examples/7jjg_B_VCD.sdf $REPO/examples/list-atoms-7jjg_B_VCD
perl $REPO/sensaas-bioisostere.pl $REPO/examples/7jjg_B_VCD.sdf lib1.sdf 2 $REPO/db/test.sdf
```

两套环境并存：旧 `sensaas`（py3.7/rdkit2022/open3d0.12）保留未动，可随时切换对比。

## 6. 测试目录

`/public/gkxiao/sensaas_test/`：`n26_py1`（sensaas-py）、`n26_ex5`（bioisostere）、`n26_flex1`（flex）、`n26_sensaas`（原始 sensaas）、`n26_cicp`（sensaasCICP）、`n26_rdkit`（rdkit 脚本与 utils）、`old_compat`（旧环境回归）；旧环境产物 `ex1..ex5,py1,flex1,req1` 仍在。

## 7. Windows（2026-12-22 实测通过）

同一份 `environment.yml` 可在 Windows 上直接建环境（conda-forge 的 rdkit 2026.09.2 / numpy 2.5.5 / perl 5.44.0 均有 win-64 包；open3d 0.20.0 有 cp313-win_amd64 wheel，由 yml 的 pip 段自动装）：

```bat
C:/Users/gkxiao/miniforge3/Scripts/conda.exe env create -n sensaas26 -f environment.yml -y
call C:/Users/gkxiao/miniforge3/condabin/conda.bat activate sensaas26
```

- Windows 布局：`<env>\python.exe`、`<env>\bin\perl.exe`（perl544.dll 也在 `bin`，所以 `bin` 必须在 PATH 上）、`<env>\Library\bin`。
- 静音：`install.sh` 的 activate.d 片段仅 bash 生效；Windows 用 site-level `.pth` 即可（git-bash 里跑 `bash install.sh`，或手工把 `zz_sensaas_silence.pth` 放进 `<env>\Lib\site-packages\`）。
- 验证（本机 Win11，16 核）：`python -c "import rdkit, open3d"` OK；7jjg_B_VCD 母核替换（`-db test.sdf`，skill `sensaas_scaffold_hop`）全流程 1 min 49 s ~ 1 min 57 s，4 条命中、top-1 去环丙基嘧啶 1.548–1.553，与 Linux（21 s）结果一致。日志目录 `C:/Users/gkxiao/WorkBuddy/2026-12-21-13-38-27/win_test/out_test*`。
- 结论：sensaas26 不是 Linux 专属；Linux 上已建好的那个环境目录本身是 linux-64 二进制不能拷贝到 Windows，但按 environment.yml 重建即可。
