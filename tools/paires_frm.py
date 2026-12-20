"""Regroupe par paires horizontales les pièces des gros objets composés XSP, pour la Mega Drive.

Un sprite Mega Drive de 32x16 (4x2 tuiles) lit ses tuiles colonne par colonne : c'est exactement deux
motifs X68000 16x16 rangés l'un après l'autre en VRAM. Deux pièces voisines (même ligne, x et x + 16,
mêmes attributs) peuvent donc s'afficher avec un seul sprite : deux fois moins de sprites, et deux fois
moins par ligne (la Mega Drive en affiche au plus 20 par ligne).

Seuls les objets dont toutes les pièces sont sur une même grille de 16 px, sans chevauchement, sont
réordonnés (l'ordre des pièces n'y change donc pas l'image). Format inchangé (8 octets par pièce, positions
cumulées) : une paire = pièce de gauche avec le bit 15 du motif à 1, puis sa voisine (dx = 16, dy = 0).
Une boucle qui ignore le bit 15 affiche donc toujours la même image (crs_spr_a.s).

Ensuite, pour toutes les pièces, les deux derniers mots sont précalculés pour l'affichage (crs_spr_a.s) :
  motif : bits 0-10 = motif, bits 11-14 = palette (clé du cache des motifs), bit 15 = paire ;
  attributs : (attributs >> 7) & $1FE = index de crs_spr_attr (miroirs et palette ; miroir H = bit 7).
L'objet y applique les siens par un simple OU exclusif.

Objets allégés (demande de l'utilisateur, trop gros pour la Mega Drive) : les pièces retirées (RETIRES) passent
en fin de liste et le nombre de pièces de l'objet est diminué dans la copie de la table REF (sortie_ref.bin).
Le code d'origine ne lit pas ces tables : seul l'affichage change, pas la logique (collisions comprises).

Usage : python -I paires_frm.py xsp_ref.bin xsp_frm.bin sortie_frm.bin sortie_ref.bin
"""
import collections
import struct
import sys

MIN_PIECES = 4
BLOCS = True                    # blocs de 2x2 pièces : un sprite 32x32 (crs_spr_a.s, quad)

# objet -> pièce retirée ? (x, y relatifs au point de l'objet, pixels)
RETIRES = {
    # logo de l'écran titre (title.xsp) : « 68K » (les deux dernières rangées de pièces, y >= 112) remplacé par le
    # logo MD (demande de l'utilisateur, menu.c / tools/logo_md.py) ; reste « 超連射 »
    0: lambda x, y: y >= 112,
    # boss du stage 7 (1-7, et première forme du 2-7) : les deux piliers et leurs jambes, sous les plaques
    # latérales. Restent le centre (2940), les nacelles rouges à missiles (2941, 2942, 2949), les plaques et le
    # haut des piliers. 164 pièces -> 70.
    2939: lambda x, y: y > -40,
}


