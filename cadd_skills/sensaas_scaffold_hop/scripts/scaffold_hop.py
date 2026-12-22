#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scaffold_hop.py -- SENSAAS-Bioisostere scaffold hopping against the built-in fragment databases.

Input : a reference molecule (3D SDF), the atom indices (1-based, SDF atom block order,
        explicit H included) of the core to be replaced, and one or more databases.
Output: ranked, de-duplicated bioisosteric replacements (SDF + TSV + Markdown report).

Pipeline (official perl driver + python components of sensaas-bioisostere):

  step 1   perl lea3d-MAKE_FGTS_LIB.pl ref.sdf list-atoms.txt
           -> fragments of the reference (make_fgts_aggreg.sdf), and lib1.sdf = the
              linked fragment that contains the selected atoms ("Results: lib1.sdf fgt N")
  step 2   perl sensaas-bioisostere.pl ref.sdf fgt.sdf N <repo>/db/<db>.sdf      (one dir per db)
           -> filterx.py -> meta-sensaas.py -s mean -l 2 -> lea3d-ordered-catsensaas-filtered.pl
              -> build-bioisostere.py -> replacex.py -> lea3d-conformers.pl rdkitmin 1
              -> meta-sensaas.py <ref> build-bioisostereH-min.sdf -l 2
              -> ordered-catsensaas.py -> stripsdf.pl -> adddatablocksensaas.pl
           -> ordered-bioisosteres-lib.sdf / ordered-bioisosteres-lib-score.txt
  merge    union of all dbs, de-duplicated by canonical SMILES, sorted by SENSAAS-SCORE
           -> merged_bioisosteres.sdf, top_hits.sdf, summary.tsv, summary.md, run_info.json

meta-sensaas.py in this installation has the -p n parallel option: the number of concurrent
source molecules is passed via SENSAAS_PARALLEL (default 24 on a 128-core host).

The script re-execs itself with the sensaas26 python when RDKit is not importable.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

DEFAULT_ENV = "/public/gkxiao/software/miniforge3/envs/sensaas26"
DEFAULT_REPO = "/public/gkxiao/software/sensaas-bioisostere"
EST_S_PER_FRAG = 0.7          # seconds per filtered fragment (p=24, loop=2, mean; 128-core host)


# ----------------------------------------------------------------------------- helpers
def log(msg=""):
    print(msg, flush=True)


def die(msg, code=1):
    sys.stderr.write("ERROR: " + msg + "\n")
    sys.exit(code)


def fmt_dt(sec):
    sec = int(round(sec))
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    if h:
        return "%d h %d min" % (h, m)
    if m:
        return "%d min %d s" % (m, s)
    return "%d s" % s


def md5_text(text):
    return hashlib.md5(text.encode("utf-8", "replace")).hexdigest()


def _env_dirs():
    """Directories of the sensaas26 env that must be first on PATH.

    linux layout: <env>/bin ; windows layout: <env> (python.exe), <env>/Scripts,
    <env>/bin (perl.exe + perl544.dll), <env>/Library/bin.
    """
    env_dir = os.environ.get("SENSAAS_ENV", DEFAULT_ENV)
    out = []
    for sub in ("bin", "", "Scripts", "Library/bin", "Library/usr/bin"):
        d = os.path.join(env_dir, sub) if sub else env_dir
        if os.path.isdir(d) and d not in out:
            out.append(d)
    return out


def _env_python():
    """python executable of the sensaas26 env (posix or windows layout)."""
    env_dir = os.environ.get("SENSAAS_ENV", DEFAULT_ENV)
    for sub, exe in (("bin", "python"), ("bin", "python.exe"),
                     ("", "python.exe"), ("Scripts", "python.exe")):
        p = os.path.join(env_dir, sub, exe) if sub else os.path.join(env_dir, exe)
        if os.path.isfile(p):
            return p
    return None


