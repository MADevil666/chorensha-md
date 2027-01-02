/*
	Moteur de défilement du décor, porté de SZ2.X (F_0056ae, F_005574).

	Il travaille directement sur les variables du jeu d'origine (dans crs_ram) : vitesses cibles,
	positions, curseurs et boucles de carte sont écrits par le code d'origine relogé (script du niveau
	F_006de4, F_005906, F_005938...). Seul le dessin change : sur X68000, chaque couche est un anneau de
	512 lignes dans la VRAM graphique (16 tranches de 32 lignes) ; sur Mega Drive, le plan fait aussi
	512 lignes (64 tuiles) et un bloc de 32x32 = 4x4 tuiles écrites au même endroit de l'anneau.

	Banques : le X68000 a deux zones de 256 px de large côte à côte dans son plan graphique. La banque 0 (x 0..255,
	blocs map.chp) sert aux stages ; la banque 1 (x 256..511, blocs end.chp : « the real world ») est remplie au
	démarrage de la partie, puis montrée à la fin du jeu (L_00d7c0 : decor_banque(1), décalage horizontal de 256).
	Ici, un seul plan par couche : au passage à la banque 1, les tuiles des blocs de la fin remplacent celles des
	stages (même place en VRAM) et l'anneau est redessiné ; le début de partie suivant (decor_remplit en banque 0)
	remet celles des stages.
*/
#include "decor.h"
#include "resources.h"
#include "crs/crs.h"
#include "decor_pal.h"
#include "decor_inv.h"
#include "decor_fusion.h"
#include "decor_fin_pal.h"

#define MAP_ROWS        1024         /* hauteur des cartes en blocs de 32 px */
#define X68_VOFS        16           /* lignes X68000 masquées en haut (256 -> 224 lignes) */

#include "decor_moteur.h"

static const u8 *cartes[2];
static VDPPlane plans[2];
static u8 cache[2][256];             /* D_090262 : bloc déjà dessiné à chaque place de l'anneau */
static u16 base;                     /* index VRAM de la première tuile des blocs */
#define PAL_DECOR       0x4000       /* lignes PAL2-PAL3 (les tuiles des blocs sont en PAL0-PAL1) */
static u16 bloc[16];
static u16 jeu;                      /* blocs en VRAM : 0 = stages (map.chp), 1 = fin du jeu (end.chp) */
static const Image *const images[2] = { &img_bg_chips, &img_bg_fin };

static bool planA;                   /* plan A pris par crs_plan.c : la couche 0 n'y est plus dessinée */

/* Boss sur le plan A (crs_plan.c), stages 2, 5, 6 et 7 : pendant ces boss, les deux couches bouclent sur 512 lignes,
   la hauteur du plan. Une image fixe où elles sont déjà réunies (decor_fusion.h : la couche avant, le fond dans ses
   trous) prend leur place sur le plan B, sur une seule ligne de palette et sans shadow/highlight (le boss doit
   garder ses couleurs, voir sh_maj). Plans, défilement, palette et mode changent au même retour de trame : pas de
   passage au noir. Les tuiles sont chargées avant, dans la place libre derrière celles des blocs.
   Pendant ce temps le moteur continue, sans dessiner : le cache garde les blocs que chaque place de l'anneau devrait
   montrer. Retour des deux couches de la même façon, au décompte de fin de stage (texte « bonus » du jeu, decor_bonus)
   ou, à défaut, au début du stage suivant.
   Boss arrivé avant que la couche avant ait atteint sa boucle (BOSS_ONLY seulement) : court fondu, l'image changerait. */
