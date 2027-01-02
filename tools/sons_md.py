"""Musiques et bruitages de Cho Ren Sha 68k pour la Mega Drive (pilote XGM2 de SGDK).

D'après les fichiers de configuration d'origine :
  - BGM_DAT/SZ2_BGM.CNF : numéro de musique (F_003590, 0..$3F) -> fichier MDC (= MDX) ;
    les MDX sont déjà convertis en VGM YM2151 dans extraction/musique (tools/convert_mdx.py) ; chaque
    morceau passe par tools/opm2md.py (YM2151 -> YM2612 + PSG) puis par rescomp (XGM2) ;
  - PCM_DAT/SZ2_PCM.CNF : numéro de bruitage (F_0034ae / F_003500, 1..$FF) -> fichier ADPCM, STAT
    (IOCS ADPCMOUT : octet haut = fréquence, 3 = 10,4 kHz, 4 = 15,6 kHz) et priorité PR.
    L'ADPCM du X68000 (OKI MSM6258, 4 bits, quartet bas d'abord) est décodé en WAV 16 bits à sa fréquence
    d'origine ; rescomp le rééchantillonne à 13,3 kHz pour XGM2.

Sorties : dossier res/sons (WAV + VGM Mega Drive), res/sons.res (ressources), src/sons_table.h (tables).
Usage : python -I sons_md.py dossier_crs68k dossier_musique_vgm dossier_proto
"""
import os
import re
import struct
import subprocess
import sys
import math
import wave

ICI = os.path.dirname(os.path.abspath(__file__))
FREQ = {0: 3906, 1: 5208, 2: 7812, 3: 10417, 4: 15625}
PAS = [16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157,
       173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166,
       1282, 1411, 1552]
SAUT = [-1, -1, -1, -1, 2, 4, 6, 8]


def adpcm_oki(data):
    """MSM6258 : 4 bits par échantillon, quartet bas puis haut ; sortie 12 bits signés"""
    v, i, out = 0, 0, []
    for b in data:
        for n in (b & 15, b >> 4):
            s = PAS[i]
            d = s >> 3
            if n & 1: d += s >> 2
            if n & 2: d += s >> 1
            if n & 4: d += s
            if n & 8: d = -d
            v = max(-2048, min(2047, v + d))
            i = max(0, min(48, i + SAUT[n & 7]))
            out.append(v)
    return out


# équilibre par bruitage (retours de l'utilisateur) : (compression k, gain final). Le tir du vaisseau est entendu
# en continu : un peu en retrait ; explosions, dégâts et bonus ramassés : compressés davantage (plus forts en moyenne)
EQUILIBRE = {
    "p_fire1": (1.5, 0.6), "p_fire2": (1.5, 0.6),
    "bom1": (4.0, 1.0), "bom2": (4.0, 1.0), "bom3": (4.0, 1.0), "bom4": (3.2, 1.0), "bom5": (3.2, 1.0),
    "e_damage": (4.0, 0.945),       # après ECLAIRCIT
    "it_pow": (3.0, 1.0), "it_bomb": (3.0, 1.0), "it_sh": (3.0, 1.0), "it_pt": (3.0, 1.0), "it_all": (3.0, 1.0),
    "it_1up_a": (3.0, 1.0), "it_1up_g": (3.0, 1.0),
    # curseur du menu : son d'origine très faible (crête 373 / 2048) ; une fois amplifié, son bruit ADPCM grésillait
    # (retour de l'utilisateur) : nettoyé (NETTOIE) puis à peine compressé
    "cur_move": (0.5, 0.7),
}
# nettoyage avant mise à niveau : (coupure du passe-bas en Hz, seuil de la traîne relatif à la crête)
NETTOIE = {
    "cur_move": (4500, 0.06),
}
# bruit d'impact ($42) : 97 % de son énergie sous 200 Hz, couvert par la musique et les tirs (remarque d'un joueur) ;
# graves réduits avant mise à niveau, variante choisie à l'écoute par l'utilisateur le 2027-01-01.
# (compression préalable k, gain des graves, coupure en Hz)
ECLAIRCIT = {
    "e_damage": (2.5, 0.12, 300),
}
# bruitages remplacés par un son synthétisé (fonction de la fréquence d'échantillonnage -> échantillons)
# curseur du menu : même nettoyé, l'échantillon d'origine restait désagréable (retour de l'utilisateur) ;
# remplacé par un « blip » propre : do6 (1046,5 Hz) + un peu d'octave, attaque 3 ms, décroissance 18 ms, 70 ms
def blip(f):
    n = int(0.07 * f)
    return [2000 * min(1, i / (0.003 * f)) * math.exp(-i / (0.018 * f)) *
            (math.sin(2 * math.pi * 1046.5 * i / f) + 0.25 * math.sin(2 * math.pi * 2093 * i / f)) for i in range(n)]


