/*
	Affichage des sprites demandés par le code d'origine (remplace la bibliothèque XSP du X68000).

	- Les objets composés (F_02ca5e) sont décomposés en pièces 16x16 avec les tables REF/FRM d'origine,
	  exactement comme XSP (positions cumulées, miroirs, élimination hors de 0..$10F) ; la boucle est en
	  assembleur (crs_spr_a.s) et écrit directement la table des sprites.
	- Chaque pièce devient un sprite Mega Drive 2x2 : un motif X68000 de 16x16 a la même disposition en
	  mémoire (blocs 8x8 HG, BG, HD, BD) qu'un sprite Mega Drive 2x2.
	- Sprites en priorité basse : le HUD (plan window prioritaire, hud.c) cache ceux qui débordent à droite.
	- Les motifs sont mis en VRAM à la demande dans un cache. Leurs couleurs sont converties vers l'une des
	  2 lignes de palette des sprites (crs_spr_pal.h) : la ROM contient les couples (motif, palette)
	  relevés déjà convertis (envoi direct par DMA) ; les autres sont convertis à la volée (peu par image).
	- La Mega Drive affiche au plus 80 sprites en mode H40 : quand la table est pleine, l'image suivante
	  commence par le premier élément qui n'a pas pu être affiché (clignotement plutôt que disparition).
*/
#include "crs.h"
#include "crs_spr_pal.h"
#include "../texte.h"

extern const u8 crs_xsp_pcg[];
extern const u8 crs_spr_conv_rom[];
extern const u16 crs_spr_index[16][2048];

u16 crs_spr_emet_obj(const CrsObjet *o, u16 n);
u16 crs_spr_emet_spr(const CrsSprite *s, u16 n);
void crs_spr_liens(VDPSprite *t, u16 n);

#define MAX_SPRITES     80              /* mode H40 */
#define MAX_ENVOIS      32              /* motifs envoyés en VRAM par image (DMA) */
#define MAX_CONV        4               /* dont convertis à la volée */
#define NB_MOTIFS       2048

/* état partagé avec crs_spr_a.s */
/* emplacement + 1 du dernier chargement du motif, puis [NB_MOTIFS + motif] : celui du chargement précédent avec
   une autre palette (un même motif affiché avec deux palettes dans la même image, ex. tirs du vaisseau) */
u8 *crs_spr_slotDe __attribute__((used));      /* 2 * NB_MOTIFS octets, alloués dans le tas : la RAM statique
                                                   doit laisser à SGDK, avant main, de quoi allouer son tampon DMA */
u16 crs_spr_cleDe[256] __attribute__((used));            /* motif | palette << 11 */
u16 crs_spr_vuA[256] __attribute__((used));              /* image de dernière utilisation */
u16 crs_spr_image __attribute__((used));
u16 crs_spr_attr[256] __attribute__((used));             /* (attributs X68000 >> 8) -> attributs Mega Drive */
VDPSprite *crs_spr_out __attribute__((used));
VDPSprite *crs_spr_out_fin __attribute__((used));

static u16 cacheBase, cacheN, cacheTotal;
u16 crs_spr_cacheN __attribute__((used));            /* = cacheN, pour crs_spr_a.s */
static u16 aiguille, nEnvois, nConv, nDma;
#define MAX_DMA         56              /* transferts par image (file DMA de SGDK : 80) */
static u8 tampon[MAX_CONV][128] __attribute__((aligned(2)));
static u16 rotation;
/* mesure : appels à crs_spr_charge, échecs, conversions à la volée, éléments, entrées de table */
u32 crs_spr_compte[5] __attribute__((used));
/* contrôle (lu sous MAME) : images où le vaisseau ou les sprites simples du jeu, les tirs du vaisseau, les effets,
   les objets composés du jeu ne sont pas passés entièrement (le groupe alterne alors d'une image à l'autre :
   clignotement) */
u32 crs_spr_sature[4] __attribute__((used));

