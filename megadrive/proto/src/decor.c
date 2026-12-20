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
#include "decor_fin_pal.h"

#define MAP_ROWS        1024         /* hauteur des cartes en blocs de 32 px */
#define X68_VOFS        16           /* lignes X68000 masquées en haut (256 -> 224 lignes) */

/* variables d'origine, indexées par couche */
#define CIBLE(i)        CRS_L(CRS_OFF_decor_cible0 + 4 * (i))
#define VIT(i)          CRS_L(CRS_OFF_decor_vit0 + 4 * (i))
#define POS(i)          CRS_L(CRS_OFF_decor_pos0 + 4 * (i))
#define ECRAN(i)        CRS_W(CRS_OFF_decor_ecran0 + 2 * (i))
#define CURSEUR(i)      CRS_W(CRS_OFF_decor_curseur0 + 2 * (i))
#define FIN(i)          CRS_W(CRS_OFF_decor_fin0 + 2 * (i))
#define ATTENTE(i)      CRS_W(CRS_OFF_decor_attente0 + 2 * (i))
#define DEBUT(i)        CRS_W(CRS_OFF_decor_debut0 + 2 * (i))
#define SUIV_DEBUT(i)   CRS_W(CRS_OFF_decor_suiv_debut0 + 2 * (i))
#define SUIV_FIN(i)     CRS_W(CRS_OFF_decor_suiv_fin0 + 2 * (i))
#define BANQUE          CRS_W(CRS_OFF_decor_banque)

static const u8 *cartes[2];
static VDPPlane plans[2];
static u8 cache[2][256];             /* D_090262 : bloc déjà dessiné à chaque place de l'anneau */
static u16 base;                     /* index VRAM de la première tuile des blocs */
static u16 bloc[16];
static u16 jeu;                      /* blocs en VRAM : 0 = stages (map.chp), 1 = fin du jeu (end.chp) */
static const Image *const images[2] = { &img_bg_chips, &img_bg_fin };

static bool planA;                   /* plan A pris par crs_plan.c : la couche 0 n'y est plus dessinée */

/* Retrait de la couche 0 avant un boss sur le plan A (crs_plan.c) : le reste de l'anneau est effacé et les blocs
   qui arrivent sont dessinés vides, la couche sort donc par le bas à sa vitesse de défilement normale. Elle reste
   retirée jusqu'au début du stage suivant (D_04a0ee change), même quand le boss repasse un moment en sprites ;
   elle revient alors de même, par le haut, à sa vitesse normale. Seul cas d'appoint : couche arrêtée, poussée
   d'un pixel par image (decal : décalage du défilement vertical en 1/16 px, < 0 : vers le bas). */
