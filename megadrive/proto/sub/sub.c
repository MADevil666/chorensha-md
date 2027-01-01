/*
	Programme du deuxième 68000 du Mega-CD : la logique du jeu (code d'origine relogé, crs.c, crs_talons.s compilés avec
	SUB). Aucun appel au BIOS. Le son, le texte, l'affichage et la manette restent au principal (src/crs/cd.c).
*/
#include "../src/crs/cd_partage.h"
#include "../src/crs/sub_adr.h"
#include "../src/decor.h"
#include "../src/son.h"
#include "../src/texte.h"
#include "../src/score.h"
#include "sub.h"

#define P8(a)           (*(vu8 *)(a))
#define P16(a)          (*(vu16 *)(a))
#define ORDRE           P16(0xFFFF8010)
#define MANETTE         P16(0xFFFF8012)
#define ADAPT           P16(0xFFFF8014)
#define FAIT            P16(0xFFFF8020)
#define PRIS            P16(0xFFFF8022)
#define VIE             P16(0xFFFF802C)
#define VOYANTS         P8(0xFFFF8000)          /* façade du Mega-CD : bit 1 = READY, bit 0 = ACCESS ; octet seul : l'autre remet le lecteur à zéro */
#define CHRONO          P16(0xFFFF800C)         /* 30,72 microsecondes, 12 bits */
#define Z               ((CdZone *)(0xC0000 + CDZ_ZONE))

u16 sub_joy;
u16 crs_adapt_ne[2];                          /* mesure (crs_talons.s) */
static u16 banque, nEvt, nTextes, perdus;
static bool note;                               /* appels au son et au texte à transmettre */
static s32 hiScore;
static const u16 *tableCh;

/* bibliothèque C (gcc, crs.c) */
void memcpy(void *a, const void *b, u16 n)
{
	u8 *d = a;
	const u8 *s = b;
	if (!(((u32)a | (u32)b) & 1))
	{
		for (; n >= 4; n -= 4) { *(u32 *)d = *(const u32 *)s; d += 4; s += 4; }
	}
	for (; n; n--) *d++ = *s++;
}
void memset(void *a, u8 v, u16 n) { u8 *d = a; for (; n; n--) *d++ = v; }

static void echange(void)
{
	banque ^= 1;
	P8(0xFFFF8003) = 4 | banque;
	while ((P8(0xFFFF8003) & 5) != (4 | banque)) ;
}

/* adresses du code d'origine, copié de la ROM où il est relogé pour le principal (relogeur.py, reloge_sub) */
static void reloge(void)
{
	const u8 *p = (const u8 *)SUB_SUB_RELOC;
	const u32 *base = (const u32 *)p;
	const u32 ecart[3] = { SUB_CRS_TEXTE - base[0], SUB_CRS_DONNEES - base[1], (u32)crs_ram - base[2] };
	p += 12;
	for (u16 t; (t = *p++); )
	{
		u32 v = 0, a = SUB_CRS_TEXTE - 2;
		if (t == 4) { v = ((u32)p[0] << 24) | ((u32)p[1] << 16) | (p[2] << 8) | p[3]; p += 4; }
		for (u16 e; (e = *p++); )
		{
			if (e < 255) a += e << 1;
			else { a += (((u32)p[0] << 16) | ((u32)p[1] << 8) | p[2]) << 1; p += 3; }
			if (t == 4) *(u32 *)a = v;
			else *(u32 *)a += ecart[t - 1];
		}
	}
}

