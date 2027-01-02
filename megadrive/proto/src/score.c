/*
	Table des meilleurs scores, d'après F_00132c / F_0011ce de l'original (« best fighters! ») :

	- 10 rangs : score, stage atteint (D_04a0ee : tour bits 4+, stage bits 0-3 ; « all » = jeu fini), nom de 12
	  caractères. Table par défaut : celle de l'original (D_03c2c0, le message des auteurs). Le premier rang donne le
	  high score de la partie (D_04a0a6).
	- À la fin d'une partie (game over ou fin du jeu) : si le score entre dans la table, saisie du nom avec les deux
	  lignes de caractères d'origine (D_03c3b0, D_03c3d0), musique $04 + rang (ou $07 au-delà du 3e), sons $41
	  (curseur) et $40 (caractère) ; puis la table. La saisie de l'original déplace le vaisseau sur les lettres ;
	  ici, la lettre choisie clignote.
	  Croix : choisir ; A ou C : ajouter le caractère ; B : effacer ; Start : terminer (ou 60 s sans rien faire).
	- Sauvegarde dans la SRAM de la cartouche (l'original écrit ETC_DAT/SCORE.DAT) : seulement la table, pas le
	  point de reprise de CONTINUE. La ROM dépasse 2 Mo : la SRAM, en $200000, n'est visible que le temps de
	  l'accès (registre $A130F1, SRAM_enable / SRAM_disable), interruptions coupées et Z80 arrêté (le pilote son
	  lit ses échantillons dans la ROM).
*/
#include <genesis.h>
#include "score.h"
#include "hud.h"
#include "texte.h"
#include "son.h"
#include "crs/crs.h"

extern const u8 crs_donnees[];
#define DONNEE(a)       (crs_donnees + ((a) - 0x3c104))

#define RANGS           10
#define NOM             12
#define TOUT            (-1)            /* stage « all » : jeu fini */
typedef struct { u32 score; s16 etape; char nom[NOM]; } Rang;
static Rang rangs[RANGS];

/* ------------------------------------------------------------------ table, SRAM */
static void defauts(void)
{
	const u8 *d = DONNEE(0x3c2c0);
	for (u16 i = 0; i < RANGS; i++, d += 0x18)
	{
		rangs[i].score = ((u32)d[0] << 24) | ((u32)d[1] << 16) | ((u32)d[2] << 8) | d[3];
		rangs[i].etape = (d[6] << 8) | d[7];
		memset(rangs[i].nom, 0, NOM);
		for (u16 k = 0; k < NOM && d[8 + k]; k++) rangs[i].nom[k] = d[8 + k];
	}
}

#define MAGIE           "CRS1"
#define TAILLE_RANG     (4 + 2 + NOM)
#define TAILLE          (4 + RANGS * TAILLE_RANG + 2)

static u16 somme(const u8 *b, u16 n)
{
	u16 s = 0x5A17;
	for (u16 i = 0; i < n; i++) s = (u16)((s << 1) | (s >> 15)) + b[i];
	return s;
}

static void vers_octets(u8 *b)
{
	memcpy(b, MAGIE, 4);
	u8 *p = b + 4;
	for (u16 i = 0; i < RANGS; i++)
	{
		u32 s = rangs[i].score;
		*p++ = s >> 24; *p++ = s >> 16; *p++ = s >> 8; *p++ = s;
		*p++ = (u16)rangs[i].etape >> 8; *p++ = rangs[i].etape;
		memcpy(p, rangs[i].nom, NOM); p += NOM;
	}
	u16 s = somme(b, TAILLE - 2);
	*p++ = s >> 8; *p = s;
}

static bool depuis_octets(const u8 *b)
{
	for (u16 i = 0; i < 4; i++) if (b[i] != MAGIE[i]) return FALSE;
	if (somme(b, TAILLE - 2) != ((b[TAILLE - 2] << 8) | b[TAILLE - 1])) return FALSE;
	const u8 *p = b + 4;
	for (u16 i = 0; i < RANGS; i++, p += TAILLE_RANG)
	{
		rangs[i].score = ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3];
		rangs[i].etape = (p[4] << 8) | p[5];
		memcpy(rangs[i].nom, p + 6, NOM);
	}
	return TRUE;
}

