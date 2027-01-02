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
	Couleurs : pendant le boss, le décor tient sur PAL2 (decor.c, decor_fusion.h) et PAL3 porte la palette d'origine du
	boss. Ses éclairs (blanc : touché, rouge : presque détruit) ne changent que ces 16 couleurs. Les objets de la même
	palette restés en sprites l'utilisent aussi (crs_spr_pal_vraie).
	Bords : le plan a la largeur de l'aire de jeu (256 px). Défilé entre deux tuiles, sa colonne du bord gauche est
	aussi celle du bord droit : ce qui sortait à gauche réapparaissait à droite. Cette colonne a ses propres tuiles,
	composées ici avec les pixels de chaque côté (colonne_bord).
	Les parties du boss du stage 7 (centre, deux ailes) clignotent séparément, comme dans l'original : eclair_ailes et
	tools/plan_boss_md.py (B7_ORDRE).
*/
#include "crs.h"
#include "../decor.h"

/* tuiles chargées ensemble en VRAM ; palette X68000 du boss, ses couleurs et celles de ses éclairs (15, 14, 10) */
typedef struct { u16 nTuiles; const u32 *tuiles; u16 pal; const u16 (*couleurs)[16]; } PlanJeu;
typedef struct { u16 numero, miroir; s16 dx, dy; } PlanComp;
typedef struct { u16 jeu; s16 minx8, miny8; u16 cols, rows; const u16 *carte; u16 nComp; const PlanComp *comp; } PlanImage;
#include "plan_boss.h"

#include "cd_partage.h"
extern CdPrep *crs_prep;
u16 crs_spr_emprunte(u16 n);
void crs_spr_rend(void);

#define EMPLACEMENTS    124             /* au plus, emplacements de 4 tuiles empruntés au cache : 496 tuiles */
#define TUILES_IMAGE    48              /* tuiles envoyées par image pendant le chargement (1,5 Ko de DMA) */
#define ABSENCE         30
#define RANGEES         64              /* hauteur du plan */
#define LIGNES_DEFILE   36              /* au plus : image fixe dans le plan, cachée en défilant sur 28 rangées vides */
#define COMP_MAX        4
/* fonctions compilées pour la taille : la ROM de 4 Mo est presque pleine (contrôle dans build.bat) */
#define COMPACT         __attribute__((noinline, optimize("Os")))

enum { LIBRE, CHARGEMENT, FONDU, ACTIF };    /* FONDU : couche avant du décor qui se retire (decor.c), boss en sprites */
static u16 etat, absent, tuile0, envoyees, jeu;
static const PlanImage *img;            /* image écrite dans le plan (NULL : aucune) */
static bool montree;
static bool annonce;                    /* jeu chargé à l'avance (musique du boss), boss pas encore repéré */
static s16 montre[32];                  /* colonne d'image montrée par chaque colonne du plan */
static s16 ligneDe[RANGEES];            /* rangée d'image montrée par chaque rangée du plan */

/* Copie du plan A en RAM. Les tuiles changées y sont écrites, puis envoyées par la file DMA au retour de trame, avec
   le défilement et la table des sprites de la même image (envoi_plan). Écrites directement dans le plan pendant
   l'affichage, elles étaient montrées avant le reste : boss décalé ou coupé pendant une image. */
#define COLS_DMA        4               /* colonnes envoyées une par une ; au-delà, toutes les rangées */
static u16 *miroir;                     /* RANGEES x 32, dans le tas */
static u16 colDma[COLS_DMA][RANGEES], colDe[COLS_DMA], nCols, hCols;
static u16 sale0 = RANGEES, sale1;      /* rangées à envoyer [sale0, sale1[ */
static u16 hPlan;                       /* rangées du plan qui peuvent ne pas être vides */
static bool differe;                    /* dans crs_plan_image : le plan est envoyé avec l'image */
u16 crs_plan_octets;                    /* envoyés pour le plan à cette image (budget DMA, crs_spr.c) */

/* Colonne partagée par les deux bords : une tuile par rangée d'image (rangée & 31 ; 29 visibles au plus), en VRAM
   dans la place libre après la table des sprites ($F700-$FFFF, plans de 32 x 64). Composées dans le tampon du
   profileur (crs_echant.s, 1 Ko : la RAM est pleine) ; pendant une mesure, la colonne n'est pas corrigée. */
