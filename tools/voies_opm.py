"""Statistiques des 8 voies YM2151 d'un VGM (pour choisir lesquelles passent sur le PSG de la Mega Drive).
   voies_opm.py fichier.vgm [...]
Par voie : notes, durée jouée, fréquences min / max pendant les notes, atténuation moyenne des porteuses,
algorithme le plus fréquent, notes en mode bruit (voie 8)."""
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from opm2md import CARRIERS, opm_freq, read_vgm  # noqa: E402


def stats(path):
    events, total, loop_t, _ = read_vgm(path)
    r = [0] * 256
    on = {}
    s = {c: {"n": 0, "duree": 0, "fmin": 1e9, "fmax": 0, "tl": [], "alg": collections.Counter(), "bruit": 0}
         for c in range(8)}
    for t, reg, val in events:
        r[reg] = val
        if reg == 0x08:
            c, slots = val & 7, (val >> 3) & 15
            if slots and c not in on:
                on[c] = t
                st = s[c]
                st["n"] += 1
                f = opm_freq(r[0x28 + c], r[0x30 + c])
                st["fmin"] = min(st["fmin"], f)
                st["fmax"] = max(st["fmax"], f)
                alg = r[0x20 + c] & 7
                st["alg"][alg] += 1
                st["tl"].append(min(r[0x60 + k * 8 + c] & 0x7F for k in CARRIERS[alg]))
                if c == 7 and r[0x0F] & 0x80:
                    st["bruit"] += 1
            elif not slots and c in on:
                s[c]["duree"] += t - on.pop(c)
    return s, total


def main():
    for p in sys.argv[1:]:
        s, total = stats(p)
        print(os.path.basename(p), "%.1f s" % (total / 44100))
        for c in range(8):
            st = s[c]
            if not st["n"]:
                print("  voie %d : muette" % (c + 1))
                continue
            print("  voie %d : %4d notes, %5.1f s, %6.0f..%6.0f Hz, TL moy %5.1f, alg %s%s" % (
                c + 1, st["n"], st["duree"] / 44100, st["fmin"], st["fmax"], sum(st["tl"]) / len(st["tl"]),
                st["alg"].most_common(1)[0][0], ", bruit %d" % st["bruit"] if st["bruit"] else ""))


if __name__ == "__main__":
    main()