def ensure_rdkit():
    """Make sure RDKit is importable; otherwise re-exec with the sensaas26 python."""
    try:
        import rdkit  # noqa: F401
        from rdkit import RDLogger
        RDLogger.DisableLog("rdApp.*")
        return
    except Exception:
        pass
    if os.environ.get("SCAFFOLD_HOP_REEXEC") == "1":
        die("RDKit is not importable. Use the sensaas26 python:\n"
            "  export PATH=%s/bin:$PATH" % os.environ.get("SENSAAS_ENV", DEFAULT_ENV))
    py = os.environ.get("SENSAAS_PY") or _env_python()
    if py and os.path.isfile(py) and os.path.abspath(py) != os.path.abspath(sys.executable):
        env = dict(os.environ)
        env["SCAFFOLD_HOP_REEXEC"] = "1"
        os.execve(py, [py, os.path.abspath(__file__)] + sys.argv[1:], env)
    die("RDKit is not importable; run this script with the sensaas26 python "
        "(set SENSAAS_ENV to the env dir, e.g. SENSAAS_ENV=%s)" %
        os.environ.get("SENSAAS_ENV", DEFAULT_ENV))


def child_env(p):
    """Environment for the perl/python children: sensaas26 env dirs first on PATH."""
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join(_env_dirs() + [env.get("PATH", "")])
    env.setdefault("PYTHONWARNINGS", "ignore::SyntaxWarning")
    env["SENSAAS_PARALLEL"] = str(int(p))
    return env


# ----------------------------------------------------------------------------- SDF input
def read_first_record(path):
    """Return the text of the first SDF record (up to and including its '$$$$' line)."""
    with open(path, "r", errors="replace") as fh:
        txt = fh.read()
    m = re.search(r"^\$\$\$\$\s*$", txt, re.M)
    if m:
        rec = txt[:m.end()]
        n_total = len(re.findall(r"^\$\$\$\$\s*$", txt, re.M))
        if n_total > 1:
            log("  [warn] %s has %d records; only the first one is used" % (path, n_total))
    else:                                    # .mol-like file without $$$$
        rec = txt
    if not rec.endswith("\n"):
        rec += "\n"
    if "$$$$" not in rec:
        rec = rec.rstrip("\n") + "\n$$$$\n"
    return rec


def parse_v2000(rec):
    """Parse the V2000 atom block of one SDF record -> (natoms, nbonds, [elements])."""
    lines = rec.split("\n")
    if len(lines) < 5:
        die("SDF record too short / unreadable")
    counts = lines[3]
    if "V3000" in counts:
        die("V3000 SDF is not supported by the lea3d perl pipeline; convert to V2000 first "
            "(e.g. RDKit with default writer)")
    natoms = int(counts[0:3])
    nbonds = int(counts[3:6])
    elems = []
    for i in range(natoms):
        l = lines[4 + i]
        e = l[31:34].strip() if len(l) >= 34 else ""
        if not e:
            parts = l.split()
            e = parts[3] if len(parts) > 3 else "?"
        elems.append(e)
    return natoms, nbonds, elems


def parse_atom_spec(spec):
    """'2 3 4 5 22 23' | '2,3,4' | '1-5' | '@file.txt' -> ordered unique list of ints."""
    if spec.startswith("@"):
        p = spec[1:]
        if not os.path.isfile(p):
            die("atom list file not found: %s" % p)
        with open(p, "r", errors="replace") as fh:
            spec = fh.read()
    spec = re.sub(r"[,;]+", " ", spec)
    out = []
    for tok in spec.split():
        if re.fullmatch(r"\d+", tok):
            out.append(int(tok))
        elif re.fullmatch(r"\d+-\d+", tok):
            a, b = (int(x) for x in tok.split("-"))
            if b < a:
                a, b = b, a
            out.extend(range(a, b + 1))
        else:
            die("cannot parse atom index token: %r (use e.g. \"2 3 4 5\" or 1-5 or @file.txt)" % tok)
    seen = set()
    idx = []
    for a in out:
        if a not in seen:
            seen.add(a)
            idx.append(a)
    if not idx:
        die("empty atom list")
    return idx


# ----------------------------------------------------------------------------- databases
def db_dir(repo):
    return os.path.join(repo, "db")


def count_sdf_mols(path):
    n = 0
    with open(path, "rb") as fh:
        for line in fh:
            if b"$$$$" in line:
                n += 1
    return n


