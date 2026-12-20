"""Analyse du code de SZ2.X Ã  reprendre tel quel sur Mega Drive (code d'origine relogÃ©).

EntrÃ©es : SZ2.X, le listing (sz2.s), base.json et un ou plusieurs relevÃ©s de couverture
(tools/mame/couverture.lua : fonctions exÃ©cutÃ©es en jeu).

Pour l'ensemble des fonctions exÃ©cutÃ©es (+ celles qu'elles appellent statiquement, sauf les
fonctions Â« systÃ¨me Â» Ã  remplacer), l'outil liste :
  - les variables de donnÃ©es / bss rÃ©fÃ©rencÃ©es (relocations), avec leur Ã©tendue estimÃ©e
    (jusqu'Ã  la cible de relocation suivante du programme entier) ;
  - les Ã©critures dans la section de code (variables placÃ©es dans le code : Ã  mettre en RAM) ;
  - les lectures relatives au PC de ces variables ;
  - les accÃ¨s directs au matÃ©riel X68000 (adresses absolues >= $C00000), appels systÃ¨me (trap, F-line).

Usage : python -I analyse.py <SZ2.X> <dossier_desassemblage> <couverture1> [<couverture2> ...] [--arret a,b,c]
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "disasm"))
from xfile import XFile  # noqa: E402

LIGNE = re.compile(r"^([0-9a-f]{6}) ([0-9a-f]+)\s+(\S+)\s*(.*)$")


def charge_listing(path):
    """adresse -> (octets hexa, mnÃ©monique, opÃ©randes)"""
    ins = {}
    for l in open(path, encoding="utf-8"):
        m = LIGNE.match(l.rstrip("\n"))
        if m and not m.group(3).startswith("dc."):
            ins[int(m.group(1), 16)] = (m.group(2), m.group(3), m.group(4))
    return ins


def charge_couverture(paths):
    vus = set()
    for p in paths:
        for l in open(p):
            a, f = l.split("\t")
            if f.strip() != "-":
                vus.add(int(a, 16))
    return vus


def main(argv):
    arret = set()
    if "--arret" in argv:
        i = argv.index("--arret")
        arret = {int(x, 16) for x in argv[i + 1].split(",") if x}
        argv = argv[:i] + argv[i + 2:]
    xpath, ddir, *couv = argv
    x = XFile(xpath)
    base = json.load(open(os.path.join(ddir, "base.json")))
    fonctions = sorted(base["fonctions"])
    fin_de = {a: (fonctions[i + 1] if i + 1 < len(fonctions) else x.text_size) for i, a in enumerate(fonctions)}
    ins = charge_listing(os.path.join(ddir, "sz2.s"))
    relocs = {a: x.u32(a) for a in x.relocs_long}
    cibles = sorted({t for t in relocs.values()} | {x.bss_start, x.end})

    def etendue(t):
        import bisect
        i = bisect.bisect_right(cibles, t)
        return (cibles[i] if i < len(cibles) else x.end) - t

    vus = charge_couverture(couv)
    # fermeture statique : fonctions appelÃ©es par les fonctions exÃ©cutÃ©es
    a_faire = sorted(vus)
    garde = set()
    while a_faire:
        f = a_faire.pop()
        if f in garde or f in arret:
            continue
        garde.add(f)
        for a in range(f, fin_de[f]):
            if a in relocs and relocs[a] in fin_de and relocs[a] not in garde:
                a_faire.append(relocs[a])
            if a in ins and ins[a][1] in ("bsr.b", "bsr.w", "bsr.l", "jsr", "jmp") :
                m = re.search(r"F_([0-9a-f]{6})", ins[a][2])
                if m and int(m.group(1), 16) in fin_de and int(m.group(1), 16) not in garde:
                    a_faire.append(int(m.group(1), 16))
    variables = {}
    code_ecrit, pc_lu, materiel, systeme = [], [], [], []
    dest = re.compile(r",\s*(D_|F_|L_)([0-9a-f]{6})")
    for f in sorted(garde):
        for a in range(f, fin_de[f]):
            if a in relocs:
                t = relocs[a]
                s = x.section(t)
                if s in ("data", "bss"):
                    variables.setdefault(t, set()).add(f)
                elif s == "text" and t not in fin_de:
                    variables.setdefault(t, set()).add(f)      # donnÃ©es placÃ©es dans le code
            if a not in ins:
                continue
            hexa, mn, op = ins[a]
            m = dest.search(op)
            if m and not mn.startswith(("cmp", "tst", "btst", "pea", "lea", "jsr", "jmp", "bsr")):
                t = int(m.group(2), 16)
                if x.section(t) == "text":
                    code_ecrit.append((a, f, mn, op))
            if "(pc" in op:
                m2 = re.search(r"(D_|L_|F_)([0-9a-f]{6})\(pc", op)
                if m2:
                    pc_lu.append((a, f, int(m2.group(2), 16), mn, op))
            for v in re.findall(r"\$([0-9a-f]{6,8})(?:\.l|\.w)?", op):
                if int(v, 16) >= 0xC00000 and "#" not in op.split(v)[0][-2:]:
                    materiel.append((a, f, mn, op))
            if mn.startswith("trap") or mn in ("dc.w",) or hexa.startswith("ff"):
                systeme.append((a, f, mn, op))
    print(f"fonctions exÃ©cutÃ©es : {len(vus)}, avec la fermeture statique : {len(garde)}")
    print(f"taille de code : {sum(fin_de[f] - f for f in garde)} octets")
    tot = {"data": 0, "bss": 0, "text": 0}
    gros = []
    for t, fs in sorted(variables.items()):
        e = etendue(t)
        tot[x.section(t)] += e
        if e >= 512:
            gros.append((t, e, sorted(fs)))
    print("Ã©tendue cumulÃ©e des variables rÃ©fÃ©rencÃ©es :", {k: v for k, v in tot.items()})
    print("grosses variables (>= 512 octets) :")
    for t, e, fs in gros:
        print(f"  {x.section(t):4s} D_{t:06x} : {e:6d} octets, utilisÃ©e par {' '.join(f'{f:06x}' for f in fs[:8])}")
    print("Ã©critures dans la section de code :")
    for a, f, mn, op in code_ecrit:
        print(f"  {a:06x} (F_{f:06x}) {mn} {op}")
    print("lectures relatives au PC :", len(pc_lu))
    for a, f, t, mn, op in pc_lu:
        if any(t == c[3] for c in []):
            pass
    print("accÃ¨s matÃ©riel :")
    for a, f, mn, op in materiel:
        print(f"  {a:06x} (F_{f:06x}) {mn} {op}")
    print("appels systÃ¨me (trap / F-line) :")
    for a, f, mn, op in systeme:
        print(f"  {a:06x} (F_{f:06x}) {mn} {op}")
    json.dump({"fonctions": sorted(garde), "variables": {f"{t:06x}": etendue(t) for t in variables}},
              open(os.path.join(ddir, "recomp_analyse.json"), "w"), indent=0)


if __name__ == "__main__":
    main(sys.argv[1:])

