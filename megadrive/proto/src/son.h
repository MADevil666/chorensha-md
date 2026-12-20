#ifndef SON_H
#define SON_H

#include <genesis.h>

void son_musique(u16 n);        /* F_003590 : numéro de SZ2_BGM.CNF */
void son_musique_stop(void);    /* F_003882 */
void son_musique_fondu(void);   /* F_003872 */
void son_demande(u16 n);        /* F_0034ae : numéro de SZ2_PCM.CNF, joué en fin d'image */
void son_direct(u16 n);         /* F_003500 */
void son_image(void);           /* F_003576 : fin d'image */
void son_raz(void);             /* début de partie : silence */

#endif