/* ------------------------------------------------------------------ appels refaits par le principal */
static u32 evt(u16 code, u32 a, u32 b, u32 c, u32 d)
{
	if (!note) return 0;
	if (nEvt >= CD_EVT_MAX) { perdus++; return 0; }
	CdEvt *e = &Z->evt[nEvt++];
	e->code = code;
	e->a[0] = a; e->a[1] = b; e->a[2] = c; e->a[3] = d;
	return 0;
}
void son_demande(u16 n) { evt(E_PCM, n, 0, 0, 0); }
void son_direct(u16 n) { evt(E_PCM_DIRECT, n, 0, 0, 0); }
void son_musique(u16 n) { evt(E_MUSIQUE, n, 0, 0, 0); }
void son_musique_stop(void) { evt(E_MUSIQUE_STOP, 0, 0, 0, 0); }
void son_musique_fondu(void) { evt(E_MUSIQUE_FONDU, 0, 0, 0, 0); }
__attribute__((used)) u32 crs_c_texte_ch(u32 x, u32 y, u32 s)
{
	if (!note) return 0;
	const char *p = (const char *)s;
	u16 d = nTextes;
	if (nEvt >= CD_EVT_MAX) { perdus++; return 0; }
	do
	{
		if (nTextes >= CD_TEXTES_MAX - 1) { perdus++; Z->textes[nTextes++] = 0; break; }
		Z->textes[nTextes++] = *p;
	} while (*p++);
	Z->evt[nEvt].texte = d;
	return evt(E_CH, x, y, 0, 0);
}
__attribute__((used)) u32 crs_c_texte_dec(u32 x, u32 y, u32 v, u32 n) { return evt(E_DEC, x, y, v, n); }
__attribute__((used)) u32 crs_c_texte_hex(u32 x, u32 y, u32 v, u32 n) { return evt(E_HEX, x, y, v, n); }
__attribute__((used)) u32 crs_c_car(u32 x, u32 y, u32 c) { return evt(E_CAR, x, y, c, 0); }
__attribute__((used)) u32 crs_c_texte_efface(void) { return evt(E_EFFACE, 0, 0, 0, 0); }

/* faits par le principal seul */
void son_raz(void) {}
void son_image(void) {}
void texte_efface(void) {}
void crs_plan_raz(void) {}
void decor_remplit(void) {}
u32 score_meilleur(void) { return hiScore; }

/* ------------------------------------------------------------------ décor : les variables seulement */
#include "../src/decor_moteur.h"
static inline void dessine_bloc(u16 i, u16 col, u16 tranche, s16 rang) { (void)i; (void)col; (void)tranche; (void)rang; }
#define DECOR_COUCHE
#include "../src/decor_moteur.h"
void decor_image(void)
{
	couche_image(0);
	couche_image(1);
}

/* ------------------------------------------------------------------ voyants du Mega-CD */
/* Allumés tant que le jeu se sert du Mega-CD ; ils clignotent une seconde (54 images, 3 + 3) : ACCESS quand le vaisseau
   est touché (détruit, ou bouclier perdu), READY quand un boss, un mini-boss ou une de leurs phases est détruit (crs_talons.s, crs_t_boss_detruit). */
#define TOUCHE_MORT     CRS_W(CRS_OFF_bombes + 0x59398 - 0x59394)     /* 0, puis compte la destruction du vaisseau */
#define TOUCHE_BOUCLIER CRS_W(CRS_OFF_bombes + 0x5938e - 0x59394)
#define CLIGNOTE        54
u16 sub_boss_detruit;
u16 sub_voyants;                                /* valeur envoyée, pour tools/gpgx/voyants.py */
static u16 eclAcces, eclPret;
static void voyants(u16 v) { sub_voyants = v; VOYANTS = v; }
static void voyants_image(s16 mort, s16 bouclier)
{
	u16 v = 3;
	if ((TOUCHE_MORT && !mort) || TOUCHE_BOUCLIER < bouclier) eclAcces = CLIGNOTE;
	if (sub_boss_detruit) { sub_boss_detruit = 0; eclPret = CLIGNOTE; }
	if (eclAcces && --eclAcces % 6 > 2) v &= ~1;
	if (eclPret && --eclPret % 6 > 2) v &= ~2;
	if (v != sub_voyants) voyants(v);
}

