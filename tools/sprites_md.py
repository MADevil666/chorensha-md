"""Palettes des sprites pour la Mega Drive.

Le X68000 a 16 palettes de sprites de 15 couleurs (5 bits par composante) ; la Mega Drive n'en laisse que
2 lignes de 15 couleurs aux sprites (9 bits), les 2 autres servant au décor. Chaque palette X68000 est
affectée à une ligne Mega Drive, avec une table de correspondance de ses 16 couleurs : au moment de
mettre un motif en VRAM, la Mega Drive convertit ses pixels avec cette table (motif + palette = une entrée
du cache).

Le choix (répartition des palettes sur les 2 lignes et 2 x 15 couleurs) minimise l'erreur de couleur
pondérée par le nombre de pixels réellement affichés (relevé tools/mame/tampons_md.lua).

Usage : python -I sprites_md.py tampons.txt dossier_xsp palettes_sprites.pal sortie_entete.h [releves...]
  releves : relevés de parties (tools/recomp/releve_appelants.ps1 -Couples), qui ne servent qu'à ajouter des
  couples (motif, palette) pré-convertis en ROM ; le choix des palettes ne dépend que de tampons.txt.
"""
import itertools
import struct
import sys

import numpy as np

sys.path.insert(0, __file__.rsplit("\\", 1)[0].rsplit("/", 1)[0])
from analyse_sprites import charge_xsp, pieces  # noqa: E402


def x68_vers_rgb3(c):
    g, r, b = (c >> 11) & 31, (c >> 6) & 31, (c >> 1) & 31
    return tuple(int(v * 7 / 31 + 0.5) for v in (r, g, b))


def poids_pixels(tampons, refs, frm, pcg):
    """poids[palette][indice] = nombre de pixels affichés"""
    hist_motif = {}

    def hist(pt):
        if pt not in hist_motif:
            h = np.zeros(16)
            for o in range(pt * 128, pt * 128 + 128):
                b = pcg[o]
                h[b >> 4] += 1
                h[b & 15] += 1
            hist_motif[pt] = h
        return hist_motif[pt]
    poids = np.zeros((16, 16))
    for l in open(tampons):
        p = l.split()
        if p[0] == "O":
            for x, y, pt, at in pieces(tuple(int(v) for v in p[1:]), refs, frm):
                if 0 < x < 288 and 0 < y < 288:
                    poids[(at >> 8) & 15] += hist(pt)
        elif p[0] == "S":
            x, y, pt, at = (int(v) for v in p[1:])
            poids[(at >> 8) & 15] += hist(pt)
    poids[:, 0] = 0
    return poids


def kmoyennes(points, w, k):
    """k-moyennes pondérées sur la grille 0..7 ; rend (centres entiers, erreur)"""
    uniq = len(points)
    if uniq <= k:
        return points.copy(), 0.0
    # départ : points les plus lourds puis les plus éloignés
    c = [points[np.argmax(w)]]
    for _ in range(k - 1):
        d = np.min(((points[:, None, :] - np.array(c)[None]) ** 2).sum(-1), axis=1) * w
        c.append(points[np.argmax(d)])
    c = np.array(c, dtype=float)
    for _ in range(12):
        d = ((points[:, None, :] - c[None]) ** 2).sum(-1)
        a = d.argmin(1)
        for j in range(k):
            m = a == j
            if m.any():
                c[j] = (points[m] * w[m, None]).sum(0) / w[m].sum()
    c = np.clip(np.rint(c), 0, 7)
    d = ((points[:, None, :] - c[None]) ** 2).sum(-1)
    return c.astype(int), float((d.min(1) * w).sum())


def groupe(pals, couleurs, poids):
    pts = {}
    for p in pals:
        for i in range(1, 16):
            if poids[p][i] > 0:
                pts[couleurs[p][i]] = pts.get(couleurs[p][i], 0) + poids[p][i]
    if not pts:
        return np.zeros((0, 3), int), 0.0
    points = np.array(list(pts.keys()), dtype=float)
    w = np.array(list(pts.values()))
    return kmoyennes(points, w, 15)


