"""Exporte les ressources du prototype Mega Drive (format attendu par rescomp de SGDK).

Usage : python -I md_export.py <XSP_DAT> <dossier_res> [palettes.json] [palette_decor.pal] [palette_sprites.pal]

Produit dans <dossier_res> :
  bg_chips.png   : les 256 blocs de décor 32x32 (map.chp), 8 par rangée -> IMAGE (tuiles + table)
                   (PNG 8 bits : bits 4-5 = n° de palette MD)
  map_bg0.bin    : carte de blocs de la couche BG0 (8 x 1024 octets) -> plan A
  map_bg1.bin    : carte de blocs de la couche BG1 -> plan B
  player.png     : vaisseau, 8 images 16x48 en ligne (PNG indexé 16 couleurs)
  rapport_md.txt : statistiques de réduction des couleurs

Couleurs : la Mega Drive a 4 palettes de 16 couleurs (9 bits : 3 bits par composante).
Répartition retenue pour le prototype : PAL0 et PAL1 = décor (les 2 couches partagent les 2 palettes),
PAL2 = vaisseau du joueur, PAL3 = libre (ennemis plus tard).
Le décor X68000 utilise jusqu'à 9 palettes : on regroupe les tuiles en 2 palettes optimisées
(algorithme de type k-moyennes : affecter chaque tuile à la palette qui la rend le mieux,
recalculer les 15 couleurs de chaque palette, répéter).
"""
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from x68gfx import decode_cells8, decode_pcg16, load_frm, load_pal, load_ref, object_frames  # noqa: E402

# niveaux de sortie réels du VDP Mega Drive pour une composante de 3 bits (approximation courante)
MD_LEVELS = np.array([0, 52, 87, 116, 144, 172, 206, 255])


def to_md(rgb):
    """RGB 8 bits -> composantes MD 0..7 (arrondi au plus proche niveau réel)."""
    rgb = np.asarray(rgb, dtype=np.int32)
    return np.abs(rgb[..., None] - MD_LEVELS).argmin(axis=-1)


def md_rgb(c):
    return MD_LEVELS[np.asarray(c)]


# ------------------------------------------------------------------ décor
def render_layer_md(xsp_dir, layer, pal):
    """Rend une couche en tableau (H, W) de couleurs MD codées r*64+g*8+b, -1 = transparent."""
    chp = open(os.path.join(xsp_dir, "map.chp"), "rb").read()
    cells = decode_cells8(open(os.path.join(xsp_dir, "bg_pcg.sp"), "rb").read())
    attrs = np.frombuffer(chp[8:8 + 256 * 32], dtype=">u2").reshape(256, 4, 4)
    m = open(os.path.join(xsp_dir, "map." + layer), "rb").read()
    mw = int.from_bytes(m[8:12], "big")
    mh = int.from_bytes(m[12:16], "big")
    idx = np.frombuffer(m[16:16 + mw * mh], dtype=np.uint8).reshape(mh, mw)

    pal_md = to_md(np.array(pal))                      # (256, 3)
    code = pal_md[:, 0] * 64 + pal_md[:, 1] * 8 + pal_md[:, 2]
    chips = np.full((256, 32, 32), -1, dtype=np.int16)
    for c in range(256):
        for r in range(4):
            for k in range(4):
                a = int(attrs[c, r, k])
                px = cells[a & 0xFF]
                if a & 0x4000:
                    px = px[:, ::-1]
                if a & 0x8000:
                    px = px[::-1, :]
                p = (a >> 8) & 15
                blk = np.where(px == 0, -1, code[p * 16 + px.astype(np.int32)])
                chips[c, r * 8:r * 8 + 8, k * 8:k * 8 + 8] = blk
    big = chips[idx]                                    # (mh, mw, 32, 32)
    return big.transpose(0, 2, 1, 3).reshape(mh * 32, mw * 32)


