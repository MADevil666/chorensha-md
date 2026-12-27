/*
	Deuxième 68000 (12,5 MHz) du Mega-CD, utilisé depuis la cartouche (« mode 1 ») quand il est là, sans le BIOS :
	il exécute la logique du jeu (code d'origine, crs.c, talons : sub/) pendant que le principal affiche l'image d'avant.
	Sans Mega-CD, ou avec C tenu à l'allumage, rien ne change : crs_cd reste faux et crs.c fait tout ici.

	Le code d'origine n'est pas en double dans la ROM : crs_texte et crs_donnees, déjà relogés pour le principal, sont
	copiés dans la mémoire du deuxième processeur, qui recalcule leurs adresses (table crs_sub_reloc, relogeur.py).
	Même méthode que le portage de Kotsujin.
*/
#include "cd.h"
#include "cd_partage.h"
#include "sub_adr.h"
#include "../decor.h"
#include "../son.h"

#define P8(a)           (*(vu8 *)(a))
#define P16(a)          (*(vu16 *)(a))
#define ORDRE           P16(0xA12010)
#define MANETTE         P16(0xA12012)
#define ADAPT           P16(0xA12014)
#define FAIT            P16(0xA12020)       /* dernier ordre terminé */
#define PRIS            P16(0xA12022)       /* dernier ordre dont l'échange de banques est fait */
#define VIE             P16(0xA1202C)
#define BANQUE_CD       0x600000
#define Z               ((CdZone *)(BANQUE_CD + CDZ_ZONE))

bool crs_cd;
static bool calcul;                         /* une image est calculée ou en cours de calcul là-bas */
static u16 der;                             /* dernier ordre envoyé */

extern const u8 crs_sub_bin[], crs_sub_bin_fin[], crs_sub_reloc[], crs_sub_reloc_fin[];
extern const u8 crs_donnees[], crs_ram_init[], crs_chemins[], crs_replay_zone[], crs_replay_fin[];
void crs_spr_oublie_effets(void);
extern CdPrep *crs_prep;                    /* crs_spr.c */
u16 crs_spr_tables_ch(const void **ch, const void **chp);
extern const u8 crs_xsp_ref[], crs_xsp_frm[];
extern const u32 crs_spr_reduit[];
static u16 tableCh;                         /* adresse / 8 là-bas */
extern u8 crs_spr_parts[];
vu16 crs_sans_tasse __attribute__((used));  /* tests : $4000 = effets coupés au lieu d'être éclaircis (sub.c, tasse_effets) */
vu16 crs_sans_prep __attribute__((used));   /* tests : 1 = le principal refait tout (comparaison) */
u16 crs_cd_etat[4] __attribute__((used));   /* contrôle : durée du calcul, appels perdus, attentes, pannes */

/* EFFECTS AUTO (crs_spr.c) : nombre de sprites à partir duquel les effets naissent allégés, et retour au calme. Avec un
   Mega-CD, seuils plus hauts : plus d'effets complets (32 % au lieu de 23), même vitesse */
extern volatile u16 crs_adapt_haut, crs_adapt_bas;
static void seuils(u16 haut, u16 bas) { crs_adapt_haut = haut; crs_adapt_bas = bas; }

/* attend qu'un registre du deuxième processeur donne le dernier ordre (lu deux fois : il change sans prévenir) */
static bool attend(u32 adresse, u16 trames)
{
	u32 t = vtimer;
	while (P16(adresse) != der || P16(adresse) != der)
		if (vtimer - t > trames) { crs_cd = calcul = FALSE; seuils(52, 48); crs_spr_oublie_effets(); crs_cd_etat[3]++; return FALSE; }
	return TRUE;
}
static void ordre(u16 o)
{
	der = ((der & 0xFF00) + 0x100) | o;
	ORDRE = der;
}

/* bus du deuxième processeur pris (il est arrêté) : sa mémoire se voit alors en $420000, par 128 Ko */
static bool bus(void)
{
	u32 t = vtimer;
	do { P8(0xA12001) = 2; if (vtimer - t > 60) return FALSE; } while (!(P8(0xA12001) & 2));
	return TRUE;
}
static void copie(u32 dst, const void *src, u32 n)
{
	const u8 *s = src;
	while (n)
	{
		u32 o = dst & 0x1FFFF, k = 0x20000 - o;
		if (k > 0x8000) k = 0x8000;
		if (k > n) k = n;
		P8(0xA12003) = (dst >> 17) << 6;
		memcpy((void *)(0x420000 + o), s, k);
		dst += k; s += k; n -= k;
	}
}
static bool pareil(u32 dst, const u8 *s, u32 n)
{
	for (; n >= 64; n -= 64, dst += 64, s += 64)
	{
		P8(0xA12003) = (dst >> 17) << 6;
		if (*(vu32 *)(0x420000 + (dst & 0x1FFFF)) != *(const u32 *)s) return FALSE;
	}
	return TRUE;
}
/* tables des sprites du deuxième processeur (cd_partage.h) : phase 0, sa mémoire (il est arrêté) ; phase 1, la banque
   d'échange d'ici. Les objets prennent d'abord la fin de sa mémoire, puis la banque ; ceux qui restent ou dépassent
   CDM_PIECES_MAX sont décomposés par le principal. */
