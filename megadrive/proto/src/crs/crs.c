/*
	Boucle de jeu de SZ2.X (boucle_jeu, $0038a2) reconstituée autour du code d'origine relogé :
	mêmes initialisations, puis à chaque image la même suite d'appels que l'original. Les fonctions
	système (affichage XSP, son, texte, manette) sont remplacées par les talons de crs_talons.s / ici.
	Compilé aussi pour le deuxième processeur du Mega-CD (SUB, sub/mk.py), qui fait alors la logique (cd.c).
*/
#include "crs.h"
#include "../decor.h"
#include "../son.h"
#include "../score.h"
#include "../texte.h"
#include "cd.h"
#ifdef SUB
#include "../../sub/sub.h"
#endif

extern const u8 crs_ram_init[];
extern u32 crs_appel(u32 adresse, u32 a1, u32 a2, u32 a3);

/* variables d'origine (crs_ram, alignée sur 4 comme les sections du programme d'origine) */
u8 crs_ram[CRS_RAM_TAILLE] __attribute__((aligned(4), used));

/* état des talons */
u16 crs_hasard_compteur __attribute__((used));
u32 crs_inconnu_retour __attribute__((used));
u16 crs_inconnu_nombre __attribute__((used));
#ifndef SUB         /* deuxième processeur : dans la mémoire d'échange (sub.ld) */
CrsSprite crs_spr_tampon[CRS_SPR_MAX + 1] __attribute__((used));
CrsObjet crs_obj_tampon[CRS_OBJ_MAX + 1] __attribute__((used));
/* effets (talons filtrés de crs_talons.s) : affichés après le reste */
CrsSprite crs_spre_tampon[CRS_SPRE_MAX + 1] __attribute__((used));
CrsObjet crs_obje_tampon[CRS_OBJE_MAX + 1] __attribute__((used));
#endif
CrsSprite *crs_spre_ptr __attribute__((used));
/* tirs du vaisseau (appel 00674e) : affichés après le jeu et avant les effets ; en cas de saturation (80 sprites),
   ce sont eux qui alternent, pas le boss ni les tirs ennemis */
#ifndef SUB
CrsSprite crs_sprt_tampon[CRS_SPRT_MAX + 1] __attribute__((used));
CrsCh crs_ch_tampon[CRS_CH_MAX] __attribute__((used));
CrsSprite *crs_l_spr = crs_spr_tampon, *crs_l_spre = crs_spre_tampon, *crs_l_sprt = crs_sprt_tampon;
CrsObjet *crs_l_obj = crs_obj_tampon, *crs_l_obje = crs_obje_tampon;
CrsCh *crs_l_ch = crs_ch_tampon;
#endif
CrsCh *crs_ch_ptr __attribute__((used));
CrsSprite *crs_sprt_ptr __attribute__((used));
CrsObjet *crs_obje_ptr __attribute__((used));
/* relevé de mise au point (adresse de retour de chaque demande) : tableaux réservés dans crs_talons.s, seulement
   avec CRS_RELEVE (la RAM est comptée) */
CrsSprite *crs_spr_ptr __attribute__((used));

/* effets allégés (crs_talons.s) : objet en cours d'exécution (un objet neutre, numéro 0, hors de
   objets_execute) et masque par catégorie d'effet */
u8 crs_obj_neutre[128] __attribute__((aligned(2), used));
void *crs_obj_courant __attribute__((used)) = crs_obj_neutre;
u16 crs_filtre[8] __attribute__((used));
/* par catégorie : n'afficher qu'une pièce sur N des objets composés gardés (explosions faites de nombreuses
   petites boules de feu, nuages d'étincelles) : bit 15, et (N-3)/2 en bits 13-14 : N = 3, 5, 7 ou 9 (crs_spr_a.s) ;
   crs_pieces_courant : celle de l'appel en cours */
