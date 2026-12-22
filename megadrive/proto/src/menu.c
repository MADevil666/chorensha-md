/*
	Écran titre, configuration et crédits, repris de l'écran titre d'origine (F_002dac) :

	- Titre : le logo (objet XSP n° 0, title.xsp) monte du bas de l'écran pendant 64 images (y = y * 15 / 16),
	  puis le menu START / CONTINUE / CONFIGURE / CREDITS (« exit », retour au DOS, n'a pas de sens ici), curseur =
	  caractère 5 de la police. Sans action pendant $180 images : la table des scores ($100 images, score.c), puis la démonstration. Sons : $41 au
	  déplacement du curseur, $40 à la validation.
	  L'écran X68000 est montré à partir de la ligne 0 (en jeu : ligne 16), pour voir le logo en entier.
	- CONFIGURE (F_00238c) : réglages d'origine qui ont un sens sur Mega Drive (GAME LEVEL, boutons, MUTE SE,
	  MUTE BGM, SE TEST, MUSIC TEST), HI-SCORES (remise à zéro de la table des scores : deux appuis sur A), ceux du menu caché « kakushi mode » (F_0029b8 : MUTEKI, STAGE, ACCHO,
	  TD_SPEED, JK_SPEED, BOSS_ONLY ; même pas) et ceux du portage (POWER, EFFECTS, BOSS PLANE : boss final sur le plan A, crs_plan.c ;
	  TURRETS : tourelles du stage 5 pré-composées ; SHADOW : décor en shadow/highlight, decor.c), avec des jauges NO FLICKER / SPEED / QUALITY (vert = mieux).
	  Libellés du menu caché rendus lisibles : MUTEKI [on]/[off] (invincibilité), STAGE 1 à 7, ACCHO = 2ND LOOP
	  [on]/[off] (deuxième tour), TD_SPEED = BULLET SPEED (vitesse des tirs ennemis : TD = teki-dan, elle met à
	  l'échelle la table des vitesses lue par les tirs, F_005170), JK_SPEED = SHIP SPEED (vitesse du vaisseau :
	  JK = jiki), BOSS_ONLY = BOSS ONLY [on]/[off]. Les deux vitesses sont affichées en facteur de la valeur
	  d'origine ($10 et $30 : x1.0).
	  STAGE / ACCHO / TD_SPEED / JK_SPEED / BOSS_ONLY modifient aussi le point de reprise (CONTINUE), comme
	  l'original.
	- CREDITS (ecran_credits) : le texte d'origine.
	Haut/bas : choix ; gauche/droite : modifier ; A/C : valider ou modifier ; B ou Start : retour.
*/
#include <genesis.h>
#include "menu.h"
#include "hud.h"
#include "texte.h"
#include "son.h"
#include "score.h"
#include "crs/crs.h"

extern const u8 crs_donnees[];
#define DONNEE(a)       ((const char *)crs_donnees + ((a) - 0x3c104))

/* outils MAME (scripts de tools/mame) : 1 = passer le titre, la démonstration démarre tout de suite */
u16 crs_sans_titre __attribute__((used));

#define ATTENTE_DEMO    0x180
#define CURSEUR         "\x05"
#define VALIDE          (BUTTON_A | BUTTON_C)

static u16 ancienJ;
static u16 lit_appui(void)
{
	u16 j = JOY_readJoypad(JOY_1), a = j & ~ancienJ;
	ancienJ = j;
	return a;
}

/* Logo MD (tools/logo_md.py, demande de l'utilisateur) à la place de « 68K » sous le titre (pièces de l'objet 0
   retirées par tools/paires_frm.py) : sprites Mega Drive qui montent avec le titre. Tuiles empruntées au cache
   des motifs pendant l'écran titre. Position : celle de « 68K », logo en place (y = 0). */
#include "logo_md.h"
#define LOGO_MD_X       144
#define LOGO_MD_Y       100
static VDPSprite logoMd[LOGO_MD_SPRITES];
static u16 tuileLogoMd;