#define LUM_MAX         16
#define LUM_PAS         2
enum { F_RIEN, F_CHARGE, F_SORT, F_SUITE, F_ENTRE, F_RETOUR, F_RSUITE };
static u8 phase;
static u16 lum = LUM_MAX;            /* luminosité du décor (palette), 0..16 */
static bool attendu;                 /* le boss est là, ses tuiles aussi */
static bool sortie;                  /* fond retiré (ou en cours) : jusqu'au bonus ou au stage suivant */
static const DecorFusion *cibleF;    /* image du stage en cours, NULL : aucune */
static const DecorFusion *fusion;    /* à l'écran : les deux couches ne sont plus dessinées */
static bool rendue;                  /* PAL3 n'est plus au boss, retour à l'image suivante */
static s16 fusionY;                  /* défilement de l'image = ECRAN(0) + fusionY */
static u16 fusionLum;                /* somme des couleurs du décor à la bascule : le jeu peut encore l'éteindre (fin) */
static u16 stageVu;
/* Stage 3 : ancienne méthode, le fond reste. Le reste de l'anneau de la couche avant est effacé et les blocs qui
   arrivent sont dessinés vides : elle sort par le bas à sa vitesse de défilement normale (couche arrêtée : poussée
   d'un pixel par image, decal en 1/16 px). Retour au bonus (ou au stage suivant), par le haut, de même. */
#define RETIREE         232          /* lignes à défiler : l'écran (224) et la rangée de tuiles du haut */
#define ARRET           30           /* images sans défilement avant la poussée d'appoint */
static bool glisse;                  /* retrait en cours par glissement (stage 3) */
static bool vide;                    /* blocs de la couche 0 dessinés vides */
static bool fini;                    /* couche 0 entièrement sortie de l'écran */
static bool suite;                   /* fond réécrit à moitié */
static bool rappel;                  /* retour demandé (bonus), fait dès que le plan A est rendu */
/* Une fois la couche avant sortie, le fond passe sur la seule ligne PAL2 (PAL3 est au boss, crs_plan.c) : mêmes tuiles
   aux couleurs de decor_fusion.h, plan B réécrit en une image. */
static const DecorFusion *une;       /* en service */
static u16 chargees;                 /* tuiles déjà envoyées (celles de cibleF) */
u16 decor_octets;                    /* envoyés par DMA à cette image (budget de crs_spr.c) */
/* à l'image de la bascule, le décor prend déjà une bonne part des envois : les sprites aux couleurs du boss, à recharger,
   attendent la suivante ; de même au retour (rendue) */
bool decor_ligne_libre(void) { return une != NULL || (fusion != NULL && phase != F_SUITE && !rendue); }
static s16 decal, ecran0, ecranAvant;
static u16 arret;
static void redessine(void);
static void sh_maj(void);
static void palette(void);

/* case du plan pour une tuile des blocs */
static inline u16 mot(u16 w)
{
	if (!une) return w + base + PAL_DECOR;
	return ((w & 0x1800) ^ une->place[(w & 0x7FF) + ((w & 0x2000) ? DECOR_FUSION_TUILE : 0)])
		+ DECOR_FUSION_BASE + DECOR_FUSION_TUILE + PAL_DECOR;
}
static void dessine_id(u16 i, u16 col, u16 tranche, u16 id)
{
	const u16 *tm = images[jeu]->tilemap->tilemap + ((id >> 3) << 7) + ((id & 7) << 2);
	u16 *p = bloc;
	for (u16 r = 0; r < 4; r++, tm += 28)
		for (u16 k = 0; k < 4; k++) { u16 w = *tm++; *p++ = (i == 0 && vide) ? 0 : mot(w); }
	SYS_disableInts();                           /* l'interruption du retour de trame écrit dans le VDP (main.c) */
	VDP_setTileMapDataRect(plans[i], bloc, col << 2, tranche << 2, 4, 4, 4, CPU);
	SYS_enableInts();
}
static void dessine_bloc(u16 i, u16 col, u16 tranche, s16 rang)
{
	if (i == 0 && planA && !fusion) return;      /* son cache reste tel quel : tout est redessiné au retour */
	u16 id = cartes[i][((rang & (MAP_ROWS - 1)) << 3) + col];
	u8 *c = &cache[i][(((tranche + 2) & 15) << 4) + col];
	if (*c == id) return;
	*c = id;
	if (!fusion) dessine_id(i, col, tranche, id);
}

/* quelques tuiles de plus de cibleF envoyées par DMA ; TRUE à l'appel qui suit l'envoi des dernières. La logique ne
   doit pas avoir d'image en attente (crs_attend_envoi). */
