#!/usr/bin/env python3
# Python port of sensaas-bioisostere.pl (perl-free SENSAAS-Bioisostere driver)
#   usage: sensaas-bioisostere.py <reference.sdf> <fragments.sdf> <nofragment> <library.sdf>
#
# Same pipeline / same file names as the perl driver.  Everything is run through
# Python (sys.executable); the perl helpers were replaced by:
#   lea3d-ordered-catsensaas-filtered.pl -> ordered_catsensaas_filtered.py
#   lea3d-conformers.pl                  -> lea3d_conformers.py
#   stripsdf.pl                          -> stripsdf.py
#   adddatablocksensaas.pl               -> adddatablocksensaas.py
import os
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


def run(cmd):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return r.stdout or ""


def rename(a, b):
    """like perl rename(): silent no-op when the source does not exist"""
    if os.path.exists(a):
        os.replace(a, b)


def main():
    argv = sys.argv[1:]
    if len(argv) < 4 or any(a == "" for a in argv[:4]):
        print("usage: \n sensaas-bioisostere.py <file sdf of the entire molecule> <file sdf containing fragments> "
              "<no of the fgt to replace in filefgts> <library of fragment to screen >")
        return
    filesdf, filefgts, nofgt, db = argv[0], argv[1], argv[2], argv[3]

    if not os.path.exists(db) or db.strip() == "":
        print("Library of fragments %s not found" % db)
        return

    database = db
    db = "lib"
    print("database %s address %s " % (db, database))

    leaexe = os.path.dirname(os.path.abspath(__file__))
    print("python scripts in %s" % leaexe)
    print("SENSAAS-Bioisostere:\nTarget %s " % filesdf)

    nb2 = nbsdf(filefgts)

    # clean
    for i in range(1, nb2 + 1):
        fgtna = "libfgt_%d.sdf" % i
        if os.path.exists(fgtna):
            os.remove(fgtna)

    run([sys.executable, os.path.join(leaexe, "splitsdf.py"), filefgts, "libfgt"])
    referencex = "libfgt_%s.sdf" % nofgt
    with open(referencex, "r", errors="replace") as fin, open("referencex.sdf", "w") as fout:
        fout.write(fin.read())

    # how many substitutions
    nbx = run([sys.executable, os.path.join(leaexe, "nbx.py"), referencex]).strip()
    print("%s fragments in %s - referencex.sdf = %s contains the fragment to replace with %s substituants"
          % (nb2, filefgts, referencex, nbx))

    # reduce computing time
    if os.path.exists("filterx.sdf"):
        os.remove("filterx.sdf")
    run([sys.executable, os.path.join(leaexe, "filterx.py"), database, nbx])
    nb5 = nbsdf("filterx.sdf")
    print("Library: %s fragments in %s having >= %s substitution positions" % (nb5, database, nbx))

    # execute similarity calculations
    print("Screening using metasensaas (option -s mean -l 2) ")
    log = run([sys.executable, os.path.join(leaexe, "meta-sensaas.py"),
               "referencex.sdf", "filterx.sdf", "-s", "mean", "-l", "2"])
    with open("meta-sensaas_fgt.out", "w") as fh:
        fh.write(log[:-1] + "\n" if log.endswith("\n") else log + "\n")

    # rank and check substitution are appropriately positioned
    run([sys.executable, os.path.join(leaexe, "ordered_catsensaas_filtered.py"),
         "matrix-sensaas.txt", "catsensaas.sdf", "referencex.sdf", nbx])
    m1 = "fragments-%s.sdf" % db
    m2 = "fragments-%s-score.txt" % db
    m3 = "ordered-filtered-%s" % m1
    m4 = "ordered-filtered-%s" % m2
    rename("matrix-sensaas.txt", m2)
    rename("catsensaas.sdf", m1)
    rename("ordered-filtered-catsensaas.sdf", m3)
    rename("ordered-filtered-matrix-sensaas.txt", m4)

    # build the entire bioisostere molecule
    run([sys.executable, os.path.join(leaexe, "build-bioisostere.py"), m3, "libfgt_", referencex])
    # X dummy atoms must be replaced by H
    run([sys.executable, os.path.join(leaexe, "replacex.py"), "build-bioisostere.sdf"])
    rename("replacex.sdf", "build-bioisostereH.sdf")

    # minimize 3D structures
    run([sys.executable, os.path.join(leaexe, "lea3d_conformers.py"),
         "build-bioisostereH.sdf", "rdkitmin", "1"])
    rename("build-bioisostereH3D.sdf", "build-bioisostereH-min.sdf")
    nb3 = nbsdf("build-bioisostereH-min.sdf")
    print("%s built bioisosteres" % nb3)

    # realign solutions on the target
    log = run([sys.executable, os.path.join(leaexe, "meta-sensaas.py"),
               filesdf, "build-bioisostereH-min.sdf", "-l", "2"])
    with open("meta-sensaas_bioisostere.out", "w") as fh:
        fh.write(log[:-1] + "\n" if log.endswith("\n") else log + "\n")

    # rank
    run([sys.executable, os.path.join(leaexe, "ordered-catsensaas.py"),
         "matrix-sensaas.txt", "catsensaas.sdf"])

    m5 = "bioisosteres-%s.sdf" % db
    m6 = "bioisosteres-%s-score.txt" % db
    m7 = "ordered-%s" % m5
    m8 = "ordered-%s" % m6
    rename("matrix-sensaas.txt", m6)
    rename("catsensaas.sdf", m5)
    rename("ordered-catsensaas.sdf", m7)
    rename("ordered-scores.txt", m8)

    # remove datablocks
    run([sys.executable, os.path.join(leaexe, "stripsdf.py"), m7, "stripsdf.sdf", "-"])

    # add scores in datablock
    run([sys.executable, os.path.join(leaexe, "adddatablocksensaas.py"),
         "stripsdf.sdf", "SENSAAS-SCORE", m8])
    rename("adddatablock.sdf", m7)
    if os.path.exists("stripsdf.sdf"):
        os.remove("stripsdf.sdf")

    # clean
    for i in range(1, nb2 + 1):
        fgtna = "libfgt_%d.sdf" % i
        if os.path.exists(fgtna):
            os.remove(fgtna)
    for fn in ("referencex.sdf", "filterx.sdf", "combination.sdf", "bestsensaas.sdf", "copyfgt.sdf"):
        if os.path.exists(fn):
            os.remove(fn)

    nb4 = nbsdf(m7)
    print("Visualize the %s aligned bioisosteres in %s with PyMol (scores in %s) - "
          "Selected fragments from %s are in %s (scores in %s) " % (nb4, m7, m8, db, m3, m4))


if __name__ == "__main__":
    main()
