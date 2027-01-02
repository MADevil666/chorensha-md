/*
	Exécution du code d'origine de SZ2.X relogé (voir tools/recomp/relogeur.py).
	crs_ram contient les variables d'origine utilisées par le code repris ; leur position est dans
	crs_carte.h (généré). Les sprites demandés par le code d'origine arrivent dans deux tampons.
*/
#ifndef CRS_H
#define CRS_H

#include <genesis.h>
#include "crs_carte.h"

/* décalage dans crs_ram d'une variable d'origine du groupe D_04a0a4 .. D_04b53e (repéré par hi_score, D_04a0a6 :
   la disposition de crs_ram change quand le relogeur place d'autres variables) */
#define CRS_OFF_X68(a)  (CRS_OFF_hi_score + ((a) - 0x4a0a6))

extern u8 crs_ram[];
extern const u8 crs_texte[];

#define CRS_W(off)      (*(volatile s16 *)(crs_ram + (off)))
#define CRS_L(off)      (*(volatile s32 *)(crs_ram + (off)))

/* sprites simples (F_02c9fe, F_02ca2c) : x, y en pixels XSP (écran + 16), motif, attributs */
typedef struct { u16 x, y, motif, attr; } CrsSprite;
/* objets composés (F_02ca5e) : x, y en pixels XSP, numéro d'objet (table REF), attributs */
typedef struct { s16 x, y; u16 numero, attr; } CrsObjet;

#define CRS_SPR_MAX     256
#define CRS_OBJ_MAX     128
extern CrsSprite crs_spr_tampon[];
extern CrsObjet crs_obj_tampon[];
extern CrsSprite *crs_spr_ptr;
void crs_spr_mode_sh(bool sh);           /* priorité des sprites (table crs_spr_attr) et liens rognés */
extern bool crs_spr_sh;                 /* shadow/highlight actif : sprites prioritaires, rognés au bord du HUD */
extern CrsObjet *crs_obj_ptr;
/* effets (impacts, débris, explosions, bombe : talons filtrés) : affichés en dernier */
#define CRS_SPRE_MAX    128
#define CRS_OBJE_MAX    64
extern CrsSprite crs_spre_tampon[];
extern CrsObjet crs_obje_tampon[];
u16  crs_nb_sprites_e(void);
u16  crs_nb_objets_e(void);
/* tirs du vaisseau : groupe à part, entre le jeu et les effets */
#define CRS_SPRT_MAX    64
extern CrsSprite crs_sprt_tampon[];
u16  crs_nb_sprites_t(void);
/* chaînes (tourelles du stage 5, talons crs_t_chaine_N) : indice dans crs_spr_tampon de la première pièce écrite
   après le talon, type << 8 | angle, centre en pixels XSP ; affichées pré-composées si possible (crs_spr.c,
   tools/precompose_md.py) */
typedef struct { u16 idx, ta; s16 x, y; } CrsCh;
#define CRS_CH_MAX      16
extern CrsCh crs_ch_tampon[];
extern CrsCh *crs_ch_ptr;

/* tampons lus par l'affichage : ceux d'ici ou, avec un Mega-CD, ceux que son processeur a remplis (cd.c) */
extern CrsSprite *crs_l_spr, *crs_l_spre, *crs_l_sprt;
extern CrsObjet *crs_l_obj, *crs_l_obje;
extern CrsCh *crs_l_ch;
extern CrsSprite *crs_spre_ptr, *crs_sprt_ptr;
extern CrsObjet *crs_obje_ptr;
extern u16 crs_auto;                    /* tests : pilote automatique (crs.c) */
/* couche texte (texte.c), appelée par les talons */
u32 crs_c_texte_ch(u32 x, u32 y, u32 s);
u32 crs_c_texte_dec(u32 x, u32 y, u32 v, u32 n);
u32 crs_c_texte_hex(u32 x, u32 y, u32 v, u32 n);
u32 crs_c_car(u32 x, u32 y, u32 c);
u32 crs_c_texte_efface(void);

extern u16 crs_inconnu_nombre;
extern u32 crs_inconnu_retour;

/* début de partie : état relevé + initialisations de boucle_jeu, comme l'écran titre d'origine (L_003f5c) :
   démonstration (replay), START (niveau 1) ou CONTINUE (point de reprise : niveau atteint à la partie
   précédente, ou STAGE du menu caché), avec les réglages de crs_options */
