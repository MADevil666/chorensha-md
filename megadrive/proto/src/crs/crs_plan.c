/*
	Boss affichés sur le plan A au lieu de sprites (réglage BOSS PLANE du menu MEGA DRIVE, crs_options.plan_boss) :
	boss final (formes 2 à 4 du 2-7), boss du stage 3 (replié, déployé), corps du boss du stage 5, boss du stage 6 (forme 1 ; forme 2
	fermée et ouverte), corps du boss du stage 7 et de la première forme du 2-7 (piliers compris : sur le plan, ils
	ne sont plus raccourcis comme en sprites par tools/paires_frm.py). Les images intermédiaires restent en sprites.

	Ces boss font jusqu'à 230 pièces : trop pour les 80 sprites de la Mega Drive (clignotement, tirs invisibles,
	ralentissements). Ici :
	- les images sont précalculées à la compilation (tools/plan_boss_md.py -> plan_boss.h) : une image = un ou
	  plusieurs objets demandés ensemble (composants : numéro, miroir, décalage), reconnus dans les demandes de
	  l'image ; un jeu = les tuiles d'une ou plusieurs images, envoyées par DMA (TUILES_IMAGE par image) dans des
	  emplacements empruntés à la fin du cache des motifs (crs_spr_emprunte), pendant que les objets restent en
	  sprites ; le processeur ne calcule rien ;
	- puis les objets sont retirés des sprites et le plan A, pris au décor (decor_plan_a : sa couche avant est
	  alors sur le plan B, à la place du fond), est placé par ses registres de défilement. Le plan fait 32 x 64
	  tuiles : ses colonnes servent d'anneau (image plus large que 256 px) et, pour une image de plus de
	  LIGNES_DEFILE rangées (boss du stage 7 : 512 px de haut), ses rangées aussi ;
	- dès la musique du boss (crs_plan_musique), ou à défaut dès que le boss est repéré, le décor s'éteint en
	  fondu, la couche avant passe sur le plan B à la place du fond et revient seule (decor_fondu_a), et les
	  tuiles du boss sont chargées ; le boss reste en sprites jusqu'à ce que les deux soient faits. Le fond revient
	  en fondu au décompte de fin de stage (decor_bonus), ou au début du stage suivant (decor.c) ;
	- image plus demandée : le plan est aussitôt caché (défilé sur ses rangées vides, ou effacé pour une grande
	  image), puis rendu vide après ABSENCE images ; image d'un autre jeu : rendu tout de suite.
	Limites : toujours la palette normale — les éclairs quand le boss est touché ne sont pas montrés.
*/
#include "crs.h"
#include "../decor.h"

typedef struct { u16 nTuiles; const u32 *tuiles; } PlanJeu;          /* tuiles chargées ensemble en VRAM */
typedef struct { u16 numero, miroir; s16 dx, dy; } PlanComp;
typedef struct { u16 jeu; s16 minx8, miny8; u16 cols, rows; const u16 *carte; u16 nComp; const PlanComp *comp; } PlanImage;
#include "plan_boss.h"

u16 crs_spr_emprunte(u16 n);
void crs_spr_rend(void);

#define EMPLACEMENTS    120             /* au plus, emplacements de 4 tuiles empruntés au cache : 480 tuiles */
#define TUILES_IMAGE    48              /* tuiles envoyées par image pendant le chargement (1,5 Ko de DMA) */
#define ABSENCE         30
#define RANGEES         64              /* hauteur du plan */
#define LIGNES_DEFILE   36              /* au plus : image fixe dans le plan, cachée en défilant sur 28 rangées vides */
#define COMP_MAX        4

enum { LIBRE, CHARGEMENT, FONDU, ACTIF };    /* FONDU : couche avant du décor qui se retire (decor.c), boss en sprites */
static u16 etat, absent, tuile0, envoyees, jeu;
static const PlanImage *img;            /* image écrite dans le plan (NULL : aucune) */
static const PlanImage *prevu;          /* nouvelle image : plan déjà caché et placé pour elle */
static bool montree;
static bool annonce;                    /* jeu chargé à l'avance (musique du boss), boss pas encore repéré */
static s16 montre[32];                  /* colonne d'image montrée par chaque colonne du plan */
static s16 ligneDe[RANGEES];            /* rangée d'image montrée par chaque rangée du plan */
static u16 colonne[RANGEES], rangee[32];

