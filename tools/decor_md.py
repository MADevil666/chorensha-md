"""
Décor Mega Drive pour tous les stages : tuiles en « emplacements » de couleur indépendants de la palette.

Sur X68000, le décor est dessiné avec les index 0..255 de la palette graphique, et chaque stage (et chaque fondu)
change cette palette (bg_*.pal, calculée par le jeu dans D_04a11c). La Mega Drive n'a que 2 lignes de 15 couleurs
pour le décor. On regroupe donc les index X68000 utilisés par le décor (97) en 2 x 15 emplacements, d'après leur
couleur dans TOUTES les palettes de décor à la fois (k-moyennes sur des vecteurs de couleurs mis bout à bout) ;
chaque tuile 8x8 est rendue avec une des 2 lignes. À l'exécution (src/decor.c), la couleur d'un emplacement est
la moyenne pondérée des couleurs actuelles de ses index : tous les stages et les fondus d'origine sont rendus.

Sorties : <res>/bg_chips.png (les 256 blocs de map.chp, 8 par rangée, pixels = ligne << 4 | emplacement + 1 ;
palette du PNG = stage 1) et <src>/decor_pal.h (membres de chaque emplacement).

Usage : python decor_md.py <XSP_DAT> <res> <decor_pal.h> [palettes supplémentaires .pal...]
"""
import glob
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from x68gfx import decode_cells8, load_pal  # noqa: E402

MD_LEVELS = np.array([0, 52, 87, 116, 144, 172, 206, 255])
K = 15
# lumières rouges du décor : index que la routine d'image du jeu écrit droit dans le matériel (L_005b94, $E82122 42 A2 C2),
# du noir au rouge vif et retour en 64 images ; absents de la palette de travail, ils ont leur emplacement à eux
ROUGES = (0x91, 0xA1, 0xD1, 0xE1)


def chips_index(xsp, chp_nom="map.chp", pcg_nom="bg_pcg.sp"):
    """Les 256 blocs de 32x32 en index X68000 (-1 = transparent), 8 blocs par rangée : (1024, 256)."""
    chp = open(os.path.join(xsp, chp_nom), "rb").read()
    cells = decode_cells8(open(os.path.join(xsp, pcg_nom), "rb").read())
    attrs = np.frombuffer(chp[8:8 + 256 * 32], dtype=">u2").reshape(256, 4, 4)
    out = np.full((1024, 256), -1, dtype=np.int16)
    for c in range(256):
        y0, x0 = (c >> 3) * 32, (c & 7) * 32
        for r in range(4):
            for k in range(4):
                a = int(attrs[c, r, k])
                px = cells[a & 0xFF]
                if a & 0x4000:
                    px = px[:, ::-1]
                if a & 0x8000:
                    px = px[::-1, :]
                p = (a >> 8) & 15
                out[y0 + r * 8:y0 + r * 8 + 8, x0 + k * 8:x0 + k * 8 + 8] = np.where(px == 0, -1, p * 16 + px.astype(np.int16))
    return out


def usage_blocs(xsp):
    n = np.ones(256)
    for layer in ("bg0", "bg1"):
        m = open(os.path.join(xsp, "map." + layer), "rb").read()
        np.add.at(n, np.frombuffer(m[16:16 + 8 * 1024], dtype=np.uint8), 1)
    return n


def kmeans(pts, w, k, iters=30):
    if len(pts) <= k:
        return pts.copy()
    cent = pts[np.argsort(-w)[:k]].copy()
    for _ in range(iters):
        lab = ((pts[:, None] - cent[None]) ** 2).sum(-1).argmin(1)
        for j in range(k):
            m = lab == j
            if m.any():
                cent[j] = (pts[m] * w[m, None]).sum(0) / w[m].sum()
    return cent