enum { CRS_DEMO, CRS_START, CRS_CONTINUE };
void crs_partie(u16 mode);
void crs_fin_partie(void);      /* fin d'une partie à la manette : point de reprise (D_04a0ea -> D_04a0dc) */
void crs_tampons_vides(void);
/* effets : 0 = d'origine, 1 = allégés, 2 = minimum (crs_filtre, crs_talons.s) ; puissance : niveau de tir de départ */
/* minimum : aussi un tir ennemi sur trois et une explosion de boss sur trois en moins (crs_moins, crs.c) */
enum { CRS_EFFETS_ORIGINE, CRS_EFFETS_LEGERS, CRS_EFFETS_MINIMUM, CRS_EFFETS_AUTO, CRS_EFFETS_NB };
void crs_spr_pal_vraie(u16 pal, const u8 *conv);    /* conv : couleurs de PAL3 rangées autrement (boss du stage 7), ou NULL */        /* crs_spr.c : palette X68000 affichée avec ses vraies couleurs (PAL3) ; 16 : aucune */
extern u16 crs_adapt, crs_adapt_leger;   /* AUTO : effets complets, allégés à leur naissance quand l'écran est chargé */
typedef struct {
	u16 muteki;             /* MUTEKI (cfg_muteki) : invincibilité */
	u16 vitesse;            /* JK_SPEED (cfg_jk_speed) : vitesse du vaisseau */
	u16 puissance;          /* Mega Drive : niveau de tir au départ (test) */
	u16 effets;             /* Mega Drive : FULL / LIGHT / MIN / AUTO */
	u16 niveau_jeu;         /* GAME LEVEL (D_04a0f8) : 0 normal, 1 impossible (deuxième tour) */
	u16 boutons;            /* D_04a10c : 1 = tir et bombe inversés */
	u16 muet_se, muet_bgm;  /* MUTE SE (D_04a116), MUTE BGM (D_04a118) */
	u16 td;                 /* TD_SPEED (cfg_td_speed) */
	u16 boss_seul;          /* BOSS_ONLY (cfg_boss_only) */
	u16 suite[7];           /* D_04a0dc : score (2 mots), niveau (cfg_stage), tour, BOSS_ONLY, TD_SPEED, JK_SPEED */
	u16 plan_boss;          /* Mega Drive : boss final sur le plan A (crs_plan.c) */
	u16 tourelles;          /* Mega Drive : tourelles du stage 5 pré-composées (crs_spr.c) : moins de clignotement,
	                           ~5 % plus lent. Lu aussi par crs_talons.s (crs_options+36) */
	u16 ombre;              /* Mega Drive : décor en shadow/highlight (couleurs sombres proches de l'original, decor.c) */
} CrsOptions;
void crs_effets(u16 niveau);
extern CrsOptions crs_options;
bool crs_image(void);           /* une image de logique ; FALSE quand la partie est finie */
u16  crs_nb_sprites(void);
u16  crs_nb_objets(void);
/* objets composés demandés avant objets_execute (vaisseau du joueur) : affichés en premier */
extern u16 crs_nb_obj_vaisseau;

/* affichage des sprites (crs_spr.c) : cache de motifs dans les tuiles [premiere, derniere[ */
void crs_spr_blanc(u16 d);               /* fondu des sprites vers le blanc, 0 (couleurs normales) à 512 */
void crs_spr_init(u16 premiereTuile, u16 derniereTuile);
void crs_spr_affiche(void);
u16  crs_spr_reserve(void);     /* emplacement de 4 tuiles du cache pour autre chose (texte.c) ; 0 si aucun */
void crs_spr_garde(u16 tuile);  /* à chaque image, pour le garder */
void crs_plan_raz(void);        /* plan A rendu au décor (crs_plan.c) */
void crs_plan_efface(bool toutDeSuite);
extern const VDPSprite *crs_spr_supp;  /* sprites Mega Drive ajoutés tels quels en tête de table (logo du titre) */
extern u16 crs_spr_nsupp;
u16  crs_spr_emprunte(u16 n);   /* n emplacements de 4 tuiles pris à la fin du cache : première tuile (0 : impossible) */
void crs_spr_rend(void);
void crs_plan_musique(u16 n);   /* musique demandée : celle d'un boss sur le plan A le prépare (crs_plan.c) */

/* mesure du temps en lignes vidéo (relevée sous MAME par tools/mame/profil_md.lua) */
extern u32 crs_profil[8];
extern volatile u16 crs_profil_actif;
u32 crs_maintenant(void);
bool crs_envoi_en_attente(void);
void crs_attend_envoi(void);    /* l'image prête a été envoyée au VDP (main.c : avance de la logique) */
extern bool crs_mode_jeu;
void crs_profil_cumul(void);

#endif
