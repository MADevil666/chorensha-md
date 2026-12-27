"""Effets pré-composés (bombe, explosions) : chaque image d'objet composé d'origine retenue est dessinée une fois
pour toutes (toutes ses pièces, couleurs déjà converties vers la ligne de palette Mega Drive) puis recouverte de
quelques gros sprites (jusqu'à 32x32). crs_pre.c les affiche à la place des pièces 16x16, tuiles chargées à la
demande dans le cache des motifs (crs_spr.c).

   precompose_md.py config.json res/crs dossier_src

config.json (clé « precompose ») : "appels" : appelants d'origine dont les images d'objet sont retenues, avec les
palettes qui y apparaissent dans les relevés "releves" (motifs glob, chemins depuis la racine du projet,
releve_appelants). Une image n'est retenue que si elle prend moins de sprites que l'affichage allégé LIGHT
(une pièce sur "allege" pièces). Par ordre d'intérêt (sprites gagnés x fréquence, par tuile), dans la limite de
"max_tuiles" (place en ROM). Rien n'est refait si les sorties sont plus récentes que les entrées.
Sorties : res/crs/pre_tuiles.bin (tuiles 4 bits, ordre des sprites Mega Drive : colonne par colonne) et
src/crs/pre_md.h (index). Aucune image retenue -> tables vides (le portage se compile toujours).

"chaines" : ennemis faits de plusieurs sprites simples qui tournent ensemble (tourelles du stage 5, F_0167a8 et
F_016bf0). La géométrie est relue dans le programme d'origine ("programme") : table des images par angle (motif,
miroirs) et tables des rayons (dx, dy en 1/64 de pixel par angle). Chaque type (indice = numéro de type du talon
crs_t_chaine_N) donne "base" (premier motif) et "pieces" : [motif ajouté, rayon ou null (centre), écart d'angle]
dans l'ordre des appels. Une image par angle (0-255) et par palette de "palettes" (palette X68000 -> fréquence
relevée, qui décide de l'ordre d'intérêt), ou à défaut par palette relevée (appel "appel" dans les relevés).
Sans le programme d'origine, pas de chaînes (tables vides)."""
import sys, os, re, json, struct, collections
import numpy as np

R = os.path.join(os.path.dirname(__file__), '..')
sys.path.insert(0, os.path.join(R, 'tools'))
from x68gfx import decode_pcg16  # noqa: E402


def lit_pal_h(chemin):
    t = open(chemin, encoding='utf8').read()
    ligne_de = [int(v) for v in re.search(r'crs_spr_ligne_de\[16\] = \{([^}]*)\}', t).group(1).split(',')]
    bloc = t[t.index('crs_spr_conv[16][256]'):]
    conv = [[int(v) for v in m.split(',')] for m in re.findall(r'\{ ([0-9, ]+) \}', bloc)[:16]]
    # pixel X68000 c (palette p) -> pixel Mega Drive (octet c|c converti, quartet haut)
    pix = [[conv[p][(c << 4) | c] >> 4 for c in range(16)] for p in range(16)]
    return ligne_de, pix


def pieces(ref, frm, num, pal):
    n, _, i = struct.unpack_from('>HHI', ref, 8 * num)
    x = y = 0
    out = []
    for k in range(n):
        dx, dy, pt, rv = struct.unpack_from('>hhHH', frm, (i + k) * 8)
        x += dx; y += dy
        out.append((x, y, pt & 0x7FF, rv ^ (pal << 8)))
    return out


