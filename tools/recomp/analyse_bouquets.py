"""Étude : explosions affichées avec une bibliothèque FIXE de « bouquets » (sprites <= 32x32 regroupant plusieurs
boules d'origine, exactement à leur place relative, retournements matériels compris). Pas de DMA en jeu.
   analyse_bouquets.py releve.txt [releve2.txt ...] [--groupe expl] [--tol 0] [--planche fichier.png]
Bibliothèque choisie gloutonnement (gain pondéré par les entrées du relevé), puis bilan selon sa taille."""
import sys, os, collections
import numpy as np

R = os.path.join(os.path.dirname(__file__), '..', '..')
sys.argv, args = sys.argv[:1], sys.argv[1:]
__name__ = 'bouquets'
exec(open(os.path.join(os.path.dirname(__file__), 'analyse_explosions.py'), encoding='utf8').read()
     .replace('\nmain()\n', '\n'))

groupe = 'expl'; tol = 0; planche = None
if '--groupe' in args: i = args.index('--groupe'); groupe = args[i + 1]; del args[i:i + 2]
if '--tol' in args: i = args.index('--tol'); tol = int(args[i + 1]); del args[i:i + 2]
if '--planche' in args: i = args.index('--planche'); planche = args[i + 1]; del args[i:i + 2]

# --- images d'objet et poids (entrées du relevé) ---
poids = collections.Counter()
images = []          # par image du relevé : liste de clés
for f in args:
    cur = None
    for l in open(f):
        t = l.split()
        if t[0] == 'I':
            if cur is not None: images.append(cur)
            cur = []
            continue
        if t[0] != 'O' or APPELS.get(t[1]) != groupe: continue
        k = (int(t[4]), int(t[5]) & 0x0F00)
        if pieces(*k):
            poids[k] += 1
            cur.append(k)
    if cur is not None: images.append(cur)
cles = list(poids)
P = {k: pieces(*k) for k in cles}


def canon(groupe_ps):
    """forme canonique d'un groupe de pièces (positions relatives), aux 4 retournements près.
       renvoie (forme, largeur, hauteur)"""
    xs = [p[0] for p in groupe_ps]; ys = [p[1] for p in groupe_ps]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    if tol:
        q = lambda v: (v + tol // 2) // max(1, tol) * max(1, tol)
    else:
        q = lambda v: v
    formes = []
    for fh in (0, 1):
        for fv in (0, 1):
            f = []
            for x, y, pt, rv in groupe_ps:
                X = (x1 - x) if fh else (x - x0)
                Y = (y1 - y) if fv else (y - y0)
                f.append((q(X), q(Y), pt, (rv & 0xC000) ^ (0x4000 * fh) ^ (0x8000 * fv)))
            formes.append(tuple(sorted(f)))
    return min(formes), x1 - x0 + 16, y1 - y0 + 16


# --- occurrences candidates : groupes maximaux tenant dans 32x32 (fenêtres ancrées sur les pièces) ---
occ = {}             # clé -> liste (forme, frozenset d'indices)
formes_info = {}
for k in cles:
    ps = P[k]; vus = set(); L = []
    for a in ps:
        for b in ps:
            x0, y0 = a[0], b[1]
            idx = frozenset(i for i, p in enumerate(ps) if x0 <= p[0] <= x0 + 16 and y0 <= p[1] <= y0 + 16)
            if len(idx) < 2 or idx in vus: continue
            vus.add(idx)
            # sous-groupes de taille >= 2 : on garde le maximal et ses sous-groupes de 2-3 pièces (assez petits)
            subs = {idx}
            il = sorted(idx)
            if len(il) <= 6:
                import itertools
                for r in range(2, len(il)):
                    for c in itertools.combinations(il, r): subs.add(frozenset(c))
            for s in subs:
                fo, w, h = canon([ps[i] for i in sorted(s)])
                formes_info[fo] = (w, h, len(s))
                L.append((fo, s))
    occ[k] = list({(fo, s) for fo, s in L})


def couverture(lib):
    """application gloutonne de la bibliothèque (ordre de la liste) : sprites par clé"""
    rang = {fo: r for r, fo in enumerate(lib)}
    res = {}
    for k in cles:
        cand = sorted((o for o in occ[k] if o[0] in rang), key=lambda o: (rang[o[0]], -len(o[1])))
        pris = set(); n = 0
        for fo, s in cand:
            if pris & s: continue
            pris |= s; n += 1
        res[k] = n + len(P[k]) - len(pris)
    return res


def tuiles(fo):
    w, h, _ = formes_info[fo]
    return ((w + 7) // 8) * ((h + 7) // 8)


# --- choix glouton : à chaque tour la forme qui économise le plus de sprites pondérés par tuile ---
lib = []
pris = {k: set() for k in cles}
total0 = sum(poids[k] * len(P[k]) for k in cles)
paliers = [8, 16, 32, 48, 64, 96, 128]
print('Groupe %s, tolérance %d px : %d images d\'objet, %d sprites FULL pondérés' % (groupe, tol, len(cles), total0))
print('bouquets  tuiles   sprites   gain/FULL')
tu = 0
while len(lib) < paliers[-1]:
    score = collections.Counter()
    for k in cles:
        for fo, s in occ[k]:
            if fo in lib or pris[k] & s: continue
            score[fo] += poids[k] * (len(s) - 1)
    if not score: break
    fo = max(score, key=lambda f: score[f] / tuiles(f))
    lib.append(fo); tu += tuiles(fo)
    # mise à jour gloutonne (même règle que couverture)
    for k in cles:
        for f2, s in sorted((o for o in occ[k] if o[0] == fo), key=lambda o: -len(o[1])):
            if not (pris[k] & s): pris[k] |= s
    if len(lib) in paliers:
        c = couverture(lib)
        tot = sum(poids[k] * c[k] for k in cles)
        print('%8d  %6d  %8d   %6.1f %%' % (len(lib), tu, tot, 100 * (1 - tot / total0)))

# pics : pires images du relevé
c = couverture(lib[:32])
pics = sorted(((sum(len(P[k]) for k in im), sum(c[k] for k in im)) for im in images), reverse=True)[:8]
print('Pires images (FULL -> 32 bouquets) :', ', '.join('%d->%d' % p for p in pics))

if planche:
    from PIL import Image
    T = 40
    a = np.zeros((((min(len(lib), 64) + 15) // 16) * T, 16 * T, 3), np.uint8); a[:] = (16, 16, 40)
    for n, fo in enumerate(lib[:64]):
        img = np.zeros((32, 32), np.uint8)
        for X, Y, pt, rv in fo:
            m = pcg[pt]
            if rv & 0x4000: m = m[:, ::-1]
            if rv & 0x8000: m = m[::-1, :]
            sl = img[Y:Y + 16, X:X + 16]; nz = m[:sl.shape[0], :sl.shape[1]] != 0
            sl[nz] = m[:sl.shape[0], :sl.shape[1]][nz]
        oy, ox = (n // 16) * T, (n % 16) * T
        a[oy:oy + 32, ox:ox + 32] = np.stack([img * 16, img * 6, img * 16], -1).clip(0, 255)
    Image.fromarray(a).resize((a.shape[1] * 2, a.shape[0] * 2), Image.NEAREST).save(planche)