extern u8 crs_spr_quadDe[256], crs_spr_blocDe[256];
void crs_spr_init(u16 premiereTuile, u16 derniereTuile)
{
	cacheBase = premiereTuile;
	cacheN = (derniereTuile - premiereTuile) / 4;
	if (cacheN > 255) cacheN = 255;
	cacheTotal = cacheN;
	crs_spr_cacheN = cacheN;
	if (!crs_spr_slotDe) crs_spr_slotDe = MEM_alloc(2 * NB_MOTIFS);
	memset(crs_spr_slotDe, 0, 2 * NB_MOTIFS);
	memset(crs_spr_quadDe, 0, sizeof(crs_spr_quadDe));
	memset(crs_spr_blocDe, 0, sizeof(crs_spr_blocDe));
	/* clés à $FFFF jusqu'au bout du tableau : la recherche d'une paire (crs_spr_a.s) lit l'emplacement s + 1 */
	for (u16 i = 0; i < 256; i++) { crs_spr_cleDe[i] = 0xFFFF; crs_spr_vuA[i] = 0x8000; }
	/* octet haut des attributs X68000 : bit 7 = miroir V, bit 6 = miroir H, bits 3-0 = palette */
	for (u16 b = 0; b < 256; b++)
		crs_spr_attr[b] = TILE_ATTR_FULL(PAL2 + crs_spr_ligne_de[b & 15], FALSE, (b >> 7) & 1, (b >> 6) & 1, cacheBase);
	aiguille = 0;
	crs_spr_image = 0;
	rotation = 0;
	PAL_setPalette(PAL2, crs_spr_ligne0, DMA);
	PAL_setPalette(PAL3, crs_spr_ligne1, DMA);
}

/* met le motif (avec la palette) dans l'emplacement s du cache, envoi par DMA */
static void charge_dans(u16 s, u16 motif, u16 pal, u16 conv)
{
	u16 ancien = crs_spr_cleDe[s];
	if (ancien != 0xFFFF)
	{
		u16 m = ancien & 0x7FF;
		if (crs_spr_slotDe[m] == s + 1) crs_spr_slotDe[m] = 0;
		if (crs_spr_slotDe[NB_MOTIFS + m] == s + 1) crs_spr_slotDe[NB_MOTIFS + m] = 0;
	}
	crs_spr_cleDe[s] = motif | (pal << 11);
	crs_spr_blocDe[s] = 0;
	crs_spr_vuA[s] = crs_spr_image;
	u8 prec = crs_spr_slotDe[motif];                 /* même motif, autre palette, encore en VRAM */
	if (prec) crs_spr_slotDe[NB_MOTIFS + motif] = prec;
	crs_spr_slotDe[motif] = s + 1;
	const u8 *src;
	if (conv != 0xFFFF) src = crs_spr_conv_rom + ((u32)conv << 7);
	else
	{
		/* couple non relevé : conversion des couleurs à la volée */
		const u8 *p = crs_xsp_pcg + ((u32)motif << 7);
		const u8 *t = crs_spr_conv[pal];
		u8 *d = tampon[nConv++];
		crs_spr_compte[2]++;
		for (u16 k = 0; k < 128; k++) d[k] = t[p[k]];
		src = d;
	}
	DMA_queueDma(DMA_VRAM, (void *)src, (cacheBase + s * 4) * 32, 64, 2);
	nEnvois++;
	nDma++;
}

/* victime : on avance à partir de l'aiguille ; on prend un emplacement (n = 1) ou n emplacements
   consécutifs (n = 2) inutilisés depuis 8 images, à défaut les premiers qui n'ont pas servi pendant cette
   image ; 0xFFFF si aucun */
static u16 victime(u16 n)
{
	u16 s = aiguille, secours = 0xFFFF;
	for (u16 k = cacheN < 24 ? cacheN : 24; k; k--)
	{
		u16 age = crs_spr_image - crs_spr_vuA[s];
		if (n > 1)
		{
			if (s + n > cacheN) { s = 0; continue; }
			for (u16 j = 1; j < n; j++)
			{
				u16 age2 = crs_spr_image - crs_spr_vuA[s + j];
				if (age2 < age) age = age2;
			}
		}
		if (age > 8) { secours = s; break; }
		if (age && secours == 0xFFFF) secours = s;
		if (++s >= cacheN) s = 0;
	}
	if (secours == 0xFFFF) { aiguille = s; crs_spr_compte[1]++; return 0xFFFF; }
	s = secours + n;
	aiguille = s >= cacheN ? 0 : s;
	return secours;
}

