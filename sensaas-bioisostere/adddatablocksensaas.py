#!/usr/bin/env python3
# Python port of adddatablocksensaas.pl
#   usage: adddatablocksensaas.py <file.sdf> <datablock name to add> <file with one data per line>
# Appends "> <motif>\n<value>\n\n" to every record of <file.sdf>; values are taken
# from column 2 of the data file (lines starting with '#' are skipped).
# Output is adddatablock.sdf (same name as the perl script).
import os
import sys


def main():
    argv = sys.argv[1:]
    if len(argv) < 3 or any(a == "" for a in argv[:3]):
        sys.exit("usage: adddatablock.pl <file.sdf> <datablock name to add> <file with one data per line>")
    f, motif, f2 = argv[0], argv[1], argv[2]

    data = [""]
    i = 1
    with open(f2, "r", errors="replace") as fh:
        for line in fh:
            if not line.startswith("#"):
                toks = line.split()
                if len(toks) > 1:
                    data.append(toks[1])
                else:
                    data.append("")
                i += 1
    print("%d data in %s" % (i - 1, f2))

    with open(f, "r", errors="replace") as fin, open("adddatablock.sdf", "w") as out:
        flagnew = True
        buf = []
        j = 0
        for line in fin:
            if flagnew:
                flagnew = False
                j += 1
                buf = []
            buf.append(line)
            if "$$$$" in line:
                flagnew = True
                out.write("".join(buf[:-1]))
                if j < len(data) and data[j] != "":
                    out.write("> <%s>\n" % motif)
                    out.write("%s\n" % data[j])
                    out.write("\n")
                out.write(line)
    print("see adddatablock.sdf")


if __name__ == "__main__":
    main()
