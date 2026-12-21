#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
meta-sensaas-par.py -- 按 source 分子并行的 meta-sensaas 封装（不改动上游脚本）

背景
----
meta-sensaas.py 的数据库模式（-l）外层是对 source 分子逐个循环、完全串行；
而单次 sensaas.py 调用已经由 Open3D 内部多线程（单调用可吃 ~70 核）。
所以在 128 核的机器上，用「多进程 + 每进程少量核」把外层片段循环铺开更划算。

做法
----
1. 把 source.sdf 拆成 n 个单分子 sdf（n = nbsdf(source)）；
2. 每个分子一个独立工作目录 w{j}，在其中调用
       python <meta-sensaas.py> <target> one.sdf -s <score_type> -l <loop>
   （必须独立 cwd：sensaas.py 固定写 slog / tran.txt / Source_tran.sdf /
     Source.xyzrgb ... 同名中间文件，共同目录会互相覆盖）；
3. 用 -p P 控制并发进程数；
4. 按 source 编号 1..n 的顺序把结果合并回串行版完全一样的三个输出文件：
       matrix-sensaas.txt   catsensaas.sdf   bestsensaas.sdf
   并打印同样的末行摘要。

随机性说明
----------
meta-sensaas.py 对每个分子调用 randomizesdf() 随机重取向，随机数来自全局伪随机流。
并行时每个 worker 各自从新的随机流开始，因此分子取向与串行不同，分数会有小幅波动
（实测 6 片段：|Δ mean score| <= 0.03），但统计等价、不改变量级结论。

用法
----
    python meta-sensaas-par.py <target.sdf> <source.sdf> [-s mean|source|target]
                               [-l N] [-p P] [-q] [--keep]

    -s / -l 与 meta-sensaas.py 完全相同；-r（repeat 模式）不适用，会退回串行执行。
    -p P    并发 worker 数（默认 16）
    -q      安静：只在最后打印摘要行（每 worker 的完整输出写入 par.log）
    --keep  保留临时目录（调试用）