#define CHARGE_TUILES   40
static bool charge_tuiles(void)
{
	u16 k = cibleF->n - chargees;
	if (!k) return TRUE;
	if (k > CHARGE_TUILES) k = CHARGE_TUILES;
	VDP_loadTileData(cibleF->tuiles + chargees * 8, DECOR_FUSION_BASE + DECOR_FUSION_TUILE + chargees, k, DMA_QUEUE);
	decor_octets += k << 5;
	chargees += k;
	return FALSE;
}
/* anneau rempli depuis le curseur : début de partie, fin du jeu */
static void remplit_couche(u16 i)
{
	memset(cache[i], 0xFF, sizeof(cache[i]));
	for (u16 k = 0; k < 16; k++)
		for (u16 col = 0; col < 8; col++)
			dessine_bloc(i, col, (k - 2) & 15, (CURSEUR(i) >> 5) + k);
}
/* rangées [r, r + n[ d'un plan (modulo 64) envoyées depuis src, qui commence à la rangée r0 */
static void envoi_rangees(u16 plan, const u16 *src, u16 r0, u16 r, u16 n)
{
	while (n)
	{
		u16 k = r & 63, m = 64 - k;
		if (m > n) m = n;
		DMA_queueDma(DMA_VRAM, (void *)(src + (((k - r0) & 63) << 5)), plan + (k << 6), m << 5, 2);
		decor_octets += m << 6;
		r += m;
		n -= m;
	}
}
#define RANGEES_VUES    30           /* rangées de tuiles visibles, défilement au pixel compris */
static u16 hautPlan[2];              /* première rangée envoyée pour chaque plan à la bascule (la suite part de là) */
static u16 haut_ecran(s16 defil) { return (defil & 511) >> 3; }

/* la couche avant visible est entièrement dans la boucle de l'image */
static bool dans_boucle(const DecorFusion *f)
{
	s16 haut = (((CURSEUR(0) >> 5) + 2 - f->rang) << 5) + (ECRAN(0) & 31) + X68_VOFS;
	return haut >= 0 && haut + 224 <= 512;
}
static u16 somme_palette(void)
{
	const u16 *x68 = (const u16 *)(crs_ram + CRS_OFF_X68(0x4a11c));
	u16 s = 0;
	for (u16 k = 0; k < 256; k++) s += ((x68[k] >> 11) & 31) + ((x68[k] >> 6) & 31) + ((x68[k] >> 1) & 31);
	return s;
}

/* les deux couches remplacées par l'image réunie : ce qui est visible à cette image, le reste à la suivante */
static void fusionne(const DecorFusion *f)
{
	fusion = f;
	fusionY = (((CURSEUR(0) >> 5) + 2 - f->rang) << 5) + (ECRAN(0) & 31) - ECRAN(0) + X68_VOFS;
	fusionLum = somme_palette();
	hautPlan[1] = haut_ecran(ECRAN(0) + fusionY);
	envoi_rangees(VDP_BG_B, f->plan, 0, hautPlan[1], RANGEES_VUES);
	/* plan A, qui garde son défilement : vidé là où il est visible (le reste l'est par crs_plan.c) */
	u16 r = haut_ecran(ECRAN(0) + X68_VOFS);
	envoi_rangees(VDP_BG_A, crs_plan_tampon(TRUE), r, r, RANGEES_VUES);
	sh_maj();
	palette();
}
/* couche i réécrite d'après le cache (l'anneau peut contenir plusieurs morceaux de la carte, la boucle, que le curseur
   seul ne dit pas) : ses 32 rangées visibles, puis les 32 autres à l'image suivante (suite) */
static void reecrit(u16 i, bool suite)
{
	u16 *t = crs_plan_tampon(FALSE) + (i << 10);
	if (!suite) hautPlan[i] = haut_ecran(ECRAN(i) + X68_VOFS);
	u16 r0 = (hautPlan[i] + (suite ? 32 : 0)) & 63;
	const u16 *tm = images[jeu]->tilemap->tilemap;
	for (u16 k = 0; k < 32; k++)
	{
		u16 r = (r0 + k) & 63, *p = t + (k << 5);
		const u8 *c = &cache[i][(((r >> 2) + 2) & 15) << 4];
		for (u16 col = 0; col < 8; col++)
		{
			u16 id = *c++;
			const u16 *src = tm + (((id >> 3) << 2) + (r & 3)) * 32 + ((id & 7) << 2);
			for (u16 q = 0; q < 4; q++) *p++ = id == 0xFF ? 0 : mot(*src++);
		}
	}
	envoi_rangees(i ? VDP_BG_B : VDP_BG_A, t, r0, r0, 32);
}

