"""Décodeur des replays de Cho Ren Sha 68k (ETC_DAT/DEMO.REP), d'après SZ2.X
(fonctions F_000c9c lecture, F_000f26 directions, F_001048 boutons).

Format (gros-boutiste) :
  +0   14 octets  réglages de la partie (copiés dans D_04a0ce) :
                  u32 ?, u16 ?, u16 ?, u16 BOSS_ONLY, u16 TD_SPEED, u16 JK_SPEED
  +14  u32 n1     taille du flux des directions
       n1 octets  directions, codage par plages : octet = (direction << 4) | n,
                  la direction est tenue pendant n + 1 images (n = 0..15)
  ...  u32 n2     taille du flux des boutons
       n2 octets  boutons : 2 bits par image, 4 images par octet (bits 1-0 = 1re image),
                  octets lus du DERNIER au premier (le jeu remplit ce tampon à rebours)
Direction (4 bits) : disposition du pavé numérique (F_039e16) : 0 = neutre, 8 haut, 2 bas, 4 gauche,
6 droite, 7 haut-gauche, 9 haut-droite, 1 bas-gauche, 3 bas-droite.
Boutons : bit0 = A, bit1 = B (SHOT/BOMB selon la configuration).

Usage : python -I replay.py <DEMO.REP> [sortie.csv]
"""
import struct
import sys

SETTINGS = ("inconnu0", "inconnu1", "inconnu2", "boss_only", "td_speed", "jk_speed")


def decode(data):
    vals = struct.unpack_from(">IHHHHH", data, 0)
    settings = dict(zip(SETTINGS, vals))
    p = 14
    n1 = struct.unpack_from(">I", data, p)[0]; p += 4
    dirs_raw = data[p:p + n1]; p += n1
    n2 = struct.unpack_from(">I", data, p)[0]; p += 4
    btn_raw = data[p:p + n2]; p += n2
    dirs = []
    for b in dirs_raw:
        dirs.extend([b >> 4] * ((b & 15) + 1))
    buttons = []
    for b in reversed(btn_raw):
        for k in range(4):
            buttons.append((b >> (2 * k)) & 3)
    return settings, dirs, buttons, p


def main(path, out=None):
    data = open(path, "rb").read()
    settings, dirs, buttons, used = decode(data)
    print("réglages :", settings)
    print(f"octets utilisés : {used} sur {len(data)} (le reste est du remplissage)")
    print(f"images : directions {len(dirs)}, boutons {len(buttons)} "
          f"(~{len(dirs) / 55.5:.0f} s à 55,5 images/s)")
    from collections import Counter
    print("directions :", dict(Counter(dirs).most_common()))
    print("boutons    :", dict(Counter(buttons).most_common()))
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write("image;direction;boutons\n")
            for i in range(max(len(dirs), len(buttons))):
                d = dirs[i] if i < len(dirs) else ""
                b = buttons[i] if i < len(buttons) else ""
                fh.write(f"{i};{d};{b}\n")


if __name__ == "__main__":
    main(*sys.argv[1:3])
