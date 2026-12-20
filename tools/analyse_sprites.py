"""Statistiques d'affichage à partir des demandes relevées sur la ROM Mega Drive (tools/mame/tampons_md.lua) :
nombre de pièces 16x16 par image et par ligne, palettes X68000 utilisées, motifs utilisés.

Usage : python -I analyse_sprites.py tampons.txt dossier_xsp
"""
import collections
import struct
import sys


def charge_xsp(d):
    ref = open(f"{d}/xsp_ref.bin", "rb").read()
    frm = open(f"{d}/xsp_frm.bin", "rb").read()
    refs = [struct.unpack_from(">HHI", ref, k) for k in range(0, len(ref), 8)]
    return refs, frm


def pieces(o, refs, frm):
    """F_02ca5e : pièces d'un objet composé (x, y en pixels XSP)"""
    x, y, num, info = o
    n, _, i = refs[num]
    out = []
    for k in range(n):
        dx, dy, pt, rv = struct.unpack_from(">hhHH", frm, (i + k) * 8)
        x += -dx if info & 0x4000 else dx
        y += -dy if info & 0x8000 else dy
        if 0 <= x < 0x110 and 0 <= y < 0x110:
            out.append((x, y, pt, rv ^ info))
    return out


def main():
    refs, frm = charge_xsp(sys.argv[2])
    images = []
    cur = None
    for l in open(sys.argv[1]):
        p = l.split()
        if p[0] == "I":
            cur = []
            images.append(cur)
        elif p[0] == "O":
            cur.extend(pieces(tuple(int(v) for v in p[1:]), refs, frm))
        elif p[0] == "S":
            x, y, pt, at = (int(v) for v in p[1:])
            cur.append((x & 0x3FF, y & 0x3FF, pt, at))
    pal = collections.Counter()
    motifs = collections.Counter()
    couples = set()
    nmax, nlig, total = 0, 0, 0
    hist = collections.Counter()
    for im in images:
        vis = [s for s in im if 0 < s[0] < 16 + 256 + 16 and 0 < s[1] < 16 + 256 + 16]
        nmax = max(nmax, len(vis))
        total += len(vis)
        hist[min(len(vis) // 20 * 20, 200)] += 1
        lignes = collections.Counter()
        for x, y, pt, at in vis:
            pal[(at >> 8) & 15] += 1
            motifs[pt] += 1
            couples.add((pt, (at >> 8) & 15))
            for ly in range(max(y - 16, 0), y):
                lignes[ly] += 1
        if lignes:
            nlig = max(nlig, max(lignes.values()))
    print(f"{len(images)} images ; pièces visibles : max {nmax}, moyenne {total / max(1, len(images)):.1f}")
    print("répartition (par tranches de 20 pièces) :", dict(sorted(hist.items())))
    print(f"max de pièces sur une même ligne : {nlig}")
    print("palettes X68000 :", dict(sorted(pal.items())))
    print(f"motifs distincts : {len(motifs)} ; couples (motif, palette) : {len(couples)}")


if __name__ == "__main__":
    main()