u16 crs_pieces[8] __attribute__((used));
u16 crs_pieces_courant __attribute__((used));
extern void crs_objets_execute(void *tete);

/* par niveau d'effets et par catégorie (impacts, particules, morceaux, explosions, effets animés, bombe,
   fumée des missiles) : masque des objets gardés, puis pièces. Règle (demande de l'utilisateur) : chaque
   effet diminue de FULL à LIGHT puis à MIN, aucun ne disparaît. Les explosions (3) sont toutes gardées : chaque
   vaisseau détruit a la sienne, seulement avec moins de boules de feu. La fumée bleue des missiles téléguidés
   (6) : une bouffée sur 2 (LIGHT), sur 4 (MIN), dans la moitié de la traînée proche du missile (crs_t_fumee). */
#define UNE_SUR(n)  (0x8000 | ((n) - 3) / 2 << 13)
static const u16 filtres[CRS_EFFETS_NB][2][8] = {
	{ { 0, 0, 0, 0, 0, 0, 0, 0 }, { 0 } },                                                    /* FULL */
	{ { 1, 3, 1, 0, 1, 1, 1, 0 }, { 0, 0, 0, UNE_SUR(5), UNE_SUR(5), 0, 0, 0 } },         /* LIGHT (un impact sur 2) */
	{ { 3, 7, 3, 0, 3, 3, 3, 0 }, { 0, 0, 0, UNE_SUR(9), UNE_SUR(9), 0, 0, 0 } },/* MIN (un impact et un gros morceau sur 4) */
	{ { 1, 3, 1, 0, 1, 1, 1, 0 }, { 0, 0, 0, UNE_SUR(5), UNE_SUR(5), 0, 0, 0 } },         /* AUTO, effets allégés : LIGHT */
};
/* EFFECTS AUTO (crs_talons.s « adapte », crs_spr.c) : tous les effets, sauf ceux qui naissent quand la table des sprites
   est presque pleine, allégés comme en LIGHT. Le choix est fait à la naissance : aucun effet ne change en route. */
u16 crs_adapt __attribute__((used));             /* mode AUTO */
u16 crs_adapt_leger __attribute__((used));       /* 0x8000 : les effets qui naissent sont allégés */
u16 crs_leger __attribute__((used));             /* effet en cours allégé (toujours 1 hors du mode AUTO) */
u16 crs_naissance[128] __attribute__((used));
void crs_effets(u16 niveau)
{
	if (niveau >= CRS_EFFETS_NB) niveau = 0;
	memcpy(crs_filtre, filtres[niveau][0], sizeof(crs_filtre));
	memcpy(crs_pieces, filtres[niveau][1], sizeof(crs_pieces));
	crs_adapt = niveau == CRS_EFFETS_AUTO;
	crs_adapt_leger = 0;
	crs_leger = 1;
	memset(crs_naissance, 0, sizeof(crs_naissance));
}
CrsObjet *crs_obj_ptr __attribute__((used));

/* EFFECTS MIN, en jeu : un tir ennemi sur trois et une explosion de boss sur trois ne sont pas créés (crs_talons.s) */
u16 crs_moins __attribute__((used));
u16 crs_tir_rang __attribute__((used));
/* tirs du vaisseau espacés (crs_t_tir_cadence) : 0 = cadence d'origine (FULL, démonstration), 1 = LIGHT et AUTO
   (fixe pendant toute la partie), 2 = MIN */
u16 crs_tir_pas __attribute__((used));
u16 crs_tir_degats[2] __attribute__((used));        /* salve en cours : tir central, tirs latéraux */
u8 crs_fumee_rang[128] __attribute__((used));     /* fumée des missiles (crs_talons.s) : rang par objet */
/* explosion demandée par l'objet en cours : TRUE si elle est supprimée. Boss : routines d'objet (adresses d'origine)
   des boss de chaque stage et de leurs parties ; F_010380 et F_0107de : émetteurs des explosions en chaîne (boss et
   gros vaisseaux ; plusieurs explosions chacun, il en reste toujours) */
