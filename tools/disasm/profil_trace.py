"""Profil d'une trace d'instructions MAME (trace_cpu.lua) rapportée au désassemblage de SZ2.X.

Usage : python -I profil_trace.py <cpu.log> <ram.bin> <SZ2.X> <base.json> <sortie.txt>
Trouve l'adresse de chargement du programme dans la RAM, compte les instructions exécutées par
fonction du désassemblage et liste aussi les adresses exécutées que le désassemblage n'a pas décodées.
"""
import bisect
import collections
import json
import re
import sys

PC = re.compile(r"^([0-9A-F]{6}): ")


def main(log, ram_path, xfile, base_json, out):
    exe = open(xfile, "rb").read()
    ram = open(ram_path, "rb").read()
    probe = exe[0x40 + 0x100:0x40 + 0x140]
    base = ram.find(probe) - 0x100
    db = json.load(open(base_json, encoding="utf-8"))
    funcs = db["fonctions"]
    count = collections.Counter()
    pcs = collections.Counter()
    outside = collections.Counter()
    text_end = int.from_bytes(exe[0x0C:0x10], "big")
    n = 0
    for line in open(log, encoding="latin-1"):
        m = PC.match(line)
        if not m:
            continue
        a = int(m.group(1), 16) - base
        n += 1
        if 0 <= a < text_end:
            i = bisect.bisect_right(funcs, a) - 1
            count[funcs[i] if i >= 0 else -1] += 1
            pcs[a] += 1
        else:
            outside[a + base] += 1
    names = {}
    try:
        for l in open(base_json.replace("base.json", "fonctions.txt"), encoding="utf-8").read().splitlines()[1:]:
            p = l.split("|")
            f = p[0].split()
            names[int(f[0], 16)] = (f[3], p[1].strip() if len(p) > 1 else "")
    except OSError:
        pass
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(f"adresse de chargement de SZ2.X : ${base:06x}\n")
        fh.write(f"instructions tracées : {n}, dans le programme : {sum(count.values())}\n\n")
        fh.write("instructions  fonction            indices\n")
        for f, c in count.most_common():
            nm, h = names.get(f, (f"F_{f:06x}", ""))
            fh.write(f"{c:12d}  {nm:18s}  {h[:150]}\n")
        fh.write("\nhors programme (ROM IPL, système, pilotes) :\n")
        regions = collections.Counter()
        for a, c in outside.items():
            regions[a >> 16] += c
        for r, c in regions.most_common(20):
            fh.write(f"  ${r:02x}0000-${r:02x}ffff : {c}\n")
    print(f"base ${base:06x}, {n} instructions, {len(count)} fonctions exécutées")


if __name__ == "__main__":
    main(*sys.argv[1:6])