/* appelée par crs_spr_a.s quand le motif n'est pas en VRAM : emplacement, ou -1 si impossible pendant
   cette image */
s16 __attribute__((used, noinline)) crs_spr_charge(u16 motif, u16 pal)
{
	crs_spr_compte[0]++;
	if (nEnvois >= MAX_ENVOIS || nDma >= MAX_DMA) return -1;
	u16 conv = crs_spr_index[pal][motif];
	if (conv == 0xFFFF && nConv >= MAX_CONV) return -1;
	u16 s = victime(1);
	if (s == 0xFFFF) return -1;
	charge_dans(s, motif, pal, conv);
	return s;
}

/* paire de motifs côte à côte (sprite 32x16, crs_spr_a.s) : emplacements s et s + 1 ; s, ou -1 */
s16 __attribute__((used, noinline)) crs_spr_charge2(u16 m1, u16 m2, u16 pal)
{
	crs_spr_compte[0] += 2;
	if (nEnvois + 2 > MAX_ENVOIS || nDma + 2 > MAX_DMA) return -1;
	u16 c1 = crs_spr_index[pal][m1], c2 = crs_spr_index[pal][m2];
	if (nConv + (c1 == 0xFFFF) + (c2 == 0xFFFF) > MAX_CONV) return -1;
	u16 s = victime(2);
	if (s == 0xFFFF) return -1;
	charge_dans(s, m1, pal, c1);
	charge_dans(s + 1, m2, pal, c2);
	return s;
}

/* recherche (crs_spr_a.s) : crs_spr_quadDe[h .. h + 3], h = (k0 ^ k0 >> 5 ^ desc) & 255 ; crs_spr_blocDe = desc sur le
   premier emplacement d'un bloc, 0 ailleurs */
/* (clés k : bit 15 à 1) bloc de 2 ou 4 pièces (un sprite, crs_spr_a.s « bloc » ; tools/paires_frm.py) : forme 1 = 2x1 (32x16), 2 = 1x2
   (16x32), 3 = 2x2 (32x32). k = clés dans l'ordre de la VRAM (colonne par colonne, de haut en bas) ; desc = forme
   << 4 | pièces retournées (bit i : pièce i, prise dans crs_spr_conv_miroir). Un sprite lit ses tuiles colonne
   par colonne : pour chaque colonne de pièces, chaque demi-colonne (2 tuiles) de chaque pièce, de haut en bas.
   Un emplacement par pièce ; leurs clés portent le bit 15 (jamais trouvées comme pièce seule) ; crs_spr_blocDe
   = desc sur le premier ; une case de crs_spr_quadDe = premier emplacement + 1. */
