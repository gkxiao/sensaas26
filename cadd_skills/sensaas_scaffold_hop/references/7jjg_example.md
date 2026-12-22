# sensaas_scaffold_hop 参考实例：7jjg 母核替换

## 输入

- 参比分子：`/public/gkxiao/software/sensaas-bioisostere/examples/7jjg_B_VCD.sdf`（53 原子 = 29 重原子 + 24 显式 H）
- 要替换的母核：`2 3 4 5 22 23 18 20 21`（嘧啶环 2,3,4,5,22,23 + 环丙基 18,20,21，共 9 个重原子，3 个取代位：C5–N24、C4–C10、C18–S29）
- 命令：

```bash
export PATH=/public/gkxiao/software/miniforge3/envs/sensaas26/bin:$PATH
cd /public/gkxiao/sensaas_test/sh_test1
python /public/gkxiao/software/cadd_skills/sensaas_scaffold_hop/scripts/scaffold_hop.py \
    -ref ../tut_7jjg/7jjg_B_VCD.sdf \
    -atoms "2 3 4 5 22 23 18 20 21" \
    -db test -o out_test
```

## 输出（`-db test`，-l 2，p=24）

- 实际并发 worker 数 = 6（受 filterx 后的 6 个片段限制）；wall **21 s**（串行约 78 s）
- step 1：`lib1.sdf fgt 2`，待替换片段 SMILES `*c1cc(C2(*)CC2)nc(*)n1`
- 各库统计：`n_db_mols=9, n_filtered=6, n_built=4, n_hits=4, best=1.543`

`summary.tsv` / `summary.md` 的表：

| rank | score | db | src# | SMILES | formula |
|---|---|---|---|---|---|
| 1 | 1.543 | test | 1 | `C[C@@H]1COCCN1c1cc(S(C)(=O)=O)nc(-c2cccc3[nH]ccc23)n1` | C18H20N4O3S |
| 2 | 1.408 | test | 2 | `C[C@@H]1COCCN1c1nc(-c2cccc3[nH]ccc23)nc2c1ccn2S(C)(=O)=O` | C20H21N5O3S |
| 3 | 0.613 | test | 4 | `C[C@@H]1COCCN1c1cccc2c1cc(-c1cccc3[nH]ccc13)n2S(C)(=O)=O` | C22H23N3O3S |
| 4 | 0.574 | test | 3 | `[H]/N=c1\nc(S(C)(=O)=O)cc(N2CCOC[C@H]2C)n1-c1cccc2[nH]ccc12` | C18H21N5O3S |

解读：
- top-1 = 去环丙基嘧啶（与母核嘧啶同环系，非骨架跃迁）；
- top-2 = 吡咯并[2,3-d]嘧啶，**骨架跃迁**（–SO2– 落在吡咯 N），是文档中 AD1058 的 des-aza 类似物（测试库里只有普通吲哚）；
- 第 3/4 名是 N-磺酰基吲哚 与 MINOXIDIL 亚胺互变异构片段，两者随随机性互换（0.57–0.74）。

## 随机性（同一命令多次运行）

同一 `-db test` 命令的运行结果（`gfit+hfit`）：

| 运行 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| A（out_test） | 1.542 | 1.442 | 0.739 | 0.629 |
| B（out_test2） | 1.543 | 1.408 | 0.613 | 0.574 |
| tutorial 前几次 | 1.538 / 1.554 | 1.409 / 1.410 | 0.83 / 0.65 | 0.63 / 0.62 |

- top-1 结构始终是去环丙基嘧啶，分数 1.538–1.554；
- 第 2 名始终是吡咯并嘧啶骨架，但数值 0.86–1.44 波动较大；
- 第 3/4 在 N-磺酰基吲哚 与 MINOXIDIL 亚胺片段之间互换。
- 所以：**看结构 + 分数一起，不要只看小数**；`-l 4` 可降波动（耗时约翻倍）。

## 输出文件（out_test/）

```
db_test/                     # 该库完整中间产物（step2_bioisostere.log、meta-sensaas_fgt.out、…）
lib1.sdf make_fgts_aggreg.sdf libfgt_1..4.sdf
list-atoms.txt               # "2 3 4 5 22 23 18 20 21"
ref.sdf                      # 参比分子
step1_make_fgts_lib.log      # 含 "Results: lib1.sdf fgt 2"
merged_bioisosteres.sdf      # 4 条，属性 HOP_RANK/HOP_SCORE/HOP_DB/…/SENSAAS-SCORE
top_hits.sdf                 # 前 20（这里就是全部 4 条）
summary.tsv  summary.md  run_info.json
```

## 单库更大规模（`-db drug`，实测完成）

命令（`/public/gkxiao/sensaas_test/sh_drug/`）：

```bash
python /public/gkxiao/software/cadd_skills/sensaas_scaffold_hop/scripts/scaffold_hop.py \
    -ref ../tut_7jjg/7jjg_B_VCD.sdf -atoms "2 3 4 5 22 23 18 20 21" -db drug -o out_drug
```

