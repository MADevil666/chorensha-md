#ifndef TEXTE_H
#define TEXTE_H

#include <genesis.h>

/* police d'origine (XSP_DAT/SZ_TEXT.pcg) : caractères 32..127 sur la police SGDK (TILE_FONT_INDEX), 0..31 à
   partir de « tuile » ; fond noir opaque (plan window : HUD, menus) */
void texte_init(u16 tuile);
u16  texte_tuiles(void);
u16  texte_attr(char c, bool prio);
/* chaîne décalée d'une demi-case à droite : strlen(s) + 1 tuiles chargées à partir de « tuile » */
void texte_decale(u16 tuile, const char *s);
/* deux tuiles « point » (vert, rouge) à partir de « tuile », fond noir opaque : jauges du menu CONFIGURE */
void texte_easy(u16 tuile);               /* « [EASY] » étroit : 4 tuiles */
void texte_points(u16 tuile);
/* chiffres 0 à 9 en rouge (couleurs des minuscules) : 10 tuiles à partir de « tuile » */
void texte_chiffres_rouges(u16 tuile);
/* écrit dans le plan window ; '\n' revient à la colonne x de la ligne suivante */
void texte_fenetre(u16 x, u16 y, const char *s, bool prio);

/* couche texte du X68000 (texte écrit par le code d'origine : début de niveau, bonus de fin de niveau...) :
   grille de 32 x 32 caractères, affichée en sprites par-dessus le jeu */
void texte_efface(void);
void texte_ecrit(s16 x, s16 y, const char *s);
VDPSprite *texte_sprites(VDPSprite *out);
void texte_libere(u16 t0, u16 t1);              /* tuiles reprises par le cache des motifs */

#endif
