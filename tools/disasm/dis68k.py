"""Désassembleur récursif pour exécutables Human68k (.X) - Cho Ren Sha 68k (SZ2.X).

Usage : outils_dev\\venv\\Scripts\\python.exe -I dis68k.py <SZ2.X> <dossier_sortie> [noms.json]

Méthode :
  1. décodage sûr depuis le point d'entrée en suivant sauts et appels ;
  2. essais sur les cibles des pointeurs relogés vers le code (tables de fonctions, adresses chargées
     par lea/move/pea) : un essai n'est retenu que si TOUT le code atteint depuis lui se décode
     sans instruction invalide ni chevauchement avec du code déjà connu ;
  3. tables de saut (switch du C) : jmp d(pc,Dn) précédé de move.w d(pc,Dn),Dn.
Les appels Human68k (lignes F $FFxx = DOS, trap #15 = IOCS, trap #4 = pilote son MCDRV) sont nommés.

Sorties : sz2.s (listing commenté), fonctions.txt, appels_systeme.txt, chaines.txt, base.json
noms.json (facultatif) : {"F_0398fc": "demarrage", ...} pour renommer étiquettes et ajouter des notes.
"""
import collections
import json
import os
import re
import struct
import sys

import capstone
from capstone import m68k as M

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xfile import XFile  # noqa: E402
from human68k import DOS_CALLS, DOS_NORETURN, IOCS_CALLS  # noqa: E402

CS = capstone.Cs(capstone.CS_ARCH_M68K, capstone.CS_MODE_M68K_000)
CS.detail = True

STOP = {"rts", "rte", "rtr", "bra", "jmp", "illegal"}
HEX = re.compile(r"\$([0-9a-f]+)")

# zones matérielles du X68000 (adresses absolues non relogées)
HW = [
    (0xC00000, 0xDFFFFF, "VRAM graphique"), (0xE00000, 0xE7FFFF, "VRAM texte"),
    (0xE80000, 0xE8002F, "CRTC"), (0xE82000, 0xE821FF, "palette graphique"),
    (0xE82200, 0xE823FF, "palette texte/sprites"), (0xE82400, 0xE826FF, "contrôleur vidéo"),
    (0xE84000, 0xE840FF, "DMAC"), (0xE88000, 0xE8803F, "MFP"), (0xE8A000, 0xE8A01F, "RTC"),
    (0xE90000, 0xE90003, "OPM"), (0xE92000, 0xE92003, "ADPCM"), (0xE94000, 0xE94003, "FDC"),
    (0xE9A000, 0xE9A007, "PPI (manettes)"), (0xEB0000, 0xEB03FF, "registres sprites"),
    (0xEB0800, 0xEB0811, "registres BG/sprites"), (0xEB8000, 0xEBBFFF, "PCG"),
    (0xEBC000, 0xEBFFFF, "PCG / pages BG"),
]
HWRE = re.compile(r"\$(e[0-9a-f]{5}|c[0-9a-f]{5}|d[0-9a-f]{5})\b")


def hw_name_in(ops):
    for m in HWRE.finditer(ops):
        v = int(m.group(1), 16)
        for lo, hi, n in HW:
            if lo <= v <= hi:
                return f"[{n} ${v:06x}]"
    return None


class Insn:
    __slots__ = ("addr", "size", "mnem", "ops", "flow", "targets", "calls", "refs", "comment", "jtable")

    def __init__(self, addr, size, mnem, ops):
        self.addr, self.size, self.mnem, self.ops = addr, size, mnem, ops
        self.flow = True          # continue à l'instruction suivante
        self.targets = []         # sauts (même fonction)
        self.calls = []           # appels de sous-programme
        self.refs = []            # références à des données/adresses
        self.comment = ""
        self.jtable = None