/* ------------------------------------------------------------------ une image */
void sub_resultats(void)
{
	CdZone *z = Z;
	cd_copie4(z->g1, crs_ram + CDG1_OFF, CDG1_N);
	cd_copie4(z->g2, crs_ram + CDG2_OFF, CDG2_N);
	cd_copie4(z->g3, crs_ram + CDG3_OFF, CDG3_N);
	if (CRS_W(CRS_OFF_X68(0x4a11a)))
	{
		CRS_W(CRS_OFF_X68(0x4a11a)) = 0;        /* baissé par le principal quand il l'affiche (decor_affiche) */
		cd_copie4(z->pal, crs_ram + CDPAL_OFF, CDPAL_N);
	}
}
/* sprites de l'image préparés pour le principal (prep.s) */
u16 *prep_obj(const CrsObjet *o, u16 n, u16 *place, u16 *flux, u16 *fin, u16 *debut);
void prep_spr(const CrsSprite *s, u16 n, u16 (*sortie)[5]);
static const u8 chN[2] = { 5, 7 };                      /* = crs_pre_ch_n (vérifié par cd.c) */
typedef struct { s8 dx, dy; u16 motif; } ChP;
static void chaines(CdPrep *q)
{
	/* comme ch_affiche (crs_spr.c), jusqu'au choix de la variante */
	const CrsSprite *e = crs_spr_ptr;
	CdCh *r = q->ch;
	for (const CrsCh *c = crs_ch_tampon; c < crs_ch_ptr; c++)
	{
		s16 cx = c->x, cy = c->y;
		if ((u16)(cx + 48) >= 272 + 96 || (u16)(cy + 48) >= 272 + 96) continue;
		u16 ta = c->ta, k = tableCh[ta];
		if (k == 0xFFFF) continue;
		const CrsSprite *s0 = crs_spr_tampon + c->idx, *s = s0;
		if (s >= e) continue;
		u16 at = s->attr, j;
		const ChP *p = (const ChP *)(tableCh + 512) + (ta << 3);
		for (j = chN[ta >> 8]; j; j--, p++)
		{
			u16 x = cx + p->dx, y = cy + p->dy;
			if (s < e && s->x == x && s->motif == p->motif && ((s->y ^ y) & 0x3FF) == 0 && s->attr == at) s++;
			else if (x < 272 && y < 272) break;
		}
		if (j || s == s0) continue;
		r->k = k; r->ta = ta; r->pal = (at >> 8) & 15; r->x = cx; r->y = cy; r->idx = c->idx; r->n = s - s0;
		r++;
	}
	q->nChaines = r - q->ch;
}
/* EFFECTS AUTO : quand l'image demande plus de 80 sprites, tous les effets sont éclaircis (un morceau sur 3, 5 ou 7, comme
   LIGHT) jusqu'à ce qu'ils passent, au lieu d'être coupés tour à tour (clignotement). Le niveau est gardé TASSE_CALME
   images : pas d'aller et retour d'une image à l'autre. */
#define TASSE_CALME     8
/* image d'avant, vue par le principal : sprites de texte, sprites hors effets (avec les très gros objets, qu'il décompose
   lui-même) ; tests : ne rien éclaircir */
