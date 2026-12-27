/*
	Intro SEGA au démarrage (demande de l'utilisateur) : logo SEGA bleu sur fond noir (retracé d'après l'image de
	référence fournie, maxresdefault.jpg), avec le jingle du logo d'Astal (Saturn, version japonaise) fourni par
	l'utilisateur. Données : tools/intro_md.py (intro_md.h, son res/intro/sega.wav).
	- Son : pilote PCM de SGDK (une voie 8 bits à ~32 kHz ; fréquence réelle : voir tools/intro_md.py, TAUX_REEL),
	  chargé le temps de l'intro ; le pilote XGM2 du jeu est rechargé ensuite. Tout arrêt du Z80 fige le son : la
	  boucle n'utilise ni SYS_doVBlankProcess ni la DMA (3 arrêts de 46 us par image, soit un grésillement à
	  180 Hz) ; palette et sprites écrits par le processeur, manette lue à la main (passer).
	- Image : plans 64 x 32 le temps de l'intro (le jeu utilise 32 x 64, remis par main). Plan B : le logo,
	  priorité basse. Plan A : cache noir opaque en priorité haute, percé à la forme des lettres. Le reflet (sprites
	  de priorité basse) passe entre les deux : on ne le voit qu'à travers les lettres. Étincelles devant tout.
	- Animation calée sur le son (en images depuis son début) : le logo sort du noir à l'attaque ; reflets sur les
	  accents (double reflet, éclat et étincelles sur le plus fort) ; fondu au noir avec la fin du son.
	  Start, A, B ou C : passer.
*/
#include <genesis.h>
#include "resources.h"
#include "intro.h"
#include "intro_md.h"

#ifdef INTRO_VIDE
/* son ou image de référence absent à la compilation (dépôt public, voir tools/intro_md.py) : pas d'intro */
u16 crs_sans_intro __attribute__((used));                 /* écrit par les outils */
void intro_sega(void) {}
#else

#define LOGO_X          ((40 - INTRO_TX) / 2)        /* en tuiles */
#define LOGO_Y          ((28 - INTRO_TY) / 2)
#define T_LOGO          TILE_USER_INDEX
#define T_MASQUE        (T_LOGO + INTRO_NT_LOGO)
#define T_REFLET        (T_MASQUE + INTRO_NT_MASQUE)
#define T_ETINC         (T_REFLET + INTRO_NT_REFLET)
#define N_REFLET        (2 * (INTRO_TY / 3))         /* sprites 32 x 24 du reflet */
#define N_SPR           (N_REFLET + 1)               /* + l'étincelle */
#define BALAYAGE        40                           /* durée d'un reflet (images) */
#define NOIR_FIN        20                           /* images noires après le son */
/* cadre du logo à l'écran (pixels) */
#define CX              (LOGO_X * 8 + INTRO_LOGO_X)
#define CY              (LOGO_Y * 8 + INTRO_LOGO_Y)

/* reflets : départs (images) ; étincelles : départ, x, y (centre, pixels écran) */
static const u16 reflets[] = { 46, 145, 290, 411, 427, 560 };
static const s16 etincelles[][3] = {
	{ 70, CX + INTRO_LOGO_W * 87 / 100, CY + 2 },                     /* pointe du A */
	{ 452, CX + 6, CY + 4 },                                          /* haut du S */
	{ 600, CX + INTRO_LOGO_W - 2, CY + INTRO_LOGO_H - 3 },            /* pied du A */
};
/* composante k (0 = rouge, 1 = vert, 2 = bleu) d'une couleur Mega Drive */
static inline u16 comp(u16 c, u16 k) { return (c >> (1 + 4 * k)) & 7; }
static inline u16 couleur(u16 r, u16 g, u16 b) { return (b << 9) | (g << 5) | (r << 1); }

/* a + (b - a) * f / 256, composante par composante */
static u16 melange(u16 a, u16 b, u16 f)
{
	u16 c[3];
	for (u16 k = 0; k < 3; k++)
	{
		s16 va = comp(a, k), vb = comp(b, k);
		c[k] = va + (((vb - va) * (s16)f + 128) >> 8);
	}
	return couleur(c[0], c[1], c[2]);
}

/* c * f / 256 vers le noir, arrondi par défaut sur chaque composante : sans arrondi vers le haut d'une seule
   composante, la teinte ne dérive pas (le bleu ne tourne pas au vert-bleu en s'assombrissant) */
