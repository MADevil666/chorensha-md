"""Extrait le contenu d'une image disquette X68000 (.xdf, 2HD FAT12 Human68k).

Usage : python -I xdf_extract.py <image.xdf> <dossier_sortie>

Format 2HD : secteurs de 1024 octets, 1 secteur/cluster, BPB lu dans le secteur
de boot. Les noms Human68k peuvent avoir 10 caractères supplémentaires stockés
dans les octets 12..21 de l'entrée de répertoire (en Shift-JIS).
"""
import os
import sys


def le16(b, o):
    return b[o] | (b[o + 1] << 8)


def main(img_path, out_dir):
    d = open(img_path, "rb").read()
    bps = le16(d, 0x0B)
    spc = d[0x0D]
    reserved = le16(d, 0x0E)
    nfats = d[0x10]
    root_entries = le16(d, 0x11)
    spf = le16(d, 0x16)

    fat_off = reserved * bps
    fat = d[fat_off:fat_off + spf * bps]
    root_off = (reserved + nfats * spf) * bps
    data_off = root_off + root_entries * 32
    clus_size = spc * bps

    def fat_next(c):
        o = c * 3 // 2
        v = fat[o] | (fat[o + 1] << 8)
        return (v >> 4) if (c & 1) else (v & 0xFFF)

    def chain(c):
        seen = set()
        while 2 <= c < 0xFF8 and c not in seen:
            seen.add(c)
            yield c
            c = fat_next(c)

    def read_chain(c, size=None):
        buf = b"".join(d[data_off + (x - 2) * clus_size:data_off + (x - 1) * clus_size] for x in chain(c))
        return buf if size is None else buf[:size]

    def name_of(e):
        base = e[0:8]
        ext_name = e[12:22].split(b"\x00")[0]  # extension de nom Human68k
        base = (base.rstrip(b" ") + ext_name) if ext_name else base.rstrip(b" ")
        ext = e[8:11].rstrip(b" ")
        n = base + (b"." + ext if ext else b"")
        if n[0] == 0x05:
            n = b"\xe5" + n[1:]
        return n.decode("cp932", errors="replace")

    listing = []

    def walk(raw, path):
        for i in range(0, len(raw), 32):
            e = raw[i:i + 32]
            if e[0] == 0:
                break
            if e[0] == 0xE5 or e[11] & 0x08:  # supprimé ou étiquette de volume
                continue
            name = name_of(e)
            if name in (".", ".."):
                continue
            attr, clus, size = e[11], le16(e, 26), int.from_bytes(e[28:32], "little")
            full = os.path.join(path, name)
            if attr & 0x10:
                os.makedirs(full, exist_ok=True)
                listing.append((os.path.relpath(full, out_dir) + os.sep, 0))
                walk(read_chain(clus), full)
            else:
                with open(full, "wb") as f:
                    f.write(read_chain(clus, size))
                listing.append((os.path.relpath(full, out_dir), size))

    os.makedirs(out_dir, exist_ok=True)
    walk(d[root_off:data_off], out_dir)
    for n, s in listing:
        print(f"{s:>9}  {n}")
    print(f"{sum(1 for n, s in listing if not n.endswith(os.sep))} fichiers extraits")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