#define RETIREE         232          /* lignes à défiler : l'écran (224) et la rangée de tuiles du haut */
#define ARRET           30           /* images sans défilement avant la poussée d'appoint */
static s16 decal;
static bool sortie;                  /* retrait demandé (ou fait) : jusqu'au stage suivant */
static bool vide;                    /* blocs de la couche 0 dessinés vides */
static bool fini;                    /* couche entièrement sortie de l'écran */
static s16 ecran0, ecranAvant;       /* ECRAN(0) au début du retrait, à l'image précédente */
static u16 arret, stageVu;
static void dessine_bloc(u16 i, u16 col, u16 tranche, s16 rang)
{
	if (i == 0 && planA) return;                 /* son cache reste tel quel : tout est redessiné au retour */
	u16 id = cartes[i][((rang & (MAP_ROWS - 1)) << 3) + col];
	u8 *c = &cache[i][(((tranche + 2) & 15) << 4) + col];
	if (*c == id) return;
	*c = id;
	const u16 *tm = images[jeu]->tilemap->tilemap;
	u16 ty = (id >> 3) << 2, tx = (id & 7) << 2;
	u16 *p = bloc;
	for (u16 r = 0; r < 4; r++)
	{
		const u16 *src = tm + (ty + r) * 32 + tx;
		for (u16 k = 0; k < 4; k++) *p++ = (i == 0 && vide) ? 0 : src[k] + base;
	}
	VDP_setTileMapDataRect(plans[i], bloc, col << 2, tranche << 2, 4, 4, 4, CPU);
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

/* retour de la couche 0 (début du stage suivant) : les blocs suivants sont dessinés normalement ; ceux déjà
   dessinés vides au-dessus de l'écran laissent une courte bande vide avant le décor, qui entre par le haut */
static void revient(void)
{
	sortie = vide = fini = FALSE;
	decal = 0;                                   /* écran vide : saut invisible */
	memset(cache[0], 0xFF, sizeof(cache[0]));
}

static void pas_retrait(void)
{
	if (!sortie || planA) return;
	if ((u16)CRS_W(CRS_OFF_niveau) != stageVu) { revient(); return; }
	if (fini) return;
	if ((s16)(((ecran0 - ECRAN(0)) & 511) - (decal >> 4)) >= RETIREE) { fini = TRUE; return; }
	if (ECRAN(0) != ecranAvant) arret = 0;
	else if (++arret > ARRET) decal -= 16;
	ecranAvant = ECRAN(0);
}

/* retrait de la couche 0 (visible = FALSE) ; son retour se fait seul, au début du stage suivant */
void decor_fondu_a(bool visible)
{
	if (visible || sortie) return;
	sortie = vide = TRUE;
	fini = FALSE;
	ecran0 = ecranAvant = ECRAN(0);
	arret = 0;
	stageVu = CRS_W(CRS_OFF_niveau);
	efface_rangees(29, 35);                      /* tout sauf les 29 rangées visibles */
	/* Les 29 rangées visibles gardent leur décor : elles sortent par le bas puis, l'anneau tournant, reviennent
	   par le haut. Le bloc vide qui y est dessiné serait sauté s'il porte le même numéro que l'ancien (décor
	   répétitif) : l'ancien morceau réapparaîtrait. Cache entièrement oublié : tout bloc qui arrive est réécrit. */
	memset(cache[0], 0xFF, sizeof(cache[0]));
}
bool decor_fondu_fini(void) { return sortie && fini; }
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
	jeu = b;
	VDP_setEnable(FALSE);                        /* transfert à pleine vitesse (une image noire au pire) */
	VDP_loadTileSet(images[b]->tileset, base, DMA);
	VDP_setEnable(TRUE);
	CRS_W(CRS_OFF_X68(0x4a11a)) = 1;             /* emplacements de couleur de l'autre jeu de blocs */
}

static void redessine(void)
{
	memset(cache, 0xFF, sizeof(cache));
	for (u16 i = 0; i < 2; i++)
		for (u16 k = 0; k < 16; k++)
			for (u16 col = 0; col < 8; col++)
				dessine_bloc(i, col, (k - 2) & 15, (CURSEUR(i) >> 5) + k);
	decor_affiche();
}

/* F_005574 : remplit l'anneau à partir du curseur. En début de partie, la zone de la banque 1 (hors écran) est
   ignorée : elle est dessinée quand la fin du jeu la montre (decor_image). */
void decor_remplit(void)
{
	if (BANQUE != 0) return;
	charge_jeu(0);
	decal = 0; sortie = vide = fini = FALSE;
	redessine();
}

/* F_0056ae, même arithmétique que l'original (mots de 16 bits) */
static void couche_image(u16 i)
{
	s32 v = VIT(i), cible = CIBLE(i);
	if (v < cible) v++;
	if (v > cible) v--;
	VIT(i) = v;
	s32 ancienne = POS(i);
	s32 nouvelle = ancienne + v;
	POS(i) = nouvelle;
	s16 nouv = (s16)(nouvelle >> 8), anc = (s16)(ancienne >> 8);
	s16 ecran = ECRAN(i);
	s16 curseur = CURSEUR(i);
	s16 n1 = ~(s16)(nouv - anc);          /* nombre de lignes franchies - 1 */
	for (s16 d6 = n1; d6 >= 0; d6--)
	{
		s16 l = ecran - n1 + d6;
		if (l & 3) continue;
		u16 col = (l >> 2) & 7;
		s16 rang = curseur >> 5;
		dessine_bloc(i, col, ((l >> 5) - 2) & 15, rang);
		if (col == 0)
		{
			if (rang == FIN(i))
			{
				if (ATTENTE(i))
				{
					ATTENTE(i) = 0;
					rang = SUIV_DEBUT(i);
					FIN(i) = SUIV_FIN(i);
					DEBUT(i) = rang;
				}
				else rang = DEBUT(i);
			}
			rang--;
			curseur = rang << 5;
		}
	}
	ECRAN(i) = ecran + (n1 < -1 ? 0 : (s16)(nouv - anc));
	CURSEUR(i) = curseur;
}

