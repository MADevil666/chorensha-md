/*
	Musiques et bruitages : remplace le pilote MCDRV (musique MDX) et l'ADPCM du X68000 (IOCS ADPCMOUT),
	appelés par le code d'origine à travers les talons de crs.c. Pilote Mega Drive : XGM2 de SGDK
	(musique FM + PSG, 3 voies PCM pour les bruitages). Tables générées par tools/sons_md.py.

	Bruitages, comme l'original (F_0034ae, F_003500, F_003576) :
	  - « demande » : retenue si sa priorité (PR de SZ2_PCM.CNF) est au moins celle de la demande en attente ;
	    jouée en fin d'image (son_image) ;
	  - « direct » : jouée tout de suite.
	Le X68000 n'a qu'une voie ADPCM (un son en coupe un autre de priorité inférieure ou égale) ; XGM2 en
	mélange 3, mais on n'en prend que 2 (VOIES) : avec la troisième, le Z80 n'a plus le temps de tout faire et
	saute des images de musique (mesuré au stage 4 : musique 7 % plus lente par moments, 1,3 % avec 2 voies,
	0 % sans bruitage). Un nouveau son prend une voie libre, sinon celle du son le moins prioritaire (priorité
	0..15, dérivée de PR), s'il l'est au moins autant. Fin d'un son estimée ici (taille / 222 octets par image,
	13,3 kHz), pour ne pas interroger le Z80.
*/
#include <genesis.h>
#include "son.h"
#include "sons_table.h"
#include "crs/crs.h"

#define SON_VOLUME_MUSIQUE  80     /* % */

/* contrôle (lu sous MAME) : dernière musique demandée, nombre de bruitages joués */
u16 son_derniere_musique __attribute__((used)) = 0xFFFF;
u32 son_nb_bruitages __attribute__((used));

/* Un fondu en cours (XGM2_fadeOutAndStop) continue même si une autre musique est lancée : il la baisserait puis
   l'arrêterait (table des scores quittée, puis CONTINUE ou START en moins de 90 images : stage sans musique).
   SGDK n'a pas de fonction pour l'annuler : on retire sa tâche du retour de trame. */
extern vu16 VBlankProcess;              /* SGDK (sys.c) */
static void annule_fondu(void)
{
	SYS_disableInts();
	VBlankProcess &= ~PROCESS_XGM2_FADE_TASK;
	SYS_enableInts();
}

void son_musique(u16 n)
{
	son_derniere_musique = n;
	crs_plan_musique(n);                              /* musique d'un boss sur le plan A : il est préparé */
	if (crs_options.muet_bgm) return;                 /* MUTE BGM (configure) */
	if (n < 0x40 && bgm_table[n])
	{
		annule_fondu();
		XGM2_play(bgm_table[n]);
		/* musique un peu en retrait : les bruitages (DAC 8 bits) passeraient sinon sous la FM */
		XGM2_setFMVolume(SON_VOLUME_MUSIQUE);
		XGM2_setPSGVolume(SON_VOLUME_MUSIQUE);
	}
}

void son_musique_stop(void) { annule_fondu(); XGM2_stop(); }
void son_musique_fondu(void) { XGM2_fadeOutAndStop(90); }

/* priorité XGM2 (0..15) : celle de SZ2_PCM.CNF / 8, sauf le tir du vaisseau (joué en continu) qui passe après
   tout le reste : il ne prend jamais la voie d'une explosion ou d'un bonus */
static u16 prioriteXgm(u16 n)
{
	if (n == 0x20 || n == 0x21) return 0;
	u16 p = se_table[n].priorite >> 3;
	return p > 15 ? 15 : (p ? p : 1);
}

#define VOIES 2
static u32 voieFin[VOIES];
static u8 voiePrio[VOIES];

void son_direct(u16 n)
{
	if (n > 0xFF || !se_table[n].ech || crs_options.muet_se) return;   /* MUTE SE (configure) */
	const Bruitage *b = &se_table[n];
	son_nb_bruitages++;
	u16 p = prioriteXgm(n), c = 0;
	u32 t = vtimer;
	for (u16 i = 0; i < VOIES; i++)
	{
		if (t >= voieFin[i]) { c = i; goto libre; }
		if (voiePrio[i] < voiePrio[c]) c = i;
	}
	if (p < voiePrio[c]) return;
libre:
	voieFin[c] = t + b->taille / 222 + 1;
	voiePrio[c] = p;
	XGM2_playPCMEx(b->ech, b->taille, SOUND_PCM_CH1 + c, p, FALSE, FALSE);
}

/* F_0034ae : l'original (une seule voie ADPCM) ne garde, pour l'image, que la demande la plus prioritaire : le tir
   du vaisseau ($40) faisait ainsi disparaître la plupart des explosions ($30..$3C). La Mega Drive a 3 voies PCM :
   on garde jusqu'à 3 demandes différentes par image (les plus prioritaires) */
#define MAX_DEMANDES 3
static u16 demandes[MAX_DEMANDES], nDemandes;

void son_demande(u16 n)
{
	if (n > 0xFF || !se_table[n].ech) return;
	for (u16 i = 0; i < nDemandes; i++) if (demandes[i] == n) return;
	if (nDemandes < MAX_DEMANDES) { demandes[nDemandes++] = n; return; }
	u16 m = 0;
	for (u16 i = 1; i < MAX_DEMANDES; i++) if (prioriteXgm(demandes[i]) < prioriteXgm(demandes[m])) m = i;
	if (prioriteXgm(n) > prioriteXgm(demandes[m])) demandes[m] = n;
}

void son_image(void)
{
	/* les moins prioritaires d'abord : les suivants passent devant s'il faut prendre une voie */
	for (u16 i = 0; i < nDemandes; i++)
		for (u16 j = i + 1; j < nDemandes; j++)
			if (prioriteXgm(demandes[j]) < prioriteXgm(demandes[i])) { u16 t = demandes[i]; demandes[i] = demandes[j]; demandes[j] = t; }
	for (u16 i = 0; i < nDemandes; i++) son_direct(demandes[i]);
	nDemandes = 0;
}
void son_raz(void)
{
	nDemandes = 0;
	son_musique_stop();
	for (u16 c = SOUND_PCM_CH1; c <= SOUND_PCM_CH3; c++) XGM2_stopPCM(c);
	for (u16 i = 0; i < VOIES; i++) voieFin[i] = 0;
}