__attribute__((used, noinline)) u16 crs_c_explosion_boss(void)
{
	static const struct { u32 debut, fin; } boss[] = {
		{ 0x010380, 0x010382 }, { 0x0107DE, 0x0107E0 },  /* émetteurs */
		{ 0x0188D0, 0x0188D2 }, { 0x0193F8, 0x01B31A },  /* stages 1, 2, 3 */
		{ 0x01D29C, 0x01DEB2 },                      /* stage 4 */
		{ 0x01F8C8, 0x0209C2 },                      /* stage 6 */
		{ 0x022B3A, 0x023D24 },                      /* stage 5 */
		{ 0x0263B0, 0x02AE1C },                      /* stage 7 */
	};
	static u16 rang;
	u32 f = *(const u32 *)((const u8 *)crs_obj_courant + 0x24) - (u32)crs_texte;
	for (u16 i = 0; i < sizeof(boss) / sizeof(boss[0]); i++)
		if (f >= boss[i].debut && f < boss[i].fin)
		{
			if (++rang < 3) return FALSE;
			rang = 0;
			return TRUE;
		}
	return FALSE;
}

/* mesure du temps (lignes vidéo) : instants relevés pendant l'image de logique, lus sous MAME */
u32 crs_profil[8] __attribute__((used));
/* FALSE : démonstration (replay, bornes d'origine) ; TRUE : partie à la manette */
bool crs_mode_jeu = FALSE;
/* cumuls : [étape][0 = somme, 1 = max, 2 = nombre d'images > 1 trame] pour 5 étapes + total ; nombre d'images */
u32 crs_profil_somme[9][3] __attribute__((used));
u32 crs_profil_n __attribute__((used));
u32 crs_profil_lent[12] __attribute__((used));    /* boucles lentes : étapes, hors boucle, nombre ; nombre total */
/* mesures faites seulement si crs_profil_actif (écrit par tools/mame/profil_md.lua) : elles coûtent quelques lignes par
   image. crs_profil_n (étapes de logique) est toujours tenu. */
volatile u16 crs_profil_actif __attribute__((used));
void crs_profil_cumul(void)
{
	if (!crs_profil_actif) { crs_profil_n++; return; }
	u32 d[9];
	d[0] = crs_profil[1] - crs_profil[0];
	d[1] = crs_profil[2] - crs_profil[1];
	d[2] = crs_profil[3] - crs_profil[2];
	d[3] = crs_profil[4] - crs_profil[3];
	d[4] = crs_profil[5] - crs_profil[4];
	d[5] = crs_profil[5] - crs_profil[0];
	d[6] = crs_profil[6] - crs_profil[4];
	d[7] = crs_profil[7] - crs_profil[6];
	d[8] = crs_profil[5] - crs_profil[7];
	for (u16 i = 0; i < 9; i++)
	{
		crs_profil_somme[i][0] += d[i];
		if (d[i] > crs_profil_somme[i][1]) crs_profil_somme[i][1] = d[i];
		if (d[i] > 262) crs_profil_somme[i][2]++;
	}
	/* boucles lentes (la suivante commence plus d'une trame après elle : une trame manquée) : cumul de leurs étapes
	   d[0..8], du temps hors boucle jusqu'à la suivante (retour de trame, DMA), et leur nombre */
	static u32 prec0, precD[9];
	u32 periode = crs_profil[0] - prec0;
	if (prec0 && periode > 262 + 20 && periode < 262 * 8)
	{
		for (u16 i = 0; i < 9; i++) crs_profil_lent[i] += precD[i];
		crs_profil_lent[9] += periode - precD[5];
		crs_profil_lent[10]++;
	}
	if (prec0) crs_profil_lent[11]++;
	prec0 = crs_profil[0];
	for (u16 i = 0; i < 9; i++) precD[i] = d[i];
	crs_profil_n++;
}
#ifdef SUB
u32 crs_maintenant(void) { return 0; }
#else
u32 crs_maintenant(void) { u16 v = GET_VCOUNTER; return vtimer * 262 + (v >= 0xE0 ? v - 0xE0 : v + 262 - 0xE0); }
#endif
static inline u32 maintenant(void) { return crs_maintenant(); }
#define PROFIL(i)       do { if (crs_profil_actif) crs_profil[i] = maintenant(); } while (0)
/* détail de l'étape vaisseau : cumul des durées entre points (crs_vprof[i] : du point i - 1, ou de PROFIL(0), au point i) */
u32 crs_vprof[6] __attribute__((used));
static u32 vprec;
#define VPROF(i)        if (crs_profil_actif) do { u32 t = maintenant(); crs_vprof[i] += t - ((i) ? vprec : crs_profil[0]); vprec = t; } while (0)