void decor_image(void)
{
	if ((u16)BANQUE <= 1 && BANQUE != jeu)
	{
		/* fin du jeu : passage à la banque 1, déjà remplie sur X68000 à cet instant (même curseur qu'au début) */
		charge_jeu(BANQUE);
		decal = 0; sortie = vide = fini = FALSE;
		redessine();
	}
	pas_retrait();
	couche_image(0);
	couche_image(1);
}

/* Couleurs : le jeu d'origine calcule la palette graphique (256 couleurs, D_04a11c : palette du stage, fondus)
   et lève D_04a11a ; sa routine d'image la recopie alors dans le matériel (L_005a96) et baisse le drapeau.
   Ici, les 2 x 15 couleurs du décor sont recalculées : chaque emplacement est la moyenne pondérée des couleurs
   de ses index X68000 (tools/decor_md.py). */
#define PAL_TRAVAIL     CRS_OFF_X68(0x4a11c)
#define PAL_DRAPEAU     CRS_OFF_X68(0x4a11a)

/* composante X68000 5 bits -> Mega Drive 3 bits (niveau le plus proche) */
static const u8 v5_3[32] = { 0,0,0,0,1,1,1,1,1,2,2,2,2,3,3,3,4,4,4,4,5,5,5,6,6,6,6,6,6,7,7,7 };

static void palette(void)
{
	const u16 *x68 = (const u16 *)(crs_ram + PAL_TRAVAIL);
	static u16 md[32];                           /* lu par la DMA au prochain retour de trame */
	md[0] = 0;
	md[16] = 0;
	const u16 *debut = jeu ? decor_fin_pal_debut : decor_pal_debut;
	const u8 *index = jeu ? decor_fin_pal_index : decor_pal_index;
	const u16 *poids = jeu ? decor_fin_pal_poids : decor_pal_poids;
	for (u16 e = 0; e < 30; e++)
	{
		u16 r = 0, g = 0, b = 0;
		for (u16 k = debut[e]; k < debut[e + 1]; k++)
		{
			u16 c = x68[index[k]], w = poids[k];
			g += ((c >> 11) & 31) * w;
			r += ((c >> 6) & 31) * w;
			b += ((c >> 1) & 31) * w;
		}
		r = v5_3[(r + 128) >> 8]; g = v5_3[(g + 128) >> 8]; b = v5_3[(b + 128) >> 8];
		md[e < 15 ? e + 1 : e + 2] = (b << 9) | (g << 5) | (r << 1);
	}
	PAL_setColors(0, md, 32, DMA_QUEUE);
}

void decor_affiche(void)
{
	if (CRS_W(PAL_DRAPEAU))
	{
		CRS_W(PAL_DRAPEAU) = 0;
		palette();
	}
	/* écrits au retour de trame : écrits pendant l'affichage, ils coupaient l'image en deux à la ligne en cours
	   (barre horizontale sur console ; MAME ne le montre pas) */
	if (!planA) VDP_setVerticalScrollVSync(BG_A, (ECRAN(0) + X68_VOFS + (decal >> 4)) & 511);
	VDP_setVerticalScrollVSync(BG_B, (ECRAN(1) + X68_VOFS) & 511);
}

void decor_plan_a(bool pris)
{
	if (pris == planA) return;
	planA = pris;
	if (pris) return;
	/* plan rendu par le boss : vidé, la couche 0 reste retirée (blocs dessinés vides) jusqu'au stage suivant.
	   Défilement horizontal remis. */
	VDP_clearTileMapRect(BG_A, 0, 0, 32, 64);
	memset(cache[0], 0xFF, sizeof(cache[0]));
	VDP_setHorizontalScrollVSync(BG_A, 0);
	/* couche remise entre-temps (« the real world » de la fin du jeu, début de partie) : redessinée tout de suite */
	if (!sortie)
		for (u16 k = 0; k < 16; k++)
			for (u16 col = 0; col < 8; col++)
				dessine_bloc(0, col, (k - 2) & 15, (CURSEUR(0) >> 5) + k);
}

/* place réservée en VRAM : le plus grand des deux jeux de blocs */
u16 decor_tuiles(void)
{
	u16 a = img_bg_chips.tileset->numTile, b = img_bg_fin.tileset->numTile;
	return a > b ? a : b;
}
