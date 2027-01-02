"""Images de boss pour le plan A de la Mega Drive (crs_plan.c), précalculées (le faire pendant le jeu ralentissait).

Une image = un ou plusieurs objets XSP demandés ensemble par le jeu, à la même position relative (composants :
numéro, miroir de l'objet, décalage par rapport au premier). Recomposée à partir des pièces 16x16 des tables
d'origine (XSP_DAT : toutes les pièces, y compris celles retirées des sprites par paires_frm.py), dans l'ordre des
demandes (le premier objet devant, la première pièce devant). Les pixels gardent leur numéro de couleur d'origine :
le boss a sa propre ligne de palette, PAL3, libérée par le décor (decor_fusion_md.py), avec les 15 couleurs de sa
palette X68000 et celles de ses éclairs (palettes 15 : touché, 14 : presque détruit, 10). Un jeu = images dont les
tuiles sont chargées ensemble en VRAM (tuiles identiques fusionnées, tuiles vides = 0).

  plan_boss_md.py xsp_ref.bin xsp_frm.bin xsp_pcg.bin palettes_sprites.pal sortie.h
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from x68gfx import load_pal  # noqa: E402

H, V = 0x4000, 0x8000
COMMUN = "commun"       # en tête d'un jeu : toutes ses images dans le même cadre (un objet qui se transforme)
# jeux : liste d'images ; image = (palette normale, composants (numéro, miroir, dx, dy), dans l'ordre des demandes)
JEUX = (
    # boss final (2-7), formes 2, 3, 4 et les intermédiaires d'un seul objet (2953 après la forme 2, 2962 forme 3
    # détruite), dans un même jeu (pas de rechargement entre les formes). Restent en sprites : l'assemblage de la
    # forme 3 (2954, 2956 à 2960, pièces qui bougent les unes par rapport aux autres) et les petits 2963 / 2964.
    ((8, ((2952, 0, 0, 0),)), (8, ((2961, 0, 0, 0),)), (8, ((2965, 0, 0, 0),)), (8, ((2953, 0, 0, 0),)),
     (8, ((2962, 0, 0, 0),))),
    # boss du stage 3 : replié (2868), les 6 images de l'ouverture, déployé (2875), dans un même cadre
    (COMMUN,) + tuple((7, ((n, 0, 0, 0),)) for n in range(2868, 2876)),
    # boss du stage 5 : le corps 2910 (72 pièces) ; l'œil (2912 à 2919) et les bras articulés (2920 à 2932, de
    # priorité XSP inférieure : derrière le corps, en sprites de priorité basse) restent en sprites
    ((8, ((2910, 0, 0, 0),)),),
    # (stage 1 : 2846 + 2847, puis les deux vaisseaux 2857 : laissés en sprites à la demande de l'utilisateur,
    # le décor garde ses deux plans)
    # boss du stage 2 (2859 à 2864, animation en boucle ; puis 2865 ; détruit : deux moitiés 2867 qui s'écartent,
    # l'objet et son miroir, la première sur le plan, l'autre en sprites), dans un même jeu (pas de rechargement)
    tuple((7, ((n, 0, 0, 0),)) for n in range(2859, 2865)) + ((7, ((2865, 0, 0, 0),)), (7, ((2867, 0, 0, 0),))),
    # boss du stage 6 : deux moitiés (l'objet et son miroir).
    # Forme 1 (2897), puis abîmée : moitié gauche 2901 avec la droite 2897, puis (explosion, avant la
    # forme 2 : 160 étapes) les deux moitiés 2901, toujours à la même position ; même cadre.
    (COMMUN, (3, ((2897, 0, 0, 0), (2897, H, 0, 0))), (3, ((2901, 0, 0, 0), (2897, H, 0, 0))),
     (3, ((2901, 0, 0, 0), (2901, H, 0, 0))), (3, ((2901, 0, 0, 0),))),
    # Forme 2 fermée (2899 et 2903 16 lignes plus haut) et ouverte (2898, avec les deux tourelles 2904 sorties à 16
    # points de chaque côté : en sprites, elles dépassaient avec les tirs la limite de sprites par ligne à chaque
    # salve) ; quand les ailes 2903 et les tourelles glissent (15 images) : le corps seul (2899, 2900 ou 2898) sur le
    # plan, le reste en sprites ; images complètes d'abord ; même cadre.
    (COMMUN, (3, ((2899, 0, 0, 0), (2899, H, 0, 0), (2903, 0, 0, -16), (2903, H, 0, -16))),
     (3, ((2898, 0, 0, 0), (2898, H, 0, 0), (2904, 0, -16, 0), (2904, H, 16, 0))), (3, ((2898, 0, 0, 0), (2898, H, 0, 0))),
     (3, ((2899, 0, 0, 0), (2899, H, 0, 0))), (3, ((2900, 0, 0, 0), (2900, H, 0, 0)))),
    # Forme 3 : le cœur 2902.
    ((3, ((2902, 0, 0, 0),)),),
    # boss du stage 7 (et première forme du 2-7) : corps complet (piliers compris) ; les nacelles animées
    # (2942 à 2949, sans recouvrement avec le corps) restent en sprites
    # (une image par état des parties : centre 2940, endommagé 2950 ou détruit ; bras 2941 / 2951 de chaque côté ;
    # les plus complètes d'abord, reconnues en premier)
    tuple((9, sub + ((2939, 0, 0, 0),))
          for sub in sorted((tuple(p for p in (c, g, d) if p)
                             for c in ((2940, 0, 0, 0), (2950, 0, 0, 0), None)
                             for g in ((2941, 0, 0, 0), (2951, 0, 0, 0), None)
                             for d in ((2941, H, 0, 0), (2951, H, 0, 0), None)), key=lambda t: -len(t))),)


# Boss du stage 7 : ses parties (centre, deux ailes) clignotent séparément, comme dans l'original. Sa palette n'a que 11
# couleurs différentes sur Mega Drive : elles sont rangées dans un autre ordre (B7_ORDRE : couleur X68000 -> PAL3), et les
# 4 places gagnées donnent au centre ses propres verts (B7_CENTRE), seuls changés par ses éclairs. Les ailes changent de
# ligne de palette (crs_plan.c) : PAL0 touchées, PAL1 presque détruites ; l'ordre est choisi pour que les couleurs des sprites
# (crs_spr_pal.h) y tombent claires sur PAL0, orangées sur PAL1.
B7_CORPS, B7_CENTRES, B7_AILES = 2939, (2940, 2950), (2941, 2951)
B7_ORDRE = (0, 15, 1, 6, 4, 15, 6, 13, 12, 10, 1, 2, 3, 5, 7, 1)
B7_CENTRE = {11: 8, 12: 9, 13: 11, 14: 14}

NIVEAUX = (0, 52, 87, 116, 144, 172, 206, 255)
DEVANT = (2903, 2904)       # objets de priorité XSP supérieure à celle de leur boss : dessinés devant lui

ECLAIRS = (15, 14, 10)      # palettes X68000 des éclairs, dans l'ordre des couleurs du jeu (crs_plan.c)


def couleurs_md(pal, p):
    """les 16 couleurs de la palette X68000 p, aux niveaux Mega Drive les plus proches"""
    n = lambda v: min(range(8), key=lambda k: abs(NIVEAUX[k] - v))
    return [0] + [(n(b) << 9) | (n(g) << 5) | (n(r) << 1) for (r, g, b) in pal[p * 16 + 1:p * 16 + 16]]


def pieces_de(composants, ref, frm, pal_normale):
    """pièces (x, y, motif, palette, miroirs : bit 0 = H, bit 1 = V), dans l'ordre d'affichage (devant d'abord)"""
    out = []
    for (num, mir, ox, oy) in sorted(composants, key=lambda c: c[0] not in DEVANT):
        n, prem = struct.unpack(">HxxI", ref[num * 8:num * 8 + 8])
        mh, mv = (mir >> 14) & 1, (mir >> 15) & 1
        x = y = 0
        for k in range(n):
            dx, dy, pt, rv = struct.unpack(">hhHH", frm[(prem + k) * 8:(prem + k) * 8 + 8])
            x += -dx if mh else dx
            y += -dy if mv else dy
            fl = (((rv >> 14) & 1) ^ mh) | ((((rv >> 15) & 1) ^ mv) << 1)
            out.append((x + ox, y + oy, pt & 0x7FF, ((rv >> 8) & 15) ^ pal_normale, fl, num))
    return out


def cadre_de(pieces):
    return (min(p[0] for p in pieces) & ~7, min(p[1] for p in pieces) & ~7,
            max(p[0] for p in pieces), max(p[1] for p in pieces))


def image(pieces, pcg, tuiles, index, cadre=None, ordre=None, qui=None):
    """cadre (minx8, miny8, max x, max y) imposé : images d'un même objet qui se transforme, toutes au même
    endroit du plan (crs_plan.c les change alors sans étape intermédiaire)"""
    minx8, miny8, maxx, maxy = cadre or cadre_de(pieces)
    cols = (maxx + 16 - minx8 + 7) >> 3
    rows = (maxy + 16 - miny8 + 7) >> 3
    W, Ht = cols * 8, rows * 8
    px = [[0] * W for _ in range(Ht)]
    ligne = [[None] * cols for _ in range(rows)]
    for (x, y, m, pal, fl, num) in pieces:       # la première pièce devant : on n'écrit que sur du vide
        for v0 in range(16):
            for u0 in range(16):
                X, Y = x - minx8 + u0, y - miny8 + v0
                if px[Y][X]:
                    continue
                u = 15 - u0 if fl & 1 else u0
                v = 15 - v0 if fl & 2 else v0
                b = pcg[m * 128 + (u >> 3) * 64 + (v >> 3) * 32 + (v & 7) * 4 + ((u & 7) >> 1)]
                c = b & 15 if u & 1 else b >> 4
                if not c:
                    continue
                if ordre:
                    c = B7_CENTRE.get(c, ordre[c]) if num in B7_CENTRES else ordre[c]
                px[Y][X] = c
                if qui is not None:
                    qui.setdefault((Y >> 3, X >> 3), []).append(num)
                if ligne[Y >> 3][X >> 3] is None:
                    ligne[Y >> 3][X >> 3] = 3
    carte = []
    for ty in range(rows):
        for tx in range(cols):
            if ligne[ty][tx] is None:
                carte.append(0)
                continue
            p = [[px[ty * 8 + r][tx * 8 + i] for i in range(8)] for r in range(8)]
            enc = lambda q: tuple(sum(q[r][i] << (28 - 4 * i) for i in range(8)) for r in range(8))
            # tuile déjà connue, éventuellement retournée (bits 11 : miroir H, 12 : miroir V de la carte)
            for fl, q in ((0, p), (0x800, [r[::-1] for r in p]), (0x1000, p[::-1]), (0x1800, [r[::-1] for r in p[::-1]])):
                if enc(q) in index:
                    carte.append((ligne[ty][tx] << 13) | fl | index[enc(q)])
                    break
            else:
                tuiles.append(enc(p))
                index[enc(p)] = len(tuiles)
                carte.append((ligne[ty][tx] << 13) | index[enc(p)])
    return minx8, miny8, cols, rows, carte


def ailes(qui, cols):
    """première rangée, puis pour chaque rangée les colonnes [a, b[ de l'aile gauche (la droite : en miroir)"""
    lig = {}
    for (r, c), nums in qui.items():
        if c < cols // 2 and 2 * sum(n in B7_AILES for n in nums) > len(nums):
            lig.setdefault(r, []).append(c)
    r0, r1 = min(lig), max(lig)
    for r in range(r0, r1 + 1):
        for c in range(min(lig[r]), max(lig[r]) + 1):
            assert c in lig[r] or (r, c) not in qui, "case d'une autre partie dans l'aile"
    return r0, [(min(lig[r]), max(lig[r]) + 1) for r in range(r0, r1 + 1)]


def main():
    ref, frm, pcg = (open(f, "rb").read() for f in sys.argv[1:4])
    palettes = [tuple(c) for c in load_pal(sys.argv[4])]
    h = ["/* Généré par tools/plan_boss_md.py : ne pas modifier. Images de boss pour le plan A (crs_plan.c). */",
         "/* carte : palette (bits 13-14) | miroirs (bits 11-12) | numéro de tuile du jeu à partir de 1 (vide : la dernière) ;",
         "   composants : numéro, miroir (attributs & $C000), dx, dy par rapport au premier */"]
    jeux, images = [], []
    for j, imgs in enumerate(JEUX):
        tuiles, index = [], {}
        cartes = []                              # lignes de h qui portent les cartes de ce jeu
        cadre = None
        if imgs[0] == COMMUN:
            imgs = imgs[1:]
            cs = [cadre_de(pieces_de(comps, ref, frm, pal)) for (pal, comps) in imgs]
            cadre = (min(c[0] for c in cs), min(c[1] for c in cs), max(c[2] for c in cs), max(c[3] for c in cs))
        b7 = imgs[0][1][-1][0] == B7_CORPS
        for (pal, comps) in imgs:
            nom = "_".join(str(c[0]) for c in comps[:1]) + f"_{len(images)}"
            minx8, miny8, cols, rows, carte = image(pieces_de(comps, ref, frm, pal), pcg, tuiles, index, cadre,
                                                     B7_ORDRE if b7 else None, qui := {})
            if b7 and len(comps) == 4 and comps[1][0] == comps[2][0] == B7_AILES[0] and comps[0][0] == B7_CENTRES[0]:
                a0, al = ailes(qui, cols)
                assert rows == 64 and cols == 32
            h.append(f"static const u16 plan_c{nom}[{len(carte)}] = {{")
            for i in range(0, len(carte), cols):
                cartes.append(len(h))
                h.append("\t" + ", ".join(f"0x{v:04X}" for v in carte[i:i + cols]) + ",")
            h.append("};")
            h.append(f"static const PlanComp plan_k{nom}[{len(comps)}] = {{ " +
                     ", ".join(f"{{ {c[0]}, 0x{c[1]:04X}, {c[2]}, {c[3]} }}" for c in comps) + " };")
            images.append(f"\t{{ {j}, {minx8}, {miny8}, {cols}, {rows}, plan_c{nom}, {len(comps)}, plan_k{nom} }},")
            print(f"plan_boss_md : image {[c[0] for c in comps]} : {cols} x {rows} tuiles")
        tuiles.append((0,) * 8)                  # tuile vide (cases vides des cartes, ci-dessous)
        for k in cartes:
            h[k] = h[k].replace("0x0000", f"0x{len(tuiles):04X}")
        h.append(f"static const u32 plan_t{j}[{len(tuiles) * 8}] __attribute__((aligned(2))) = {{")
        for t in tuiles:
            h.append("\t" + ", ".join(f"0x{v:08X}" for v in t) + ",")
        h.append("};")
        pal = imgs[0][0]
        assert all(p == pal for (p, _) in imgs), "une seule palette par jeu"
        h.append(f"static const u16 plan_p{j}[{1 + len(ECLAIRS)}][16] = {{")
        for p in (pal,) + ECLAIRS:
            c = couleurs_md(palettes, p)
            if b7:
                n, d = couleurs_md(palettes, pal), [0] * 16
                for i in range(1, 16):
                    v = n[i] if p in ECLAIRS[:2] else c[i]
                    assert p != pal or d[B7_ORDRE[i]] in (0, v)
                    d[B7_ORDRE[i]] = v
                for i, k in B7_CENTRE.items():
                    d[k] = c[i]
                c = d
            h.append("\t{ " + ", ".join(f"0x{v:03X}" for v in c) + " },")
        h.append("};")
        if b7:
            h += [f"#define PLAN_B7 {j}", f"#define PLAN_AILES_R0 {a0}", f"#define PLAN_AILES_N {len(al)}",
                  f"static const u8 plan_ailes[{len(al)}][2] = {{ " + ", ".join(f"{{ {a}, {b} }}" for a, b in al) + " };",
                  "/* sprites de la palette du boss : 2 pixels, couleurs d'origine -> ordre de PAL3 */",
                  "static const u8 plan_b7_conv[256] = {"]
            h += ["\t" + ", ".join(str(B7_ORDRE[v >> 4] << 4 | B7_ORDRE[v & 15]) for v in range(i, i + 16)) + "," for i in range(0, 256, 16)]
            h.append("};")
        jeux.append(f"\t{{ {len(tuiles)}, plan_t{j}, {pal}, plan_p{j} }},")
        print(f"plan_boss_md : jeu {j} : {len(tuiles)} tuiles différentes")
    h.append("static const PlanJeu plan_jeux[] = {")
    h += jeux
    h.append("};")
    premiers = set(int(l.split("{ {")[1].split(",")[0]) for l in h if l.startswith("static const PlanComp"))
    bits = [0] * 512
    for n in premiers:
        bits[n >> 4] |= 1 << (n & 15)
    h.append("/* bit n : un objet de numéro n peut commencer une image (premier composant) */")
    h.append("static const u16 plan_premiers[512] = {")
    for i in range(0, 512, 16):
        h.append("\t" + ", ".join(f"0x{v:04X}" for v in bits[i:i + 16]) + ",")
    h.append("};")
    h.append("static const PlanImage plan_images[] = {")
    h += images
    h.append("};")
    texte = "\n".join(h) + "\n"
    try:
        if open(sys.argv[5], encoding="utf-8").read() == texte:
            return
    except OSError:
        pass
    open(sys.argv[5], "w", encoding="utf-8").write(texte)


if __name__ == "__main__":
    main()
