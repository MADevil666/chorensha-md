"""Décor fusionné pendant les boss affichés sur le plan A (decor.c, crs_plan.c) : stages 2, 5, 6 et 7 ; fond du stage 3.

Pendant ces boss, chaque couche du décor boucle sur 16 blocs, soit 512 lignes : la hauteur du plan. La couche avant,
avec le fond dans ses trous, tient donc dans une image fixe de 32 x 64 tuiles, qu'il suffit de faire défiler. Elle
remplace les deux couches sur le plan B en une image, sans passage au noir, et le plan A est libre pour le boss.

- Calage du fond : celui des deux couches à l'écran au moment du changement, en partie normale (relevé sous MAME).
- Couleurs : une seule ligne (PAL2, PAL3 est au boss) et pas de shadow. Les teintes sombres du shadow qui n'existent pas
  en normal sont rendues par un damier de deux couleurs. 15 couleurs choisies par recherche locale (écart CIE Lab).
  Les mêmes servent quand le réglage SHADOW est coupé (sans lui, les zones sombres seraient noires).
- Lumières rouges (decor_md.py) : la 15e couleur leur est réservée quand il y en a à l'écran, decor.c l'anime.
- Tuiles : dans la place libre en VRAM derrière celles des stages (les blocs de la fin du jeu sont plus nombreux).
- Stage 3 : le fond reste, avec son propre défilement (demande de l'utilisateur) ; mêmes couleurs et mêmes damiers,
  tuile par tuile, avec une table de correspondance des tuiles normales.

  decor_fusion_md.py bg_chips.png bg_end.png map_bg0.bin map_bg1.bin decor_pal.h dossier_XSP_DAT sortie.h [apercu.png]
"""
import itertools
import os
import re
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette_sans_shadow import NORMAL, SHADOW  # noqa: E402
from x68gfx import load_pal  # noqa: E402

TILE_USER_INDEX = 16                    # SGDK ; première tuile des blocs (decor_init)
# stage : palette, première rangée de la boucle (en blocs), décalage du fond par rapport à la couche avant (lignes)
STAGES = {2: ("bg_fy_np", -240, 96), 5: ("bg_fr_nb", -624, 504), 6: ("bg_fb_ny", -752, 288), 7: ("bg_st0", -880, 488)}
FOND = (3, "bg_fy_nr", -370, -235)       # stage 3 : rangées du fond visibles pendant le boss (relevées sous MAME, avec une marge)
FOND_BOSS = -330                        # en partie normale, seulement celles d'avant celle-ci
V5_SH = [0, 0, 1, 1, 1, 2, 2, 2, 3, 3, 4, 4, 5, 5, 6] + [7] * 17         # decor.c
CONTRASTE, PENALITE = 42, 0.12          # damier : écart Lab maximal entre ses deux couleurs, coût de cet écart

NIVEAUX = np.array(list(itertools.product(range(8), repeat=3)))
RVB = np.array(NORMAL, float)[NIVEAUX]


def lineaire(c):
    c = np.asarray(c, float) / 255
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def lab(l):
    x, y, z = l @ np.array([.4124, .3576, .1805]) / .9505, l @ np.array([.2126, .7152, .0722]), l @ np.array([.0193, .1192, .9505]) / 1.089
    f = lambda t: np.where(t > .008856, np.cbrt(t), 7.787 * t + 16 / 116)
    return np.stack([116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))], -1)


LIN, LAB = lineaire(RVB), lab(lineaire(RVB))


def tuiles_uniques(png):
    """numéro et retournement de chaque case de la feuille, comme rescomp (première apparition, retournements compris)"""
    t = np.array(Image.open(png)) & 15
    vu, cases, n = {}, [], 0
    for y, x in itertools.product(range(0, t.shape[0], 8), range(0, t.shape[1], 8)):
        q = t[y:y + 8, x:x + 8]
        if q.tobytes() not in vu:
            for f, r in enumerate((q, q[:, ::-1], q[::-1], q[::-1, ::-1])):
                vu.setdefault(r.tobytes(), (n, f))
            n += 1
        cases.append(vu[q.tobytes()])
    return n, cases


