"""Convertit un VGM YM2151 (X68000, 4 MHz) en VGM Mega Drive (YM2612 + SN76489 PSG).

Usage : python -I opm2md.py <entree.vgm> <sortie.vgm> [--auto | --fm 1,2,3,4,5 --psg 6,7,8]

Principe (conversion registre par registre, sans réarrangement musical) :
  - les voies OPM listées dans --fm (5 au plus : la 6e voie du YM2612 est le DAC des bruitages XGM2) vont\n    sur les voies FM du YM2612 (--auto : choix automatique, voir voies_auto) ;
    réglages d'opérateurs recopiés (même format sauf DT2 qui n'existe pas sur YM2612),
    hauteurs recalculées (code de note OPM -> F-number/bloc OPN2, horloges différentes),
    panoramique inversé (bits L/R permutés), LFO approché (le YM2612 n'a que 8 vitesses).
  - les voies listées dans --psg (3 au plus) vont sur les voies carrées du PSG :
    hauteur suivie en continu, volume tiré du niveau (TL) des porteuses au moment de la note,
    coupure au relâchement (pas d'enveloppe).
    Si la voie 8 est en mode bruit sur l'OPM, elle passe sur la voie de bruit du PSG.
  - les autres voies sont ignorées (et signalées).
"""
import math
import struct
import sys

OPM_CLOCK = 4000000
OPN_CLOCK = 7670453
PSG_CLOCK = 3579545
# code de note OPM -> rang dans l'octave (C# = 0 ... C = 11) ; les codes 3, 7, 11, 15 sont doublons
NOTE_IDX = {0: 0, 1: 1, 2: 2, 3: 2, 4: 3, 5: 4, 6: 5, 7: 5, 8: 6, 9: 7, 10: 8, 11: 8, 12: 9, 13: 10, 14: 11, 15: 11}
CARRIERS = {0: [3], 1: [3], 2: [3], 3: [3], 4: [2, 3], 5: [1, 2, 3], 6: [1, 2, 3], 7: [0, 1, 2, 3]}
OPN_LFO = [3.98, 5.56, 6.02, 6.37, 6.88, 9.63, 48.1, 72.2]
OP_BASE = {0x40: 0x30, 0x60: 0x40, 0x80: 0x50, 0xA0: 0x60, 0xC0: 0x70, 0xE0: 0x80}


def opm_freq(kc, kf):
    octave = (kc >> 4) & 7
    s = octave * 12 + NOTE_IDX[kc & 15] + (kf >> 2) / 64.0
    return 440.0 * 2 ** ((s - 56) / 12.0) * OPM_CLOCK / 3579545.0


def opn_fnum(freq):
    for block in range(8):
        fnum = round(freq * 144 * 2 ** (21 - block) / OPN_CLOCK)
        if fnum < 2048:
            return block, max(0, fnum)
    return 7, 2047


def read_vgm(path):
    d = open(path, "rb").read()
    assert d[:4] == b"Vgm "
    loop_rel = struct.unpack_from("<I", d, 0x1C)[0]
    loop_ofs = loop_rel + 0x1C if loop_rel else None
    gd3_rel = struct.unpack_from("<I", d, 0x14)[0]
    gd3 = d[gd3_rel + 0x14:] if gd3_rel else b""
    pos = struct.unpack_from("<I", d, 0x34)[0] + 0x34
    t = 0
    events, loop_t = [], None
    while True:
        if pos == loop_ofs:
            loop_t = t
        c = d[pos]
        if c == 0x54:
            events.append((t, d[pos + 1], d[pos + 2])); pos += 3
        elif c == 0x61:
            t += struct.unpack_from("<H", d, pos + 1)[0]; pos += 3
        elif c == 0x62:
            t += 735; pos += 1
        elif c == 0x63:
            t += 882; pos += 1
        elif 0x70 <= c <= 0x7F:
            t += c - 0x6F; pos += 1
        elif c == 0x66:
            break
        else:
            raise ValueError(f"commande VGM non gérée {c:#x}")
    return events, t, loop_t, gd3


