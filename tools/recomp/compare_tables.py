"""Compare deux relevés de la table des sprites Mega Drive (releve_appelants.ps1 -Table, lignes « T »).
Chaque table est numérotée par la boucle principale qui l'a produite : on compare les boucles relevées dans
les deux fichiers (la cadence peut changer d'une version à l'autre sans changer les tables produites).
Usage : python -I compare_tables.py reference.txt essai.txt"""
import sys


def tables(f):
    """{numéro de boucle : table} (lignes « T n entrées... »)"""
    res = {}
    for l in open(f):
        if l.startswith("T"):
            p = l.split(" ", 2)
            res[int(p[1])] = p[2].strip() if len(p) > 2 else ""
    return res


def main():
    a, b = tables(sys.argv[1]), tables(sys.argv[2])
    communs = sorted(set(a) & set(b))
    diff = [i for i in communs if a[i] != b[i]]
    print(f"tables : référence {len(a)}, essai {len(b)}, communes {len(communs)} ; {len(diff)} différentes")
    for i in diff[:3]:
        ea, eb = a[i].split(), b[i].split()
        print(f"  n° {i} : {len(ea)} / {len(eb)} entrées ; première différence :",
              next(((k, x, y) for k, (x, y) in enumerate(zip(ea, eb)) if x != y), "longueur"))


if __name__ == "__main__":
    main()