def resolve_dbs(spec, repo):
    d = db_dir(repo)
    avail = sorted(f[:-4] for f in os.listdir(d) if f.endswith(".sdf"))
    if spec is None or spec.strip() == "" or spec.strip().lower() in ("all", "*", "默认", "全库"):
        dbs = avail
        explicit = False
    else:
        dbs = [s for s in re.split(r"[,\s]+", spec.strip()) if s]
        explicit = True
    bad = [x for x in dbs if x not in avail]
    if bad:
        die("unknown database(s): %s\navailable: %s" % (", ".join(bad), ", ".join(avail)))
    if not explicit:
        dbs = sorted(dbs, key=lambda n: os.path.getsize(os.path.join(d, n + ".sdf")))
    return dbs, avail


# ----------------------------------------------------------------------------- step 1
def run_step1(outdir, ref_path, idx, repo, env):
    """lea3d-MAKE_FGTS_LIB.pl -> (fgt_file, fgt_no, fgt_smiles)."""
    log("[1/3] fragmenting the reference and locating the core to replace ...")
    rec = read_first_record(ref_path)
    with open(os.path.join(outdir, "ref.sdf"), "w") as fh:
        fh.write(rec)
    with open(os.path.join(outdir, "list-atoms.txt"), "w") as fh:
        fh.write(" ".join(str(a) for a in idx) + "\n")
    cmd = ["perl", os.path.join(repo, "lea3d-MAKE_FGTS_LIB.pl"), "ref.sdf", "list-atoms.txt"]
    p = subprocess.run(cmd, cwd=outdir, env=env, capture_output=True, text=True, errors="replace")
    logtxt = p.stdout + (("\n--- stderr ---\n" + p.stderr) if p.stderr.strip() else "")
    with open(os.path.join(outdir, "step1_make_fgts_lib.log"), "w") as fh:
        fh.write(logtxt)
    m = re.search(r"^Results:\s*$", logtxt, re.M)
    cands = []
    if m:
        for line in logtxt[m.end():].split("\n"):
            mm = re.match(r"^\s*(\S+\.sdf)\s+fgt\s+(\d+)\s*$", line)
            if mm:
                cands.append((mm.group(1), int(mm.group(2))))
    ok = [(f, n) for (f, n) in cands if os.path.isfile(os.path.join(outdir, f))]
    if not ok:
        die("lea3d-MAKE_FGTS_LIB.pl did not report any usable 'xxx.sdf fgt N' result.\n"
            "See %s\n--- step1 log ---\n%s" % (os.path.join(outdir, "step1_make_fgts_lib.log"), logtxt))
    pick = next((x for x in ok if x[0] == "lib1.sdf"), ok[0])
    fgt_file, fgt_no = pick

    # SMILES of the fragment to replace (record #fgt_no of fgt_file)
    fgt_smi = ""
    try:
        from rdkit import Chem
        p_fgt = os.path.join(outdir, fgt_file)
        mols = list(Chem.SDMolSupplier(p_fgt, removeHs=False, sanitize=True))
        if fgt_no > len(mols) or (1 <= fgt_no <= len(mols) and mols[fgt_no - 1] is None):
            mols = list(Chem.SDMolSupplier(p_fgt, removeHs=False, sanitize=False))
        if 1 <= fgt_no <= len(mols) and mols[fgt_no - 1] is not None:
            fgt_smi = Chem.MolToSmiles(mols[fgt_no - 1])
            try:
                fgt_smi_clean = Chem.MolToSmiles(Chem.RemoveHs(mols[fgt_no - 1]))
                fgt_smi = fgt_smi_clean or fgt_smi
            except Exception:
                pass
    except Exception:
        pass
    log("      -> %s fgt %d%s" % (fgt_file, fgt_no, ("   SMILES: " + fgt_smi) if fgt_smi else ""))
    if len(ok) > 1:
        log("      [note] several matches reported: %s (using %s fgt %d)"
            % (", ".join("%s fgt %d" % x for x in ok), fgt_file, fgt_no))
    return fgt_file, fgt_no, fgt_smi