/* efface n rangées de tuiles de la couche 0 à partir de la rangée debut sous le haut de l'écran (anneau de 64
   rangées) ; les blocs touchés seront redessinés */
static void efface_rangees(u16 debut, u16 n)
{
	u16 w = ((ECRAN(0) + X68_VOFS) & 511) >> 3;
	for (u16 k = 0; k < n; k++)
	{
		u16 r = (w + debut + k) & 63;
		VDP_clearTileMapRect(BG_A, 0, r, 32, 1);
		memset(&cache[0][(((r >> 2) + 2) & 15) << 4], 0xFF, 8);
	}
}

/* retour de la couche 0 par glissement : les blocs suivants sont dessinés normalement ; ceux déjà dessinés vides
   au-dessus de l'écran laissent une courte bande vide avant le décor, qui entre par le haut */
static void pas_retrait(void)
{
	if (planA) return;
	if (suite) { crs_attend_envoi(); suite = FALSE; reecrit(1, TRUE); }
	if (rappel || (u16)CRS_W(CRS_OFF_niveau) != stageVu)
	{
		crs_attend_envoi();
		if (une)
		{
			une = NULL;
			crs_spr_pal_vraie(16, NULL);
			reecrit(1, FALSE);
			suite = TRUE;
			palette();
			return;
		}
		sortie = glisse = vide = fini = rappel = FALSE;
		decal = 0;                               /* écran vide : saut invisible */
		memset(cache[0], 0xFF, sizeof(cache[0]));
		sh_maj();
		return;
	}
	if (fini)
	{
		if (une) return;
		crs_attend_envoi();
		if (!charge_tuiles()) return;
		une = cibleF;
		fusionLum = somme_palette();
		reecrit(1, FALSE);
		suite = TRUE;
		sh_maj();
		palette();
		return;
	}
	if ((s16)(((ecran0 - ECRAN(0)) & 511) - (decal >> 4)) >= RETIREE) { fini = TRUE; return; }
	if (ECRAN(0) != ecranAvant) arret = 0;
	else if (++arret > ARRET) decal -= 16;
	ecranAvant = ECRAN(0);
}

static void pas_fondu(void)
{
	if (glisse) { pas_retrait(); return; }
	if (sortie && phase != F_RETOUR && (u16)CRS_W(CRS_OFF_niveau) != stageVu) phase = F_RETOUR;
	if (phase == F_RIEN) return;
	crs_attend_envoi();                          /* palette, plans, tuiles */
	switch (phase)
	{
	case F_CHARGE:
		if (!charge_tuiles()) break;
		if (dans_boucle(cibleF)) { fusionne(cibleF); phase = F_SUITE; }
		else if (attendu) phase = F_SORT;
		break;
	case F_SORT:
		if (lum) { lum -= LUM_PAS; palette(); }
		else { fusionne(cibleF); phase = F_SUITE; }
		break;
	case F_SUITE:
		envoi_rangees(VDP_BG_B, fusion->plan, 0, hautPlan[1] + RANGEES_VUES, 64 - RANGEES_VUES);
		phase = F_ENTRE;
		break;
	case F_ENTRE:
		if (lum < LUM_MAX) { lum += LUM_PAS; palette(); }
		else phase = F_RIEN;
		break;
	case F_RETOUR:
		if (planA) break;
		if (!fusion)                             /* retour demandé avant la bascule */
		{
			sortie = FALSE;
			phase = F_RIEN;
			if (lum < LUM_MAX) { lum = LUM_MAX; palette(); }
			break;
		}
		if (!rendue) { rendue = TRUE; crs_spr_pal_vraie(16, NULL); break; }
		fusion = NULL;
		rendue = FALSE;
		reecrit(0, FALSE);
		reecrit(1, FALSE);
		lum = LUM_MAX;
		sh_maj();
		palette();
		phase = F_RSUITE;
		break;
	case F_RSUITE:
		reecrit(0, TRUE);
		reecrit(1, TRUE);
		sortie = FALSE;
		phase = F_RIEN;
		break;
	}
}

