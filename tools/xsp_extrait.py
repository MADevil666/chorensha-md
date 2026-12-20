"""Extrait d'une copie de la RAM X68000 (relevée sous MAME pendant le jeu) les données de la bibliothèque
XSP telles que SZ2.X les a construites au chargement :
  - table REF (objets composés) : D_02f032 -> entrées de 8 octets { nombre de pièces, pointeur FRM }
  - pièces FRM : 8 octets { dx, dy, motif, attributs }
  - motifs PCG : D_02f03a -> motifs de 16x16 en 4 bits (128 octets, blocs 8x8 dans l'ordre HG, BG, HD, BD,
    qui est aussi l'ordre des tuiles d'un sprite 2x2 Mega Drive)

Usage : python -I xsp_extrait.py ram.bin dossier_sortie
Sorties : xsp_pcg.bin (motifs), xsp_ref.bin (u16 nombre, u16 0, u32 index de la première pièce),
          xsp_frm.bin (pièces), xsp_info.txt
"""
import os
import struct
import sys

BASE = 0x65AE0


def main():
    ram = open(sys.argv[1], "rb").read()
    sortie = sys.argv[2]
    os.makedirs(sortie, exist_ok=True)
    u32 = lambda a: struct.unpack_from(">I", ram, a)[0]
    u16 = lambda a: struct.unpack_from(">H", ram, a)[0]
    ref = u32(BASE + 0x2f032)
    pcg = u32(BASE + 0x2f03a)
    n_pcg = u16(BASE + 0x84224) + 1
    print(f"REF @ {ref:#x}, PCG @ {pcg:#x}, {n_pcg} motifs")
    # la table REF se termine là où commencent les pièces de la première entrée (elles suivent la table)
    entrees = []
    a = ref
    frm_min = None
    while True:
        if frm_min is not None and a >= frm_min:
            break
        n, p = u16(a), u32(a + 2)
        if p < 0x10000 or p >= len(ram) or n > 512:
            break
        entrees.append((n, p))
        frm_min = p if frm_min is None else min(frm_min, p)
        a += 8
    frm_debut = frm_min
    frm_fin = max(p + 8 * n for n, p in entrees)
    n_frm = (frm_fin - frm_debut) // 8
    print(f"{len(entrees)} objets composés, pièces {frm_debut:#x}..{frm_fin:#x} ({n_frm})")
    with open(os.path.join(sortie, "xsp_ref.bin"), "wb") as f:
        for n, p in entrees:
            assert (p - frm_debut) % 8 == 0
            f.write(struct.pack(">HHI", n, 0, (p - frm_debut) // 8))
    frm = ram[frm_debut:frm_fin]
    open(os.path.join(sortie, "xsp_frm.bin"), "wb").write(frm)
    motifs = ram[pcg:pcg + 128 * n_pcg]
    open(os.path.join(sortie, "xsp_pcg.bin"), "wb").write(motifs)
    # statistiques
    pts = [struct.unpack_from(">H", frm, k * 8 + 4)[0] for k in range(n_frm)]
    print(f"motif max dans les pièces : {max(pts):#x}")
    with open(os.path.join(sortie, "xsp_info.txt"), "w") as f:
        f.write(f"objets {len(entrees)}\npieces {n_frm}\nmotifs {n_pcg}\n")


if __name__ == "__main__":
    main()