def compose(ps, pcg, ligne_de, pix):
    """image Mega Drive (index 0..15) et ligne de palette ; None si deux lignes se mélangent"""
    x0 = min(p[0] for p in ps); y0 = min(p[1] for p in ps)
    W = max(p[0] for p in ps) - x0 + 16; H = max(p[1] for p in ps) - y0 + 16
    img = np.zeros((H, W), np.uint8)
    lignes = set()
    for x, y, pt, rv in reversed(ps):   # la première pièce est devant (ordre de la table des sprites)
        m = pcg[pt]
        if rv & 0x4000: m = m[:, ::-1]
        if rv & 0x8000: m = m[::-1, :]
        p = (rv >> 8) & 15
        lignes.add(ligne_de[p])
        md = np.array(pix[p], np.uint8)[m]
        nz = m != 0
        img[y - y0:y - y0 + 16, x - x0:x - x0 + 16][nz] = md[nz]
    if len(lignes) > 1:
        return None
    return img, x0, y0, lignes.pop()


def couvre(img, ox, oy):
    """sprites (tx, ty, w, h en tuiles) recouvrant les tuiles non vides de img décalée de (ox, oy)"""
    H, W = img.shape
    th = (H + oy + 7) // 8; tw = (W + ox + 7) // 8
    g = np.zeros((th * 8, tw * 8), np.uint8)
    g[oy:oy + H, ox:ox + W] = img
    plein = [[bool(g[j * 8:j * 8 + 8, i * 8:i * 8 + 8].any()) for i in range(tw)] for j in range(th)]
    reste = [r[:] for r in plein]
    spr = []
    for j in range(th):
        for i in range(tw):
            if not reste[j][i]: continue
            best = None
            for h in range(1, 5):
                if j + h > th: break
                for w in range(1, 5):
                    if i + w > tw: break
                    gain = sum(reste[jj][ii] for jj in range(j, j + h) for ii in range(i, i + w))
                    cle = (gain, -((w * h + 3) // 4), -w * h)
                    if best is None or cle > best[0]: best = (cle, w, h)
            _, w, h = best
            for jj in range(j, j + h):
                for ii in range(i, i + w): reste[jj][ii] = False
            spr.append((i, j, w, h))
    return g, spr


def tuiles_sprite(g, i, j, w, h):
    """octets des w*h tuiles d'un sprite, colonne par colonne (ordre du VDP)"""
    out = bytearray()
    for c in range(w):
        for r in range(h):
            t = g[(j + r) * 8:(j + r) * 8 + 8, (i + c) * 8:(i + c) * 8 + 8]
            for y in range(8):
                for x in range(0, 8, 2):
                    out.append((int(t[y, x]) << 4) | int(t[y, x + 1]))
    return out


def chaine_pieces(prog, ch, a, pal):
    """pièces d'une chaîne à l'angle a : (x, y, motif, attributs) par rapport à la première"""
    w = lambda o: struct.unpack_from('>h', prog, o)[0]
    tm, tr = ch['_tables']
    m, f = w(tm + 4 * a), w(tm + 4 * a + 2) & 0xFFFF
    out = []
    for add, k, da in ch['pieces']:
        if k is None: dx = dy = 0
        else:
            o = tr + (k * 0x100 + ((a + da) & 255)) * 4
            dx, dy = w(o) >> 6, w(o + 2) >> 6
        out.append((dx, dy, ch['base'] + m + add, f ^ (pal << 8)))
    return out


def main():
    import glob
    cfg_f, res, src = sys.argv[1:4]
    cfg = json.load(open(cfg_f, encoding='utf8')).get('precompose', {})
    appels = set(cfg.get('appels', []))
    releves = sorted({f for m in cfg.get('releves', []) for f in glob.glob(os.path.join(R, m))})
    sorties = [os.path.join(res, 'pre_tuiles.bin'), os.path.join(src, 'crs_pre_md.h')]
    chaines = cfg.get('chaines', [])
    prog_f = os.path.join(R, cfg.get('programme', ''))
    if chaines and not os.path.isfile(prog_f):
        print('precompose_md : %s absent, pas de chaînes' % cfg.get('programme'))
        chaines = []
    effets_f = os.path.join(R, cfg['effets']) if cfg.get('effets') else None
    entrees = [effets_f or cfg_f, cfg_f, __file__, prog_f, os.path.join(res, 'xsp_ref.bin'), os.path.join(res, 'xsp_frm.bin'),
               os.path.join(res, 'xsp_pcg.bin'), os.path.join(src, 'crs_spr_pal.h')] + releves
    if all(os.path.exists(f) for f in sorties) and \
            min(os.path.getmtime(f) for f in sorties) > max(os.path.getmtime(f) for f in entrees if os.path.exists(f)):
        print('precompose_md : à jour')
        return
    allege = cfg.get('allege', 3)
    pcg = decode_pcg16(open(os.path.join(res, 'xsp_pcg.bin'), 'rb').read())
    ref = open(os.path.join(res, 'xsp_ref.bin'), 'rb').read()
    frm = open(os.path.join(res, 'xsp_frm.bin'), 'rb').read()
    ligne_de, pix = lit_pal_h(os.path.join(src, 'crs_spr_pal.h'))

    vus = collections.Counter()
    for f in releves:
        if not os.path.exists(f): continue
        for l in open(f):
            t = l.split()
            if len(t) > 5 and t[0] == 'O' and t[1] in appels:
                vus[(int(t[4]), (int(t[5]) >> 8) & 15)] += 1
    cand = []
    for num, pal in sorted(vus):
        ps = pieces(ref, frm, num, pal)
        if not ps: continue
        c = compose(ps, pcg, ligne_de, pix)
        if c is None:
            print('  %d palette %d : deux lignes de palette, ignoré' % (num, pal)); continue
        img, x0, y0, ligne = c
        best = None
        for oy in range(0, 8, 2):
            for ox in range(0, 8, 2):
                g, spr = couvre(img, ox, oy)
                cout = (len(spr), sum((w * h + 3) // 4 for _, _, w, h in spr))
                if best is None or cout < best[0]: best = (cout, ox, oy, g, spr)
        (nspr, slots), ox, oy, g, spr = best
        gain = (len(ps) + allege - 1) // allege - nspr      # sprites de moins qu'en LIGHT
        if gain <= 0: continue
        tu = sum(w * h for _, _, w, h in spr)
        cand.append((vus[(num, pal)] * gain / tu, num, pal, ligne, x0, y0, ox, oy, g, spr, len(ps), tu))
    # chaînes : palettes relevées par type, puis une image par angle
    if chaines:
        prog = open(prog_f, 'rb').read()[0x40:]          # en-tête Human68k : code et données à la suite
        tm, tr = int(cfg['chaines_tables'][0], 16), int(cfg['chaines_tables'][1], 16)
        pals = [collections.Counter() for _ in chaines]
        app = {c['appel']: k for k, c in enumerate(chaines)}
        for f in releves:
            if not os.path.exists(f): continue
            for l in open(f):
                t = l.split()
                if len(t) > 5 and t[0] == 'S' and t[1] in app:
                    pals[app[t[1]]][(int(t[5]) >> 8) & 15] += 1
        for k, ch in enumerate(chaines):
            ch['_tables'] = (tm, tr)
            if 'palettes' in ch: pals[k] = collections.Counter({int(p): n for p, n in ch['palettes'].items()})
            for pal, nv in sorted(pals[k].items()):
                for a in range(256):
                    ps = chaine_pieces(prog, ch, a, pal)
                    c = compose(ps, pcg, ligne_de, pix)
                    if c is None: continue
                    img, x0, y0, ligne = c
                    best = None
                    for oy in range(0, 8, 2):
                        for ox in range(0, 8, 2):
                            g, spr = couvre(img, ox, oy)
                            cout = (len(spr), sum((w * h + 3) // 4 for _, _, w, h in spr))
                            if best is None or cout < best[0]: best = (cout, ox, oy, g, spr)
                    (nspr, slots), ox, oy, g, spr = best
                    gain = len(ps) - nspr
                    if gain <= 0: continue
                    tu = sum(w * h for _, _, w, h in spr)
                    cand.append((nv * gain / 256 / tu, 0x2000 | (k << 8) | a, pal, ligne, x0, y0, ox, oy, g, spr,
                                 len(ps), tu))
    cand.sort(key=lambda c: -c[0])
    mx = cfg.get('max_tuiles', 1 << 30)
    garde, tot = [], 0
    # "effets" : liste d'images d'effets à regrouper, dans l'ordre d'intérêt, "effets_max_tuiles" au plus ; affichées
    # seulement avec un Mega-CD (crs_spr.c, pre_affiche)
    te = 0
    for l in open(effets_f) if effets_f else ():
        if l.startswith('#'): continue
        num, pal = map(int, l.split()[:2])
        ps = pieces(ref, frm, num, pal)
        c = compose(ps, pcg, ligne_de, pix) if ps else None
        if c is None: continue
        img, x0, y0, ligne = c
        best = None
        for oy in range(0, 8, 2):
            for ox in range(0, 8, 2):
                g, spr = couvre(img, ox, oy)
                cout = (len(spr), sum((w * h + 3) // 4 for _, _, w, h in spr))
                if best is None or cout < best[0]: best = (cout, ox, oy, g, spr)
        _, ox, oy, g, spr = best
        tu = sum(w * h for _, _, w, h in spr)
        if te + tu > cfg['effets_max_tuiles']: break
        te += tu
        garde.append((0, num, pal, ligne, x0, y0, ox, oy, g, spr, len(ps), tu))
    for c in cand:
        if tot + c[11] > mx: continue
        garde.append(c); tot += c[11]
    variantes, sprites, data = [], [], bytearray()
    n0 = 0
    for _, num, pal, ligne, x0, y0, ox, oy, g, spr, np_, _ in sorted(garde, key=lambda c: (not c[1] & 0x2000, c[1], c[2])):   # chaînes d'abord
        variantes.append((num, pal, ligne, len(sprites), len(spr)))
        n0 += np_
        for i, j, w, h in spr:
            # position du coin haut-gauche par rapport à la position de l'objet (pixels XSP, sans miroir)
            sprites.append((x0 - ox + 8 * i, y0 - oy + 8 * j, w, h, len(data) // 32))
            data += tuiles_sprite(g, i, j, w, h)
    print('precompose_md : %d candidates, %d retenues' % (len(cand), len(garde)))
    open(os.path.join(res, 'pre_tuiles.bin'), 'wb').write(bytes(data) or b'\0' * 32)

    de = [0xFFFF] * 2048
    dch = [0xFFFF] * (256 * max(1, len(chaines)))
    for k, v in enumerate(variantes):
        if v[0] & 0x2000:
            if dch[v[0] & 0x1FFF] == 0xFFFF: dch[v[0] & 0x1FFF] = k
        elif de[v[0]] == 0xFFFF: de[v[0]] = k
    nmax = max([len(c['pieces']) for c in chaines] or [1])
    nmax = 1 << (nmax - 1).bit_length()                  # puissance de 2 : indice par décalage
    L = ['/* Généré par tools/precompose_md.py : effets pré-composés (crs_pre.c) */',
         '#ifndef CRS_PRE_MD_H', '#define CRS_PRE_MD_H', '',
         '/* variante : numéro d\'objet, palette X68000 de l\'objet, ligne de palette Mega Drive, premier sprite, nombre */',
         'typedef struct { u16 num; u8 pal, ligne; u16 spr0, nspr; } CrsPreVar;',
         '/* sprite : position Mega Drive du coin haut-gauche par rapport à l\'objet (pixels XSP + 112 / + 96), sans et avec',
         '   miroir ; taille (octet haut de size_link), mots de tuiles, première tuile dans pre_tuiles.bin, emplacements du',
         '   cache, largeur et hauteur en pixels */',
         'typedef struct { s16 dx[2], dy[2]; u16 taille, mots, tuile; u8 n, w8, h8, pad; } CrsPreSpr;',
         '#define CRS_PRE_NVAR %d' % len(variantes),
         '#define CRS_PRE_NOBJ %d      /* variantes d\'objets (effets), hors chaînes */' % sum(1 for v in variantes if not v[0] & 0x2000),
         '#define CRS_PRE_NSPR %d' % len(sprites),
         '#define CRS_PRE_NSPR_CH %d   /* dont chaînes, en tête */' % sum(v[4] for v in variantes if v[0] & 0x2000),
         '#define CRS_PRE_NTUILES %d' % (len(data) // 32), '',
         'static const u16 crs_pre_de[2048] = {']
    for k in range(0, 2048, 16):
        L.append('\t' + ', '.join('0x%04X' % v for v in de[k:k + 16]) + ',')
    L.append('};')
    # chaînes : pièces attendues par angle (vérifiées à l'affichage : sinon, affichage normal)
    L += ['/* chaînes : par type, nombre de pièces ; par type et angle, pièces attendues (écart à la première, motif) */',
          'typedef struct { s8 dx, dy; u16 motif; } CrsPreChP;',
          '#define CRS_PRE_NCH %d' % len(chaines), '#define CRS_PRE_CH_NMAX %d' % nmax,
          'static const u8 crs_pre_ch_n[%d] = { %s };' % (max(1, len(chaines)),
                                                          ', '.join(str(len(c['pieces'])) for c in chaines) or '0'),
          'static const u16 crs_pre_ch[%d] = {' % len(dch)]
    for k in range(0, len(dch), 16):
        L.append('\t' + ', '.join('0x%04X' % v for v in dch[k:k + 16]) + ',')
    L.append('};')
    L.append('static const CrsPreChP crs_pre_chp[%d] = {' % (len(dch) * nmax))
    for k, ch in enumerate(chaines):
        for a in range(256):
            ps = chaine_pieces(prog, ch, a, 0)
            ps += [(0, 0, 0xFFFF, 0)] * (nmax - len(ps))
            L.append('\t' + ' '.join('{ %d, %d, %d },' % (x, y, m) for x, y, m, _ in ps))
    if not chaines: L.append('\t{ 0, 0, 0 },')
    L.append('};')
    L.append('static const CrsPreVar crs_pre_var[%d] = {' % max(1, len(variantes)))
    L += ['\t{ %d, %d, %d, %d, %d },' % v for v in variantes] or ['\t{ 0xFFFF, 0, 0, 0, 0 },']
    L.append('};')
    L.append('static const CrsPreSpr crs_pre_spr[%d] = {' % max(1, len(sprites)))
    def ligne(sp):
        dx, dy, w, h, t = sp
        return '\t{ { %d, %d }, { %d, %d }, 0x%04X, %d, %d, %d, %d, %d, 0 },' % (
            dx + 112, 16 - dx - 8 * w + 112, dy + 96, 16 - dy - 8 * h + 96, (((w - 1) << 2) | (h - 1)) << 8,
            w * h * 16, t, (w * h + 3) // 4, 8 * w, 8 * h)
    L += [ligne(sp) for sp in sprites] or ['\t{ { 0, 0 }, { 0, 0 }, 0, 16, 0, 1, 8, 8, 0 },']
    L += ['};', '', '#endif', '']
    t = '\n'.join(L)
    h = os.path.join(src, 'crs_pre_md.h')
    if not os.path.exists(h) or open(h, encoding='utf8').read() != t:
        open(h, 'w', encoding='utf8', newline='\n').write(t)
    print('precompose_md : %d images d\'objet, %d pièces -> %d sprites, %d tuiles (%d Ko)' % (
        len(variantes), n0, len(sprites), len(data) // 32, len(data) // 1024))


main()
