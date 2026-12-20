"""Décodage des formats graphiques X68000 / XSP utilisés par Cho Ren Sha 68k.

Formats (tous en big-endian) :
  .pal  : 256 couleurs x 2 octets, format X68000 GGGGG RRRRR BBBBB I
          (16 palettes de 16 couleurs ; la couleur 0 de chaque palette est transparente pour les sprites)
  .sp / .xsp / .pcg : motifs PCG 16x16 en 4 bits/pixel, 128 octets par motif,
          composés de 4 blocs 8x8 dans l'ordre haut-gauche, bas-gauche, haut-droite, bas-droite.
  .ref  : 8 octets par image d'animation : num (u16), offset en octets dans .frm (u32), réservé (u16)
  .frm  : 8 octets par morceau : vx (s16), vy (s16), pt (u16), rv (u16)
          vx/vy sont relatifs au morceau précédent (cumulés), le premier est relatif à l'origine de l'objet.
          rv : bit 15 = miroir vertical, bit 14 = miroir horizontal, bits 8-11 = palette.
  map.chp : en-tête 8 octets, puis 256 blocs de 4x4 cellules 8x8 (u16 par cellule, attribut BG X68000 :
          bit 15 miroir V, bit 14 miroir H, bits 8-11 palette, bits 0-7 motif 8x8).
  map.bg0/bg1 : en-tête 16 octets (dont largeur=8 et hauteur=1024 en blocs), puis 1 octet (n° de bloc) par case.
"""
import struct

import numpy as np


def x68_color(v):
    g = (v >> 11) & 31
    r = (v >> 6) & 31
    b = (v >> 1) & 31
    i = v & 1
    def c(x):
        x = (x << 1) | i
        return (x << 2) | (x >> 4)
    return (c(r), c(g), c(b))


def load_pal(path):
    d = open(path, "rb").read()
    return [x68_color(struct.unpack_from(">H", d, i * 2)[0]) for i in range(len(d) // 2)]


def decode_cells8(data):
    """Motifs 8x8 4bpp (32 octets chacun) -> tableau numpy (N, 8, 8) d'index 0..15."""
    n = len(data) // 32
    b = np.frombuffer(data[:n * 32], dtype=np.uint8).reshape(n, 8, 4)
    out = np.empty((n, 8, 8), dtype=np.uint8)
    out[:, :, 0::2] = b >> 4
    out[:, :, 1::2] = b & 15
    return out


def decode_pcg16(data):
    """Motifs 16x16 (128 octets) -> tableau numpy (N, 16, 16).
    Chaque motif = 4 cellules 8x8 dans l'ordre haut-gauche, bas-gauche, haut-droite, bas-droite."""
    n = len(data) // 128
    c = decode_cells8(data[:n * 128]).reshape(n, 2, 2, 8, 8)  # [motif, colonne, ligne, y, x]
    return c.transpose(0, 2, 3, 1, 4).reshape(n, 16, 16)


def load_ref(path):
    d = open(path, "rb").read()
    return [struct.unpack_from(">HIH", d, i)[:2] for i in range(0, len(d) - 7, 8)]


def load_frm(path):
    d = open(path, "rb").read()
    return [struct.unpack_from(">hhHH", d, i) for i in range(0, len(d) - 7, 8)]


def object_frames(ref, frm):
    """Pour chaque image : liste de (x, y, pt, rv) en coordonnées absolues (origine de l'objet = 0,0)."""
    out = []
    for num, off in ref:
        i = off // 8
        x = y = 0
        parts = []
        for k in range(num):
            if i + k >= len(frm):
                break
            vx, vy, pt, rv = frm[i + k]
            x += vx
            y += vy
            parts.append((x, y, pt, rv))
        out.append(parts)
    return out