/* logo : objet XSP 0, attributs $13F (palette 1), x = $400 / 64 ; + 16 lignes (écran montré dès la ligne 0) */
static void logo(s16 y)
{
	crs_tampons_vides();
	crs_spr_nsupp = 0;
	if (y >= 0)
	{
		CrsObjet *o = crs_obj_tampon;
		o->x = 0x400 >> 6;
		o->y = y + 16;
		o->numero = 0;
		o->attr = 0x13F;
		crs_obj_ptr = o + 1;
		if (tuileLogoMd)
		{
			for (u16 i = 0; i < LOGO_MD_SPRITES; i++)
			{
				const u8 *s = logo_md_sprites[i];
				logoMd[i].x = 128 + LOGO_MD_X + s[0];
				logoMd[i].y = 128 + LOGO_MD_Y + y + s[1];
				logoMd[i].size_link = SPRITE_SIZE(s[2], s[3]) << 8;
				logoMd[i].attribut = TILE_ATTR_FULL(s[4] ^ 2, FALSE, FALSE, FALSE, tuileLogoMd + s[5]);
			}
			crs_spr_supp = logoMd;
			crs_spr_nsupp = LOGO_MD_SPRITES;
		}
	}
	crs_spr_affiche();
}

static void hexa(char *s, u16 v, u16 n)
{
	static const char h[] = "0123456789ABCDEF";
	for (s16 i = n - 1; i >= 0; i--, v >>= 4) s[i] = h[v & 15];
	s[n] = 0;
}

/* facteur n / d en « x1.0 », « x1.5 », « x1.25 », « x0.17 » (arrondi au centième, au moins une décimale) */
static void facteur(char *s, u16 n, u16 d)
{
	u16 c = (n * 100 + d / 2) / d, e = c / 100, f = c % 100;
	*s++ = 'x';
	if (e >= 10) *s++ = '0' + e / 10;
	*s++ = '0' + e % 10;
	*s++ = '.';
	*s++ = '0' + f / 10;
	if (f % 10) *s++ = '0' + f % 10;
	*s++ = ' ';                         /* efface le chiffre d'une valeur plus longue */
	*s = 0;
}

/* ------------------------------------------------------------------ CREDITS */
static void credits(void)
{
	logo(-1);
	hud_plein_ecran();
	/* texte d'origine, chaque ligne centrée sur les 40 colonnes (le HUD n'est pas montré ici), puis le portage
	   (demande de l'auteur du portage) en rubrique du même modèle */
	u16 y = 2;
	for (const char *p = DONNEE(0x3c5a0); *p; y++)
	{
		char l[41];
		u16 n = 0;
		while (*p == ' ') p++;
		while (*p && *p != '\n') { if (*p != '\r' && n < 40) l[n++] = *p; p++; }
		if (*p) p++;
		while (n && l[n - 1] == ' ') n--;
		l[n] = 0;
		if (n) hud_ecrit((40 - n) >> 1, y, l);
	}
	hud_ecrit((40 - 19) >> 1, y + 2, "- mega drive port -");
	hud_ecrit((40 - 7) >> 1, y + 4, "MADevil");
	while (TRUE)
	{
		SYS_doVBlankProcess();
		if (lit_appui() & (VALIDE | BUTTON_B | BUTTON_START)) break;
	}
	son_direct(0x40);
}

