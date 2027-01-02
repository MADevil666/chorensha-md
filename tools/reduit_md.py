"""Motifs réduits des sprites simples de la Mega Drive (crs_spr_emet_spr, crs_spr_a.s).

La Mega Drive montre au plus 40 cellules de 8 px de sprites par ligne (320 px) : la limite atteinte en premier
aux stages chargés. Beaucoup de sprites simples (tirs) n'occupent pas leur motif 16x16 : contenu de 12x12
centré, à cheval sur les 4 tuiles. Pour chaque tel motif m (contenu tenant dans 8x8, 8x16 ou 16x8), un motif
réduit m' est ajouté dans les numéros libres après les motifs d'origine (jusqu'à 2047) : son contenu recalé dans
les premières tuiles (dans l'ordre d'un sprite Mega Drive : colonne par colonne), affiché en sprite de cette
taille, décalé de (dx, dy) selon les miroirs. Les paires et blocs (objets composés) gardent les motifs d'origine.

Sorties :
  xsp_pcg_r.bin   motifs d'origine + motifs réduits (conversion à la volée)
  spr_conv_r.bin  spr_conv.bin + couples (palette, motif réduit) convertis pour chaque couple relevé du motif
  spr_index_r.bin spr_index.bin complété
  spr_reduit.bin  2048 x 4 mots longs, index = motif * 4 + V * 2 + H (miroirs du sprite) : 0 = motif gardé ;
                  sinon motif réduit << 16 | taille VDP (bits 8-11) | dy << 4 | dx

Places limitées (2048 - motifs d'origine) : d'abord les motifs absents des objets composés (xsp_frm.bin : ceux des
sprites simples, les tirs), puis les autres.

  reduit_md.py xsp_pcg.bin spr_conv.bin spr_index.bin crs_spr_pal.h xsp_frm.bin dossier_sortie
"""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plan_boss_md import B7_ORDRE, pieces_de  # noqa: E402

TAILLES = ((8, 8, 0x0000), (8, 16, 0x0100), (16, 8, 0x0400))


def lit_conv(chemin):
    t = open(chemin, encoding="utf-8").read()
    bloc = t[t.index("crs_spr_conv[16][256]"):]
    return [[int(v, 0) for v in re.findall(r"0x[0-9A-Fa-f]+|\d+", m)] for m in re.findall(r"\{([^{}]*)\}", bloc)[:16]]


def pixel(pcg, m, u, v):
    b = pcg[m * 128 + (u >> 3) * 64 + (v >> 3) * 32 + (v & 7) * 4 + ((u & 7) >> 1)]
    return b & 15 if u & 1 else b >> 4


# lignes de pixels effacées dans des motifs (motif -> lignes) : le haut de « 68 » de « 68K » qui déborde dans la
# rangée de pièces du dessus du logo de l'écran titre (objet 0), « 68K » étant remplacé par le logo MD (menu.c)
EFFACES = {341: (15,), 342: (15,), 344: (15,), 345: (15,)}


# couples (motifs, palettes) absents des relevés, à convertir d'avance : sprites dessinés par le script de la fin du jeu
# (« the real world ») : débris qui flottent (L_00d8b4) et passants des rues (F_00c2d6). Convertis à la volée (4 par
# image au plus), une partie manquerait à chaque image.
FIN_DU_JEU = ((range(0xB4, 0x104), (10,)), (range(0x104, 0x114), (3, 7, 8)))


# bonus P : motifs de la palette 7 dont la couleur 1 brille (crs_talons.s, crs_t_spr_bonus) ; versions blanche et verte sous
# deux palettes qu'ils n'utilisent pas, de la même ligne Mega Drive
BONUS, BONUS_PAL, BONUS_VERSIONS = range(0x38, 0x40), 7, ((0, 0xEEE), (13, 0x060))


def efface(data, base, lignes):
    for v in lignes:
        for t in (0, 2):                            # tuiles gauche et droite de la moitié basse (v >= 8)
            o = base + (t + (v >> 3)) * 32 + (v & 7) * 4
            data[o:o + 4] = bytes(4)


