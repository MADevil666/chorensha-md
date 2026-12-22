"""Intro SEGA du portage Mega Drive : son et logo.

Usage : python -I intro_md.py <wav source> <dossier res> <dossier src> <logo de référence> [aperçu.png]

Son : le jingle fourni par l'utilisateur (logo SEGA d'Astal, Saturn, version japonaise ; WAV à la racine du
projet). Silences coupés, mono, conversion de fréquence soignée (scipy.signal.resample_poly) vers ~32 kHz
(voir TAUX_REEL), le maximum du pilote PCM de SGDK (une voie, 8 bits) ; normalisé, puis 8 bits, le bruit d'arrondi rejeté là où l'oreille
est peu sensible (quantifie). Sortie : res/intro/sega.wav (8 bits non signé, 32 kHz), converti par rescomp.

Logo : « SEGA » bleu sur fond noir, retracé d'après la référence fournie (maxresdefault.jpg, voir logo()) ;
bords adoucis sur 4 niveaux (noir, deux bleus intermédiaires, bleu).
Reflet : sprites (couleurs 1 et 2 de la palette 3) passés derrière un cache noir (plan A) percé à la forme des
lettres : on ne le voit qu'à travers elles. Étincelle : sprite 16 x 16 en 4 tailles.
Calendrier : accents du son repérés par flux spectral, en images (1/60 s) depuis le début du son.
Sortie : src/intro_md.h.
"""
import math
import os
import struct
import sys
import wave

import numpy as np
from scipy.ndimage import minimum_filter1d, uniform_filter1d
from scipy.signal import firwin2, resample_poly

TAUX = 32000                     # fréquence annoncée au pilote PCM de SGDK (SOUND_PCM_RATE_32000)
# Fréquence réelle de ce pilote : 109 cycles Z80 par échantillon en moyenne (32 830 Hz mesurés sous MAME, la boucle de
# l'intro n'arrêtant presque plus le Z80), plus ~3,3 cycles d'attente par lecture du Z80 dans la ROM sur une vraie
# console : ~31 850 Hz (estimation). Le son est donc préparé à cette fréquence (bonne hauteur et bonne durée sur
# console) mais marqué 32 000 Hz pour que rescomp le garde tel quel. Sous MAME, il passe ~3 % trop vite.
TAUX_REEL = 31850

# ------------------------------------------------------------------------------------------------ son
SEUIL_DB, RAPPORT = -24.0, 2.2   # compression : au-dessus du seuil (niveau efficace sur 20 ms), pente 1/2,2
POUSSEE = 5.0                    # dB ajoutés ensuite ; les crêtes qui dépassent sont baissées par le limiteur
ATTAQUE, RELACHE = 0.005, 0.200  # s


def compresse(y, taux):
    """Un échantillon seul passe par le DAC, l'équivalent d'une voie FM : sans traitement, le jingle sortait
    ~10 dB sous les musiques (5 voies FM + PSG). Compression douce (gain lissé, attaque 5 ms, relâche 200 ms),
    puis limiteur à anticipation (gain baissé 3 ms avant la crête, en douceur) : pas d'écrêtage, donc pas de saturation."""
    y = y / np.abs(y).max()
    n = int(0.020 * taux)
    rms = np.sqrt(np.convolve(y * y, np.ones(n) / n, mode="same") + 1e-12)
    db = 20 * np.log10(rms)
    cible = np.where(db > SEUIL_DB, SEUIL_DB + (db - SEUIL_DB) / RAPPORT - db, 0.0)   # gain voulu (dB, <= 0)
    ka, kr = math.exp(-1 / (ATTAQUE * taux)), math.exp(-1 / (RELACHE * taux))
    g = np.empty_like(cible)
    v = 0.0
    for i, c in enumerate(cible):                    # le gain baisse vite, remonte lentement
        k = ka if c < v else kr
        v = c + (v - c) * k
        g[i] = v
    y = y * 10 ** (g / 20)
    y = y / np.abs(y).max() * 10 ** (POUSSEE / 20)
    m = int(0.003 * taux)
    g = minimum_filter1d(np.minimum(1.0, 0.97 / np.maximum(np.abs(y), 1e-9)), 2 * m + 1)
    return y * uniform_filter1d(g, m)