SYNTHE = {"cur_move": blip}
VERSION_EQUILIBRE = "6"     # à changer avec EQUILIBRE / NETTOIE / ECLAIRCIT : les WAV sont alors refaits


def nettoie(ech, freq, coupure, seuil):
    """retire la composante continue, filtre passe-bas (sinus cardinal fenêtré, 31 coefficients) et coupe la traîne
    où il ne reste que le bruit de quantification (enveloppe sous seuil * crête), avec un fondu de 20 ms"""
    m = sum(ech) / len(ech)
    x = [v - m for v in ech]
    fc, n = coupure / freq, 15
    h = [(2 * fc if k == 0 else math.sin(2 * math.pi * fc * k) / (math.pi * k)) *
         (0.42 + 0.5 * math.cos(math.pi * k / (n + 1)) + 0.08 * math.cos(2 * math.pi * k / (n + 1))) for k in range(-n, n + 1)]
    y = [sum(h[j] * x[i + j - n] for j in range(2 * n + 1) if 0 <= i + j - n < len(x)) for i in range(len(x))]
    pk = max(abs(v) for v in y)
    env, fin, a = 0.0, len(y), 1 - 1 / (0.01 * freq)
    for i, v in enumerate(y):
        env = max(abs(v), env * a)
        if env > seuil * pk:
            fin = i + 1
    fondu = int(0.02 * freq)
    y = y[:fin] + [y[i] * (1 - (i - fin) / fondu) for i in range(fin, min(len(y), fin + fondu))]
    return y


def eclaircit(ech, freq, k, bas, coupure):
    """réduit les graves sans déphasage : retire (1 - bas) fois le passe-bas fc²/(f²+fc²), fait d'un filtre du premier
    ordre passé à l'endroit puis à l'envers ; fondu final de 2,4 ms contre le claquement de fin"""
    x = niveau(ech, k)
    a = math.exp(-2 * math.pi * coupure / freq)
    g = x + [0.0] * int(0.02 * freq)
    for _ in range(2):
        s = 0.0
        for i, v in enumerate(g):
            s = a * s + (1 - a) * v
            g[i] = s
        g.reverse()
    y = [v - (1 - bas) * w for v, w in zip(x, g)]
    n = int(0.0024 * freq)
    return [v * min(1, (len(y) - 1 - i) / n) for i, v in enumerate(y)]


def niveau(ech, k=1.5, gain=1.0):
    """normalise à la pleine échelle puis compresse doucement (tanh) : sur Mega Drive les bruitages passent en
    8 bits, mélangés à la musique FM ; ceux de l'original sont souvent bien en dessous du maximum"""
    pk = max(1, max(abs(v) for v in ech))
    t = math.tanh(k)
    return [int(32767 * gain * math.tanh(k * v / pk) / t) for v in ech]


def lit_cnf(chemin, motif):
    t = open(chemin, "rb").read().decode("cp932", errors="replace")
    res = []
    for l in t.splitlines():
        l = l.strip()
        if not l or l.startswith("*"):
            continue
        m = re.match(motif, l)
        if m:
            res.append(m.groups())
    return res


def ecrit_si_change(chemin, texte):
    """n'écrit que si le contenu change (évite de relancer rescomp à chaque compilation)"""
    if os.path.exists(chemin) and open(chemin, encoding="utf-8").read() == texte:
        return
    open(chemin, "w", encoding="utf-8").write(texte)


