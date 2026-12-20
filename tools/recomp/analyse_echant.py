"""Profil par fonction à partir des échantillons du profileur (crs_echant.s, releve_appelants.ps1 -Echant).
Usage : python -I analyse_echant.py echant.txt symbol.txt sz2.s [nombre]
Une adresse dans le code d'origine relogé est rapportée à la fonction d'origine (dernière étiquette F_ du
désassemblage qui la précède), sinon au symbole de la ROM Mega Drive (code C / SGDK / talons)."""
import bisect
import collections
import re
import sys

TAILLE_TEXTE = 0x3C104


def main():
    ech, symf, dis = sys.argv[1:4]
    nb = int(sys.argv[4]) if len(sys.argv) > 4 else 40
    sym = []
    texte = None
    for l in open(symf, encoding="latin-1"):
        p = l.split()
        if len(p) == 3 and p[1].lower() in "tw":
            sym.append((int(p[0], 16) & 0xFFFFFF, p[2]))
        if len(p) == 3 and p[2] == "crs_texte":
            texte = int(p[0], 16) & 0xFFFFFF
    sym.sort()
    sa = [a for a, _ in sym]
    fon = []
    for l in open(dis, encoding="latin-1"):
        m = re.match(r"^(F_([0-9a-f]{6})):", l)
        if m:
            fon.append((int(m.group(2), 16), m.group(1)))
    fon.sort()
    fa = [a for a, _ in fon]
    h, perdus, total = collections.Counter(), 0, 0
    for l in open(ech):
        if l.startswith("#"):
            perdus = int(l.split()[-1])
            continue
        pc, c = l.split()
        pc, c = int(pc, 16), int(c)
        total += c
        if texte is not None and texte <= pc < texte + TAILLE_TEXTE:
            o = pc - texte
            i = bisect.bisect_right(fa, o) - 1
            h["orig " + (fon[i][1] if i >= 0 else "?")] += c
        elif pc >= 0xFF0000:
            h["orig F_02f3cc (collisions, copiées en RAM)"] += c
        else:
            i = bisect.bisect_right(sa, pc) - 1
            h["md   " + (sym[i][1] if i >= 0 else "?")] += c
    orig = sum(c for k, c in h.items() if k.startswith("orig"))
    print(f"{total} échantillons ({perdus} perdus) ; code d'origine {100 * orig / total:.1f} %")
    for k, c in h.most_common(nb):
        print(f"{100 * c / total:6.2f} %  {k}")


if __name__ == "__main__":
    main()
