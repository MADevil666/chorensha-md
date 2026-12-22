"""Images de boss pour le plan A de la Mega Drive (crs_plan.c), précalculées (le faire pendant le jeu ralentissait).

Une image = un ou plusieurs objets XSP demandés ensemble par le jeu, à la même position relative (composants :
numéro, miroir de l'objet, décalage par rapport au premier). Recomposée à partir des pièces 16x16 des tables
d'origine (XSP_DAT : toutes les pièces, y compris celles retirées des sprites par paires_frm.py), dans l'ordre des
demandes (le premier objet devant, la première pièce devant), avec la palette normale de l'objet ; couleurs
converties comme les sprites (crs_spr_conv / crs_spr_ligne_de de src/crs/crs_spr_pal.h). Un jeu = images dont les
tuiles sont chargées ensemble en VRAM (tuiles identiques fusionnées, tuiles vides = 0).

  plan_boss_md.py xsp_ref.bin xsp_frm.bin xsp_pcg.bin crs_spr_pal.h sortie.h
"""
import itertools
import re
import struct
import sys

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
    # Forme 1 (2897), puis abîmée : moitié gauche 2901 avec la droite 2897, puis 2901 seule ; même cadre.
    (COMMUN, (3, ((2897, 0, 0, 0), (2897, H, 0, 0))), (3, ((2901, 0, 0, 0), (2897, H, 0, 0))), (3, ((2901, 0, 0, 0),))),
    # Forme 2 fermée (2899 et 2903 16 lignes plus haut) et ouverte (2898) ; quand les ailes 2903 glissent (arrivée,
    # ouverture avec 2900) : le corps seul (2899 ou 2900) sur le plan, les ailes en sprites (devant le corps au
    # lieu de derrière : environ 2 % des pixels) ; images complètes d'abord ; même cadre.
    (COMMUN, (3, ((2899, 0, 0, 0), (2899, H, 0, 0), (2903, 0, 0, -16), (2903, H, 0, -16))), (3, ((2898, 0, 0, 0), (2898, H, 0, 0))),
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


def lit_pal(chemin):
    t = open(chemin, encoding="utf-8").read()
    ligne_de = [int(v) for v in re.search(r"crs_spr_ligne_de\[16\] = \{([^}]*)\}", t).group(1).split(",")]
    bloc = t[t.index("crs_spr_conv[16][256]"):]
    conv = [[int(v, 0) for v in re.findall(r"0x[0-9A-Fa-f]+|\d+", m)] for m in re.findall(r"\{([^{}]*)\}", bloc)[:16]]
    return ligne_de, conv


def pieces_de(composants, ref, frm, pal_normale):
    """pièces (x, y, motif, palette, miroirs : bit 0 = H, bit 1 = V), dans l'ordre d'affichage (devant d'abord)"""
    out = []
    for (num, mir, ox, oy) in composants:
        n, prem = struct.unpack(">HxxI", ref[num * 8:num * 8 + 8])
        mh, mv = (mir >> 14) & 1, (mir >> 15) & 1
        x = y = 0
        for k in range(n):
            dx, dy, pt, rv = struct.unpack(">hhHH", frm[(prem + k) * 8:(prem + k) * 8 + 8])
            x += -dx if mh else dx
            y += -dy if mv else dy
            fl = (((rv >> 14) & 1) ^ mh) | ((((rv >> 15) & 1) ^ mv) << 1)
            out.append((x + ox, y + oy, pt & 0x7FF, ((rv >> 8) & 15) ^ pal_normale, fl))
    return out


def cadre_de(pieces):
    return (min(p[0] for p in pieces) & ~7, min(p[1] for p in pieces) & ~7,
            max(p[0] for p in pieces), max(p[1] for p in pieces))


def image(pieces, pcg, ligne_de, conv, tuiles, index, cadre=None):
    """cadre (minx8, miny8, max x, max y) imposé : images d'un même objet qui se transforme, toutes au même
    endroit du plan (crs_plan.c les change alors sans étape intermédiaire)"""
    minx8, miny8, maxx, maxy = cadre or cadre_de(pieces)
    cols = (maxx + 16 - minx8 + 7) >> 3
    rows = (maxy + 16 - miny8 + 7) >> 3
    W, Ht = cols * 8, rows * 8
    px = [[0] * W for _ in range(Ht)]
    ligne = [[None] * cols for _ in range(rows)]
    for (x, y, m, pal, fl) in pieces:            # la première pièce devant : on n'écrit que sur du vide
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
                px[Y][X] = conv[pal][c * 17] & 15
                if ligne[Y >> 3][X >> 3] is None:
                    ligne[Y >> 3][X >> 3] = ligne_de[pal]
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


def main():
    ref, frm, pcg = (open(f, "rb").read() for f in sys.argv[1:4])
    ligne_de, conv = lit_pal(sys.argv[4])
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
        for (pal, comps) in imgs:
            nom = "_".join(str(c[0]) for c in comps[:1]) + f"_{len(images)}"
            minx8, miny8, cols, rows, carte = image(pieces_de(comps, ref, frm, pal), pcg, ligne_de, conv, tuiles, index, cadre)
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
        jeux.append(f"\t{{ {len(tuiles)}, plan_t{j} }},")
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