/* ------------------------------------------------------------------ CONFIGURE */
enum {
	C_NIVEAU, C_BOUTONS, C_MUET_SE, C_MUET_BGM, C_SE, C_MUSIQUE, C_RAZ,
	C_MUTEKI, C_STAGE, C_ACCHO, C_TD, C_JK, C_BOSS,
	C_PUISSANCE, C_EFFETS, C_PLAN, C_TOURELLES, C_OMBRE, C_SORTIE, C_NB
};
/* une ligne vide sous le titre et avant EXIT ; tout le texte en colonne 7 (les jauges finissent en colonne 38) */
static const u8 lignes[C_NB] = { 4, 5, 6, 7, 8, 9, 10, 13, 14, 15, 16, 17, 18, 21, 22, 23, 24, 25, 27 };
static const char * const noms[C_NB] = {
	"GAME LEVEL", "", "MUTE SE", "MUTE BGM", "SE TEST    0x", "MUSIC TEST 0x", "HI-SCORES",
	"MUTEKI", "STAGE", "2ND LOOP", "BULLET SPEED", "SHIP SPEED", "BOSS ONLY",
	"POWER", "EFFECTS", "BOSS PLANE", "TURRETS", "SHADOW", "exit"
};
static u16 seTest, musiqueTest;
static u16 razEtat;            /* HI-SCORES : 0 [reset], 1 [sure?], 2 [done] */

/* code de l'écran titre : réglages cachés visibles */
bool menu_code_ok;
static const u16 code[] = { BUTTON_UP, BUTTON_UP, BUTTON_DOWN, BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT, BUTTON_LEFT, BUTTON_RIGHT };
#define CODE_N  (sizeof(code) / sizeof(code[0]))
static u16 codePos;
static void code_appui(u16 a)
{
	if (menu_code_ok) return;
	if (a & code[codePos]) codePos++;
	else if (a & BUTTON_UP) codePos = codePos == 2 ? 2 : 1;     /* haut de trop : le code peut encore suivre */
	else codePos = 0;
	if (codePos == CODE_N)
	{
		menu_code_ok = TRUE;
		son_direct(0x30);
	}
}
/* le menu caché (kakushi mode) n'apparaît qu'avec le code ; sans lui, la partie MEGA DRIVE remonte à sa place */
static bool visible(u16 i) { return menu_code_ok || i < C_MUTEKI || i >= C_PUISSANCE; }
static u16 ligne(u16 i) { return menu_code_ok || i < C_PUISSANCE ? lignes[i] : lignes[i] - 8; }

static void valeur(u16 i)
{
	static const char * const effets[CRS_EFFETS_NB] = { "FULL  ", "LIGHT ", "MIN   ", "AUTO  " };
	CrsOptions *o = &crs_options;
	char v[16];
	const char *t = v;
	u16 x = 20;
	switch (i)
	{
	case C_NIVEAU: t = o->niveau_jeu ? "[impossible]" : "[normal]    "; x = 18; break;
	case C_BOUTONS: t = o->boutons ? "SHOT=B BOMB=A AUTO=C" : "SHOT=A BOMB=B AUTO=C"; x = 7; break;
	case C_MUET_SE: t = o->muet_se ? "[on] " : "[off]"; break;
	case C_MUET_BGM: t = o->muet_bgm ? "[on] " : "[off]"; break;
	case C_SE: hexa(v, seTest, 2); break;
	case C_MUSIQUE: hexa(v, musiqueTest, 2); break;
	case C_RAZ: t = razEtat == 0 ? "[reset]" : razEtat == 1 ? "[sure?]" : "[done] "; x = 18; break;
	case C_MUTEKI: t = o->muteki ? "[on] " : "[off]"; break;
	case C_STAGE: t = "[ ]"; break;                             /* chiffre rouge posé après */
	case C_ACCHO: t = o->suite[2] >> 4 ? "[on] " : "[off]"; break;
	case C_TD: facteur(v, o->td, 0x10); break;                  /* vitesse d'origine : $10 */
	case C_JK: facteur(v, o->vitesse, 0x30); break;             /* vitesse d'origine : $30 */
	case C_BOSS: t = o->boss_seul ? "[on] " : "[off]"; break;
	case C_PUISSANCE: v[0] = '0' + o->puissance; v[1] = 0; break;
	case C_EFFETS:
		t = effets[o->effets];
		/* au milieu de la marge (colonnes 0 à 5), à gauche du curseur : un tiers de tirs ennemis en moins, plus la difficulté d'origine */
		if (o->effets == CRS_EFFETS_MINIMUM) hud_easy(1, ligne(i));
		else hud_efface(1, ligne(i), 4, 1);
		break;
	case C_PLAN: t = o->plan_boss ? "[on] " : "[off]"; break;
	case C_TOURELLES: t = o->tourelles ? "[merged]" : "[normal]"; break;
	case C_OMBRE: t = o->ombre ? "[on] " : "[off]"; break;
	default: return;
	}
	if (i == C_SE || i == C_MUSIQUE || (i >= C_MUTEKI && i <= C_BOSS)) x = 20;
	hud_ecrit(x, ligne(i), t);
	if (i == C_STAGE) hud_nombre_rouge(x + 1, ligne(i), o->suite[2] & 15);
}

