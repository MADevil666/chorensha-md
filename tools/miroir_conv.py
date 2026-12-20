"""Copie retournée horizontalement des motifs convertis (spr_conv.bin, 128 octets par motif 16x16, blocs 8x8 HG, BG,
HD, BD, 4 octets par ligne, pixel de gauche dans le quartet haut), même rangement : pour les pièces des blocs dont le
miroir n'est pas celui du sprite (tools/paires_frm.py, crs_spr_charge_bloc).

  miroir_conv.py spr_conv.bin spr_conv_miroir.bin
"""
import sys

src = open(sys.argv[1], "rb").read()
inv = bytes(((b & 15) << 4) | (b >> 4) for b in range(256))
out = bytearray(len(src))
for m in range(0, len(src), 128):
    for col in (0, 1):                          # colonne de 8 pixels de la sortie <- l'autre colonne de l'entrée
        for r in range(16):
            s = m + (1 - col) * 64 + r * 4
            d = m + col * 64 + r * 4
            out[d:d + 4] = bytes(inv[b] for b in src[s:s + 4][::-1])
open(sys.argv[2], "wb").write(out)