#define TUILE_BORD      (0xF800 / 32)
#define BORD            1000            /* montre[] : colonne d'image + BORD = colonne partagée */
extern u32 crs_echant_tampon[32 * 8];
extern u16 crs_echant_demande;
static s8 bordDe[32];                   /* rangée d'image composée dans chaque tuile, -1 : aucune */
static s16 bordCol;                     /* colonne d'image du bord gauche */
static u16 bordR;                       /* pixels de la tuile visibles à droite (1 à 7), le reste à gauche */
u16 crs_plan_octets_bord;               /* part de crs_plan_octets */

static void salit(u16 r0, u16 r1)
{
	if (r0 < sale0) sale0 = r0;
	if (r1 > sale1) sale1 = r1;
}
/* plan A vidé, à la prochaine image (ou tout de suite hors de crs_plan_image) */
void crs_plan_efface(bool toutDeSuite)
{
	memset(miroir, 0, RANGEES * 32 * 2);
	hPlan = 0;
	nCols = 0;
	if (differe && !toutDeSuite) { salit(0, RANGEES); return; }
	sale0 = RANGEES; sale1 = 0;
	VDP_clearTileMapRect(BG_A, 0, 0, 32, RANGEES);
}
/* prêtée au décor (bascule vers l'image réunie et retour) quand le boss n'est pas sur le plan */
u16 *crs_plan_tampon(bool vide)
{
	if (vide) memset(miroir, 0, RANGEES * 32 * 2);
	return miroir;
}
static void envoi_plan(void)
{
	crs_plan_octets = crs_plan_octets_bord;
	if (sale0 < sale1)
	{
		DMA_queueDma(DMA_VRAM, miroir + (sale0 << 5), VDP_BG_A + (sale0 << 6), (sale1 - sale0) << 5, 2);
		crs_plan_octets += (sale1 - sale0) << 6;
	}
	for (u16 k = 0; k < nCols; k++)
	{
		DMA_queueDma(DMA_VRAM, colDma[k], VDP_BG_A + (colDe[k] << 1), hCols, 64);
		crs_plan_octets += hCols << 1;
	}
	nCols = 0;
	sale0 = RANGEES; sale1 = 0;
}

static void libere(void)
{
	if (etat == ACTIF) decor_plan_a(FALSE);         /* plan vidé ; la couche avant ne revient qu'au stage suivant */
	if (etat != LIBRE) crs_spr_rend();
	etat = LIBRE;
}

void crs_plan_raz(void)
{
	if (!miroir) miroir = MEM_alloc(RANGEES * 32 * 2);
	libere();
	annonce = FALSE;
	crs_spr_pal_vraie(16, NULL);
}

/* emprunte la place des tuiles du jeu j et commence son chargement ; FALSE si le cache ne peut pas la prêter */
static COMPACT bool charge(u16 j)
{
	/* seulement ce que le jeu demande (le plus gros : stage 7, 123 emplacements) : le cache garde au moins
	   CACHE_MIN emplacements (crs_spr.c) et n'en a que 182 depuis les tuiles du HUD ajoutées ; 120 fixes ne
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
void COMPACT crs_plan_musique(u16 n)
{
	if (!crs_options.plan_boss || etat != LIBRE) return;
	crs_attend_envoi();                             /* cache des motifs et plan A modifiés pendant la logique */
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
	return img->carte[ir * img->cols + ic] + tuile0 - 1 + 0x8000;    /* priorité haute : devant les objets que le boss couvre */
}