u8 crs_spr_quadDe[256] __attribute__((used));
u8 crs_spr_blocDe[256] __attribute__((used));
extern const u8 crs_spr_conv_miroir[];
s16 __attribute__((used, noinline)) crs_spr_charge_bloc(const u16 *k, u16 desc)
{
	u16 forme = desc >> 4, n = forme == 3 ? 4 : 2, w = forme == 2 ? 1 : 2, h = forme == 1 ? 1 : 2;
	crs_spr_compte[0] += n;
	u16 dma = h == 1 ? n : 2 * n;
	if (nEnvois + n > MAX_ENVOIS || nDma + dma > MAX_DMA) return -1;
	u16 c[4], besoin = 0;
	for (u16 i = 0; i < n; i++) { c[i] = crs_spr_index[(k[i] >> 11) & 15][k[i] & 0x7FF]; besoin += c[i] == 0xFFFF; }
	if (nConv + besoin > MAX_CONV) return -1;
	u16 s = victime(n);
	if (s == 0xFFFF) return -1;
	const u8 *src[4];
	for (u16 i = 0; i < n; i++)
	{
		u16 ancien = crs_spr_cleDe[s + i];
		if (ancien != 0xFFFF && !(ancien & 0x8000))
		{
			u16 m = ancien & 0x7FF;
			if (crs_spr_slotDe[m] == s + i + 1) crs_spr_slotDe[m] = 0;
			if (crs_spr_slotDe[NB_MOTIFS + m] == s + i + 1) crs_spr_slotDe[NB_MOTIFS + m] = 0;
		}
		crs_spr_cleDe[s + i] = k[i] | 0x8000;
		crs_spr_vuA[s + i] = crs_spr_image;
		bool ret = (desc >> i) & 1;
		if (c[i] != 0xFFFF) src[i] = (ret ? crs_spr_conv_miroir : crs_spr_conv_rom) + ((u32)c[i] << 7);
		else
		{
			/* couple non relevé : conversion à la volée (et retournement : colonnes de 8 pixels échangées,
			   pixels de chaque ligne inversés) */
			const u8 *p = crs_xsp_pcg + ((u32)(k[i] & 0x7FF) << 7);
			const u8 *t = crs_spr_conv[(k[i] >> 11) & 15];
			u8 *d = tampon[nConv++];
			crs_spr_compte[2]++;
			if (!ret) for (u16 j = 0; j < 128; j++) d[j] = t[p[j]];
			else
				for (u16 j = 0; j < 128; j += 4)
					for (u16 b = 0; b < 4; b++)
					{
						u8 v = t[p[(j ^ 64) + 3 - b]];
						d[j + b] = (v << 4) | (v >> 4);
					}
			src[i] = d;
		}
	}
	u32 v = (u32)(cacheBase + s * 4) * 32;
	for (u16 j = 0; j < w; j++)
	{
		if (h == 1) { DMA_queueDma(DMA_VRAM, (void *)src[j], v, 64, 2); v += 128; continue; }
		for (u16 col = 0; col < 2; col++, v += 128)
		{
			DMA_queueDma(DMA_VRAM, (void *)(src[2 * j] + col * 64), v, 32, 2);
			DMA_queueDma(DMA_VRAM, (void *)(src[2 * j + 1] + col * 64), v + 64, 32, 2);
		}
	}
	nEnvois += n;
	nDma += dma;
	crs_spr_blocDe[s] = desc;
	for (u16 i = 1; i < n; i++) crs_spr_blocDe[s + i] = 0;
	/* case : la première libre ou périmée des 4 (h .. h + 3), sinon celle du bloc le moins récemment vu */
	u16 hc = (k[0] ^ (k[0] >> 5) ^ desc) & 255, pris = hc, ageMax = 0;
	for (u16 j = 0; j < 4; j++)
	{
		u16 e = (hc + j) & 255, t = crs_spr_quadDe[e];
		if (!t || !crs_spr_blocDe[t - 1] || !(crs_spr_cleDe[t - 1] & 0x8000)) { pris = e; break; }
		u16 age = crs_spr_image - crs_spr_vuA[t - 1];
		if (age >= ageMax) { ageMax = age; pris = e; }
	}
	crs_spr_quadDe[pris] = s + 1;
	return s;
}
/* emplacement du cache pris pour autre chose qu'un motif (texte, texte.c) : 4 tuiles ; index de la première
   tuile, ou 0 si aucun emplacement n'est libre pendant cette image. L'emplacement reste à l'appelant tant qu'il
   le touche à chaque image (crs_spr_garde). */
u16 crs_spr_reserve(void)
{
	u16 s = victime(1);
	if (s == 0xFFFF) return 0;
	u16 ancien = crs_spr_cleDe[s];
	if (ancien != 0xFFFF)
	{
		u16 m = ancien & 0x7FF;
		if (crs_spr_slotDe[m] == s + 1) crs_spr_slotDe[m] = 0;
		if (crs_spr_slotDe[NB_MOTIFS + m] == s + 1) crs_spr_slotDe[NB_MOTIFS + m] = 0;
	}
	crs_spr_cleDe[s] = 0xFFFF;
	crs_spr_blocDe[s] = 0;
	crs_spr_vuA[s] = crs_spr_image;
	return cacheBase + s * 4;
}
void crs_spr_garde(u16 tuile) { crs_spr_vuA[(tuile - cacheBase) >> 2] = crs_spr_image; }

