/*
	Texte avec la police d'origine (XSP_DAT/SZ_TEXT.pcg, convertie par tools/police_md.py).

	Couleurs : la couche texte du X68000 utilise la palette 0 des sprites ; on prend la même conversion que les
	motifs (crs_spr_conv[0], ligne Mega Drive crs_spr_ligne_de[0]).

	1. Plan window (HUD, menus) : police chargée une fois en VRAM, fond noir opaque.
	2. Couche texte du jeu : le code d'origine écrit dans la VRAM texte du X68000 (F_0030f8 chaîne, F_003142
	   hexadécimal, F_003198 décimal, F_02f06a caractère, F_02f2aa effacement ; talons crs_t_texte_*), par-dessus
	   le décor et les sprites. Les deux plans de la Mega Drive servent au décor : ce texte est affiché en sprites
	   de 4 caractères (32x8). Les 4 tuiles d'un sprite occupent un emplacement du cache des motifs (crs_spr.c),
	   pris à la demande et rendu quand le texte change.
*/
#include "texte.h"
#include "decor.h"
#include "crs/crs.h"
#include "crs/crs_spr_pal.h"

extern const u8 crs_police[];           /* 128 caractères x 32 octets, couleurs X68000 */

#define PAL_TEXTE       (PAL0 + crs_spr_ligne_de[0])
#define LIGNE0          2               /* première ligne X68000 visible (l'écran Mega Drive commence 16 lignes plus bas) */
#define LIGNES          28
#define COLONNES        32
#define MAX_SEG         40

static u16 tuileBasse;

/* rouge : couleurs des minuscules de la police (le dessin des majuscules et des chiffres avec 4 -> 8, 3 -> 6) */
static void convertit_s(u32 *d, const u8 *s, u8 fond, bool rouge)
{
	static const u8 rougeDe[16] = { 0, 1, 2, 6, 8, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 };
	const u8 *t = crs_spr_conv[0];
	u8 *o = (u8 *)d;
	for (u16 k = 0; k < 32; k++)
	{
		u8 p = s[k];
		if (rouge) p = (rougeDe[p >> 4] << 4) | rougeDe[p & 15];
		u8 v = t[p];
		if (fond)
		{
			if (!(v & 0xF0)) v |= fond << 4;
			if (!(v & 0x0F)) v |= fond;
		}
		o[k] = v;
	}
}
static void convertit_r(u32 *d, u16 c, u8 fond, bool rouge) { convertit_s(d, crs_police + ((c & 127) << 5), fond, rouge); }
static void convertit(u32 *d, u16 c, u8 fond) { convertit_r(d, c, fond, FALSE); }

void texte_init(u16 tuile)
{
	/* noir de la ligne de palette du texte, pour le fond opaque */
	const u16 *ligne = crs_spr_ligne_de[0] ? crs_spr_ligne1 : crs_spr_ligne0;
	u8 noir = 1;
	for (u16 i = 1; i < 16; i++) if (ligne[i] == 0) { noir = i; break; }
	tuileBasse = tuile;
	u32 t[8];
	for (u16 c = 0; c < 128; c++)
	{
		convertit(t, c, noir);
		VDP_loadTileData(t, c < 32 ? tuile + c : TILE_FONT_INDEX + c - 32, 1, CPU);
	}
	texte_efface();
}

u16 texte_tuiles(void) { return 32; }

/* chaîne décalée d'une demi-case vers la droite (centrage d'un nombre impair de caractères dans une largeur
   paire) : strlen(s) + 1 tuiles à partir de « tuile », fond noir opaque. Une ligne de tuile = 4 octets = 8 pixels :
   la tuile i prend les 4 pixels de droite du caractère i - 1 et les 4 de gauche du caractère i. */
void texte_decale(u16 tuile, const char *s)
{
	const u16 *ligne = crs_spr_ligne_de[0] ? crs_spr_ligne1 : crs_spr_ligne0;
	u8 noir = 1;
	for (u16 i = 1; i < 16; i++) if (ligne[i] == 0) { noir = i; break; }
	u32 g[8], d[8], t[8];
	convertit(d, ' ', noir);
	for (u16 i = 0; ; i++)
	{
		for (u16 k = 0; k < 8; k++) g[k] = d[k];
		convertit(d, s[i] ? s[i] : ' ', noir);
		for (u16 k = 0; k < 8; k++) t[k] = (g[k] << 16) | (d[k] >> 16);
		VDP_loadTileData(t, tuile + i, 1, CPU);
		if (!s[i]) break;
	}
}

