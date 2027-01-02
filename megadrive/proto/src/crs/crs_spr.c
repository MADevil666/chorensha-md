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
#include "crs_pre_md.h"
#include "cd_partage.h"
#include "cd.h"
#include "../texte.h"
#include "../decor.h"

extern const u8 crs_xsp_pcg[];
extern const u8 crs_spr_conv_rom[];
extern const u16 crs_spr_index[16][2048];

u16 crs_spr_emet_obj(const CrsObjet *o, u16 n);
u16 crs_spr_emet_spr(const CrsSprite *s, u16 n);
void crs_spr_liens(VDPSprite *t, u16 n);
void crs_spr_liens_sh(VDPSprite *t, u16 n);
bool crs_spr_sh;                                /* shadow/highlight actif (decor.c) : sprites prioritaires, rognés au HUD */

#define MAX_SPRITES     80              /* mode H40 */
#define MAX_ENVOIS      32              /* motifs envoyés en VRAM par image (DMA) */
#define MAX_CONV        4               /* dont convertis à la volée */
#define NB_MOTIFS       2048
#define CACHE_MIN       56              /* emplacements laissés aux sprites pendant un emprunt (crs_spr_emprunte) */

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

/* sprites de cette image préparés par le Mega-CD (cd.c, sub/prep.s) ; NULL : tout se fait ici */
CdPrep *crs_prep;
u16 crs_spr_emet_prep(const u16 *place, u16 n, const u16 *flux);
u16 crs_spr_emet_prep_spr(const u16 *pieces, u16 n);
static u16 cacheBase, cacheN, cacheTotal;
static u16 prio;                                /* 0x8000 en shadow/highlight (sinon assombris par le décor) */
/* pendant un boss du plan A (crs_plan.c), PAL3 porte les vraies couleurs de sa palette X68000 : les sprites de cette
   palette l'utilisent aussi, avec leurs motifs d'origine, sans conversion (16 : aucune) */
static u16 palVraie = 16;
#define CONV_VRAIE      0xFFFE
/* boss du stage 7 : PAL3 rangée autrement (tools/plan_boss_md.py) ; ses nacelles sont converties en ROM, sous la palette 13
   (tools/reduit_md.py), le reste à la volée avec cette table */
static const u8 *vraieConv;
static inline u16 conv_de(u16 pal, u16 motif)
{
	if (pal != palVraie) return crs_spr_index[pal][motif];
	return vraieConv ? crs_spr_index[13][motif] : CONV_VRAIE;
}
static inline const u8 *table_de(u16 pal) { return pal == palVraie && vraieConv ? vraieConv : crs_spr_conv[pal]; }
void crs_spr_mode_sh(bool sh)
{
	crs_spr_sh = sh;
	prio = sh ? 0x8000 : 0;
	for (u16 b = 0; b < 256; b++)
		crs_spr_attr[b] = TILE_ATTR_FULL((b & 15) == palVraie ? PAL3 : PAL0 + crs_spr_ligne_de[b & 15], sh, (b >> 7) & 1, (b >> 6) & 1, cacheBase);
}
extern u8 crs_spr_blocDe[256];
void crs_spr_pal_vraie(u16 pal, const u8 *conv)
{
	if (pal == palVraie) return;
	/* motifs en VRAM de l'ancienne et de la nouvelle palette : à recharger */
	for (u16 s = 0; s < 256; s++)
	{
		u16 k = crs_spr_cleDe[s], p = (k >> 11) & 15, m = k & 0x7FF;
		if (k == 0xFFFF || (p != pal && p != palVraie)) continue;
		if (!(k & 0x8000))
		{
			if (crs_spr_slotDe[m] == s + 1) crs_spr_slotDe[m] = 0;
			if (crs_spr_slotDe[NB_MOTIFS + m] == s + 1) crs_spr_slotDe[NB_MOTIFS + m] = 0;
		}
		crs_spr_cleDe[s] = 0xFFFF;
		crs_spr_blocDe[s] = 0;
	}
	palVraie = pal;
	vraieConv = conv;
	crs_spr_mode_sh(crs_spr_sh);
}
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
/* mesure de la file DMA (main.c) : motifs envoyés, transferts, chargements refusés faute de budget (cette image) */
u16 crs_spr_envois, crs_spr_ndma, crs_spr_refus;
u16 crs_spr_manque[2] __attribute__((used));    /* mesure : morceaux absents de l'écran, faute d'emplacement ; faute de temps d'envoi */

/* Avance de l'affichage, avec un Mega-CD : crs_spr_affiche commence avant l'envoi de l'image d'avant (« en attente »,
   main.c), pour absorber les pics (vague qui arrive, beaucoup de motifs à charger). La table des sprites est alors double,
   et les motifs peuvent partir en VRAM une trame trop tôt : jamais sur un emplacement que l'image en attente montre (vu à
   l'image d'avant), et sans dépasser ce qu'un retour de trame peut envoyer. */
static VDPSprite *table = vdpSpriteCache;
VDPSprite *crs_spr_table __attribute__((used)); /* contrôle : dernière table complète */
#define TOT_OCTETS      3600
#define TOT_DMA         32              /* transferts (file de SGDK : 80) */
static void file_dma(void *src, u16 vram, u16 mots)
{
	if (crs_envoi_en_attente() && (DMA_getQueueTransferSize() + (mots << 1) > TOT_OCTETS || DMA_getQueueSize() > TOT_DMA)) crs_attend_envoi();
	/* la file est vidée par l'interruption du retour de trame */
	u16 sr;
	__asm__ volatile ("move.w %%sr,%0\n\tmove.w #0x2700,%%sr" : "=d"(sr) : : "cc", "memory");
	DMA_queueDma(DMA_VRAM, src, vram, mots, 2);
	__asm__ volatile ("move.w %0,%%sr" : : "d"(sr) : "cc", "memory");
}