static u16 sombre(u16 c, u16 f)
{
	return couleur((comp(c, 0) * f) >> 8, (comp(c, 1) * f) >> 8, (comp(c, 2) * f) >> 8);
}

static void sprites_caches(void)
{
	for (u16 i = 0; i < N_SPR; i++) VDP_setSpriteFull(i, 0, -64, SPRITE_SIZE(1, 1), 0, i + 1 < N_SPR ? i + 1 : 0);
}
/* outils MAME (tools/mame) : écrits à 1 à chaque image, l'intro est passée tout de suite (sans quoi elle décale
   leurs relevés de ~14 s et les appuis de leurs parties scriptées la couperaient) */
u16 crs_sans_intro __attribute__((used));
extern u16 crs_sans_titre;
static bool outil(void) { return crs_sans_intro || crs_sans_titre; }

/* Start, A, B ou C appuyés, manette du port 1 : lecture directe, Z80 arrêté quelques microsecondes seulement (l'accès aux
   ports pendant qu'il lit la ROM peut le planter sur certaines consoles) */
static u16 passer(void)
{
	if (JOY_getPortType(PORT_1) != PORT_TYPE_PAD)          /* autre appareil : protocole de SGDK */
	{
		JOY_update();
		return JOY_readJoypad(JOY_1) & (BUTTON_START | BUTTON_A | BUTTON_B | BUTTON_C);
	}
	vu8 *port = (vu8 *)0xA10003;
	SYS_disableInts();
	Z80_requestBus(TRUE);
	u8 h = *port;                                          /* TH = 1 au repos : C, B */
	*port = 0x00;
	asm volatile ("nop\n\tnop\n\tnop\n\tnop");
	u8 b = *port;                                          /* TH = 0 : Start, A */
	*port = 0x40;
	Z80_releaseBus();
	SYS_enableInts();
	return ((~h & 0x30) << 2) | (~b & 0x30);
}

