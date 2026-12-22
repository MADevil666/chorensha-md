/*
	HUD du portage Mega Drive : bande de 64 px à droite de l'aire de jeu (256 px, collée à gauche).

	- Le plan « window » couvre les colonnes 32 à 39 (x >= 256). Ses tuiles sont prioritaires et opaques
	  (noir) : elles cachent le décor (le plan B, de 256 px de large, s'y répète) et les sprites en
	  priorité basse qui débordent à droite de l'aire de jeu, comme le bord de l'écran X68000.
	- Police d'origine (texte.c) : libellés en minuscules (couleur des minuscules de la police), chiffres en
	  majuscules.
	- Valeurs lues directement dans les variables du jeu d'origine (score, high score, vies, bombes, niveau).
	- Le même plan window, étendu à tout l'écran, sert aux menus (menu.c), en priorité basse : les sprites
	  (logo du titre) passent devant.
*/
#include <genesis.h>
#include "hud.h"
#include "texte.h"
#include "crs/crs.h"

#define COL             32              /* première colonne de la bande (x = 256) */
#define LARGEUR         8

static s32 ancien[5];
static bool prioFenetre = TRUE;
#define TITRE           "CHO REN"       /* 7 caractères : centré à la demi-case près (texte_decale) */
static u16 tuileTitre;
static u16 tuilePoints;                 /* point vert, point rouge (texte_points), puis chiffres rouges */

void hud_ecrit(u16 x, u16 y, const char *s) { texte_fenetre(x, y, s, prioFenetre); }

void hud_efface(u16 x, u16 y, u16 l, u16 h)
{
	u16 a = texte_attr(' ', prioFenetre);
	for (u16 j = 0; j < h; j++)
		for (u16 i = 0; i < l; i++) VDP_setTileMapXY(WINDOW, a, x + i, y + j);
}

/* nombre à droite de la bande, sur « chiffres » caractères (zéros de tête) */
static void nombre(u16 ligne, u32 v, u16 chiffres)
{
	char s[LARGEUR + 1];
	for (u16 i = 0; i < LARGEUR; i++) s[i] = ' ';
	s[LARGEUR] = 0;
	for (s16 i = LARGEUR - 1; i >= LARGEUR - chiffres; i--) { s[i] = '0' + (v % 10); v /= 10; }
	hud_ecrit(COL, ligne, s);
}

/* icônes de la police d'origine, comme en haut de l'aire de jeu du X68000 (F_005d36) : une par vaisseau ou
   bombe ; au-delà de la largeur de la bande, une icône suivie du nombre */
#define ICONE_VAISSEAU          4
#define ICONE_BOMBE_HAUT        6
#define ICONE_BOMBE_BAS         7
static void icones(u16 ligne, s32 n, char haut, char bas)
{
	char s[2][LARGEUR + 1];
	if (n < 0) n = 0;
	for (u16 i = 0; i < LARGEUR; i++) { s[0][i] = i < n ? haut : ' '; s[1][i] = i < n ? bas : ' '; }
	if (n > LARGEUR)
	{
		for (u16 i = 1; i < LARGEUR; i++) s[0][i] = s[1][i] = ' ';
		s[0][2] = 'x';
		for (s16 i = LARGEUR - 1; n && i > 2; i--, n /= 10) s[0][i] = '0' + n % 10;
	}
	s[0][LARGEUR] = s[1][LARGEUR] = 0;
	hud_ecrit(COL, ligne, s[0]);
	if (bas) hud_ecrit(COL, ligne + 1, s[1]);
}

u16 hud_tuiles(void) { return texte_tuiles() + sizeof(TITRE) + 2 + 10 + 4; }
void hud_init(u16 tuile)
{
	texte_init(tuile);
	tuileTitre = tuile + texte_tuiles();
	texte_decale(tuileTitre, TITRE);
	tuilePoints = tuileTitre + sizeof(TITRE);
	texte_points(tuilePoints);
	texte_chiffres_rouges(tuilePoints + 2);
	texte_easy(tuilePoints + 12);
}

