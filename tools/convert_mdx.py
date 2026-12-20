"""Convertit toutes les musiques MDX de Cho Ren Sha 68k en VGM (YM2151) + WAV de référence.

Usage : python -I convert_mdx.py <dossier_mdx> <dossier_sortie>
Nécessite tools/mdx/mdx2vgm.exe (compilé par tools/mdx/build.bat).
"""
import glob
import os
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(ICI, "mdx", "mdx2vgm.exe")

# rôle de chaque morceau (d'après SZ2_BGM.CNF et les noms de fichiers ; à confirmer à l'écoute)
ROLES = {
    "sz2_nm": "écran titre / démarrage",
    "sz2_s0": "niveau 0 (début de partie ?)",
    "sz2_s1": "niveau 1", "sz2_s2": "niveau 2", "sz2_s3": "niveau 3",
    "sz2_s4": "niveau 4", "sz2_s5": "niveau 5", "sz2_s6": "niveau 6",
    "sz2_b1": "boss 1", "sz2_b2": "boss 2", "sz2_b3": "boss 3",
    "sz2_go": "game over", "sz2_end": "fin", "sz2_tmp": "temporaire / jingle ?",
}


def fmt(ms):
    ms = int(ms)
    return f"{ms // 60000}:{ms // 1000 % 60:02d}.{ms % 1000 // 100}"


def main(src, out):
    os.makedirs(out, exist_ok=True)
    lines = ["| Fichier | Rôle supposé | Durée (1 tour) | Intro | Boucle | Voies FM utilisées | Écritures OPM |",
             "|---|---|---|---|---|---|---|"]
    for f in sorted({os.path.normcase(p): p for p in glob.glob(os.path.join(src, "*.[mM][dD][xX]"))}.values()):
        name = os.path.splitext(os.path.basename(f))[0].lower()
        r = subprocess.run([EXE, f, os.path.join(out, name)], capture_output=True, text=True)
        res = [l for l in r.stdout.splitlines() if l.startswith("RESUME;")]
        if r.returncode or not res:
            print(f"{name}: ÉCHEC\n{r.stdout}{r.stderr}")
            continue
        _, t1, intro, loop, nw, used = res[0].split(";")
        used = int(used, 16)
        voies = [i + 1 for i in range(8) if used >> i & 1]
        lines.append(f"| {name} | {ROLES.get(name, '?')} | {fmt(t1)} | {fmt(intro)} | "
                     f"{fmt(loop) if int(loop) else 'pas de boucle'} | {len(voies)} : {voies} | {nw} |")
        print(f"{name}: {fmt(t1)}  boucle {fmt(loop) if int(loop) else '-'}  voies {voies}")
    with open(os.path.join(out, "musiques.md"), "w", encoding="utf-8") as fh:
        fh.write("# Musiques de Cho Ren Sha 68k (MDX -> VGM YM2151 + WAV)\n\n")
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