# conversion YM2151 -> Mega Drive par morceau (opm2md.py ; par défaut --auto). Choix du 2026-12-20, à la demande
# de l'utilisateur : pour chaque morceau, toutes les répartitions des voies habituelles (5 FM + 3 PSG, attribution
# note par note --dyn) et --auto ont été rendues (MAME vgmplay) et comparées au rendu YM2151 d'origine (notes par
# chroma, timbre par spectre mel) ; la plus proche est retenue.
# sz2_b1 (boss des stages 1 à 5), reprise le 2026-12-22 à sa demande : percussions corrigées (--dt2, --bruit), et
# mélodie en FM au lieu du carré du PSG de 29 à 67 s (voix 6 avec la voix 4 sur la voie FM 3 en mode spécial) ;
# transition de 27 à 29 s : la mélodie prend les voies des basses, muettes à ce moment.
# sz2_s2, sz2_s4 et sz2_end, 2026-12-24 : voie FM 3 en mode spécial (deux voix, réductions de duo_md.py), répartition par
# passage cherchée de la même façon. Les autres morceaux n'y gagnent rien de net (moins de 0,005 au score) : inchangés.
# sz2_s2, percussions reprises le 2027-01-01 (remarque d'un joueur) : la voix 8, toute la batterie, reste en FM (de 0 à 19 s et
# de 32 à 57 s elle passait sur les carrés du PSG) ; DT2 imité pour la grosse caisse (05) et la caisse claire (35), pas pour le
# charleston, qui y perd ; souffle du PSG sur la caisse claire de l'intro.
# Percussions des autres morceaux, même jour : voix de batterie gardées en FM (s1, b3, tmp, s5), charleston sur le bruit du PSG
# quand il n'a pas de voie FM (s5 ; s1 de 67 à 92 s, où la voix 8 porte la mélodie), DT2 imité partout sauf s4 et end (rien à
# y gagner). Retenu seulement si le mélange complet ne s'éloigne pas de l'original (rendus MAME, morceaux entiers).
OPTIONS_MUSIQUE = {
    "sz2_b1": ["--dyn", "--dt2", "--bruit", "0,-8", "--plan",
               "0:1,2,3,5,8:4,6,7/27.35:3,6,7,5,8:4,1,2/28.9:1,2,3,6,8:4,5,7/29.35:1,2,6+4,5,8:3,7:duo/67.05:1,2,3,5,8:4,6,7"],
    "sz2_b2": ["--dyn", "--dt2", "--bruit", "0,-8", "--bruit-pour", "12,4,0,1", "--fm", "1,3,6,7,8", "--psg", "2,4,5"],
    "sz2_b3": ["--dyn", "--dt2", "--fm", "2,3,4,6,8", "--psg", "1,5,7"],
    "sz2_end": ["--dyn", "--duo", "sz2_end", "--plan",
               "0:1,2,3,6,8:4,5,7/31.469:1,2,6+5,3,8:4,7:duo/62.927:1,2,3,6,8:4,5,7"],
    "sz2_nm": ["--dyn", "--dt2", "--fm", "1,2,3,6,7", "--psg", "4,5,8"],
    "sz2_s0": ["--dyn", "--dt2", "--fm", "1,2,5,7,8", "--psg", "3,4,6"],
    "sz2_s1": ["--dyn", "--dt2", "--bruit-psg", "29.13:0:6,29.15:0:-3", "--plan",
               "0:1,2,3,4,7:5,6,8/66.515:1,3,4,7,8:5,6/92.467:1,2,3,4,7:5,6,8"],
    "sz2_s2": ["--dyn", "--duo", "sz2_s2", "--dt2-pour", "05,35", "--bruit", "0,-6", "--bruit-pour", "15,8,0,0", "--plan",
               "0:2,3,5,6,8:1,4,7/19.476:1,2,4+7,3,8:5,6:duo/32:2,4,6+7,5,8:1,3:duo/56.783:4,5,2+7,6,8:1,3:duo"],
    "sz2_s3": ["--dyn", "--dt2", "--fm", "1,3,5,7,8", "--psg", "2,4,6"],
    "sz2_s4": ["--dyn", "--duo", "sz2_s4", "--plan",
               "0:2,4,1+3,7,8:5,6:duo/40:4,6,1+3,7,8:2,5:duo/66:2,6,1+3,7,8:4,5:duo/92.2:2,4,1+3,7,8:5,6:duo"],
    "sz2_s5": ["--dyn", "--dt2", "--bruit-psg", "29:0:0", "--fm", "1,4,5,6,8", "--psg", "2,3"],
    "sz2_s6": ["--dyn", "--dt2", "--fm", "1,3,5,6,8", "--psg", "2,4,7"],
    "sz2_tmp": ["--dyn", "--dt2", "--fm", "1,3,5,6,8", "--psg", "2,4,7"],
}


