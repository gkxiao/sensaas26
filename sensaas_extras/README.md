# sensaas_extras —— 可选扩展脚本

本目录放**不改动上游源码**的外围封装。目前只有 1 个：`meta-sensaas-par.py`（按 source 片段并行）。

> **注意（2026-12-21 更新）**：`meta-sensaas.py` 现已**内置 `-p n`**（见根目录 README §3.1 / §4.1 H），
> `sensaas-bioisostere.pl` 全流程自动并行（默认 `min(16, CPU核数//8)`，用 `$SENSAAS_PARALLEL` 或 `-p n` 覆盖）。
> 本封装**不再必需**，仅在你想用未打补丁的原始 `meta-sensaas.py` 时使用；两者算法与输出格式一致。

## meta-sensaas-par.py：并行的 `meta-sensaas.py`

### 为什么要它

| 层 | 现状 |
|---|---|
| 内层：单次 `sensaas.py … optim` | **已多线程**（Open3D 内部 FPFH/RANSAC/Colored-ICP；128 核机上 `%CPU` ≈ 6950%，即 ~70 核；RSS ≈ 253 MB）。`OMP_NUM_THREADS` 无效（用的是 TBB/std::thread）。在 128 核机上限制到 ~64 核耗时仅 5.6→6.8 s，说明 ~64 核后收益饱和。 |
| 外层：`meta-sensaas.py` 的 `-l` 数据库模式 | **串行**（`while j < nbs` 逐个 source 分子调用 `sensaas.py`），平均只用 ~20 核。 |

### 做法

1. 把 `source.sdf` 拆成单分子 sdf；
2. 每个分子一个独立工作目录 `w{j}`，在其中调用
   `python <meta-sensaas.py> <target> one.sdf -s <score_type> -l <loop>`
   （必须独立 cwd：`sensaas.py` 固定写 `slog` / `tran.txt` / `Source_tran.sdf` / `Source.xyzrgb` 等同名中间文件）；
3. 用 `-p P` 控制并发数；
4. 按 source 编号 1..n 的顺序合并回与串行版完全相同的三个输出：
   `matrix-sensaas.txt`、`catsensaas.sdf`、`bestsensaas.sdf`，并打印同格式的末行摘要。

### 用法

```bash
python meta-sensaas-par.py <target.sdf> <source.sdf> [-s mean|source|target] [-l N] [-p P] [-q] [--keep]
```

| 参数 | 说明 |
|---|---|
| `-s` / `-l` | 与 `meta-sensaas.py` 完全相同 |
| `-p P` | 并发 worker 数，默认 16 |
| `-q` | 安静模式：只在最后打印摘要行；每个 worker 的完整输出写 `par.log` |
| `--keep` | 保留临时目录（调试） |
| `--meta PATH` | 指定 `meta-sensaas.py` 位置（默认依次找 `$SENSAAS_DIR`、脚本同目录、`../sensaas-bioisostere/`、`/public/gkxiao/software/sensaas-bioisostere/`） |
| `-r`（repeat 模式） | 不支持并行，自动退回串行 |

示例（等价于原来的 `python meta-sensaas.py referencex.sdf filterx.sdf -s mean -l 2`）：

```bash
python meta-sensaas-par.py referencex.sdf filterx.sdf -s mean -l 2 -p 16
```

### 实测（6 片段，`referencex.sdf` × `filterx.sdf`，`-s mean -l 2`）

| 方式 | wall | 加速 |
|---|---|---|
| 串行 `meta-sensaas.py` | 44.5 s | 1× |
| 并行 `-p 6`（6 片段） | 8.0 s | 5.6× |
| 并行 `-p 12`（12 片段，片段×2 测吞吐） | 10.3 s | 8.6× |
| 并行 `-p 24`（24 片段） | 15.9 s | 11.2× |

换算：drug 库 854 片段 串行 ≈ 1.8 h → 并行 ≈ 10–15 min；pdb3 库 5231 片段 ≈ 11 h → ≈ 1–1.3 h。

### 注意

- **分数会有小幅波动**：`meta-sensaas.py` 的 `randomizesdf()` 用全局伪随机流做随机重取向，并行时每个 worker
  各自从新的随机流开始（与多跑几次的波动同量级，实测 6 片段 |Δ| ≤ 0.14，top-1 不变）。
- 失败分子（`sensaas.py` 没产出有效 slog 行）按串行语义记 `0.000`，`catsensaas.sdf` 回填 source 分子。
- `bestsensaas.sdf` 取全局最高分那个 worker 的 `bestsensaas.sdf`。
- 内存：每 worker ≈ 0.25 GB（sensaas 阶段），`-p 24` 约 6 GB。