#define F(n)            ((u32)crs_texte + CRS_F_##n)
#define APPEL(n)        crs_appel(F(n), 0, 0, 0)
#define APPEL1(n, a)    crs_appel(F(n), (u32)(a), 0, 0)
#define APPEL2(n, a, b) crs_appel(F(n), (u32)(a), (u32)(b), 0)

/* variables du groupe D_04a0a4 qui n'ont pas de nom dans la carte (CRS_OFF_X68, crs.h) */
#define G1(a)           CRS_OFF_X68(a)

#ifndef SUB
extern void *crs_prep;                           /* sprites préparés par le Mega-CD (crs_spr.c) */
#endif
void crs_tampons_vides(void)
{
	crs_spr_ptr = crs_spr_tampon;
	crs_obj_ptr = crs_obj_tampon;
	crs_spr_tampon[CRS_SPR_MAX].x = 0xFFFF;      /* mot négatif = tampon plein (comme XSP) */
	crs_obj_tampon[CRS_OBJ_MAX].x = -1;
	crs_spr_tampon[0].x = 0;
	crs_obj_tampon[0].x = 0;
	crs_spre_ptr = crs_spre_tampon;
	crs_obje_ptr = crs_obje_tampon;
	crs_sprt_ptr = crs_sprt_tampon;
	crs_ch_ptr = crs_ch_tampon;
	crs_nb_obj_vaisseau = 0;
#ifndef SUB
	crs_l_spr = crs_spr_tampon; crs_l_obj = crs_obj_tampon; crs_l_spre = crs_spre_tampon; crs_l_obje = crs_obje_tampon;
	crs_l_sprt = crs_sprt_tampon; crs_l_ch = crs_ch_tampon;
	crs_prep = NULL;
#endif
}
u16 crs_nb_obj_vaisseau;

#ifndef SUB
u16 crs_nb_sprites(void) { return crs_spr_ptr - crs_l_spr; }
u16 crs_nb_sprites_e(void) { return crs_spre_ptr - crs_l_spre; }
u16 crs_nb_objets_e(void) { return crs_obje_ptr - crs_l_obje; }
u16 crs_nb_sprites_t(void) { return crs_sprt_ptr - crs_l_sprt; }
u16 crs_nb_objets(void) { return crs_obj_ptr - crs_l_obj; }
#else
u16 crs_nb_objets(void) { return crs_obj_ptr - crs_obj_tampon; }
#endif

/* réglages du menu (menu.c) */
CrsOptions crs_options = { 0, 0x30, 0, CRS_EFFETS_AUTO, 0, 0, 0, 0, 0x10, 0, { 0, 0, 1, 0, 0, 0x10, 0x30 }, 1, 0, 1 };
_Static_assert(__builtin_offsetof(CrsOptions, tourelles) == 36, "crs_talons.s lit crs_options+36");
_Static_assert(CRS_OFF_image_jeu == 0x4A, "crs_talons.s lit crs_ram+0x4A");