def descente(P, candidats, cout):
    """remplace les couleurs une par une tant que l'écart baisse"""
    c, bouge = cout(P), True
    while bouge:
        bouge = False
        for q, k in itertools.product(range(len(P)), candidats):
            if k in P:
                continue
            R = P[:q] + [k] + P[q + 1:]
            if cout(R) < c - 1e-9:
                P, c, bouge = R, cout(R), True
    return P


def choix(cible, poids, nb=15):
    """nb couleurs, et pour chaque emplacement la paire (indices 0..14) de son damier, ou deux fois la même couleur"""
    T = lab(lineaire(cible))
    ds = np.sqrt(((T[:, None] - LAB[None]) ** 2).sum(-1))
    cand = np.unique(np.argsort(ds, 1, kind="stable")[:, :14])
    i, j = np.triu_indices(len(cand), 1)
    e = np.sqrt(((LAB[cand[i]] - LAB[cand[j]]) ** 2).sum(-1))
    i, j, e = i[e < CONTRASTE], j[e < CONTRASTE], e[e < CONTRASTE]
    dp = np.sqrt(((T[:, None] - lab((LIN[cand[i]] + LIN[cand[j]]) / 2)[None]) ** 2).sum(-1)) + PENALITE * e

    def detail(P):
        a = ds[:, cand[P]]
        m, r = a.min(1), [(k, k) for k in a.argmin(1)]
        s = np.zeros(len(cand), bool)
        s[P] = True
        w = np.nonzero(s[i] & s[j])[0]
        if len(w):
            b = dp[:, w]
            for t in np.nonzero(b.min(1) < m)[0]:
                k = w[b[t].argmin()]
                r[t], m[t] = (P.index(i[k]), P.index(j[k])), dp[t, k]
        return (m * m * poids).sum(), r

    cout = lambda P: detail(P)[0]
    P = []
    for _ in range(nb):
        P.append(min((k for k in range(len(cand)) if k not in P), key=lambda k: cout(P + [k])))
    P = descente(P, range(len(cand)), cout)
    return [int(cand[k]) for k in P], detail(P)[1], np.sqrt(cout(P) / poids.sum())


def reunit(tuiles, nb, P, place):
    """trop de tuiles (emplacements de couleur << 4 | seconde couleur du damier) : les plus proches réunies, à un retournement
    près (écart de couleur pondéré par le nombre de places nb) ; tuiles gardées, (numéro, retournement) de chacune, pire écart"""
    n, nb = len(tuiles), nb.astype(float)
    c = np.vstack([np.zeros(3), LIN[P]])
    V = np.array([[lab((c[r >> 4] + c[r & 15]) / 2).ravel() for r in (q, q[:, ::-1], q[::-1], q[::-1, ::-1])] for q in tuiles])
    E = ((V[:, 0][:, None, None] - V[None]) ** 2).sum(-1)               # tuile a remplacée par b retournée f
    F, E = E.argmin(-1), E.min(-1)
    E[np.arange(n), np.arange(n)] = np.inf
    vers, pire, restent = {k: (k, 0) for k in range(n)}, 0, n
    while restent > place:
        a, b = divmod(int((E * nb[:, None]).argmin()), n)
        pire = max(pire, np.sqrt(E[a, b] / 64))
        for k, (d, g) in vers.items():
            if d == a:
                vers[k] = (b, g ^ int(F[a, b]))
        nb[b] += nb[a]
        E[a], E[:, a] = np.inf, np.inf
        restent -= 1
    gardees = sorted({d for d, _ in vers.values()})
    return [tuiles[k] for k in gardees], [(gardees.index(vers[k][0]), vers[k][1]) for k in range(n)], pire


