"""Couleurs du décor quand le shadow/highlight est suspendu (boss sur le plan A) : pour chacune des 512 couleurs
que le décor prend en shadow (niveaux 0 29 52 70 87 101 116 130 par composante), la couleur Mega Drive normale
(niveaux 0 52 87 116 144 172 206 255) la plus proche à l'oeil (distance CIE Lab), cherchée parmi les 512.
Plus proche que de prendre chaque composante séparément : écart moyen 8,5 au lieu de 11,6, pire 19,5 au lieu de
38,5 (couleurs sombres du décor, composantes X68000 de 0 à 15).

Usage : python palette_sans_shadow.py sortie.h   (écrit src/decor_inv.h, lu par decor.c)"""
import itertools
import math
import sys

NORMAL = [0, 52, 87, 116, 144, 172, 206, 255]
SHADOW = [0, 29, 52, 70, 87, 101, 116, 130]


def lab(rgb):
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = map(lin, rgb)
    x = 0.4124 * r + 0.3576 * g + 0.1805 * b
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = 0.0193 * r + 0.1192 * g + 0.9505 * b
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = f(x / 0.9505), f(y), f(z / 1.089)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def main():
    niveaux = list(itertools.product(range(8), repeat=3))
    normaux = {n: lab(tuple(NORMAL[k] for k in n)) for n in niveaux}
    table = []
    for s in niveaux:                       # index (r << 6) | (g << 3) | b
        cible = lab(tuple(SHADOW[k] for k in s))
        r, g, b = min(niveaux, key=lambda n: math.dist(normaux[n], cible))
        table.append((r << 6) | (g << 3) | b)
    lignes = ["/* Généré par tools/palette_sans_shadow.py : ne pas modifier. */",
              "/* niveaux shadow (r << 6 | g << 3 | b) -> niveaux normaux les plus proches à l'oeil, même codage */",
              "static const u16 decor_inv[512] = {"]
    for i in range(0, 512, 16):
        lignes.append("\t" + ", ".join(str(v) for v in table[i:i + 16]) + ",")
    lignes.append("};")
    open(sys.argv[1], "w", encoding="utf-8", newline="\n").write("\n".join(lignes) + "\n")


if __name__ == "__main__":
    main()