- 库 4378 分子 → `filterx` 后 **854** 片段进入片段配准（并行 854 个 worker：`SENSAAS_PARALLEL=24`，`db_drug/.sensaas_par_*/w*`，18:07:09 → 18:16 ≈ 9 min）
- `ordered-catsensaas-filtered` 连接点位置检查后留下 **225** 个片段 → 重建 **225** 个完整分子（`225 built bioisosteres`）→ 完整分子 vs 参比重新配准（18:16 → 18:24 ≈ 8 min）→ 225 命中 → 去重后 **211** 个不同分子
- `run_info.json` 摘要：`n_filtered=854, n_built=225, n_hits=225, best=1.557, n_unique=211, wall_s=1019.0`（**16 min 59 s**，`-p 24`，128 核机）
- 与估算一致：全流程按 854 片段约 17 min（不是所有过滤片段都能过连接点检查，所以重建数 225 < 854）

Top 5（`out_drug/summary.md`）：

| rank | score | src# | SMILES | formula |
|---|---|---|---|---|
| 1 | 1.557 | 2 | `C[C@@H]1COCCN1c1cc(S(C)(=O)=O)nc(-c2cccc3[nH]ccc23)n1` | C18H20N4O3S |
| 2 | 1.483 | 5 | `C[C@@H]1COCCN1c1nc(-c2cccc3[nH]ccc23)nc(S(C)(=O)=O)n1` | C17H19N5O3S |
| 3 | 1.469 | 4 | `C[C@@H]1COCCN1c1oc(-c2cccc3[nH]ccc23)nc1S(C)(=O)=O` | C17H19N3O4S |
| 4 | 1.465 | 6 | `C[C@@H]1COCCN1c1nc(-c2cccc3[nH]ccc23)nc2c1ncn2S(C)(=O)=O` | C19H20N6O3S |
| 5 | 1.434 | 18 | `C[C@@H]1COCCN1c1nc(-c2cccc3[nH]ccc23)nc2c(S(C)(=O)=O)ncnc12` | C20H20N6O3S |

- top-1 与 `test` 库 top-1 是同一个分子（去环丙基嘧啶），分数 1.557（test 为 1.543）——两个库独立命中同一个结构，可视为该替换最稳的解；
- #2 仍为单环嘧啶，#3 换成噁唑环（–SO2Me 所在的嘧啶碳→噁唑的 5 位），#4–#6 为稠合 5/6 元含氮杂环（含 N–SO2Me），属骨架跃迁；
- 前 20 名都保留 `S(C)(=O)=O`（SO2Me 基团）与吲哚片段 `c2cccc3[nH]ccc23`——即流程保留了另外两个取代位上的基团、只换母核，符合预期。
- 进度观察：`ls db_drug/.sensaas_par_*/w*/matrix-sensaas.txt | wc -l`（片段配准阶段每完成一个片段多一个文件）。

## Windows 实测（`-db test`，2026-12-22）

- 环境：本机 Win11 + `miniforge3`，`conda env create -n sensaas26 -f environment.yml`（python 3.13.18 / rdkit 2026.09.2 / numpy 2.5.5 / open3d 0.20.0 / perl 5.44.0）；SENSAAS 仓库从服务器拷到本地（含 `db/test.sdf`、`examples/7jjg_B_VCD.sdf`）。
- 命令（conda 激活后的 cmd 与 git-bash 两种方式都跑通）：

```bat
call C:\Users\gkxiao\miniforge3\condabin\conda.bat activate sensaas26
set SENSAAS_DIR=C:\Users\gkxiao\WorkBuddy\2026-12-21-13-38-27\win_test\sensaas-bioisostere
python ...\cadd_skills\sensaas_scaffold_hop\scripts\scaffold_hop.py ^
    -ref sensaas-bioisostere\examples\7jjg_B_VCD.sdf -atoms "2 3 4 5 22 23 18 20 21" -db test -o out_test
```

- 3 次运行（`-p` 自动 = min(24, 16//4) = 4，本机 16 核）：**1 min 57 s / 1 min 53 s / 1 min 49 s**（其中 db 阶段 1 min 47 s ~ 1 min 55 s），同一台机 Linux 服务器（128 核，p=24）为 21 s。
- 结果与 Linux 一致（随机波动范围内）：4 条命中，`filtered 6 → built 4 → hits 4`；分数 1.548/1.404/0.644/0.547、1.535/1.400/0.752/0.639、1.553/1.079/0.719/0.655；top-1 恒为去环丙基嘧啶 `C[C@@H]1COCCN1c1cc(S(C)(=O)=O)nc(-c2cccc3[nH]ccc23)n1`。
- `merged_bioisosteres.sdf` 用 RDKit 回读 4 条，`HOP_SCORE/HOP_SMILES/_Name` 完整。
- 为了 Windows 做的脚本改动（`scaffold_hop.py`）：`_env_python()` 按 `bin/python`、`bin/python.exe`、`python.exe`、`Scripts/python.exe` 找 env python；`child_env()` 前置 `<env>/bin, <env>, <env>/Scripts, <env>/Library/bin`（存在者）；`ensure_rdkit()` 找不到 RDKit 会自动 re-exec 回 env python（Windows 下也验证过）。