/* retrait du fond (visible = FALSE) ; son retour se fait seul (bonus, stage suivant) */
void decor_fondu_a(bool visible)
{
	if (visible || sortie) return;
	sortie = TRUE;
	stageVu = CRS_W(CRS_OFF_niveau);
	cibleF = NULL;
	for (u16 k = 0; k < sizeof(decor_fusions) / sizeof(decor_fusions[0]); k++)
		if (decor_fusions[k].stage == (stageVu & 15)) cibleF = &decor_fusions[k];
	if (!cibleF) return;                         /* pas de boss sur le plan à ce stage */
	chargees = 0;
	attendu = FALSE;
	if (cibleF->plan) { phase = F_CHARGE; return; }
	glisse = vide = TRUE;
	fini = rappel = suite = FALSE;
	ecran0 = ecranAvant = ECRAN(0);
	arret = 0;
	efface_rangees(29, 35);                      /* tout sauf les 29 rangées visibles */
	/* Les 29 rangées visibles gardent leur décor : elles sortent par le bas puis, l'anneau tournant, reviennent
	   par le haut. Le bloc vide qui y est dessiné serait sauté s'il porte le même numéro que l'ancien (décor
	   répétitif) : l'ancien morceau réapparaîtrait. Cache entièrement oublié : tout bloc qui arrive est réécrit. */
	memset(cache[0], 0xFF, sizeof(cache[0]));
}
/* plan A libre pour le boss, qui attend */
bool decor_fondu_fini(void)
{
	if (!sortie) decor_fondu_a(FALSE);          /* retour en cours quand ce boss a été repéré */
	attendu = TRUE;
	return sortie && (glisse ? une && fini : fusion && phase != F_SUITE);
}
/* décompte de fin de stage (texte.c) : le fond revient */
void decor_bonus(void)
{
	if (glisse) rappel = TRUE;
	else if (sortie) phase = F_RETOUR;
}
static void raz_fondu(void)
{
	sortie = glisse = vide = fini = rappel = suite = rendue = FALSE;
	decal = 0;
	une = cibleF = fusion = NULL;
	chargees = 0;
	crs_spr_pal_vraie(16, NULL);
	phase = F_RIEN;
	lum = LUM_MAX;
	plans[0] = BG_A;
}
void decor_init(u16 tileBase)
{
	base = tileBase;
	VDP_loadTileSet(img_bg_chips.tileset, base, CPU);
	jeu = 0;
	cartes[0] = map_bg0;
	plans[0] = BG_A;
	cartes[1] = map_bg1;
	plans[1] = BG_B;
}

/* blocs de la banque b en VRAM (écran noir aux deux passages : fondu de la fin, début de partie) */
static void charge_jeu(u16 b)
{
	if (b == jeu) return;
	crs_attend_envoi();
	jeu = b;
	VDP_setEnable(FALSE);                        /* transfert à pleine vitesse (une image noire au pire) */
	VDP_loadTileSet(images[b]->tileset, base, DMA);
	VDP_setEnable(TRUE);
	CRS_W(CRS_OFF_X68(0x4a11a)) = 1;             /* emplacements de couleur de l'autre jeu de blocs */
}

static void redessine(void)
{
	for (u16 i = 0; i < 2; i++) remplit_couche(i);
	decor_affiche();
}

/* F_005574 : remplit l'anneau à partir du curseur. En début de partie, la zone de la banque 1 (hors écran) est
   ignorée : elle est dessinée quand la fin du jeu la montre (decor_image). */
void decor_remplit(void)
{
	if (BANQUE != 0) return;
	charge_jeu(0);
	raz_fondu();
	redessine();
}

