"""Simulation de référence du vaisseau pendant DEMO.REP (mêmes règles que le prototype Mega Drive)
et comparaison avec le relevé MAME (tools/mame/suivi_vaisseau.lua).

Les morts ne peuvent pas encore être simulées (pas d'ennemis dans le prototype) : on les relève
dans la trace MAME, exprimées en nombre d'entrées du replay déjà lues, et on les écrit dans
megadrive/proto/src/demo_morts.h (table provisoire).

Usage : python -I sim_demo.py <DEMO.REP> <vaisseau.tsv> <demo_morts.h>
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from replay import decode  # noqa: E402

STEP = {0: (0, 0), 8: (0, -64), 2: (0, 64), 4: (-64, 0), 6: (64, 0),
        7: (-45, -45), 9: (45, -45), 1: (-45, 45), 3: (45, 45)}
START = (0x2200, 0x5400)       # position d'apparition relevée (8704, 21504)
REAP = 0x100                   # compteur de réapparition (monte de 1 px/image tant que > $80)


def read_index(raw, ptr, reste):
    """Nombre d'entrées du replay consommées, d'après l'état du lecteur en mémoire
    (pointeur = octet suivant, reste = images restantes pour l'octet courant)."""
    if ptr <= 0:
        return 0
    start = sum((b & 15) + 1 for b in raw[:ptr - 1])
    return start + (raw[ptr - 1] & 15) - reste + 1


def deaths_from_trace(rows, raw):
    """Nombre d'entrées lues avant chaque mort (compteur de réapparition remis à $100)."""
    deaths = []
    for a, b in zip(rows, rows[1:]):
        if a[3] and b[3] and b[9] == REAP and a[9] != REAP:
            deaths.append(read_index(raw, b[6], b[8]))
    return deaths


def raw_dirs(rep):
    d = open(rep, "rb").read()
    n1 = int.from_bytes(d[14:18], "big")
    return d[18:18 + n1]


def simulate(dirs, deaths, nsteps):
    x, y = START
    reap = REAP
    k = 0
    out = []
    deaths = list(deaths)
    for _ in range(nsteps):
        if deaths and k == deaths[0]:
            deaths.pop(0)
            x, y = START
            reap = REAP
        if reap:
            reap -= 1
        if reap > 0x80:
            y -= 0x40
            out.append((x, y, None))
            continue
        d = dirs[k] if k < len(dirs) else 0
        k += 1
        sx, sy = STEP[d]
        x = min(max(x + sx * 3, 0x400), 0x4000)
        y = min(max(y + sy * 3, 0x400), 0x3F00)
        out.append((x, y, k))
    return out


def main(rep, tsv, header):
    _, dirs, _, _ = decode(open(rep, "rb").read())
    rows = [list(map(int, l.split("\t"))) for l in open(tsv).read().split("\n")[1:] if l]
    raw = raw_dirs(rep)
    deaths = deaths_from_trace(rows, raw)
    print("morts (entrées lues avant la mort) :", deaths)
    # positions du jeu après chaque lecture du replay (index exact d'après l'état du lecteur)
    real = {}
    for a, b in zip(rows, rows[1:]):
        if b[3] and a[3] and (b[6], b[8]) != (a[6], a[8]) and b[9] <= 0x80:
            real[read_index(raw, b[6], b[8])] = (b[1], b[2])
    sim = simulate(dirs, deaths, 7000)
    ok = tot = 0
    for x, y, k in sim:
        if k in real:
            tot += 1
            ok += real[k] == (x, y)
    print(f"positions après lecture du replay : {ok}/{tot} identiques ({ok / max(1, tot):.2%})")
    with open(header, "w", encoding="utf-8") as fh:
        fh.write("/* Généré par tools/sim_demo.py depuis le relevé MAME de la démo.\n"
                 "   PROVISOIRE : tant que le prototype n'a ni ennemis ni collisions, les morts du vaisseau\n"
                 "   pendant la démo sont rejouées d'après cette table (nombre d'entrées du replay lues\n"
                 "   avant chaque mort). */\n")
        fh.write(f"#define DEMO_NB_MORTS {len(deaths)}\n")
        fh.write("static const u16 demo_morts[DEMO_NB_MORTS + 1] = { "
                 + ", ".join(str(d) for d in deaths) + ", 0xFFFF };\n")


if __name__ == "__main__":
    main(*sys.argv[1:4])
