#!/usr/bin/env python3
# Python port of lea3d-ordered-catsensaas-filtered.pl
#   usage: ordered_catsensaas_filtered.py <matrix-sensaas.txt> <catsensaas.sdf> <reference.sdf> [nb required matching X]
#
# Sorts the solutions by score (descending), checks that the X dummy atoms of each
# solution are within 1.0 A (or 3.5 A when >1 X) of the X dummy atoms of the
# reference, and rewrites the POINTS / ORIGIN datablocks with the matched anchors.
# Outputs: ordered-filtered-matrix-sensaas.txt and ordered-filtered-catsensaas.sdf
import math
import os
import sys


def iter_records(lines):
    rec = []
    for ln in lines:
        rec.append(ln)
        if "$$$$" in ln:
            yield rec
            rec = []
    if rec:
        yield rec


def _counts(line):
    try:
        n = int(line[0:3])
        m = int(line[3:6])
        if n >= 0 and m >= 0:
            return n, m
    except (ValueError, IndexError):
        pass
    t = line.split()
    if len(t) >= 2:
        try:
            return int(t[0]), int(t[1])
        except ValueError:
            pass
    return 0, 0


def _bond(line):
    try:
        a1 = int(line[0:3])
        a2 = int(line[3:6])
        if a1 > 0 and a2 > 0:
            return a1, a2
    except (ValueError, IndexError):
        pass
    t = line.split()
    try:
        return int(t[0]), int(t[1])
    except (ValueError, IndexError):
        return 0, 0


def _block_value(rec, key):
    """index + value of the data line following a '> <key>' header (-1, '' if absent)."""
    flag = False
    for i, ln in enumerate(rec):
        if flag:
            toks = ln.split()
            if toks:
                return i, toks[0]
        if ln.startswith(">") and key in ln:
            flag = True
    return -1, ""


def parse_mol(rec):
    natoms, nbonds = _counts(rec[3]) if len(rec) > 3 else (0, 0)
    sym = [""] * (natoms + 1)
    xs = [0.0] * (natoms + 1)
    ys = [0.0] * (natoms + 1)
    zs = [0.0] * (natoms + 1)
    for i in range(1, natoms + 1):
        k = 3 + i
        if k >= len(rec):
            break
        t = rec[k].split()
        if len(t) < 4:
            continue
        # perl: sprintf "%4.2f" -> coordinates are rounded to 2 decimals before
        # the X-X distance check
        xs[i] = float("%.2f" % float(t[0]))
        ys[i] = float("%.2f" % float(t[1]))
        zs[i] = float("%.2f" % float(t[2]))
        sym[i] = t[3]
    xlinked = {}
    for j in range(nbonds):
        k = 3 + natoms + 1 + j
        if k >= len(rec):
            break
        a1, a2 = _bond(rec[k])
        if a1 <= 0 or a2 <= 0 or a1 > natoms or a2 > natoms:
            continue
        if sym[a1] == "X":
            xlinked[a1] = a2
        elif sym[a2] == "X":
            xlinked[a2] = a1
    pidx, pval = _block_value(rec, "POINTS")
    oidx, oval = _block_value(rec, "ORIGIN")
    return dict(rec=rec, natoms=natoms, sym=sym, x=xs, y=ys, z=zs,
                xlinked=xlinked, point=pval, origin=oval,
                pidx=pidx, oidx=oidx)


def count_x(path):
    n = 0
    with open(path, "r", errors="replace") as fh:
        for rec in iter_records(fh):
            m = parse_mol(rec)
            for i in range(1, m["natoms"] + 1):
                if m["sym"][i] == "X":
                    n += 1
    return n