#define DECOR_COUCHE
#include "decor_moteur.h"

void decor_image(void)
{
	if ((u16)BANQUE <= 1 && BANQUE != jeu)
	{
		/* fin du jeu : passage à la banque 1, déjà remplie sur X68000 à cet instant (même curseur qu'au début) */
		charge_jeu(BANQUE);
		raz_fondu();
		redessine();
	}
	pas_fondu();
	couche_image(0);
	couche_image(1);
}

/* Couleurs : le jeu d'origine calcule la palette graphique (256 couleurs, D_04a11c : palette du stage, fondus)
   et lève D_04a11a ; sa routine d'image la recopie alors dans le matériel (L_005a96) et baisse le drapeau.
   Ici, les 2 x 15 couleurs du décor sont recalculées : chaque emplacement est la moyenne pondérée des couleurs
   de ses index X68000 (tools/decor_md.py). */
#define PAL_TRAVAIL     CRS_OFF_X68(0x4a11c)
#define PAL_DRAPEAU     CRS_OFF_X68(0x4a11a)

/* composante X68000 5 bits -> Mega Drive 3 bits (niveau le plus proche) ; niveaux normaux 0 52 87 116 144 172
   206 255, niveaux assombris par le shadow 0 29 52 70 87 101 116 130 (le décor du jeu est sombre : 98 % de ses
   pixels sont sous 130, et les niveaux 29 et 70 rendent les teintes du fond que les niveaux normaux mettaient
   au noir) */
static const u8 v5_3[32] = { 0,0,0,0,1,1,1,1,1,2,2,2,2,3,3,3,4,4,4,4,5,5,5,6,6,6,6,6,6,7,7,7 };
static const u8 v5_sh[32] = { 0,0,1,1,1,2,2,2,3,3,4,4,5,5,6,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7 };

/* Shadow/highlight : en jeu seulement (pas dans les menus : il grisait le logo), et pas quand un boss occupe
   le plan A (ses tuiles prioritaires rendraient le fond à pleine intensité autour de lui) ni pour « the real
   world » (décor clair). Tout le décor est en priorité basse, donc assombri ; les sprites passent en priorité
   haute (crs_spr_liens_sh), le HUD (window) l'est déjà. */
volatile u16 decor_sans_sh __attribute__((used));                 /* 1 : jamais de shadow/highlight */
static bool shPermis, sh;
static volatile u8 shVbl;            /* 0x80 | mode à écrire au retour de trame */
static bool imiteVu;
/* Éclair (L_005bf4) : bombe, explosion des boss... Le jeu met D_04a0be à 1 ; sa routine d'image compte ensuite jusqu'à 10 et,
   aux pas 3-4 et 8-9, donne une couleur ($D6BE puis $52BE) au fond de la couche texte, passée entre les sprites et le décor
   (table D_048960, registre $E82500) : elle y devient opaque et couvre tout le décor. MAME ne le montre que dans les trous
   du décor ; le coeur FPGA (vc_compositor.vhd) le fait partout. Ici, toutes les couleurs du décor prennent celle de
   l'éclair, sans shadow. Compté ici, pour finir même en pause ; crs_image remet D_04a0be à 0 à l'image suivante. */
static u16 eclairPas, eclairC;               /* eclairC : couleur à l'écran, 0 sans éclair */
#define ECLAIR_1        0xECC
#define ECLAIR_2        0xE44
static void eclaire(u16 c);
static void sh_maj(void)
{
	bool v = shPermis && crs_options.ombre && !decor_sans_sh && !planA && !fusion && !une && jeu == 0;
	/* sprites en priorité haute (et rognés au bord du HUD) : en shadow, et avec un boss sur le plan A, dont les
	   tuiles sont en priorité haute (crs_plan.c) */
	bool haut = v || (shPermis && planA);
	if (haut != crs_spr_sh) crs_spr_mode_sh(haut);
	bool im = !v && shPermis && crs_options.ombre && !decor_sans_sh && jeu == 0;
	if (im != imiteVu) { imiteVu = im; if (v == sh) palette(); }
	if (v == sh) return;
	sh = v;
	shVbl = 0x80 | (v && !eclairC);
	palette();
}
void decor_sh(bool permis)
{
	shPermis = permis;
	sh_maj();
	if (!permis) { if (eclairC) eclaire(0); eclairPas = 0; shVbl = 0; VDP_setHilightShadow(0); }
}
void decor_vbl(void)
{
	if (shVbl) { VDP_setHilightShadow(shVbl & 1); shVbl = 0; }
}

