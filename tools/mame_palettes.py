"""Analyse la trace produite par tools/mame/crs_trace.lua et en déduit la palette de chaque objet.

Usage : python -I mame_palettes.py <dossier_trace> <XSP_DAT> <palettes.json en sortie>

Principe : chaque motif 16x16 vu à l'écran est identifié par son contenu (128 octets) ; on retrouve
dans quel fichier .xsp/.sp il se trouve, puis on cumule les palettes avec lesquelles il a été affiché.
Les palettes 13 à 15 servent probablement d'effets (13 = blanc, clignotement de dégâts) : elles sont
comptées dans le rapport mais ne sont retenues comme palette principale que faute d'autre.
"""
import collections
import glob
import json
import os
import sys

EFFETS = {13, 14, 15}


def index_patterns(xsp_dir):
    idx = collections.defaultdict(list)
    for ext in ("*.xsp", "*.sp", "*.pcg"):
        for f in glob.glob(os.path.join(xsp_dir, ext)):
            name = os.path.splitext(os.path.basename(f))[0].lower()
            d = open(f, "rb").read()
            for n in range(len(d) // 128):
                b = d[n * 128:(n + 1) * 128]
                if any(b):
                    idx[b.hex()].append((name, n))
    return idx


def main(trace_dir, xsp_dir, out_json):
    idx = index_patterns(xsp_dir)
    per_obj = collections.defaultdict(collections.Counter)        # objet -> palette -> nb
    per_obj_min = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    flips = collections.defaultdict(collections.Counter)
    unknown = collections.Counter()
    ambiguous = set()
    total = 0
    with open(os.path.join(trace_dir, "crs_spr.tsv"), encoding="utf-8") as fh:
        next(fh)
        for line in fh:
            minute, key, pal, fl, n = line.rstrip("\n").split("\t")
            pal, fl, n = int(pal), int(fl), int(n)
            total += n
            owners = idx.get(key)
            if not owners:
                unknown[key] += n
                continue
            objs = sorted({o for o, _ in owners})
            if len(objs) > 1:
                ambiguous.add(tuple(objs))
            for o in objs:
                per_obj[o][pal] += n
                per_obj_min[o][int(minute)][pal] += n
                flips[o][fl] += n

    result = {"_note": "généré par mame_palettes.py ; palette principale par objet (1..15)"}
    lines = [f"{total} affichages de sprites analysés, {sum(unknown.values())} non identifiés "
             f"({len(unknown)} motifs inconnus)", ""]
    for o in sorted(per_obj):
        c = per_obj[o]
        tot = sum(c.values())
        normales = {p: v for p, v in c.items() if p not in EFFETS}
        main_pal = max(normales or c, key=lambda p: (normales or c)[p])
        result[o] = main_pal
        detail = ", ".join(f"p{p}: {100 * v / tot:.1f}%" for p, v in c.most_common())
        variantes = [p for p, v in normales.items() if p != main_pal and v / tot >= 0.05]
        lines.append(f"{o:12} -> palette {main_pal:2}   ({detail})")
        if variantes:
            lines.append(f"{'':12}    variantes notables : {variantes} (recoloration selon le niveau ?)")
            mins = per_obj_min[o]
            lines.append(f"{'':12}    par minute : " + "; ".join(
                f"min {m}: " + ",".join(f"p{p}" for p, _ in mins[m].most_common(3)) for m in sorted(mins)))
    if ambiguous:
        lines += ["", "Motifs partagés entre plusieurs fichiers (comptés pour chacun) :"]
        lines += ["  " + " / ".join(a) for a in sorted(ambiguous)]
    if unknown:
        lines += ["", "Motifs les plus affichés non retrouvés dans les fichiers (police, motifs générés ?) :"]
        lines += [f"  {n:8}  {k[:32]}..." for k, n in unknown.most_common(10)]

    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1, ensure_ascii=False)
    rapport = os.path.splitext(out_json)[0] + "_rapport.txt"
    with open(rapport, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\n-> {out_json}\n-> {rapport}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