/* case de carte (ir, ic), 0 si elle est hors de l'image ou vide (dernière tuile du jeu) */
static COMPACT u16 case_pleine(s16 ir, s16 ic)
{
	if (ir < 0 || ir >= (s16)img->rows || ic < 0 || ic >= (s16)img->cols) return 0;
	u16 v = img->carte[ir * img->cols + ic];
	return (v & 0x7FF) == plan_jeux[jeu].nTuiles ? 0 : v;
}
/* case du plan pour la rangée ir et la colonne montrée m (montre[]) */
static COMPACT u16 valeur_montre(s16 ir, s16 m)
{
	if (m < BORD / 2) return valeur(ir, m);
	u16 v = case_pleine(ir, m - BORD);
	if (!v) v = case_pleine(ir, m - BORD + 32);
	return v ? (v & 0x7800) + 0x8000 + TUILE_BORD + (ir & 31) : 0;
}
/* pixels « masque » de la case v (miroirs de v appliqués) ajoutés à la tuile d */
static COMPACT void ajoute(u32 *d, u16 v, u32 masque)
{
	const u32 *s = plan_jeux[jeu].tuiles + (((v & 0x7FF) - 1) << 3);
	s16 pas = 1;
	if (v & 0x1000) { s += 7; pas = -1; }
	if (v & 0x0800)
		for (u16 k = 8; k; k--, s += pas)
		{
			u32 x = *s;
			if (x)
			{
				x = ((x & 0x0F0F0F0F) << 4) | ((x >> 4) & 0x0F0F0F0F);
				x = ((x & 0x00FF00FF) << 8) | ((x >> 8) & 0x00FF00FF);
				x = (x << 16) | (x >> 16);
				*d |= x & masque;
			}
			d++;
		}
	else
		for (u16 k = 8; k; k--, s += pas) *d++ |= *s & masque;
}
/* tuiles de la colonne partagée pour les rangées visibles : seulement celles qui ont changé */
static void __attribute__((noinline)) colonne_bord(s16 y0, s16 debut, u16 r, bool neuf)
{
	if (neuf || debut != bordCol || r != bordR)
	{
		memset(bordDe, -1, sizeof(bordDe));
		bordCol = debut;
		bordR = r;
	}
	/* masques des pixels montrés à gauche : tuile à l'endroit, tuile en miroir */
	u32 endroit = 0xFFFFFFFF >> (r << 2), envers = 0xFFFFFFFF << (r << 2);
	const PlanJeu *j = &plan_jeux[jeu];
	u16 vide = j->nTuiles, cols = img->cols;
	bool aG = debut >= 0, aD = debut + 32 < (s16)cols;
	u16 t0 = 32, t1 = 0;
	s16 ir = (s16)(-y0) >> 3, fin = ir + 29;
	if (ir < 0) ir = 0;
	if (fin > (s16)img->rows) fin = img->rows;
	const u16 *s = img->carte + (s16)(ir * cols) + debut;
	for (; ir < fin; ir++, s += cols)
	{
		u16 t = ir & 31;
		if (bordDe[t] == ir) continue;
		bordDe[t] = ir;
		u16 v = aG ? s[0] : vide, d = aD ? s[32] : vide;
		bool deux = FALSE, droite = FALSE;
		if ((v & 0x7FF) == vide) { v = d; droite = TRUE; if ((v & 0x7FF) == vide) continue; }     /* case 0 dans le plan */
		else deux = (d & 0x7FF) != vide;
		/* tuile gardée dans son sens d'origine : la case du plan porte les miroirs de v (valeur_montre) */
		u32 m = (v & 0x0800) ? envers : endroit;
		if (droite) m = ~m;
		u32 *c = crs_echant_tampon + (t << 3);
		const u32 *q = j->tuiles + (((v & 0x7FF) - 1) << 3);
		c[0] = q[0] & m; c[1] = q[1] & m; c[2] = q[2] & m; c[3] = q[3] & m;
		c[4] = q[4] & m; c[5] = q[5] & m; c[6] = q[6] & m; c[7] = q[7] & m;
		if (deux) ajoute(c, d ^ (v & 0x1800), ~m);
		if (t < t0) t0 = t;
		if (t >= t1) t1 = t + 1;
	}
	if (t0 >= t1) return;
	DMA_queueDma(DMA_VRAM, crs_echant_tampon + (t0 << 3), (TUILE_BORD + t0) << 5, (t1 - t0) << 4, 2);
	crs_plan_octets_bord = (t1 - t0) << 5;
}

/* n cases de carte copiées, décalées de « plus » (deux par deux : pas de retenue entre les deux moitiés du mot long,
   carte < $8000 et plus = $8000 + première tuile - 1) */
typedef u32 __attribute__((may_alias, aligned(2))) u32a;
static inline void copie(u16 *d, const u16 *s, u16 n, u16 plus)
{
	u32 p2 = ((u32)plus << 16) | plus;
	for (u16 k = n >> 1; k; k--) { *(u32a *)d = *(const u32a *)s + p2; d += 2; s += 2; }
	if (n & 1) *d = *s + plus;
}
/* toutes les cases montrées, rangée par rangée (nouvelle image : souvent, quand le boss est animé) */
static void __attribute__((noinline)) remplit(s16 debut, u16 h)
{
	s16 a = debut < 0 ? 0 : debut, b = debut + 32 < (s16)img->cols ? debut + 32 : (s16)img->cols;
	u16 plus = tuile0 - 1 + 0x8000;
	memset(miroir, 0, h << 6);
	for (s16 k = 0; k < 32; k++) montre[(debut + k) & 31] = debut + k;
	if (a >= b) return;
	/* anneau de 32 colonnes : [a, c[ puis [c, b[ */
	s16 c = (a & ~31) + 32;
	if (c > b) c = b;
	u16 *d = miroir;
	for (u16 q = 0; q < h; q++, d += 32)
	{
		s16 ir = ligneDe[q];
		if (ir < 0 || ir >= (s16)img->rows) continue;
		const u16 *s = img->carte + ir * img->cols;
		copie(d + (a & 31), s + a, c - a, plus);
		if (c < b) copie(d, s + c, b - c, plus);
	}
}

