"""Compare deux relevés de tools/mame/objets_trace.lua (X68000 d'origine / Mega Drive) image de logique
par image de logique et affiche la première différence.

Usage : python -I compare_objets.py reference.txt essai.txt [ignorer_champs]
  ignorer_champs : liste de préfixes séparés par des virgules (ex. "h=" pour ignorer le hasard)
"""
import sys


def lit(chemin):
    """Retourne la liste des parties (une par RAZ) : chacune = dict image -> lignes."""
    parties, cur, img = [], None, None
    for l in open(chemin, encoding="utf-8", errors="replace"):
        l = l.rstrip("\n")
        if l == "RAZ":
            cur = {}
            parties.append(cur)
            continue
        if cur is None:
            cur = {}
            parties.append(cur)
        if l.startswith("I "):
            img = int(l.split()[1])
            cur[img] = [l]
        elif img is not None:
            cur[img].append(l)
    return [p for p in parties if p]


def filtre(l, ignorer):
    return " ".join(m for m in l.split() if not any(m.startswith(i) for i in ignorer))


def main():
    ref, essai = lit(sys.argv[1])[0], lit(sys.argv[2])[0]
    ignorer = [i for i in (sys.argv[3].split(",") if len(sys.argv) > 3 else []) if i]
    communes = sorted(set(ref) & set(essai))
    print(f"images : référence {min(ref)}..{max(ref)}, essai {min(essai)}..{max(essai)}, communes {len(communes)}")
    for i in communes:
        a = [filtre(l, ignorer) for l in ref[i]]
        b = [filtre(l, ignorer) for l in essai[i]]
        if a != b:
            print(f"première différence à l'image de logique {i}")
            for k in range(max(len(a), len(b))):
                la = a[k] if k < len(a) else "-"
                lb = b[k] if k < len(b) else "-"
                print(("   " if la == lb else "!! ") + f"{la:58s} | {lb}")
            if i - 1 in ref:
                print("image précédente (référence) :")
                for l in ref[i - 1]:
                    print("   ", l)
            return 1
    print("aucune différence")
    return 0


if __name__ == "__main__":
    sys.exit(main())
