"""Copie retournée horizontalement des motifs convertis (spr_conv.bin, 128 octets par motif 16x16, blocs 8x8 HG, BG,
HD, BD, 4 octets par ligne, pixel de gauche dans le quartet haut), même rangement : pour les pièces des blocs dont le
miroir n'est pas celui du sprite (tools/paires_frm.py, crs_spr_charge_bloc).

Seuls les premiers motifs convertis sont copiés, jusqu'au dernier qui sert à une pièce retournée (ajoute_couples.py les range
en tête) ; au-delà, crs_spr_charge_bloc retourne à la volée.

  miroir_conv.py spr_conv.bin spr_conv_miroir.bin spr_index.bin xsp_ref_md.bin xsp_frm_md.bin
"""
import struct
import sys


def motifs_retournes(ref, frm):
    """motifs des pièces rangées retournées dans les blocs (codage : paires_frm.py)"""
    ret = set()
    for a in range(len(ref) // 8):
        n, _, o = struct.unpack_from(">HHI", ref, a * 8)
        e = [struct.unpack_from(">HH", frm, (o + i) * 8 + 4) for i in range(n)]
        k = 0
        while k < n:
            if not e[k][0] & 0x8000:
                k += 1
            elif not e[k][1] & 1:
                k += 2
            else:
                b = e[k:k + (4 if (e[k][1] >> 5) & 3 == 3 else 2)]
                if b[1][1] & 0x20:
                    ret.add(b[0][0] & 0x7FF)
                ret |= {m & 0x7FF for m, at in b[1:] if at & 1}
                k += len(b)
    return ret


def main():
    src, index, ref, frm = (open(sys.argv[i], "rb").read() for i in (1, 3, 4, 5))
    ret = motifs_retournes(ref, frm)
    n = 1 + max(v for p in range(16) for m, v in enumerate(struct.unpack_from(">2048H", index, p * 4096)) if v != 0xFFFF and m in ret)
    src = src[:n * 128]
    inv = bytes(((b & 15) << 4) | (b >> 4) for b in range(256))
    out = bytearray(len(src))
    for m in range(0, len(src), 128):
        for col in (0, 1):                          # colonne de 8 pixels de la sortie <- l'autre colonne de l'entrée
            for r in range(16):
                s = m + (1 - col) * 64 + r * 4
                d = m + col * 64 + r * 4
                out[d:d + 4] = bytes(inv[b] for b in src[s:s + 4][::-1])
    open(sys.argv[2], "wb").write(out)
    print(f"miroir_conv : {n} motifs retournés")


if __name__ == "__main__":
    main()
