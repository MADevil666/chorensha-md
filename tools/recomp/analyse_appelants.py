"""Statistiques des demandes de sprites par appelant d'origine (relevé tools/mame/releve_appelants.lua).
   analyse_appelants.py releve.txt [releve2.txt ...]
Pour chaque adresse d'appel : fonction d'origine qui la contient, entrées, pièces 16x16 (sprites Mega Drive),
maximum de pièces dans une image, numéros d'objet / motifs les plus fréquents."""
import sys, json, struct, collections, bisect, os

R = os.path.join(os.path.dirname(__file__), '..', '..')
ref = open(os.path.join(R, 'megadrive/proto/res/crs/xsp_ref.bin'), 'rb').read()
base = json.load(open(os.path.join(R, 'extraction/desassemblage/base.json'), encoding='utf8'))
fonctions = sorted(base['fonctions'])


def pieces(num):
    if 8 * num + 8 > len(ref):
        return 0
    return struct.unpack_from('>H', ref, 8 * num)[0]


def fonction(a):
    i = bisect.bisect_right(fonctions, a) - 1
    return 'F_%06x' % fonctions[i] if i >= 0 else '?'


stats = collections.defaultdict(lambda: {'e': 0, 'p': 0, 'max': 0, 'nums': collections.Counter(), 'images': 0})
images = 0
pieces_image = []
for fichier in sys.argv[1:]:
    cur = None
    for ligne in open(fichier):
        t = ligne.split()
        if t[0] == 'I':
            if cur is not None:
                tot = 0
                for k, (e, p) in cur.items():
                    s = stats[k]
                    s['max'] = max(s['max'], p)
                    s['images'] += 1
                    tot += p
                pieces_image.append(tot)
            cur = collections.defaultdict(lambda: [0, 0])
            images += 1
            continue
        app = int(t[1], 16)
        num = int(t[4])
        p = pieces(num) if t[0] == 'O' else 1
        k = (t[0], app)
        s = stats[k]
        s['e'] += 1
        s['p'] += p
        s['nums'][num] += 1
        cur[k][0] += 1
        cur[k][1] += p

print('%d images, pièces par image : moyenne %.1f, max %d, images > 80 : %d' % (
    images, sum(pieces_image) / max(1, len(pieces_image)), max(pieces_image), sum(1 for x in pieces_image if x > 80)))
print('%-2s %-8s %-9s %8s %9s %6s %6s  %s' % ('', 'appel', 'fonction', 'entrees', 'pieces/i', 'max', 'imgs', 'numeros'))
for k, s in sorted(stats.items(), key=lambda kv: -kv[1]['p']):
    nums = ' '.join('%d' % n for n, _ in s['nums'].most_common(8))
    print('%-2s %06x   %-9s %8d %9.2f %6d %6d  %s%s' % (k[0], k[1], fonction(k[1]), s['e'], s['p'] / images, s['max'], s['images'], nums,
          ' (+%d)' % (len(s['nums']) - 8) if len(s['nums']) > 8 else ''))

