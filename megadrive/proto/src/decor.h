/*
	Moteur de défilement du décor, porté de SZ2.X (F_0056ae, F_005574).
	Deux couches : 0 = map.bg0 (plan A, devant), 1 = map.bg1 (plan B, derrière).
	L'état est celui du jeu d'origine (variables dans crs_ram) ; référence : tools/decor_sim.py.
*/
#ifndef DECOR_H
#define DECOR_H

#include <genesis.h>

void decor_init(u16 tileBase);                 /* charge les tuiles des blocs (écran éteint) */
void decor_remplit(void);                      /* F_005574 : remplit l'anneau depuis le curseur */
void decor_image(void);                        /* F_0056ae : une image de logique */
void decor_affiche(void);                      /* registres de défilement vertical */
void decor_plan_a(bool pris);
void decor_fondu_a(bool visible);           /* dissolution de la couche 0 (avant / après un boss sur le plan A) */
bool decor_fondu_fini(void);
void decor_bonus(void);                       /* décompte de fin de stage : le fond revient (texte.c) */                  /* plan A pris par le boss final (crs_plan.c) : couche 0 suspendue */
u16  decor_tuiles(void);
void decor_sh(bool permis);                    /* shadow/highlight permis (en jeu seulement) */
void decor_vbl(void);                          /* au retour de trame : registre du mode shadow/highlight */
bool decor_ligne_libre(void);                  /* boss sur le plan A : le décor tient sur PAL2, PAL3 est au boss */
u16 *crs_plan_tampon(bool vide);                /* crs_plan.c : copie du plan A, 64 x 32 mots, tant que le boss n'y est pas */
extern u16 decor_octets;                       /* tuiles envoyées par DMA à cette image (budget de crs_spr.c) */
extern volatile u16 decor_sans_sh;                      /* 1 : jamais de shadow/highlight */

#endif