/* Lumières rouges : la routine d'image du jeu (L_005b94) écrit D_048990 droit dans 4 couleurs du décor, du noir au
   rouge vif et retour en 64 images, sans passer par la palette de travail. Ici, une couleur par ligne leur est réservée
   (tools/decor_md.py) ; comptées en trames, comme l'original, elles ne ralentissent pas avec le jeu. En shadow,
   le rouge plafonne à mi-intensité : il y reste tant que l'original est plus vif. */
static u16 pal_md[32];                       /* lu par la DMA au prochain retour de trame */
static u16 rougeVu;
static u16 rouge(void)
{
	u16 p = vtimer & 63;
	if (p > 31) p = 63 - p;
	return (((sh ? v5_sh : v5_3)[p] * lum + 8) >> 4) << 1;
}
static void palette_rouge(bool envoi)
{
	const DecorFusion *f = fusion ? fusion : une;
	if (f ? !f->rouge : jeu) return;
	rougeVu = rouge();
	if (eclairC) envoi = FALSE;                  /* renvoyées à la fin de l'éclair */
	if (f)
	{
		pal_md[f->rouge] = rougeVu;
		if (envoi) PAL_setColors(32 + f->rouge, pal_md + f->rouge, 1, DMA_QUEUE);
		return;
	}
	pal_md[DECOR_PAL_ROUGE0] = pal_md[16 + DECOR_PAL_ROUGE1] = rougeVu;
	if (envoi) PAL_setColors(32 + DECOR_PAL_ROUGE0, pal_md + DECOR_PAL_ROUGE0, 17 + DECOR_PAL_ROUGE1 - DECOR_PAL_ROUGE0, DMA_QUEUE);
}

static void palette(void)
{
	u16 *const md = pal_md;
	const u16 *x68 = (const u16 *)(crs_ram + PAL_TRAVAIL);
	memset(md, 0, sizeof(pal_md));
	const DecorFusion *f = fusion ? fusion : une;
	if (f)
	{
		/* couleurs de l'image, éteintes comme la palette du jeu (fondus de la fin) */
		u16 v = somme_palette(), l = v >= fusionLum ? 16 : (v << 1) / ((fusionLum >> 3) + 1);
		l = l * lum >> 4;
		for (u16 p = 1; p < 16; p++)
		{
			u16 c = f->couleurs[p];
			md[p] = ((((c >> 9) & 7) * l + 8) >> 4) << 9 | ((((c >> 5) & 7) * l + 8) >> 4) << 5 | ((((c >> 1) & 7) * l + 8) >> 4) << 1;
		}
		palette_rouge(FALSE);
		if (!eclairC) PAL_setColors(32, md, 16, DMA_QUEUE);
		return;
	}
	const u16 *debut = jeu ? decor_fin_pal_debut : decor_pal_debut;
	const u8 *index = jeu ? decor_fin_pal_index : decor_pal_index;
	const u16 *poids = jeu ? decor_fin_pal_poids : decor_pal_poids;
	/* shadow choisi mais suspendu (boss sur le plan A) : couleurs les plus proches de celles du décor en shadow
	   (decor_inv.h), et non de la palette d'origine, pour que la couche avant change le moins possible */
	bool imite = !sh && shPermis && crs_options.ombre && !decor_sans_sh && jeu == 0;
	for (u16 p = 0; p < 30; p++)
	{
		u16 r = 0, g = 0, b = 0;
		for (u16 k = debut[p]; k < debut[p + 1]; k++)
		{
			u16 c = x68[index[k]], w = poids[k];
			g += ((c >> 11) & 31) * w;
			r += ((c >> 6) & 31) * w;
			b += ((c >> 1) & 31) * w;
		}
		const u8 *t = (sh || imite) ? v5_sh : v5_3;
		r = t[(r + 128) >> 8]; g = t[(g + 128) >> 8]; b = t[(b + 128) >> 8];
		if (imite) { u16 v = decor_inv[(r << 6) | (g << 3) | b]; r = v >> 6; g = (v >> 3) & 7; b = v & 7; }
		if (lum < LUM_MAX) { r = (r * lum + 8) >> 4; g = (g * lum + 8) >> 4; b = (b * lum + 8) >> 4; }
		md[p < 15 ? p + 1 : p + 2] = (b << 9) | (g << 5) | (r << 1);
	}
	palette_rouge(FALSE);
	if (!eclairC) PAL_setColors(32, md, 32, DMA_QUEUE);
}

