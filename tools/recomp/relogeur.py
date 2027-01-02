"""Reloge le code d'origine de SZ2.X pour qu'il s'exécute sur Mega Drive (même processeur 68000).

Principe :
  - la section de code (texte) et la section de données du programme X68000 sont placées telles
    quelles dans la ROM Mega Drive (fichiers res/crs_texte.bin et res/crs_donnees.bin, inclus par
    l'éditeur de liens à une adresse qu'il choisit) ;
  - les variables utilisées (bss, données modifiées) sont placées dans un bloc de RAM Mega Drive
    (crs_ram) en gardant leur disposition d'origine par groupes ;
  - certains morceaux de code qui écrivent dans leurs propres tables (collisions) sont copiés en RAM ;
  - les fonctions « système » X68000 (sprites XSP, son, texte, manette) sont remplacées par des
    routines Mega Drive (« talons »), écrites en assembleur / C dans megadrive/proto/src/crs ;
  - après l'édition de liens, toutes les adresses absolues (table de relocation du .X) sont recalculées
    et écrites directement dans out/rom.bin.

Usage :
  python -I relogeur.py prepare <config.json>                 (avant compilation)
  python -I relogeur.py patch   <config.json> <rom.bin> <symbol.txt>   (après compilation)
  python -I relogeur.py sub     <config.json> <sub.sym> <sortie.bin>   (deuxième processeur du Mega-CD : sub/mk.py)
"""
import bisect
import json
import os
import re
import struct
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "disasm"))
from xfile import XFile  # noqa: E402

LIGNE = re.compile(r"^([0-9a-f]{6}) ([0-9a-f]+)\s+(\S+)\s*(.*)$")


def h(a):
    return int(a, 16) if isinstance(a, str) else a


