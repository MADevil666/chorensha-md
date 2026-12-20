"""Lecture d'un exécutable Human68k (.X) : en-tête, sections, table de relocation.

Format de la table de relocation : suite de déplacements (mots de 16 bits) depuis la relocation
précédente, en partant du début du code. La valeur 1 annonce un déplacement sur 32 bits (mot long
qui suit). Un déplacement impair désigne une relocation sur 16 bits à (déplacement - 1).
"""
import struct


class XFile:
    def __init__(self, path):
        d = open(path, "rb").read()
        if d[:2] != b"HU":
            raise ValueError("pas un exécutable Human68k")
        (self.base, self.entry, self.text_size, self.data_size, self.bss_size,
         self.reloc_size, self.sym_size) = struct.unpack_from(">7I", d, 4)
        p = 0x40
        self.text = d[p:p + self.text_size]; p += self.text_size
        self.data = d[p:p + self.data_size]; p += self.data_size
        self.image = self.text + self.data              # adresses 0.. (base 0)
        self.reloc_raw = d[p:p + self.reloc_size]; p += self.reloc_size
        self.symbols = d[p:p + self.sym_size]
        self.bss_start = self.text_size + self.data_size
        self.end = self.bss_start + self.bss_size
        self.relocs_long, self.relocs_word = self._parse_relocs()

    def _parse_relocs(self):
        longs, words = [], []
        r = self.reloc_raw
        i, pos = 0, 0
        while i + 1 < len(r):
            v = struct.unpack_from(">H", r, i)[0]; i += 2
            if v == 1:
                v = struct.unpack_from(">I", r, i)[0]; i += 4
            if v & 1:
                pos += v - 1
                words.append(pos)
            else:
                pos += v
                longs.append(pos)
        return longs, words

    def u8(self, a):
        return self.image[a]

    def u16(self, a):
        return struct.unpack_from(">H", self.image, a)[0]

    def u32(self, a):
        return struct.unpack_from(">I", self.image, a)[0]

    def section(self, a):
        if a < self.text_size:
            return "text"
        if a < self.bss_start:
            return "data"
        if a < self.end:
            return "bss"
        return None


if __name__ == "__main__":
    import sys
    x = XFile(sys.argv[1])
    print(f"code {x.text_size:#x}, données {x.data_size:#x}, bss {x.bss_size:#x}, entrée {x.entry:#x}")
    print(f"relocations : {len(x.relocs_long)} longues, {len(x.relocs_word)} courtes")
    bad = [a for a in x.relocs_long if not (0 <= x.u32(a) <= x.end)]
    print(f"relocations pointant hors du programme : {len(bad)}", [hex(a) for a in bad[:5]])
    secs = {}
    for a in x.relocs_long:
        s = (x.section(a), x.section(x.u32(a)))
        secs[s] = secs.get(s, 0) + 1
    print("emplacement -> cible :", secs)