static void libere(void)
{
	if (etat == ACTIF) decor_plan_a(FALSE);         /* plan vidé ; la couche avant ne revient qu'au stage suivant */
	if (etat != LIBRE) crs_spr_rend();
	etat = LIBRE;
}

void crs_plan_raz(void) { libere(); annonce = FALSE; }

/* emprunte la place des tuiles du jeu j et commence son chargement ; FALSE si le cache ne peut pas la prêter */
static bool charge(u16 j)
{
	/* seulement ce que le jeu demande (le plus gros : 473 tuiles, 119 emplacements) : le cache garde au moins 64
	   emplacements et n'en a que 183 depuis les tuiles du HUD ajoutées (chiffres rouges du menu) ; 120 fixes ne
	   passaient plus, aucun boss n'allait sur le plan */
	u16 n = (plan_jeux[j].nTuiles + 3) / 4;
	tuile0 = n <= EMPLACEMENTS ? crs_spr_emprunte(n) : 0;
	if (!tuile0) return FALSE;
	jeu = j;
	img = NULL;
	envoyees = 0;
	etat = CHARGEMENT;
	decor_fondu_a(FALSE);                           /* fondu : le fond s'efface, la couche avant passe sur le plan B */
	return TRUE;
}

/* TUILES_IMAGE tuiles de plus envoyées ; TRUE si le jeu est entièrement chargé */
static bool chargement(void)
{
	const PlanJeu *j = &plan_jeux[jeu];
	if (envoyees >= j->nTuiles) return TRUE;
	u16 k = j->nTuiles - envoyees;
	if (k > TUILES_IMAGE) k = TUILES_IMAGE;
	VDP_loadTileData(j->tuiles + envoyees * 8, tuile0 + envoyees, k, DMA_QUEUE);
	envoyees += k;
	return FALSE;                                   /* tuiles visibles à la prochaine image seulement */
}

/* Musiques des boss du plan : 0x20 boss final, 0x2n boss du stage n, avec l'objet de leur première image. Elles
   commencent 130 à 420 images avant que le boss soit repéré (relevé sous MAME, partie normale) : la couche avant
   du décor a le temps de sortir à sa vitesse normale (au plus ~120 images, stage 6) et les tuiles du boss d'être
   chargées : il arrive directement sur le plan. (Stages 1, 4, 5 : boss en sprites, rien à faire.) */
static const u16 musiques_boss[][2] = { { 0x20, 2952 }, { 0x22, 2865 }, { 0x23, 2868 }, { 0x25, 2910 }, { 0x26, 2897 }, { 0x27, 2939 } };
void crs_plan_musique(u16 n)
{
	if (!crs_options.plan_boss || etat != LIBRE) return;
	for (u16 m = 0; m < sizeof(musiques_boss) / sizeof(musiques_boss[0]); m++)
	{
		if (musiques_boss[m][0] != n) continue;
		for (u16 k = 0; k < sizeof(plan_images) / sizeof(plan_images[0]); k++)
			if (plan_images[k].comp[plan_images[k].nComp - 1].numero == musiques_boss[m][1]
				|| plan_images[k].comp[0].numero == musiques_boss[m][1])
			{
				annonce = charge(plan_images[k].jeu);
				return;
			}
	}
}

static inline u16 valeur(s16 ir, s16 ic)
{
	if (ir < 0 || ir >= (s16)img->rows || ic < 0 || ic >= (s16)img->cols) return 0;
	u16 c = img->carte[ir * img->cols + ic];
	return c ? (c + tuile0 - 1) | 0x8000 : 0;     /* priorité haute : devant les objets que le boss couvre */
}

