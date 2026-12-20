/*
	Écran titre, configuration et crédits, repris de l'écran titre d'origine (F_002dac) :

	- Titre : le logo (objet XSP n° 0, title.xsp) monte du bas de l'écran pendant 64 images (y = y * 15 / 16),
	  puis le menu START / CONTINUE / CONFIGURE / CREDITS (« exit », retour au DOS, n'a pas de sens ici), curseur =
	  caractère 5 de la police. Sans action pendant $180 images : la table des scores ($100 images, score.c), puis la démonstration. Sons : $41 au
	  déplacement du curseur, $40 à la validation.
	  L'écran X68000 est montré à partir de la ligne 0 (en jeu : ligne 16), pour voir le logo en entier.
	- CONFIGURE (F_00238c) : réglages d'origine qui ont un sens sur Mega Drive (GAME LEVEL, boutons, MUTE SE,
	  MUTE BGM, SE TEST, MUSIC TEST), HI-SCORES (remise à zéro de la table des scores : deux appuis sur A), ceux du menu caché « kakushi mode » (F_0029b8 : MUTEKI, STAGE, ACCHO,
	  TD_SPEED, JK_SPEED, BOSS_ONLY ; même pas, mêmes bornes) et ceux du portage (POWER, EFFECTS, BOSS PLANE : boss final sur le plan A, crs_plan.c).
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
				logoMd[i].attribut = TILE_ATTR_FULL(s[4], FALSE, FALSE, FALSE, tuileLogoMd + s[5]);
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
	C_PUISSANCE, C_EFFETS, C_PLAN, C_SORTIE, C_NB
};
static const u8 lignes[C_NB] = { 5, 6, 7, 8, 9, 10, 11, 14, 15, 16, 17, 18, 19, 22, 23, 24, 26 };
static const char * const noms[C_NB] = {
	"GAME LEVEL", "", "MUTE SE", "MUTE BGM", "SE TEST    0x", "MUSIC TEST 0x", "HI-SCORES",
	"MUTEKI     0x", "STAGE      0x", "ACCHO      0x", "TD_SPEED   0x", "JK_SPEED   0x", "BOSS_ONLY  0x",
	"POWER", "EFFECTS", "BOSS PLANE", "exit"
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
static bool visible(u16 i) { return menu_code_ok || i < C_MUTEKI || i == C_SORTIE; }

static void valeur(u16 i)
{
	static const char * const effets[CRS_EFFETS_NB] = { "FULL  ", "LIGHT ", "MIN   " };
	CrsOptions *o = &crs_options;
	char v[16];
	const char *t = v;
	u16 x = 21;
	switch (i)
	{
	case C_NIVEAU: t = o->niveau_jeu ? "[impossible]" : "[normal]    "; x = 19; break;
	case C_BOUTONS: t = o->boutons ? "SHOT=B BOMB=A AUTO=C" : "SHOT=A BOMB=B AUTO=C"; x = 8; break;
	case C_MUET_SE: t = o->muet_se ? "[on] " : "[off]"; break;
	case C_MUET_BGM: t = o->muet_bgm ? "[on] " : "[off]"; break;
	case C_SE: hexa(v, seTest, 2); break;
	case C_MUSIQUE: hexa(v, musiqueTest, 2); break;
	case C_RAZ: t = razEtat == 0 ? "[reset]" : razEtat == 1 ? "[sure?]" : "[done] "; x = 19; break;
	case C_MUTEKI: hexa(v, o->muteki, 4); break;
	case C_STAGE: hexa(v, o->suite[2] & 15, 4); break;
	case C_ACCHO: hexa(v, o->suite[2] >> 4, 4); break;
	case C_TD: hexa(v, o->td, 4); break;
	case C_JK: hexa(v, o->vitesse, 4); break;
	case C_BOSS: hexa(v, o->boss_seul, 4); break;
	case C_PUISSANCE: v[0] = '0' + o->puissance; v[1] = 0; break;
	case C_EFFETS: t = effets[o->effets]; break;
	case C_PLAN: t = o->plan_boss ? "[on] " : "[off]"; break;
	default: return;
	}
	if (i == C_SE || i == C_MUSIQUE || (i >= C_MUTEKI && i <= C_BOSS)) x = 21;
	hud_ecrit(x, lignes[i], t);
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
	case C_STAGE: o->suite[2] = (o->suite[2] + (d ? d : 1)) & 0xFF; break;
	case C_ACCHO: o->suite[2] = (o->suite[2] + (d ? d : 1) * 0x10) & 0xFF; break;
	case C_TD: o->td = (o->td + (d ? d : 1) * 4) & 0x3F; o->suite[5] = o->td; break;
	case C_JK: o->vitesse = (o->vitesse + (d ? d : 1) * 8) & 0x7F; o->suite[6] = o->vitesse; break;
	case C_BOSS: o->boss_seul ^= 1; o->suite[4] = o->boss_seul; break;
	case C_PUISSANCE: o->puissance = (o->puissance + (d < 0 ? 4 : 1)) % 5; break;
	case C_EFFETS: o->effets = (o->effets + (d < 0 ? CRS_EFFETS_NB - 1 : 1)) % CRS_EFFETS_NB; break;
	case C_PLAN: o->plan_boss ^= 1; break;
	}
	if (i != C_SE && i != C_MUSIQUE) son_direct(0x40);
}

static void configure(void)
{
	logo(-1);
	hud_plein_ecran();
	hud_ecrit(12, 2, "configure");
	if (menu_code_ok)
	{
		hud_ecrit(8, 13, "-- kakushi mode --");
		hud_ecrit(8, 21, "-- mega drive --");
	}
	for (u16 i = 0; i < C_NB; i++)
	{
		if (!visible(i)) continue;
		hud_ecrit(8, lignes[i], noms[i]);
		valeur(i);
	}
	u16 choix = 0;
	razEtat = 0;
	valeur(C_RAZ);
	while (TRUE)
	{
		for (u16 i = 0; i < C_NB; i++) if (visible(i)) hud_ecrit(7, lignes[i], i == choix ? CURSEUR : " ");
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