def main(xsp, res, entete, *extra):
    pals = [np.array(load_pal(f), dtype=np.float64) for f in sorted(glob.glob(os.path.join(xsp, "bg_*.pal")))]
    pals += [np.array(load_pal(f), dtype=np.float64) for f in extra]
    ref = pals[-1] if extra else np.array(load_pal(os.path.join(xsp, "bg_fb_nw.pal")), dtype=np.float64)
    genere(xsp, "map.chp", "bg_pcg.sp", pals, ref, os.path.join(res, "bg_chips.png"), entete, "decor_pal", sombre=True)
    # fin du jeu (« the real world », banque 1 du décor : end.chp / end_pcg.sp) : palette fondue de bg_dark vers
    # bg_lite (L_00d980) ; jeu de blocs et emplacements à part, chargés à la place de ceux des stages (decor.c)
    sombre = np.array(load_pal(os.path.join(xsp, "bg_dark.pal")), dtype=np.float64)
    clair = np.array(load_pal(os.path.join(xsp, "bg_lite.pal")), dtype=np.float64)
    fondus = [sombre + (clair - sombre) * t for t in (0, 0.25, 0.5, 0.75, 1)]
    genere(xsp, "end.chp", "end_pcg.sp", fondus, clair, os.path.join(res, "bg_end.png"),
           os.path.join(os.path.dirname(entete), "decor_fin_pal.h"), "decor_fin_pal")


def echelle(p, sombre):
    """couleurs 0..255 -> échelle de regroupement : 0..7 en niveaux normaux ; avec sombre (décor des stages,
    affiché en shadow : niveaux 0 29 52 70 87 101 116 130), 0..7 sur 0..130, plafonné un peu au-dessus"""
    return np.minimum(p, 160) * 7 / 130 if sombre else p * 7 / 255