def main():
    argv = sys.argv[1:]
    if len(argv) < 3:
        sys.exit("usage: .pl <matrix-sensaas.txt> <catsensaas.sdf> <reference.sdf file for identifying X positions> "
                 "<(option) number of required corresponding X (default = count the number of X in reference.sdf)>\n"
                 "<>.pl matrix-sensaas.txt catsensaas.sdf reference.sdf ")
    f, sdf, ref = argv[0], argv[1], argv[2]
    if len(argv) > 3 and argv[3] != "":
        nbmatchx = int(float(argv[3]))
    else:
        nbmatchx = count_x(ref)
    distmax = 1.0
    if nbmatchx > 1:
        distmax = 3.5
    print("inputs are %s and %s and matching %s X dummy atoms with reference %s (maximum distance = %s)"
          % (f, sdf, nbmatchx, ref, distmax))

    # ---- scores: one or several values per line
    data = []
    with open(f, "r", errors="replace") as fh:
        for ln in fh:
            data.extend(ln.split())

    # ---- reference: X positions + POINTS/ORIGIN tables
    with open(ref, "r", errors="replace") as fh:
        refrecs = list(iter_records(fh))
    refm = parse_mol(refrecs[0]) if refrecs else None
    points = {}
    origins = {}
    if refm is not None and refm["point"] != "":
        gp = refm["point"].split("-")
        go = refm["origin"].split("-") if refm["origin"] != "" else []
        for o, key in enumerate(gp):
            ikey = int(float(key))
            points[ikey] = key
            origins[ikey] = go[o] if o < len(go) else ""

    # ---- all candidate solutions
    with open(sdf, "r", errors="replace") as fh:
        solrecs = list(iter_records(fh))

    if os.path.exists("ordered-filtered-catsensaas.sdf"):
        os.remove("ordered-filtered-catsensaas.sdf")
    if os.path.exists("ordered-filtered-matrix-sensaas.txt"):
        os.remove("ordered-filtered-matrix-sensaas.txt")
    out = open("ordered-filtered-matrix-sensaas.txt", "w")
    sout = open("ordered-filtered-catsensaas.sdf", "a")

    l = 1
    for _ in range(len(data)):
        minv = -1.0
        mini = -1
        for j in range(len(data)):
            if data[j] == "":
                continue
            try:
                v = float(data[j])
            except ValueError:
                v = 0.0
            if v > minv:
                minv = v
                mini = j
        if mini < 0:
            break
        k = mini + 1

        sol = parse_mol(solrecs[k - 1]) if 1 <= k <= len(solrecs) else None

        lignepoint = ""
        ligneorigin = ""
        nbx = 0
        if sol is not None and refm is not None:
            already = set()
            alreadyo = set()
            for bi in range(1, refm["natoms"] + 1):
                if refm["sym"][bi] != "X":
                    continue
                smallest = 1000.0
                smallesti = 0
                for bis in range(1, sol["natoms"] + 1):
                    if sol["sym"][bis] != "X":
                        continue
                    d2 = ((sol["x"][bis] - refm["x"][bi]) ** 2 +
                          (sol["y"][bis] - refm["y"][bi]) ** 2 +
                          (sol["z"][bis] - refm["z"][bi]) ** 2)
                    dist = math.sqrt(d2)
                    if dist < smallest and bis not in already and bi not in alreadyo:
                        smallest = dist
                        smallesti = bis
                if smallest < 1000 and smallesti > 0:
                    if smallest < distmax and smallesti not in already and bi not in alreadyo:
                        nbx += 1
                        pr = refm["xlinked"].get(bi)
                        ps = sol["xlinked"].get(smallesti)
                        lo = origins.get(pr, "") if pr is not None else ""
                        lp = str(ps) if ps is not None else ""
                        if lignepoint == "":
                            ligneorigin = lo
                            lignepoint = lp
                        else:
                            ligneorigin = ligneorigin + "-" + lo
                            lignepoint = lignepoint + "-" + lp
                        already.add(smallesti)
                        alreadyo.add(bi)

        if nbx >= nbmatchx:
            out.write("%d %s\n" % (k, data[mini]))
            # rewrite the record: replace POINTS/ORIGIN value lines and add the
            # blocks when the record has none
            vupoint = 0
            vuorigin = 0
            for i, ln in enumerate(sol["rec"]):
                if "POINTS" in ln:
                    vupoint = 1
                if "ORIGIN" in ln:
                    vuorigin = 1
                if i == sol["pidx"]:
                    ln = lignepoint + "\n"
                if i == sol["oidx"]:
                    ln = ligneorigin + "\n"
                if "$$$$" in ln and vupoint == 0:
                    sout.write("> <POINTS>\n")
                    sout.write(lignepoint + "\n")
                    sout.write("\n")
                if "$$$$" in ln and vuorigin == 0:
                    sout.write("> <ORIGIN>\n")
                    sout.write(ligneorigin + "\n")
                    sout.write("\n")
                sout.write(ln)
            l += 1

        data[mini] = ""

    out.close()
    sout.close()
    print("see ordered-filtered-matrix-sensaas.txt and ordered-filtered-catsensaas.sdf with %d solutions" % (l - 1))


if __name__ == "__main__":
    main()
