/* Mega-CD utilisé depuis la cartouche (cd.c) : son 68000 calcule la logique, le principal affiche */
#ifndef CD_H
#define CD_H
#include "crs.h"
extern bool crs_cd;             /* un Mega-CD est là et répond */
void cd_demarre(void);
void cd_partie(u16 mode);       /* fin de crs_partie : même début de partie là-bas */
bool cd_image(void);            /* comme crs_image */
#endif