/* jauges des réglages MEGA DRIVE (à droite, colonnes 29 à 38) : NO FLICKER (peu de sprites qui clignotent), SPEED
   (fluidité), QUALITY (fidélité à l'original) ; JAUGE points, les verts = mieux. SPEED : environ un point pour 3,5 %
   d'images vidéo en plus. Mesures sous MAME (2026-12-22, avec l'avance de la logique de main.c ; tools/recomp/cadence.py,
   même partie au pilote automatique ; « coupés » = images où des tirs ou des ennemis alternent) :
   - EFFECTS, stages 1 à 7, 4000 étapes chacun : FULL / LIGHT / MIN = 31652 / 30481 / 29516 images vidéo (+7,2 %,
     +3,3 %, 0) ; effets qui alternent 9650 / 1137 / 223 images ; tirs ou ennemis coupés 2325 / 716 / 447 (surtout
     stages 5 et 6) ; qualité : tout / 1 boule d'explosion sur 5, 1 impact et 1 gros débris sur 2, 1 débris fin sur 4 /
     1 boule sur 9, 1 impact et 1 gros débris sur 4, 1 débris fin sur 8, un tiers de tirs ennemis et d'explosions de
     boss en moins ;
   - EFFECTS AUTO, mêmes parties : 31034 images (+5,1 %) ; effets qui alternent 1732 images ; tirs ou ennemis coupés
     710 ; 21 % des effets naissent complets, les autres comme en LIGHT ; tirs du vaisseau à la cadence de LIGHT ;
   - BOSS PLANE, boss 2, 3, 5, 6 et 7 : OFF 27243 images contre 24726 (+10,2 %), coupés 4679 contre 1356 ; ON : pas
     d'éclair quand le boss est touché, un des deux plans du décor retiré pendant le boss ;
   - TURRETS, stage 5 : MERGED 5238 images contre 4903 (+6,8 % ; +11,9 % en FULL), coupés 174 contre 447 ;
   - SHADOW, stage 5 : ON 4903 images contre 4830 (+1,5 %, pas de point retiré) ; OFF : tons sombres du décor perdus
     (fond du stage 1 presque noir). */
#define JAUGE           5
static void jauges(void)
{
	static const u8 effetsF[CRS_EFFETS_NB] = { 3, 1, 0, 1 }, effetsS[CRS_EFFETS_NB] = { 2, 1, 0, 1 },
	                effetsQ[CRS_EFFETS_NB] = { 0, 2, 3, 1 };
	const CrsOptions *o = &crs_options;
	s16 f = JAUGE - effetsF[o->effets] - (o->plan_boss ? 0 : 2) - (o->tourelles ? 0 : 1);
	s16 s = JAUGE - effetsS[o->effets] - (o->plan_boss ? 0 : 3) - (o->tourelles ? 2 : 0);
	s16 q = JAUGE - effetsQ[o->effets] - (o->plan_boss ? 1 : 0) - (o->ombre ? 0 : 1);
	if (menu_code_ok)
	{
		/* menu complet : à droite des réglages MEGA DRIVE */
		hud_ecrit(29, 20, "no flicker");
		hud_points(29, 21, f < 0 ? 0 : f, JAUGE);
		hud_ecrit(29, 22, "speed");
		hud_points(29, 23, s < 0 ? 0 : s, JAUGE);
		hud_ecrit(29, 24, "quality");
		hud_points(29, 25, q < 0 ? 0 : q, JAUGE);
	}
	else
	{
		/* sans le menu caché : en dessous, alignées sur les réglages */
		hud_ecrit(7, 21, "no flicker");
		hud_points(20, 21, f < 0 ? 0 : f, JAUGE);
		hud_ecrit(7, 22, "speed");
		hud_points(20, 22, s < 0 ? 0 : s, JAUGE);
		hud_ecrit(7, 23, "quality");
		hud_points(20, 23, q < 0 ? 0 : q, JAUGE);
	}
}

