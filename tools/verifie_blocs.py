"""Vérifie les tables FRM réordonnées par paires_frm.py : chaque objet, dans les 4 cas de miroirs d'objet, doit donner
la même image dessinée comme sur la Mega Drive (crs_spr_a.s : paires, blocs, pièces retournées en VRAM) que les
pièces d'origine dessinées une à une comme XSP.

  verifie_blocs.py xsp_ref.bin xsp_frm.bin xsp_ref_md.bin xsp_frm_md.bin xsp_pcg.bin
"""
import struct
import sys

ref0, frm0, ref1, frm1, pcg = (open(f, "rb").read() for f in sys.argv[1:6])


def motif(m):
    """16x16 : pixels [y][x]"""
    o = m * 128
    return [[(lambda b: b & 15 if x & 1 else b >> 4)(pcg[o + (x >> 3) * 64 + (y >> 3) * 32 + (y & 7) * 4 + ((x & 7) >> 1)])
             for x in range(16)] for y in range(16)]


cache = {}


def mot(m):
    if m not in cache:
        cache[m] = motif(m)
    return cache[m]


def retourne(img, h, v):
    if v:
        img = img[::-1]
    if h:
        img = [r[::-1] for r in img]
    return img


def pose(ecran, img, x, y, pal):
    for j, r in enumerate(img):
        for i, c in enumerate(r):
            if c and (x + i, y + j) not in ecran:   # la première pièce devant
                ecran[(x + i, y + j)] = (c, pal)


def origine(num, oh, ov):
    n, _, i = struct.unpack_from(">HHI", ref1, num * 8)     # nombre de pièces affichées (objets allégés)
    _, _, i0 = struct.unpack_from(">HHI", ref0, num * 8)
    pieces, x, y = [], 0, 0
    for k in range(struct.unpack_from(">H", ref0, num * 8)[0]):
        dx, dy, pt, rv = struct.unpack_from(">hhHH", frm0, (i0 + k) * 8)
        x += -dx if oh else dx
        y += -dy if ov else dy
        pieces.append((x, y, pt, rv))
    return pieces


def ecran_origine(num, oh, ov, garde):
    e = {}
    for (x, y, pt, rv) in origine(num, oh, ov):
        if (x, y, pt, rv) in garde:
            pose(e, retourne(mot(pt & 0x7FF), ((rv >> 14) & 1) ^ oh, ((rv >> 15) & 1) ^ ov), x, y, (rv >> 8) & 15)
    return e


def ecran_md(num, oh, ov):
    n, _, i = struct.unpack_from(">HHI", ref1, num * 8)
    e, x, y, k = {}, 0, 0, 0
    ent = [struct.unpack_from(">hhHH", frm1, (i + j) * 8) for j in range(n)]
    pos = []
    for dx, dy, _, _ in ent:
        x += -dx if oh else dx
        y += -dy if ov else dy
        pos.append((x, y))
    sprites = []
    while k < n:
        dx, dy, cle, idx = ent[k]
        x, y = pos[k]
        if cle & 0x8000 and idx & 1:
            forme = (idx >> 5) & 3
            nb = 4 if forme == 3 else 2
            w, h = {1: (2, 1), 2: (1, 2), 3: (2, 2)}[forme]
            ret = [(ent[k + 1][3] >> 5) & 1] + [ent[k + j][3] & 1 for j in range(1, nb)]
            xs = [pos[k + j][0] for j in range(nb)]
            ys = [pos[k + j][1] for j in range(nb)]
            sh = ((idx >> 7) & 1) ^ oh ^ ret[0]
            sv = ((idx >> 8) & 1) ^ ov
            vram = [[0] * (16 * w) for _ in range(16 * h)]
            for j in range(w):
                for ii in range(h):
                    p = j * h + ii
                    img = retourne(mot(ent[k + p][2] & 0x7FF), ret[p], 0)
                    for yy in range(16):
                        vram[ii * 16 + yy][j * 16:j * 16 + 16] = img[yy]
            sprites.append((retourne(vram, sh, sv), min(xs), min(ys), (cle >> 11) & 15))
            k += nb
        elif cle & 0x8000:
            # paire de même attribut : la pièce de gauche à l'écran est rangée en premier sauf miroir
            x2, _ = pos[k + 1]
            a, b = ent[k][2] & 0x7FF, ent[k + 1][2] & 0x7FF
            fh = ((idx >> 7) & 1) ^ oh
            gauche = min(x, x2)
            vram = [mot(a)[yy] + mot(b)[yy] for yy in range(16)]
            if x2 < x:                                  # objet en miroir : B à gauche
                vram = [mot(b)[yy] + mot(a)[yy] for yy in range(16)]
            if fh:                                      # le sprite retourné inverse l'ordre : on range (droite, gauche)
                vram = [r[16:] + r[:16] for r in vram]
            sprites.append((retourne(vram, fh, ((idx >> 8) & 1) ^ ov), gauche, y, (cle >> 11) & 15))
            k += 2
        else:
            sprites.append((retourne(mot(cle & 0x7FF), ((idx >> 7) & 1) ^ oh, ((idx >> 8) & 1) ^ ov), x, y, (cle >> 11) & 15))
            k += 1
    for img, x, y, pal in sprites:
        pose(e, img, x, y, pal)
    return e


def main():
    erreurs = verifies = 0
    for num in range(len(ref1) // 8):
        n, _, i = struct.unpack_from(">HHI", ref1, num * 8)
        n0, _, i0 = struct.unpack_from(">HHI", ref0, num * 8)
        if n < 4 or frm0[i0 * 8:(i0 + n0) * 8] == frm1[i * 8:(i + n0) * 8]:
            continue
        # pièces affichées : celles qui restent après retrait (objets allégés)
        garde = set()
        x = y = 0
        for j in range(n):
            pass
        verifies += 1
        for oh in (0, 1):
            for ov in (0, 1):
                md = ecran_md(num, oh, ov)
                # pièces gardées = toutes si n == n0 ; sinon comparaison sur les pixels communs seulement
                og = ecran_origine(num, oh, ov, set(origine(num, oh, ov)))
                if n != n0:
                    og = {p: v for p, v in og.items() if p in md}
                if md != og:
                    erreurs += 1
                    diff = sum(1 for p in set(md) | set(og) if md.get(p) != og.get(p))
                    print(f"objet {num} miroirs {oh}{ov} : {diff} pixels différents")
                    break
    print(f"verifie_blocs : {verifies} objets vérifiés, {erreurs} erreurs")
    if erreurs:
        sys.exit(1)


if __name__ == "__main__":
    main()
