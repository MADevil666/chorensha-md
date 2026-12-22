#ifndef HUD_H
#define HUD_H

#include <genesis.h>

/* nombre de tuiles VRAM utilisées par le HUD à partir de la tuile passée à hud_init (police d'origine,
   caractères 0..31 ; les autres remplacent la police SGDK) */
u16 hud_tuiles(void);
void hud_init(u16 tuile);

/* plan window : bande de droite pendant le jeu (priorité haute), ou tout l'écran (menus, priorité basse) */
void hud_jeu(void);
void hud_plein_ecran(void);
void hud_bande(void);                  /* libellés et valeurs de la bande de droite, sans changer le window */
void hud_affiche(void);
void hud_message(const char *s);       /* ligne de message de la bande (NULL : efface) */

/* texte dans le plan window (colonnes 0..39, lignes 0..27), police d'origine */
void hud_ecrit(u16 x, u16 y, const char *s);
void hud_efface(u16 x, u16 y, u16 l, u16 h);
/* jauge : n points à partir de (x, y), les « verts » premiers en vert, les autres en rouge */
void hud_easy(u16 x, u16 y);               /* « [EASY] » étroit : 4 cases */
void hud_points(u16 x, u16 y, u16 verts, u16 n);
/* nombre en chiffres rouges (couleur des minuscules : valeurs entre crochets des menus) */
void hud_nombre_rouge(u16 x, u16 y, u16 v);

#endif