def main(png, png_fin, bg0, bg1, pal_h, xsp, sortie, apercu=None):
    h = open(pal_h, encoding="utf-8").read()
    tab = lambda n: [int(v) for v in re.search(n + r"\[\d+\] = \{([^}]*)\}", h)[1].split(",")]
    D, I, W = tab("decor_pal_debut"), tab("decor_pal_index"), tab("decor_pal_poids")
    rouges = [L * 15 + int(re.search(rf"DECOR_PAL_ROUGE{L}\s+(\d+)", h)[1]) - 1 for L in (0, 1)]
    C = np.array(Image.open(png)).astype(int)
    C = np.where(C & 15, (C >> 4) * 15 + (C & 15) - 1, -1)                  # emplacement de couleur 0..29, -1 : trou
    cartes = [np.frombuffer(open(f, "rb").read(), np.uint8).reshape(1024, 8) for f in (bg0, bg1)]
    bloc = lambda b: C[(b >> 3) * 32:(b >> 3) * 32 + 32, (b & 7) * 32:(b & 7) * 32 + 32]
    couche = lambda k, r0: np.vstack([np.hstack([bloc(int(b)) for b in cartes[k][r & 1023]]) for r in range(r0, r0 + 16)])
    prem, cases = tuiles_uniques(png)
    place = tuiles_uniques(png_fin)[0] - prem
    damier = np.indices((8, 8)).sum(0) & 1
    out = ["/* Généré par tools/decor_fusion_md.py : ne pas modifier. Décor des boss du plan A : couche avant et fond réunis. */",
           "/* première rangée de la boucle, tuiles à charger en base + DECOR_FUSION_TUILE, plan de 32 x 64 ;\n   stage 3 : pas de plan, mais la tuile (à partir de la première chargée) qui remplace chaque tuile du décor, ligne PAL2 puis PAL3 */",
           "typedef struct { u16 stage; s16 rang; u16 n; const u32 *tuiles; const u16 *plan; const u16 *couleurs; const u16 *place; u16 rouge; } DecorFusion;",
           f"#define DECOR_FUSION_BASE   {TILE_USER_INDEX}",
           f"#define DECOR_FUSION_TUILE  {prem}"]

    def couleurs(pal, comp):
        """emplacements montrés : couleur en shadow, puis les 15 couleurs et leurs damiers ; t[0], t[1] : les deux de chacun"""
        p = np.array(load_pal(os.path.join(xsp, pal + ".pal")), float)
        col = np.array([sum((p[I[k]] * W[k] for k in range(D[e], D[e + 1])), np.zeros(3)) / 256 for e in range(30)])
        u, n = np.unique(comp[comp >= 0], return_counts=True)
        sombre = np.zeros((30, 3))
        sombre[u] = np.array(SHADOW)[np.array(V5_SH)[np.clip(np.round(col * 31 / 255), 0, 31).astype(int)[u]]]
        r = np.isin(u, rouges)
        P, paires, e = choix(sombre[u[~r]], n[~r].astype(float), 14 if r.any() else 15)
        t = np.zeros((2, 30), int)
        for k, s in enumerate(u[~r]):
            t[:, s] = paires[k][0] + 1, paires[k][1] + 1
        if r.any():
            P.append(5 * 64)                                # rouge moyen, pour comparer les tuiles
            t[:, rouges], sombre[rouges] = 15, RVB[5 * 64]
        return sombre, P, t, e, 15 if r.any() else 0

    def ecrit(st, P, T):
        md = ", ".join(["0"] + [f"0x{(NIVEAUX[k][2] << 9) | (NIVEAUX[k][1] << 5) | (NIVEAUX[k][0] << 1):03X}" for k in P])
        out.append(f"static const u16 decor_fusion_c{st}[16] = {{ {md} }};")
        out.append(f"static const u32 decor_fusion_t{st}[] = {{")
        out.extend("\t" + ", ".join("0x" + "".join(f"{v:X}" for v in r) for r in q) + "," for q in T)
        out.append("};")
    lignes, vues = [], []
    for st, (pal, r0, dec) in STAGES.items():
        av, fond = couche(0, r0), np.roll(couche(1, r0), -dec, 0)
        comp = np.where(av >= 0, av, fond)
        assert comp.min() >= 0, "reste du vide"
        sombre, P, t, e1, rg = couleurs(pal, comp)
        # tuiles, retournements compris (le damier d'une tuile retournée change de phase : invisible)
        vu, tuiles, plan = {}, [], []
        for y, x in itertools.product(range(0, 512, 8), range(0, 256, 8)):
            # emplacements aux mêmes couleurs confondus
            q = comp[y:y + 8, x:x + 8]
            q = t[0][q] * 16 + t[1][q]
            for f, r in enumerate((q, q[:, ::-1], q[::-1], q[::-1, ::-1])):
                if r.tobytes() in vu:
                    plan.append((vu[r.tobytes()], f))
                    break
            else:
                vu[q.tobytes()] = len(tuiles)
                plan.append((len(tuiles), 0))
                tuiles.append(q)
        brut = len(tuiles)
        tuiles, vers, pire = reunit(tuiles, np.bincount([k for k, _ in plan], minlength=brut), P, place)
        plan = [(vers[k][0], f ^ vers[k][1]) for k, f in plan]
        if pire:
            print(f"decor_fusion_md : stage {st} : {brut} tuiles ramenées à {place}, écart Lab moyen de la pire {pire:.1f}")
        T = [np.where(damier, q >> 4, q & 15) for q in tuiles]
        ecrit(st, P, T)
        mots = [0x4000 | (f >> 1) << 12 | (f & 1) << 11 | (TILE_USER_INDEX + prem + k) for k, f in plan]
        out.append(f"static const u16 decor_fusion_p{st}[2048] = {{")
        out += ["\t" + ", ".join(f"0x{m:04X}" for m in mots[k:k + 32]) + "," for k in range(0, 2048, 32)]
        out.append("};")
        lignes.append(f"\t{{ {st}, {r0}, {len(T)}, decor_fusion_t{st}, decor_fusion_p{st}, decor_fusion_c{st}, NULL, {rg} }},")
        print(f"decor_fusion_md : stage {st} : {len(T)} tuiles (place : {place}), écart de couleur (Lab) {e1:.1f}")
        if apercu:
            im = np.zeros((512, 256), int)
            for k, (q, f) in enumerate(plan):
                r = T[q]
                r = r[:, ::-1] if f & 1 else r
                im[k // 32 * 8:k // 32 * 8 + 8, k % 32 * 8:k % 32 * 8 + 8] = r[::-1] if f & 2 else r
            vues.append(np.hstack([sombre[comp], RVB[np.array(P)[im - 1]]]))
    st, pal, a, b = FOND
    fond = np.vstack([np.hstack([bloc(int(v)) for v in cartes[1][r & 1023]]) for r in range(a, b)])
    _, P, t, e, rg = couleurs(pal, fond)
    # tuiles du fond (numéro, plus DECOR_FUSION_TUILE si ses couleurs sont celles de la 2e ligne)
    tuiles, nb = {}, {}
    for r in range(a, b):
        poids = 20 if r < FOND_BOSS else 1
        for v in cartes[1][r & 1023]:
            for y, x in itertools.product(range((v >> 3) * 4, (v >> 3) * 4 + 4), range((v & 7) * 4, (v & 7) * 4 + 4)):
                q, (n, f) = C[y * 8:y * 8 + 8, x * 8:x * 8 + 8], cases[y * 32 + x]
                k = n + (prem if q.max() >= 15 else 0)
                if k not in tuiles:
                    q = q[:, ::-1] if f & 1 else q
                    q = q[::-1] if f & 2 else q         # telle que dans la tuile n
                    tuiles[k] = np.where(q >= 0, t[0][q] * 16 + t[1][q], 0)
                nb[k] = nb.get(k, 0) + poids
    brut, (T, vers, pire) = len(tuiles), reunit(list(tuiles.values()), np.array(list(nb.values())), P, place)
    if pire:
        print(f"decor_fusion_md : stage {st} : {brut} tuiles ramenées à {place}, écart Lab moyen de la pire {pire:.1f}")
    T = [np.where(damier, q >> 4, q & 15) for q in T]
    corr = np.zeros(2 * prem, int)
    for k, (n, f) in zip(tuiles, vers):
        corr[k] = n | f << 11
    ecrit(st, P, T)
    out.append(f"static const u16 decor_fusion_r{st}[{2 * prem}] = {{ {', '.join(map(str, corr))} }};")
    lignes.append(f"\t{{ {st}, 0, {len(T)}, decor_fusion_t{st}, NULL, decor_fusion_c{st}, decor_fusion_r{st}, {rg} }},")
    print(f"decor_fusion_md : stage {st} (fond seul) : {len(T)} tuiles, écart de couleur (Lab) {e:.1f}")
    out += ["static const DecorFusion decor_fusions[] = {"] + lignes + ["};", ""]
    texte = "\n".join(out)
    if not os.path.exists(sortie) or open(sortie, encoding="utf-8").read() != texte:
        open(sortie, "w", encoding="utf-8").write(texte)
    if apercu:
        Image.fromarray(np.vstack([v[:256] for v in vues]).astype(np.uint8)).save(apercu)


if __name__ == "__main__":
    main(*sys.argv[1:])