static void eclaire(u16 c)
{
#define X8(c)  c, c, c, c, c, c, c, c
#define X32(c) { X8(c), X8(c), X8(c), X8(c) }
	static const u16 uni[2][32] = { X32(ECLAIR_1), X32(ECLAIR_2) };      /* en ROM : la RAM est pleine */
	eclairC = c;
	/* avec l'image fixe d'un boss, PAL3 est à lui */
	PAL_setColors(32, c ? (u16 *)uni[c == ECLAIR_2] : pal_md, fusion || une ? 16 : 32, DMA_QUEUE);
	if (sh) shVbl = 0x80 | !c;
}
static void eclair(void)
{
	if (CRS_W(CRS_OFF_X68(0x4a0be)) == 1) eclairPas = 1;
	else if (eclairPas && ++eclairPas > 10) eclairPas = 0;
	u16 p = eclairPas > 5 ? eclairPas - 5 : eclairPas;
	u16 c = p == 3 ? ECLAIR_1 : p == 4 ? ECLAIR_2 : 0;
	if (c != eclairC) eclaire(c);
}

void decor_affiche(void)
{
	sh_maj();
	eclair();
	/* fin du jeu : les sprites blanchissent avec le décor (L_00db70, 512 images) */
	if (jeu && CRS_W(CRS_OFF_minuterie) >= 0x1280)
	{
		u16 d = CRS_W(CRS_OFF_minuterie) - 0x1280;
		crs_spr_blanc(d > 508 ? 512 : d);
	}
	if (CRS_W(PAL_DRAPEAU))
	{
		CRS_W(PAL_DRAPEAU) = 0;
		palette();
	}
	else if (rouge() != rougeVu) palette_rouge(TRUE);
	/* écrits au retour de trame : écrits pendant l'affichage, ils coupaient l'image en deux à la ligne en cours
	   (barre horizontale sur console ; MAME ne le montre pas) */
	if (fusion) VDP_setVerticalScrollVSync(BG_B, (ECRAN(0) + fusionY) & 511);
	else
	{
		if (!planA) VDP_setVerticalScrollVSync(BG_A, (ECRAN(0) + X68_VOFS + (decal >> 4)) & 511);
		VDP_setVerticalScrollVSync(BG_B, (ECRAN(1) + X68_VOFS) & 511);
	}
}

void decor_plan_a(bool pris)
{
	if (pris == planA) return;
	planA = pris;
	sh_maj();
	if (pris) return;
	/* plan rendu par le boss : vidé ; la couche avant reste sur le plan B jusqu'au retour du fond (bonus) ou,
	   au stage 3, retirée (blocs dessinés vides) jusqu'au bonus. Défilement horizontal remis. */
	crs_plan_efface(!sortie);                    /* avec l'image suivante, sauf si la couche est redessinée ici */
	VDP_setHorizontalScrollVSync(BG_A, 0);
	if (fusion) return;
	memset(cache[0], 0xFF, sizeof(cache[0]));
	/* couche remise entre-temps (« the real world » de la fin du jeu, début de partie) : redessinée tout de suite */
	if (!sortie)
		remplit_couche(0);
}

/* place réservée en VRAM : le plus grand des deux jeux de blocs */
u16 decor_tuiles(void)
{
	u16 a = img_bg_chips.tileset->numTile, b = img_bg_fin.tileset->numTile;
	return a > b ? a : b;
}
