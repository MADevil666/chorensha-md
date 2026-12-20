"""Logo « MD » de l'écran titre (demande de l'utilisateur : à la place de « 68K » sous le titre), depuis
logo-md.webp à la racine du projet : seulement les lettres M (rouge) et D (vert), sans l'inscription en dessous,
recadrées et réduites à LARGEUR px. Affiché en sprites Mega Drive (menu.c), aux couleurs des lignes de palette
des sprites (crs_spr_pal.h) les plus proches de celles du logo : rouge = PAL3 couleur 15 ($02E), vert = PAL2
couleur 8 ($060). Une palette par sprite : les colonnes de tuiles du M et du D ne doivent pas se mélanger
(l'espace entre les deux lettres tombe sur une frontière de tuile, vérifié).

  logo_md.py logo-md.webp sortie.h
"""
import os
import sys
from PIL import Image

LARGEUR = 96
COULEURS = {1: (3, 15), 2: (2, 8)}   # classe -> (ligne de palette, index)


def classe(p):
    r, g, b, a = p
    if a < 128:
        return 0
    if r > 150 and g < 110 and b < 110:
        return 1                        # rouge du M
    if g > 80 and r < 90 and g > b + 30:
        return 2                        # vert du D
    return 0                            # fond blanc, inscription noire


def main():
    if not os.path.exists(sys.argv[1]):         # image absente (dépôt public) : écran titre sans logo
        vide = ('// Généré par tools/logo_md.py : ne pas modifier.\n#pragma once\n// image du logo absente : pas de logo\n'
                '#define LOGO_MD_TUILES 0\n#define LOGO_MD_SPRITES 0\n'
                'static const u8 logo_md_sprites[1][6] = { { 0 } };\nstatic const u32 logo_md_tuiles[8] = { 0 };\n')
        if not (os.path.exists(sys.argv[2]) and open(sys.argv[2], encoding="utf-8").read() == vide):
            open(sys.argv[2], "w", encoding="utf-8").write(vide)
        print(f"logo_md : {sys.argv[1]} absent, écran titre sans logo")
        return
    im = Image.open(sys.argv[1]).convert("RGBA")
    w, h = im.size
    px = im.load()
    cl = [[classe(px[x, y]) for x in range(w)] for y in range(h)]
    pts = [(x, y) for y in range(h) for x in range(w) if cl[y][x]]
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts) + 1
    y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts) + 1
    hauteur = round(LARGEUR * (y1 - y0) / (x1 - x0))
    # couverture de chaque couleur par pixel réduit (moyenne de surface), puis la couleur majoritaire
    masques = {}
    for c in (1, 2):
        m = Image.new("L", (x1 - x0, y1 - y0))
        m.putdata([255 if cl[y][x] == c else 0 for y in range(y0, y1) for x in range(x0, x1)])
        masques[c] = m.resize((LARGEUR, hauteur), Image.BOX).load()
    rangs = (hauteur + 7) // 8
    cols = LARGEUR // 8
    pix = [[0] * LARGEUR for _ in range(rangs * 8)]
    for y in range(hauteur):
        for x in range(LARGEUR):
            r, v = masques[1][x, y], masques[2][x, y]
            if max(r, v) >= 128:
                pix[y][x] = 1 if r >= v else 2
    if len(sys.argv) > 3:                       # aperçu (x4) aux couleurs Mega Drive
        ap = Image.new("RGB", (LARGEUR, rangs * 8))
        ap.putdata([{0: (0, 0, 0), 1: (255, 36, 0), 2: (0, 109, 0)}[pix[y][x]]
                    for y in range(rangs * 8) for x in range(LARGEUR)])
        ap.resize((LARGEUR * 4, rangs * 32), Image.NEAREST).save(sys.argv[3])
    # palette de chaque colonne de tuiles
    pal_col = []
    for tc in range(cols):
        vus = {pix[y][x] for y in range(rangs * 8) for x in range(tc * 8, tc * 8 + 8)} - {0}
        if len(vus) > 1:
            raise SystemExit(f"logo_md : colonne de tuiles {tc} avec les deux couleurs")
        pal_col.append(vus.pop() if vus else None)
    # colonnes vides : palette de la voisine
    for tc in range(cols):
        if pal_col[tc] is None:
            pal_col[tc] = pal_col[tc - 1] if tc else next(p for p in pal_col if p)
    # sprites : groupes de colonnes de même couleur, au plus 4 tuiles de large ; rangées par 4 tuiles au plus
    tuiles, sprites = [], []
    tc = 0
    while tc < cols:
        n = 1
        while tc + n < cols and n < 4 and pal_col[tc + n] == pal_col[tc]:
            n += 1
        ligne, index = COULEURS[pal_col[tc]]
        tr = 0
        while tr < rangs:
            m = min(4, rangs - tr)
            premiere = len(tuiles)
            for i in range(n):                      # ordre des tuiles d'un sprite : colonne par colonne
                for j in range(m):
                    t = []
                    for r in range(8):
                        v = 0
                        for k in range(8):
                            if pix[(tr + j) * 8 + r][(tc + i) * 8 + k]:
                                v |= index << (28 - 4 * k)
                        t.append(v)
                    tuiles.append(t)
            sprites.append((tc * 8, tr * 8, n, m, ligne, premiere))
            tr += m
        tc += n
    h_ = ["/* Généré par tools/logo_md.py : ne pas modifier. Logo MD de l'écran titre (menu.c). */",
          f"#define LOGO_MD_LARGEUR {LARGEUR}", f"#define LOGO_MD_HAUTEUR {hauteur}",
          f"#define LOGO_MD_TUILES {len(tuiles)}", f"#define LOGO_MD_SPRITES {len(sprites)}",
          "/* sprites : x, y (px), largeur, hauteur (tuiles), ligne de palette, première tuile */",
          "static const u8 logo_md_sprites[LOGO_MD_SPRITES][6] = {"]
    h_ += ["\t{ " + ", ".join(str(v) for v in s) + " }," for s in sprites]
    h_ += ["};", "static const u32 logo_md_tuiles[LOGO_MD_TUILES * 8] __attribute__((aligned(2))) = {"]
    h_ += ["\t" + ", ".join(f"0x{v:08X}" for v in t) + "," for t in tuiles]
    h_ += ["};"]
    texte = "\n".join(h_) + "\n"
    try:
        if open(sys.argv[2], encoding="utf-8").read() == texte:
            return
    except OSError:
        pass
    open(sys.argv[2], "w", encoding="utf-8").write(texte)
    print(f"logo_md : {LARGEUR} x {hauteur} px, {len(tuiles)} tuiles, {len(sprites)} sprites")


if __name__ == "__main__":
    main()