def main():
    tampons, dxsp, fpal, sortie = sys.argv[1:5]
    refs, frm = charge_xsp(dxsp)
    pcg = open(f"{dxsp}/xsp_pcg.bin", "rb").read()
    pal = open(fpal, "rb").read()
    couleurs = [[x68_vers_rgb3(c) for c in struct.unpack_from(">16H", pal, p * 32)] for p in range(16)]
    poids = poids_pixels(tampons, refs, frm, pcg)
    utilisees = [p for p in range(16) if poids[p].sum() > 0]
    print("palettes utilisées :", utilisees)
    # recherche exhaustive de la répartition (la palette la plus utilisée est sur la ligne 0)
    meilleur = None
    tete, reste = utilisees[0], utilisees[1:]
    for choix in itertools.product((0, 1), repeat=len(reste)):
        g0 = [tete] + [p for p, c in zip(reste, choix) if c == 0]
        g1 = [p for p, c in zip(reste, choix) if c == 1]
        c0, e0 = groupe(g0, couleurs, poids)
        c1, e1 = groupe(g1, couleurs, poids)
        if meilleur is None or e0 + e1 < meilleur[0]:
            meilleur = (e0 + e1, g0, g1, c0, c1)
    err, g0, g1, c0, c1 = meilleur
    total = poids.sum()
    print(f"lignes : {g0} / {g1} ; erreur moyenne {np.sqrt(err / total):.3f} (échelle 0..7 par composante)")
    lignes = [list(map(tuple, c0)), list(map(tuple, c1))]
    ligne_de = [0] * 16
    remap = [[0] * 16 for _ in range(16)]
    for p in range(16):
        l = 1 if p in g1 else 0
        ligne_de[p] = l
        cs = lignes[l] or [(0, 0, 0)]
        for i in range(1, 16):
            c = np.array(couleurs[p][i])
            d = [((c - np.array(m)) ** 2).sum() for m in cs]
            remap[p][i] = 1 + int(np.argmin(d))
    def md(c):
        r, g, b = c
        return (b << 9) | (g << 5) | (r << 1)
    L = ["/* Généré par tools/sprites_md.py : palettes des sprites (2 lignes Mega Drive pour 16 palettes X68000) */",
         "#ifndef CRS_SPR_PAL_H", "#define CRS_SPR_PAL_H", ""]
    for l in range(2):
        cs = [md(c) for c in lignes[l]] + [0] * (15 - len(lignes[l]))
        L.append(f"static const u16 crs_spr_ligne{l}[16] = {{ 0x0000, " + ", ".join(f"0x{v:03X}" for v in cs) + " };")
    L.append("/* ligne Mega Drive (0 = PAL2, 1 = PAL3) de chaque palette X68000 */")
    L.append("static const u8 crs_spr_ligne_de[16] = { " + ", ".join(str(v) for v in ligne_de) + " };")
    L.append("/* conversion d'un octet de motif (2 pixels) pour chaque palette X68000 */")
    L.append("static const u8 crs_spr_conv[16][256] = {")
    for p in range(16):
        octets = [(remap[p][b >> 4] << 4) | remap[p][b & 15] for b in range(256)]
        L.append("\t{ " + ", ".join(str(v) for v in octets) + " },")
    L += ["};", "", "#endif", ""]
    open(sortie, "w", encoding="utf-8").write("\n".join(L))

    # motifs déjà convertis en ROM pour chaque couple (motif, palette) relevé : la Mega Drive les envoie
    # en VRAM par DMA sans calcul. Index : u16 [16 palettes][2048 motifs] -> numéro dans la banque.
    couples = couples_releves(tampons, refs, frm)
    for r in sys.argv[5:]:
        couples |= couples_releves(r, refs, frm)
    couples = sorted(couples)
    banque = bytearray()
    index = [[0xFFFF] * 2048 for _ in range(16)]
    for k, (pt, p) in enumerate(couples):
        index[p][pt] = k
        conv = [(remap[p][b >> 4] << 4) | remap[p][b & 15] for b in range(256)]
        banque += bytes(conv[b] for b in pcg[pt * 128:pt * 128 + 128])
    dossier = sortie.rsplit("\\", 1)[0].rsplit("/", 1)[0]
    res = dossier.replace("src", "res", 1) if "src" in dossier else dossier
    open(f"{res}/spr_conv.bin", "wb").write(banque)
    open(f"{res}/spr_index.bin", "wb").write(b"".join(struct.pack(">2048H", *index[p]) for p in range(16)))
    print(f"{len(couples)} couples (motif, palette) convertis : {len(banque)} octets -> {res}")


def couples_releves(tampons, refs, frm):
    s = set()
    for l in open(tampons):
        p = l.split()
        if not p or p[0] not in ("O", "S"):
            continue
        if len(p) == 6:                     # relevé de releve_appelants : colonne de l'appelant en plus
            del p[1]
        if p[0] == "O":
            num, info = int(p[3]) & 0x1FFF, int(p[4])   # bits 13-15 : effets allégés (crs_talons.s)
            n, _, i = refs[num]
            for k in range(n):                           # toutes les pièces, quelle que soit la position
                pt, rv = struct.unpack_from(">HH", frm, (i + k) * 8 + 4)
                s.add((pt & 0x7FF, ((rv ^ info) >> 8) & 15))
        elif p[0] == "S":
            pt, at = int(p[3]), int(p[4])
            s.add((pt & 0x7FF, (at >> 8) & 15))
    return s


if __name__ == "__main__":
    main()
