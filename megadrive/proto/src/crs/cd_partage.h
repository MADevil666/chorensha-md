/*
	Échanges entre les deux processeurs quand un Mega-CD est là (cd.c sur le principal, sub/sub.c sur l'autre).
	Mémoire d'échange (« word RAM ») en mode 1M : deux banques de 128 Ko, une chacun, échangées par le deuxième
	processeur au début de chaque ordre C_IMAGE. Il y écrit directement les demandes de sprites (mêmes tampons que
	crs.c) ; le principal les lit sur place pendant que l'image suivante se calcule dans l'autre banque.
*/
#ifndef CD_PARTAGE_H
#define CD_PARTAGE_H
#include "crs.h"

enum { C_RIEN, C_PARTIE, C_CALCUL, C_IMAGE, C_ECHANGE };       /* début de partie ; première image ; échange puis image suivante */

/* début de la banque : tampons de sprites (sub.ld donne les mêmes positions à ceux de crs.c) */
#define CDZ_SPR         0x0000
#define CDZ_OBJ         0x0810
#define CDZ_SPRE        0x0C20
#define CDZ_OBJE        0x1030
#define CDZ_SPRT        0x1240
#define CDZ_CH          0x1450
#define CDZ_ZONE        0x1800

/* groupes de variables d'origine relus par le principal (decor.c, hud.c, crs_fin_partie), tels qu'ils sont juste avant
   le décor de l'image : decor_image() y est refait à l'identique des deux côtés */
#define CDG1_OFF        CRS_OFF_X68(0x4a0a4)            /* score, stage, fin de partie, drapeau de la palette */
#define CDG1_N          (0x4a11c - 0x4a0a4)
#define CDG2_OFF        (CRS_OFF_decor_cible0 - 12)     /* D_05931e : décor, bombes, vaisseaux */
#define CDG2_N          0x80
#define CDG3_OFF        CRS_OFF_decor_curseur0          /* D_09025e, D_090462.. : curseurs et boucles du décor */
#define CDG3_N          (CRS_OFF_puissance - CRS_OFF_decor_curseur0)
#define CDPAL_OFF       CRS_OFF_X68(0x4a11c)            /* palette du décor, si son drapeau est levé */
#define CDPAL_N         0x200

/* appels de la logique au son et au texte, refaits dans l'ordre par le principal */
enum { E_PCM, E_PCM_DIRECT, E_MUSIQUE, E_MUSIQUE_STOP, E_MUSIQUE_FONDU, E_CH, E_DEC, E_HEX, E_CAR, E_EFFACE };
typedef struct { u16 code, texte; u32 a[4]; } CdEvt;    /* E_CH : texte = position de la chaîne dans textes */
#define CD_EVT_MAX      96
#define CD_TEXTES_MAX   2048

typedef struct {
	/* C_PARTIE : du principal vers l'autre */
	CrsOptions options;
	s32 hi_score;
	u16 mode, automatique;
	/* résultats d'une image */
	u16 table_ch;                                       /* C_PARTIE : adresse / 8 des chaînes (crs_pre_ch puis crs_pre_chp), 0 : non */
	u16 fini, nV, nSpr, nObj, nSprE, nObjE, nSprT, nCh, nEvt, nTextes;
	u16 perdus;                                         /* appels qui n'ont pas tenu (contrôle) */
	u16 duree;                                          /* calcul de l'image, en 1/32552 s */
	u32 g1[CDG1_N / 4], g2[CDG2_N / 4], g3[CDG3_N / 4], pal[CDPAL_N / 4];
	CdEvt evt[CD_EVT_MAX];
	char textes[CD_TEXTES_MAX];
} CdZone;
_Static_assert(CDG1_N % 4 == 0 && CDG3_N % 4 == 0, "copie par mots longs");
_Static_assert(CDZ_ZONE + sizeof(CdZone) <= 0x20000, "banque d'échange trop petite");

/* sprites préparés par le deuxième processeur (sub/prep.s, lus par crs_spr_a.s) : 5 mots par sprite simple ; objets : place
   de leurs pièces dans flux ; chaînes reconnues (ch_affiche) : n premières pièces depuis idx */
typedef struct { u16 k, ta, pal; s16 x, y; u16 idx, n; } CdCh;
typedef struct {
	u16 spr[CRS_SPR_MAX + 1][5], spre[CRS_SPRE_MAX + 1][5], sprt[CRS_SPRT_MAX + 1][5];
	u16 objp[CRS_OBJ_MAX + 2], objep[CRS_OBJE_MAX + 2];
	u16 nChaines;
	CdCh ch[CRS_CH_MAX];
	u16 flux[4060];
	u16 vide;                                           /* $FFFF : objet sans pièce (crs_spr.c) */
} CdPrep;
#define CDZ_PREP        0x3400
/* tables données au démarrage par le principal (cd_tables) : pièces des objets, à la suite de sub_reloc puis dans chaque
   banque d'échange ; petites tables entre les variables et le programme */
#define CDZ_PIECES      0x6800
#define CDZ_FIN         0x20000
#define CDM_PRG_FIN     0x7E000
#define CDM_REF         0xA000          /* u32 [objet] : nombre de pièces << 24 | adresse */
#define CDM_REF_N       2968
#define CDM_REDUIT      0xD000          /* u16 [2048], puis 4 mots longs par motif réduit */
#define CDM_REDUIT_FIN  0xFC00
#define CDM_PIECES_MAX  48              /* objets plus gros : décomposés par le principal */
_Static_assert(CDM_REF + CDM_REF_N * 4 <= CDM_REDUIT, "table des objets");
_Static_assert(CDZ_ZONE + sizeof(CdZone) <= CDZ_PREP && CDZ_PREP + sizeof(CdPrep) <= CDZ_PIECES, "banque d'échange");

static inline void cd_copie4(void *d, const void *s, u16 octets)
{
	u32 *a = d;
	const u32 *b = s;
	for (u16 n = octets >> 4; n; n--) { *a++ = *b++; *a++ = *b++; *a++ = *b++; *a++ = *b++; }
	for (u16 n = (octets >> 2) & 3; n; n--) *a++ = *b++;
}
#endif