# ----------------------------------------------------------------------------- step 2
def parse_step2_log(logtxt):
    st = {}
    m = re.search(r"Library:\s+(\d+)\s+fragments", logtxt)
    if m:
        st["n_filtered"] = int(m.group(1))
    m = re.search(r"(\d+)\s+built bioisosteres", logtxt)
    if m:
        st["n_built"] = int(m.group(1))
    m = re.search(r"Visualize the (\d+) aligned bioisosteres", logtxt)
    if m:
        st["n_hits"] = int(m.group(1))
    return st


def run_db(outdir, dbname, dbfile, repo, env, fgt_path, fgt_no, loop, ctx, force):
    """Run sensaas-bioisostere.pl for one database inside its own directory. Returns status dict."""
    wd = os.path.join(outdir, "db_" + dbname)
    os.makedirs(wd, exist_ok=True)
    statusp = os.path.join(wd, "status.json")
    key = {"ref_md5": ctx["ref_md5"], "atoms": ctx["atoms"], "fgt_no": fgt_no, "loop": loop}

    if (not force) and os.path.isfile(statusp):
        try:
            st = json.load(open(statusp))
            if all(st.get(k) == v for k, v in key.items()) and os.path.isfile(
                    os.path.join(wd, "ordered-bioisosteres-lib-score.txt")):
                log("      [resume] %s already done (best %s, %s) -> reusing"
                    % (dbname, st.get("best"), fmt_dt(st.get("wall_s", 0))))
                st["reused"] = True
                return st
        except Exception:
            pass

    shutil.copyfile(os.path.join(outdir, "ref.sdf"), os.path.join(wd, "ref.sdf"))
    shutil.copyfile(fgt_path, os.path.join(wd, "fgt.sdf"))
    logp = os.path.join(wd, "step2_bioisostere.log")
    t0 = time.time()
    cmd = ["perl", os.path.join(repo, "sensaas-bioisostere.pl"), "ref.sdf", "fgt.sdf",
           str(fgt_no), dbfile]
    with open(logp, "w") as lf:
        rc = subprocess.run(cmd, cwd=wd, env=env, stdout=lf, stderr=subprocess.STDOUT).returncode
    wall = time.time() - t0
    logtxt = open(logp, "r", errors="replace").read()

    if rc != 0:
        tail = "\n".join(logtxt.strip().split("\n")[-15:])
        die("sensaas-bioisostere.pl failed on db '%s' (rc=%d). Log: %s\n%s" % (dbname, rc, logp, tail))

    st = {"db": dbname, "db_file": dbfile, "wall_s": round(wall, 1)}
    st.update(key)
    st.update(parse_step2_log(logtxt))

    sf = os.path.join(wd, "ordered-bioisosteres-lib-score.txt")
    if os.path.isfile(sf):
        rows = []
        for line in open(sf):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) >= 2:
                rows.append((int(parts[0]), float(parts[1])))
        st["n_hits"] = len(rows)
        st["best"] = max(s for _, s in rows) if rows else None
    else:
        st.setdefault("n_hits", 0)
        st["best"] = None
    st["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    json.dump(st, open(statusp, "w"), indent=1, ensure_ascii=False)
    log("      -> %-6s filtered %-5s built %-5s hits %-5s best %-6s  %s"
        % (dbname, st.get("n_filtered", "?"), st.get("n_built", "?"), st.get("n_hits", "?"),
           st.get("best"), fmt_dt(wall)))
    return st


# ----------------------------------------------------------------------------- merge
def collect_hits(outdir, dbs):
    """Read every db's ordered-bioisosteres-lib.{sdf,score} -> list of hit dicts (with RDKit mol)."""
    from rdkit import Chem
    from rdkit.Chem import Descriptors, rdMolDescriptors
    from rdkit import RDLogger
    RDLogger.DisableLog("rdApp.*")

    hits = []
    for db in dbs:
        wd = os.path.join(outdir, "db_" + db)
        sf = os.path.join(wd, "ordered-bioisosteres-lib-score.txt")
        df = os.path.join(wd, "ordered-bioisosteres-lib.sdf")
        if not (os.path.isfile(sf) and os.path.isfile(df)):
            log("  [warn] %s: no result files -> skipped" % db)
            continue
        scores = []
        for line in open(sf):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) >= 2:
                scores.append((int(parts[0]), float(parts[1])))
        mols = list(Chem.SDMolSupplier(df, removeHs=False))
        n = min(len(mols), len(scores))
        if len(mols) != len(scores):
            log("  [warn] %s: %d sdf records vs %d score rows -> using first %d"
                % (db, len(mols), len(scores), n))
        nmiss = 0
        for i in range(n):
            mol = mols[i]
            src, score = scores[i]
            if mol is None:
                nmiss += 1
                continue
            mh = Chem.RemoveHs(mol)
            try:
                smi = Chem.MolToSmiles(mh)
            except Exception:
                smi = ""
            try:
                formula = rdMolDescriptors.CalcMolFormula(mh)
                mw = round(Descriptors.MolWt(mh), 2)
            except Exception:
                formula, mw = "", None
            hits.append({"db": db, "src": src, "score": score, "smiles": smi,
                         "formula": formula, "mw": mw, "mol": mol})
        if nmiss:
            log("  [warn] %s: %d molecule(s) unreadable by RDKit (skipped)" % (db, nmiss))
    return hits


