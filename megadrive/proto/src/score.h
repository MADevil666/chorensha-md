#ifndef SCORE_H
#define SCORE_H

#include <genesis.h>

/* table des meilleurs scores (score.c), sauvegardée dans la SRAM */
void score_init(void);                  /* lecture de la SRAM (table d'origine si vide ou abîmée) */
void score_raz(void);                   /* table d'origine, sauvegardée */
u32 score_meilleur(void);               /* high score : premier rang */
/* fin de partie : saisie du nom si le score entre dans la table, puis la table ; etape = D_04a0ee, -1 = jeu fini */
void score_fin(u32 score, s16 etape);
bool score_tableau(void);               /* écran titre sans action : la table, TRUE si un bouton l'interrompt */

#endif