/* couleur de la ligne de palette du texte la plus proche de (r, v, b) (0..7 chacune) */
static u8 proche(const u16 *ligne, u16 r, u16 v, u16 b)
{
	u8 meilleur = 1;
	u16 dMin = 0xFFFF;
	for (u16 i = 1; i < 16; i++)
	{
		s16 dr = ((ligne[i] >> 1) & 7) - r, dv = ((ligne[i] >> 5) & 7) - v, db = ((ligne[i] >> 9) & 7) - b;
		u16 d = dr * dr + dv * dv + db * db;
		if (d < dMin) { dMin = d; meilleur = i; }
	}
	return meilleur;
}
void texte_chiffres_rouges(u16 tuile)
{
	const u16 *ligne = crs_spr_ligne_de[0] ? crs_spr_ligne1 : crs_spr_ligne0;
	u8 noir = proche(ligne, 0, 0, 0);
	u32 t[8];
	for (u16 i = 0; i < 10; i++)
	{
		convertit_r(t, '0' + i, noir, TRUE);
		VDP_loadTileData(t, tuile + i, 1, CPU);
	}
}

/* « [EASY] » en lettres étroites (6 pixels au lieu de 8) : 4 tuiles, pour tenir au milieu de la marge du menu */
void texte_easy(u16 tuile)
{
	static const u32 dessin[4][8] = {
		{ 0x22242222, 0x22442288, 0x22402280, 0x22402222, 0x22402288, 0x22402280, 0x22242222, 0x44448888 },
		{ 0x28022280, 0x88228228, 0x00228228, 0x80222228, 0x80228228, 0x00228228, 0x28228228, 0x88888888 },
		{ 0x02222822, 0x22888822, 0x22800022, 0x82228082, 0x08822808, 0x00022800, 0x22228800, 0x88888000 },
		{ 0x82282224, 0x82284224, 0x82280224, 0x22880224, 0x28800224, 0x28000224, 0x28002224, 0x88004444 }
	};
	const u16 *ligne = crs_spr_ligne_de[0] ? crs_spr_ligne1 : crs_spr_ligne0;
	u8 noir = proche(ligne, 0, 0, 0);
	u32 t[8];
	for (u16 i = 0; i < 4; i++)
	{
		convertit_s(t, (const u8 *)dessin[i], noir, FALSE);
		VDP_loadTileData(t, tuile + i, 1, CPU);
	}
}

void texte_points(u16 tuile)
{
	const u16 *ligne = crs_spr_ligne_de[0] ? crs_spr_ligne1 : crs_spr_ligne0;
	static const u8 disque[8] = { 0x00, 0x3C, 0x7E, 0x7E, 0x7E, 0x7E, 0x3C, 0x00 };
	u8 noir = proche(ligne, 0, 0, 0);
	u8 c[2] = { proche(ligne, 0, 6, 0), proche(ligne, 7, 0, 0) };
	for (u16 k = 0; k < 2; k++)
	{
		u32 t[8];
		for (u16 y = 0; y < 8; y++)
		{
			u32 l = 0;
			for (u16 x = 0; x < 8; x++) l = (l << 4) | ((disque[y] >> (7 - x)) & 1 ? c[k] : noir);
			t[y] = l;
		}
		VDP_loadTileData(t, tuile + k, 1, CPU);
	}
}

u16 texte_attr(char c, bool prio)
{
	u8 v = (u8)c & 127;
	return TILE_ATTR_FULL(PAL_TEXTE, prio, FALSE, FALSE, v < 32 ? tuileBasse + v : TILE_FONT_INDEX + v - 32);
}

void texte_fenetre(u16 x, u16 y, const char *s, bool prio)
{
	u16 x0 = x;
	for (; *s; s++)
	{
		if (*s == '\n') { x = x0; y++; continue; }
		if (x < 40 && y < 28) VDP_setTileMapXY(WINDOW, texte_attr(*s, prio), x, y);
		x++;
	}
}

/* ------------------------------------------------------------------ couche texte du jeu */
static char grille[LIGNES][COLONNES];
static bool sale;
typedef struct { u8 x, y; union { char c[4]; u32 v; }; u16 tuile; } Segment;
static Segment segs[MAX_SEG];
static u16 nSegs;

void texte_efface(void)
{
	memset(grille, ' ', sizeof(grille));
	sale = TRUE;
}

static void car(s16 x, s16 y, char c)
{
	y -= LIGNE0;
	if (x < 0 || x >= COLONNES || y < 0 || y >= LIGNES) return;
	if (c == 0) c = ' ';
	if (grille[y][x] != c) { grille[y][x] = c; sale = TRUE; }
}

void texte_ecrit(s16 x, s16 y, const char *s)
{
	/* « bomber bonus », « shield bonus », « zanki  bonus » : décompte de fin de stage, le fond du décor revient
	   s'il a été retiré pour un boss sur le plan A */
	for (const char *q = s; *q; q++)
		if (q[0] == 'b' && q[1] == 'o' && q[2] == 'n' && q[3] == 'u' && q[4] == 's') { decor_bonus(); break; }
	s16 x0 = x;
	for (; *s; s++)
	{
		if (*s == '\n') { x = x0; y++; continue; }
		car(x++, y, *s);
	}
}