def merge_hits(hits, db_order):
    """De-duplicate by canonical SMILES; keep the highest score; record all occurrences."""
    best = {}
    for h in hits:
        key = h["smiles"] or ("__nosmi__%s_%d" % (h["db"], h["src"]))
        cur = best.get(key)
        occ = "%s#%d:%.3f" % (h["db"], h["src"], h["score"])
        if cur is None:
            h["found_in"] = [occ]
            best[key] = h
        else:
            cur["found_in"].append(occ)
            if h["score"] > cur["score"]:
                h["found_in"] = cur["found_in"]
                best[key] = h
    rows = list(best.values())
    rows.sort(key=lambda r: (-r["score"], db_order.index(r["db"]), r["src"]))
    return rows


def write_outputs(outdir, rows, args, info, ctx, top):
    from rdkit import Chem

    # ---- merged sdf (all unique hits, ranked)
    w = Chem.SDWriter(os.path.join(outdir, "merged_bioisosteres.sdf"))
    try:
        w.SetKekulize(False)
    except Exception:
        pass
    kept = 0
    for rank, r in enumerate(rows, 1):
        mol = Chem.Mol(r["mol"])
        name = "hop%04d|%s|%d|%.3f" % (rank, r["db"], r["src"], r["score"])
        mol.SetProp("_Name", name)
        mol.SetProp("SENSAAS-SCORE", "%.3f" % r["score"])
        mol.SetProp("HOP_RANK", str(rank))
        mol.SetProp("HOP_SCORE", "%.3f" % r["score"])
        mol.SetProp("HOP_DB", r["db"])
        mol.SetProp("HOP_DB_SOURCE_NUMBER", str(r["src"]))
        mol.SetProp("HOP_SMILES", r["smiles"])
        mol.SetProp("HOP_FORMULA", r["formula"])
        mol.SetProp("HOP_MW", "" if r["mw"] is None else str(r["mw"]))
        mol.SetProp("HOP_FOUND_IN", ";".join(r["found_in"]))
        try:
            w.write(mol)
            r["rank"] = rank
            kept += 1
        except Exception as e:
            log("  [warn] could not write rank %d: %s" % (rank, e))
    w.close()
    rows = [r for r in rows if "rank" in r]

    # ---- top hits sdf
    wt = Chem.SDWriter(os.path.join(outdir, "top_hits.sdf"))
    try:
        wt.SetKekulize(False)
    except Exception:
        pass
    for r in rows[:top]:
        mol = Chem.Mol(r["mol"])
        mol.SetProp("_Name", "hop%04d|%s|%d|%.3f" % (r["rank"], r["db"], r["src"], r["score"]))
        for k, v in [("SENSAAS-SCORE", "%.3f" % r["score"]), ("HOP_RANK", str(r["rank"])),
                     ("HOP_DB", r["db"]), ("HOP_DB_SOURCE_NUMBER", str(r["src"])),
                     ("HOP_SMILES", r["smiles"]), ("HOP_FOUND_IN", ";".join(r["found_in"]))]:
            mol.SetProp(k, v)
        try:
            wt.write(mol)
        except Exception:
            pass
    wt.close()

    # ---- tsv
    with open(os.path.join(outdir, "summary.tsv"), "w") as fh:
        fh.write("rank\tscore\tdb\tdb_source_number\tsmiles\tformula\tmw\tfound_in\n")
        for r in rows:
            fh.write("%d\t%.3f\t%s\t%d\t%s\t%s\t%s\t%s\n"
                     % (r["rank"], r["score"], r["db"], r["src"], r["smiles"], r["formula"],
                        "" if r["mw"] is None else r["mw"], ";".join(r["found_in"])))

    # ---- markdown
    L = []
    L.append("# SENSAAS scaffold-hop 结果\n")
    L.append("- 参比分子: `%s`（%d 个原子，其中重原子 %d 个）"
             % (os.path.basename(args.ref), ctx["natoms"], ctx["natoms_heavy"]))
    L.append("- 替换原子（1-based，SDF 原子块顺序%s）: `%s`（%d 个，其中重原子 %d 个）"
             % ("，含氢" if ctx["natoms"] > ctx["natoms_heavy"] else "，无显式氢",
                ctx["atoms"], len(ctx["atoms_list"]), ctx["sel_heavy"]))
    L.append("- 被替换片段: `%s` fgt %d%s"
             % (ctx["fgt_file"], ctx["fgt_no"],
                ("，SMILES `%s`" % ctx["fgt_smiles"]) if ctx["fgt_smiles"] else ""))
    L.append("- 数据库（按此顺序）: %s" % ", ".join("`%s`" % d for d in ctx["dbs"]))
    L.append("- 参数: `-s mean -l %d`，并行 `-p %d`（SENSAAS_PARALLEL）" % (ctx["loop"], ctx["p"]))
    L.append("- 总用时: %s；共 %d 条库内命中 → 去重后 **%d** 个不同分子"
             % (fmt_dt(info["elapsed_s"]), info["n_hits_raw"], len(rows)))
    L.append("")
    L.append("## 各库统计\n")
    L.append("| 库 | 库片段数(分子) | 取代位达标 | 重建数 | 命中数 | 最高分 | 用时 |")
    L.append("|---|---|---|---|---|---|---|")
    for d in ctx["dbs"]:
        st = info["dbs"].get(d, {})
        L.append("| `%s` | %s | %s | %s | %s | %s | %s |"
                 % (d, st.get("n_db_mols", "?"), st.get("n_filtered", "?"), st.get("n_built", "?"),
                    st.get("n_hits", "?"), st.get("best", "—"), fmt_dt(st.get("wall_s", 0))))
    L.append("")
    L.append("## Top %d（按 SENSAAS-SCORE 降序，已按 canonical SMILES 去重）\n" % top)
    L.append("| 名次 | SENSAAS-SCORE | 库 | 库内源编号 | SMILES | 分子式 | 也出现在 |")
    L.append("|---|---|---|---|---|---|---|")
    for r in rows[:top]:
        also = "; ".join(x for x in r["found_in"] if not x.startswith("%s#" % r["db"])) or "—"
        L.append("| %d | %.3f | `%s` | %d | `%s` | %s | %s |"
                 % (r["rank"], r["score"], r["db"], r["src"], r["smiles"], r["formula"], also))
    L.append("")
    L.append("> SENSAAS-SCORE = gfit + hfit ∈ [0, 2]（形状几何拟合 + 药效团颜色拟合，各 0–1）。")
    L.append("> 经验上 ≥ 1 才算“命中”，但本流程 `ordered-catsensaas.py` 默认 cutoff=0，低于 1 的也会输出，请按分数与化学合理性自筛。")
    L.append("> 结果依赖 `randomizesdf` 随机重取向：重跑分数会小幅波动（top 结构通常稳定）。")
    L.append("")
    L.append("## 文件\n")
    L.append("| 文件 | 内容 |")
    L.append("|---|---|")
    L.append("| `merged_bioisosteres.sdf` | 全部去重后的对齐分子（按分数降序），属性 HOP_RANK / HOP_SCORE / HOP_DB / HOP_DB_SOURCE_NUMBER / HOP_SMILES / HOP_FORMULA / HOP_MW / HOP_FOUND_IN / SENSAAS-SCORE |")
    L.append("| `top_hits.sdf` | 前 %d 名 |" % top)
    L.append("| `summary.tsv` | 汇总表（同下表，全量） |")
    L.append("| `summary.md` | 本报告 |")
    L.append("| `run_info.json` | 参数、各库统计、耗时 |")
    L.append("| `list-atoms.txt` | 传入的原子索引文件 |")
    L.append("| `step1_make_fgts_lib.log` | 拆片段日志（含 `Results:` 行） |")
    L.append("| `db_<name>/` | 每个库的完整中间产物（`step2_bioisostere.log`、`meta-sensaas_fgt.out`、`ordered-bioisosteres-lib.sdf` …） |")
    with open(os.path.join(outdir, "summary.md"), "w") as fh:
        fh.write("\n".join(L) + "\n")
    return rows


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(
        description="SENSAAS-Bioisostere scaffold hopping over the built-in fragment databases",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("-ref", required=False, help="reference molecule, 3D SDF (explicit H recommended)")
    ap.add_argument("-atoms", required=False,
                    help="scaffold atom indices to replace, 1-based SDF atom order: "
                         "\"2 3 4 5 22 23 18 20 21\", \"2,3,4\", \"1-5\" or @file.txt")
    ap.add_argument("-db", default="all",
                    help="database name(s), comma separated: test, drug, drug2, drug3, pdb, pdb2, pdb3; "
                         "or 'all' (= every db/*.sdf)")
    ap.add_argument("-o", "--outdir", default=None,
                    help="output directory (default: <ref_stem>_scaffold_hop)")
    ap.add_argument("-p", type=int, default=0,
                    help="parallel workers (SENSAAS_PARALLEL); 0 = auto = min(24, max(1, cpu//4))")
    ap.add_argument("-l", "--loop", type=int, default=2, help="meta-sensaas -l value")
    ap.add_argument("--top", type=int, default=20, help="number of top hits in top_hits.sdf / report table")
    ap.add_argument("--force", action="store_true", help="re-run databases even if status.json says done")
    ap.add_argument("--list-db", action="store_true", help="list available databases and exit")
    args = ap.parse_args()

    repo = os.environ.get("SENSAAS_DIR", DEFAULT_REPO)
    if not os.path.isfile(os.path.join(repo, "sensaas-bioisostere.pl")):
        die("sensaas-bioisostere repo not found at %s (set SENSAAS_DIR)" % repo)

    if args.list_db:
        dbs, avail = resolve_dbs("all", repo)
        log("databases in %s:" % db_dir(repo))
        for n in avail:
            p = os.path.join(db_dir(repo), n + ".sdf")
            log("  %-6s %6d molecules  %8.1f MB" % (n, count_sdf_mols(p), os.path.getsize(p) / 1e6))
        return
    if not args.ref or not args.atoms:
        ap.error("-ref and -atoms are required")

    ensure_rdkit()
    from rdkit import Chem  # noqa: F401

    ref_path = os.path.abspath(args.ref)
    if not os.path.isfile(ref_path):
        die("reference file not found: %s" % ref_path)
    atoms = parse_atom_spec(args.atoms)
    rec = read_first_record(ref_path)
    natoms, nbonds, elems = parse_v2000(rec)
    bad = [a for a in atoms if a < 1 or a > natoms]
    if bad:
        die("atom index out of range: %s (the reference has %d atoms, 1-based)" % (bad, natoms))
    natoms_heavy = sum(1 for e in elems if e not in ("H", "D", "T"))
    sel_heavy = sum(1 for a in atoms if elems[a - 1] not in ("H", "D", "T"))
    if natoms == natoms_heavy:
        log("  [warn] the reference has NO explicit hydrogens. The lea3d pipeline normally expects "
            "explicit H (atom numbering then includes H). Consider AddHs(addCoords=True) first.")
    if sel_heavy < len(atoms):
        log("  [warn] %d of the selected atoms are hydrogens; usually only heavy atoms are needed"
            % (len(atoms) - sel_heavy))

    stem = os.path.splitext(os.path.basename(ref_path))[0]
    outdir = os.path.abspath(args.outdir or (stem + "_scaffold_hop"))
    os.makedirs(outdir, exist_ok=True)

    dbs, _avail = resolve_dbs(args.db, repo)
    if args.p <= 0:
        args.p = max(1, min(24, (os.cpu_count() or 8) // 4))
    env = child_env(args.p)

    log("reference : %s  (%d atoms, %d heavy)" % (ref_path, natoms, natoms_heavy))
    log("atoms     : %s  (%d selected, %d heavy)" % (" ".join(map(str, atoms)), len(atoms), sel_heavy))
    log("databases : %s" % ", ".join(dbs))
    log("outdir    : %s" % outdir)
    log("parallel  : -p %d, -l %d" % (args.p, args.loop))

    t_start = time.time()
    fgt_file, fgt_no, fgt_smi = run_step1(outdir, ref_path, atoms, repo, env)

    ctx = {"ref_md5": md5_text(rec), "atoms": " ".join(map(str, atoms)), "fgt_no": fgt_no,
           "loop": args.loop, "natoms": natoms, "natoms_heavy": natoms_heavy,
           "atoms_list": atoms, "sel_heavy": sel_heavy, "fgt_file": fgt_file,
           "fgt_smiles": fgt_smi, "dbs": dbs, "p": args.p}

    log("[2/3] screening %d database(s) with sensaas-bioisostere.pl ..." % len(dbs))
    info = {"ref": ref_path, "ref_md5": ctx["ref_md5"], "atoms": atoms, "dbs": {},
            "p": args.p, "loop": args.loop, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    for d in dbs:
        dbfile = os.path.join(db_dir(repo), d + ".sdf")
        log("  -- db `%s`: %s (%d molecules)" % (d, dbfile, count_sdf_mols(dbfile)))
        st = run_db(outdir, d, dbfile, repo, env, os.path.join(outdir, fgt_file), fgt_no,
                    args.loop, ctx, args.force)
        st["n_db_mols"] = count_sdf_mols(dbfile)
        info["dbs"][d] = st
        json.dump(info, open(os.path.join(outdir, "run_info.json"), "w"), indent=1, ensure_ascii=False)

    log("[3/3] merging + de-duplicating results ...")
    hits = collect_hits(outdir, dbs)
    rows = merge_hits(hits, dbs)
    if not rows:
        die("no hits collected from any database (see db_*/step2_bioisostere.log)")
    info["n_hits_raw"] = len(hits)
    reused_s = sum(info["dbs"][d].get("wall_s", 0) for d in dbs if info["dbs"][d].get("reused"))
    info["elapsed_s"] = round(time.time() - t_start + reused_s, 1)
    info["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    rows = write_outputs(outdir, rows, args, info, ctx, args.top)
    info["n_unique"] = len(rows)
    json.dump(info, open(os.path.join(outdir, "run_info.json"), "w"), indent=1, ensure_ascii=False)

    # ---- console summary
    log("")
    log("Top %d (SENSAAS-SCORE = gfit+hfit, 0-2):" % min(args.top, len(rows)))
    for r in rows[:min(args.top, len(rows))]:
        log("  %2d  %.3f  %-6s #%-4d  %s" % (r["rank"], r["score"], r["db"], r["src"], r["smiles"]))
    log("")
    log("Done: %d raw hits -> %d unique molecules, best %.3f, total %s"
        % (len(hits), len(rows), rows[0]["score"], fmt_dt(info["elapsed_s"])))
    log("Outputs in %s:" % outdir)
    for f in ["merged_bioisosteres.sdf", "top_hits.sdf", "summary.tsv", "summary.md", "run_info.json"]:
        log("  %s" % os.path.join(outdir, f))


if __name__ == "__main__":
    main()