extern u8 crs_spr_quadDe[256], crs_spr_blocDe[256];

/* effets pré-composés (tools/precompose_md.py) : sprite i -> emplacement + 1 de son premier morceau (0 : absent
   de la VRAM) ; par emplacement, sprite pré-composé + 1 qui l'occupe (0 : autre chose). Un sprite occupe n
   emplacements consécutifs ; dès que l'un d'eux est repris, le sprite entier est oublié. */
extern const u8 crs_pre_tuiles[];
static u8 *preSlot;                     /* CRS_PRE_NSPR_CH octets (chaînes), dans le tas (RAM très juste : crs_spr_init) */
/* effets : seulement avec un Mega-CD ; leur table prend alors un tampon de la logique, inutile ici */
#define PRE_SLOT_E      ((u8 *)crs_spre_tampon)
_Static_assert(CRS_PRE_NSPR - CRS_PRE_NSPR_CH <= (CRS_SPRE_MAX + 1) * sizeof(CrsSprite), "effets_max_tuiles trop grand");
static inline u8 *pre_slot(u16 id) { return id < CRS_PRE_NSPR_CH ? preSlot + id : PRE_SLOT_E + (id - CRS_PRE_NSPR_CH); }
static u16 preDe[256];
static u16 preSlots;                    /* emplacements tenus par les sprites pré-composés */
static bool preBloque;                  /* un chargement a échoué dans cette image : plus d'essai avant la suivante */
static u16 preEnvois;                   /* emplacements chargés pour eux dans cette image */
volatile u16 crs_pre_max __attribute__((used)) = 64;
#define PRE_MAX         crs_pre_max              /* au plus, pour laisser le cache aux motifs du jeu */
/* derniers sprites pré-composés chargés (id + 1) : une chaîne qui tourne change d'image presque à chaque image ;
   ses anciennes images, plus affichées, sont réutilisées en premier au lieu de chasser les motifs du jeu */
#define PRE_RECENTS     8
static u16 preRecents[PRE_RECENTS];
static u16 preRi;
volatile u16 crs_pre_envois_e __attribute__((used)) = 24; /* effets, avec un Mega-CD */
static bool preEffets;                  /* pre_affiche en cours */
volatile u16 crs_pre_envois __attribute__((used)) = 12;    /* (réglé sous émulateur) */
#define PRE_ENVOIS      crs_pre_envois              /* par image (48 tuiles, ~7 lignes de DMA) : la DMA arrête le 68000 */
static void pre_oublie(u16 s)
{
	u16 id = preDe[s];
	if (!id) return;
	id--;
	u8 *ps = pre_slot(id);
	u16 s0 = *ps - 1, n = crs_pre_spr[id].n;
	for (u16 j = 0; j < n; j++) preDe[s0 + j] = 0;
	*ps = 0;
	preSlots -= n;
}
/* mesure : sprites pré-composés affichés, objets affichés ainsi, chargements, refus */
u32 crs_pre_compte[4] __attribute__((used));
/* mesure (sonde MAME) : sprites pris dans la table par groupe à cette image : texte et ajouts, vaisseau, sprites
   simples du jeu (tirs ennemis...), tirs du vaisseau, objets composés, effets ; puis demandes de la logique :
   objets, sprites simples, tirs du vaisseau, effets (objets + sprites) */
u8 crs_spr_parts[12] __attribute__((used));
/* seconde chance réussie : sprites simples puis tous les tirs du vaisseau ; tirs du vaisseau */
u32 crs_spr_sature2[2] __attribute__((used));
u16 crs_sans_seconde __attribute__((used));     /* tests (MAME) : 1 = pas de seconde chance */

/* le Mega-CD ne répond plus (cd.c) : la logique d'ici va reprendre le tampon qui porte la table des effets */
void crs_spr_oublie_effets(void)
{
	if (!CRS_PRE_NOBJ) return;
	for (u16 s = 0; s < 256; s++) if (preDe[s] > CRS_PRE_NSPR_CH) pre_oublie(s);
	memset(preRecents, 0, sizeof(preRecents));
}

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
	if (!preSlot) preSlot = MEM_alloc(CRS_PRE_NSPR_CH);
	memset(preSlot, 0, CRS_PRE_NSPR_CH);
	if (crs_cd) memset(PRE_SLOT_E, 0, CRS_PRE_NSPR - CRS_PRE_NSPR_CH);
	memset(preDe, 0, sizeof(preDe));
	memset(preRecents, 0, sizeof(preRecents));
	preSlots = 0;
	/* clés à $FFFF jusqu'au bout du tableau : la recherche d'une paire (crs_spr_a.s) lit l'emplacement s + 1 */
	for (u16 i = 0; i < 256; i++) { crs_spr_cleDe[i] = 0xFFFF; crs_spr_vuA[i] = 0x8000; }
	/* octet haut des attributs X68000 : bit 7 = miroir V, bit 6 = miroir H, bits 3-0 = palette */
	crs_spr_mode_sh(crs_spr_sh);
	aiguille = 0;
	crs_spr_image = 0;
	rotation = 0;
	/* sprites sur PAL0-PAL1 : en shadow/highlight, les couleurs 14 et 15 de PAL3 sont des opérateurs pour les
	   sprites (pas pour les plans) ; le décor prend donc PAL2-PAL3 (decor.c) */
	PAL_setPalette(PAL0, crs_spr_ligne0, DMA);
	PAL_setPalette(PAL1, crs_spr_ligne1, DMA);
}

/* fin du jeu (L_00db70 : D_04b71e fondue vers le blanc dans D_04b51e) : les 2 lignes des sprites. Le bandeau du score les
   utilise aussi : il blanchit avec le reste de l'écran. */
