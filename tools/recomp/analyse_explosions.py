"""Étude : afficher les explosions (objets composés d'origine) en quelques gros sprites pré-composés.
   analyse_explosions.py releve.txt [releve2.txt ...] [--planche dossier]
Pour chaque appelant d'effets (catégories 3 et 5 de config_proto.json « appels_talons ») et chaque image d'objet :
pièces 16x16 d'origine (= sprites MD en FULL), image pré-composée recouverte de sprites MD (jusqu'à 32x32, une
ligne de palette par sprite), tuiles, largeur max sur une ligne. Puis bilan pondéré par les entrées du relevé et
pic par image (sprites, tuiles distinctes à garder en VRAM)."""
import sys, os, struct, collections
import numpy as np

R = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.insert(0, os.path.join(R, 'tools'))
from x68gfx import decode_pcg16  # noqa: E402

D = os.path.join(R, 'megadrive/proto/res/crs')
pcg = decode_pcg16(open(os.path.join(D, 'xsp_pcg.bin'), 'rb').read())
ref = open(os.path.join(D, 'xsp_ref.bin'), 'rb').read()
frm = open(os.path.join(D, 'xsp_frm.bin'), 'rb').read()
# ligne Mega Drive (0 = PAL2, 1 = PAL3) de chaque palette X68000 (crs_spr_pal.h)
LIGNE = [0, 0, 1, 1, 1, 0, 1, 0, 0, 1, 1, 0, 0, 0, 1, 0]

APPELS = {'00ef58': 'expl', '00f466': 'expl', '01008c': 'expl', '010bfe': 'anim',
          '0101d2': 'bombe anneaux', '00ffaa': 'bombe boules'}


def pieces(num, info):
    n, _, i = struct.unpack_from('>HHI', ref, 8 * num)
    x = y = 0
    out = []
    for k in range(n):
        dx, dy, pt, rv = struct.unpack_from('>hhHH', frm, (i + k) * 8)
        x += -dx if info & 0x4000 else dx
        y += -dy if info & 0x8000 else dy
        out.append((x, y, pt & 0x7FF, rv ^ info))
    return out


def compose(ps):
    """image (indices 1..15, 0 = vide) et carte des lignes de palette (-1 vide, 2 = conflit)"""
    x0 = min(p[0] for p in ps); y0 = min(p[1] for p in ps)
    W = max(p[0] for p in ps) - x0 + 16; H = max(p[1] for p in ps) - y0 + 16
    img = np.zeros((H, W), np.uint8); lig = np.full((H, W), -1, np.int8)
    for x, y, pt, rv in ps:
        m = pcg[pt]
        if rv & 0x4000: m = m[:, ::-1]
        if rv & 0x8000: m = m[::-1, :]
        l = LIGNE[(rv >> 8) & 15]
        sl = (slice(y - y0, y - y0 + 16), slice(x - x0, x - x0 + 16))
        nz = m != 0
        img[sl][nz] = m[nz]
        lig[sl][nz] = l
    return img, lig


def couvre(lig, ox, oy):
    """recouvrement glouton des tuiles 8x8 non vides par des sprites <= 32x32 de même ligne de palette.
       renvoie (sprites, tuiles, largeur max par ligne, conflits)"""
    H, W = lig.shape
    th = (H + oy + 7) // 8; tw = (W + ox + 7) // 8
    g = np.full((th * 8, tw * 8), -1, np.int8)
    g[oy:oy + H, ox:ox + W] = lig
    t = np.full((th, tw), -1, np.int8); conflit = 0
    for j in range(th):
        for i in range(tw):
            b = g[j * 8:j * 8 + 8, i * 8:i * 8 + 8]
            v = set(b[b >= 0].tolist())
            if len(v) > 1: conflit += 1
            if v: t[j, i] = min(v)
    reste = t >= 0
    sprites = []
    # balayage : la première tuile restante (ordre ligne) est le coin haut-gauche d'un sprite ;
    # on prend la taille qui couvre le plus de tuiles restantes (à égalité, la plus petite)
    tl = t.tolist(); rl = reste.tolist()
    for j in range(th):
        for i in range(tw):
            if not rl[j][i]: continue
            l = tl[j][i]; best = None
            for h in range(1, 5):
                if j + h > th: break
                for w in range(1, 5):
                    if i + w > tw: break
                    ok = True; gain = 0
                    for jj in range(j, j + h):
                        for ii in range(i, i + w):
                            v = tl[jj][ii]
                            if v >= 0 and v != l: ok = False
                            if rl[jj][ii]: gain += 1
                    if not ok: continue
                    cle = (gain, -h * w)
                    if best is None or cle > best[0]: best = (cle, h, w)
            _, h, w = best
            for jj in range(j, j + h):
                for ii in range(i, i + w): rl[jj][ii] = False
            sprites.append((j, i, h, w))
    tuiles = sum(h * w for _, _, h, w in sprites)
    larg = max((sum(8 * w for j, i, h, w in sprites if j <= r < j + h) for r in range(th)), default=0)
    return len(sprites), tuiles, larg, conflit


