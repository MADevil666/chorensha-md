"""variantes.py ROM : à côté de ROM, deux variantes qui demandent à la cartouche son propre Mega-CD. Seuls l'en-tête et sa
somme de contrôle changent (même méthode que le portage de Kotsujin).
_everdrive_pro.bin : lettre C (CD-ROM) dans la liste des périphériques, en $190 ; Mega EverDrive Pro, firmware 4.12 ou plus.
_megasd.zip : « SEGA MEGASD » en $100, avec un .cue et une piste audio muette (méthode de GamingMackie, essayée sur son
MegaSD avec Kotsujin)."""
import struct
import sys
import zipfile


def somme(d):
    d[0x18E:0x190] = struct.pack(">H", sum(struct.unpack(f">{(len(d) - 512) // 2}H", d[512:])) & 0xFFFF)
    return bytes(d)


f = sys.argv[1]
rom = open(f, "rb").read()
base = f[:-4]
assert rom[0x100:0x110] == b"SEGA MEGA DRIVE " and rom[0x190:0x1A0] == b"JD".ljust(16), "en-tête inattendu"
e = bytearray(rom)
e[0x190:0x1A0] = b"JDC".ljust(16)
open(base + "_everdrive_pro.bin", "wb").write(somme(e))
m = bytearray(rom)
m[0x100:0x110] = b"SEGA MEGASD".ljust(16)
n = "ChoRenSha_MegaSD"
with zipfile.ZipFile(base + "_megasd.zip", "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr(f"{n}/{n}.md", somme(m))
    z.writestr(f"{n}/{n}.bin", bytes(882000))           # 5 secondes de silence
    z.writestr(f"{n}/{n}.cue", f'FILE "{n}.bin" BINARY\r\n  TRACK 01 AUDIO\r\n    INDEX 01 00:00:00\r\n')