def render_chips_md(xsp_dir, pal):
    """Les 256 blocs de map.chp rendus en couleurs MD codées, 8 blocs par rangée : (1024, 256)."""
    chp = open(os.path.join(xsp_dir, "map.chp"), "rb").read()
    cells = decode_cells8(open(os.path.join(xsp_dir, "bg_pcg.sp"), "rb").read())
    attrs = np.frombuffer(chp[8:8 + 256 * 32], dtype=">u2").reshape(256, 4, 4)
    pal_md = to_md(np.array(pal))
    code = pal_md[:, 0] * 64 + pal_md[:, 1] * 8 + pal_md[:, 2]
    out = np.full((32 * 32, 8 * 32), -1, dtype=np.int16)
    for c in range(256):
        y0, x0 = (c >> 3) * 32, (c & 7) * 32
        for r in range(4):
            for k in range(4):
                a = int(attrs[c, r, k])
                px = cells[a & 0xFF]
                if a & 0x4000:
                    px = px[:, ::-1]
                if a & 0x8000:
                    px = px[::-1, :]
                p = (a >> 8) & 15
                out[y0 + r * 8:y0 + r * 8 + 8, x0 + k * 8:x0 + k * 8 + 8] = \
                    np.where(px == 0, -1, code[p * 16 + px.astype(np.int32)])
    return out


