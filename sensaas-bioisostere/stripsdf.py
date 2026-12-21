#!/usr/bin/env python3
# Python port of lea3d / sensaas-bioisostere stripsdf.pl
#   usage: stripsdf.py <file.sdf> <Outputfile.sdf> <"Remained DATA BLOCK NAMES">"
# Keeps only the listed data blocks (substring match on " name "); the
# "$$$$" terminator line is always kept.
import os
import sys


def main():
    argv = sys.argv[1:]
    if len(argv) != 3:
        print("usage: stripsdf <file.sdf> <Outputfile.sdf> <Remained DATA BLOCK NAMES in quotes >")
        return
    f, fileout, option = argv

    option = " " + option + " "
    ok = True
    with open(f, "r", errors="replace") as fin, open(fileout, "w") as fout:
        for line in fin:
            if line.startswith(">"):
                tmp = line.replace("<", "").replace(">", "")
                toks = tmp.split()
                name = toks[0] if toks else ""
                ok = (" " + name + " ") in option
            if line.startswith("$$$$"):
                ok = True
            if ok:
                fout.write(line)


if __name__ == "__main__":
    main()
