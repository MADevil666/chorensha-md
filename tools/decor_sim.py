"""Simulation de référence du moteur de décor de SZ2.X (F_0056ae, F_005574, F_0058de, F_005906)
et vérification contre les relevés MAME.

Modèle (deux couches : 0 = map.bg0, plan graphique page 0 ; 1 = map.bg1, page 1) :
  - vitesse (1/256 px/image) qui rejoint la vitesse cible de 1/256 par image ;
  - position pos (1/256 px) ; registre de défilement Y = pos >> 8 (ligne VRAM affichée en haut) ;
  - quand le décor descend, pour chaque ligne v franchie (de l'ancienne à la nouvelle position, exclue)
    et si v % 4 == 0 : on dessine la colonne de blocs c = (v >> 2) & 7 de la rangée de blocs du curseur
    dans la tranche VRAM ((v >> 5) - 2) & 15 (tranches de 32 lignes, anneau de 512 lignes) ;
    si c == 0, le curseur passe à la rangée suivante : rangée - 1, ou retour au début de boucle
    (ou segment suivant en attente) quand la fin de boucle est atteinte ;
  - remplissage initial (F_005574) : tranche (k - 2) & 15 <- rangée (curseur + k), k = 0..15.
Rangées de blocs négatives : modulo 1024 (hauteur de la carte en blocs de 32 px).

Usage : python -I decor_sim.py <moteur_decor.tsv> <image_debut> <image_fin> [XSP_DAT gvram_N.bin:N ...]
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MAP_ROWS = 1024


class Couche:
    def __init__(self, vit):
        self.cible = vit
        self.vit = vit
        self.pos = 0
        self.ecran = 0
        self.curseur = 0          # en pixels (rangée de blocs << 5)
        self.debut = self.fin = 0
        self.suiv_debut = self.suiv_fin = 0
        self.attente = 0
        self.vram = [None] * 16   # tranche -> rangée de blocs (pour la vérification)
        self.dessins = []         # (colonne, tranche, rangée) de l'image courante

    def boucle(self, a, b):                     # F_0058de(a, b)
        d0 = -(a << 4)
        self.debut = d0
        self.fin = d0 - b

    def remplir(self):                           # F_005574
        for k in range(16):
            self.vram[(k - 2) & 15] = (self.curseur >> 5) + k

    def image(self):                             # une image de F_0056ae
        self.dessins = []
        if self.vit < self.cible:
            self.vit += 1
        if self.vit > self.cible:
            self.vit -= 1
        old = self.pos >> 8
        self.pos += self.vit
        new = self.pos >> 8
        n = old - new
        for d6 in range(n - 1, -1, -1):
            v = self.ecran - (n - 1) + d6
            if v & 3:
                continue
            col = (v >> 2) & 7
            rang = self.curseur >> 5
            tranche = ((v >> 5) - 2) & 15
            self.dessins.append((col, tranche, rang))
            if col == 7:
                self.vram[tranche] = rang
            if col == 0:
                if rang == self.fin:
                    if self.attente == 0:
                        rang = self.debut
                    else:
                        self.attente = 0
                        rang = self.suiv_debut
                        self.fin = self.suiv_fin
                        self.debut = rang
                rang -= 1
                self.curseur = rang << 5
        self.ecran = new


def niveau_init(couches, niveau):
    """boucle_jeu, début de niveau : F_005998, F_005906((niveau-1)*8, 16), F_005574."""
    for c, v in zip(couches, (-1024, -256)):
        c.__init__(v)
        c.boucle((niveau - 1) * 8, 16)
        c.curseur = c.fin << 5
        c.remplir()


def charge_releve(path):
    L = open(path).read().split("\n")
    h = L[0].split("\t")
    return {int(l.split("\t")[0]): dict(zip(h, map(int, l.split("\t")))) for l in L[1:] if l}


def evenements(rel, debut, fin):
    """Événements du script de niveau vus dans le relevé : changements de boucle et de vitesse cible."""
    ev = []
    prev = rel[debut]
    for f in range(debut + 1, fin + 1):
        d = rel.get(f)
        if d is None:
            continue
        if (d["debut0"], d["fin0"]) != (prev["debut0"], prev["fin0"]) and d["attente0"] == 0:
            ev.append((f, "boucle", -d["debut0"] >> 4, d["debut0"] - d["fin0"]))
        if (d["cible0"], d["cible1"]) != (prev["cible0"], prev["cible1"]):
            ev.append((f, "cibles", d["cible0"], d["cible1"]))
        prev = d
    return ev


def main(tsv, debut, fin, *gv):
    debut, fin = int(debut), int(fin)
    rel = charge_releve(tsv)
    ev = evenements(rel, debut, fin)
    print("événements :", ev)
    couches = [Couche(-1024), Couche(-256)]
    niveau_init(couches, 1)
    evd = {}
    for e in ev:
        evd.setdefault(e[0], []).append(e)
    # Le jeu peut exécuter 0, 1 ou 2 pas de logique par image vidéo (attente, ralentissements) :
    # on avance la simulation pas à pas jusqu'à retrouver la position relevée, puis on compare.
    import copy
    ok = tot = 0
    premier = None
    vram_at = {}
    pas_total = 0
    journal = []                      # (pas, événement) pour le script du prototype
    for f in range(debut + 1, fin + 1):
        d = rel.get(f)
        if d is None:
            continue
        # chaque couche séparément : le relevé peut tomber au milieu de la mise à jour des deux couches
        for i in range(2):
            essai = copy.deepcopy(couches[i])
            k = 0
            while essai.pos != d[f"pos{i}"] and k < 4:
                essai.image()
                k += 1
            if essai.pos == d[f"pos{i}"]:
                couches[i] = essai
                if i == 0:
                    pas_total += k
        # le script du niveau s'exécute après le moteur de décor dans l'image : événements appliqués ensuite
        for e in evd.get(f, []):
            journal.append((pas_total, e))
            if e[1] == "boucle":
                for c in couches:
                    c.boucle(e[2], e[3])
            else:
                couches[0].cible, couches[1].cible = e[2], e[3]
        tot += 1
        same = all((c.pos, c.curseur, c.vit) == (d[f"pos{i}"], d[f"curseur{i}"], d[f"vit{i}"])
                   for i, c in enumerate(couches))
        ok += same
        if not same and premier is None:
            premier = (f, [(c.pos, c.curseur, c.vit) for c in couches],
                       [(d[f"pos{i}"], d[f"curseur{i}"], d[f"vit{i}"]) for i in range(2)])
        vram_at[f] = [list(c.vram) for c in couches], [c.ecran for c in couches]
    print(f"images identiques (position, curseur, vitesse des 2 couches) : {ok}/{tot}, pas du moteur : {pas_total}")
    print("script du niveau en pas du moteur :", journal)
    if premier:
        print("premier écart :", premier)
    if gv:
        from analyse_defilement import layer_indices
        xsp = gv[0]
        lays = [layer_indices(xsp, "bg0"), layer_indices(xsp, "bg1")]
        for spec in gv[1:]:
            path, fr = spec.rsplit(":", 1)
            fr = int(fr)
            g = np.frombuffer(open(path, "rb").read(), dtype=">u2")
            pages = [(g[:512 * 512] & 0xFF).reshape(512, 512), (g[512 * 512:] & 0xFF).reshape(512, 512)]
            vr, ecr = vram_at[fr]
            for i in range(2):
                top = ecr[i] & 511
                diff = 0
                for j in range(256):
                    y = (top + j) & 511
                    rang = vr[i][y >> 5]
                    if rang is None:
                        continue
                    mrow = ((rang % MAP_ROWS) << 5) + (y & 31)
                    diff += int(np.count_nonzero(pages[i][y, :256] != lays[i][mrow]))
                print(f"image {fr}, couche {i} : pixels différents à l'écran entre la VRAM réelle et le modèle : {diff}")


if __name__ == "__main__":
    main(*sys.argv[1:])