static u16 texteN, prisN, sansTasse;
static u16 tasse, tasseCalme, numeros[CRS_OBJE_MAX + 2];
static u16 compte_spr(const u16 (*s)[5], u16 n)
{
	u16 v = 0;
	for (; n; n--, s++) if ((*s)[0] != 0xFFFF) v++;
	return v;
}
static u16 compte_obj(const CdPrep *q, const u16 *place, u16 n)
{
	u16 v = 0;
	for (; n; n--)
	{
		u16 p = *place++;
		if (p == 0xFFFF) continue;
		for (const u16 *f = q->flux + (p >> 1); *f != 0xFFFF; v++)
			f += !(*f & 0x8000) ? 5 : *f == 0x8001 ? 6 : *f == 0x8002 ? 9 : 11;
	}
	return v;
}
static void tasse_effets(CdPrep *q, const CdZone *z, u16 *f, u16 *fin)
{
	u16 n = z->nObjE, v = texteN + compte_obj(q, q->objp, z->nObj) + compte_spr(q->spr, z->nSpr) + compte_spr(q->sprt, z->nSprT)
		+ compte_spr(q->spre, z->nSprE), garde = tasse, niveau = 0;
	for (u16 i = 0; i < q->nChaines; i++) v -= q->ch[i].n - 2;      /* regroupées en 2 sprites environ */
	if (v < prisN) v = prisN;
	if (n && v + compte_obj(q, q->objep, n) > 80)
	{
		if (!garde) garde = 1;
		niveau = 1;
	}
	if (garde)
	{
		for (u16 i = 0; i < n; i++) numeros[i] = crs_obje_tampon[i].numero;
		for (u16 k = garde; ; k++)
		{
			for (u16 i = 0; i < n; i++)
			{
				u16 a = numeros[i], m = a & 0x8000 ? (a >> 13) & 3 : 0;
				if ((u16)((a & 0x1FFF) - 104) < 192 - 104) continue;     /* anneaux : entiers, sinon hachés */
				if (m < k - 1) m = k - 1;
				crs_obje_tampon[i].numero = 0x8000 | (m << 13) | (a & 0x1FFF);
			}
			prep_obj(crs_obje_tampon, n, q->objep, f, fin, q->flux);
			if (!niveau) break;
			niveau = k;
			if (k >= 3 || v + compte_obj(q, q->objep, n) <= 80) break;
		}
	}
	if (niveau >= tasse) { tasse = niveau; tasseCalme = TASSE_CALME; }
	else if (!--tasseCalme) { tasse--; tasseCalme = TASSE_CALME; }
}
static void prepare(const CdZone *z)
{
	CdPrep *q = (CdPrep *)(0xC0000 + CDZ_PREP);
	prep_spr(crs_spr_tampon, z->nSpr, q->spr);
	prep_spr(crs_spre_tampon, z->nSprE, q->spre);
	prep_spr(crs_sprt_tampon, z->nSprT, q->sprt);
	u16 *fin = q->flux + sizeof(q->flux) / 2;
	u16 *f = prep_obj(crs_obj_tampon, z->nObj, q->objp, q->flux, fin, q->flux);
	prep_obj(crs_obje_tampon, z->nObjE, q->objep, f, fin, q->flux);
	q->nChaines = 0;
	if (z->nCh && crs_options.tourelles && tableCh) chaines(q);
	if (crs_options.effets == CRS_EFFETS_AUTO && !sansTasse) tasse_effets(q, z, f, fin);
}
static void image(void)
{
	CdZone *z = Z;
	u16 t0 = CHRONO;
	nEvt = nTextes = perdus = 0;
	s16 mort = TOUCHE_MORT, bouclier = TOUCHE_BOUCLIER;
	z->fini = !crs_image();
	voyants_image(mort, bouclier);
	z->nV = crs_nb_obj_vaisseau;
	z->nSpr = crs_spr_ptr - crs_spr_tampon;
	z->nObj = crs_obj_ptr - crs_obj_tampon;
	z->nSprE = crs_spre_ptr - crs_spre_tampon;
	z->nObjE = crs_obje_ptr - crs_obje_tampon;
	z->nSprT = crs_sprt_ptr - crs_sprt_tampon;
	z->nCh = crs_ch_ptr - crs_ch_tampon;
	if (!z->fini) prepare(z);
	z->nEvt = nEvt;
	z->perdus = perdus;
	crs_profil_n++;
	if (crs_mode_jeu)
	{
		/* en jeu, le code d'origine enregistre la manette (replay) : sans effet sur la Mega Drive (ROM) ; ici, ses deux
		   pointeurs sont ramenés au début à chaque image pour ne pas déborder */
		static u8 perdu[16];
		CRS_L(CRS_OFF_replay_boutons) = CRS_L(CRS_OFF_replay_directions) = (s32)(perdu + 8);
	}
	z->duree = (CHRONO - t0) & 0xFFF;
}

void principal(void)
{
	u16 vu = 0, o;
	P8(0xFFFF8003) = 4;
	while ((P8(0xFFFF8003) & 5) != 4) ;
	reloge();
	FAIT = 0;
	PRIS = 0;
	voyants(3);
	VIE = 0x4B4F;
	while (TRUE)
	{
		u16 t = CHRONO;
		do
		{
			o = ORDRE;
			/* plus de 80 ms sans image (pause, CONTINUE) : ne pas rester éteint */
			if (sub_voyants != 3 && ((CHRONO - t) & 0xFFF) > 2600) voyants(3);
		} while (o == vu || o != ORDRE);
		vu = o;
		sub_joy = MANETTE;
		u16 adapt = ADAPT;
		switch (o & 0xFF)
		{
		case C_PARTIE:
			echange();
			crs_options = Z->options;
			hiScore = Z->hi_score;
			crs_auto = Z->automatique;
			tableCh = (const u16 *)((u32)Z->table_ch << 3);
			note = FALSE;
			crs_partie(Z->mode);
			note = TRUE;
			sub_boss_detruit = eclAcces = eclPret = 0;
			voyants(3);
			break;
		case C_ECHANGE:                         /* banques remplies par le principal au démarrage (cd_tables) */
			echange();
			break;
		case C_IMAGE:
			echange();
			PRIS = o;
			/* fall through */
		case C_CALCUL:
			crs_adapt_leger = adapt & 0x8000;
			prisN = adapt & 0x7F;
			texteN = (adapt >> 7) & 15;
			sansTasse = adapt & 0x4000;
			image();
			break;
		}
		FAIT = o;
	}
}