void crs_partie(u16 mode)
{
	bool jeu = mode != CRS_DEMO;
	son_raz();
	crs_plan_raz();
	texte_efface();
	memcpy(crs_ram, crs_ram_init, CRS_RAM_TAILLE);
	crs_tampons_vides();
	crs_inconnu_nombre = 0;
	CRS_L(CRS_OFF_hi_score) = score_meilleur();      /* D_04a0a6 : premier rang de la table (score.c) */
	crs_mode_jeu = jeu;
	crs_effets(crs_options.effets);
	crs_moins = jeu && crs_options.effets == CRS_EFFETS_MINIMUM;
	crs_tir_rang = 0;
	crs_tir_pas = !jeu ? 0 : crs_options.effets == CRS_EFFETS_MINIMUM ? 2 : crs_options.effets ? 1 : 0;
	if (jeu)
	{
		/* partie à la manette : ce que fait l'écran titre d'origine (L_003f5c) avant d'appeler boucle_jeu ;
		   l'état de départ est celui de la démonstration, qui diffère par ces valeurs */
		CRS_W(G1(0x4a0a4)) = 0;                      /* 0 : commandes lues à la manette (enregistrées) */
		if (mode == CRS_CONTINUE)
			memcpy(crs_ram + CRS_OFF_score, crs_options.suite, 14);   /* D_04a0dc -> D_04a0ea */
		else
		{
			CRS_L(CRS_OFF_score) = ((u32)crs_options.suite[0] << 16) | crs_options.suite[1];
			CRS_W(CRS_OFF_niveau) = 1;
			CRS_W(G1(0x4a0f2)) = crs_options.boss_seul;  /* BOSS_ONLY */
			CRS_W(G1(0x4a0f4)) = crs_options.td;         /* TD_SPEED */
			CRS_W(G1(0x4a0f6)) = crs_options.vitesse;    /* JK_SPEED : vitesse du vaisseau */
		}
		CRS_W(G1(0x4a0f0)) = crs_options.niveau_jeu;     /* GAME LEVEL : tour */
		CRS_W(CRS_OFF_niveau) = (crs_options.niveau_jeu << 5) | (CRS_W(CRS_OFF_niveau) & 0x1F);
		/* réglages (configure, menu caché) */
		CRS_W(G1(0x4a0e0)) = crs_options.suite[2];
		CRS_W(G1(0x4a0f8)) = crs_options.niveau_jeu;
		CRS_W(G1(0x4a104)) = crs_options.muteki;         /* MUTEKI : invincibilité (testée par F_006c0e) */
		CRS_W(G1(0x4a106)) = crs_options.td;
		CRS_W(G1(0x4a108)) = crs_options.vitesse;
		CRS_W(G1(0x4a10a)) = crs_options.boss_seul;
		CRS_W(G1(0x4a10c)) = 0;                      /* boutons : l'inversion est faite par crs_c_manette_a */
		CRS_W(G1(0x4a114)) = 0;                      /* directions non remappées */
		CRS_W(G1(0x4a116)) = crs_options.muet_se;
		CRS_W(G1(0x4a118)) = crs_options.muet_bgm;
	}
	/* début de boucle_jeu */
	CRS_W(G1(0x4a0b4)) = 0;
	CRS_W(CRS_OFF_fin_partie) = 0;
	CRS_L(CRS_OFF_score) = 0;
	CRS_W(CRS_OFF_vies) = 0;
	CRS_L(CRS_OFF_extend) = 1000000;
	CRS_L(CRS_OFF_score_ajout) = 0;
	CRS_W(G1(0x4a0cc)) = 0;
	CRS_W(CRS_OFF_image_jeu) = 0;
	CRS_W(G1(0x4a0c8)) = 0;
	CRS_W(G1(0x4a0be)) = 0;
	CRS_W(G1(0x4a11a)) = 0;
	CRS_W(G1(0x4b51c)) = 0;
	CRS_W(G1(0x4a0bc)) = 0;
	CRS_W(G1(0x4a0ba)) = 0;
	CRS_W(CRS_OFF_mort_a0b8) = 0;
	APPEL1(init_divers, (s32)CRS_W(CRS_OFF_arg_a0f4));
	crs_hasard_compteur = 0;                         /* F_0345be(0) */
	APPEL(replay_init_directions);
	APPEL(replay_init_boutons);
	memset(crs_ram + G1(0x4a11c), 0, 0x200);         /* palette graphique de travail */
	CRS_W(G1(0x4a11a)) = 1;

	/* décor : même suite d'appels que l'original */
	APPEL(decor_init);
	APPEL1(decor_banque, 1);
	APPEL2(decor_boucle_curseur, 0x38, 0x10);
	APPEL1(decor_decalage, 0x100);
	decor_remplit();                                 /* banque 1 : zone hors écran, ignorée */
	APPEL1(decor_decalage, 0);
	APPEL1(decor_banque, 0);
	APPEL2(decor_boucle_curseur, (s32)(((CRS_W(CRS_OFF_niveau) & 7) - 1) * 8), 0x10);
	decor_remplit();

	APPEL(init_a);
	APPEL(init_vaisseau);
	APPEL(objets_init);
	APPEL(init_b);
	CRS_W(CRS_OFF_compte_a0c2) = 0;
	CRS_W(CRS_OFF_drapeau_a0c0) = 0;
	if ((CRS_W(CRS_OFF_niveau) & 15) == 1)
	{
		/* entrée du vaisseau : la fonction lit un mot à +6 d'une structure locale de boucle_jeu */
		static u16 locale[0x40];
		locale[3] = 0x93b;
		APPEL1(entree_vaisseau, locale);
	}
	if (jeu && crs_options.puissance)
	{
		/* réglage de test : niveau de tir de départ (0..4), appliqué comme une prise de bonus (F_0063bc) */
		CRS_W(CRS_OFF_puissance) = crs_options.puissance;
		APPEL(tir_niveau);
	}
#ifndef SUB
	cd_partie(mode);
#endif
}