def genere(xsp, chp_nom, pcg_nom, pals, ref, png, entete, prefixe, sombre=False):
    feat = np.concatenate([echelle(p, sombre) for p in pals], axis=1)   # (256, 3 * n)

    chips = chips_index(xsp, chp_nom, pcg_nom)
    poids_bloc = usage_blocs(xsp)
    # tuiles 8x8 de la feuille, pondérées par l'usage du bloc dans les cartes
    tuiles = chips.reshape(128, 8, 32, 8).transpose(0, 2, 1, 3).reshape(-1, 64)
    bloc_de_tuile = np.array([(ty // 4) * 8 + (tx // 4) for ty in range(128) for tx in range(32)])
    contenus = []
    for t, b in zip(tuiles, bloc_de_tuile):
        idx, n = np.unique(t[t >= 0], return_counts=True)
        contenus.append((idx, n * poids_bloc[b]))

    # départ : 2 lignes selon la luminosité (palette du stage 1)
    lum = np.array([feat[i, -3:].sum(1).mean() if len(i) else 0 for i, _ in contenus])
    ligne = (lum > np.median(lum[lum > 0])).astype(int)
    for it in range(12):
        cents = []
        for L in range(2):
            acc = np.zeros(256)
            for (idx, n), l in zip(contenus, ligne):
                if l == L:
                    acc[idx] += n
            sel = np.nonzero(acc)[0]
            cents.append(kmeans(feat[sel], acc[sel], K) if len(sel) else feat[:K].copy())
        err = np.array([[float((((feat[idx][:, None] - cents[L][None]) ** 2).sum(-1).min(1) * n).sum()) if len(idx) else 0
                         for L in range(2)] for idx, n in contenus])
        nouv = err.argmin(1)
        chg = int((nouv != ligne).sum())
        ligne = nouv
        if chg == 0:
            break
    # emplacement de chaque index dans chaque ligne, membres pondérés
    empl = [((feat[:, None] - cents[L][None]) ** 2).sum(-1).argmin(1) for L in range(2)]
    membres = [[{} for _ in range(K)] for _ in range(2)]
    for (idx, n), L in zip(contenus, ligne):
        for i, nn in zip(idx, n):
            s = int(empl[L][i])
            membres[L][s][int(i)] = membres[L][s].get(int(i), 0) + float(nn)
    # rouges : un emplacement resté vide dans chaque ligne (les 2 derniers de la ligne 1 sont les opérateurs du shadow)
    rouge = [0, 0]
    if any(i in ROUGES for idx, _ in contenus for i in idx):
        for L in range(2):
            for m in membres[L]:
                for i in ROUGES:
                    m.pop(i, None)
            rouge[L] = next(s for s in range(K - 2 * L) if not membres[L][s]) + 1
            empl[L][list(ROUGES)] = rouge[L] - 1

    # erreur par palette (échelle 0..7, par point)
    rapport = []
    for k, p in enumerate(pals):
        f = echelle(p, sombre)
        e = tot = 0.0
        for L in range(2):
            for s in range(K):
                m = membres[L][s]
                if not m:
                    continue
                ii = np.array(list(m)); ww = np.array(list(m.values()))
                c = (f[ii] * ww[:, None]).sum(0) / ww.sum()
                e += float((((f[ii] - c) ** 2).sum(1) * ww).sum()); tot += ww.sum()
        rapport.append(f"palette {k} : erreur moyenne {np.sqrt(e / tot):.3f}")

    # PNG : pixels = ligne << 4 | emplacement + 1 ; couleurs du PNG = ref (stage 1 : dernière palette
    # supplémentaire, sinon bg_fb_nw)
    flat = [0] * 768
    for L in range(2):
        for s in range(K):
            m = membres[L][s]
            if m:
                ii = np.array(list(m)); ww = np.array(list(m.values()))
                c = (ref[ii] * ww[:, None]).sum(0) / ww.sum()
                md = MD_LEVELS[np.abs(c[:, None] - MD_LEVELS).argmin(1)]
                flat[(L * 16 + s + 1) * 3:(L * 16 + s + 2) * 3] = [int(v) for v in md]
    img = np.zeros((1024, 256), dtype=np.uint8)
    for n, (t, L) in enumerate(zip(tuiles, ligne)):
        ty, tx = divmod(n, 32)
        v = np.where(t >= 0, (L << 4) | (empl[L][np.maximum(t, 0)] + 1), 0).astype(np.uint8)
        img[ty * 8:ty * 8 + 8, tx * 8:tx * 8 + 8] = v.reshape(8, 8)
    im = Image.fromarray(img, "P")
    im.putpalette(flat)
    im.save(png, transparency=0)

    # en-tête : membres (index X68000, poids sur 256 par emplacement), emplacements dans l'ordre ligne * 15 + s
    debut, index, poids = [0], [], []
    for L in range(2):
        for s in range(K):
            # les 2 index les plus présents suffisent (erreur 0,80 contre 0,79 avec tous) : calcul 2,4 fois plus court
            m = dict(sorted(membres[L][s].items(), key=lambda kv: -kv[1])[:2])
            tot = sum(m.values())
            ws = [max(1, int(round(256 * v / tot))) for v in m.values()] if m else []
            if ws:
                ws[int(np.argmax(ws))] += 256 - sum(ws)        # somme exacte : 256
            index += list(m); poids += ws
            debut.append(len(index))
    h = ["/* Généré par tools/decor_md.py : couleurs du décor Mega Drive à partir de la palette graphique X68000. */",
         f"/* emplacement e = ligne * 15 + (couleur - 1) : membres [{prefixe}_debut[e], {prefixe}_debut[e + 1]) */",
         f"/* couleur (1..15) des lumières rouges dans chaque ligne, 0 : pas de rouge */",
         f"#define {prefixe.upper()}_ROUGE0  {rouge[0]}", f"#define {prefixe.upper()}_ROUGE1  {rouge[1]}",
         f"static const u16 {prefixe}_debut[{len(debut)}] = {{ {', '.join(map(str, debut))} }};",
         f"static const u8 {prefixe}_index[{len(index)}] = {{ {', '.join(map(str, index))} }};",
         f"static const u16 {prefixe}_poids[{len(poids)}] = {{ {', '.join(map(str, poids))} }};", ""]
    open(entete, "w", encoding="utf-8").write("\n".join(h))
    nt = len(np.unique(img.reshape(128, 8, 32, 8).transpose(0, 2, 1, 3).reshape(-1, 64), axis=0))
    rapport.append(f"tuiles : lignes {int((ligne == 0).sum())} / {int((ligne == 1).sum())}, {nt} tuiles distinctes, "
                   f"{len(index)} membres")
    print("\n".join(rapport))


if __name__ == "__main__":
    main(*sys.argv[1:])