class Converter:
    def __init__(self, fm_map, psg_map):
        self.r = [0] * 256
        self.fm = {opm: i for i, opm in enumerate(fm_map)}      # voie OPM -> voie YM2612 0..5
        self.psg = {opm: i for i, opm in enumerate(psg_map)}    # voie OPM -> voie PSG 0..2
        self.out = []                                           # (t, 'fm', port, reg, val) | (t, 'psg', byte)
        self.t = 0
        self.psg_on = {}
        self.ignored = set()
        self.lfo = (0, 0, 0)                                    # LFRQ, PMD, AMD

    def fmw(self, port, reg, val):
        self.out.append((self.t, "fm", port, reg, val & 0xFF))

    def psgw(self, b):
        self.out.append((self.t, "psg", b & 0xFF))

    def init(self):
        # pas d'écriture du registre $2B : le DAC (voie FM 6) reste au pilote XGM2 pour les bruitages
        for reg, val in ((0x22, 0), (0x27, 0)):
            self.fmw(0, reg, val)
        for ch in range(6):
            self.fmw(ch // 3, 0xB4 + ch % 3, 0xC0)
            self.fmw(0, 0x28, ch % 3 + (4 if ch >= 3 else 0))
        for c in range(4):
            self.psgw(0x90 | (c << 5) | 0x0F)

    # ---- YM2612
    def fm_freq(self, opm_ch):
        n = self.fm[opm_ch]
        block, fnum = opn_fnum(opm_freq(self.r[0x28 + opm_ch], self.r[0x30 + opm_ch]))
        self.fmw(n // 3, 0xA4 + n % 3, (block << 3) | (fnum >> 8))
        self.fmw(n // 3, 0xA0 + n % 3, fnum & 0xFF)

    def fm_pan(self, opm_ch):
        n = self.fm[opm_ch]
        rl = self.r[0x20 + opm_ch] >> 6               # OPM : bit 7 = droite, bit 6 = gauche
        left, right = rl & 1, rl >> 1
        pa = self.r[0x38 + opm_ch]
        pms, ams = (pa >> 4) & 7, pa & 3
        self.fmw(n // 3, 0xB4 + n % 3, (left << 7) | (right << 6) | (ams << 4) | pms)

    def lfo_update(self):
        lfrq, pmd, amd = self.lfo
        if pmd == 0 and amd == 0:
            self.fmw(0, 0x22, 0)
            return
        f = 52.9 * 2 ** ((lfrq - 255) / 16.0)          # approximation de la vitesse du LFO OPM
        k = min(range(8), key=lambda i: abs(math.log(OPN_LFO[i] / max(f, 0.01))))
        self.fmw(0, 0x22, 0x08 | k)

    # ---- PSG
    def psg_volume(self, opm_ch):
        alg = self.r[0x20 + opm_ch] & 7
        tl = min(self.r[0x60 + slot * 8 + opm_ch] & 0x7F for slot in CARRIERS[alg])
        return max(0, min(15, round(tl * 0.75 / 2)))

    def psg_tone(self, opm_ch):
        v = self.psg[opm_ch]
        f = opm_freq(self.r[0x28 + opm_ch], self.r[0x30 + opm_ch])
        n = round(PSG_CLOCK / (32 * f))
        while n > 1023:
            n //= 2                                      # trop grave pour le PSG : une octave au-dessus
        n = max(1, n)
        self.psgw(0x80 | (v << 5) | (n & 15))
        self.psgw(n >> 4)

    def noise_mode(self, opm_ch):
        return opm_ch == 7 and self.r[0x0F] & 0x80

    def psg_key(self, opm_ch, on):
        if self.noise_mode(opm_ch):
            if on:
                nfrq = self.r[0x0F] & 31
                rate = 0 if nfrq > 20 else (1 if nfrq > 10 else 2)
                self.psgw(0xE0 | 0x04 | rate)
                self.psgw(0xF0 | self.psg_volume(opm_ch))
            else:
                self.psgw(0xFF)
            return
        v = self.psg[opm_ch]
        if on:
            self.psg_tone(opm_ch)
            self.psgw(0x90 | (v << 5) | self.psg_volume(opm_ch))
        else:
            self.psgw(0x9F | (v << 5))
        self.psg_on[opm_ch] = on

    # ---- aiguillage d'une écriture OPM
    def write(self, t, reg, val):
        self.t = t
        self.r[reg] = val
        if reg == 0x08:
            ch, slots = val & 7, (val >> 3) & 15
            if ch in self.fm:
                n = self.fm[ch]
                self.fmw(0, 0x28, (slots << 4) | (n % 3 + (4 if n >= 3 else 0)))
            elif ch in self.psg or self.noise_mode(ch):
                self.psg_key(ch, slots != 0)
            elif slots:
                self.ignored.add(ch + 1)
        elif reg == 0x18:
            self.lfo = (val, self.lfo[1], self.lfo[2]); self.lfo_update()
        elif reg == 0x19:
            if val & 0x80:
                self.lfo = (self.lfo[0], val & 0x7F, self.lfo[2])
            else:
                self.lfo = (self.lfo[0], self.lfo[1], val & 0x7F)
            self.lfo_update()
        elif 0x20 <= reg < 0x28:
            ch = reg & 7
            if ch in self.fm:
                n = self.fm[ch]
                self.fmw(n // 3, 0xB0 + n % 3, val & 0x3F)  # FB et CON : même position de bits
                self.fm_pan(ch)
        elif 0x28 <= reg < 0x38:
            ch = reg & 7
            if ch in self.fm:
                self.fm_freq(ch)
            elif ch in self.psg and self.psg_on.get(ch):
                self.psg_tone(ch)
        elif 0x38 <= reg < 0x40:
            ch = reg & 7
            if ch in self.fm:
                self.fm_pan(ch)
        elif reg >= 0x40:
            ch, slot, grp = reg & 7, (reg >> 3) & 3, reg & 0xE0
            if ch in self.fm:
                n = self.fm[ch]
                v = val & 0x1F if grp == 0xC0 else val        # pas de DT2 sur YM2612
                self.fmw(n // 3, OP_BASE[grp] + slot * 4 + n % 3, v)
            elif ch in self.psg and grp == 0x60 and self.psg_on.get(ch):
                v = self.psg[ch]
                self.psgw(0x90 | (v << 5) | self.psg_volume(ch))


VGM_RATE = 44100
OPM_RATE = OPM_CLOCK / 64                                       # pas de l'enveloppe OPM (62,5 kHz)
TRAME = 735                                                     # 1/60 s en échantillons VGM


def duree_96db(r):
    """durée (s) pour que l'enveloppe OPM parcoure 96 dB à la vitesse effective r (0..63)"""
    if r <= 0:
        return math.inf
    return 1024 * 2 ** (11 - min(r, 63) / 4) / OPM_RATE


class Enveloppe:
    """Enveloppe OPM d'une porteuse, suivie en logiciel (dB d'atténuation) pour le volume du PSG."""
    def __init__(self):
        self.db, self.phase = 96.0, "off"

    def regle(self, r, c, slot):
        kc = r[0x28 + c]
        kcode = ((kc >> 4) & 7) << 2 | (kc & 15) >> 2
        ks = kcode >> (3 - (r[0x80 + slot * 8 + c] >> 6))
        def eff(v, mul=2, plus=0):
            return 0 if v == 0 else min(63, mul * v + plus + ks)
        self.ar = eff(r[0x80 + slot * 8 + c] & 31)
        self.d1r = eff(r[0xA0 + slot * 8 + c] & 31)
        self.d2r = eff(r[0xC0 + slot * 8 + c] & 31)
        self.rr = eff(r[0xE0 + slot * 8 + c] & 15, 4, 2)
        d1l = r[0xE0 + slot * 8 + c] >> 4
        self.d1l = 96.0 if d1l == 15 else d1l * 3.0

    def cle(self, on):
        self.phase = "attaque" if on else ("relache" if self.phase != "off" else "off")

    def avance(self, dt):
        if self.phase == "attaque":
            # attaque OPM exponentielle, beaucoup plus rapide que la décroissance de même vitesse
            if self.ar >= 62:
                self.db = 0.0
            else:
                self.db -= 96.0 * dt / (duree_96db(self.ar) / 8)
            if self.db <= 0:
                self.db, self.phase = 0.0, "d1"
        elif self.phase == "d1":
            self.db += 96.0 * dt / duree_96db(self.d1r)
            if self.db >= self.d1l:
                self.db, self.phase = self.d1l, "d2"
        elif self.phase == "d2":
            self.db += 96.0 * dt / duree_96db(self.d2r)
        elif self.phase == "relache":
            self.db += 96.0 * dt / duree_96db(self.rr)
        self.db = min(self.db, 96.0)
        if self.db >= 96.0 and self.phase == "relache":
            self.phase = "off"


class DynConverter(Converter):
    """--dyn : voies attribuées note par note. À chaque début de note, une voie OPM prend une voie FM libre
    (relâchement fini), par ordre d'importance ; sinon une voie carrée du PSG si elle est mélodique ; sinon elle
    prend la voie FM d'une voie moins importante (note coupée) ; sinon la note est perdue. Une voie FM attribuée
    reçoit tout l'instrument (registres d'opérateurs) avant la note. Sur le PSG, le volume suit l'enveloppe OPM de
    la porteuse la plus forte (attaque, déclin, maintien, relâchement), recalculée à chaque 1/60 s."""
    NFM, NPSG = 5, 3

    def __init__(self, imp, melo, maison_fm, maison_psg, events):
        super().__init__([], [])
        self.imp, self.melo = imp, melo
        # affectation habituelle (voies_auto) : voie OPM -> voie FM / PSG, et l'inverse
        self.maison_fm = {c: k for k, c in enumerate(maison_fm)}
        self.maison_psg = {c: k for k, c in enumerate(maison_psg)}
        self.hote_fm = list(maison_fm) + [None] * (self.NFM - len(maison_fm))
        self.hote_psg = list(maison_psg) + [None] * (self.NPSG - len(maison_psg))
        # notes de chaque voie (début, fin) et durée de relâchement (la plus longue, 0,5 s au plus)
        r = [0] * 256
        self.notes = {c: [] for c in range(8)}
        self.rel = [0] * 8
        debut = {}
        for t, reg, val in events:
            r[reg] = val
            if reg != 0x08:
                continue
            c, slots = val & 7, (val >> 3) & 15
            if c in debut:
                self.notes[c].append((debut.pop(c), t))
            if slots:
                debut[c] = t
            else:
                alg = r[0x20 + c] & 7
                s = min(CARRIERS[alg], key=lambda s: r[0x60 + s * 8 + c] & 0x7F)
                rr = r[0xE0 + s * 8 + c] & 15
                self.rel[c] = max(self.rel[c], int(min(duree_96db(4 * rr + 2 if rr else 0), 0.5) * VGM_RATE))
        for c, t in debut.items():
            self.notes[c].append((t, math.inf))
        self.fm_prop = [None] * self.NFM                        # voie OPM propriétaire de chaque voie FM
        self.fm_cle = [False] * self.NFM
        self.fm_libre = [0] * self.NFM                          # instant où le relâchement est fini
        self.psg_prop = [None] * self.NPSG
        self.psg_env = [Enveloppe() for _ in range(self.NPSG)]
        self.psg_vol = [15] * self.NPSG
        self.bruit_env, self.bruit_vol = Enveloppe(), 15
        self.ou = {}                                            # voie OPM -> ("fm", n) | ("psg", n) pendant la note
        self.prochaine = 0
        self.stats = {c: {"fm": 0, "psg": 0, "perdu": 0} for c in range(8)}
        self.debut_note = {}

    # ---- outils
    def porteuse(self, c):
        alg = self.r[0x20 + c] & 7
        return min(CARRIERS[alg], key=lambda s: self.r[0x60 + s * 8 + c] & 0x7F)

    def relache_fm(self, c):
        s = self.porteuse(c)
        rr = self.r[0xE0 + s * 8 + c] & 15
        return int(min(duree_96db(4 * rr + 2 if rr else 0), 0.5) * VGM_RATE)

    def charge_instrument(self, n, c):
        self.fm[c] = n
        p = n // 3
        self.fmw(p, 0xB0 + n % 3, self.r[0x20 + c] & 0x3F)
        self.fm_pan(c)
        for grp in (0x40, 0x60, 0x80, 0xA0, 0xC0, 0xE0):
            for slot in range(4):
                v = self.r[grp + slot * 8 + c]
                self.fmw(p, OP_BASE[grp] + slot * 4 + n % 3, v & 0x1F if grp == 0xC0 else v)
        self.fm_freq(c)

    def psg_att(self, c, env):
        tl = self.r[0x60 + self.porteuse(c) * 8 + c] & 0x7F
        return max(0, min(15, round((tl * 0.75 + env.db) / 2)))

    # ---- enveloppes du PSG à chaque 1/60 s
    def trames(self, t):
        while self.prochaine <= t:
            self.t = self.prochaine
            for n in range(self.NPSG):
                env, c = self.psg_env[n], self.psg_prop[n]
                if c is None or env.phase == "off":
                    continue
                env.avance(TRAME / VGM_RATE)
                v = self.psg_att(c, env) if env.phase != "off" else 15
                if v != self.psg_vol[n]:
                    self.psg_vol[n] = v
                    self.psgw(0x90 | (n << 5) | v)
            if self.bruit_env.phase != "off":
                self.bruit_env.avance(TRAME / VGM_RATE)
                v = self.psg_att(7, self.bruit_env) if self.bruit_env.phase != "off" else 15
                if v != self.bruit_vol:
                    self.bruit_vol = v
                    self.psgw(0xF0 | v)
            self.prochaine += TRAME

    # ---- emprunt d'une voie dont la voie OPM habituelle se tait pendant toute la note
    def silencieuse(self, h, debut, fin):
        """la voie OPM h ne joue pas entre debut et fin (sa note précédente relâchée comprise)"""
        if h is None:
            return True
        import bisect
        notes = self.notes[h]
        i = bisect.bisect_left(notes, (debut, -1))
        if i < len(notes) and notes[i][0] < fin:
            return False                                    # une note de h commence avant la fin
        if i > 0 and notes[i - 1][1] + self.rel[h] > debut:
            return False                                    # la note précédente de h sonne encore
        return True

    def fin_note(self, c, t):
        import bisect
        notes = self.notes[c]
        i = bisect.bisect_right(notes, (t, math.inf)) - 1
        return notes[i][1] if i >= 0 and notes[i][0] == t else t

    def note_on(self, c, slots):
        t = self.t
        if self.noise_mode(c):
            nfrq = self.r[0x0F] & 31
            self.psgw(0xE0 | 0x04 | (0 if nfrq > 20 else (1 if nfrq > 10 else 2)))
            self.bruit_env.regle(self.r, c, self.porteuse(c))
            self.bruit_env.cle(True)
            self.bruit_vol = self.psg_att(c, self.bruit_env)
            self.psgw(0xF0 | self.bruit_vol)
            self.ou[c] = ("bruit", 0)
            return
        e = self.fin_note(c, t)
        # 1. sa voie FM habituelle, ou une voie FM dont la voie habituelle se tait pendant toute la note
        n = self.maison_fm.get(c)
        if n is None:
            libres = [k for k in range(self.NFM) if not self.fm_cle[k] and t >= self.fm_libre[k]
                      and self.silencieuse(self.hote_fm[k], t, e + self.rel[c])]
            if libres:
                n = min(libres, key=lambda k: self.fm_prop[k] != c)
        # 2. sa voie PSG habituelle, ou une voie PSG libre de la même façon (voie mélodique)
        if n is None and (c in self.maison_psg or self.melo[c]):
            k = self.maison_psg.get(c)
            if k is None:
                k = next((k for k in range(self.NPSG) if self.psg_env[k].phase in ("off", "relache")
                          and self.silencieuse(self.hote_psg[k], t, e)), None)
            if k is not None:
                self.psg_prop[k] = c
                self.psg[c] = k
                env = self.psg_env[k]
                env.regle(self.r, c, self.porteuse(c))
                env.cle(True)
                self.psg_tone(c)
                env.avance(0)
                self.psg_vol[k] = self.psg_att(c, env)
                self.psgw(0x90 | (k << 5) | self.psg_vol[k])
                self.ou[c] = ("psg", k)
                return
        if n is None:
            self.ou[c] = ("perdu", 0)
            return
        if self.fm_prop[n] != c:
            old = self.fm_prop[n]
            if old is not None and self.fm.get(old) == n:
                if self.fm_cle[n]:                          # emprunteur encore en note (ne devrait pas arriver)
                    self.fmw(0, 0x28, n % 3 + (4 if n >= 3 else 0))
                    self.compte_fin(old)
                    self.ou.pop(old, None)
                del self.fm[old]
            self.fm_prop[n] = c
            self.charge_instrument(n, c)
        self.fm_cle[n] = True
        self.fmw(0, 0x28, (slots << 4) | (n % 3 + (4 if n >= 3 else 0)))
        self.ou[c] = ("fm", n)

    def note_off(self, c):
        ou = self.ou.get(c)
        if not ou:
            return
        kind, n = ou
        if kind == "fm" and self.fm_prop[n] == c:
            self.fmw(0, 0x28, n % 3 + (4 if n >= 3 else 0))
            self.fm_cle[n] = False
            self.fm_libre[n] = self.t + self.relache_fm(c)
        elif kind == "psg" and self.psg_prop[n] == c:
            self.psg_env[n].cle(False)
        elif kind == "bruit":
            self.bruit_env.cle(False)
        self.compte_fin(c)
        del self.ou[c]

    def compte_fin(self, c):
        if c in self.debut_note and c in self.ou:
            self.stats[c][self.ou[c][0] if self.ou[c][0] != "bruit" else "psg"] += self.t - self.debut_note.pop(c)

    # ---- aiguillage
    def write(self, t, reg, val):
        self.trames(t)
        self.t = t
        old = self.r[reg]
        self.r[reg] = val
        if reg == 0x08:
            c, slots = val & 7, (val >> 3) & 15
            if slots:
                if c in self.ou:
                    self.note_off(c)
                self.debut_note[c] = t
                self.note_on(c, slots)
            elif c in self.ou:
                self.note_off(c)
            return
        if reg in (0x18, 0x19) or reg < 0x20:
            self.r[reg] = old
            return Converter.write(self, t, reg, val)
        ch = reg & 7
        ou = self.ou.get(ch)
        on_fm = ch in self.fm and self.fm_prop[self.fm[ch]] == ch
        if 0x20 <= reg < 0x28:
            if on_fm:
                n = self.fm[ch]
                self.fmw(n // 3, 0xB0 + n % 3, val & 0x3F)
                self.fm_pan(ch)
        elif 0x28 <= reg < 0x38:
            if on_fm:
                self.fm_freq(ch)
            elif ou and ou[0] == "psg":
                self.psg_tone(ch)
        elif 0x38 <= reg < 0x40:
            if on_fm:
                self.fm_pan(ch)
        else:
            slot, grp = (reg >> 3) & 3, reg & 0xE0
            if on_fm:
                n = self.fm[ch]
                self.fmw(n // 3, OP_BASE[grp] + slot * 4 + n % 3, val & 0x1F if grp == 0xC0 else val)

    def fin(self, total):
        self.trames(total)


def wait(buf, n):
    while n > 0:
        w = min(n, 65535)
        if w <= 16:
            buf += bytes([0x70 + w - 1])
        else:
            buf += struct.pack("<BH", 0x61, w)
        n -= w


def write_vgm(path, out, total, loop_t, gd3):
    data = bytearray()
    t = 0
    loop_ofs = None
    for ev in out:
        et = ev[0]
        if loop_t is not None and loop_ofs is None and et >= loop_t:
            wait(data, loop_t - t); t = loop_t
            loop_ofs = len(data)
        if et > t:
            wait(data, et - t); t = et
        if ev[1] == "fm":
            data += bytes([0x52 + ev[2], ev[3], ev[4]])
        else:
            data += bytes([0x50, ev[2]])
    if loop_t is not None and loop_ofs is None:
        wait(data, loop_t - t); t = loop_t; loop_ofs = len(data)
    wait(data, total - t)
    data += b"\x66"
    hdr = bytearray(0x80)
    hdr[0:4] = b"Vgm "
    struct.pack_into("<I", hdr, 0x08, 0x151)
    struct.pack_into("<I", hdr, 0x0C, PSG_CLOCK)
    struct.pack_into("<I", hdr, 0x18, total)
    if loop_ofs is not None:
        struct.pack_into("<I", hdr, 0x1C, 0x80 + loop_ofs - 0x1C)
        struct.pack_into("<I", hdr, 0x20, total - loop_t)
    struct.pack_into("<I", hdr, 0x24, 60)
    struct.pack_into("<H", hdr, 0x28, 0x0009)
    hdr[0x2A] = 16
    struct.pack_into("<I", hdr, 0x2C, OPN_CLOCK)
    struct.pack_into("<I", hdr, 0x34, 0x80 - 0x34)
    gd3_pos = 0x80 + len(data)
    if gd3:
        struct.pack_into("<I", hdr, 0x14, gd3_pos - 0x14)
    struct.pack_into("<I", hdr, 0x04, gd3_pos + len(gd3) - 4)
    with open(path, "wb") as f:
        f.write(hdr + data + gd3)


def importance(events):
    """Importance de chaque voie OPM (durée jouée x volume, doublures comptées peu) et voies mélodiques (notes
    au-dessus de 110 Hz aux trois quarts, hauteur variable : jouables sur le PSG sans « bip »)."""
    r = [0] * 256
    on, debuts = {}, {c: [] for c in range(8)}
    duree, vol, aigu, freqs = [0] * 8, [0.0] * 8, [0] * 8, [set() for _ in range(8)]
    for t, reg, val in events:
        r[reg] = val
        if reg != 0x08:
            continue
        c, slots = val & 7, (val >> 3) & 15
        if slots and c not in on:
            on[c] = t
            debuts[c].append((t, round(12 * math.log2(max(opm_freq(r[0x28 + c], r[0x30 + c]), 1)))))
            alg = r[0x20 + c] & 7
            tl = min(r[0x60 + k * 8 + c] & 0x7F for k in CARRIERS[alg])
            vol[c] += 10 ** (-tl * 0.75 / 20)
            f = opm_freq(r[0x28 + c], r[0x30 + c])
            freqs[c].add(round(f))
            aigu[c] += f >= 110
        elif not slots and c in on:
            duree[c] += t - on.pop(c)
    imp = []
    for c in range(8):
        n = len(debuts[c])
        imp.append(duree[c] * vol[c] / n if n else 0)
    for a in range(8):                                   # doublures (chorus) : la seconde compte peu
        for b in range(a + 1, 8):
            if debuts[a] and len(debuts[a]) == len(debuts[b]) and \
                    sum(x[0] == y[0] and abs(x[1] - y[1]) % 12 == 0 for x, y in zip(debuts[a], debuts[b])) \
                    >= 0.9 * len(debuts[a]):                   # mêmes instants, même note (ou octave)
                imp[b] *= 0.2
    melo = [bool(debuts[c]) and aigu[c] >= 0.75 * len(debuts[c]) and len(freqs[c]) > 2 for c in range(8)]
    return imp, melo


def voies_auto(events):
    """Choisit les voies OPM jouées en FM (5 au plus : la 6e voie du YM2612 est le DAC des bruitages)
    et sur le PSG (3 au plus), les autres sont coupées. Importance d'une voie = durée jouée x volume ;
    une voie qui double exactement une autre (mêmes débuts de note) compte peu ; le PSG ne prend que les
    voies mélodiques (notes au-dessus de 110 Hz aux trois quarts, hauteur variable) : pas de percussions ni de basses
    (sinon « bip »), et une voie sur le PSG compte moitié moins (son carré)."""
    import itertools
    imp, melo = importance(events)
    best = None
    for fm in itertools.combinations(range(8), 5):
        reste = sorted((c for c in range(8) if c not in fm and melo[c]), key=lambda c: -imp[c])[:3]
        score = sum(imp[c] for c in fm) + 0.5 * sum(imp[c] for c in reste)
        if best is None or score > best[0]:
            best = (score, list(fm), reste)
    return best[1], best[2]


def main(argv):
    src, dst = argv[0], argv[1]
    fm, psg = [0, 1, 2, 3, 4], [5, 6, 7]
    auto = dyn = choisi = False
    i = 2
    while i < len(argv):
        if argv[i] == "--auto":
            auto = True; i += 1
        elif argv[i] == "--dyn":
            dyn = True; i += 1
        elif argv[i] == "--fm":
            fm = [int(x) - 1 for x in argv[i + 1].split(",") if x]; i += 2; choisi = True
        elif argv[i] == "--psg":
            psg = [int(x) - 1 for x in argv[i + 1].split(",") if x]; i += 2; choisi = True
        else:
            raise SystemExit(f"option inconnue {argv[i]}")
    events, total, loop_t, gd3 = read_vgm(src)
    if dyn:
        imp, melo = importance(events)
        if not choisi:
            fm, psg = voies_auto(events)
        cv = DynConverter(imp, melo, fm, psg, events)
        cv.init()
        for t, reg, val in events:
            cv.write(t, reg, val)
        cv.fin(total)
        write_vgm(dst, cv.out, total, loop_t, gd3)
        print(f"{src} -> {dst} : voies habituelles FM {[c + 1 for c in fm]}, PSG {[c + 1 for c in psg]}, emprunts note par note"
              " (FM / PSG / perdu, en % de la durée jouée)")
        for c in range(8):
            s = cv.stats[c]
            tot = sum(s.values())
            if tot:
                print(f"  voie {c + 1} : FM {100 * s['fm'] / tot:5.1f}  PSG {100 * s['psg'] / tot:5.1f}  perdu {100 * s['perdu'] / tot:5.1f}"
                      f"   (importance {imp[c]:.0f}{', mélodique' if melo[c] else ''})")
        return
    if auto:
        fm, psg = voies_auto(events)
    assert len(fm) <= 5 and len(psg) <= 3
    cv = Converter(fm, psg)
    cv.init()
    for t, reg, val in events:
        cv.write(t, reg, val)
    write_vgm(dst, cv.out, total, loop_t, gd3)
    print(f"{src} -> {dst} : FM {[c + 1 for c in fm]}, PSG {[c + 1 for c in psg]}"
          + (f", voies ignorées {sorted(cv.ignored)}" if cv.ignored else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