/* fin d'une partie (START ou CONTINUE), comme la fin de boucle_jeu (L_003a50) : bonus en attente ajouté au score,
   table des scores (F_00132c : stage atteint, ou « all » si le jeu est fini, la reprise passant alors au stage 1 du
   tour suivant), puis le point de reprise devient l'état atteint (D_04a0ea -> D_04a0dc) */
#ifndef SUB
void crs_fin_partie(void)
{
	CRS_L(CRS_OFF_score) += CRS_L(CRS_OFF_score_ajout);
	CRS_L(CRS_OFF_score_ajout) = 0;
	bool fini = CRS_W(CRS_OFF_mort_a0b8) != 0;
	score_fin(CRS_L(CRS_OFF_score), fini ? -1 : (s16)CRS_W(CRS_OFF_niveau));
	if (fini) CRS_W(CRS_OFF_niveau) = (CRS_W(CRS_OFF_niveau) & 0xE0) | 1;
	memcpy(crs_options.suite, crs_ram + CRS_OFF_score, 14);
}
#endif

bool crs_image(void)
{
#ifndef SUB
	if (crs_cd)
	{
		/* la logique vient du deuxième processeur ; le reste de l'image est fait ici, dans le même ordre */
		PROFIL(0);
		if (!cd_image()) return FALSE;
		PROFIL(1);
		PROFIL(2);
		decor_image();
		PROFIL(3);
		CRS_W(CRS_OFF_image_jeu)++;
		son_image();
		return TRUE;
	}
#endif
	if (CRS_W(CRS_OFF_fin_partie)) return FALSE;

	s16 c = CRS_W(CRS_OFF_compte_a0c2);
	if (c > 0) CRS_W(CRS_OFF_compte_a0c2) = c - 1;
	if (CRS_W(CRS_OFF_mort_a0b8)) CRS_W(CRS_OFF_fin_partie) = 1;
	if ((CRS_W(CRS_OFF_image_jeu) & 3) == 0 && CRS_L(CRS_OFF_score_ajout))
	{
		CRS_L(CRS_OFF_score) += CRS_L(CRS_OFF_score_ajout);
		CRS_L(CRS_OFF_score_ajout) = 0;
		if (CRS_L(CRS_OFF_extend) <= CRS_L(CRS_OFF_score))
		{
			CRS_L(CRS_OFF_extend) += 1000000;
			CRS_W(CRS_OFF_vies)++;
		}
	}
	PROFIL(0);
	/* éclair du fond demandé à l'image d'avant : vu (decor.c, eclair) */
	if (CRS_W(G1(0x4a0be)) == 1) CRS_W(G1(0x4a0be)) = 0;
	/* avant rang_et_debug, qui exécute aussi le script du stage : celui de la fin du jeu dessine lui-même des sprites
	   (étincelles, passants des rues de « the real world »), envoyés par l'original juste après lui (attente_image) */
	crs_tampons_vides();
	VPROF(0);
	APPEL(rang_et_debug);                            /* F_004338 : rang toutes les 128 images, script du stage */
	VPROF(1);
	crs_appel((u32)crs_ram + CRS_RAMF_collisions_efface, 0, 0, 0);
	VPROF(2);
	APPEL(vaisseau_deplacement);
	VPROF(3);
	if (crs_mode_jeu && CRS_W(CRS_OFF_vaisseau_reapparition) <= 0x80)
	{
		/* en jeu : l'écran Mega Drive montre les lignes X68000 16 à 239. Le vaisseau (2 pièces, de y - 26
		   à y + 6, dessin surtout dans le bas) reste à moitié visible : bornes Y $680..$3CC0 (1/64 px) au
		   lieu de $400..$3F00. Rien n'est calculé pour les 16 lignes masquées en haut et en bas (les pièces
		   entièrement dehors sont écartées par crs_spr_a.s).
		   La démonstration garde les bornes d'origine pour rester identique au X68000. */
		s16 y = CRS_W(CRS_OFF_vaisseau_y);
		if (y < 0x680) CRS_W(CRS_OFF_vaisseau_y) = 0x680;
		else if (y > 0x3CC0) CRS_W(CRS_OFF_vaisseau_y) = 0x3CC0;
	}
	VPROF(4);
	APPEL(vaisseau_tir);
	VPROF(5);
	crs_nb_obj_vaisseau = crs_nb_objets();            /* le vaisseau : toujours affiché en premier (crs_spr.c) */
	PROFIL(1);
	CRS_W(CRS_OFF_drapeau_a0c0) = 0;
	crs_objets_execute(crs_ram + CRS_OFF_liste_tete);   /* objets_execute (F_004094) */
	PROFIL(2);
#ifdef SUB
	sub_resultats();                                 /* état d'avant le décor, pour le principal */
#endif
	decor_image();                                   /* F_0056ae */
	PROFIL(3);
	CRS_W(CRS_OFF_image_jeu)++;
	son_image();                                     /* F_003576 : bruitage demandé pendant l'image */
	return TRUE;
}

