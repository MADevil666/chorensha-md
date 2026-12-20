"""Convertit les ressources graphiques XSP de Cho Ren Sha 68k en PNG.

Usage : python -I convert_sprites.py <XSP_DAT> <dossier_sortie> [palettes.json]

Sorties :
  palettes/<nom>.png         nuancier 16x16 de chaque fichier .pal
  objets/<obj>.png           planche de toutes les images d'animation (PNG indexé 16 couleurs,
                             index d'origine conservés, index 0 transparent)
  objets/<obj>.json          métadonnées : boîte englobante, morceaux 16x16 de chaque image
  motifs/<fichier>.png       motifs 16x16 bruts de chaque .sp/.xsp/.pcg (PNG indexé)
  sondes/palettes_N.png      chaque objet affiché sous les palettes 1 à 15 (pour choisir la bonne)
  decor/                     cellules 8x8, blocs 32x32 et carte complète (bg0, bg1)

palettes.json (facultatif) : {"obj205": 3, ...} palette (1..15) à utiliser par objet/fichier.
"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from x68gfx import (decode_cells8, decode_pcg16, load_frm, load_pal, load_ref,  # noqa: E402
                    object_frames)

DEFAULT_PAL = 1
FOND = (48, 48, 56)


def sub_palette(pal, p):
    return pal[p * 16:p * 16 + 16]


def indexed(w, h, colors16):
    im = Image.new("P", (w, h), 0)
    flat = []
    for c in colors16:
        flat += list(c)
    im.putpalette(flat + [0] * (768 - len(flat)))
    im.info["transparency"] = 0
    return im


def blit_pattern(canvas, px, x0, y0, hflip=False, vflip=False):
    """Dessine un motif (tableau numpy) dans un canevas numpy d'index ; l'index 0 est transparent."""
    if hflip:
        px = px[:, ::-1]
    if vflip:
        px = px[::-1, :]
    h, w = canvas.shape
    n = px.shape[0]
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(w, x0 + n), min(h, y0 + n)
    if cx0 >= cx1 or cy0 >= cy1:
        return
    src = px[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
    dst = canvas[cy0:cy1, cx0:cx1]
    np.copyto(dst, src, where=src != 0)


def to_indexed(canvas, colors16):
    im = indexed(canvas.shape[1], canvas.shape[0], colors16)
    im.frombytes(np.ascontiguousarray(canvas).tobytes())
    return im


def frames_bbox(frames):
    xs0 = [x - 8 for f in frames for x, y, pt, rv in f]
    ys0 = [y - 8 for f in frames for x, y, pt, rv in f]
    if not xs0:
        return 0, 0, 16, 16
    return min(xs0), min(ys0), max(xs0) + 16, max(ys0) + 16


def render_frame(frame, pats, bbox, colors16):
    x0, y0, x1, y1 = bbox
    canvas = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
    # Hypothèse (à confirmer sur émulateur) : sur X68000 le sprite de plus petit numéro passe devant,
    # donc le premier morceau de la liste est devant -> on dessine du dernier au premier
    for x, y, pt, rv in reversed(frame):  # (x, y) = centre du sprite 16x16
        if pt < len(pats):
            blit_pattern(canvas, pats[pt], x - 8 - x0, y - 8 - y0, bool(rv & 0x4000), bool(rv & 0x8000))
    return to_indexed(canvas, colors16)


def sheet(images, cols, colors16, pad=2):
    if not images:
        return None
    w = max(i.width for i in images) + pad
    h = max(i.height for i in images) + pad
    rows = (len(images) + cols - 1) // cols
    out = indexed(cols * w, rows * h, colors16)
    for k, i in enumerate(images):
        out.paste(i, ((k % cols) * w, (k // cols) * h))
    return out


def save_palettes(xsp_dir, out):
    os.makedirs(out, exist_ok=True)
    for f in sorted(glob.glob(os.path.join(xsp_dir, "*.pal"))):
        pal = load_pal(f)
        im = Image.new("RGB", (16 * 16, 16 * 16))
        d = ImageDraw.Draw(im)
        for i, c in enumerate(pal):
            d.rectangle([(i % 16) * 16, (i // 16) * 16, (i % 16) * 16 + 15, (i // 16) * 16 + 15], fill=c)
        im.save(os.path.join(out, os.path.splitext(os.path.basename(f))[0] + ".png"))


def convert_objects(xsp_dir, out, pal, pal_map):
    os.makedirs(os.path.join(out, "objets"), exist_ok=True)
    os.makedirs(os.path.join(out, "sondes"), exist_ok=True)
    probes = []
    report = []
    for ref_path in sorted(glob.glob(os.path.join(xsp_dir, "*.ref"))):
        base = os.path.splitext(ref_path)[0]
        name = os.path.basename(base)
        xsp = base + ".xsp"
        frm = base + ".frm"
        if not (os.path.exists(xsp) and os.path.exists(frm)):
            report.append(f"{name}: pas de .xsp associé (motifs pris dans une autre banque), ignoré")
            continue
        pats = decode_pcg16(open(xsp, "rb").read())
        frames = object_frames(load_ref(ref_path), load_frm(frm))
        bbox = frames_bbox(frames)
        p = pal_map.get(name.lower(), DEFAULT_PAL)
        colors = sub_palette(pal, p)
        imgs = [render_frame(f, pats, bbox, colors) for f in frames]
        cols = max(1, min(len(imgs), 512 // max(1, imgs[0].width + 2)))
        sheet(imgs, cols, colors).save(os.path.join(out, "objets", name + ".png"))
        meta = {
            "source": os.path.basename(xsp),
            "palette": p,
            "palette_confirmee": name.lower() in pal_map,
            "bbox": {"x": bbox[0], "y": bbox[1], "w": bbox[2] - bbox[0], "h": bbox[3] - bbox[1]},
            "nb_motifs": len(pats),
            "images": [[{"x": x, "y": y, "motif": pt, "miroir_h": bool(rv & 0x4000),
                         "miroir_v": bool(rv & 0x8000)} for x, y, pt, rv in f] for f in frames],
        }
        with open(os.path.join(out, "objets", name + ".json"), "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=1, ensure_ascii=False)
        # sonde : l'image d'animation la plus fournie, sous chaque palette 1..15
        best = max(frames, key=len) if frames else []
        probes.append((name, render_frame(best, pats, bbox, sub_palette(pal, 1)), [sub_palette(pal, q) for q in range(16)]))
        report.append(f"{name}: {len(frames)} images, {len(pats)} motifs, palette {p}")
    # planches de sondes, par paquets de 8 objets
    for k in range(0, len(probes), 8):
        chunk = probes[k:k + 8]
        cw = max(min(i.width, 96) for _, i, _ in chunk) + 4
        rh = [min(i.height, 96) + 14 for _, i, _ in chunk]
        im = Image.new("RGB", (90 + 15 * cw, sum(rh) + 14), FOND)
        d = ImageDraw.Draw(im)
        for q in range(1, 16):
            d.text((90 + (q - 1) * cw, 1), f"p{q}", fill=(255, 255, 0))
        y = 14
        for (name, img, pals), h in zip(chunk, rh):
            d.text((2, y + 2), name, fill=(255, 255, 255))
            for q in range(1, 16):
                tile = img.crop((0, 0, min(img.width, 96), min(img.height, 96)))
                tile.putpalette([v for c in pals[q] for v in c] + [0] * (768 - 48))
                rgba = tile.convert("RGBA")
                im.paste(rgba, (90 + (q - 1) * cw, y + 12), rgba)
            y += h
        im = im.resize((im.width * 2, im.height * 2), Image.NEAREST)
        im.save(os.path.join(out, "sondes", f"palettes_{k // 8 + 1}.png"))
    return report


def convert_patterns(xsp_dir, out, pal, pal_map):
    os.makedirs(os.path.join(out, "motifs"), exist_ok=True)
    files = []
    for ext in ("*.sp", "*.xsp", "*.pcg"):
        files += glob.glob(os.path.join(xsp_dir, ext))
    for f in sorted(files):
        name = os.path.basename(f)
        pats = decode_pcg16(open(f, "rb").read())
        if len(pats) == 0:
            continue
        p = pal_map.get(os.path.splitext(name)[0].lower(), DEFAULT_PAL)
        colors = sub_palette(pal, p)
        imgs = [to_indexed(px, colors) for px in pats]
        sheet(imgs, 16, colors, pad=1).save(os.path.join(out, "motifs", name.replace(".", "_") + ".png"))


def convert_background(xsp_dir, out, bg_pal_name="bg_st0.pal"):
    out = os.path.join(out, "decor")
    os.makedirs(out, exist_ok=True)
    pcg_path = os.path.join(xsp_dir, "bg_pcg.sp")
    chp_path = os.path.join(xsp_dir, "map.chp")
    if not (os.path.exists(pcg_path) and os.path.exists(chp_path)):
        return ["décor : fichiers absents"]
    pal = load_pal(os.path.join(xsp_dir, bg_pal_name))
    cells = decode_cells8(open(pcg_path, "rb").read())
    chp = open(chp_path, "rb").read()
    cw = int.from_bytes(chp[0:4], "big") or 4
    ch = int.from_bytes(chp[4:8], "big") or 4
    nchips = (len(chp) - 8) // (cw * ch * 2)

    # table RGBA des 256 couleurs ; l'index 0 de chaque palette est transparent
    lut = np.array([c + (0 if i % 16 == 0 else 255,) for i, c in enumerate(pal)], dtype=np.uint8)

    def cell_rgba(attr):
        n, p = attr & 0xFF, (attr >> 8) & 15
        px = cells[n] if n < len(cells) else np.zeros((8, 8), np.uint8)
        if attr & 0x4000:
            px = px[:, ::-1]
        if attr & 0x8000:
            px = px[::-1, :]
        return lut[px.astype(np.int32) + p * 16 * (px != 0)]

    def cell_img(attr):
        return Image.fromarray(cell_rgba(attr), "RGBA")

    attrs = np.frombuffer(chp[8:8 + nchips * cw * ch * 2], dtype=">u2").reshape(nchips, ch, cw)
    chip_arr = np.zeros((nchips, ch * 8, cw * 8, 4), dtype=np.uint8)
    for c in range(nchips):
        for r in range(ch):
            for k in range(cw):
                chip_arr[c, r * 8:r * 8 + 8, k * 8:k * 8 + 8] = cell_rgba(int(attrs[c, r, k]))
    chips = [Image.fromarray(a, "RGBA") for a in chip_arr]

    # planche des cellules 8x8 sous la palette 1 et planche des blocs
    cs = Image.new("RGBA", (16 * 9, ((len(cells) + 15) // 16) * 9), FOND + (255,))
    for k in range(len(cells)):
        i = cell_img(0x100 | k)
        cs.paste(i, ((k % 16) * 9, (k // 16) * 9), i)
    cs.resize((cs.width * 2, cs.height * 2), Image.NEAREST).save(os.path.join(out, "cellules_8x8.png"))
    bs = Image.new("RGBA", (16 * (cw * 8 + 1), ((nchips + 15) // 16) * (ch * 8 + 1)), FOND + (255,))
    for k, i in enumerate(chips):
        bs.paste(i, ((k % 16) * (cw * 8 + 1), (k // 16) * (ch * 8 + 1)), i)
    bs.save(os.path.join(out, "blocs_32x32.png"))

    report = [f"décor : {len(cells)} cellules 8x8, {nchips} blocs {cw * 8}x{ch * 8}, palette {bg_pal_name}"]
    layers = {}
    for layer in ("bg0", "bg1"):
        p = os.path.join(xsp_dir, "map." + layer)
        if not os.path.exists(p):
            continue
        m = open(p, "rb").read()
        mw = int.from_bytes(m[8:12], "big")
        mh = int.from_bytes(m[12:16], "big")
        idx = np.frombuffer(m[16:16 + mw * mh], dtype=np.uint8).reshape(mh, mw)
        big = chip_arr[np.minimum(idx, nchips - 1)]            # (mh, mw, 32, 32, 4)
        big = big.transpose(0, 2, 1, 3, 4).reshape(mh * ch * 8, mw * cw * 8, 4)
        im = Image.fromarray(np.ascontiguousarray(big), "RGBA")
        layers[layer] = im
        report.append(f"carte {layer} : {mw}x{mh} blocs = {im.width}x{im.height} pixels")
    # découpe en bandes de 2048 px de haut (le jeu défile vers le haut : bande 1 = bas de la carte)
    for name, im in list(layers.items()) + ([("composite", None)] if len(layers) == 2 else []):
        if name == "composite":
            im = Image.new("RGBA", layers["bg0"].size, (0, 0, 0, 255))
            im.alpha_composite(layers["bg1"])
            im.alpha_composite(layers["bg0"])
        os.makedirs(os.path.join(out, name), exist_ok=True)
        H = im.height
        for k, top in enumerate(range(H - 2048, -1, -2048)):
            im.crop((0, top, im.width, top + 2048)).save(os.path.join(out, name, f"bande_{k + 1:02d}.png"))
    return report


def main():
    xsp_dir, out = sys.argv[1], sys.argv[2]
    pal_map = {}
    if len(sys.argv) > 3 and os.path.exists(sys.argv[3]):
        pal_map = {k.lower(): v for k, v in json.load(open(sys.argv[3], encoding="utf-8")).items() if not k.startswith("_")}
    pal = load_pal(os.path.join(xsp_dir, "SZ_PALET.pal") if os.path.exists(os.path.join(xsp_dir, "SZ_PALET.pal"))
                   else os.path.join(xsp_dir, "sz_palet.pal"))
    save_palettes(xsp_dir, os.path.join(out, "palettes"))
    report = convert_objects(xsp_dir, out, pal, pal_map)
    convert_patterns(xsp_dir, out, pal, pal_map)
    report += convert_background(xsp_dir, out)
    with open(os.path.join(out, "rapport.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(report) + "\n")
    print("\n".join(report))


if __name__ == "__main__":
    main()