def main():
    crs, dvgm, proto = sys.argv[1:4]
    sortie = os.path.join(proto, "res", "sons")
    os.makedirs(sortie, exist_ok=True)
    res = ["// Généré par tools/sons_md.py : ne pas modifier.",
           "// Musiques (XGM2, depuis les MDX d'origine) et bruitages (ADPCM X68000 -> WAV, pilote XGM2)."]

    # ---------------------------------------------------------------- musiques
    bgm = lit_cnf(os.path.join(crs, "BGM_DAT", "SZ2_BGM.CNF"), r"BGM_No\.\$([0-9A-Fa-f]+)\s*:\s*FILE\s*=\s*\S*/(\w+)\.MDC")
    morceaux, table_bgm = {}, {}
    for num, fich in bgm:
        nom = fich.lower()
        if nom not in morceaux:
            src = os.path.join(dvgm, nom + ".vgm")
            dst = os.path.join(sortie, nom + ".vgm")
            if not os.path.exists(dst) or os.path.getmtime(dst) < max(os.path.getmtime(src), os.path.getmtime(os.path.join(ICI, "opm2md.py")),
                                                                   os.path.getmtime(os.path.join(ICI, "duo_md.py")),
                                                                   os.path.getmtime(os.path.abspath(__file__))):
                subprocess.run([sys.executable, "-I", os.path.join(ICI, "opm2md.py"), src, dst]
                               + OPTIONS_MUSIQUE.get(nom, ["--auto"]), check=True, stdout=None)
            morceaux[nom] = "bgm_" + nom
            res.append(f'XGM2    bgm_{nom:<10} "sons/{nom}.vgm"')
        table_bgm[int(num, 16)] = morceaux[nom]

    # ---------------------------------------------------------------- bruitages
    pcm = lit_cnf(os.path.join(crs, "PCM_DAT", "SZ2_PCM.CNF"),
                  r"PCM_No\.\$([0-9A-Fa-f]+)\s*:\s*FILE=\s*PCM_DAT/(\w+)\.pcm\s*,\s*STAT=\$([0-9A-Fa-f]+)\s*,\s*PR=\$([0-9A-Fa-f]+)")
    adp = os.path.join(crs, "assets_tgz", "PCM_DAT")
    sons, table_se = {}, {}
    for num, fich, stat, pr in pcm:
        f = FREQ[(int(stat, 16) >> 8) & 7]
        nom = f"se_{fich}_{f // 1000}k"
        if nom not in sons:
            ech = adpcm_oki(open(os.path.join(adp, fich + ".pcm"), "rb").read())
            if fich in SYNTHE:
                ech = SYNTHE[fich](f)
            elif fich in NETTOIE:
                ech = nettoie(ech, f, *NETTOIE[fich])
            elif fich in ECLAIRCIT:
                ech = eclaircit(ech, f, *ECLAIRCIT[fich])
            wav = os.path.join(sortie, nom + ".wav")
            marque = os.path.join(sortie, "equilibre.txt")
            if not os.path.exists(marque) or open(marque).read() != VERSION_EQUILIBRE:
                for vieux in os.listdir(sortie):
                    if vieux.endswith(".wav"):
                        os.remove(os.path.join(sortie, vieux))
                open(marque, "w").write(VERSION_EQUILIBRE)
            if os.path.exists(wav):
                sons[nom] = 0
                res.append(f'WAV     {nom:<20} "sons/{nom}.wav" XGM2')
                table_se[int(num, 16)] = (nom, int(pr, 16))
                continue
            with wave.open(wav, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(f)
                w.writeframes(b"".join(struct.pack("<h", v) for v in niveau(ech, *EQUILIBRE.get(fich, (1.5, 1.0)))))
            sons[nom] = len(ech)
            res.append(f'WAV     {nom:<20} "sons/{nom}.wav" XGM2')
        table_se[int(num, 16)] = (nom, int(pr, 16))

    ecrit_si_change(os.path.join(proto, "res", "sons.res"), "\n".join(res) + "\n")

    h = ["/* Généré par tools/sons_md.py : ne pas modifier. Inclus une seule fois (son.c). */",
         '#include "sons.h"', "",
         "/* numéro de musique du jeu d'origine (SZ2_BGM.CNF) -> morceau XGM2 */",
         "static const u8 * const bgm_table[0x40] = {"]
    for n in range(0x40):
        if n in table_bgm:
            h.append(f"\t[0x{n:02X}] = {table_bgm[n]},")
    h += ["};", "",
          "/* numéro de bruitage (SZ2_PCM.CNF) -> échantillon, taille, priorité d'origine (PR) */",
          "typedef struct { const u8 *ech; u32 taille; u8 priorite; } Bruitage;",
          "static const Bruitage se_table[0x100] = {"]
    for n in range(0x100):
        if n in table_se:
            nom, pr = table_se[n]
            h.append(f"\t[0x{n:02X}] = {{ {nom}, sizeof({nom}), 0x{pr:02X} }},")
    h.append("};")
    ecrit_si_change(os.path.join(proto, "src", "sons_table.h"), "\n".join(h) + "\n")
    print(f"sons_md : {len(morceaux)} musiques, {len(sons)} bruitages ({len(table_se)} numéros)")


if __name__ == "__main__":
    main()