class Projet:
    def __init__(self, cfg_path):
        self.cfg_path = os.path.abspath(cfg_path)
        cfg = json.load(open(cfg_path, encoding="utf-8-sig"))
        self.cfg = cfg
        racine = os.path.normpath(os.path.join(os.path.dirname(self.cfg_path), cfg.get("racine", "..")))
        self.p = lambda rel: os.path.normpath(os.path.join(racine, rel))
        self.x = XFile(self.p(cfg["executable"]))
        ddir = self.p(cfg["desassemblage"])
        base = json.load(open(os.path.join(ddir, "base.json")))
        # fonctions non décodées par le désassembleur mais appelées (ex. F_004338) : ajoutées à la main
        self.fonctions = sorted(set(base["fonctions"]) | {h(a) for a in cfg.get("fonctions_ajoutees", [])})
        self.fin_de = {a: (self.fonctions[i + 1] if i + 1 < len(self.fonctions) else self.x.text_size)
                       for i, a in enumerate(self.fonctions)}
        self.ins = {}
        for l in open(os.path.join(ddir, "sz2.s"), encoding="utf-8"):
            m = LIGNE.match(l.rstrip("\n"))
            if m and not m.group(3).startswith("dc."):
                self.ins[int(m.group(1), 16)] = (m.group(2), m.group(3), m.group(4))
        self.relocs = {a: self.x.u32(a) for a in self.x.relocs_long}
        self.cibles = sorted(set(self.relocs.values()) | {self.x.text_size, self.x.bss_start, self.x.end})
        self.talons = {h(k): v for k, v in cfg["talons"].items()}
        self.exclure = {h(a) for a in cfg.get("exclure", [])}
        self.blocs_ram = [(h(a), h(b)) for a, b in cfg.get("code_ram", [])]
        # zones remplacées en bloc par un symbole Mega Drive (ex. tampon du replay -> image en ROM)
        self.zones_sym = [(h(a), h(b), n) for a, b, n in cfg.get("zones", [])]
        self.ecrits = set()
        for e in cfg.get("ecritures", []):
            for l in open(self.p(e)):
                l = l.strip()
                if l and not l.startswith("objets"):
                    self.ecrits.add(int(l, 16))
        self.erreurs, self.avis = [], []

    # ------------------------------------------------------------------ analyse
    def dans_bloc_ram(self, a):
        for i, (d, f) in enumerate(self.blocs_ram):
            if d <= a < f:
                return i
        return None

    def fonction_de(self, a):
        i = bisect.bisect_right(self.fonctions, a) - 1
        return self.fonctions[i] if i >= 0 else None

    def etendue_statique(self, t):
        i = bisect.bisect_right(self.cibles, t)
        return (self.cibles[i] if i < len(self.cibles) else self.x.end) - t

    def appels_pc_relatifs(self, f):
        """Appels / sauts relatifs au PC vers une autre fonction (ne peuvent pas être relogés)."""
        res = []
        for a in range(f, self.fin_de[f]):
            if a in self.ins:
                hexa, mn, op = self.ins[a]
                if mn.startswith(("bsr", "bra", "jsr", "jmp", "lea", "pea", "move")) and "(pc" in op or mn.startswith("bsr"):
                    m = re.search(r"(F_|L_|D_)([0-9a-f]{6})", op)
                    if m:
                        res.append((a, int(m.group(2), 16), mn, op))
        return res

    def analyse(self):
        x = self.x
        # Fermeture à partir des points d'entrée appelés depuis le C : on suit les relocations du
        # code et des données atteintes (tables de classes d'objets -> fonctions de mise à jour).
        # Au-delà de $02C000 (bibliothèque XSP, pilotes, bibliothèque C), seules les fonctions
        # listées dans « systeme_garde » sont reprises.
        sys_garde = {h(a) for a in self.cfg.get("systeme_garde", [])}
        self.vus = set()
        for p in self.cfg.get("couvertures", []):
            for l in open(self.p(p)):
                a, f = l.split("\t")
                if f.strip() != "-":
                    self.vus.add(int(a, 16))
        graines = [h(a) for a in self.cfg.get("fonctions_c", {}).values()] + \
                  [h(a) for a in self.cfg.get("fonctions_en_plus", [])]
        for d, fb in self.blocs_ram:
            graines.append(d)
        garde, donnees_vues, pile = set(), set(), list(graines)
        self.exclues_atteintes = set()
        while pile:
            f = pile.pop()
            s = x.section(f)
            if s in ("data", "bss"):
                if f in donnees_vues:
                    continue
                donnees_vues.add(f)
                if s == "data":
                    e = self.etendue_statique(f)
                    for a in range(f, f + e):
                        t = self.relocs.get(a)
                        if t is not None:
                            pile.append(t)
                continue
            if f in garde or f in self.talons or f not in self.fin_de:
                continue
            if f in self.exclure:
                self.exclues_atteintes.add(f)
                continue
            bloc = self.dans_bloc_ram(f) is not None
            if not bloc and f >= 0x02c000 and f not in sys_garde:
                continue
            garde.add(f)
            for a in range(f, self.fin_de[f]):
                t = self.relocs.get(a)
                if t is not None:
                    pile.append(t)
            for a, t, mn, op in self.appels_pc_relatifs(f):
                if t in self.fin_de:
                    pile.append(t)
        self.K = {f for f in garde if self.dans_bloc_ram(f) is None}
        # zones de code dont les relocations sont à recalculer : fonctions K + blocs RAM
        zones = [(f, self.fin_de[f]) for f in sorted(garde)] + self.blocs_ram
        self.zones = zones

        # appels relatifs au PC vers des talons / blocs RAM / fonctions exclues : impossibles à reloger
        for f in sorted(garde):
            for a, t, mn, op in self.appels_pc_relatifs(f):
                if t in self.talons or self.dans_bloc_ram(t) is not None and self.dans_bloc_ram(f) is None:
                    self.erreurs.append(f"{a:06x} (F_{f:06x}) {mn} {op} : vise un talon ou du code en RAM par adresse relative")
                elif t in self.fin_de and t not in garde and t not in self.talons:
                    self.erreurs.append(f"{a:06x} (F_{f:06x}) {mn} {op} : vise une fonction non reprise")
        for d, fb in self.blocs_ram:
            for a in range(d, fb):
                if a in self.ins:
                    hexa, mn, op = self.ins[a]
                    m = re.search(r"(F_|L_|D_)([0-9a-f]{6})\(pc", op)
                    if m and not (d <= int(m.group(2), 16) < fb):
                        self.erreurs.append(f"{a:06x} (bloc RAM) {mn} {op} : référence relative hors du bloc")

        # variables : cibles des relocations des zones, puis fermeture par les pointeurs des données
        cibles = set()
        for d, fb in zones:
            for a in range(d, fb):
                if a in self.relocs:
                    cibles.add(self.relocs[a])
        for a in x.relocs_word:
            for d, fb in zones:
                if d <= a < fb:
                    self.erreurs.append(f"relocation 16 bits à {a:06x} : non gérée")
        vars_ = {}
        pile = sorted(cibles)
        while pile:
            t = pile.pop()
            s = x.section(t)
            if s not in ("data", "bss") or t in vars_:
                continue
            if any(d <= t < f for d, f, n in self.zones_sym):
                continue
            e = self.etendue_statique(t)
            vars_[t] = e
            if s == "data":
                for a in range(t, t + e):
                    if a in self.relocs:
                        pile.append(self.relocs[a])
        self.vars = vars_
        # vérification : cibles de code non reprises
        self.cibles_code_inconnues = set()
        for d, fb in zones:
            for a in range(d, fb):
                t = self.relocs.get(a)
                if t is not None and x.section(t) == "text":
                    if t in self.fin_de and t not in garde and t not in self.talons and self.dans_bloc_ram(t) is None:
                        self.cibles_code_inconnues.add(t)

    def placement(self):
        """Choisit, pour chaque variable, ROM (données jamais modifiées) ou RAM, et place la RAM."""
        x = self.x
        pool_n = self.cfg.get("objets")
        ram_vars = []
        for t, e in sorted(self.vars.items()):
            ecrit = any(a in self.ecrits for a in range(t, t + e))
            s = x.section(t)
            if s == "data" and not ecrit and t not in {h(a) for a in self.cfg.get("donnees_en_ram", [])}:
                continue                                    # reste en ROM (image des données)
            garde = e
            if s == "bss" and e > 2048:
                w = [a for a in range(t, t + e) if a in self.ecrits]
                garde = ((max(w) - t + 2 + 15) & ~15) if w else 16
                self.avis.append(f"grosse variable bss D_{t:06x} : étendue {e}, gardé {garde} octets (écritures relevées)")
            for (d, f, n) in self.cfg.get("etendues_forcees", []):
                if h(d) == t:
                    garde = h(n) if not isinstance(n, int) else n
            ram_vars.append([t, garde])
        if pool_n:
            # réserve d'objets : D_04d39e + n * 0x80 (premier objet = D_04d3c6 - 0x28)
            for v in ram_vars:
                if v[0] == 0x4d3c6:
                    v[1] = pool_n * 0x80 - 0x28
        # groupes contigus (on garde les petits trous pour préserver la disposition d'origine)
        groupes = []
        for t, e in sorted(ram_vars):
            if groupes and t - (groupes[-1][1]) <= 64:
                groupes[-1][1] = max(groupes[-1][1], t + e)
            else:
                groupes.append([t, t + e])
        off = 0
        self.groupes = []
        for d, f in groupes:
            off = (off + 3) & ~3
            off += (d & 3)
            self.groupes.append((d, f, off))
            off += f - d
        off = (off + 3) & ~3
        self.blocs_ram_off = []
        for d, f in self.blocs_ram:
            off = (off + 3) & ~3
            off += (d & 3)
            self.blocs_ram_off.append((d, f, off))
            off += f - d
        self.ram_taille = (off + 15) & ~15

    def ram_off(self, t):
        for d, f, o in self.groupes:
            if d <= t < f:
                return o + (t - d)
        return None

    # ------------------------------------------------------------------ préparation
    def charge_etat(self):
        """État des sections données + bss relevé sous MAME à l'entrée de boucle_jeu."""
        x = self.x
        e = self.cfg.get("etat_initial")
        if not e:
            return bytes(x.data) + bytes(x.bss_size)
        etat = open(self.p(e), "rb").read()
        if len(etat) != x.data_size + x.bss_size:
            raise SystemExit("état initial : taille inattendue")
        return etat

    def images(self):
        """Images à placer en ROM : données (état relevé) et état initial de crs_ram ;
        liste des positions de pointeurs à recalculer dans crs_ram (position, cible d'origine)."""
        x = self.x
        base = h(self.cfg.get("base_x68", "065ae0"))
        etat = self.charge_etat()
        donnees = bytearray(etat[:x.data_size])
        ram = bytearray(self.ram_taille)
        pointeurs = []          # (position dans crs_ram, cible d'origine)
        relocs_donnees = {a: t for a, t in self.relocs.items() if x.section(a) == "data"}
        # pointeurs de la section de données : on prend la valeur relevée (le programme a pu la changer
        # au chargement, ex. pointeurs du replay), sinon la cible de la table de relocation
        self.cible_donnees = {}
        for a, t in relocs_donnees.items():
            v = struct.unpack_from(">I", etat, a - x.text_size)[0]
            if v != base + t:
                if base <= v < base + x.end:
                    self.avis.append(f"pointeur des données {a:06x} modifié au chargement : {v - base:#x} au lieu de {t:#x}")
                    t = v - base
                else:
                    self.avis.append(f"pointeur des données {a:06x} = {v:#x} hors du programme (gardé : {t:#x})")
            self.cible_donnees[a] = t
        # pointeurs connus dans le bss (liste explicite) : [adresse]
        pointeurs_bss = {h(a) for a in self.cfg.get("pointeurs_bss", [])}
        for d, f, o in self.groupes:
            ram[o:o + f - d] = etat[d - x.text_size:f - x.text_size]
            for a in range(d, f, 2):
                if a in self.cible_donnees:
                    pointeurs.append((o + a - d, self.cible_donnees[a]))
                elif a in pointeurs_bss:
                    v = struct.unpack_from(">I", etat, a - x.text_size)[0]
                    pointeurs.append((o + a - d, v - base))
        # réserve d'objets réduite : le jeu prend les objets libres en haut de sa pile (le dernier objet
        # d'abord). L'objet j de la Mega Drive joue le rôle de l'objet j + (384 - n) de l'original : on lui
        # donne son contenu relevé (les objets ne sont pas remis à zéro quand ils sont pris).
        pool_n = self.cfg.get("objets")
        if pool_n:
            premier = 0x4d3c6 - 0x28
            o = self.ram_off(premier)
            decal = 384 - pool_n
            for j in range(pool_n - 1):
                src = premier + (j + decal) * 0x80 - x.text_size
                ram[o + j * 0x80:o + (j + 1) * 0x80] = etat[src:src + 0x80]
        for d, f, o in self.blocs_ram_off:
            ram[o:o + f - d] = x.text[d:f]
            for a in range(d, f):
                if a in self.relocs:
                    pointeurs.append((o + a - d, self.relocs[a]))
        return donnees, ram, pointeurs

    def prepare(self):
        self.analyse()
        self.placement()
        x = self.x
        res = self.p(self.cfg["sortie_res"])
        src = self.p(self.cfg["sortie_src"])
        os.makedirs(res, exist_ok=True)
        os.makedirs(src, exist_ok=True)
        donnees, ram, pointeurs = self.images()
        open(os.path.join(res, "crs_texte.bin"), "wb").write(x.text)
        open(os.path.join(res, "crs_donnees.bin"), "wb").write(donnees)
        open(os.path.join(res, "crs_ram_init.bin"), "wb").write(ram)
        # image du tampon de replay (disposition de lecture_replay : directions au début, boutons à la fin)
        rp = self.cfg.get("replay")
        replay_l = []
        if rp:
            d, f = h(rp["debut"]), h(rp["fin"])
            rep = open(self.p(rp["fichier"]), "rb").read()
            n1 = struct.unpack_from(">I", rep, 14)[0]
            dirs = rep[18:18 + n1]
            n2 = struct.unpack_from(">I", rep, 18 + n1)[0]
            bout = rep[22 + n1:22 + n1 + n2]
            img = bytearray(f - d)
            img[0x61ffc - d:0x61ffc - d + n1] = dirs
            img[len(img) - n2:] = bout
            # seuls le début (directions) et la fin (boutons, lus à rebours) servent : le vide entre les deux n'est pas mis
            # en ROM (les écritures de l'enregistrement, en jeu, n'ont pas d'effet sur la ROM)
            k = rp["garde"]
            if n1 + 256 > k or n2 + 256 > k or any(img[k:len(img) - k]):
                raise SystemExit("replay : « garde » trop petit")
            open(os.path.join(res, "replay_zone.bin"), "wb").write(img[:k])
            open(os.path.join(res, "replay_fin.bin"), "wb").write(img[len(img) - k:])
            replay_l = [f"#define CRS_REPLAY_N1 {n1}", f"#define CRS_REPLAY_N2 {n2}",
                        f"#define CRS_REPLAY_TAILLE 0x{f - d:X}",
                        "#define CRS_REPLAY_REGLAGES { " + ", ".join(f"0x{b:02X}" for b in rep[:14]) + " }", ""]
        L = ["/* Généré par tools/recomp/relogeur.py : ne pas modifier. */",
             "#ifndef CRS_CARTE_H", "#define CRS_CARTE_H", "",
             f"#define CRS_RAM_TAILLE {self.ram_taille}",
             f"#define CRS_TEXTE_TAILLE 0x{x.text_size:X}",
             f"#define CRS_DONNEES_TAILLE 0x{x.data_size:X}", ""] + replay_l + [
             "/* groupes de variables en RAM : adresse d'origine, fin, position dans crs_ram */"]
        for d, f, o in self.groupes:
            L.append(f"/*   D_{d:06x} .. D_{f:06x} -> crs_ram + 0x{o:04X} ({x.section(d)}) */")
        for d, f, o in self.blocs_ram_off:
            L.append(f"/*   code F_{d:06x} .. {f:06x} -> crs_ram + 0x{o:04X} */")
        L.append("")
        noms = self.cfg.get("noms", {})
        for nom, a in sorted(noms.items()):
            a = h(a)
            o = self.ram_off(a)
            if o is None:
                self.erreurs.append(f"nom {nom} (D_{a:06x}) : pas en RAM")
                continue
            L.append(f"#define CRS_OFF_{nom} 0x{o:X}   /* D_{a:06x} */")
        L.append("")
        for nom, a in sorted(self.cfg.get("fonctions_c", {}).items()):
            a = h(a)
            if self.dans_bloc_ram(a) is not None:
                for d, f, ob in self.blocs_ram_off:
                    if d <= a < f:
                        L.append(f"#define CRS_RAMF_{nom} 0x{ob + a - d:X}   /* F_{a:06x} (copiée en RAM) */")
            else:
                if a not in self.K:
                    self.erreurs.append(f"fonction {nom} (F_{a:06x}) appelée depuis le C mais non reprise")
                L.append(f"#define CRS_F_{nom} 0x{a:X}")
        L += ["", "#endif", ""]
        open(os.path.join(src, "crs_carte.h"), "w", encoding="utf-8").write("\n".join(L))
        self.adresses_sub()
        self.rapport()

    # ------------------------------------------------------------------ deuxième processeur (Mega-CD, sub/)
    def adresses_sub(self):
        """Place le code et les données d'origine dans la mémoire du deuxième processeur : sub/adr.ld, sub_adr.h"""
        x, c = self.x, self.cfg["sub"]
        k = self.cfg["replay"]["garde"]
        ch = next(h(f) - h(d) for d, f, n in self.cfg["zones"] if n == "crs_chemins")
        a, L = h(c["debut"]), []
        for nom, taille in (("crs_texte", x.text_size), ("crs_donnees", x.data_size), ("crs_ram_init", self.ram_taille),
                            ("crs_chemins", ch), ("crs_replay_zone", k), ("crs_replay_fin", k), ("sub_reloc", c["reloc_max"])):
            a = (a + 3) & ~3
            if nom == "crs_replay_zone":
                a += 1                                      # adresse impaire, comme l'original ($061ffb)
            L.append((nom, a, taille))
            a += taille
        if a > h(c["fin"]):
            raise SystemExit(f"mémoire du Mega-CD : {a - h(c['fin'])} octets de trop")
        self.ecrit_si(self.p(c["ld"]), "".join(f"{n} = 0x{v:X};\n" for n, v, t in L))
        self.ecrit_si(self.p(c["entete"]), "/* Généré par tools/recomp/relogeur.py : ne pas modifier. */\n" + "".join(
            f"#define SUB_{n.upper()} 0x{v:X}UL\n#define SUB_{n.upper()}_N 0x{t:X}UL\n" for n, v, t in L))
        print(f"deuxième processeur : code et données d'origine jusqu'à {a:#x}")

    @staticmethod
    def ecrit_si(chemin, texte):
        if not (os.path.exists(chemin) and open(chemin, encoding="utf-8").read() == texte):
            open(chemin, "w", encoding="utf-8", newline="\n").write(texte)

    def reloge_sub(self, sym_path, sortie):
        """Table des adresses à recalculer par le deuxième processeur (sub/sub.c, reloge) à partir des images de la ROM déjà
        relogées pour le principal : groupes [type, (valeur sur 4 octets si type 4), écarts..., 0] ; type 1, 2, 3 = adresse
        dans crs_texte, crs_donnees, crs_ram (écart constant entre les deux processeurs), 4 = même valeur partout ; écarts en
        mots depuis la position précédente (1 octet ; 255 = 3 octets suivent). Fin : type 0."""
        self.analyse()
        self.placement()
        syms = self.lit_symboles(sym_path)
        G = {}
        reg = {"T": syms["crs_texte"], "D": syms["crs_donnees"], "R": syms["crs_ram_init"]}
        for r, o, v, cat in self.corrections(syms, syms["crs_ram"]):
            G.setdefault((1, 0) if cat == "T" else (2, 0) if cat == "D" else (3, 0) if cat == "R" else (4, v), []).append(reg[r] + o)
        out = bytearray()
        for (t, v), P in sorted(G.items()):
            out.append(t)
            if t == 4:
                out += struct.pack(">I", v)
            a = syms["crs_texte"] - 2
            for q in sorted(P):
                e = q - a
                if e <= 0 or e & 1:
                    raise SystemExit(f"position de relocation impaire ou en double : {q:#x}")
                out += bytes([e >> 1]) if e >> 1 < 255 else b"\xff" + struct.pack(">I", e >> 1)[1:]
                a = q
            out.append(0)
        out.append(0)
        if len(out) > self.cfg["sub"]["reloc_max"]:
            raise SystemExit(f"table des relocations du Mega-CD : {len(out)} octets, reloc_max trop petit")
        open(sortie, "wb").write(out)
        print(f"deuxième processeur : {sum(map(len, G.values()))} relocations, {len(G)} groupes, {len(out)} octets")

    def rapport(self):
        x = self.x
        print(f"fonctions reprises : {len(self.K)} ({sum(self.fin_de[f] - f for f in self.K)} octets de code)")
        print(f"talons : {len(self.talons)}, blocs de code en RAM : {len(self.blocs_ram)}")
        print(f"variables référencées : {len(self.vars)} ; en RAM : {len(self.groupes)} groupes, RAM totale {self.ram_taille} octets")
        for a in self.avis:
            print("  avis :", a)
        nv = sorted(f for f in self.K if self.vus and f not in self.vus)
        print(f"fonctions reprises jamais exécutées pendant les relevés : {len(nv)}")
        if self.exclues_atteintes:
            print("fonctions exclues mais référencées :", " ".join(f"{t:06x}" for t in sorted(self.exclues_atteintes)))
        if self.cibles_code_inconnues:
            print("fonctions référencées mais ni reprises ni remplacées (-> crs_t_inconnu) :",
                  " ".join(f"{t:06x}" for t in sorted(self.cibles_code_inconnues)))
        for e in self.erreurs:
            print("ERREUR :", e)

    # ------------------------------------------------------------------ correctifs après édition de liens
    @staticmethod
    def lit_symboles(chemin):
        syms = {}
        for l in open(chemin):
            p = l.split()
            if len(p) >= 3:
                syms[p[2]] = int(p[0], 16) & 0xFFFFFF
        return syms

    def corrections(self, syms, A_RAM):
        """Toutes les adresses à écrire : (région T texte / D données / R image de crs_ram, position, valeur, catégorie de
        la valeur : T, D, R ou A). syms : symboles du processeur visé ; A_RAM : adresse de crs_ram pour lui."""
        x = self.x
        donnees, ram, pointeurs = self.images()

        def sym(n):
            if n not in syms:
                raise SystemExit(f"symbole introuvable : {n}")
            return syms[n]
        A_TEXTE, A_DONNEES, A_INCONNU = sym("crs_texte"), sym("crs_donnees"), sym("crs_t_inconnu")
        talons = {a: sym(n) for a, n in self.talons.items()}
        zones = [(d, f, sym(n)) for d, f, n in self.zones_sym]

        def remap(t):
            for d, f, a in zones:
                if d <= t < f:
                    return a + (t - d), "A"
            i = self.dans_bloc_ram(t)
            if i is not None:
                d, f, o = self.blocs_ram_off[i]
                return A_RAM + o + (t - d), "R"
            if t in talons:
                return talons[t], "A"
            s = x.section(t)
            if s == "text":
                if t in self.fin_de and t not in self.K:
                    return A_INCONNU, "A"
                return A_TEXTE + t, "T"
            o = self.ram_off(t)
            if o is not None:
                return A_RAM + o, "R"
            if s == "data":
                return A_DONNEES + (t - x.text_size), "D"
            return None
        C = {}

        def ecrit(region, off, t, ou):
            v = remap(t)
            if v is None:
                raise SystemExit(f"{ou} : cible D_{t:06x} non placée")
            C[region, off] = v
        for d, fb in self.zones:
            if self.dans_bloc_ram(d) is not None:
                continue
            for a in range(d, fb):
                if a in self.relocs:
                    ecrit("T", a, self.relocs[a], f"code {a:06x}")
        for t, e in self.vars.items():
            if x.section(t) != "data":
                continue
            for a in range(t, min(t + e, x.bss_start)):
                if a in self.relocs:
                    ecrit("D", a - x.text_size, self.cible_donnees.get(a, self.relocs[a]), f"données {a:06x}")
        for pos, t in pointeurs:
            ecrit("R", pos, t, f"crs_ram+{pos:#x}")
        # appels redirigés un par un : {adresse de retour du jsr abs.l : symbole} (ex. sprites d'une
        # catégorie d'effets -> talon filtré) ; l'appel doit viser un talon (même fonction remplacée)
        for r, nom in self.cfg.get("appels_talons", {}).items():
            r = h(r)
            if x.text[r - 6:r - 4] != b"\x4e\xb9" or self.relocs.get(r - 4) not in talons:
                raise SystemExit(f"appels_talons : {r:06x} n'est pas le retour d'un jsr abs.l vers un talon")
            C["T", r - 4] = sym(nom), "A"
        # appels redirigés vers une routine Mega Drive qui complète l'originale : {adresse de retour du jsr abs.l :
        # [routine d'origine appelée, symbole]}
        for r, (cible, nom) in self.cfg.get("appels_detournes", {}).items():
            r = h(r)
            if x.text[r - 6:r - 4] != b"\x4e\xb9" or self.relocs.get(r - 4) != h(cible):
                raise SystemExit(f"appels_detournes : {r:06x} n'est pas le retour d'un jsr abs.l vers {cible}")
            C["T", r - 4] = sym(nom), "A"
        # tests remplacés : {adresse d'un tst.w D_x.l : [x, symbole]} -> jsr symbole.l (même taille), qui rend les
        # indicateurs du test et ne change aucun registre
        for a, (var, nom) in self.cfg.get("tests_detournes", {}).items():
            a = h(a)
            if x.text[a:a + 2] != b"\x4a\x79" or self.relocs.get(a + 2) != h(var):
                raise SystemExit(f"tests_detournes : {a:06x} n'est pas un tst.w D_{var}.l")
            C["T", a + 2] = sym(nom), "A"
        # plages de code remplacées : {début : [fin, symbole]} -> jsr symbole.l ; jmp fin.l (la routine Mega Drive
        # fait tout le travail de la plage ; rien d'autre ne doit sauter à l'intérieur)
        for d, (fb, nom) in self.cfg.get("remplacements", {}).items():
            d, fb = h(d), h(fb)
            if fb - d < 12:
                raise SystemExit(f"remplacements : {d:06x}..{fb:06x} trop court")
            for o in range(d - 2, d + 12):
                C.pop(("T", o), None)                       # adresses des instructions remplacées
            C["T", d + 2] = sym(nom), "A"
            C["T", d + 8] = A_TEXTE + fb, "T"
        return [(r, o, v & 0xFFFFFFFF, c) for (r, o), (v, c) in C.items()]

    def patch(self, rom_path, sym_path):
        self.analyse()
        self.placement()
        x = self.x
        donnees, ram, pointeurs = self.images()
        syms = self.lit_symboles(sym_path)
        rom = bytearray(open(rom_path, "rb").read())
        A = {"T": syms["crs_texte"], "D": syms["crs_donnees"], "R": syms["crs_ram_init"]}
        A_RAM = syms["crs_ram"] | 0xFF000000
        for nom, a, img in (("crs_texte", A["T"], x.text), ("crs_donnees", A["D"], donnees),
                            ("crs_ram_init", A["R"], ram)):
            if rom[a:a + len(img)] != img:
                raise SystemExit(f"{nom} dans la ROM ne correspond pas à l'image préparée (relancer prepare)")
        # instructions remplacées (tests, plages) : codes, les mêmes pour les deux processeurs
        for a in self.cfg.get("tests_detournes", {}):
            struct.pack_into(">H", rom, A["T"] + h(a), 0x4EB9)
        for d in self.cfg.get("remplacements", {}):
            struct.pack_into(">H", rom, A["T"] + h(d), 0x4EB9)
            struct.pack_into(">H", rom, A["T"] + h(d) + 6, 0x4EF9)
        C = self.corrections(syms, A_RAM)
        for r, o, v, c in C:
            struct.pack_into(">I", rom, A[r] + o, v)
        # correctifs de valeurs (taille de la réserve d'objets, etc.) : [adresse, taille, valeur]
        for a, taille, v in self.cfg.get("correctifs", []):
            a, v = h(a), h(v)
            fmt = {1: ">B", 2: ">H", 4: ">I"}[taille]
            struct.pack_into(fmt, rom, A["T"] + a, v)
        # somme de contrôle de l'en-tête : celle de SGDK date d'avant ces modifications
        struct.pack_into(">H", rom, 0x18E, sum(struct.unpack_from(f">{(len(rom) - 512) // 2}H", rom, 512)) & 0xFFFF)
        open(rom_path, "wb").write(rom)
        print(f"relocations recalculées : {len(C)} ; crs_texte @ {A['T']:06X}, crs_donnees @ {A['D']:06X}, "
              f"crs_ram @ {A_RAM & 0xFFFFFF:06X} ({self.ram_taille} octets)")
        for e in self.erreurs:
            print("ERREUR :", e)


if __name__ == "__main__":
    cmd = sys.argv[1]
    pr = Projet(sys.argv[2])
    if cmd == "prepare":
        pr.prepare()
    elif cmd == "patch":
        pr.patch(sys.argv[3], sys.argv[4])
    elif cmd == "sub":
        pr.reloge_sub(sys.argv[3], sys.argv[4])
    elif cmd == "analyse":
        pr.analyse(); pr.placement(); pr.rapport()