/* découpe la grille en segments de 4 caractères (à partir de chaque caractère visible) ; un segment déjà
   affiché avec les mêmes caractères garde ses tuiles */
static void decoupe(void)
{
	Segment anc[MAX_SEG];
	u16 nAnc = nSegs;
	memcpy(anc, segs, nSegs * sizeof(Segment));
	nSegs = 0;
	sale = FALSE;
	for (u16 y = 0; y < LIGNES; y++)
	{
		const char *l = grille[y];
		for (u16 x = 0; x < COLONNES; )
		{
			if (l[x] == ' ') { x++; continue; }
			if (nSegs >= MAX_SEG) return;
			Segment *g = &segs[nSegs];
			g->x = x; g->y = y;
			for (u16 k = 0; k < 4; k++) g->c[k] = x + k < COLONNES ? l[x + k] : ' ';
			g->tuile = 0;
			for (u16 i = 0; i < nAnc; i++)
				if (anc[i].tuile && anc[i].v == g->v) { g->tuile = anc[i].tuile; anc[i].tuile = 0; break; }
			if (!g->tuile)
			{
				g->tuile = crs_spr_reserve();
				if (!g->tuile) { sale = TRUE; x += 4; continue; }   /* cache plein : on réessaiera */
				u32 t[4][8];
				for (u16 k = 0; k < 4; k++) convertit(t[k], g->c[k], 0);
				VDP_loadTileData((u32 *)t, g->tuile, 4, CPU);
			}
			nSegs++;
			x += 4;
		}
	}
}

/* tuiles [t0, t1[ reprises par le cache (crs_spr_emprunte) : les segments qui y étaient seront refaits */
void texte_libere(u16 t0, u16 t1)
{
	for (u16 i = 0; i < nSegs; i++)
		if (segs[i].tuile >= t0 && segs[i].tuile < t1) { segs[i].tuile = 0; sale = TRUE; }
}

VDPSprite *texte_sprites(VDPSprite *out)
{
	if (sale) { crs_attend_envoi(); decoupe(); }    /* tuiles écrites directement en VRAM */
	for (u16 i = 0; i < nSegs; i++)
	{
		Segment *g = &segs[i];
		if (!g->tuile) continue;
		crs_spr_garde(g->tuile);
		out->y = 128 + (g->y << 3);
		out->size_link = SPRITE_SIZE(4, 1) << 8;
		out->attribut = TILE_ATTR_FULL(PAL_TEXTE, TRUE, FALSE, FALSE, g->tuile);
		out->x = 128 + (g->x << 3);
		out++;
	}
	return out;
}

/* ------------------------------------------------------------------ talons (crs_talons.s) */
/* F_0030f8(x, y, chaîne) */
__attribute__((used, noinline)) u32 crs_c_texte_ch(u32 x, u32 y, u32 s) { texte_ecrit((s16)x, (s16)y, (const char *)s); return 0; }
/* F_003198(x, y, valeur, n) : les n derniers chiffres de la valeur écrite sur 9 chiffres (zéros de tête) */
__attribute__((used, noinline)) u32 crs_c_texte_dec(u32 x, u32 y, u32 v, u32 n)
{
	char b[10];
	for (s16 i = 8; i >= 0; i--) { b[i] = '0' + v % 10; v /= 10; }
	b[9] = 0;
	n &= 0xFFFF;
	if (n > 9) n = 9;
	texte_ecrit((s16)x, (s16)y, b + 9 - n);
	return 0;
}
/* F_003142(x, y, valeur, n) : n chiffres hexadécimaux */
__attribute__((used, noinline)) u32 crs_c_texte_hex(u32 x, u32 y, u32 v, u32 n)
{
	static const char h[] = "0123456789ABCDEF";
	n &= 0xFFFF;
	for (u16 i = 1; i <= n; i++, v >>= 4) car((s16)x + n - i, (s16)y, h[v & 15]);
	return 0;
}
/* F_02f06a(x, y, caractère) */
__attribute__((used, noinline)) u32 crs_c_car(u32 x, u32 y, u32 c)
{
	/* F_005d36 : vaisseaux restants (ligne 1, caractère 4) et bombes (lignes 2-3, caractères 6 et 7) en haut de
	   l'aire de jeu ; montrés en icônes dans la bande du HUD (hud.c) à la place */
	c &= 127;
	if ((s16)y >= 1 && (s16)y <= 3 && (s16)x >= 1 && (c == 0 || c == 4 || c == 6 || c == 7)) return 0;
	car((s16)x, (s16)y, (char)c);
	return 0;
}
/* F_02f2aa : efface la couche texte */
__attribute__((used, noinline)) u32 crs_c_texte_efface(void) { texte_efface(); return 0; }