void intro_sega(void)
{
	for (u16 k = 0; k < 3; k++) SYS_doVBlankProcess();         /* laisse aux outils le temps d'écrire */
	if (outil()) return;
	static const u16 noir[64] = { 0 };
	PAL_setColors(0, noir, 64, CPU);
	VDP_setPlaneSize(64, 32, TRUE);
	VDP_clearPlane(BG_A, TRUE);
	VDP_clearPlane(BG_B, TRUE);
	VDP_setHorizontalScroll(BG_A, 0);
	VDP_setVerticalScroll(BG_A, 0);
	VDP_setHorizontalScroll(BG_B, 0);
	VDP_setVerticalScroll(BG_B, 0);
	VDP_loadTileData(intro_t_logo, T_LOGO, INTRO_NT_LOGO, CPU);
	VDP_loadTileData(intro_t_masque, T_MASQUE, INTRO_NT_MASQUE, CPU);
	VDP_loadTileData(intro_t_reflet, T_REFLET, INTRO_NT_REFLET, CPU);
	VDP_loadTileData(intro_t_etinc, T_ETINC, INTRO_NT_ETINC, CPU);
	/* plan B : le logo (priorité basse) ; plan A : cache noir (priorité haute, devant le reflet), percé aux lettres */
	VDP_fillTileMapRect(BG_A, TILE_ATTR_FULL(PAL0, TRUE, FALSE, FALSE, T_MASQUE), 0, 0, 64, 32);
	static u16 ligne[INTRO_TX];
	for (u16 y = 0; y < INTRO_TY; y++)
	{
		for (u16 x = 0; x < INTRO_TX; x++)
			ligne[x] = TILE_ATTR_FULL(PAL0, FALSE, FALSE, FALSE, T_LOGO + intro_carte[y * INTRO_TX + x]);
		VDP_setTileMapDataRow(BG_B, ligne, LOGO_Y + y, LOGO_X, INTRO_TX, CPU);
		for (u16 x = 0; x < INTRO_TX; x++)
			ligne[x] = TILE_ATTR_FULL(PAL0, TRUE, FALSE, FALSE, T_MASQUE + intro_carte_masque[y * INTRO_TX + x]);
		VDP_setTileMapDataRow(BG_A, ligne, LOGO_Y + y, LOGO_X, INTRO_TX, CPU);
	}
	sprites_caches();
	VDP_updateSprites(N_SPR, CPU);
	SYS_doVBlankProcess();

	SND_PCM_startPlay(snd_sega, sizeof(snd_sega), SOUND_PCM_RATE_32000, SOUND_PAN_CENTER, FALSE);
	u16 ancien = 0xFFFF;                             /* touche déjà enfoncée au démarrage : à relâcher d'abord */
	u16 fin = INTRO_IMAGES + NOIR_FIN;
	u16 pal[16], pal3[16];
	u16 sortie = 0;                                  /* passer : images restantes du fondu rapide (16) */
	const u16 blanc = couleur(7, 7, 7);
	for (u16 f = 0; f < fin; f++)
	{
		u16 j = ancien;
		if (!(f & 3)) j = passer();
		if (!sortie && f < INTRO_IMAGES && (j & ~ancien))
		{
			SND_PCM_stopPlay();
			sortie = 17;
		}
		ancien = j;
		if (sortie && --sortie == 0) break;
		if (outil()) break;

		/* logo : sort du noir en 36 images à l'attaque (départ rapide, arrivée douce) */
		u16 l = f < 4 ? 0 : (f < 40 ? (f - 4) * 256 / 36 : 256);
		l = 256 - (((256 - l) * (256 - l)) >> 8);
		/* éclat sur l'accent le plus fort : le logo blanchit à 45 % puis revient en 24 images */
		u16 eclat = 0;
		if (f >= INTRO_FORT && f < INTRO_FORT + 24) eclat = (INTRO_FORT + 24 - f) * 115 / 24;
		/* fondu final */
		u16 lum = 256;
		if (f >= INTRO_IMAGES) lum = 0;
		else if (f >= INTRO_FONDU) lum = (INTRO_IMAGES - f) * 256 / (INTRO_IMAGES - INTRO_FONDU);
		if (sortie) lum = lum * sortie / 16;

		for (u16 k = 0; k < 16; k++) pal[k] = pal3[k] = 0;    /* 0 : fond, 15 : cache, noirs */
		for (u16 k = 1; k < 4; k++)
		{
			u16 c = melange(intro_couleurs[k], blanc, eclat);
			pal[k] = sombre(c, lum * l >> 8);
		}
		pal3[1] = sombre(blanc, lum);
		pal3[2] = sombre(couleur(5, 6, 7), lum);

		/* reflet : 2 colonnes de sprites 32 x 24 sur la hauteur de la zone, de la gauche du logo à sa droite,
		   derrière le cache (priorité basse) */
		sprites_caches();
		for (u16 r = 0; r < sizeof(reflets) / sizeof(reflets[0]); r++)
		{
			if (f < reflets[r] || f >= reflets[r] + BALAYAGE) continue;
			s16 x = CX - 64 + (s16)((f - reflets[r]) * (INTRO_LOGO_W + 64) / BALAYAGE);
			for (u16 s = 0; s < N_REFLET; s++)
				VDP_setSpriteFull(s, x + (s & 1) * 32, LOGO_Y * 8 + (s >> 1) * 24, SPRITE_SIZE(4, 3),
					TILE_ATTR_FULL(PAL3, FALSE, FALSE, FALSE, T_REFLET + s * 12), s + 1);
			break;
		}
		for (u16 e = 0; e < sizeof(etincelles) / sizeof(etincelles[0]); e++)
		{
			s16 t = (s16)f - etincelles[e][0];
			if (t < 0 || t >= 24) continue;
			u16 taille = t < 12 ? t / 3 : (23 - t) / 3;
			VDP_setSpriteFull(N_REFLET, etincelles[e][1] - 8, etincelles[e][2] - 8, SPRITE_SIZE(2, 2),
				TILE_ATTR_FULL(PAL3, TRUE, FALSE, FALSE, T_ETINC + taille * 4), 0);
		}
		VDP_waitVSync();
		VDP_updateSprites(N_SPR, CPU);
		PAL_setColors(0, pal, 16, CPU);
		PAL_setColors(48, pal3, 16, CPU);
	}
	/* retour à l'état attendu par la suite de main : écran coupé, noir, sans sprites */
	SND_PCM_stopPlay();
	PAL_setColors(0, noir, 64, CPU);
	VDP_setEnable(FALSE);
	VDP_resetSprites();
	VDP_updateSprites(1, CPU);
	VDP_clearPlane(BG_A, TRUE);
	VDP_clearPlane(BG_B, TRUE);
	Z80_loadDriver(Z80_DRIVER_XGM2, TRUE);
}
#endif
