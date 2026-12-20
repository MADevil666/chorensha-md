"""
Police de la couche texte du X68000 (XSP_DAT/SZ_TEXT.pcg) -> 128 tuiles 8x8 au format Mega Drive
(4 bits par point, point de gauche dans les 4 bits de poids fort), couleurs X68000 (index 0..15 de la
palette texte, qui est la palette 0 des sprites). La conversion vers une ligne de palette Mega Drive est
faite à l'exécution (src/texte.c), avec la table des sprites.

Décodage identique à F_02f06a (affichage d'un caractère) : le caractère c est dans le motif 16x16 n° c >> 2,
quart (c & 3) = haut-gauche, bas-gauche, haut-droite, bas-droite ; 4 plans de 32 octets (une ligne de 16 points
= 2 octets), le plan p donnant le bit p de la couleur.

Usage : python -I police_md.py SZ_TEXT.pcg police.bin
"""
import sys

src = open(sys.argv[1], "rb").read()
out = bytearray()
for c in range(128):
    base = (c >> 2) * 128
    o = (c & 3) * 16
    if o >= 32:
        o -= 31
    for r in range(8):
        pts = [0] * 8
        for p in range(4):
            b = src[base + p * 32 + o + 2 * r]
            for x in range(8):
                if b >> (7 - x) & 1:
                    pts[x] |= 1 << p
        for x in range(0, 8, 2):
            out.append(pts[x] << 4 | pts[x + 1])
open(sys.argv[2], "wb").write(out)
print(f"{sys.argv[2]} : 128 caractères, {len(out)} octets")