/* tuiles du plan : celles de l'image visibles quand son coin est en (x0, y0) à l'écran ; neuf : tout réécrire */
static void __attribute__((noinline, optimize("O2"))) anneau(s16 x0, s16 y0, bool neuf)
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
			change[q >> 5] |= 1UL << (q & 31);
		}
	}
	else if (neuf)
		for (u16 q = 0; q < RANGEES; q++) ligneDe[q] = q;
	if (neuf)
	{
		/* rangées de l'image précédente au-delà de celle-ci : vidées */
		if (hPlan > h) memset(miroir + (h << 5), 0, (hPlan - h) << 6);
		salit(0, hPlan > h ? hPlan : h);
		hPlan = h;
	}
	hCols = h;
	s16 debut = (s16)(-x0) >> 3;
	u16 r = -x0 & 7;
	bool bord = r && !crs_echant_demande && debut > -33 && debut < (s16)img->cols && (debut >= 0 || debut + 32 < (s16)img->cols);
	if (bord) colonne_bord(y0, debut, r, neuf);
	if (neuf)
	{
		remplit(debut, h);
		change[0] = change[1] = 0;              /* seule la colonne partagée reste à écrire */
	}
	for (s16 k = 0; k < 32; k++)
	{
		s16 ic = debut + k;
		u16 p = ic & 31;
		if (!k && bord) ic += BORD;
		if (montre[p] == ic) continue;
		montre[p] = ic;
		u16 *m = miroir + p, *c = nCols < COLS_DMA ? colDma[nCols] : NULL;
		for (u16 q = 0; q < h; q++, m += 32)
		{
			*m = valeur_montre(ligneDe[q], ic);
			if (c) *c++ = *m;
		}
		if (nCols < COLS_DMA) colDe[nCols++] = p;
		else salit(0, h);
	}
	for (u16 q = 0; q < RANGEES; q++)
	{
		if (!(change[q >> 5] & (1UL << (q & 31)))) continue;
		u16 *m = miroir + (q << 5);
		for (u16 p = 0; p < 32; p++) *m++ = valeur_montre(ligneDe[q], montre[p]);
		salit(q, q + 1);
	}
	/* rangées et colonnes changées ensemble : un seul envoi */
	if (sale0 < sale1 && nCols) { salit(0, h); nCols = 0; }
}

/* boss du stage 7 : ailes touchées (PAL0) ou presque détruites (PAL1), chacune à part. L'image a 64 rangées comme le plan :
   la rangée d'image r est toujours à la rangée r du plan. Après anneau(), qui écrit les cases en PAL3. */
static u8 ligneAile[2] = { 3, 3 };
static void __attribute__((noinline)) eclair_ailes(const u8 *veut)
{
	bool ecrit = nCols || sale0 < sale1, change = FALSE;
	for (u16 a = 0; a < 2; a++)
	{
		if (veut[a] == ligneAile[a] && (veut[a] == 3 || !ecrit)) continue;
		ligneAile[a] = veut[a];
		change = TRUE;
		u16 l = (u16)veut[a] << 13;
		for (u16 k = 0; k < PLAN_AILES_N; k++)
		{
			s16 r = PLAN_AILES_R0 + k;
			if (ligneDe[r] != r) continue;
			u16 *m = miroir + (r << 5);
			s16 ic = a ? 32 - plan_ailes[k][1] : plan_ailes[k][0];
			for (u16 n = plan_ailes[k][1] - plan_ailes[k][0]; n; n--, ic++)
				if (montre[ic] == ic) m[ic] = (m[ic] & 0x9FFF) | l;     /* sinon : hors de l'écran, ou colonne partagée */
		}
	}
	if (!change) return;
	for (u16 c = 0; c < nCols; c++)
		for (u16 r = PLAN_AILES_R0; r < PLAN_AILES_R0 + PLAN_AILES_N; r++) colDma[c][r] = miroir[(r << 5) + colDe[c]];
	salit(PLAN_AILES_R0, PLAN_AILES_R0 + PLAN_AILES_N);
}

