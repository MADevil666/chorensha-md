"""Extrait de la trace MAME (crs_pal.tsv) les palettes réellement en mémoire à une image donnée,
au format .pal X68000 (256 couleurs, 512 octets).

Usage : python -I trace_pal.py <crs_pal.tsv> <image> <prefixe_sortie>
  <image> : numéro d'image de la trace (= image MAME - 600, délai d'installation de l'espion)
Sorties :
  <prefixe>_decor.pal   : palette du plan graphique (0xE82000) -> décor
  <prefixe>_sprites.pal : palette texte/sprites (0xE82200)
  (les anciennes traces ne contiennent que la palette sprites : seul _sprites.pal est alors écrit)
"""
import sys


def main(tsv, frame, prefix):
    frame = int(frame)
    best = None
    with open(tsv, encoding="utf-8") as fh:
        next(fh)
        for line in fh:
            f, h = line.rstrip("\n").split("\t")
            if int(f) <= frame:
                best = (int(f), h)
            else:
                break
    if best is None:
        raise SystemExit("aucune palette avant cette image")
    data = bytes.fromhex(best[1])
    if len(data) == 1024:
        open(prefix + "_decor.pal", "wb").write(data[:512])
        open(prefix + "_sprites.pal", "wb").write(data[512:])
        print(f"palettes de l'image {best[0]} -> {prefix}_decor.pal, {prefix}_sprites.pal")
    else:
        open(prefix + "_sprites.pal", "wb").write(data)
        print(f"palette sprites de l'image {best[0]} -> {prefix}_sprites.pal (trace ancienne : pas de palette décor)")


if __name__ == "__main__":
    main(*sys.argv[1:4])