def split_tiles(img):
    h, w = img.shape
    return img.reshape(h // 8, 8, w // 8, 8).transpose(0, 2, 1, 3).reshape(-1, 64)


def code_to_rgb(codes):
    codes = np.asarray(codes)
    return np.stack([codes // 64, codes // 8 % 8, codes % 8], axis=-1)


def tile_error(tile_codes, counts, palette):
    """Erreur (somme des distances²) pour rendre une tuile avec une palette (tableau de codes)."""
    t = code_to_rgb(tile_codes).astype(np.int32)
    p = code_to_rgb(palette).astype(np.int32)
    d = ((t[:, None, :] - p[None, :, :]) ** 2).sum(-1)
    return float((d.min(1) * counts).sum())


def kmeans_colors(colors, weights, k, iters=20):
    """Réduit un ensemble pondéré de couleurs MD à k couleurs (k-moyennes dans l'espace 0..7)."""
    if len(colors) <= k:
        return list(colors)
    pts = code_to_rgb(colors).astype(np.float64)
    w = np.asarray(weights, dtype=np.float64)
    order = np.argsort(-w)
    cent = pts[order[:k]].copy()                         # départ : les k couleurs les plus fréquentes
    for _ in range(iters):
        d = ((pts[:, None, :] - cent[None]) ** 2).sum(-1)
        lab = d.argmin(1)
        for j in range(k):
            m = lab == j
            if m.any():
                cent[j] = (pts[m] * w[m, None]).sum(0) / w[m].sum()
    cent = np.clip(np.rint(cent), 0, 7).astype(np.int32)
    out = sorted({int(c[0] * 64 + c[1] * 8 + c[2]) for c in cent})
    return out


def build_bg_palettes(layers, npal=2, iters=8):
    """Regroupe les tuiles (toutes couches confondues) en npal palettes de 15 couleurs."""
    tiles = np.concatenate([split_tiles(l) for l in layers])
    uniq, inv, cnt = np.unique(tiles, axis=0, return_inverse=True, return_counts=True)
    inv = inv.reshape(-1)
    tile_cols = []
    for t in uniq:
        c, n = np.unique(t[t >= 0], return_counts=True)
        tile_cols.append((c, n))
    # couleurs globales pondérées
    allc, alln = np.unique(tiles[tiles >= 0], return_counts=True)
    # initialisation : on coupe selon la luminosité moyenne des tuiles
    lum = np.array([code_to_rgb(c).sum(1).mean() if len(c) else 0 for c, _ in tile_cols])
    assign = (lum > np.median(lum)).astype(int) if npal == 2 else np.zeros(len(uniq), int)
    pals = []
    for it in range(iters):
        pals = []
        for p in range(npal):
            sel = [i for i in range(len(uniq)) if assign[i] == p]
            acc = {}
            for i in sel:
                c, n = tile_cols[i]
                for cc, nn in zip(c, n):
                    acc[int(cc)] = acc.get(int(cc), 0) + int(nn) * int(cnt[i])
            if not acc:
                acc = {int(c): int(n) for c, n in zip(allc, alln)}
            pals.append(kmeans_colors(list(acc), list(acc.values()), 15))
        new = np.array([min(range(npal), key=lambda p: tile_error(c, n, pals[p])) if len(c) else 0
                        for c, n in tile_cols])
        changed = int((new != assign).sum())
        assign = new
        if changed == 0:
            break
    total_err = sum(tile_error(c, n, pals[assign[i]]) * cnt[i] for i, (c, n) in enumerate(tile_cols) if len(c))
    npx = int((tiles >= 0).sum())
    return pals, uniq, inv, assign, total_err / max(1, npx)


def remap_layer(layer, pals, uniq_index):
    """Convertit une couche en image 8 bits : (palette << 4) | index couleur (0 = transparent)."""
    tiles = split_tiles(layer)
    out = np.zeros_like(tiles, dtype=np.uint8)
    pal_rgb = [code_to_rgb(p).astype(np.int32) for p in pals]
    for i, t in enumerate(tiles):
        p = uniq_index(t)
        m = t >= 0
        if m.any():
            d = ((code_to_rgb(t[m]).astype(np.int32)[:, None, :] - pal_rgb[p][None]) ** 2).sum(-1)
            out[i, m] = d.argmin(1) + 1
        out[i] |= np.uint8(int(p) << 4)
    h, w = layer.shape
    return out.reshape(h // 8, w // 8, 8, 8).transpose(0, 2, 1, 3).reshape(h, w)


def png_palette(pals_rows):
    """Palette PNG 256 entrées : ligne r = palette MD r (index 0 transparent / couleur de fond)."""
    flat = []
    for r in range(16):
        row = pals_rows[r] if r < len(pals_rows) else []
        for i in range(16):
            if 1 <= i <= len(row):
                flat += [int(v) for v in md_rgb(code_to_rgb(row[i - 1]))]
            else:
                flat += [0, 0, 0]
    return flat


def save_indexed(arr, path, flat_pal):
    im = Image.fromarray(arr.astype(np.uint8), "P")
    im.putpalette(flat_pal)
    im.save(path, transparency=0)


# ------------------------------------------------------------------ sprites
def export_player(xsp_dir, out, pal, p_idx, frames_wanted):
    pats = decode_pcg16(open(os.path.join(xsp_dir, "player.xsp"), "rb").read())
    frames = object_frames(load_ref(os.path.join(xsp_dir, "player.ref")), load_frm(os.path.join(xsp_dir, "player.frm")))
    # cadre commun aligné sur 8 px, origine (0,0) de l'objet = centre du vaisseau
    x0, y0, w, h = -8, -24, 16, 48
    sheet = np.zeros((h, w * len(frames_wanted)), dtype=np.uint8)
    for k, f in enumerate(frames_wanted):
        for x, y, pt, rv in reversed(frames[f]):
            px = pats[pt]
            if rv & 0x4000:
                px = px[:, ::-1]
            if rv & 0x8000:
                px = px[::-1, :]
            tx, ty = x - 8 - x0 + k * w, y - 8 - y0
            dst = sheet[ty:ty + 16, tx:tx + 16]
            np.copyto(dst, px, where=px != 0)
    colors = to_md(np.array(pal[p_idx * 16:p_idx * 16 + 16]))
    flat = []
    for c in colors:
        flat += [int(v) for v in MD_LEVELS[c]]
    im = Image.fromarray(sheet, "P")
    im.putpalette(flat + [0] * (768 - len(flat)))
    im.save(os.path.join(out, "player.png"), transparency=0)
    return {"origine_dans_cadre": [-x0, -y0], "cadre": [w, h], "images": frames_wanted}


def main(xsp_dir, out, pal_json=None, bg_pal=None, spr_pal=None):
    """Sur X68000, le décor n'est PAS dessiné avec les couches de tuiles BG (éteintes en jeu) mais
    dans le plan graphique 256 couleurs, qui a sa propre palette (0xE82000) : les fichiers bg_*.pal.
    bg_pal  : palette du plan graphique pour le niveau voulu (ex. bg_fb_nw.pal pour le niveau 1,
              ou palette relevée en mémoire par tools/mame/dump_vram.lua).
    spr_pal : palette sprites relevée en mémoire (sinon SZ_PALET.pal)."""
    os.makedirs(out, exist_ok=True)
    rapport = []
    bg_pal_path = bg_pal if bg_pal and os.path.exists(bg_pal) else os.path.join(xsp_dir, "bg_fb_nw.pal")
    bgpal = load_pal(bg_pal_path)
    rapport.append(f"palette du décor : {bg_pal_path}")
    layers = [render_layer_md(xsp_dir, "bg0", bgpal), render_layer_md(xsp_dir, "bg1", bgpal)]
    ncol = len(np.unique(np.concatenate([l[l >= 0] for l in layers])))
    rapport.append(f"décor : {ncol} couleurs distinctes après passage en 9 bits")
    pals, uniq, inv, assign, err = build_bg_palettes(layers)
    rapport.append(f"décor : {len(uniq)} tuiles 8x8 distinctes, réparties en 2 palettes "
                   f"({int((assign == 0).sum())} / {int((assign == 1).sum())}), erreur moyenne {err:.3f} (échelle 0..7)")
    lookup = {t.tobytes(): assign[i] for i, t in enumerate(uniq)}
    uidx = lambda t: lookup[t.tobytes()]  # noqa: E731
    flat = png_palette(pals)
    # Comme sur X68000, le décor est reconstruit à l'exécution à partir des blocs de 32x32 (map.chp)
    # et des cartes de blocs (map.bg0 / map.bg1) par le moteur de défilement porté de SZ2.X.
    # bg_chips.png : les 256 blocs, 8 par rangée (bloc n = rangée n >> 3, colonne n & 7).
    chips = render_chips_md(xsp_dir, bgpal)
    sheet = remap_layer(chips, pals, uidx)
    save_indexed(sheet, os.path.join(out, "bg_chips.png"), flat)
    ntiles = len(np.unique(split_tiles(sheet), axis=0))
    rapport.append(f"décor : 256 blocs de 32x32, {ntiles} tuiles distinctes (avant élimination des miroirs par rescomp)")
    for layer in ("bg0", "bg1"):
        m = open(os.path.join(xsp_dir, "map." + layer), "rb").read()
        open(os.path.join(out, f"map_{layer}.bin"), "wb").write(m[16:16 + 8 * 1024])
    for old in ("bg_a.png", "bg_b.png", "bg_tiles.png"):       # anciennes cartes pré-calculées
        p = os.path.join(out, old)
        if os.path.exists(p):
            os.remove(p)
    for p, row in enumerate(pals):
        rapport.append(f"PAL{p} : " + " ".join(f"{c:03o}" for c in row))

    spr_pal_path = spr_pal if spr_pal and os.path.exists(spr_pal) else os.path.join(xsp_dir, "SZ_PALET.pal")
    spal = load_pal(spr_pal_path)
    rapport.append(f"palette des sprites : {spr_pal_path}")
    p_idx = 9
    if pal_json and os.path.exists(pal_json):
        p_idx = json.load(open(pal_json, encoding="utf-8")).get("player", 9)
    meta = export_player(xsp_dir, out, spal, p_idx, list(range(8)))
    rapport.append(f"vaisseau : palette X68000 {p_idx}, {meta}")
    with open(os.path.join(out, "rapport_md.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(rapport) + "\n")
    print("\n".join(rapport))


if __name__ == "__main__":
    main(*sys.argv[1:6])
