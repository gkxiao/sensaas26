#!/usr/bin/env python3
# Python port of lea3d-conformers.pl
#   usage: lea3d_conformers.py <file.sdf> <rdkit or rdkitmin> <nb_max_conformers (default 1)>
# Splits <file.sdf> into single molecules, runs rdkit-confs.py (option rdkit) or
# rdkit-min-iter-long.py (option rdkitmin) on each of them and concatenates the
# results into <file-without-.sdf>3D.sdf
import os
import re
import subprocess
import sys


def nbsdf(fsdf):
    nbd = 0
    nbligne = 0
    with open(fsdf, "r", errors="replace") as fh:
        for line in fh:
            if "$$$$" in line:
                nbd += 1
            nbligne += 1
    if nbligne >= 5 and nbd == 0:  # case of .mol
        nbd = 1
    return nbd


def searchsdfi(fsdf, motif, fsdfo):
    out = open(fsdfo, "w")
    fit = 0
    flagnew = True
    flagname = False
    buf = []
    with open(fsdf, "r", errors="replace") as fh:
        for line in fh:
            if flagnew:
                fit += 1
                flagnew = False
                flagname = False
                buf = []
            buf.append(line)
            if fit == motif:
                flagname = True
            if "$$$$" in line:
                flagnew = True
                if flagname:
                    out.write("".join(buf))
                    flagname = False
                    break
    out.close()


def main():
    argv = sys.argv[1:]
    if len(argv) < 2 or argv[0] == "" or argv[1] == "":
        print("usage: \n lea3d_conformers.py <file.sdf> <rdkit or rdkitmin> <nb_max_conformers (default value = 1); rdkitmin with only 1 conformer >")
        return
    filesdf = argv[0]
    option = argv[1]
    nbconf = argv[2] if len(argv) > 2 else "1"

    leaexe = os.path.dirname(os.path.abspath(__file__))

    if option == "rdkitmin":
        nbconf = "1"
    # perl: $nomfile3d=~s/.sdf//;  (first match of /.sdf/, dot = any char)
    nomfile3d = re.sub(r".sdf", "", filesdf, count=1) + "3D.sdf"

    if option in ("rdkit", "rdkitmin"):
        if os.path.exists("rdkit.sdf"):
            os.remove("rdkit.sdf")
        open("rdkit.sdf", "w").close()
        nb = nbsdf(filesdf)
        for i in range(1, nb + 1):
            searchsdfi(filesdf, i, "tmp.sdf")
            if os.path.exists("tmp.sdf"):
                if option == "rdkit":
                    script = os.path.join(leaexe, "rdkit-confs.py")
                    cmd = [sys.executable, script, "tmp.sdf", str(nbconf), "tmp3D.sdf"]
                else:
                    script = os.path.join(leaexe, "rdkit-min-iter-long.py")
                    cmd = [sys.executable, script, "tmp.sdf", "tmp3D.sdf"]
                r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                out = r.stdout or ""
                if os.path.exists("tmp3D.sdf"):
                    with open("rdkit.sdf", "a") as fout, open("tmp3D.sdf", "r", errors="replace") as fin:
                        fout.write(fin.read())
                else:
                    print("%s no %d - rdkit failed" % (filesdf, i))
                    if out:
                        print(out)
                if os.path.exists("tmp3D.sdf"):
                    os.remove("tmp3D.sdf")
                if os.path.exists("tmp.sdf"):
                    os.remove("tmp.sdf")
            else:
                print("%s no %d not found ?" % (filesdf, i))
        if os.path.exists("rdkit.sdf") and os.path.getsize("rdkit.sdf") > 0:
            os.replace("rdkit.sdf", nomfile3d)
            print("%s Done" % nomfile3d)
        else:
            print("%s failed" % nomfile3d)


if __name__ == "__main__":
    main()