def sans_recouvrement(pieces):
    """aucune paire de pièces 16x16 ne se recouvre"""
    cles = collections.defaultdict(list)
    for p in pieces:
        cles[(p[0] // 16, p[1] // 16)].append(p)
    for (cx, cy), l in cles.items():
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for a in l:
                    for b in cles.get((cx + i, cy + j), ()):
                        if a is not b and abs(a[0] - b[0]) < 16 and abs(a[1] - b[1]) < 16:
                            return False
    return True


# Blocs (crs_spr_a.s, « bloc ») : un seul sprite pour 2 ou 4 pièces voisines de même palette et même miroir
# vertical ; le miroir horizontal peut différer : la pièce dont le miroir n'est pas celui du sprite est rangée
# retournée en VRAM (crs_spr_conv_miroir). Formes : 1 = 2x1 (32x16), 2 = 1x2 (16x32), 3 = 2x2 (32x32).
# Codage (attributs, bits 7, 12, 13 -> bits 0, 5, 6 de l'index d'attributs) : première pièce = clé bit 15,
# index bit 0, forme en bits 5-6 ; deuxième : bit 5 = première pièce retournée ; chaque pièce sauf la première :
# bit 0 = retournée. Ordre des pièces = ordre de la VRAM (colonne par colonne, de haut en bas) : la colonne rangée
# à gauche est la colonne F de l'objet (F : miroir horizontal du sprite), la rangée du haut la rangée fv.
FORMES = {"h": 1, "v": 2, "q": 3}
ORDRES = [lambda c: (c[1], c[0]), lambda c: (-c[1], c[0]), lambda c: (c[1], -c[0]), lambda c: (-c[1], -c[0]),
          lambda c: (c[0], c[1]), lambda c: (-c[0], c[1]), lambda c: (c[0], -c[1]), lambda c: (-c[0], -c[1])]


def compatibles(ps):
    """même palette et même miroir vertical (le miroir horizontal peut différer)"""
    return len({(p[3] >> 8) & ~0x40 for p in ps}) == 1


def pavage(cases, ordre):
    """groupes (forme, pièces en ordre de l'objet) ; blocs 2x2 d'abord, puis paires de même attribut, paires
    verticales, paires horizontales mixtes, pièces seules"""
    libre, groupes = dict(cases), []
    if BLOCS:
        for (cx, cy) in sorted(cases, key=ordre):
            if (cx, cy) not in libre:
                continue
            for ox, oy in ((0, 0), (-1, 0), (0, -1), (-1, -1)):
                cs = [(cx + ox + j, cy + oy + i) for i in (0, 1) for j in (0, 1)]
                if all(c in libre for c in cs) and compatibles([libre[c] for c in cs]):
                    groupes.append(("q",) + tuple(libre.pop(c) for c in cs))     # HG, HD, BG, BD
                    break
    for (cx, cy) in sorted(cases, key=ordre):
        if (cx, cy) not in libre:
            continue
        a = libre[(cx, cy)]
        g = None
        for (ox, oy), forme in (((1, 0), "paire"), ((-1, 0), "paire"), ((0, 1), "v"), ((0, -1), "v"), ((1, 0), "h"), ((-1, 0), "h")):
            b = libre.get((cx + ox, cy + oy))
            if b is None or (forme != "paire" and not BLOCS):
                continue
            if forme == "paire" and (a[3] >> 8) != (b[3] >> 8):
                continue
            if forme != "paire" and not compatibles([a, b]):
                continue
            g = (forme, a, b) if (ox, oy) in ((1, 0), (0, 1)) else (forme, b, a)
            del libre[(cx, cy)], libre[(cx + ox, cy + oy)]
            break
        if g is None:
            g = ("seule", libre.pop((cx, cy)))
        groupes.append(g)
    return groupes


def bloc(forme, ps):
    """entrées FRM d'un bloc (ps en ordre de l'objet : gauche-droite, haut-bas)"""
    fl = [(p[3] >> 14) & 1 for p in ps]
    F = 1 if sum(fl) * 2 > len(fl) else 0             # miroir du sprite : le moins de pièces retournées
    fv = (ps[0][3] >> 15) & 1
    if forme == "q":
        cel = lambda j, i: ps[i * 2 + j]
        vram = [cel(F, fv), cel(F, 1 - fv), cel(1 - F, fv), cel(1 - F, 1 - fv)]
    elif forme == "h":
        vram = [ps[F], ps[1 - F]]
    else:
        vram = [ps[fv], ps[1 - fv]]
    ret = [((p[3] >> 14) & 1) != F for p in vram]
    out = []
    for k, (x, y, pt, rv) in enumerate(vram):
        if k == 0:
            out.append((x, y, pt | 0x8000, rv | 0x80 | FORMES[forme] << 12))
        else:
            out.append((x, y, pt, rv | ret[k] << 7 | ((ret[0] << 12) if k == 1 else 0)))
    return out


def main():
    ref = bytearray(open(sys.argv[1], "rb").read())
    frm = bytearray(open(sys.argv[2], "rb").read())
    nobj = nmod = npaires = npieces = nblocs = 0
    for o in range(0, len(ref) - 7, 8):
        n, _, i = struct.unpack_from(">HHI", ref, o)
        if n < MIN_PIECES:
            continue
        nobj += 1
        pieces = []
        x = y = 0
        for k in range(n):
            dx, dy, pt, rv = struct.unpack_from(">hhHH", frm, (i + k) * 8)
            x += dx
            y += dy
            pieces.append((x, y, pt, rv))
        if any(p[3] & 0x3080 for p in pieces):
            raise SystemExit(f"objet {o // 8} : bits 7, 12 ou 13 des attributs déjà utilisés")
        if any(p[2] & 0x8000 for p in pieces):
            raise SystemExit(f"objet {o // 8} : bit 15 déjà utilisé")
        retire = RETIRES.get(o // 8)
        retirees = []
        if retire:
            retirees = [p for p in pieces if retire(p[0], p[1])]
            pieces = [p for p in pieces if not retire(p[0], p[1])]
            struct.pack_into(">H", ref, o, len(pieces))
            print(f"paires_frm : objet {o // 8}, {n} pièces -> {len(pieces)}")
        ordre = pieces
        # grille principale (décalage le plus fréquent) ; les pièces hors grille restent seules. L'ordre ne compte
        # pas si aucune pièce n'en recouvre une autre.
        gx, gy = collections.Counter((p[0] % 16, p[1] % 16) for p in pieces).most_common(1)[0][0]
        cases, hors = {}, []
        for p in pieces:
            if p[0] % 16 == gx and p[1] % 16 == gy:
                cases.setdefault(((p[0] - gx) // 16, (p[1] - gy) // 16), []).append(p)
            else:
                hors.append(p)
        if all(len(v) == 1 for v in cases.values()) and (not hors or sans_recouvrement(pieces)):
            cases = {k: v[0] for k, v in cases.items()}
            np0 = npaires + nblocs
            groupes = min((pavage(cases, ordre) for ordre in ORDRES), key=len)
            ordre = list(hors)
            for g in groupes:
                if g[0] == "seule":
                    ordre.append(g[1])
                elif g[0] == "paire":
                    a, b = g[1], g[2]
                    ordre.append((a[0], a[1], a[2] | 0x8000, a[3]))
                    ordre.append(b)
                    npaires += 1
                else:
                    ordre += bloc(g[0], g[1:])
                    nblocs += 1
            if npaires + nblocs > np0:
                nmod += 1
                npieces += n
        if ordre is pieces and not retirees:
            continue
        px = py = 0
        for k, (x, y, pt, rv) in enumerate(ordre + retirees):
            struct.pack_into(">hhHH", frm, (i + k) * 8, x - px, y - py, pt, rv)
            px, py = x, y
    for k in range(len(frm) // 8):
        dx, dy, pt, rv = struct.unpack_from(">hhHH", frm, k * 8)
        if pt & 0x7800:
            raise SystemExit(f"pièce {k} : motif {pt:#x} hors de 0..2047")
        struct.pack_into(">HH", frm, k * 8 + 4, pt | ((rv >> 8) & 15) << 11, (rv >> 7) & 0x1FF)
    open(sys.argv[3], "wb").write(frm)
    open(sys.argv[4], "wb").write(ref)
    print(f"paires_frm : {nmod} objets réordonnés sur {nobj} (>= {MIN_PIECES} pièces), {nblocs} blocs (32x16 mixtes, 16x32, 32x32), {npaires} paires")


if __name__ == "__main__":
    main()