/* gauche (-1) / droite (+1) / A (0) sur le réglage i */
static void modifie(u16 i, s16 d)
{
	CrsOptions *o = &crs_options;
	switch (i)
	{
	case C_NIVEAU: o->niveau_jeu ^= 1; break;
	case C_BOUTONS: o->boutons ^= 1; break;
	case C_MUET_SE: o->muet_se ^= 1; break;
	case C_MUET_BGM: o->muet_bgm ^= 1; son_musique_stop(); break;
	case C_SE:
		if (d) seTest = (seTest + d) & 0xFF;
		else son_direct(seTest);
		break;
	case C_RAZ:
		/* deux appuis sur A : table d'origine, sauvegardée */
		if (d) return;
		if (razEtat == 1) { score_raz(); razEtat = 2; son_direct(0x30); return; }
		if (razEtat == 0) razEtat = 1;
		break;
	case C_MUSIQUE:
		if (d) musiqueTest = (musiqueTest + d) & 0x3F;
		else { son_musique_stop(); son_musique(musiqueTest); }
		break;
	case C_MUTEKI: o->muteki ^= 1; break;
	case C_STAGE:
	{
		u16 st = o->suite[2] & 15;
		if (st < 1 || st > 7) st = 1;
		if (d < 0) st = st == 1 ? 7 : st - 1;
		else st = st == 7 ? 1 : st + 1;
		o->suite[2] = (o->suite[2] & 0xF0) | st;
		break;
	}
	case C_ACCHO: o->suite[2] = (o->suite[2] & 15) | ((o->suite[2] & 0x10) ^ 0x10); break;
	case C_TD: o->td = (o->td + (d ? d : 1) * 4) & 0x3F; o->suite[5] = o->td; break;
	case C_JK: o->vitesse = (o->vitesse + (d ? d : 1) * 8) & 0x7F; o->suite[6] = o->vitesse; break;
	case C_BOSS: o->boss_seul ^= 1; o->suite[4] = o->boss_seul; break;
	case C_PUISSANCE: o->puissance = (o->puissance + (d < 0 ? 4 : 1)) % 5; break;
	case C_EFFETS: o->effets = (o->effets + (d < 0 ? CRS_EFFETS_NB - 1 : 1)) % CRS_EFFETS_NB; break;
	case C_PLAN: o->plan_boss ^= 1; break;
	case C_TOURELLES: o->tourelles ^= 1; break;
	case C_OMBRE: o->ombre ^= 1; break;
	}
	if (i != C_SE && i != C_MUSIQUE) son_direct(0x40);
}