/* tuiles du plan : celles de l'image visibles quand son coin est en (x0, y0) à l'écran ; neuf : tout réécrire */
static void anneau(s16 x0, s16 y0, bool neuf)
{
	bool grand = img->rows > LIGNES_DEFILE;
	u16 h = grand ? RANGEES : img->rows;
	u32 change[2] = { 0, 0 };
	if (grand)
	{
		/* rangées d'image haut - 18 .. haut + 45 dans le plan : les 29 visibles et une marge de chaque côté */
		s16 w = ((s16)(-y0) >> 3) - 18;
		for (u16 q = 0; q < RANGEES; q++)
		{
			s16 ir = w + ((q - w) & (RANGEES - 1));
			if (ligneDe[q] == ir) continue;
			ligneDe[q] = ir;
			if (!neuf) change[q >> 5] |= 1UL << (q & 31);
		}
	}
	else if (neuf)
		for (u16 q = 0; q < RANGEES; q++) ligneDe[q] = q;
	s16 debut = (s16)(-x0) >> 3;
	for (s16 k = 0; k < 32; k++)
	{
		s16 ic = debut + k;
		u16 p = ic & 31;
		if (!neuf && montre[p] == ic) continue;
		montre[p] = ic;
		for (u16 q = 0; q < h; q++) colonne[q] = valeur(ligneDe[q], ic);
		VDP_setTileMapDataColumn(BG_A, colonne, p, 0, h, 1, CPU);
	}
	for (u16 q = 0; q < RANGEES; q++)
	{
		if (!(change[q >> 5] & (1UL << (q & 31)))) continue;
		for (u16 p = 0; p < 32; p++) rangee[p] = valeur(ligneDe[q], montre[p]);
		VDP_setTileMapDataRow(BG_A, rangee, q, 0, 32, CPU);
	}
}

/* plan caché : défilé sur ses rangées vides, ou effacé (l'image sera réécrite) */
static void cache(void)
{
	if (!img || !montree) return;
	montree = FALSE;
	if (img->rows <= LIGNES_DEFILE) VDP_setVerticalScrollVSync(BG_A, (img->rows << 3) & 511);
	else
	{
		VDP_clearTileMapRect(BG_A, 0, 0, 32, RANGEES);
		img = NULL;
	}
}

/* composants d'une image trouvés dans les demandes [nV, n), le premier étant l'objet i0 : leurs indices dans idx */
static bool reconnait(const PlanImage *im, u16 nV, u16 n, u16 i0, u16 *idx)
{
	const CrsObjet *o0 = &crs_obj_tampon[i0];
	idx[0] = i0;
	for (u16 c = 1; c < im->nComp; c++)
	{
		const PlanComp *k = &im->comp[c];
		u16 i;
		for (i = nV; i < n; i++)
		{
			const CrsObjet *o = &crs_obj_tampon[i];
			if ((o->numero & 0x1FFF) != k->numero || (o->attr & 0xC000) != k->miroir) continue;
			if (o->x != o0->x + k->dx || o->y != o0->y + k->dy) continue;
			bool deja = FALSE;
			for (u16 j = 0; j < c; j++) if (idx[j] == i) deja = TRUE;
			if (!deja) break;
		}
		if (i >= n) return FALSE;
		idx[c] = i;
	}
	return TRUE;
}

/* contrôle (lu sous MAME, CRS_RA_SONDE) : état << 12 | montré << 8 | image écrite dans le plan (0xFF : aucune) ;
   nombre d'appels */
u16 crs_plan_sonde[2] __attribute__((used));
/* priorité XSP (bits 0-5) de l'image montrée sur le plan, 0 si aucune : les objets de priorité inférieure sont
   derrière le boss dans l'original, ils passent en sprites de priorité basse, derrière le plan (crs_spr.c) */
u16 crs_plan_prio;
static void plan_image(u16 nV);
void crs_plan_image(u16 nV)
{
	crs_plan_prio = 0;
	plan_image(nV);
	crs_plan_sonde[0] = (etat << 12) | (montree << 8) | (img ? (u16)(img - plan_images) : 0xFF);
	crs_plan_sonde[1]++;
}