static void cd_tables(u16 phase)
{
	u32 a = (SUB_SUB_RELOC + SUB_SUB_RELOC_N + 7) & ~7, b = 0xC0000 + CDZ_PIECES;
	const void *ch, *chp;
	u16 n = crs_spr_tables_ch(&ch, &chp);
	if (n)
	{
		if (!phase) { copie(a, ch, 1024); copie(a + 1024, chp, n); tableCh = a >> 3; }
		a += 1024 + n;
	}
	for (u16 i = 0; i < CDM_REF_N; i++)
	{
		const u16 *r = (const u16 *)(crs_xsp_ref + ((u32)i << 3));
		u16 k = r[0], t = k << 3;
		const u8 *s = crs_xsp_frm + (*(const u32 *)(r + 2) << 3);
		u32 v = 0;
		if (k && k <= CDM_PIECES_MAX)
		{
			if (a + t <= CDM_PRG_FIN) { v = a; a += t; if (!phase) copie(v, s, t); }
			else if (b + t <= 0xC0000 + CDZ_FIN) { v = b; b += t; if (phase) memcpy((void *)(v - 0xC0000 + BANQUE_CD), s, t); }
		}
		if (phase) continue;
		if (v) v |= (u32)k << 24;
		copie(CDM_REF + ((u32)i << 2), &v, 4);
	}
	if (phase) return;
	u16 place = 4096;
	for (u16 m = 0; m < 2048; m++)
	{
		const u32 *q = crs_spr_reduit + (m << 2);
		u16 v = 0;
		if (q[0] && CDM_REDUIT + place + 16 <= CDM_REDUIT_FIN) { v = place; place += 16; copie(CDM_REDUIT + v, q, 16); }
		copie(CDM_REDUIT + (m << 1), &v, 2);
	}
}
void cd_demarre(void)
{
	/* rien sur la prise d'extension, ou pas de BIOS de Mega-CD */
	if ((P8(0xA10001) & 0x20) || P16(0x400100) != 0x5345 || P16(0x400102) != 0x4741) return;
	JOY_update();
	if (JOY_readJoypad(JOY_1) & BUTTON_C) return;
	P16(0xA12002) = 0xFF00; P8(0xA12001) = 3; P8(0xA12001) = 2; P8(0xA12001) = 0;      /* remise à zéro du circuit */
	waitMs(100);
	if (!bus()) return;
	P8(0xA12002) = 0;                       /* écriture permise partout */
	copie(0, crs_sub_bin, 8);
	/* $8..$3FF : ce que le jeu lit sur Mega Drive par un pointeur nul (début de la ROM) ; protégé en écriture ensuite */
	copie(8, (const void *)8, 0x400 - 8);
	copie(0x10000, crs_sub_bin + 8, crs_sub_bin_fin - crs_sub_bin - 8);
	copie(SUB_CRS_TEXTE, crs_texte, SUB_CRS_TEXTE_N);
	copie(SUB_CRS_DONNEES, crs_donnees, SUB_CRS_DONNEES_N);
	copie(SUB_CRS_RAM_INIT, crs_ram_init, SUB_CRS_RAM_INIT_N);
	copie(SUB_CRS_CHEMINS, crs_chemins, SUB_CRS_CHEMINS_N);
	copie(SUB_CRS_REPLAY_ZONE - 1, crs_replay_zone - 1, SUB_CRS_REPLAY_ZONE_N + 1);
	copie(SUB_CRS_REPLAY_FIN, crs_replay_fin, SUB_CRS_REPLAY_FIN_N);
	/* adresses du principal, puis la table */
	const u32 base[3] = { (u32)crs_texte, (u32)crs_donnees, (u32)crs_ram | 0xFF000000 };
	copie(SUB_SUB_RELOC, base, 12);
	copie(SUB_SUB_RELOC + 12, crs_sub_reloc, crs_sub_reloc_fin - crs_sub_reloc);
	cd_tables(0);
	if (!pareil(SUB_CRS_TEXTE, crs_texte, SUB_CRS_TEXTE_N) || !pareil(0x10000, crs_sub_bin + 8, crs_sub_bin_fin - crs_sub_bin - 8)) return;
	for (u16 i = 0; i < 8; i++) P16(0xA12010 + i * 2) = 0;
	P8(0xA12002) = 2;                       /* $0..$3FF protégés */
	P8(0xA1200E) = 0;
	P8(0xA12001) = 0;
	waitMs(20);
	P8(0xA12001) = 1;
	u32 t = vtimer;
	while (P16(0xA1202C) != 0x4B4F) if (vtimer - t > 120) return;
	der = 0;
	crs_cd = TRUE;
	for (u16 i = 0; i < 2; i++)             /* une banque, puis l'autre */
	{
		cd_tables(1);
		ordre(C_ECHANGE);
		if (!attend(0xA12020, 120)) return;
	}
	seuils(60, 56);
	crs_options.tourelles = 1;              /* TURRETS [merged] par défaut : moins de clignotement, il y a le temps */
}