void hud_nombre_rouge(u16 x, u16 y, u16 v)
{
	u16 a = texte_attr(' ', prioFenetre) & ~TILE_INDEX_MASK, n = 1;
	for (u16 w = v; w >= 10; w /= 10) n++;
	for (u16 i = n; i; i--, v /= 10) VDP_setTileMapXY(WINDOW, a | (tuilePoints + 2 + v % 10), x + i - 1, y);
}

void hud_points(u16 x, u16 y, u16 verts, u16 n)
{
	u16 a = texte_attr(' ', prioFenetre) & ~TILE_INDEX_MASK;
	for (u16 i = 0; i < n; i++) VDP_setTileMapXY(WINDOW, a | (tuilePoints + (i < verts ? 0 : 1)), x + i, y);
}

void hud_easy(u16 x, u16 y)
{
	u16 a = texte_attr(' ', prioFenetre) & ~TILE_INDEX_MASK;
	for (u16 i = 0; i < 4; i++) VDP_setTileMapXY(WINDOW, a | (tuilePoints + 12 + i), x + i, y);
}

void hud_plein_ecran(void)
{
	prioFenetre = FALSE;
	VDP_setWindowHPos(FALSE, 0);
	VDP_setWindowVPos(TRUE, 0);
	hud_efface(0, 0, 40, 28);
}

void hud_bande(void)
{
	hud_efface(COL, 0, LARGEUR, 28);
	hud_ecrit(COL, 1, "hi-score");
	hud_ecrit(COL, 5, "score");
	hud_ecrit(COL, 10, "ships");
	hud_ecrit(COL, 13, "bombs");
	hud_ecrit(COL, 17, "stage");
	/* titre, en majuscules comme le score de l'original, centré dans la bande */
	for (u16 i = 0; i < sizeof(TITRE); i++)
		VDP_setTileMapXY(WINDOW, (texte_attr(' ', prioFenetre) & ~TILE_INDEX_MASK) | (tuileTitre + i), COL + i, 26);
	hud_ecrit(COL, 27, " SHA MD");
	for (u16 i = 0; i < 5; i++) ancien[i] = -1;
	hud_affiche();
}

void hud_jeu(void)
{
	/* bande à droite : window à partir de x = 256 sur toute la hauteur */
	prioFenetre = TRUE;
	VDP_setWindowVPos(FALSE, 0);
	VDP_setWindowHPos(TRUE, COL / 2);
	hud_bande();
}

void hud_message(const char *s)
{
	hud_efface(COL, 24, LARGEUR, 1);
	if (s) hud_ecrit(COL, 24, s);
}

void hud_affiche(void)
{
	s32 v[5];
	v[0] = CRS_L(CRS_OFF_hi_score);
	v[1] = CRS_L(CRS_OFF_score);
	v[2] = CRS_W(CRS_OFF_zanki);                    /* D_05939c : vaisseaux restants (ZANKI BONUS) */
	v[3] = CRS_W(CRS_OFF_bombes);
	v[4] = CRS_W(CRS_OFF_niveau);
	if (v[0] != ancien[0]) nombre(2, v[0], 8);
	if (v[1] != ancien[1]) nombre(6, v[1], 8);
	if (v[2] != ancien[2]) icones(11, v[2], ICONE_VAISSEAU, 0);
	if (v[3] != ancien[3]) icones(14, v[3], ICONE_BOMBE_HAUT, ICONE_BOMBE_BAS);
	if (v[4] != ancien[4])
	{
		/* D_04a0ee : tour (bits 4+ ; bit 5 = GAME LEVEL impossible) et stage (bits 0-3), affichés « tour-stage »
		   comme la table des scores d'origine (F_0011ce : (v >> 4) + 1, v & 15) */
		char s[LARGEUR + 1] = "     1-1";
		s[5] = '1' + ((v[4] >> 4) & 7);
		s[7] = '0' + (v[4] & 15);
		hud_ecrit(COL, 18, s);
	}
	for (u16 i = 0; i < 5; i++) ancien[i] = v[i];
}