/* accès à la SRAM : voir l'en-tête */
static void sram_acces(u8 *b, bool ecrit)
{
	SYS_disableInts();
	bool pris = Z80_getAndRequestBus(TRUE);
	if (ecrit)
	{
		SRAM_enable();
		for (u16 i = 0; i < TAILLE; i++) SRAM_writeByte(i, b[i]);
	}
	else
	{
		SRAM_enableRO();
		for (u16 i = 0; i < TAILLE; i++) b[i] = SRAM_readByte(i);
	}
	SRAM_disable();
	if (!pris) Z80_releaseBus();
	SYS_enableInts();
}

static void sauve(void)
{
	u8 b[TAILLE];
	vers_octets(b);
	sram_acces(b, TRUE);
}

void score_init(void)
{
	u8 b[TAILLE];
	sram_acces(b, FALSE);
	if (!depuis_octets(b))
	{
		defauts();
		sauve();
	}
}

void score_raz(void)
{
	defauts();
	sauve();
}

u32 score_meilleur(void) { return rangs[0].score; }

/* ------------------------------------------------------------------ affichage (F_0011ce) */
#define X0              4
#define Y_TABLE         5               /* premier rang ; un rang toutes les 2 lignes */
#define X_NOM           (X0 + 23)

static void decimal(char *s, u32 v, u16 n, char tete)
{
	for (s16 i = n - 1; i >= 0; i--) { s[i] = (v || i == n - 1) ? (char)('0' + v % 10) : tete; v /= 10; }
	s[n] = 0;
}

static void ecrit_nom(u16 i, u16 y)
{
	char s[NOM + 1];
	for (u16 k = 0; k < NOM; k++) s[k] = rangs[i].nom[k] ? rangs[i].nom[k] : ' ';
	s[NOM] = 0;
	hud_ecrit(X_NOM, y, s);
}

static void ecrit_rang(u16 i)
{
	u16 y = Y_TABLE + 2 * i;
	char s[12];
	hud_ecrit(X0, y, "no.");
	decimal(s, i + 1, 2, ' ');
	hud_ecrit(X0 + 3, y, s);
	decimal(s, rangs[i].score, 8, '0');
	hud_ecrit(X0 + 7, y, s);
	if (rangs[i].etape == (s16)TOUT) hud_ecrit(X0 + 17, y, "all");
	else
	{
		/* comme le HUD : tour-stage */
		s[0] = '1' + ((rangs[i].etape >> 4) & 7);
		s[1] = '-';
		s[2] = '0' + (rangs[i].etape & 15);
		s[3] = 0;
		hud_ecrit(X0 + 17, y, s);
	}
	ecrit_nom(i, y);
}

static void ecrit_table(void)
{
	hud_plein_ecran();
	hud_ecrit(13, 1, "best fighters!");
	hud_ecrit(X0, 3, " rank    score   stage player");
	for (u16 i = 0; i < RANGS; i++) ecrit_rang(i);
}

/* plus aucun sprite (vaisseau, ennemis, texte du jeu) */
static void sprites_efface(void)
{
	texte_efface();
	crs_tampons_vides();
	crs_spr_affiche();
}

/* ------------------------------------------------------------------ saisie du nom (F_00132c) */
#define COL_GRILLE      7
#define LIGNE_GRILLE    25
#define LARGEUR         26
#define DUREE_MAX       (60 * 60)

static char grille(u16 x, u16 y)
{
	return DONNEE(y ? 0x3c3d0 : 0x3c3b0)[x];
}

static void case_grille(u16 x, u16 y, bool allume)
{
	char c[2] = { grille(x, y), 0 };
	if (allume) c[0] = c[0] == ' ' ? '_' : c[0];
	else if (c[0] != ' ') c[0] = ' ';
	hud_ecrit(COL_GRILLE + x, LIGNE_GRILLE + y, c);
}