cache = {}


def etudie(num, info):
    k = (num, info & 0x0F00)
    if k not in cache:
        ps = pieces(num, info & 0x0F00)
        if not ps:
            cache[k] = None
            return None
        img, lig = compose(ps)
        mieux = min((couvre(lig, ox, oy) for ox in range(0, 8, 2) for oy in range(0, 8, 2)),
                    key=lambda r: (r[0], r[1]))
        # pièces d'origine : largeur max sur une ligne
        rows = collections.Counter()
        y0 = min(p[1] for p in ps)
        for x, y, pt, rv in ps:
            for r in range(16): rows[y - y0 + r] += 16
        cache[k] = dict(n=len(ps), motifs={p[2] for p in ps}, h=img.shape[0], w=img.shape[1],
                        spr=mieux[0], tuiles=mieux[1], larg=mieux[2], conflit=mieux[3],
                        larg0=max(rows.values()), img=img, lig=lig)
    return cache[k]


def main():
    args = sys.argv[1:]
    planche = None
    if '--planche' in args:
        i = args.index('--planche'); planche = args[i + 1]; del args[i:i + 2]
    tot = collections.defaultdict(lambda: collections.Counter())
    vus = collections.defaultdict(collections.Counter)
    pics = []
    for f in args:
        cur = None
        for l in open(f):
            t = l.split()
            if t[0] == 'I':
                if cur: pics.append(cur)
                cur = collections.Counter(); cur['k'] = set()
                continue
            if t[0] != 'O' or t[1] not in APPELS: continue
            g = APPELS[t[1]]
            num, info = int(t[4]), int(t[5])
            e = etudie(num, info)
            if e is None: continue
            vus[g][(num, info & 0x0F00)] += 1
            s = tot[g]
            s['entrees'] += 1; s['p0'] += e['n']; s['p1'] += e['spr']
            s['p3'] += (e['n'] + 2) // 3
            cur['p0'] += e['n']; cur['p1'] += e['spr']
            cur['k'].add((num, info & 0x0F00))
        if cur: pics.append(cur)

    print('Groupe           entrées  sprites FULL  sprites LIGHT(1/3)  pré-composés  gain/FULL')
    for g, s in tot.items():
        print('%-15s %8d %13d %19d %13d %9.0f %%' % (g, s['entrees'], s['p0'], s['p3'], s['p1'],
                                                    100 * (1 - s['p1'] / max(1, s['p0']))))
    print()
    for g in vus:
        cles = vus[g]
        tu = sum(cache[k]['tuiles'] for k in cles)
        motifs = set().union(*(cache[k]['motifs'] for k in cles))
        conf = sum(1 for k in cles if cache[k]['conflit'])
        print('%s : %d images d\'objet distinctes, %d tuiles pré-composées en tout (motifs d\'origine : %d = %d tuiles),'
              ' %d avec 2 lignes de palette dans une tuile' % (g, len(cles), tu, len(motifs), 4 * len(motifs), conf))
        print('   num  pal  pièces  taille   sprites  tuiles  larg.ligne(orig->comp)  fréquence')
        for k, c in cles.most_common(14):
            e = cache[k]
            print('  %4d  %3d  %6d  %3dx%-3d  %7d  %6d  %8d -> %-8d  %8d' % (
                k[0], k[1] >> 8, e['n'], e['w'], e['h'], e['spr'], e['tuiles'], e['larg0'], e['larg'], c))
        print()
    pics.sort(key=lambda c: -c['p0'])
    print('Pires images (effets étudiés) : sprites FULL -> pré-composés, tuiles distinctes nécessaires')
    for c in pics[:10]:
        print('  %4d -> %4d   %5d tuiles (%d images d\'objet)' % (c['p0'], c['p1'], sum(cache[k]['tuiles'] for k in c['k']), len(c['k'])))
    tmax = max(sum(cache[k]['tuiles'] for k in c['k']) for c in pics if c['k'])
    print('Tuiles distinctes max dans une image :', tmax)
    if planche:
        from PIL import Image
        os.makedirs(planche, exist_ok=True)
        for g in vus:
            ks = [k for k, _ in vus[g].most_common(48)]
            T = 72
            a = np.zeros((((len(ks) + 7) // 8) * T, 8 * T, 3), np.uint8); a[:] = (16, 16, 40)
            for n, k in enumerate(ks):
                e = cache[k]; im = e['img'][:T, :T]; lg = e['lig'][:T, :T]
                oy, ox = (n // 8) * T, (n % 8) * T
                coul = np.stack([im * 16, im * 12 * (lg != 1), im * 16 * (lg == 1)], -1).clip(0, 255)
                a[oy:oy + im.shape[0], ox:ox + im.shape[1]] = coul
            Image.fromarray(a).save(os.path.join(planche, g.replace(' ', '_') + '.png'))


main()