meta-sensaas.py 的定位顺序：--meta PATH 参数 > 环境变量 SENSAAS_DIR >
脚本所在目录 > /public/gkxiao/software/sensaas-bioisostere
"""
import os
import sys
import re
import time
import shutil
import tempfile
import subprocess

USAGE = ("usage: meta-sensaas-par.py sdf-target-file-name sdf-source-file-name "
         "[-s {mean,source,target}] [-l N] [-p P] [-q] [--keep]\n")


def parse():
    if len(sys.argv) < 3:
        sys.stderr.write(USAGE)
        sys.exit(1)
    target, source = sys.argv[1], sys.argv[2]
    opt = dict(score_type="source", loop=1, repeat=1, p=16, quiet=False,
               keep=False, meta=None)
    i = 3
    while i < len(sys.argv):
        a = sys.argv[i]
        if a in ("-s", "-l", "-r", "-p", "--meta") and i + 1 < len(sys.argv):
            v = sys.argv[i + 1]
            if a == "-s":
                if v in ("mean", "source", "target"):
                    opt["score_type"] = v
            elif a == "-l":
                opt["loop"] = int(v)
            elif a == "-r":
                opt["repeat"] = int(v)
            elif a == "-p":
                opt["p"] = max(1, int(v))
            elif a == "--meta":
                opt["meta"] = v
            i += 2
            continue
        if a == "-q":
            opt["quiet"] = True
        elif a == "--keep":
            opt["keep"] = True
        i += 1
    return target, source, opt


def nbsdf(path):
    """与 meta-sensaas.py 的 nbsdf() 同口径：数 '$$$$' 行；非 sdf(.mol) 视为 1 个分子。"""
    n = 0
    with open(path, "r") as fh:
        for line in fh:
            if "$$$$" in line:
                n += 1
    return n or 1


def split_sdf(path, outdir):
    """按 meta-sensaas.py 的 searchsdfi() 同口径拆分（逐行累积到 '$$$$' 为止）。"""
    blocks, cur = [], []
    with open(path, "r") as fh:
        for line in fh:
            cur.append(line)
            if "$$$$" in line:
                blocks.append("".join(cur))
                cur = []
    if cur:                       # 无结尾 $$$$ 的 .mol 文件
        blocks.append("".join(cur) + "\n$$$$\n")
    paths = []
    for j, b in enumerate(blocks, 1):
        d = os.path.join(outdir, "w%d" % j)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, "one.sdf")
        with open(p, "w") as fh:
            fh.write(b)
        paths.append(p)
    return paths


def find_meta(opt):
    cand = []
    if opt["meta"]:
        cand.append(opt["meta"])
    if os.environ.get("SENSAAS_DIR"):
        cand.append(os.path.join(os.environ["SENSAAS_DIR"], "meta-sensaas.py"))
    here = os.path.dirname(os.path.abspath(__file__))
    cand.append(os.path.join(here, "meta-sensaas.py"))
    cand.append(os.path.join(here, os.pardir, "sensaas-bioisostere", "meta-sensaas.py"))
    cand.append("/public/gkxiao/software/sensaas-bioisostere/meta-sensaas.py")
    for c in cand:
        if os.path.isfile(c):
            return os.path.abspath(c)
    sys.stderr.write("meta-sensaas.py not found; tried:\n  " + "\n  ".join(cand) + "\n")
    sys.exit(1)


def main():
    target, source, opt = parse()
    target = os.path.abspath(target)
    source = os.path.abspath(source)
    meta = find_meta(opt)
    py = sys.executable
    env = dict(os.environ)
    env["PATH"] = os.path.dirname(py) + os.pathsep + env.get("PATH", "")

    n = nbsdf(source)
    # 串行退化情形：单分子 / 单进程 / repeat 模式（-r 仅支持单分子，并行无意义）
    if n == 1 or opt["p"] <= 1 or opt["repeat"] > 1:
        cmd = [py, meta, target, source, "-s", opt["score_type"],
               "-l", str(opt["loop"])]
        if opt["repeat"] > 1:
            cmd = [py, meta, target, source, "-r", str(opt["repeat"]),
                   "-s", opt["score_type"]]
        sys.exit(subprocess.call(cmd, env=env))

    work = tempfile.mkdtemp(prefix=".sensaas_par_", dir=os.getcwd())
    t0 = time.time()
    ones = split_sdf(source, work)
    logs = [os.path.join(work, "w%d" % j, "out.log") for j in range(1, n + 1)]

    todo = list(range(1, n + 1))
    running = []
    P = min(opt["p"], n)
    try:
        while todo or running:
            while todo and len(running) < P:
                j = todo.pop(0)
                wdir = os.path.join(work, "w%d" % j)
                cmd = [py, meta, target, os.path.relpath(ones[j - 1], wdir),
                       "-s", opt["score_type"], "-l", str(opt["loop"])]
                fh = open(logs[j - 1], "wb")
                pr = subprocess.Popen(cmd, cwd=wdir, env=env, stdout=fh, stderr=fh)
                running.append((j, pr, fh))
            time.sleep(0.05)
            for item in running[:]:
                j, pr, fh = item
                if pr.poll() is not None:
                    fh.close()
                    running.remove(item)
        # ---- 合并输出（严格按 source 顺序 1..n）----
        scores, best_score, best_j = [], -1.0, 1
        cat_out = open("catsensaas.sdf", "w")
        for j in range(1, n + 1):
            wdir = os.path.join(work, "w%d" % j)
            mfile = os.path.join(wdir, "matrix-sensaas.txt")
            s = None
            if os.path.isfile(mfile):
                with open(mfile, "r") as fh:
                    txt = fh.read().strip()
                if txt:
                    s = txt.split()[0]
            fail = False
            if s is None:
                s, fail = "0.000", True
            scores.append(s)
            # catsensaas.sdf: 成功取 worker 的输出，失败按原脚本语义回填 source 分子
            cat = os.path.join(wdir, "catsensaas.sdf")
            if not fail and os.path.isfile(cat) and os.path.getsize(cat) > 0:
                with open(cat, "r") as fh:
                    cat_out.write(fh.read())
            else:
                with open(ones[j - 1], "r") as fh:
                    cat_out.write(fh.read())
            if float(s) > best_score:
                best_score, best_j = float(s), j
        cat_out.close()
        with open("matrix-sensaas.txt", "w") as fh:
            fh.write("".join(" %s" % s for s in scores) + "\n")
        # bestsensaas.sdf = 全局最高分那个 worker 的 bestsensaas.sdf
        src_best = os.path.join(work, "w%d" % best_j, "bestsensaas.sdf")
        if os.path.isfile(src_best) and os.path.getsize(src_best) > 0:
            shutil.copyfile(src_best, "bestsensaas.sdf")
        # ---- 打印（按 source 顺序；完整输出另存 par.log）----
        plog = open("par.log", "w")
        for j in range(1, n + 1):
            if os.path.isfile(logs[j - 1]):
                with open(logs[j - 1], "r", errors="replace") as fh:
                    txt = fh.read()
                plog.write("===== source %d =====\n" % j + txt)
                if not opt["quiet"]:
                    sys.stdout.write(txt)
        plog.close()
        # 末行摘要：与 meta-sensaas.py 的 gfit/hfit 取值口径一致，取最优 source 的产物
        g = h = 0.0
        lastlog = logs[best_j - 1] if os.path.isfile(logs[best_j - 1]) else None
        if lastlog:
            with open(lastlog, "r", errors="replace") as fh:
                for line in fh:
                    m = re.search(r"gfithfit= ([0-9.]+) gfit= ([0-9.]+) hfit= ([0-9.]+)", line)
                    if m:
                        g, h = float(m.group(2)), float(m.group(3))
        sys.stdout.write("gfithfit= %.3f gfit= %.3f hfit= %.3f (target %d ; source %d ; "
                         "outputs: bestsensaas.sdf, catsensaas.sdf and matrix-sensaas.txt)\n"
                         % (best_score, g, h, 1, best_j))
        sys.stdout.write("[meta-sensaas-par] %d source molecules, -p %d, wall %.1f s\n"
                         % (n, P, time.time() - t0))
    finally:
        if not opt["keep"]:
            shutil.rmtree(work, ignore_errors=True)
        else:
            sys.stderr.write("[meta-sensaas-par] kept %s\n" % work)


if __name__ == "__main__":
    main()
