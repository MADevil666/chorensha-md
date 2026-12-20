"""Compare le décor affiché par le prototype Mega Drive (VRAM relevée par tools/mame/vram_md.lua)
avec le modèle de référence tools/decor_sim.py (lui-même identique à la VRAM du jeu original).

Usage : python -I verif_decor_md.py <dossier_res> <préfixe_vram> <position> [<position> ...]
Pour chaque relevé : rend les 224 lignes visibles des plans A et B à partir de la VRAM Mega Drive
(table de tuiles + tuiles, valeur = palette << 4 | couleur) et les compare pixel à pixel au modèle.
"""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from decor_sim import Couche, niveau_init  # noqa: E402

VOFS = 16
EVENEMENTS_DEMO = [(2016, 2, 16)]       # boucle(2, 16) au pas 2016 (seul événement pendant la démo)


def modele(cible_ecrans):
    """Fait tourner le modèle couche par couche jusqu'aux positions relevées sur la Mega Drive."""
    res = []
    for i, cible in enumerate(cible_ecrans):
        couches = [Couche(-1024), Couche(-256)]
        niveau_init(couches, 1)
        c = couches[i]
        pas = 0
        while c.ecran != cible:
            for p, a, b in EVENEMENTS_DEMO:
                if p == pas:
                    c.boucle(a, b)
            c.image()
            pas += 1
            if pas > 100000:
                raise SystemExit(f"couche {i} : position {cible} jamais atteinte")
        res.append((list(c.vram), pas))
    return res


def ecran_modele(sheet, carte, vram, ecran):
    out = np.zeros((224, 256), dtype=np.uint8)
    for j in range(224):
        y = (ecran + VOFS + j) & 511
        rang = vram[y >> 5] % 1024
        for cx in range(8):
            chip = carte[rang * 8 + cx]
            out[j, cx * 32:cx * 32 + 32] = sheet[(chip >> 3) * 32 + (y & 31), (chip & 7) * 32:(chip & 7) * 32 + 32]
    return out


def tuiles(vram):
    b = np.frombuffer(vram, dtype=np.uint8)
    hi, lo = b >> 4, b & 15
    return np.stack([hi, lo], axis=1).reshape(2048, 8, 8)


def ecran_md(vram, plan, vscroll):
    nt = np.frombuffer(vram[plan:plan + 32 * 64 * 2], dtype=">u2").reshape(64, 32)
    t = tuiles(vram)
    out = np.zeros((224, 256), dtype=np.uint8)
    for j in range(224):
        y = (vscroll + j) & 511
        for tx in range(32):
            e = int(nt[y >> 3, tx])
            px = t[e & 0x7FF]
            r = y & 7
            if e & 0x1000:
                r = 7 - r
            row = px[r]
            if e & 0x0800:
                row = row[::-1]
            out[j, tx * 8:tx * 8 + 8] = ((e >> 13) & 3) << 4 | row
    return out


def main(res, pref, *positions):
    sheet = np.array(Image.open(os.path.join(res, "bg_chips.png")))
    cartes = [open(os.path.join(res, f"map_{n}.bin"), "rb").read() for n in ("bg0", "bg1")]
    total = 0
    for p in positions:
        vram = open(f"{pref}_{p}.bin", "rb").read()
        etat = [list(map(int, l.split("\t"))) for l in open(f"{pref}_{p}.txt").read().split("\n") if l]
        ecrans = [etat[0][0], etat[1][0]]
        mod = modele(ecrans)
        for i in range(2):
            attendu = ecran_modele(sheet, cartes[i], mod[i][0], ecrans[i])
            vs = (ecrans[i] + VOFS) & 511
            # plan A / B : on essaie toutes les adresses de table possibles (multiples de 0x2000)
            meilleur = min(((int(np.count_nonzero(ecran_md(vram, a, vs) != attendu)), a)
                            for a in range(0, 0x10000, 0x2000)))
            total += meilleur[0]
            print(f"position {p} (image MD {etat[0][2]}), couche {i} : écran {ecrans[i]}, "
                  f"pas du modèle {mod[i][1]}, table en VRAM 0x{meilleur[1]:04X}, pixels différents : {meilleur[0]}")
            Image.fromarray(((ecran_md(vram, meilleur[1], vs).astype(np.int32) * 37) % 256).astype(np.uint8)) \
                .save(f"{pref}_{p}_couche{i}.png")
    print("TOTAL pixels différents :", total)


if __name__ == "__main__":
    main(*sys.argv[1:])
