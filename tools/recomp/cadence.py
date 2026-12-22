"""Cadence réelle du jeu sur une ou plusieurs ROM Mega Drive (tools/mame/cadence_md.lua), même partie pour toutes.

  python -I cadence.py [--pas N] [--effets 0|1|2|3] [--stages 1,2,.. (0x1N = 2e tour) | --demo] [--boss] nom=rom.bin:symbol.txt ...

  --effets : 0 = LIGHT, 1 = MIN, 2 = FULL, 3 = AUTO (menu des ROM depuis le mode AUTO).
Pour chaque ROM : trames vidéo pour N étapes, vitesse (étapes / trame), part des trames sans nouvelle image, suites de 2
trames et plus sans nouvelle image (chutes sous 30 images/s), saturations, score final (identique = même partie)."""
import argparse, difflib, os, re, shutil, subprocess
from concurrent.futures import ThreadPoolExecutor

R = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
p = argparse.ArgumentParser()
p.add_argument("--pas", type=int, default=4000)
p.add_argument("--effets", type=int, default=0)
p.add_argument("--stages", default="1")
p.add_argument("--demo", action="store_true")
p.add_argument("--boss", action="store_true")
p.add_argument("--poke", default="", help="symbole[+décalage]=valeur,... (crs_options+34 BOSS PLANE, +36 TURRETS, +38 SHADOW)")
p.add_argument("--images", action="store_true", help="compare la suite des images affichées à celle de la 1re ROM")
p.add_argument("--snap", default="")
p.add_argument("--snapdir", default="")
p.add_argument("--travail", default=os.path.join(R, "extraction", "trace_cpu", "cadence"))
p.add_argument("roms", nargs="+")
a = p.parse_args()
os.makedirs(a.travail, exist_ok=True)
SCORE = int(re.search(r"CRS_OFF_score (0x\w+)", open(os.path.join(R, "megadrive/proto/src/crs/crs_carte.h"), encoding="utf-8").read())[1], 16)


def lance(nom, rom, sym, stage):
    s = {}
    for l in open(sym):
        t = l.split()
        if len(t) >= 3: s[t[2]] = int(t[0], 16) & 0xFFFFFF
    # un dossier par instance (ROM, SRAM, réglages) : une SRAM partagée fausserait le point de reprise
    cle = f"{nom}_{stage:x}{'b' if a.boss else ''}{'d' if a.demo else ''}_{a.effets}"
    dossier = os.path.join(a.travail, cle)
    shutil.rmtree(dossier, ignore_errors=True)
    os.makedirs(dossier)
    copie = os.path.join(dossier, "rom.bin")
    shutil.copyfile(rom, copie)
    sortie = os.path.join(a.travail, cle + ".txt")
    e = dict(os.environ, CRS_CD_N=str(s["crs_profil_n"]), CRS_CD_AUTO=str(s["crs_auto"]), CRS_CD_SCORE=str(s["crs_ram"] + SCORE),
             CRS_CD_SAT=str(s["crs_spr_sature"]), CRS_CD_INTRO=str(s["crs_sans_intro"]), CRS_CD_TITRE=str(s["crs_sans_titre"]),
             CRS_CD_PAS=str(a.pas), CRS_CD_STAGE=str(stage), CRS_CD_BOSS="1" if a.boss else "0", CRS_CD_DEMO="1" if a.demo else "0",
             CRS_CD_EFFETS=str(a.effets), CRS_CD_SORTIE=sortie, CRS_CD_SNAP=a.snap, CRS_CD_IMAGES=sortie + ".img" if a.images else "",
             CRS_CD_POKE=",".join(f"{s[k.split('+')[0]] + int((k + '+0').split('+')[1])}={v}" for k, v in (x.split("=") for x in a.poke.split(",") if x)))
    c = [os.path.join(R, "emulation", "mame", "mame.exe"), "genesis", "-cart", copie, "-video", "none", "-sound", "none",
         "-skip_gameinfo", "-nothrottle", "-nvram_directory", dossier, "-cfg_directory", dossier, "-seconds_to_run", "7200", "-autoboot_script", os.path.join(R, "tools", "mame", "cadence_md.lua")]
    if a.snapdir: c += ["-snapview", "native", "-snapshot_directory", os.path.join(a.snapdir, f"{nom}_{stage:x}")]
    subprocess.run(c, cwd=os.path.join(R, "emulation", "mame"), env=e, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.remove(copie)
    return sortie


def bilan(sortie):
    v = [list(map(int, l.split())) for l in open(sortie)]
    i0 = next(i for i, x in enumerate(v) if x[0] >= 2)      # début : première image affichée
    v = v[i0:]
    d = [b[0] - c[0] for b, c in zip(v[1:], v)]
    pas, trames = v[-1][0] - v[0][0], len(d)
    longues, k = 0, 0
    for x in d:
        k = k + 1 if x == 0 else 0
        if k == 2: longues += 1
    return trames, pas, sum(x == 0 for x in d), longues, [b - c for b, c in zip(v[-1][2:], v[0][2:])], v[-1][1]


stages = [0] if a.demo else [int(x, 0) for x in a.stages.split(",")]
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) * 3 // 4)) as ex:
    f = []
    for st in stages:
        for r in a.roms:
            nom, reste = r.split("=", 1)
            rom, sym = re.match(r"(.+\.bin):(.+)$", reste).groups()
            f.append((st, nom, ex.submit(lance, nom, rom, sym, st)))
    for st, nom, x in f:
        t, n, r, l, sat, sc = bilan(x.result())
        print(f"stage {st:#x} {nom:12} trames {t:6}  etapes {n:6}  vitesse {100 * n / t:5.1f} %  repetees {r:5}  suites>=2 {l:4}  sat {sat}  score {sc}", flush=True)
    if a.images:
        def suite(st, nom):
            v = []
            for l in open(next(x for s, n, x in f if (s, n) == (st, nom)).result() + ".img"):
                n, h = l.split()
                if not v or v[-1][1] != h: v.append((int(n), h))
            return v
        for st in stages:
            ref = suite(st, f[0][1])
            for nom in [n for s, n, _ in f if s == st][1:]:
                v = suite(st, nom)
                m = difflib.SequenceMatcher(None, [h for _, h in ref], [h for _, h in v], autojunk=False)
                op = [o for o in m.get_opcodes() if o[0] != "equal"]
                print(f"stage {st:#x} {nom}: {len(ref)} / {len(v)} images distinctes, {len(op)} ecarts",
                      [(o[0], ref[min(o[1], len(ref) - 1)][0], o[2] - o[1], o[4] - o[3]) for o in op[:25]], flush=True)