void cd_partie(u16 mode)
{
	if (!crs_cd || !attend(0xA12020, 120)) return;     /* une image inutile est peut-être en cours */
	calcul = FALSE;
	Z->options = crs_options;
	Z->hi_score = CRS_L(CRS_OFF_hi_score);
	Z->mode = mode;
	Z->automatique = crs_auto;
	Z->table_ch = tableCh;
	ordre(C_PARTIE);
	attend(0xA12020, 120);
}

/* pour la logique : effets à naître allégés (bit 15), sprites de l'image d'avant : texte (bits 7-10), tout sauf les effets
   (bits 0-6) */
static u16 adapte(void)
{
	const u8 *p = crs_spr_parts;
	u16 t = p[0] < 15 ? p[0] : 15, n = p[0] + p[1] + p[2] + p[3] + p[4];
	return crs_adapt_leger | crs_sans_tasse | (t << 7) | (n < 127 ? n : 127);
}
static void evenements(void)
{
	const CdEvt *e = Z->evt;
	for (u16 n = Z->nEvt; n; n--, e++)
		switch (e->code)
		{
		case E_PCM: son_demande(e->a[0]); break;
		case E_PCM_DIRECT: son_direct(e->a[0]); break;
		case E_MUSIQUE: son_musique(e->a[0]); break;
		case E_MUSIQUE_STOP: son_musique_stop(); break;
		case E_MUSIQUE_FONDU: son_musique_fondu(); break;
		case E_CH: crs_c_texte_ch(e->a[0], e->a[1], (u32)(Z->textes + e->texte)); break;
		case E_DEC: crs_c_texte_dec(e->a[0], e->a[1], e->a[2], e->a[3]); break;
		case E_HEX: crs_c_texte_hex(e->a[0], e->a[1], e->a[2], e->a[3]); break;
		case E_CAR: crs_c_car(e->a[0], e->a[1], e->a[2]); break;
		case E_EFFACE: crs_c_texte_efface(); break;
		}
}

bool cd_image(void)
{
	if (!calcul)
	{
		MANETTE = JOY_readJoypad(JOY_1);
		ADAPT = adapte();
		ordre(C_CALCUL);
		calcul = TRUE;
	}
	if (P16(0xA12020) != der) crs_cd_etat[2]++;
	if (!attend(0xA12020, 120)) return FALSE;
	/* l'image calculée arrive dans la banque d'ici, la suivante commence là-bas */
	MANETTE = JOY_readJoypad(JOY_1);
	ADAPT = adapte();
	ordre(C_IMAGE);
	if (!attend(0xA12022, 60)) return FALSE;
	const CdZone *z = Z;
	if (z->fini) return FALSE;
	crs_cd_etat[0] = z->duree;
	crs_cd_etat[1] += z->perdus;
	cd_copie4(crs_ram + CDG1_OFF, z->g1, CDG1_N);
	cd_copie4(crs_ram + CDG2_OFF, z->g2, CDG2_N);
	cd_copie4(crs_ram + CDG3_OFF, z->g3, CDG3_N);
	if (CRS_W(CRS_OFF_X68(0x4a11a))) cd_copie4(crs_ram + CDPAL_OFF, z->pal, CDPAL_N);
	/* demandes de sprites, lues sur place */
	crs_l_spr = (CrsSprite *)(BANQUE_CD + CDZ_SPR);   crs_spr_ptr = crs_l_spr + z->nSpr;
	crs_l_obj = (CrsObjet *)(BANQUE_CD + CDZ_OBJ);    crs_obj_ptr = crs_l_obj + z->nObj;
	crs_l_spre = (CrsSprite *)(BANQUE_CD + CDZ_SPRE); crs_spre_ptr = crs_l_spre + z->nSprE;
	crs_l_obje = (CrsObjet *)(BANQUE_CD + CDZ_OBJE);  crs_obje_ptr = crs_l_obje + z->nObjE;
	crs_l_sprt = (CrsSprite *)(BANQUE_CD + CDZ_SPRT); crs_sprt_ptr = crs_l_sprt + z->nSprT;
	crs_l_ch = (CrsCh *)(BANQUE_CD + CDZ_CH);         crs_ch_ptr = crs_l_ch + z->nCh;
	crs_nb_obj_vaisseau = z->nV;
	crs_prep = crs_sans_prep ? NULL : (CdPrep *)(BANQUE_CD + CDZ_PREP);
	evenements();
	return TRUE;
}