/* plan caché : défilé sur ses rangées vides, ou effacé (l'image sera réécrite) */
static void cache(void)
{
	if (!img || !montree) return;
	montree = FALSE;
	if (img->rows <= LIGNES_DEFILE) VDP_setVerticalScrollVSync(BG_A, (img->rows << 3) & 511);
	else
	{
		crs_plan_efface(FALSE);
		img = NULL;
	}
}

/* composants d'une image trouvés dans les demandes [nV, n), le premier étant l'objet i0 : leurs indices dans idx */
static bool reconnait(const PlanImage *im, u16 nV, u16 n, u16 i0, u16 *idx)
{
	const CrsObjet *o0 = &crs_l_obj[i0];
	idx[0] = i0;
	for (u16 c = 1; c < im->nComp; c++)
	{
		const PlanComp *k = &im->comp[c];
		u16 i;
		for (i = nV; i < n; i++)
		{
			const CrsObjet *o = &crs_l_obj[i];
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
/* PAL3 : couleurs du boss, normales ou d'éclair, dès que le décor l'a libérée */
static u8 teinte, teinteVue = 0xFF, jeuVu;
static void couleurs(void)
{
	if (!decor_ligne_libre()) { teinteVue = 0xFF; return; }
	if (etat == LIBRE && teinteVue == 0xFF) return;         /* pas encore de boss */
	if (teinteVue == teinte && jeuVu == jeu) return;
	crs_attend_envoi();
	teinteVue = teinte;
	jeuVu = jeu;
	crs_spr_pal_vraie(plan_jeux[jeu].pal, jeu == PLAN_B7 ? plan_b7_conv : NULL);
	PAL_setColors(48, plan_jeux[jeu].couleurs[teinte], 16, DMA_QUEUE);
}
void crs_plan_image(u16 nV)
{
	teinte = 0;
	crs_plan_prio = 0;
	crs_plan_octets_bord = 0;
	differe = TRUE;
	plan_image(nV);
	differe = FALSE;
	couleurs();
	envoi_plan();
	crs_plan_sonde[0] = (etat << 12) | (montree << 8) | (img ? (u16)(img - plan_images) : 0xFF);
	crs_plan_sonde[1]++;
}

static void plan_image(u16 nV)
{
	if (etat != LIBRE || annonce) crs_attend_envoi();     /* crs_spr_affiche commence avant l'envoi de l'image d'avant */
	u16 n = crs_nb_objets();
	const PlanImage *im = NULL;
	u16 idx[COMP_MAX];
	for (u16 i = nV; i < n && !im; i++)
	{
		const CrsObjet *o = &crs_l_obj[i];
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
	crs_attend_envoi();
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
		crs_plan_efface(FALSE);
		img = NULL;
		etat = ACTIF;
	}
	/* écran Mega Drive : x XSP - 16, y XSP - 32 (crs_spr_a.s) */
	const CrsObjet *o = &crs_l_obj[idx[0]];
	s16 x0 = o->x - 16 + im->minx8, y0 = o->y - 32 + im->miny8;
	/* tuiles, défilement et table des sprites changent au même retour de trame (envoi_plan) : une nouvelle image est
	   montrée tout de suite */
	bool neuf = im != img;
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
	/* éclair : palette 15, 14 ou 10 demandée pour une partie du boss au moins (15, touché, l'emporte) */
	u8 aile[2] = { 3, 3 };
	for (u16 c = 0; c < im->nComp; c++)
	{
		u16 pal = (crs_l_obj[idx[c]].attr >> 8) & 15, t = pal == 15 ? 1 : pal == 14 ? 2 : pal == 10 ? 3 : 0;
		if (jeu == PLAN_B7 && t && t < 3 && (im->comp[c].numero == 2941 || im->comp[c].numero == 2951))
		{
			aile[im->comp[c].miroir != 0] = t - 1;
			continue;
		}
		if (t && (!teinte || t < teinte)) teinte = t;
	}
	if (jeu == PLAN_B7) eclair_ailes(aile);
	/* objets de l'image retirés des sprites */
	u16 d = nV;
	for (u16 i = nV; i < n; i++)
	{
		bool retire = FALSE;
		for (u16 c = 0; c < im->nComp; c++) if (idx[c] == i) retire = TRUE;
		if (retire) continue;
		if (crs_prep) crs_prep->objp[d] = crs_prep->objp[i];
		crs_l_obj[d++] = crs_l_obj[i];
	}
	crs_obj_ptr = crs_l_obj + d;
}