/* n emplacements pris à la fin du cache pour autre chose (crs_plan.c) : première tuile, 0 si impossible.
   Les clés restent à $FFFF au-delà de cacheN (recherche des paires de crs_spr_a.s). */
u16 crs_spr_emprunte(u16 n)
{
	if (cacheN != cacheTotal || n + 64 > cacheN) return 0;
	for (u16 s = cacheN - n; s < cacheN; s++)
	{
		u16 ancien = crs_spr_cleDe[s];
		if (ancien != 0xFFFF)
		{
			u16 m = ancien & 0x7FF;
			if (crs_spr_slotDe[m] == s + 1) crs_spr_slotDe[m] = 0;
			if (crs_spr_slotDe[NB_MOTIFS + m] == s + 1) crs_spr_slotDe[NB_MOTIFS + m] = 0;
		}
		crs_spr_cleDe[s] = 0xFFFF;
		crs_spr_blocDe[s] = 0;
	}
	cacheN -= n;
	crs_spr_cacheN = cacheN;
	if (aiguille >= cacheN) aiguille = 0;
	u16 t = cacheBase + cacheN * 4;
	texte_libere(t, t + n * 4);
	return t;
}
void crs_spr_rend(void)
{
	for (u16 s = cacheN; s < cacheTotal; s++) { crs_spr_cleDe[s] = 0xFFFF; crs_spr_vuA[s] = crs_spr_image - 0x100; }
	cacheN = cacheTotal;
	crs_spr_cacheN = cacheN;
}
void crs_plan_image(u16 nV);

/* affiche les éléments [a, b) de la liste « objets composés puis sprites simples » ; renvoie l'indice du
   premier élément qui n'a pas pu être affiché entièrement, ou 0xFFFF si tout est passé */
static u16 plage(u16 a, u16 b, u16 nObj, const CrsObjet *obj, const CrsSprite *spr)
{
	if (a < nObj)
	{
		u16 e = b < nObj ? b : nObj;
		if (crs_spr_out >= crs_spr_out_fin) return a;
		u16 m = crs_spr_emet_obj(obj + a, e - a);
		if (m < e - a) return a + m;
		a = e;
	}
	if (a < b)
	{
		if (crs_spr_out >= crs_spr_out_fin) return a;
		u16 m = crs_spr_emet_spr(spr + (a - nObj), b - a);
		if (m < b - a) return a + m;
	}
	return 0xFFFF;
}

/* un groupe (objets + sprites) avec rotation du point de départ quand tout ne passe pas ; TRUE si tout
   est passé */
static bool groupe(u16 nObj, u16 nSpr, const CrsObjet *obj, const CrsSprite *spr, u16 *rot)
{
	u16 n = nObj + nSpr;
	u16 r = *rot < n ? *rot : 0;
	u16 arret = plage(r, n, nObj, obj, spr);
	if (arret == 0xFFFF && r) arret = plage(0, r, nObj, obj, spr);
	*rot = arret == 0xFFFF ? 0 : arret;
	return arret == 0xFFFF;
}

static u16 rotationE, rotationT, rotationO;
#define RESERVE_O       24
static u16 besoinO;     /* sprites réservés aux objets composés du jeu (crs_spr_affiche) */

