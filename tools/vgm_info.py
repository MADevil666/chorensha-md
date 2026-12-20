"""Vérifie un VGM YM2151 et donne des statistiques par voie (notes jouées, voix utilisées).

Usage : python -I vgm_info.py <fichier.vgm> [...]
"""
import struct
import sys


def parse(path):
    d = open(path, "rb").read()
    assert d[:4] == b"Vgm ", "signature VGM absente"
    eof = struct.unpack_from("<I", d, 4)[0] + 4
    total = struct.unpack_from("<I", d, 0x18)[0]
    loop_rel = struct.unpack_from("<I", d, 0x1C)[0]
    loop_ofs = loop_rel + 0x1C if loop_rel else None
    pos = struct.unpack_from("<I", d, 0x34)[0] + 0x34
    t = 0
    keyons = [0] * 8
    tl_writes = [0] * 8
    loop_ok = loop_ofs is None
    loop_t = None
    while True:
        if pos == loop_ofs:
            loop_ok, loop_t = True, t
        c = d[pos]
        if c == 0x54:
            reg, val = d[pos + 1], d[pos + 2]
            if reg == 0x08 and val & 0x78:
                keyons[val & 7] += 1
            pos += 3
        elif c == 0x61:
            t += struct.unpack_from("<H", d, pos + 1)[0]; pos += 3
        elif c == 0x62:
            t += 735; pos += 1
        elif c == 0x63:
            t += 882; pos += 1
        elif 0x70 <= c <= 0x7F:
            t += c - 0x6F; pos += 1
        elif c == 0x66:
            pos += 1
            break
        else:
            raise ValueError(f"commande inattendue {c:#x} à {pos:#x}")
    gd3 = d[pos:pos + 4] == b"Gd3 "
    return {"samples": t, "header_total": total, "loop_offset_valide": loop_ok,
            "debut_boucle_s": None if loop_t is None else round(loop_t / 44100, 2),
            "eof_ok": eof == len(d), "gd3": gd3, "keyon_par_voie": keyons}


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(p, parse(p))