class Disassembler:
    def __init__(self, x):
        self.x = x
        self.code = {}            # adresse -> Insn
        self.owner = {}           # adresse d'octet -> adresse d'instruction (pour les chevauchements)
        self.labels = {}          # adresse -> type ('F', 'L', 'D', 'J')
        self.reloc_set = set(x.relocs_long)
        self.jtables = {}         # adresse table -> liste de cibles
        self.rejected = 0

    # ------------------------------------------------------------ décodage d'une instruction
    def decode(self, a):
        x = self.x
        if a & 1 or a + 2 > x.text_size:
            return None
        w = x.u16(a)
        if w & 0xFF00 == 0xFF00:                       # appel DOS Human68k
            # les numéros >= $90 (gestion de processus, vecteurs internes) n'ont rien à faire dans
            # un jeu : un $FFFF rencontré est presque toujours une donnée (-1) -> invalide
            n = w & 0xFF
            if n >= 0xFE or (0xB0 <= n < 0xF0):
                return None
            ins = Insn(a, 2, "DOS", DOS_CALLS.get(n, f"${n:02x}"))
            ins.flow = (w & 0xFF) not in DOS_NORETURN
            return ins
        try:
            cs = next(CS.disasm(x.image[a:min(a + 10, x.text_size)], a, 1))
        except StopIteration:
            return None
        if cs.size == 0 or cs.mnemonic.startswith("dc.") or cs.id == 0:
            return None
        try:
            cs.operands
        except capstone.CsError:
            return None
        ins = Insn(a, cs.size, cs.mnemonic, cs.op_str)
        mn = cs.mnemonic.split(".")[0]
        # adresses relogées contenues dans l'instruction
        for r in range(a + 2, a + cs.size - 3, 2):
            if r in self.reloc_set:
                ins.refs.append(x.u32(r))
        for o in cs.operands:
            if o.type == M.M68K_OP_BR_DISP:
                t = int(HEX.findall(cs.op_str)[-1], 16)
                (ins.calls if mn == "bsr" else ins.targets).append(t)
            elif o.type == M.M68K_OP_MEM and o.address_mode in (M.M68K_AM_PCI_DISP, M.M68K_AM_PCI_INDEX_8_BIT_DISP):
                m = HEX.search(cs.op_str[cs.op_str.find("$"):]) if "$" in cs.op_str else None
                if m:
                    t = int(m.group(1), 16)
                    if mn in ("jsr", "jmp") and o.address_mode == M.M68K_AM_PCI_DISP:
                        (ins.calls if mn == "jsr" else ins.targets).append(t)
                    elif mn == "jmp":
                        ins.jtable = t
                    else:
                        ins.refs.append(t)
            elif o.type == M.M68K_OP_MEM and o.address_mode == M.M68K_AM_ABSOLUTE_DATA_LONG and mn in ("jsr", "jmp"):
                t = x.u32(a + 2)
                if (a + 2) in self.reloc_set:
                    (ins.calls if mn == "jsr" else ins.targets).append(t)
                    ins.refs = [r for r in ins.refs if r != t]
        if mn in STOP:
            ins.flow = False
        if mn == "trap":
            ins.comment = "trap"
        return ins

    # ------------------------------------------------------------ parcours
    def explore(self, start, commit=True):
        """Parcourt le code depuis start. Renvoie (dict d'instructions, ok)."""
        local = {}
        work = [start]
        calls = []
        while work:
            a = work.pop()
            while True:
                if a in self.code or a in local:
                    break
                if a in self.owner:                    # milieu d'une instruction déjà connue
                    return local, False
                ins = self.decode(a)
                if ins is None or ins.mnem == "illegal":
                    return local, False
                for b in range(a, a + ins.size):
                    if b in self.owner and self.owner[b] != a:
                        return local, False
                local[a] = ins
                for t in ins.targets:
                    if not (0 <= t < self.x.text_size):
                        return local, False
                    work.append(t)
                for t in ins.calls:
                    if not (0 <= t < self.x.text_size):
                        return local, False
                    calls.append(t)
                if ins.jtable is not None:
                    tgts = self.read_jtable(ins, local)
                    work.extend(tgts)
                if not ins.flow:
                    break
                a += ins.size
        # vérifie les chevauchements internes
        occ = {}
        for a, ins in local.items():
            for b in range(a, a + ins.size):
                if b in occ:
                    return local, False
                occ[b] = a
        if commit:
            for a, ins in local.items():
                self.code[a] = ins
                for b in range(a, a + ins.size):
                    self.owner[b] = a
            return local, True, calls
        return local, True

    def read_jtable(self, ins, local):
        """jmp d(pc,Dn) : cherche le move.w d(pc,Dn),Dn qui précède pour connaître la table."""
        prev = None
        for back in (4, 6, 2):
            p = local.get(ins.addr - back) or self.code.get(ins.addr - back)
            if p and p.mnem.startswith("move.w") and "(pc," in p.ops:
                prev = p
                break
        if prev is None:
            return []
        m = HEX.search(prev.ops)
        if not m:
            return []
        table = int(m.group(1), 16)
        base = ins.jtable
        tgts = []
        for i in range(256):
            e = table + 2 * i
            if e + 2 > self.x.text_size or e in self.owner or e in local:
                break
            off = struct.unpack_from(">h", self.x.image, e)[0]
            t = base + off
            if not (0 <= t < self.x.text_size) or t & 1:
                break
            if tgts and e >= min(tgts):
                break
            tgts.append(t)
        self.jtables[table] = (base, tgts)
        return tgts

    def run(self):
        x = self.x
        pending = collections.deque([x.entry])
        seen = set()
        while True:
            while pending:
                a = pending.popleft()
                if a in seen or a in self.code:
                    continue
                seen.add(a)
                res = self.explore(a)
                if not res[1]:
                    self.rejected += 1
                    if a == x.entry:
                        print(f"ATTENTION : point d'entrée rejeté, dernier décodage {max(res[0]) if res[0] else a:#x}")
                    continue
                local, ok, calls = res
                self.labels.setdefault(a, "F")
                for ins in local.values():
                    for t in ins.targets:
                        self.labels.setdefault(t, "L")
                for c in calls:
                    self.labels[c] = "F"
                    pending.append(c)
            # nouveaux essais : (a) adresses de code chargées par des instructions déjà décodées
            # (pointeurs de fonction : lea/pea/move.l #), (b) pointeurs relogés hors du code décodé
            cand = []
            for ins in self.code.values():
                cand.extend(t for t in ins.refs if 0 <= t < x.text_size)
            for r in x.relocs_long:
                if r not in self.owner:
                    t = x.u32(r)
                    if 0 <= t < x.text_size:
                        cand.append(t)
            cand = [t for t in dict.fromkeys(cand) if not t & 1 and t not in self.code and t not in seen]
            if not cand:
                break
            pending.extend(cand)
        # étiquettes des références de données
        for ins in self.code.values():
            for t in ins.refs:
                if t in self.code:
                    self.labels.setdefault(t, "F")
                elif 0 <= t <= x.end:
                    self.labels.setdefault(t, "D")
        for r in x.relocs_long:
            t = x.u32(r)
            if r not in self.owner:
                if t in self.code:
                    self.labels.setdefault(t, "F")
                elif 0 <= t <= x.end:
                    self.labels.setdefault(t, "D")
        for table, (base, tgts) in self.jtables.items():
            self.labels[table] = "J"
            for t in tgts:
                self.labels.setdefault(t, "L")
        self.annotate_traps()

    def func_body(self, f, funcs_set):
        """Instructions d'une fonction : de f jusqu'à la fonction suivante (approximation)."""
        a = f
        body = []
        while a in self.code:
            body.append(self.code[a])
            a += self.code[a].size
            if a in funcs_set:
                break
            if a not in self.code:   # trou (données / alignement) : on saute les cibles internes
                nxt = [t for t in self.code if t > a]
                if not nxt:
                    break
                a2 = min(nxt)
                if a2 in funcs_set or a2 - a > 16:
                    break
                a = a2
        return body

    def auto_names(self, funcs, names):
        """Nomme les petites fonctions enveloppes d'appels système et résume chaque fonction
        (chaînes référencées, registres matériels touchés)."""
        fs = set(funcs)
        hints = {}
        for f in funcs:
            body = self.func_body(f, fs)
            key = f"F_{f:06x}"
            sysc = [i for i in body if i.mnem in ("trap", "DOS")]
            if key not in names and len(body) <= 12 and len(sysc) == 1:
                i = sysc[0]
                if i.mnem == "DOS":
                    names[key] = "dos_" + i.ops.lower()
                elif i.comment.startswith("IOCS ") and "inconnu" not in i.comment:
                    names[key] = "iocs_" + i.comment[5:].lower()
            h = []
            for i in body:
                for t in i.refs:
                    s = self.try_string(t) if t >= self.x.text_size else None
                    if s:
                        h.append(json.dumps(s[0][:40], ensure_ascii=False))
                hw = hw_name_in(i.ops)
                if hw:
                    h.append(hw)
            hints[f] = " ".join(dict.fromkeys(h))[:300]
        # noms uniques
        seen = collections.Counter()
        for k in sorted(names):
            v = names[k]
            seen[v] += 1
            if seen[v] > 1:
                names[k] = f"{v}_{seen[v]}"
        return hints

    def annotate_hw(self):
        for ins in self.code.values():
            hw = hw_name_in(ins.ops)
            if hw and hw not in ins.comment:
                ins.comment = (ins.comment + " " if ins.comment else "") + hw

    def annotate_traps(self):
        """trap #15 (IOCS) : numéro de fonction dans d0 (moveq #n,d0 juste avant)."""
        addrs = sorted(self.code)
        for i, a in enumerate(addrs):
            ins = self.code[a]
            if ins.mnem != "trap":
                continue
            num = None
            for j in range(i - 1, max(-1, i - 4), -1):
                p = self.code[addrs[j]]
                m = re.match(r"#\$?([0-9a-f]+), d0$", p.ops)
                if p.mnem.startswith("moveq") or p.mnem.startswith("move"):
                    if m and p.ops.endswith("d0"):
                        num = int(m.group(1), 16 if "$" in p.ops else 10)
                        break
                if p.ops.endswith("d0"):
                    break
            if ins.ops == "#$f" or ins.ops == "#15":
                ins.comment = "IOCS " + (IOCS_CALLS.get(num, f"${num:02x}") if num is not None else "(d0 inconnu)")
            elif ins.ops in ("#$4", "#4"):
                ins.comment = "pilote son MCDRV" + (f" fonction ${num:02x}" if num is not None else "")
            else:
                ins.comment = "trap " + ins.ops

    # ------------------------------------------------------------ sortie
    def name(self, a, names):
        k = self.labels.get(a)
        if k is None:
            return None
        base = f"{'J' if k == 'J' else k}_{a:06x}"
        return names.get(base, base)

    def fmt_ops(self, ins, names):
        ops = ins.ops
        addrs = set(ins.targets) | set(ins.calls) | set(ins.refs)
        if ins.jtable is not None:
            addrs.add(ins.jtable)

        def rep(m):
            v = int(m.group(1), 16)
            if v in addrs:
                n = self.name(v, names)
                if n:
                    return n
            return m.group(0)
        return HEX.sub(rep, ops)

    def write(self, out, names, notes):
        x = self.x
        os.makedirs(out, exist_ok=True)
        lines = []
        strings = []
        a = 0
        data_run = []

        def flush_data():
            if not data_run:
                return
            s = data_run[0]
            buf = bytes(x.image[s:s + len(data_run)])
            for k in range(0, len(buf), 16):
                chunk = buf[k:k + 16]
                lines.append(f"{s + k:06x}            dc.b    " + ",".join(f"${b:02x}" for b in chunk))
            data_run.clear()

        end_img = x.text_size + x.data_size
        while a < end_img:
            if a == x.text_size:
                flush_data()
                lines.append("")
                lines.append("; " + "=" * 70)
                lines.append(f"; SECTION DONNÉES ({x.data_size:#x} octets)")
                lines.append("; " + "=" * 70)
            lab = self.name(a, names)
            if lab and (a in self.code or a in self.labels):
                flush_data()
                if self.labels.get(a) == "F":
                    lines.append("")
                    if lab in notes:
                        for nl in notes[lab].splitlines():
                            lines.append("; " + nl)
                lines.append(f"{lab}:")
            if a in self.code:
                flush_data()
                ins = self.code[a]
                raw = x.image[a:a + ins.size].hex()
                txt = f"{ins.mnem:8s}{self.fmt_ops(ins, names) if ins.mnem != 'DOS' else '_' + ins.ops}"
                com = f"  ; {ins.comment}" if ins.comment else ""
                lines.append(f"{a:06x} {raw:<20s} {txt}{com}")
                a += ins.size
                continue
            if a in self.jtables:
                flush_data()
                base, tgts = self.jtables[a]
                for i, t in enumerate(tgts):
                    lines.append(f"{a + 2 * i:06x}            dc.w    {self.name(t, names)}-{self.name(base, names) or hex(base)}   ; cas {i}")
                a += 2 * len(tgts)
                continue
            if a in self.reloc_set:
                flush_data()
                t = x.u32(a)
                lines.append(f"{a:06x}            dc.l    {self.name(t, names) or f'${t:06x}'}")
                a += 4
                continue
            # chaîne de caractères (ASCII / Shift-JIS) terminée par 0
            s = self.try_string(a)
            if s:
                flush_data()
                txt, n = s
                strings.append((a, txt))
                lines.append(f"{a:06x}            dc.b    {json.dumps(txt, ensure_ascii=False)},0")
                a += n
                continue
            if not data_run or data_run[0] + len(data_run) == a:
                data_run.append(a)
            a += 1
            if len(data_run) >= 16:
                flush_data()
        flush_data()
        lines.append("")
        lines.append(f"; SECTION BSS : {x.bss_start:06x}-{x.end:06x} ({x.bss_size:#x} octets)")
        for a in sorted(k for k, v in self.labels.items() if x.bss_start <= k < x.end):
            lines.append(f"{self.name(a, names)}  equ ${a:06x}")
        with open(os.path.join(out, "sz2.s"), "w", encoding="utf-8") as fh:
            fh.write(f"; Désassemblage de SZ2.X (Cho Ren Sha 68k v1.10) - généré par tools/disasm/dis68k.py\n")
            fh.write(f"; adresses relatives au début du programme (base 0). Entrée : {x.entry:06x}\n")
            fh.write("\n".join(lines) + "\n")
        with open(os.path.join(out, "chaines.txt"), "w", encoding="utf-8") as fh:
            for a, t in strings:
                fh.write(f"{a:06x}  {t}\n")
        return strings

    def try_string(self, a):
        x = self.x
        end = min(a + 256, x.text_size + x.data_size)
        b = x.image[a:end]
        z = b.find(b"\x00")
        if z < 4:
            return None
        raw = b[:z]
        if any(c < 0x20 and c not in (9, 10, 13, 0x1b) for c in raw):
            return None
        try:
            txt = raw.decode("cp932")
        except UnicodeDecodeError:
            return None
        if sum(ch.isalnum() or ch in " .,:!?-/()%" or ord(ch) > 0x2000 for ch in txt) < len(txt) * 0.7:
            return None
        if any(a + k in self.labels and k for k in range(z)):
            return None
        return txt, z + 1


