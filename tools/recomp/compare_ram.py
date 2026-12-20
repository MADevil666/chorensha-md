"""Compare la mémoire du jeu d'origine (copie données + bss sous MAME X68000) et crs_ram (Mega Drive) à la
même image de logique, variable par variable, en suivant le placement calculé par relogeur.py.
Les mots longs qui sont des pointeurs des deux côtés sont ramenés à l'adresse d'origine.

Usage : python -I compare_ram.py config.json copie_x68.bin copie_md.bin symbol.txt
"""
import struct
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from relogeur import Projet  # noqa: E402

BASE = 0x65AE0


def main():
    pr = Projet(sys.argv[1])
    pr.analyse()
    pr.placement()
    x = pr.x
    a = open(sys.argv[2], "rb").read()
    b = open(sys.argv[3], "rb").read()
    syms = {}
    for l in open(sys.argv[4]):
        p = l.split()
        if len(p) >= 3:
            syms[p[2]] = int(p[0], 16) & 0xFFFFFF
    A_TEXTE, A_DONNEES, A_RAM = syms["crs_texte"], syms["crs_donnees"], syms["crs_ram"]
    # réserve d'objets : l'objet j de la Mega Drive correspond à l'objet j + décalage de l'original
    pool_n = pr.cfg.get("objets")
    premier = 0x4d3c6 - 0x28
    decal = (384 - pool_n) if pool_n else 0
    if pool_n:
        a = bytearray(a)
        for j in range(pool_n - 1):
            s = premier + (j + decal) * 0x80 - x.text_size
            dst = premier + j * 0x80 - x.text_size
            a[dst:dst + 0x80] = a[s:s + 0x80]
        a = bytes(a)

    def objet(v):
        if pool_n and premier <= v < premier + (pool_n - 1) * 0x80:
            return v + decal * 0x80
        return v

    def md_vers_origine(v):
        """adresse Mega Drive -> adresse d'origine (ou None)"""
        v &= 0xFFFFFF
        if A_TEXTE <= v < A_TEXTE + x.text_size:
            return v - A_TEXTE
        if A_DONNEES <= v < A_DONNEES + x.data_size:
            return v - A_DONNEES + x.text_size
        if A_RAM <= v < A_RAM + pr.ram_taille:
            o = v - A_RAM
            for d, f, ob in pr.groupes:
                if ob <= o < ob + f - d:
                    return objet(d + o - ob)
            for d, f, ob in pr.blocs_ram_off:
                if ob <= o < ob + f - d:
                    return d + o - ob
        return None

    diffs = []
    for d, f, o in pr.groupes:
        za = a[d - x.text_size:f - x.text_size]
        zb = b[o:o + f - d]
        k = 0
        while k < len(za):
            if za[k] == zb[k]:
                k += 1
                continue
            # pointeur ? on essaie les mots longs alignés sur 2 qui couvrent l'octet
            ok = False
            for s in (k - (k & 1), k - (k & 1) - 2):
                if 0 <= s and s + 4 <= len(za):
                    va = struct.unpack_from(">I", za, s)[0]
                    vb = struct.unpack_from(">I", zb, s)[0]
                    if BASE <= va < BASE + x.end and md_vers_origine(vb) == va - BASE:
                        ok = True
                        k = s + 4
                        break
            if not ok:
                diffs.append((d + k, za[k], zb[k]))
                k += 1
    # regroupe les octets différents par plages
    plages = []
    for adr, va, vb in diffs:
        if plages and adr - plages[-1][1] <= 2:
            plages[-1][1] = adr
            plages[-1][2].append((va, vb))
        else:
            plages.append([adr, adr, [(va, vb)]])
    print(f"{len(diffs)} octets différents en {len(plages)} plages")
    for d, f, v in plages[:60]:
        print(f"  D_{d:06x}..{f:06x} ({f - d + 1} o) x68={bytes(p[0] for p in v[:12]).hex()} md={bytes(p[1] for p in v[:12]).hex()}")


if __name__ == "__main__":
    main()
