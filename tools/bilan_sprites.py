"""Bilan des limites de sprites par stage, à partir d'un relevé de tools/mame/releve_appelants.lua (lignes I, V, O, S, L, C)
avec CRS_RA_SONDE = adresse de D_04a0ee - 2 (niveau dans le mot bas de V).

  bilan_sprites.py xsp_ref_md.bin releve.txt [releve2.txt ...]

Par stage : images de jeu, images où la table de 80 sprites est pleine (rotation : clignotement), images avec des
lignes au-delà de 20 sprites ou de 320 pixels (morceaux manquants), sprites demandés ; puis les gros objets
(sprites par objet, présence, part des images saturées où ils sont).
"""
import collections
import struct
import sys

ref = open(sys.argv[1], "rb").read()


def pieces(num):
    return struct.unpack(">H", ref[num * 8:num * 8 + 2])[0] if num * 8 + 2 <= len(ref) else 0


Stage = lambda: {"img": 0, "sat": 0, "g": [0, 0, 0, 0], "l20": 0, "l320": 0, "dem": [], "tot": [], "obj": collections.Counter(),
                 "objsat": collections.Counter(), "objmax": collections.Counter(), "prem": {}}
stages = collections.OrderedDict()


def lit(chemin):
    niv, objs, nS, L, C, Cprec = None, [], 0, None, None, None
    def fin():
        nonlocal Cprec
        if niv is None or L is None:
            return
        st = stages.setdefault(niv, Stage())
        st["img"] += 1
        dem = nS + sum(pieces(n) for n in objs)
        st["dem"].append(dem)
        st["tot"].append(L[0])
        sat = Cprec is not None and C is not None and any(a != b for a, b in zip(C, Cprec))
        st["sat"] += sat
        if sat:
            for i in range(4):
                st["g"][i] += C[i] != Cprec[i]
        st["l20"] += L[2] > 0
        st["l320"] += L[4] > 0
        cnt = collections.Counter(objs)
        for n, k in cnt.items():
            if pieces(n) >= 12:
                st["obj"][n] += 1
                st["prem"].setdefault(n, st["img"])
                st["objmax"][n] = max(st["objmax"][n], k)
                if sat or L[2] or L[4]:
                    st["objsat"][n] += 1
        Cprec = C
    for ligne in open(chemin, encoding="utf-8", errors="replace"):
        t = ligne[:2]
        if t == "I ":
            fin()
            objs, nS, L, C = [], 0, None, None
        elif t == "V ":
            v = int(ligne.split()[1]) & 0xFFFF
            niv = f"{((v >> 4) & 7) + 1}-{v & 15}" if 1 <= (v & 15) <= 7 else None
        elif t == "O ":
            objs.append(int(ligne.split()[4]) & 0x1FFF)
        elif t == "S ":
            nS += 1
        elif t == "L ":
            L = list(map(int, ligne.split()[1:]))
        elif t == "C ":
            C = list(map(int, ligne.split()[1:]))
    fin()


for c in sys.argv[2:]:
    lit(c)

pc = lambda a, b: f"{100 * a / b:5.1f} %" if b else "  -"
print(f"{'stage':6} {'images':>7} {'table pleine':>13} {'>20/ligne':>10} {'>320 px':>9} {'demandés moy/max':>17}   pleine par groupe : jeu / tirs / effets / objets")
for niv, st in sorted(stages.items()):
    if st["img"] < 100:
        continue
    d = st["dem"]
    print(f"{niv:6} {st['img']:7} {pc(st['sat'], st['img']):>13} {pc(st['l20'], st['img']):>10} {pc(st['l320'], st['img']):>9}"
          f" {sum(d) / len(d):8.0f} / {max(d):4}   " + " / ".join(pc(g, st['img']).strip() for g in st["g"]))
print()
for niv, st in sorted(stages.items()):
    if st["img"] < 100:
        continue
    gros = sorted(st["obj"], key=lambda n: -pieces(n) * st["obj"][n])[:6]
    print(f"{niv} : " + " ; ".join(
        f"{n} ({pieces(n)} spr, x{st['objmax'][n]}, {st['obj'][n]} img dès {100 * st['prem'][n] // st['img']} %, {pc(st['objsat'][n], st['obj'][n]).strip()} saturées)"
        for n in gros))