def main():
    pcg, conv_bin, index_bin = (bytearray(open(f, "rb").read()) for f in sys.argv[1:4])
    conv = lit_conv(sys.argv[4])
    frm = open(sys.argv[5], "rb").read()
    objets = set(struct.unpack_from(">H", frm, i * 8 + 4)[0] & 0x7FF for i in range(len(frm) // 8))
    sortie = sys.argv[6]
    n = len(pcg) // 128
    index = [list(struct.unpack_from(">2048H", index_bin, p * 4096)) for p in range(16)]
    for m, lignes in EFFACES.items():
        efface(pcg, m * 128, lignes)
        for p in range(16):
            if index[p][m] != 0xFFFF:
                efface(conv_bin, index[p][m] * 128, lignes)
    nconv = len(conv_bin) // 128
    pcg_r, conv_r = bytearray(pcg), bytearray(conv_bin)
    reduit = [0] * (2048 * 4)
    libre = n
    compte = {}
    for m in sorted(range(n), key=lambda m: (m in objets, m)):
        pts = [(u, v) for v in range(16) for u in range(16) if pixel(pcg, m, u, v)]
        if not pts:
            continue
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
        for (W, H, taille) in TAILLES:
            if x1 - x0 < W and y1 - y0 < H:
                break
        else:
            continue
        if libre >= 2048:
            break
        sx, sy = min(x0, 16 - W), min(y0, 16 - H)
        # motif réduit : tuile t (ordre du sprite : colonne par colonne) rangée à la place t de l'ordre X68000
        # (HG, BG, HD, BD : t * 32), comme les motifs d'origine (même conversion de couleurs, même envoi)
        r = bytearray(128)
        for (u, v) in pts:
            uu, vv = u - sx, v - sy
            t = (uu >> 3) * (H >> 3) + (vv >> 3)
            o = t * 32 + (vv & 7) * 4 + ((uu & 7) >> 1)
            r[o] |= pixel(pcg, m, u, v) << (0 if uu & 1 else 4)
        mr = libre
        libre += 1
        pcg_r += r
        for h in (0, 1):
            for v in (0, 1):
                dx = 16 - W - sx if h else sx
                dy = 16 - H - sy if v else sy
                reduit[m * 4 + v * 2 + h] = (mr << 16) | taille | (dy << 4) | dx
        for p in range(16):
            if index[p][m] != 0xFFFF:
                index[p][mr] = nconv
                nconv += 1
                conv_r += bytes(conv[p][b] for b in r)
        compte[(W, H)] = compte.get((W, H), 0) + 1
    ajouts = 0
    for motifs, pals in FIN_DU_JEU:
        for m in motifs:
            # motif réduit s'il existe ; sinon le motif d'origine, sauf ceux des objets composés (leurs index servent
            # aussi dans spr_conv_miroir.bin, qui n'a pas ces ajouts)
            cible = reduit[m * 4] >> 16 or (m if m not in objets else None)
            if cible is None:
                continue
            for p in pals:
                if index[p][cible] == 0xFFFF:
                    index[p][cible] = nconv
                    nconv += 1
                    ajouts += 1
                    conv_r += bytes(conv[p][b] for b in pcg_r[cible * 128:cible * 128 + 128])
    t = open(sys.argv[4], encoding="utf-8").read()
    ligne0 = [int(v, 16) for v in re.search(r"crs_spr_ligne0\[16\] = \{([^}]*)\}", t)[1].split(",")]
    lignes = [int(v) for v in re.search(r"crs_spr_ligne_de\[16\] = \{([^}]*)\}", t)[1].split(",")]
    for m in BONUS:
        assert m not in objets and not reduit[m * 4]
        for p, couleur in BONUS_VERSIONS:
            assert index[p][m] == 0xFFFF and not lignes[p] and not lignes[BONUS_PAL]
            c = ligne0.index(couleur)
            q = [c if i == 1 else conv[BONUS_PAL][i] & 15 for i in range(16)]
            index[p][m] = nconv
            nconv += 1
            conv_r += bytes(q[b >> 4] << 4 | q[b & 15] for b in pcg_r[m * 128:m * 128 + 128])
    # nacelles du boss du stage 7 (2942 à 2949), aux couleurs de PAL3 rangées pour lui (plan_boss_md.py) : sous la palette 13
    ref = open(os.path.join(os.path.dirname(sys.argv[1]), "xsp_ref.bin"), "rb").read()
    frm0 = open(sys.argv[5], "rb").read()
    for m in sorted({p[2] for o in range(2942, 2950) for p in pieces_de([(o, 0, 0, 0)], ref, frm0, 9)}):
        assert index[13][m] == 0xFFFF
        index[13][m] = nconv
        nconv += 1
        conv_r += bytes(B7_ORDRE[b >> 4] << 4 | B7_ORDRE[b & 15] for b in pcg_r[m * 128:m * 128 + 128])
    print(f"reduit_md : {ajouts} couples ajoutés pour la fin du jeu")
    print(f"reduit_md : {libre - n} motifs réduits " + ", ".join(f"{w}x{h} : {c}" for (w, h), c in sorted(compte.items())))
    fichiers = {
        "xsp_pcg_r.bin": bytes(pcg_r),
        "spr_conv_r.bin": bytes(conv_r),
        "spr_index_r.bin": b"".join(struct.pack(">2048H", *index[p]) for p in range(16)),
        "spr_reduit.bin": struct.pack(">8192I", *reduit),
    }
    for nom, data in fichiers.items():
        chemin = f"{sortie}/{nom}"
        try:
            if open(chemin, "rb").read() == data:
                continue
        except OSError:
            pass
        open(chemin, "wb").write(data)


if __name__ == "__main__":
    main()
