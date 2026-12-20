"""Planche des objets XSP demandés par un appelant (relevé releve_appelants.lua).
   planche_objets.py releve.txt appel sortie.png [max]"""
import sys, os, collections
import numpy as np
from PIL import Image, ImageDraw

R = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.insert(0, os.path.join(R, 'tools'))
from x68gfx import decode_pcg16, load_pal  # noqa: E402
from analyse_sprites import charge_xsp, pieces  # noqa: E402

D = os.path.join(R, 'megadrive/proto/res/crs')
pcg = decode_pcg16(open(os.path.join(D, 'xsp_pcg.bin'), 'rb').read())
refs, frm = charge_xsp(D)
pal = load_pal(os.path.join(R, 'extraction/palettes_jeu/niveau1_sprites.pal'))

fichier, appel, sortie = sys.argv[1], sys.argv[2], sys.argv[3]
mx = int(sys.argv[4]) if len(sys.argv) > 4 else 48
vus = collections.OrderedDict()
for l in open(fichier):
    t = l.split()
    if len(t) > 1 and t[1] == appel and int(t[4]) not in vus:
        vus[int(t[4])] = (t[0], int(t[5]))
nums = list(vus)
if len(nums) > mx:
    nums = [nums[i * len(nums) // mx] for i in range(mx)]
C, T = 8, 96
img = Image.new('RGB', (C * T, ((len(nums) + C - 1) // C) * T), (16, 16, 40))
dr = ImageDraw.Draw(img)
for k, n in enumerate(nums):
    typ, at = vus[n]
    ox, oy = (k % C) * T, (k // C) * T
    ps = pieces((48 + 16, 48 + 16, n, at), refs, frm) if typ == 'O' else [(48 + 16, 48 + 16, n, at)]
    a = np.array(img)
    for px, py, pt, rv in ps:
        m = pcg[pt & 0x7FF]
        if rv & 0x4000: m = m[:, ::-1]
        if rv & 0x8000: m = m[::-1, :]
        p = (rv >> 8) & 15
        for yy in range(16):
            for xx in range(16):
                c = m[yy, xx]
                X, Y = px - 16 - 8 + xx, py - 16 - 8 + yy
                if c and 0 <= X < T and 0 <= Y < T:
                    a[oy + Y, ox + X] = pal[p * 16 + c]
    img = Image.fromarray(a)
    dr = ImageDraw.Draw(img)
    dr.text((ox + 2, oy + 2), str(n), fill=(255, 255, 0))
img.save(sortie)
print(len(vus), 'numéros distincts')