static void plan_image(u16 nV)
{
	u16 n = crs_nb_objets();
	const PlanImage *im = NULL;
	u16 idx[COMP_MAX];
	for (u16 i = nV; i < n && !im; i++)
	{
		const CrsObjet *o = &crs_obj_tampon[i];
		u16 num = o->numero & 0x1FFF;
		if (!(plan_premiers[num >> 4] & (1 << (num & 15)))) continue;
		for (u16 k = 0; k < sizeof(plan_images) / sizeof(plan_images[0]); k++)
		{
			const PlanImage *p = &plan_images[k];
			if ((o->numero & 0x1FFF) == p->comp[0].numero && (o->attr & 0xC000) == p->comp[0].miroir
				&& reconnait(p, nV, n, i, idx)) { im = p; break; }
		}
	}
	if (!im)
	{
		if (annonce)                                /* boss annoncé par sa musique : chargé en l'attendant */
		{
			if (etat == CHARGEMENT) chargement();
			return;
		}
		if (etat == ACTIF) cache();
		if (etat != LIBRE && ++absent > ABSENCE) libere();
		return;
	}
	absent = 0;
	annonce = FALSE;
	if (etat != LIBRE && (im->jeu != jeu || !crs_options.plan_boss)) libere();
	if (!crs_options.plan_boss) return;
	/* sans annonce (BOSS_ONLY, autre forme) : retrait de la couche avant lancé dès l'arrivée, pendant le chargement */
	if (etat == LIBRE && !charge(im->jeu)) return;
	if (etat == CHARGEMENT)
	{
		if (!chargement()) return;
		etat = FONDU;
	}
	if (etat == FONDU)
	{
		if (!decor_fondu_fini()) return;
		decor_plan_a(TRUE);
		VDP_clearTileMapRect(BG_A, 0, 0, 32, RANGEES);
		img = prevu = NULL;
		etat = ACTIF;
	}
	/* écran Mega Drive : x XSP - 16, y XSP - 32 (crs_spr_a.s) */
	const CrsObjet *o = &crs_obj_tampon[idx[0]];
	s16 x0 = o->x - 16 + im->minx8, y0 = o->y - 32 + im->miny8;
	/* Les tuiles du plan sont écrites aussitôt, ses registres de défilement au retour de trame : une nouvelle
	   image (prise du plan, autre forme, retour après absence) écrite tout de suite serait montrée une image au
	   mauvais endroit. Donc : image 1, plan caché (petite image : défilé sur les rangées 36 à 63, toujours vides ;
	   grande : effacé, défilement de la nouvelle) ; image 2, tuiles écrites (petite image : encore cachée) ;
	   l'objet reste en sprites jusque-là. */
	bool neuf = im != img;
	/* autre image de même origine (animation : même défilement) : réécrite aussitôt, sans étape */
	bool direct = neuf && img && montree && img->minx8 == im->minx8 && img->miny8 == im->miny8
		&& (img->rows > LIGNES_DEFILE) == (im->rows > LIGNES_DEFILE);
	if (neuf && !direct && prevu != im)
	{
		prevu = im;
		if (im->rows > LIGNES_DEFILE || (img && img->rows > LIGNES_DEFILE))
		{
			VDP_clearTileMapRect(BG_A, 0, 0, 32, RANGEES);
			img = NULL;
			VDP_setHorizontalScrollVSync(BG_A, x0);
			VDP_setVerticalScrollVSync(BG_A, -y0);
		}
		else VDP_setVerticalScrollVSync(BG_A, LIGNES_DEFILE << 3);
		montree = FALSE;
		return;
	}
	/* (défilement et table des sprites changent au même retour de trame : un plan caché dont les tuiles n'ont
	   pas changé, ou dont les tuiles ont été écrites pendant qu'il était caché, est montré tout de suite) */
	if (neuf && img && img->rows > im->rows) VDP_clearTileMapRect(BG_A, 0, im->rows, 32, img->rows - im->rows);
	prevu = NULL;
	img = im;
	montree = TRUE;
	anneau(x0, y0, neuf);
	VDP_setHorizontalScrollVSync(BG_A, x0);
	/* image entièrement au-dessus ou au-dessous de l'écran : le plan ferait le tour (arrivée du boss du stage 6
	   par le haut, montré en bas) ; montré sur ses rangées vides */
	if (img->rows <= LIGNES_DEFILE && (y0 >= 224 || y0 + (s16)(img->rows << 3) <= 0))
		VDP_setVerticalScrollVSync(BG_A, (img->rows << 3) & 511);
	else VDP_setVerticalScrollVSync(BG_A, -y0);
	crs_plan_prio = o->attr & 0x3F;
	/* objets de l'image retirés des sprites */
	u16 d = nV;
	for (u16 i = nV; i < n; i++)
	{
		bool retire = FALSE;
		for (u16 c = 0; c < im->nComp; c++) if (idx[c] == i) retire = TRUE;
		if (!retire) crs_obj_tampon[d++] = crs_obj_tampon[i];
	}
	crs_obj_ptr = crs_obj_tampon + d;
}