# sensibilité de l'oreille au souffle (dB par fréquence, courbe ITU-R 468)
UIT_F = [31.5, 63, 100, 200, 400, 800, 1000, 2000, 3150, 4000, 5000, 6300, 7100, 8000, 9000, 10000, 12500, 14000, 16000]
UIT_DB = [-29.9, -23.9, -19.8, -13.8, -7.8, -1.9, 0, 5.6, 9.0, 10.5, 11.7, 12.2, 12.0, 11.4, 10.1, 8.1, 0, -5.3, -11.7]
DOSAGE = 0.5                     # part de cette courbe suivie par le bruit (0 : bruit égal partout)


def quantifie(y, taux):
    """8 bits. L'erreur d'arrondi est rejetée vers les fréquences que l'oreille entend mal (mise en forme du bruit : filtre
    à phase minimale, inverse de la courbe ci-dessus) : bien moins de souffle qu'avec un bruit réparti partout."""
    N = 4096
    f = np.fft.rfftfreq(N, 1 / taux)
    db = -DOSAGE * np.interp(np.log(np.maximum(f, 31.5)), np.log(UIT_F), np.maximum(UIT_DB, -12))
    c = np.fft.irfft((db - db[1:].mean()) * math.log(10) / 20)       # cepstre -> phase minimale
    c[1:N // 2] *= 2
    c[N // 2 + 1:] = 0
    h = np.fft.irfft(np.exp(np.fft.rfft(c)))[:24]
    h = [float(v) for v in h[1:] / h[0]]
    rng = np.random.default_rng(1)
    tp = ((rng.random(len(y)) - rng.random(len(y))) * 0.5).tolist()
    e, out = [0.0] * len(h), np.empty(len(y), np.int16)
    for i, v in enumerate((y * 127).tolist()):
        w = v + sum(a * b for a, b in zip(h, e))
        q = min(127, max(-128, round(w + tp[i])))
        e.insert(0, max(-2.0, min(2.0, q - w)))      # bornée : une crête coupée ne doit pas l'emballer
        e.pop()
        out[i] = q
    return out


def son(src, dst):
    w = wave.open(src)
    fr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
    assert sw == 2
    x = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, ch).astype(np.float64).mean(1) / 32768
    a = np.abs(x)
    deb = max(0, int(np.argmax(a > 0.01)) - int(0.004 * fr))
    fin = len(x) - int(np.argmax(a[::-1] > 0.002))
    x = x[deb:fin]
    g = math.gcd(TAUX_REEL, fr)
    y = resample_poly(x, TAUX_REEL // g, fr // g, window=("kaiser", 8.0))
    # la puce tient chaque échantillon jusqu'au suivant, ce qui creuse les aigus (-3,9 dB au bout) : compensé
    f = np.linspace(0, 1, 65)
    y = np.convolve(y, firwin2(63, f, 1 / np.sinc(f / 2)), mode="same")
    y = compresse(y, TAUX_REEL)
    # fondu de 5 ms aux deux bouts (pas de clic)
    k = int(0.005 * TAUX_REEL)
    y[:k] *= np.linspace(0, 1, k)
    y[-k:] *= np.linspace(1, 0, k)
    q = quantifie(y, TAUX_REEL)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    import io
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as o:
        o.setnchannels(1); o.setsampwidth(1); o.setframerate(TAUX)
        o.writeframes((q + 128).astype(np.uint8).tobytes())
    if not (os.path.exists(dst) and open(dst, "rb").read() == tampon.getvalue()):
        open(dst, "wb").write(tampon.getvalue())       # réécrit seulement s'il change (rescomp)
    return x, fr


def calendrier(x, fr):
    """durée en images, accents (images), début du fondu final"""
    hop, N = fr / 60, 2048
    win = np.hanning(N)
    nimg = int(len(x) / hop)
    S = []
    for i in range(nimg):
        s = int(i * hop)
        seg = x[s:s + N]
        if len(seg) < N:
            seg = np.pad(seg, (0, N - len(seg)))
        S.append(np.log1p(np.abs(np.fft.rfft(seg * win)) * 10))
    S = np.array(S)
    flux = np.r_[0, np.maximum(S[1:] - S[:-1], 0).sum(1)]
    rms = np.array([np.sqrt((x[int(i * hop):int((i + 1) * hop)] ** 2).mean() + 1e-12) for i in range(nimg)])
    med = np.median(flux)
    pics = [i for i in range(1, nimg - 1) if flux[i] > 2.0 * med and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]]
    pics.sort(key=lambda i: -flux[i])
    acc = []
    for i in pics:
        if all(abs(i - j) > 90 for j in acc):
            acc.append(i)
    acc.sort()
    fort = int(max(range(60, nimg - 60), key=lambda i: flux[i]))   # le plus fort accent après l'attaque
    # fondu : quand le niveau (moyenne glissante 0,5 s) tombe sous 45 % de son maximum de la seconde moitié
    m = np.convolve(rms, np.ones(30) / 30, mode="same")
    ref = m[nimg // 2:].max()
    fondu = nimg - 1
    for i in range(nimg - 1, nimg // 2, -1):
        if m[i] > 0.45 * ref:
            fondu = i
            break
    return nimg, acc, fort, fondu


# ------------------------------------------------------------------------------------------------ logo
# Logo retracé d'après la référence fournie par l'utilisateur (maxresdefault.jpg : écran SEGA Mega Drive), sans
# la reprendre telle quelle : le bleu est séparé du fond, le « TM » et les petites taches retirés, les contours
# lissés (flou gaussien puis seuil, ce qui efface les défauts du JPEG), puis le dessin est ré-échantillonné à la
# taille voulue avec des bords adoucis. Fond noir : les filets intérieurs des lettres prennent la couleur du fond.
LARGEUR = 200                    # largeur du logo à l'écran (px) ; hauteur ~71 (zone de 72)
REG_TX, REG_TY = 28, 9           # zone du logo en tuiles (224 x 72)
NIV = 4                          # noir, bleu sombre, bleu moyen, bleu (bords adoucis vers le fond noir)
BLEU = (0, 2, 7)                 # bleu du logo (référence : RVB médian 3, 6, 229)


def logo(ref):
    from PIL import Image
    from scipy import ndimage
    a = np.asarray(Image.open(ref).convert("RGB")).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # lettre : bleu franc (rouge et vert faibles) ; les filets, bleu très pâle dans le JPEG, sont du fond
    m = (b > 120) & ((r + g) / 2 < 100)
    lab, n = ndimage.label(m)
    tailles = ndimage.sum(m, lab, range(1, n + 1))
    grand = max(tailles)
    m = np.isin(lab, [i + 1 for i, t in enumerate(tailles) if t > 0.05 * grand])     # lettres seules
    ys, xs = np.where(m)
    m = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(float)
    # suréchantillonnage x4 puis lissage : contours nets et réguliers
    m = ndimage.zoom(m, 4, order=1)
    m = (ndimage.gaussian_filter(m, 2.5) > 0.5).astype(float)
    h0, w0 = m.shape
    w = LARGEUR
    h = int(round(h0 * w / w0))
    Wr, Hr = REG_TX * 8, REG_TY * 8
    ox, oy = (Wr - w) // 2, (Hr - h) // 2
    # couverture de chaque pixel d'arrivée (moyenne de surface)
    img = Image.fromarray((m * 255).astype(np.uint8)).resize((w, h), Image.BOX)
    cov = np.asarray(img).astype(float) / 255
    niv = np.zeros((Hr, Wr), int)
    niv[oy:oy + h, ox:ox + w] = np.clip(np.round(cov * (NIV - 1)), 0, NIV - 1).astype(int)
    return niv, (ox, oy, w, h)


def couleurs():
    """index 0..3 : noir -> bleu"""
    return [tuple(int(round(BLEU[c] * k / (NIV - 1))) for c in range(3)) for k in range(NIV)]


def tuiles(img):
    """image d'index -> (liste de tuiles 8x8 dédoublonnées, carte)"""
    th, tw = img.shape[0] // 8, img.shape[1] // 8
    vues, liste, carte = {}, [], []
    for ty in range(th):
        for tx in range(tw):
            b = tuple(img[ty * 8:(ty + 1) * 8, tx * 8:(tx + 1) * 8].flatten())
            if b not in vues:
                vues[b] = len(liste)
                liste.append(b)
            carte.append(vues[b])
    return liste, carte


def mots_tuile(b):
    out = []
    for r in range(8):
        v = 0
        for c in range(8):
            v = (v << 4) | (b[r * 8 + c] & 15)
        out.append(v)
    return out


def reflet():
    """bande oblique sur toute la hauteur de la zone du logo, 64 px de large (2 x (REG_TY / 3) sprites de 32 x 24) :
    couleurs 1 et 2 de la palette 3, vu à travers le cache du plan A"""
    H = REG_TY * 8
    img = np.zeros((H, 64), int)
    for y in range(H):
        for x in range(64):
            u = x - 0.40 * (H - 1 - y)
            if 3 <= u < 7:
                img[y, x] = 1                      # coeur du reflet (presque blanc)
            elif 0 <= u < 10 or 14 <= u < 17:
                img[y, x] = 2                      # bords et second filet (bleu pâle)
    sprites = []
    for sy in range(H // 24):
        for sx in range(2):
            sub = img[sy * 24:(sy + 1) * 24, sx * 32:(sx + 1) * 32]
            # ordre des tuiles d'un sprite : colonne par colonne
            for cx in range(4):
                for cy in range(3):
                    sprites.append(tuple(sub[cy * 8:(cy + 1) * 8, cx * 8:(cx + 1) * 8].flatten()))
    return img, sprites


def etincelle():
    """4 tailles d'étoile à 4 branches, 16 x 16 (couleur 1 blanc, 2 bleu pâle)"""
    images, tl = [], []
    for k, r in enumerate((2.5, 4.5, 6.5, 7.8)):
        img = np.zeros((16, 16), int)
        for y in range(16):
            for x in range(16):
                dx, dy = abs(x - 7.5), abs(y - 7.5)
                bras = (dx / r + dy / (r * 0.16 + 0.6)) <= 1 or (dy / r + dx / (r * 0.16 + 0.6)) <= 1
                coeur = math.hypot(dx, dy) <= r * 0.28 + 0.4
                if coeur or (bras and min(dx, dy) < 0.6):
                    img[y, x] = 1
                elif bras:
                    img[y, x] = 2
        images.append(img)
        for cx in range(2):
            for cy in range(2):
                tl.append(tuple(img[cy * 8:(cy + 1) * 8, cx * 8:(cx + 1) * 8].flatten()))
    return images, tl


def md(c):
    return (c[2] << 9) | (c[1] << 5) | (c[0] << 1)


def vide_intro(src, ref, res, srcdir):
    """son ou image de référence absent (dépôt public) : pas d'intro (INTRO_VIDE), son muet de 256 octets"""
    os.makedirs(os.path.join(res, "intro"), exist_ok=True)
    wav = os.path.join(res, "intro", "sega.wav")
    if not os.path.exists(wav):
        with wave.open(wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(1)
            w.setframerate(TAUX)
            w.writeframes(bytes([0x80]) * 256)
    texte = "// Généré par tools/intro_md.py : ne pas modifier.\n#pragma once\n#define INTRO_VIDE 1\n"
    chemin = os.path.join(srcdir, "intro_md.h")
    if not (os.path.exists(chemin) and open(chemin, encoding="utf-8").read() == texte):
        open(chemin, "w", encoding="utf-8").write(texte)
    print(f"intro : {src if not os.path.exists(src) else ref} absent, pas d'intro SEGA")


def main():
    src, res, srcdir, ref = sys.argv[1:5]
    if not (os.path.exists(src) and os.path.exists(ref)):
        vide_intro(src, ref, res, srcdir)
        return
    apercu = sys.argv[5] if len(sys.argv) > 5 else None
    x, fr = son(src, os.path.join(res, "intro", "sega.wav"))
    nimg, acc, fort, fondu = calendrier(x, fr)
    img, (lx, ly, lw, lh) = logo(ref)                     # index de palette 0..3 (0 : fond, transparent)
    lt, carte = tuiles(img)
    vide = tuple([0] * 64)
    if vide in lt:                                       # tuile vide en tête (index 0 de la carte = rien)
        i = lt.index(vide)
        lt.insert(0, lt.pop(i))
        carte = [0 if c == i else (c + 1 if c < i else c) for c in carte]
    else:
        lt.insert(0, vide)
        carte = [c + 1 for c in carte]
    # cache (plan A, devant les sprites du reflet) : noir opaque (couleur 15) hors des lettres
    msk = np.where(img == 0, 15, 0)
    mt, mcarte = tuiles(msk)
    plein = tuple([15] * 64)
    if plein in mt:
        i = mt.index(plein)
        mt.insert(0, mt.pop(i))
        mcarte = [0 if c == i else (c + 1 if c < i else c) for c in mcarte]
    else:
        mt.insert(0, plein)
        mcarte = [c + 1 for c in mcarte]
    rimg, rt = reflet()
    eimgs, et = etincelle()
    cols = couleurs()
    assert REG_TY % 3 == 0
    L = ["// Généré par tools/intro_md.py : ne pas modifier.", "#pragma once", ""]
    L.append(f"#define INTRO_IMAGES      {nimg}      /* durée du son en images (1/60 s) */")
    L.append(f"#define INTRO_FONDU       {fondu}      /* début du fondu au noir (fin du son en fondu) */")
    L.append(f"#define INTRO_FORT        {fort}      /* le plus fort accent après l'attaque */")
    L.append(f"static const u16 intro_accents[] = {{ {', '.join(map(str, acc))} }};")
    L.append(f"#define INTRO_TX          {REG_TX}")
    L.append(f"#define INTRO_TY          {REG_TY}")
    L.append(f"#define INTRO_LOGO_X      {lx}      /* cadre du logo dans sa zone (px) */")
    L.append(f"#define INTRO_LOGO_Y      {ly}")
    L.append(f"#define INTRO_LOGO_W      {lw}")
    L.append(f"#define INTRO_LOGO_H      {lh}")
    L.append(f"#define INTRO_NT_LOGO     {len(lt)}      /* tuile 0 : vide */")
    L.append(f"#define INTRO_NT_MASQUE   {len(mt)}      /* tuile 0 : noir plein */")
    L.append(f"#define INTRO_NT_REFLET   {len(rt)}      /* 2 x {REG_TY // 3} sprites de 32 x 24 */")
    L.append(f"#define INTRO_NT_ETINC    {len(et)}")
    L.append("/* couleurs du logo (index 0 à 3 : noir -> bleu, bords adoucis), format Mega Drive */")
    L.append("static const u16 intro_couleurs[4] = { " + ", ".join(f"0x{md(c):03X}" for c in cols) + " };")
    for nom, liste in (("intro_t_logo", lt), ("intro_t_masque", mt), ("intro_t_reflet", rt), ("intro_t_etinc", et)):
        mots = [w for b in liste for w in mots_tuile(b)]
        L.append(f"static const u32 {nom}[{len(mots)}] = {{")
        for i in range(0, len(mots), 8):
            L.append("\t" + ", ".join(f"0x{w:08X}" for w in mots[i:i + 8]) + ",")
        L.append("};")
    for nom, c in (("intro_carte", carte), ("intro_carte_masque", mcarte)):
        L.append(f"static const u16 {nom}[{len(c)}] = {{")
        for i in range(0, len(c), REG_TX):
            L.append("\t" + ", ".join(str(v) for v in c[i:i + REG_TX]) + ",")
        L.append("};")
    texte = "\n".join(L) + "\n"
    chemin = os.path.join(srcdir, "intro_md.h")
    if not (os.path.exists(chemin) and open(chemin, encoding="utf-8").read() == texte):
        open(chemin, "w", encoding="utf-8").write(texte)
    print(f"intro : {nimg} images ({nimg / 60:.2f} s), accents {acc}, fort {fort}, fondu {fondu} ; "
          f"logo {lw}x{lh}, {len(lt)} tuiles, reflet {len(rt)}, étincelle {len(et)}")
    if apercu:
        from PIL import Image
        niveaux = [(255 * 36 // 255 * 0,) * 3]
        rgb = [tuple(min(255, v * 36) for v in c) for c in cols]
        big = np.zeros((img.shape[0], img.shape[1], 3), np.uint8)
        for k, c in enumerate(rgb):
            big[img == k] = c
        # reflet posé au milieu (highlight simulé : blanc/2 + couleur/2 sur le logo, le noir reste noir)
        hl = big.copy().astype(int)
        ox = 80
        zone = hl[:, ox:ox + 64]
        for k, c in ((1, (252, 252, 252)), (2, (180, 216, 252))):
            zone[(rimg == k) & (img[:, ox:ox + 64] > 0)] = c
        hl[:, ox:ox + 64] = zone
        e = eimgs[3]
        ex, ey = lx + lw - 10, ly - 2
        for y in range(16):
            for xx in range(16):
                if e[y, xx] and 0 <= ey + y < hl.shape[0]:
                    hl[ey + y, ex + xx] = (255, 255, 255) if e[y, xx] == 1 else (180, 216, 255)
        both = np.concatenate([big, hl.astype(np.uint8)], 0)
        Image.fromarray(both).resize((both.shape[1] * 4, both.shape[0] * 4), Image.NEAREST).save(apercu)


if __name__ == "__main__":
    main()