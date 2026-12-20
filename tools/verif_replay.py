"""Vérifie le décodage du replay : rejoue les directions de DEMO.REP avec les règles de déplacement
du vaisseau tirées de SZ2.X (F_005e50) et compare aux positions relevées sous MAME
(tools/mame/suivi_vaisseau.lua).

Usage : python -I verif_replay.py <DEMO.REP> <vaisseau.tsv>
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from replay import decode  # noqa: E402

# direction (pavé numérique) -> pas en 1/64 px, à multiplier par vitesse >> 4 (table D_03e3bc/D_03e7be)
STEP = {0: (0, 0), 8: (0, -64), 2: (0, 64), 4: (-64, 0), 6: (64, 0),
        7: (-45, -45), 9: (45, -45), 1: (-45, 45), 3: (45, 45)}


def main(rep, tsv):
    _, dirs, _, _ = decode(open(rep, "rb").read())
    rows = [list(map(int, l.split("\t"))) for l in open(tsv).read().split("\n")[1:] if l]
    obs = {r[0]: r for r in rows}
    # images où le joueur pilote (pas de pilotage automatique ni réapparition) et bouge
    frames = [f for f in sorted(obs) if f - 1 in obs]

    def moved(f):
        return (obs[f][1] - obs[f - 1][1], obs[f][2] - obs[f - 1][2])

    best = None
    for off in range(3000, 9000):
        ok = tot = 0
        for f in frames[::7]:
            k = f - off
            if not 0 <= k < len(dirs):
                continue
            m = moved(f)
            if abs(m[0]) > 1000 or abs(m[1]) > 1000:
                continue
            sx, sy = STEP[dirs[k]]
            exp = (sx * 3, sy * 3)
            if exp == (0, 0) and m == (0, 0):
                continue
            tot += 1
            ok += exp == m
        if tot > 100 and (best is None or ok / tot > best[1]):
            best = (off, ok / tot, tot)
    off = best[0]
    print(f"décalage : image MAME = image du replay + {off} (accord {best[1]:.1%} sur échantillon)")
    # comparaison complète, en simulant la position avec bornes X 0x400..0x4000, Y 0x400..0x3F00
    ok = diff = 0
    first_bad = []
    for f in frames:
        k = f - off
        if not 0 <= k < len(dirs):
            continue
        r0 = obs[f - 1]
        if r0[5] or r0[3] == 0:          # pilotage automatique / vitesse nulle (hors jeu)
            continue
        sx, sy = STEP[dirs[k]]
        sp = r0[3] >> 4
        x = r0[1] + sx * sp
        y = r0[2] + sy * sp
        x = min(max(x, 0x400), 0x4000)
        y = min(max(y, 0x400), 0x3F00)
        if (x, y) == (obs[f][1], obs[f][2]):
            ok += 1
        else:
            diff += 1
            if len(first_bad) < 8:
                first_bad.append((f, k, dirs[k], obs[f - 1][1:3], obs[f][1:3], (x, y)))
    print(f"images comparées : {ok + diff}, identiques : {ok} ({ok / max(1, ok + diff):.2%})")
    for b in first_bad:
        print("  différence (image, image replay, direction, avant, observé, prévu) :", b)


if __name__ == "__main__":
    main(*sys.argv[1:3])
