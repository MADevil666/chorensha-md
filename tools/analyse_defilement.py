"""Relie les registres de défilement du plan graphique X68000 aux lignes des cartes map.bg0 / map.bg1.

Usage : python -I analyse_defilement.py <XSP_DAT> <gvram.bin> <defilement.tsv> <image>
  gvram.bin : copie de $C00000-$CFFFFF à l'image donnée (tools/mame/dump_gvram.lua)
Pour chaque page graphique (256 couleurs : page 0 = $C00000, page 1 = $C80000), cherche quelle
couche de carte y est dessinée et quelle ligne de carte se trouve en haut de l'écran.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from x68gfx import decode_cells8  # noqa: E402


def layer_indices(xsp_dir, layer):
    """Couche de carte en indices de palette 8 bits (0 = transparent), (H, 256)."""
    chp = open(os.path.join(xsp_dir, "map.chp"), "rb").read()
    cells = decode_cells8(open(os.path.join(xsp_dir, "bg_pcg.sp"), "rb").read()).astype(np.int32)
    attrs = np.frombuffer(chp[8:8 + 256 * 32], dtype=">u2").reshape(256, 4, 4)
    m = open(os.path.join(xsp_dir, "map." + layer), "rb").read()
    mw = int.from_bytes(m[8:12], "big")
    mh = int.from_bytes(m[12:16], "big")
    idx = np.frombuffer(m[16:16 + mw * mh], dtype=np.uint8).reshape(mh, mw)
    chips = np.zeros((256, 32, 32), dtype=np.uint8)
    for c in range(256):
        for r in range(4):
            for k in range(4):
                a = int(attrs[c, r, k])
                px = cells[a & 0xFF]
                if a & 0x4000:
                    px = px[:, ::-1]
                if a & 0x8000:
                    px = px[::-1, :]
                p = (a >> 8) & 15
                chips[c, r * 8:r * 8 + 8, k * 8:k * 8 + 8] = np.where(px == 0, 0, p * 16 + px)
    return chips[idx].transpose(0, 2, 1, 3).reshape(mh * 32, mw * 32)


def main(xsp_dir, gvram, tsv, frame):
    frame = int(frame)
    g = np.frombuffer(open(gvram, "rb").read(), dtype=">u2")
    pages = [(g[:512 * 512] & 0xFF).reshape(512, 512).astype(np.uint8),
             (g[512 * 512:] & 0xFF).reshape(512, 512).astype(np.uint8)]
    regs = None
    for l in open(tsv).read().split("\n")[1:]:
        p = l.split("\t")
        if p[0] == str(frame):
            regs = list(map(int, p))
    # page 0 : R12/R13, page 1 : R16/R17 (mode 256 couleurs)
    scroll = [(regs[1], regs[2]), (regs[5], regs[6])]
    layers = {n: layer_indices(xsp_dir, n) for n in ("bg0", "bg1")}
    H = layers["bg0"].shape[0]
    for pi, page in enumerate(pages):
        sx, sy = scroll[pi]
        top = sy & 511
        left = sx & 511
        print(f"page {pi} : registres X={sx} Y={sy} (ligne VRAM en haut = {top}), "
              f"pixels non nuls {np.count_nonzero(page)}")
        for name, lay in layers.items():
            # cherche le décalage d tel que page[(top + j) % 512, left:left+256] == lay[d + j] pour j < 256
            win = np.stack([page[(top + j) % 512, [(left + i) % 512 for i in range(256)]] for j in range(256)])
            if not win.any():
                continue
            best = None
            for d in range(0, H - 256):
                if lay[d, 0] != win[0, 0] and lay[d, 128] != win[0, 128]:
                    continue
                e = np.count_nonzero(lay[d:d + 256] != win)
                if best is None or e < best[0]:
                    best = (e, d)
                    if e == 0:
                        break
            if best:
                print(f"   {name} : meilleure ligne de carte en haut d'écran = {best[1]} "
                      f"(pixels différents {best[0]} sur {256 * 256}) ; ligne + registre Y = {best[1] + sy}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