/* ------------------------------------------------------------------ talons appelés depuis l'asm */
/* manette Mega Drive (port 1), lue comme les routines d'origine qu'elle remplace :
   - lecture_direction (F_00456e) : codage du pavé numérique, 8 haut, 2 bas, 4 gauche, 6 droite, 7/9/1/3
     diagonales, 0 au repos ;
   - lecture_manette_a (F_0045ae) : bit 0 = bouton A du X68000 (tir), bit 1 = bouton B (bombe) ;
     Mega Drive : A = tir, B = bombe, C = tir automatique ;
   - lecture_manette_b (F_0045e8) : pause de boucle_jeu, gérée en C par main.c (Start) : toujours 0. */
/* Mega Drive : A = tir, B = bombe (inversés par configure), C = tir automatique. L'original tire une rafale à
   chaque nouvel appui (vaisseau_tir : front montant, un appui pendant une rafale est gardé pour la suivante) :
   C tenu simule un appui toutes les 8 images de logique (4 appuyé, 4 relâché), sans trou entre les rafales. */
#define AUTO_PERIODE    8
static u16 autoCompte;
/* tests sous MAME (comparaison de deux ROM) : crs_auto = période des bombes (étapes) ; en jeu, la manette est
   alors simulée d'après le numéro d'étape de logique (tir tapoté, va-et-vient, bombe périodique), comme
   tools/mame/releve_appelants.lua : deux ROM de vitesses différentes jouent exactement la même partie */