def main(src, out, names_path=None):
    x = XFile(src)
    d = Disassembler(x)
    d.run()
    names, notes = {}, {}
    if names_path and os.path.exists(names_path):
        db = json.load(open(names_path, encoding="utf-8"))
        for k, v in db.items():
            if k.startswith("_"):
                continue
            if isinstance(v, dict):
                if v.get("nom"):
                    names[k] = v["nom"]
                if v.get("note"):
                    notes[v.get("nom", k)] = v["note"]
            else:
                names[k] = v
    funcs = sorted(a for a, k in d.labels.items() if k == "F" and a in d.code)
    hints = d.auto_names(funcs, names)
    d.annotate_hw()
    strings = d.write(out, names, notes)
    code_bytes = sum(i.size for i in d.code.values())
    callers = collections.defaultdict(set)
    for ins in d.code.values():
        for c in ins.calls:
            callers[c].add(ins.addr)
    sys_calls = collections.Counter()
    with open(os.path.join(out, "fonctions.txt"), "w", encoding="utf-8") as fh:
        fh.write("adresse  taille  appelants  nom  | chaînes et registres matériels utilisés\n")
        for i, f in enumerate(funcs):
            nxt = funcs[i + 1] if i + 1 < len(funcs) else x.text_size
            fh.write(f"{f:06x}  {nxt - f:6d}  {len(callers[f]):9d}  {d.name(f, names)}  | {hints.get(f, '')}\n")
    with open(os.path.join(out, "appels_systeme.txt"), "w", encoding="utf-8") as fh:
        for a in sorted(d.code):
            ins = d.code[a]
            if ins.mnem == "DOS":
                sys_calls["DOS _" + ins.ops] += 1
                fh.write(f"{a:06x}  DOS _{ins.ops}\n")
            elif ins.mnem == "trap":
                sys_calls[ins.comment] += 1
                fh.write(f"{a:06x}  {ins.comment}\n")
    db = {
        "entree": x.entry,
        "fonctions": funcs,
        "appelants": {f"{k:06x}": sorted(f"{v:06x}" for v in vs) for k, vs in callers.items()},
        "tables_de_saut": {f"{k:06x}": [f"{t:06x}" for t in v[1]] for k, v in d.jtables.items()},
    }
    with open(os.path.join(out, "base.json"), "w", encoding="utf-8") as fh:
        json.dump(db, fh)
    print(f"code décodé : {code_bytes} octets sur {x.text_size} ({100 * code_bytes / x.text_size:.1f} % de la section code)")
    print(f"fonctions : {len(funcs)}, tables de saut : {len(d.jtables)}, essais rejetés : {d.rejected}")
    print(f"chaînes : {len(strings)}")
    print("appels système les plus fréquents :", sys_calls.most_common(12))


if __name__ == "__main__":
    main(*sys.argv[1:4])
