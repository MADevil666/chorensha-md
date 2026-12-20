"""
Vérifie le placement de la RAM du relogeur avec des relevés d'écritures de l'original (tools/mame/ecritures.lua) :
toute adresse des sections données / bss écrite par le jeu doit tomber dans une variable placée en RAM (groupes),
ou dans une zone remplacée (« zones » de la configuration). Sinon, l'écriture irait sur la ROM (perdue) ou
déborderait sur la variable voisine de la RAM Mega Drive.

Usage : python -I verif_ecritures.py config.json releve1.txt [releve2.txt ...]
Affiche les écritures hors placement, regroupées par variable d'origine (dernier symbole référencé avant).
"""
import bisect
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import relogeur  # noqa: E402


def main(cfg, *releves):
    pr = relogeur.Projet(cfg)
    pr.analyse()
    pr.placement()
    x = pr.x
    ecrits = set()
    for r in releves:
        for l in open(r):
            l = l.strip()
            if l and not l.startswith("objets"):
                ecrits.add(int(l, 16))
    groupes = sorted((d, f) for d, f, o in pr.groupes)
    debuts = [d for d, f in groupes]
    zones = pr.zones_sym
    cibles = sorted(pr.cibles)
    hors = {}
    for a in sorted(ecrits):
        s = x.section(a)
        if s not in ("data", "bss"):
            continue
        i = bisect.bisect_right(debuts, a) - 1
        if i >= 0 and groupes[i][0] <= a < groupes[i][1]:
            continue
        if any(d <= a < f for d, f, n in zones):
            continue
        j = bisect.bisect_right(cibles, a) - 1
        v = cibles[j] if j >= 0 else 0
        hors.setdefault(v, []).append(a)
    for v, l in sorted(hors.items()):
        place = "RAM" if any(d <= v < f for d, f in groupes) else ("ROM" if v in pr.vars else "non référencée")
        print(f"D_{v:06x} ({x.section(v)}, {place}) : {len(l)} octets écrits hors placement, "
              f"{l[0]:06x}..{l[-1]:06x}")
    print(f"{len(ecrits)} adresses écrites, {sum(len(l) for l in hors.values())} hors placement")


if __name__ == "__main__":
    main(*sys.argv[1:])