u16 crs_auto __attribute__((used));
static u32 auto0;
static bool autoPret;
static u16 manette(void)
{
	if (!crs_auto || !crs_mode_jeu) return JOY_readJoypad(JOY_1);
	if (!autoPret) { auto0 = crs_profil_n; autoPret = TRUE; }
	u32 t = crs_profil_n - auto0;
	u16 j = (t & 3) < 2 ? BUTTON_A : 0;
	if (t % crs_auto == crs_auto / 2) j |= BUTTON_B;
	j |= ((t / 90) & 1) ? BUTTON_RIGHT : BUTTON_LEFT;
	j |= ((t / 40) & 1) ? BUTTON_DOWN : BUTTON_UP;
	return j;
}
__attribute__((used, noinline)) u32 crs_c_manette_a(u32 n)
{
	(void)n;
	u16 j = manette();
	u16 a, b;
	if (crs_mode_jeu && crs_options.boutons) { a = (j & BUTTON_B) ? 1 : 0; b = (j & BUTTON_A) ? 1 : 0; }   /* SHOT=B  BOMB=A */
	else { a = (j & BUTTON_A) ? 1 : 0; b = (j & BUTTON_B) ? 1 : 0; }
	if (j & BUTTON_C)
	{
		if (autoCompte < AUTO_PERIODE / 2) a = 1;
		if (++autoCompte >= AUTO_PERIODE) autoCompte = 0;
	}
	else autoCompte = 0;
	return a | (b << 1);
}
__attribute__((used, noinline)) u32 crs_c_manette_b(u32 n) { (void)n; return 0; }
__attribute__((used, noinline)) u32 crs_c_direction(u32 n)
{
	(void)n;
	u16 j = manette();
	s16 d = 0;
	if (j & BUTTON_UP) d += 3;
	if (j & BUTTON_DOWN) d -= 3;
	if (j & BUTTON_LEFT) d -= 1;
	if (j & BUTTON_RIGHT) d += 1;
	return d ? d + 5 : 0;
}
__attribute__((used, noinline)) u32 crs_c_bitsns(u32 n) { (void)n; return 0; }
/* son (son.c) : F_0034ae (demande, jouée en fin d'image), F_003500 (direct), F_003590 (musique),
   F_003882 (arrêt de la musique), F_003872 (fondu) */
__attribute__((used, noinline)) u32 crs_c_pcm(u32 n) { son_demande(n & 0xFFFF); return 0; }
__attribute__((used, noinline)) u32 crs_c_pcm_direct(u32 n) { son_direct(n & 0xFFFF); return 0; }
__attribute__((used, noinline)) u32 crs_c_musique(u32 n) { son_musique(n & 0xFFFF); return 0; }
__attribute__((used, noinline)) u32 crs_c_musique_stop(u32 n) { (void)n; son_musique_stop(); return 0; }
__attribute__((used, noinline)) u32 crs_c_musique_fondu(u32 n) { (void)n; son_musique_fondu(); return 0; }