static void saisie(u16 r)
{
	Rang *n = &rangs[r];
	u16 y = Y_TABLE + 2 * r, lg = 0, cx = 0, cy = 0, image = 0, attente = 0, repete = 0;
	u16 ancien = JOY_readJoypad(JOY_1);
	hud_ecrit(X_NOM, y, (const char *)DONNEE(0x3c28a));    /* « ~~~~~~~~~~~~ » */
	for (u16 l = 0; l < 2; l++)
	{
		char s[LARGEUR + 1];
		memcpy(s, DONNEE(l ? 0x3c3d0 : 0x3c3b0), LARGEUR);
		s[LARGEUR] = 0;
		hud_ecrit(COL_GRILLE, LIGNE_GRILLE + l, s);
	}
	hud_ecrit(5, 27, "a:enter  b:delete  start:end");
	while (attente < DUREE_MAX)
	{
		bool clignote = (image >> 3) & 1;
		case_grille(cx, cy, clignote);
		if (lg < NOM)
		{
			char c[2] = { clignote ? grille(cx, cy) : '~', 0 };
			if (c[0] == ' ' && clignote) c[0] = '_';
			hud_ecrit(X_NOM + lg, y, c);
		}
		SYS_doVBlankProcess();
		image++;
		attente++;
		u16 j = JOY_readJoypad(JOY_1), a = j & ~ancien;
		ancien = j;
		/* croix : répétition après 16 images, une image sur deux (-$9c de F_00132c) */
		u16 dir = j & (BUTTON_UP | BUTTON_DOWN | BUTTON_LEFT | BUTTON_RIGHT);
		if (a & dir) repete = 0;
		else if (dir && ++repete > 16 && (repete & 1)) a |= dir;
		if (!a) continue;
		attente = 0;
		if (a & (BUTTON_UP | BUTTON_DOWN | BUTTON_LEFT | BUTTON_RIGHT))
		{
			case_grille(cx, cy, TRUE);
			if (a & BUTTON_LEFT) cx = cx ? cx - 1 : LARGEUR - 1;
			if (a & BUTTON_RIGHT) cx = cx + 1 < LARGEUR ? cx + 1 : 0;
			if (a & (BUTTON_UP | BUTTON_DOWN)) cy ^= 1;
			image = 8;
			son_direct(0x41);
		}
		if (a & BUTTON_START) break;
		if ((a & (BUTTON_A | BUTTON_C)) && lg < NOM)
		{
			n->nom[lg] = grille(cx, cy);
			char c[2] = { n->nom[lg], 0 };
			hud_ecrit(X_NOM + lg, y, c);
			lg++;
			son_direct(0x40);
		}
		if ((a & BUTTON_B) && lg)
		{
			if (lg < NOM) hud_ecrit(X_NOM + lg, y, "~");
			lg--;
			n->nom[lg] = 0;
			son_direct(0x40);
		}
	}
	case_grille(cx, cy, TRUE);
	/* espaces de fin retirés */
	while (lg && n->nom[lg - 1] == ' ') n->nom[--lg] = 0;
	for (u16 k = lg; k < NOM; k++) n->nom[k] = 0;
	ecrit_nom(r, y);
}

void score_fin(u32 score, s16 etape)
{
	sprites_efface();
	s16 r = -1;
	for (u16 i = 0; i < RANGS; i++)
		if (score > rangs[i].score) { r = i; break; }
	if (r >= 0)
	{
		for (s16 i = RANGS - 1; i > r; i--) rangs[i] = rangs[i - 1];
		rangs[r].score = score;
		rangs[r].etape = etape;
		memset(rangs[r].nom, 0, NOM);
	}
	son_musique_stop();
	son_musique(r >= 0 && r < 3 ? 4 + r : 7);
	ecrit_table();
	crs_spr_blanc(0);                            /* après le fondu au blanc de la fin du jeu */
	if (r >= 0)
	{
		saisie(r);
		sauve();
		hud_efface(0, LIGNE_GRILLE, 40, 3);
	}
	/* la table, jusqu'à un bouton (au plus 10 s) */
	u16 ancien = JOY_readJoypad(JOY_1);
	for (u16 k = 0; k < 600; k++)
	{
		SYS_doVBlankProcess();
		u16 j = JOY_readJoypad(JOY_1), a = j & ~ancien;
		ancien = j;
		if (k > 30 && (a & (BUTTON_A | BUTTON_B | BUTTON_C | BUTTON_START))) break;
	}
	son_musique_fondu();
}

/* écran titre sans action (F_002dac, L_002f90) : la table pendant $100 images avant la démonstration ;
   TRUE si un bouton l'a interrompue (retour au menu) */
bool score_tableau(void)
{
	ecrit_table();
	u16 ancien = JOY_readJoypad(JOY_1);
	for (u16 k = 0; k < 0x100; k++)
	{
		SYS_doVBlankProcess();
		u16 j = JOY_readJoypad(JOY_1), a = j & ~ancien;
		ancien = j;
		if (a) return TRUE;
	}
	return FALSE;
}