static u16 blanc;
void crs_spr_blanc(u16 d)
{
	extern u32 crs_echant_tampon[];              /* prêté par le bord du plan des boss (crs_plan.c), inutile ici : RAM pleine */
	u16 *md = (u16 *)crs_echant_tampon;
	d &= ~3;                                     /* toutes les 4 images, comme l'original */
	if (d == blanc) return;
	blanc = d;
	for (u16 i = 0; i < 32; i++)
	{
		u16 c = i < 16 ? crs_spr_ligne0[i] : crs_spr_ligne1[i - 16], r = 0;
		for (u16 k = 1; k < 12; k += 4)
		{
			u16 v = (c >> k) & 7;
			r |= (v + (((7 - v) * d + 256) >> 9)) << k;
		}
		md[i] = r;
	}
	PAL_setColors(0, md, 32, DMA_QUEUE);
}

/* place pour une conversion à la volée : l'image en attente a peut-être encore les siennes à envoyer */
static u8 *tampon_conv(void) { crs_attend_envoi(); return tampon[nConv++]; }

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
	if (conv == CONV_VRAIE) src = crs_xsp_pcg + ((u32)motif << 7);
	else if (conv != 0xFFFF) src = crs_spr_conv_rom + ((u32)conv << 7);
	else
	{
		/* couple non relevé : conversion des couleurs à la volée */
		const u8 *p = crs_xsp_pcg + ((u32)motif << 7);
		const u8 *t = table_de(pal);
		u8 *d = tampon_conv();
		crs_spr_compte[2]++;
		for (u16 k = 0; k < 128; k++) d[k] = t[p[k]];
		src = d;
	}
	file_dma((void *)src, (cacheBase + s * 4) * 32, 64);
	nEnvois++;
	nDma++;
}

/* victime : on avance à partir de l'aiguille ; on prend un emplacement (n = 1) ou n emplacements
   consécutifs (n = 2) inutilisés depuis 8 images, à défaut les premiers qui n'ont pas servi pendant cette
   image ; 0xFFFF si aucun */
static u16 victime_age(u16 n, bool strict);
static u16 victime(u16 n) { return victime_age(n, FALSE); }
/* strict : seulement des emplacements inutilisés depuis plus de 8 images (effets pré-composés : ne chassent
   jamais un motif affiché récemment) */
u16 crs_sans_reste __attribute__((used));       /* tests : 1 = renoncer après 24 départs */
static u16 victime_age(u16 n, bool strict)
{
	u16 s = aiguille, secours = 0xFFFF, img = crs_spr_image, dernier = cacheN - n;
	/* 24 départs d'abord ; rien trouvé : le reste du cache avant de renoncer (le morceau manquerait à l'écran) */
	s16 k = cacheN < 24 ? cacheN : 24, reste = strict || crs_sans_reste ? 0 : cacheN - k;
	for (;; k--)
	{
		if (k <= 0)
		{
			if (secours != 0xFFFF || reste <= 0) break;
			k += reste;
			reste = 0;
			if (k <= 0) break;
		}
		if (s > dernier) { s = 0; if (n > 1) continue; }
		/* du dernier emplacement au premier : un emplacement trop récent écarte d'un coup tous les départs qui le
		   contiennent (les mêmes cases étaient relues n fois) */
		const u16 *v = crs_spr_vuA + s + n;
		u16 j = n;
		while (j && (u16)(img - *--v) > 8) j--;
		if (!j) { secours = s; break; }
		if (secours == 0xFFFF && !strict)
		{
			/* à défaut : le premier départ dont aucun emplacement n'a servi à cette image */
			u16 i = j;
			v++;
			while (i && *--v != img) i--;
			if (!i) secours = s;
			else j = i;
		}
		s += j;
		k -= j - 1;
	}
	if (s >= cacheN) s = 0;
	if (secours == 0xFFFF) { aiguille = s; crs_spr_compte[1]++; if (!strict) crs_spr_manque[0]++; return 0xFFFF; }
	for (u16 j = 0; j < n; j++) if ((u16)(crs_spr_image - crs_spr_vuA[secours + j]) == 1) { crs_attend_envoi(); break; }
	s = secours + n;
	aiguille = s >= cacheN ? 0 : s;
	for (u16 j = 0; j < n; j++) pre_oublie(secours + j);
	return secours;
}

/* appelée par crs_spr_a.s quand le motif n'est pas en VRAM : emplacement, ou -1 si impossible pendant
   cette image */