static void configure(void)
{
	logo(-1);
	hud_plein_ecran();
	hud_ecrit(12, 2, "configure");
	if (menu_code_ok) hud_ecrit(7, 12, "-- kakushi mode --");
	hud_ecrit(7, menu_code_ok ? 20 : 12, "-- mega drive --");
	for (u16 i = 0; i < C_NB; i++)
	{
		if (!visible(i)) continue;
		hud_ecrit(7, ligne(i), noms[i]);
		valeur(i);
	}
	jauges();
	u16 choix = 0;
	razEtat = 0;
	valeur(C_RAZ);
	while (TRUE)
	{
		for (u16 i = 0; i < C_NB; i++) if (visible(i)) hud_ecrit(6, ligne(i), i == choix ? CURSEUR : " ");
		SYS_doVBlankProcess();
		u16 a = lit_appui();
		if (!a) continue;
		if ((a & (BUTTON_UP | BUTTON_DOWN)) && razEtat == 1) { razEtat = 0; valeur(C_RAZ); }
		if (a & BUTTON_UP) { do choix = choix ? choix - 1 : C_NB - 1; while (!visible(choix)); son_direct(0x41); }
		if (a & BUTTON_DOWN) { do choix = choix + 1 < C_NB ? choix + 1 : 0; while (!visible(choix)); son_direct(0x41); }
		if ((a & BUTTON_START) || (a & BUTTON_B && choix != C_MUSIQUE)) break;
		if (choix == C_SORTIE && (a & VALIDE)) break;
		if (choix == C_MUSIQUE && (a & BUTTON_B)) son_musique_fondu();
		else if (a & BUTTON_LEFT) modifie(choix, -1);
		else if (a & BUTTON_RIGHT) modifie(choix, 1);
		else if (a & VALIDE) modifie(choix, 0);
		valeur(choix);
		if (choix >= C_PUISSANCE) jauges();
	}
	son_direct(0x40);
	son_musique_stop();
}

/* ------------------------------------------------------------------ titre */
static void dessine_titre(void)
{
	hud_plein_ecran();
	hud_bande();
	hud_ecrit(13, 20, "START\n\nCONTINUE\n\nCONFIGURE\n\nCREDITS");
}

static u16 menu_titre(void);
u16 titre(void)
{
	/* tuiles du logo MD empruntées au cache des motifs (le plan des boss lui est d'abord rendu) */
	crs_plan_raz();
	tuileLogoMd = LOGO_MD_TUILES ? crs_spr_emprunte((LOGO_MD_TUILES + 3) / 4) : 0;
	if (tuileLogoMd) VDP_loadTileData(logo_md_tuiles, tuileLogoMd, LOGO_MD_TUILES, CPU);
	u16 mode = menu_titre();
	crs_spr_nsupp = 0;
	if (tuileLogoMd) crs_spr_rend();
	tuileLogoMd = 0;
	return mode;
}

static u16 menu_titre(void)
{
	static u16 choix;
	son_musique_stop();
	texte_efface();
	dessine_titre();
	ancienJ = JOY_readJoypad(JOY_1);

	/* le logo monte (F_002dac : 64 images) ; un bouton le met en place tout de suite */
	s32 y = 0x4400;
	for (u16 k = 0; k < 64; k++)
	{
		if (crs_sans_titre) return CRS_DEMO;
		y = (y * 15) >> 4;
		logo(y >> 6);
		SYS_doVBlankProcess();
		if (lit_appui() & (VALIDE | BUTTON_START)) { while (++k < 64) y = (y * 15) >> 4; }
	}

	u16 inactif = 0;
	while (TRUE)
	{
		for (u16 i = 0; i < 4; i++) hud_ecrit(12, 20 + 2 * i, i == choix ? CURSEUR : " ");
		logo(y >> 6);
		SYS_doVBlankProcess();
		if (crs_sans_titre) return CRS_DEMO;
		u16 a = lit_appui();
		if (!a)
		{
			if (++inactif > ATTENTE_DEMO)
			{
				/* comme l'original : la table des scores, puis la démonstration ; un bouton ramène au menu */
				logo(-1);
				if (!score_tableau()) return CRS_DEMO;
				dessine_titre();
				ancienJ = JOY_readJoypad(JOY_1);
				inactif = 0;
			}
			continue;
		}
		inactif = 0;
		code_appui(a);
		if (a & BUTTON_UP) { choix = choix ? choix - 1 : 3; son_direct(0x41); }
		if (a & BUTTON_DOWN) { choix = choix < 3 ? choix + 1 : 0; son_direct(0x41); }
		if (!(a & (VALIDE | BUTTON_START))) continue;
		son_direct(0x40);
		switch (choix)
		{
		case 0: return CRS_START;
		case 1: return CRS_CONTINUE;
		case 2: configure(); break;
		case 3: credits(); break;
		}
		dessine_titre();
	}
}