u16 crs_table_pret __attribute__((used));
const VDPSprite *crs_spr_supp;
u16 crs_spr_nsupp;
void crs_spr_affiche(void)
{
	crs_spr_image++;
	nEnvois = 0;
	nDma = 0;
	nConv = 0;
	/* texte du jeu d'origine (couche texte du X68000, au-dessus de tout) : en tête de la table */
	crs_spr_out = texte_sprites(vdpSpriteCache);
	crs_spr_out_fin = vdpSpriteCache + MAX_SPRITES;
	/* sprites Mega Drive tout faits (logo MD de l'écran titre, menu.c) */
	for (u16 i = 0; i < crs_spr_nsupp && crs_spr_out < crs_spr_out_fin; i++) *crs_spr_out++ = crs_spr_supp[i];

	/* ordre de priorité (la Mega Drive affiche au plus 80 sprites, et 20 sprites ou 320 pixels par ligne : ce
	   sont les derniers de la liste qui manquent) :
	   1. le vaisseau du joueur ;
	   2. les sprites simples du jeu : tirs ennemis, bonus, petits éléments ;
	   3. les tirs du vaisseau ;
	   4. les objets composés du jeu : ennemis, gros vaisseaux, boss ;
	   5. les effets (explosions, débris).
	   Les tirs restent donc toujours visibles : quand un très gros vaisseau ne passe pas, c'est lui qui alterne
	   (rotation du point de départ) ou qui perd des morceaux sur les lignes chargées, pas les tirs.
	   Une part des 80 sprites (au plus RESERVE_O, selon ce que les objets ont pris à l'image précédente) reste
	   réservée aux objets : pendant une vague de tirs très dense, ce sont les tirs qui alternent (rotation),
	   et le boss reste au moins en partie à l'écran au lieu de disparaître. */
	u16 nV = crs_nb_obj_vaisseau, nObj = crs_nb_objets(), nS = crs_nb_sprites();
	u16 nT = crs_nb_sprites_t();
	u16 nObjE = crs_nb_objets_e(), nE = nObjE + crs_nb_sprites_e();
	u16 rien = 0;
	if (nV > nObj) nV = nObj;
	/* XSP affiche devant la priorité la plus haute (attributs, bits 0-5), le portage l'ordre des demandes : le
	   vaisseau de la fin (biplan, priorité $3A) est demandé après son ombre ($31). Tri stable des objets du
	   vaisseau, peu nombreux, par priorité décroissante. */
	for (u16 i = 1; i < nV; i++)
	{
		CrsObjet o = crs_obj_tampon[i];
		s16 j = i - 1;
		while (j >= 0 && (crs_obj_tampon[j].attr & 0x3F) < (o.attr & 0x3F)) { crs_obj_tampon[j + 1] = crs_obj_tampon[j]; j--; }
		crs_obj_tampon[j + 1] = o;
	}
	crs_plan_image(nV);                             /* boss final sur le plan A (crs_plan.c) */
	nObj = crs_nb_objets();
	u16 reserve = nObj > nV ? besoinO : 0;
	crs_spr_out_fin = vdpSpriteCache + MAX_SPRITES - reserve;
	bool ok = TRUE;
	if (nV && !groupe(nV, 0, crs_obj_tampon, crs_spr_tampon, &rien)) { crs_spr_sature[0]++; ok = FALSE; }
	else if (nS && !groupe(0, nS, crs_obj_tampon, crs_spr_tampon, &rotation)) crs_spr_sature[0]++;
	else if (nT && !groupe(0, nT, crs_obj_tampon, crs_sprt_tampon, &rotationT)) crs_spr_sature[1]++;
	crs_spr_out_fin = vdpSpriteCache + MAX_SPRITES;
	if (ok && nObj > nV)
	{
		VDPSprite *debutO = crs_spr_out;
		bool tout = groupe(nObj - nV, 0, crs_obj_tampon + nV, crs_spr_tampon, &rotationO);
		u16 pris = crs_spr_out - debutO;
		if (!tout) { crs_spr_sature[3]++; besoinO = RESERVE_O; }
		else besoinO = pris < RESERVE_O ? pris : RESERVE_O;
		ok = tout;
	}
	if (ok && nE && !groupe(nObjE, nE - nObjE, crs_obje_tampon, crs_spre_tampon, &rotationE)) crs_spr_sature[2]++;
	u16 n = nObj + nS + nT + nE;
	crs_profil[6] = crs_maintenant();

	/* liens de la table des sprites */
	u16 nSpr = crs_spr_out - vdpSpriteCache;
	crs_spr_compte[3] += n;
	crs_spr_compte[4] += nSpr;
	VDPSprite *d = vdpSpriteCache;
	if (nSpr == 0)
	{
		d->y = 0; d->size_link = 0; d->attribut = 0; d->x = 0;
		nSpr = 1;
	}
	else crs_spr_liens(d, nSpr);
	VDP_updateSprites(nSpr, DMA_QUEUE);
	crs_table_pret = crs_spr_image;                 /* table complète (relevés MAME : -Table) */
	crs_profil[7] = crs_maintenant();
}