s16 __attribute__((used, noinline)) crs_spr_charge(u16 motif, u16 pal)
{
	crs_spr_compte[0]++;
	if (nEnvois >= MAX_ENVOIS || nDma >= MAX_DMA) { crs_spr_refus++; crs_spr_manque[1]++; return -1; }
	u16 conv = conv_de(pal, motif);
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
	if (nEnvois + 2 > MAX_ENVOIS || nDma + 2 > MAX_DMA) { crs_spr_refus++; crs_spr_manque[1]++; return -1; }
	u16 c1 = conv_de(pal, m1), c2 = conv_de(pal, m2);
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
extern const u8 crs_spr_conv_miroir[], crs_spr_conv_miroir_fin[];
s16 __attribute__((used, noinline)) crs_spr_charge_bloc(const u16 *k, u16 desc)
{
	u16 forme = desc >> 4, n = forme == 3 ? 4 : 2, w = forme == 2 ? 1 : 2, h = forme == 1 ? 1 : 2;
	crs_spr_compte[0] += n;
	u16 dma = h == 1 ? n : 2 * n;
	if (nEnvois + n > MAX_ENVOIS || nDma + dma > MAX_DMA) { crs_spr_refus++; crs_spr_manque[1]++; return -1; }
	u16 c[4], besoin = 0;
	for (u16 i = 0; i < n; i++) 
	{
		c[i] = conv_de((k[i] >> 11) & 15, k[i] & 0x7FF);
		/* copie retournée absente de la ROM (tools/miroir_conv.py) : retournée ici */
		if (((desc >> i) & 1) && c[i] < CONV_VRAIE && c[i] >= (u16)((u32)(crs_spr_conv_miroir_fin - crs_spr_conv_miroir) >> 7)) c[i] = 0xFFFF;
		/* vraies couleurs, pièce retournée : pas en ROM, retournée ici */
		besoin += c[i] == 0xFFFF || (c[i] == CONV_VRAIE && ((desc >> i) & 1));
	}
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
		if (c[i] == CONV_VRAIE && !ret) src[i] = crs_xsp_pcg + ((u32)(k[i] & 0x7FF) << 7);
		else if (c[i] < CONV_VRAIE) src[i] = (ret ? crs_spr_conv_miroir : crs_spr_conv_rom) + ((u32)c[i] << 7);
		else
		{
			/* couple non relevé : conversion à la volée (et retournement : colonnes de 8 pixels échangées,
			   pixels de chaque ligne inversés) */
			const u8 *p = crs_xsp_pcg + ((u32)(k[i] & 0x7FF) << 7);
			const u8 *t = table_de((k[i] >> 11) & 15);
			u8 *d = tampon_conv();
			crs_spr_compte[2]++;
			if (!ret) for (u16 j = 0; j < 128; j++) d[j] = t[p[j]];
			else
				for (u16 j = 0; j < 128; j += 4)
					for (u16 b = 0; b < 4; b++)
					{
						u8 v = p[(j ^ 64) + 3 - b];
						if (c[i] != CONV_VRAIE) v = t[v];
						d[j + b] = (v << 4) | (v >> 4);
					}
			src[i] = d;
		}
	}
	u32 v = (u32)(cacheBase + s * 4) * 32;
	for (u16 j = 0; j < w; j++)
	{
		if (h == 1) { file_dma((void *)src[j], v, 64); v += 128; continue; }
		for (u16 col = 0; col < 2; col++, v += 128)
		{
			file_dma((void *)(src[2 * j] + col * 64), v, 32);
			file_dma((void *)(src[2 * j + 1] + col * 64), v + 64, 32);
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
	/* CACHE_MIN emplacements au moins restent aux sprites. Le plus gros boss (stage 6) en emprunte 119 sur 182 : à
	   revoir si des tuiles sont ajoutées au HUD ou au décor (v1.3 : forme 2 du boss 6 refusée, restée en sprites) */
	if (cacheN != cacheTotal || n + CACHE_MIN > cacheN) return 0;
	for (u16 s = cacheN - n; s < cacheN; s++)
	{
		pre_oublie(s);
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

/* ------------------------------------------------------------------ effets pré-composés */
/* chargement du sprite id (une DMA) dans des emplacements périmés ; FALSE si le budget de l'image, le plafond
   ou le cache ne le permettent pas */
static bool __attribute__((noinline)) pre_charge(u16 id)
{
	const CrsPreSpr *p = &crs_pre_spr[id];
	u16 n = p->n;
	if (preEnvois + n > (preEffets ? crs_pre_envois_e : PRE_ENVOIS) || nEnvois + n > MAX_ENVOIS || nDma + 2 > MAX_DMA || preSlots + n > PRE_MAX)
	{
		preBloque = TRUE;
		return FALSE;
	}
	u16 s = 0xFFFF, kMeilleur = 0, ageMax = 0;
	for (u16 k = 0; k < PRE_RECENTS; k++)
	{
		u16 r = preRecents[k];
		if (!r) continue;
		u16 s2 = *pre_slot(r - 1);
		if (!s2) { preRecents[k] = 0; continue; }
		u16 age = crs_spr_image - crs_spr_vuA[s2 - 1];
		if (age > ageMax && crs_pre_spr[r - 1].n >= n) { ageMax = age; s = s2 - 1; kMeilleur = k; }
	}
	if (s != 0xFFFF) { if (ageMax == 1) crs_attend_envoi(); pre_oublie(s); preRecents[kMeilleur] = 0; }
	else s = victime_age(n, TRUE);
	if (s == 0xFFFF) { preBloque = TRUE; return FALSE; }
	preRecents[preRi] = id + 1;
	if (++preRi >= PRE_RECENTS) preRi = 0;
	for (u16 j = 0; j < n; j++)
	{
		u16 e = s + j, ancien = crs_spr_cleDe[e];
		if (ancien != 0xFFFF && !(ancien & 0x8000))
		{
			u16 m = ancien & 0x7FF;
			if (crs_spr_slotDe[m] == e + 1) crs_spr_slotDe[m] = 0;
			if (crs_spr_slotDe[NB_MOTIFS + m] == e + 1) crs_spr_slotDe[NB_MOTIFS + m] = 0;
		}
		crs_spr_cleDe[e] = 0xFFFF;
		crs_spr_blocDe[e] = 0;
		crs_spr_vuA[e] = crs_spr_image;
		preDe[e] = id + 1;
	}
	preSlots += n;
	*pre_slot(id) = s + 1;
	file_dma((void *)(crs_pre_tuiles + ((u32)p->tuile << 5)), (cacheBase + s * 4) * 32, p->mots);
	nEnvois += n;
	preEnvois += n;
	nDma += 2;                                      /* une de plus si la source franchit une limite de 128 Ko */
	crs_pre_compte[2]++;
	return TRUE;
}

/* un objet pré-composé : TRUE s'il a été affiché (tous ses sprites en VRAM et de la place dans la table).
   Les sprites manquants sont chargés au passage : l'objet est affiché en pièces tant qu'il en manque. */
static bool __attribute__((noinline)) pre_objet(const CrsPreVar *v, const CrsObjet *o)
{
	u16 ns = v->nspr;
	VDPSprite *d = crs_spr_out;
	if (d + ns > crs_spr_out_fin) return FALSE;
	const u8 *ps = pre_slot(v->spr0);
	/* tout ou rien : une explosion change d'image à chaque image du jeu, un chargement partiel serait perdu */
	u16 besoin = 0;
	for (u16 i = 0; i < ns; i++) if (!ps[i]) besoin += crs_pre_spr[v->spr0 + i].n;
	if (besoin)
	{
		/* sprites déjà en VRAM marqués vus d'abord : pre_charge ne doit pas reprendre l'emplacement d'un sprite
		   de ce même objet (il resterait sans emplacement, et vuA[-1] serait écrit : cacheTotal) */
		for (u16 i = 0; i < ns; i++)
			if (ps[i]) { u16 *va = crs_spr_vuA + ps[i] - 1; for (u16 j = crs_pre_spr[v->spr0 + i].n; j; j--) *va++ = crs_spr_image; }
		/* effets : seulement avec de l'avance (l'image d'avant pas encore envoyée) et sans avoir à l'attendre */
		if (preEffets && !(crs_envoi_en_attente() && DMA_getQueueTransferSize() + (besoin << 7) <= TOT_OCTETS && DMA_getQueueSize() + ns <= TOT_DMA))
		{
			crs_pre_compte[3]++;
			return FALSE;
		}
		if (preBloque || preEnvois + besoin > (preEffets ? crs_pre_envois_e : PRE_ENVOIS) || nEnvois + besoin > MAX_ENVOIS || preSlots + besoin > PRE_MAX)
		{
			crs_pre_compte[3]++;
			return FALSE;
		}
		for (u16 i = 0; i < ns; i++)
			if (!ps[i] && !pre_charge(v->spr0 + i)) { crs_pre_compte[3]++; return FALSE; }
	}
	u16 fh = (o->attr >> 14) & 1, fv = o->attr >> 15;
	u16 base = TILE_ATTR_FULL(PAL0 + v->ligne, FALSE, fv, fh, cacheBase - 4) | prio;
	s16 ox = o->x, oy = o->y;
	u16 img = crs_spr_image;
	const CrsPreSpr *p = crs_pre_spr + v->spr0;
	for (u16 i = ns; i; i--, p++, ps++)
	{
		u16 s = *ps;
		if (!s) continue;                       /* par sécurité : jamais d'écriture hors de vuA */
		u16 *va = crs_spr_vuA + s - 1;
		for (u16 j = p->n; j; j--) *va++ = img;
		s16 x = ox + p->dx[fh], y = oy + p->dy[fv];
		if ((u16)(x + p->w8 - 129) >= (u16)(319 + p->w8) || (u16)(y + p->h8 - 129) >= (u16)(223 + p->h8)) continue;
		d->y = y;
		d->size_link = p->taille;
		d->attribut = base + (s << 2);
		d->x = x;
		d++;
	}
	crs_pre_compte[0] += d - crs_spr_out;
	crs_pre_compte[1]++;
	crs_spr_out = d;
	return TRUE;
}

/* chaînes pré-composées : pour chaque chaîne notée par son talon, les pièces écrites (F_02c9fe n'écrit pas une
   pièce dont x ou y en 1/64 de pixel sort de 0..$43FF : elle est loin hors de l'écran) doivent être exactement
   celles attendues (motif, attributs, position par rapport au centre). La chaîne est alors affichée en gros
   sprites et ses pièces sont sorties de la liste (y = 0 : hors écran). Sinon, ou faute de place en VRAM, elle
   reste en pièces. */
u32 crs_ch_compte[8] __attribute__((used));     /* mesure : chaînes vues, pré-composées ; refus : rien d'écrit, sans
                                                   image, pièces différentes, palette, place ; dernier refus */
static u16 chGain;                              /* sprites gagnés par les chaînes à cette image */
#define CH_ACTIF        30                      /* images de chaînes pré-composées après une saturation */
static u16 chActif;
/* chaînes reconnues par le Mega-CD : les mêmes, à partir du choix de la variante */
static void __attribute__((noinline)) ch_affiche_prep(void)
{
	chGain = 0;
	const CdCh *c = crs_prep->ch;
	for (u16 i = crs_prep->nChaines; i; i--, c++)
	{
		u16 num = 0x2000 | c->ta;
		const CrsPreVar *v = crs_pre_var + c->k, *fin = crs_pre_var + CRS_PRE_NVAR;
		while (v < fin && v->num == num && v->pal != c->pal) v++;
		if (v >= fin || v->num != num) continue;
		CrsObjet o = { c->x, c->y, num, 0 };
		VDPSprite *d = crs_spr_out;
		if (!pre_objet(v, &o)) continue;
		chGain += c->n - (crs_spr_out - d);
		u16 *p = crs_prep->spr[c->idx];
		for (u16 j = c->n; j; j--, p += 5) *p = 0xFFFF;
	}
}
/* tables des chaînes pour le Mega-CD (cd.c) : crs_pre_ch puis crs_pre_chp ; octets, 0 si elles ont changé de forme */
u16 crs_spr_tables_ch(const void **ch, const void **chp)
{
	_Static_assert(!CRS_PRE_NCH || CRS_PRE_CH_NMAX == 8, "sub/sub.c, chaines");
	if (CRS_PRE_NCH != 2 || crs_pre_ch_n[0] != 5 || crs_pre_ch_n[1] != 7) return 0;
	*ch = crs_pre_ch; *chp = crs_pre_chp;
	return sizeof(crs_pre_chp);
}
static void __attribute__((noinline)) ch_affiche(void)
{
	if (crs_prep) { ch_affiche_prep(); return; }
	const CrsSprite *e = crs_spr_ptr;
	chGain = 0;
	for (const CrsCh *c = crs_l_ch; c < crs_ch_ptr; c++)
	{
		s16 cx = c->x, cy = c->y;
		/* pièces à 32 pixels au plus du centre : toutes hors de 0..271 (rien d'écrit) */
		if ((u16)(cx + 48) >= 272 + 96 || (u16)(cy + 48) >= 272 + 96) continue;
		u16 ta = c->ta;
		u16 k = crs_pre_ch[ta];
		if (k == 0xFFFF) continue;
		CrsSprite *s0 = crs_l_spr + c->idx, *s = s0;
		if (s >= e) continue;
		crs_ch_compte[0]++;
		u16 n = crs_pre_ch_n[ta >> 8], at = s->attr, j;
		const CrsPreChP *p = crs_pre_chp + ta * CRS_PRE_CH_NMAX;
		for (j = n; j; j--, p++)
		{
			u16 x = cx + p->dx, y = cy + p->dy;
			if (s < e && s->x == x && s->motif == p->motif && ((s->y ^ y) & 0x3FF) == 0 && s->attr == at) s++;
			else if (x < 272 && y < 272) break;     /* pièce écrite par l'original, mais pas celle-là */
		}
		if (j) { crs_ch_compte[4]++; continue; }
		if (s == s0) { crs_ch_compte[2]++; continue; }
		u8 pal = (at >> 8) & 15;
		u16 num = 0x2000 | ta;
		const CrsPreVar *v = crs_pre_var + k, *fin = crs_pre_var + CRS_PRE_NVAR;
		while (v < fin && v->num == num && v->pal != pal) v++;
		if (v >= fin || v->num != num) { crs_ch_compte[5]++; continue; }
		CrsObjet o = { cx, cy, num, 0 };
		VDPSprite *d = crs_spr_out;
		if (!pre_objet(v, &o)) { crs_ch_compte[6]++; continue; }
		chGain += (s - s0) - (crs_spr_out - d);
		for (; s0 < s; s0++) s0->y = 0;
		crs_ch_compte[1]++;
	}
}

/* effets regroupés en gros sprites (préparés par le Mega-CD) : affichés ici, puis marqués vides (objet sans pièce) pour le
   groupe des effets ; ceux qui n'ont pas de place en VRAM y restent en pièces. Un effet allégé est montré complet. */
u16 crs_sans_effets __attribute__((used));      /* tests : 1 = tous en pièces */
static void __attribute__((noinline)) pre_affiche(const CrsObjet *o, u16 n)
{
	crs_prep->vide = 0xFFFF;
	preEffets = TRUE;
	preBloque = FALSE;
	for (u16 *place = crs_prep->objep; n; n--, o++, place++)
	{
		u16 num = o->numero & 0x1FFF;
		if (num >= 2048) continue;
		u16 k = crs_pre_de[num];
		if (k == 0xFFFF) continue;
		u8 pal = (o->attr >> 8) & 15;
		const CrsPreVar *v = crs_pre_var + k, *fin = crs_pre_var + CRS_PRE_NVAR;
		while (v < fin && v->num == num && v->pal != pal) v++;
		if (v < fin && v->num == num && pre_objet(v, o)) *place = __builtin_offsetof(CdPrep, vide) - __builtin_offsetof(CdPrep, flux);
	}
	preEffets = FALSE;
}

void crs_plan_image(u16 nV);
extern u16 crs_plan_octets, crs_plan_octets_bord;

/* affiche les éléments [a, b) de la liste « objets composés puis sprites simples » ; renvoie l'indice du
   premier élément qui n'a pas pu être affiché entièrement, ou 0xFFFF si tout est passé */
/* objets préparés par le Mega-CD, sauf ceux qu'il a laissés (place $FFFF) ; compte comme crs_spr_emet_obj */
static u16 emet_objets(const CrsObjet *obj, u16 n)
{
	if (!crs_prep) return crs_spr_emet_obj(obj, n);
	const u16 *place = obj >= crs_l_obje ? crs_prep->objep + (obj - crs_l_obje) : crs_prep->objp + (obj - crs_l_obj);
	u16 m = 0;
	while (TRUE)
	{
		m += crs_spr_emet_prep(place + m, n - m, crs_prep->flux);
		if (m >= n || place[m] != 0xFFFF || !crs_spr_emet_obj(obj + m, 1)) return m;
		if (++m >= n) return m;
	}
}
static u16 emet_sprites(const CrsSprite *spr, u16 n)
{
	if (!crs_prep) return crs_spr_emet_spr(spr, n);
	const u16 *p;
	if (spr >= crs_l_sprt) p = crs_prep->sprt[spr - crs_l_sprt];
	else if (spr >= crs_l_spre) p = crs_prep->spre[spr - crs_l_spre];
	else p = crs_prep->spr[spr - crs_l_spr];
	return crs_spr_emet_prep_spr(p, n);
}
/* place d'un objet, déplacée avec lui dans la liste (tri du vaisseau, objets derrière un boss ; crs_plan.c) */
static inline u16 place_de(u16 i) { return crs_prep ? crs_prep->objp[i] : 0; }
static inline void place_met(u16 i, u16 v) { if (crs_prep) crs_prep->objp[i] = v; }
static u16 plage(u16 a, u16 b, u16 nObj, const CrsObjet *obj, const CrsSprite *spr)
{
	if (a < nObj)
	{
		u16 e = b < nObj ? b : nObj;
		if (crs_spr_out >= crs_spr_out_fin) return a;
		u16 m = emet_objets(obj + a, e - a);
		if (m < e - a) return a + m;
		a = e;
	}
	if (a < b)
	{
		if (crs_spr_out >= crs_spr_out_fin) return a;
		u16 m = emet_sprites(spr + (a - nObj), b - a);
		if (m < b - a) return a + m;
	}
	return 0xFFFF;
}

/* un groupe (objets + sprites) avec rotation du point de départ quand tout ne passe pas ; TRUE si tout
   est passé */
static u16 gDebut, gArret;      /* premier élément et arrêt du dernier groupe() */
static bool groupe(u16 nObj, u16 nSpr, const CrsObjet *obj, const CrsSprite *spr, u16 *rot)
{
	u16 n = nObj + nSpr;
	u16 r = *rot < n ? *rot : 0;
	u16 arret = plage(r, n, nObj, obj, spr);
	if (arret == 0xFFFF && r) arret = plage(0, r, nObj, obj, spr);
	*rot = arret == 0xFFFF ? 0 : arret;
	gDebut = r;
	gArret = arret;
	return arret == 0xFFFF;
}

/* seconde chance (crs_spr_affiche) : affiche ce que le dernier groupe() coupé n'a pas montré, c'est-à-dire
   [arret, n) puis [0, debut) si debut <= arret, sinon [arret, debut) ; TRUE si tout est passé */
static bool reprise(u16 nObj, u16 nSpr, const CrsObjet *obj, const CrsSprite *spr, u16 debut, u16 arret)
{
	u16 n = nObj + nSpr;
	if (crs_spr_out >= crs_spr_out_fin) return FALSE;
	if (debut > arret) return plage(arret, debut, nObj, obj, spr) == 0xFFFF;
	if (plage(arret, n, nObj, obj, spr) != 0xFFFF) return FALSE;
	return !debut || plage(0, debut, nObj, obj, spr) == 0xFFFF;
}

static u16 rotationE, rotationT, rotationO, rotationD;
extern u16 crs_plan_prio;
#define RESERVE_O       24
#define RESERVE_T       8               /* dont, pour les tirs du vaisseau, quand les tirs ennemis ne passent pas tous */
static u16 besoinO;     /* sprites réservés aux objets composés du jeu (crs_spr_affiche) */

u16 crs_table_pret __attribute__((used));
/* EFFECTS AUTO : sprites pris dans la table au-delà desquels les effets naissent allégés, en deçà desquels le calme est
   compté, et sa durée en images (variables : réglées sous MAME par --poke) */
volatile u16 crs_adapt_haut __attribute__((used)) = 52, crs_adapt_bas __attribute__((used)) = 48, crs_adapt_calme __attribute__((used)) = 8;
static u16 adaptCalme;
u16 crs_adapt_ne[2] __attribute__((used));      /* mesure (crs_talons.s) : effets nés complets, allégés */
const VDPSprite *crs_spr_supp;
u16 crs_spr_nsupp;
vu16 crs_sans_avance __attribute__((used));      /* tests : 1 = attendre l'envoi avant de commencer */
void crs_spr_affiche(void)
{
	/* deuxième table : tampon de la logique, inutile ici quand le Mega-CD la calcule */
	if (crs_prep && !crs_sans_avance) table = table == vdpSpriteCache ? (VDPSprite *)crs_spr_tampon : vdpSpriteCache;
	else { crs_attend_envoi(); table = vdpSpriteCache; }
	crs_spr_image++;
	crs_spr_refus = 0;
	preBloque = FALSE;
	preEnvois = 0;
	nEnvois = 0;
	nDma = 0;
	nConv = 0;
	/* texte du jeu d'origine (couche texte du X68000, au-dessus de tout) : en tête de la table */
	crs_spr_out = texte_sprites(table);
	crs_spr_out_fin = table + MAX_SPRITES;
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
	   et le boss reste au moins en partie à l'écran au lieu de disparaître. De même RESERVE_T pour les tirs du
	   vaisseau, qui alternent alors au lieu de disparaître tous. */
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
		CrsObjet o = crs_l_obj[i];
		u16 pl = place_de(i);
		s16 j = i - 1;
		while (j >= 0 && (crs_l_obj[j].attr & 0x3F) < (o.attr & 0x3F)) { crs_l_obj[j + 1] = crs_l_obj[j]; place_met(j + 1, place_de(j)); j--; }
		crs_l_obj[j + 1] = o;
		place_met(j + 1, pl);
	}
	crs_plan_image(nV);                             /* boss final sur le plan A (crs_plan.c) */
	/* tuiles du plan envoyées à cette image : autant de motifs en moins, pour tenir dans le retour de trame */
	nEnvois = (crs_plan_octets - crs_plan_octets_bord + decor_octets) >> 7;
	decor_octets = 0;
	if (nEnvois > MAX_ENVOIS / 2) nEnvois = MAX_ENVOIS / 2;
	nEnvois += (crs_plan_octets_bord + 127) >> 7;
	nObj = crs_nb_objets();
	/* boss sur le plan (priorité haute) : les objets que l'original dessine derrière lui (priorité XSP inférieure)
	   sont mis en fin de liste, dans le même ordre, et affichés en priorité basse, derrière le plan */
	u16 nD = 0;
	if (crs_plan_prio)
		for (s16 i = nObj - 1; i >= (s16)nV; i--)
			if ((crs_l_obj[i].attr & 0x3F) < crs_plan_prio)
			{
				CrsObjet o = crs_l_obj[i];
				u16 pl = place_de(i);
				u16 fin = nObj - 1 - nD;
				for (u16 k = i; k < fin; k++) { crs_l_obj[k] = crs_l_obj[k + 1]; place_met(k, place_de(k + 1)); }
				crs_l_obj[fin] = o;
				place_met(fin, pl);
				nD++;
			}
	u16 reserve = nObj > nV ? besoinO : 0;
	u16 reserveT = nT < RESERVE_T ? nT : RESERVE_T;
	if (reserve < reserveT) reserve = reserveT;
	crs_spr_out_fin = table + MAX_SPRITES - reserve;
	bool ok = TRUE;
	VDPSprite *m0 = crs_spr_out, *m1, *m2;
	crs_spr_parts[0] = m0 - table;
	crs_spr_parts[6] = nObj; crs_spr_parts[7] = nS; crs_spr_parts[8] = nT; crs_spr_parts[9] = nE;
	m1 = m2 = m0;
	/* coupures du premier passage (0 : non ; 1 : sprites simples coupés, tirs du vaisseau pas affichés ;
	   2 : tirs du vaisseau coupés) et où, pour la seconde chance */
	u16 coupe = 0, cDebut = 0, cArret = 0, tDebut = 0, tArret = 0;
	if (nV && !groupe(nV, 0, crs_l_obj, crs_l_spr, &rien)) { crs_spr_sature[0]++; ok = FALSE; m1 = m2 = crs_spr_out; }
	else
	{
		m1 = crs_spr_out;
		/* chaînes pré-composées : au rang des sprites simples, juste avant eux */
		chGain = 0;
		if (CRS_PRE_NCH && chActif && crs_ch_ptr != crs_l_ch && crs_options.tourelles) ch_affiche();
		if (nS && !groupe(0, nS, crs_l_obj, crs_l_spr, &rotation))
		{
			crs_spr_sature[0]++; m2 = crs_spr_out;
			coupe = 1; cDebut = gDebut; cArret = gArret;
			crs_spr_out_fin += reserveT;
			tArret = 0xFFFF;
			if (nT) { groupe(0, nT, crs_l_obj, crs_l_sprt, &rotationT); tDebut = gDebut; tArret = gArret; }
		}
		else if ((m2 = crs_spr_out, nT) && !groupe(0, nT, crs_l_obj, crs_l_sprt, &rotationT))
		{
			crs_spr_sature[1]++;
			coupe = 2; cDebut = gDebut; cArret = gArret;
		}
	}
	u16 coupe1 = coupe;                             /* coupure au premier passage (chaînes, plus bas) */
	crs_spr_parts[1] = m1 - m0; crs_spr_parts[2] = m2 - m1; crs_spr_parts[3] = crs_spr_out - m2;
	crs_spr_out_fin = table + MAX_SPRITES;
	VDPSprite *m3 = crs_spr_out;
	if (ok && nObj > nV)
	{
		VDPSprite *debutO = crs_spr_out;
		u16 nF = nObj - nV - nD;
		bool tout = !nF || groupe(nF, 0, crs_l_obj + nV, crs_l_spr, &rotationO);
		if (tout && nD)
		{
			VDPSprite *dd = crs_spr_out;
			tout = groupe(nD, 0, crs_l_obj + nV + nF, crs_l_spr, &rotationD);
			for (; dd < crs_spr_out; dd++) dd->attribut &= 0x7FFF;
		}
		u16 pris = crs_spr_out - debutO;
		if (!tout) { crs_spr_sature[3]++; besoinO = RESERVE_O; }
		else besoinO = pris < RESERVE_O ? pris : RESERVE_O;
		ok = tout;
	}
	/* seconde chance : la place que les objets n'ont pas prise revient d'abord aux tirs ennemis coupés, puis aux
	   tirs du vaisseau, avant les effets (explosions) */
	if (crs_sans_seconde) coupe = 0;
	if (ok && coupe == 1)
	{
		if (reprise(0, nS, crs_l_obj, crs_l_spr, cDebut, cArret))
		{
			crs_spr_sature2[0]++;
			coupe = 0;
			if (tArret != 0xFFFF && !reprise(0, nT, crs_l_obj, crs_l_sprt, tDebut, tArret)) ok = FALSE;
		}
		else ok = FALSE;
	}
	else if (ok && coupe == 2)
	{
		if (reprise(0, nT, crs_l_obj, crs_l_sprt, cDebut, cArret)) crs_spr_sature2[1]++;
		else ok = FALSE;
	}
	VDPSprite *m4 = crs_spr_out;
	if (CRS_PRE_NOBJ && crs_prep && ok && nObjE && !crs_sans_effets) pre_affiche(crs_l_obje, nObjE);
	if (ok && nE && !groupe(nObjE, nE - nObjE, crs_l_obje, crs_l_spre, &rotationE)) crs_spr_sature[2]++;
	crs_spr_parts[4] = m4 - m3; crs_spr_parts[5] = crs_spr_out - m4;
	/* chaînes : seulement quand la table sature (ou saturerait sans elles) ; elles coûtent plus de temps qu'elles
	   n'en font gagner, leur intérêt est de libérer des sprites */
	if (coupe1 || crs_spr_out + chGain >= table + MAX_SPRITES - 2) chActif = CH_ACTIF;
	else if (chActif) chActif--;
	if (crs_adapt)
	{
		/* EFFECTS AUTO : les prochains effets naissent allégés dès que la table approche de sa limite, et de nouveau
		   complets après ADAPT_CALME images tranquilles */
		u16 pris = crs_spr_out - table;
		if (pris >= crs_adapt_haut) { crs_adapt_leger = 0x8000; adaptCalme = crs_adapt_calme; }
		else if (pris >= crs_adapt_bas) adaptCalme = crs_adapt_calme;
		else if (adaptCalme) adaptCalme--;
		else crs_adapt_leger = 0;
	}
	u16 n = nObj + nS + nT + nE;
	if (crs_profil_actif) crs_profil[6] = crs_maintenant();

	/* liens de la table des sprites */
	u16 nSpr = crs_spr_out - table;
	crs_spr_compte[3] += n;
	crs_spr_compte[4] += nSpr;
	VDPSprite *d = table;
	if (nSpr == 0)
	{
		d->y = 0; d->size_link = 0; d->attribut = 0; d->x = 0;
		nSpr = 1;
	}
	else if (crs_spr_sh) crs_spr_liens_sh(d, nSpr);
	else crs_spr_liens(d, nSpr);
	crs_spr_envois = nEnvois; crs_spr_ndma = nDma;
	crs_spr_table = table;
	crs_table_pret = crs_spr_image;                 /* table complète (relevés MAME : -Table) */
	if (crs_profil_actif) crs_profil[7] = crs_maintenant();
	crs_attend_envoi();
	DMA_queueDma(DMA_VRAM, table, VDP_SPRITE_TABLE, nSpr << 2, 2);
}
