"""Reconstitue une image du jeu à partir du relevé releve_appelants.lua, pour identifier visuellement les appelants.
   rendu_appelants.py releve.txt image dossier_sortie [appel1,appel2,...]
Produit image_<n>.png (tout) et image_<n>_<appel>.png (cet appelant en couleur, le reste en gris foncé), x2."""
import sys, os, struct
import numpy as np
from PIL import Image

R = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.insert(0, os.path.join(R, 'tools'))
from x68gfx import decode_pcg16, load_pal  # noqa: E402
from analyse_sprites import charge_xsp, pieces  # noqa: E402

D = os.path.join(R, 'megadrive/proto/res/crs')
pcg = decode_pcg16(open(os.path.join(D, 'xsp_pcg.bin'), 'rb').read())
refs, frm = charge_xsp(D)
pal = load_pal(os.path.join(R, 'extraction/palettes_jeu/niveau1_sprites.pal'))


def entrees(fichier, n):
    cur, garde = [], False
    for ligne in open(fichier):
        t = ligne.split()
        if t[0] == 'I':
            if garde:
                return cur
            garde = int(t[1]) == n
            continue
        if garde:
            cur.append((t[0], int(t[1], 16), int(t[2]), int(t[3]), int(t[4]), int(t[5])))
    return cur


def dessine(ent, filtre=None):
    img = np.zeros((256, 256, 3), np.uint8)
    img[:] = (16, 16, 40)
    for typ, app, x, y, num, at in ent:
        ps = pieces((x, y, num, at), refs, frm) if typ == 'O' else [(x & 0x3FF, y & 0x3FF, num, at)]
        for px, py, pt, rv in ps:
            m = pcg[pt & 0x7FF]
            if rv & 0x4000:
                m = m[:, ::-1]
            if rv & 0x8000:
                m = m[::-1, :]
            p = (rv >> 8) & 15
            sx, sy = px - 16, py - 16
            for yy in range(16):
                for xx in range(16):
                    c = m[yy, xx]
                    X, Y = sx + xx, sy + yy
                    if c and 0 <= X < 256 and 0 <= Y < 256:
                        col = pal[p * 16 + c]
                        if filtre is not None and app not in filtre:
                            col = tuple(v // 5 for v in col)
                        img[Y, X] = col
    im = Image.fromarray(img).resize((512, 512), Image.NEAREST)
    return im


fichier, n, sortie = sys.argv[1], int(sys.argv[2]), sys.argv[3]
os.makedirs(sortie, exist_ok=True)
ent = entrees(fichier, n)
dessine(ent).save(os.path.join(sortie, 'image_%d.png' % n))
apps = sorted({e[1] for e in ent}) if len(sys.argv) < 5 else [int(a, 16) for a in sys.argv[4].split(',')]
for a in apps:
    dessine(ent, {a}).save(os.path.join(sortie, 'image_%d_%06x.png' % (n, a)))
print(len(ent), 'entrées,', len(apps), 'appelants')
