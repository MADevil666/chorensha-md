/*
	Musiques et bruitages : remplace le pilote MCDRV (musique MDX) et l'ADPCM du X68000 (IOCS ADPCMOUT),
	appelés par le code d'origine à travers les talons de crs.c. Pilote Mega Drive : XGM2 de SGDK
	(musique FM + PSG, 3 voies PCM pour les bruitages). Tables générées par tools/sons_md.py.

	Bruitages, comme l'original (F_0034ae, F_003500, F_003576) :
	  - « demande » : retenue si sa priorité (PR de SZ2_PCM.CNF) est au moins celle de la demande en attente ;
	    jouée en fin d'image (son_image) ;
	  - « direct » : jouée tout de suite.
	Le X68000 n'a qu'une voie ADPCM (un son en coupe un autre de priorité inférieure ou égale) ; XGM2 en
	mélange 3, avec sa propre priorité (0..15, dérivée de PR) : un nouveau son prend une voie libre, sinon
	celle du son le moins prioritaire.
*/
#include <genesis.h>
#include "son.h"
#include "sons_table.h"
#include "crs/crs.h"

#define SON_VOLUME_MUSIQUE  80     /* % */

/* contrôle (lu sous MAME) : dernière musique demandée, nombre de bruitages joués */
u16 son_derniere_musique __attribute__((used)) = 0xFFFF;
u32 son_nb_bruitages __attribute__((used));

void son_musique(u16 n)
{
	son_derniere_musique = n;
	crs_plan_musique(n);                              /* musique d'un boss sur le plan A : il est préparé */
	if (crs_options.muet_bgm) return;                 /* MUTE BGM (configure) */
	if (n < 0x40 && bgm_table[n])
	{
		XGM2_play(bgm_table[n]);
		/* musique un peu en retrait : les bruitages (DAC 8 bits) passeraient sinon sous la FM */
		XGM2_setFMVolume(SON_VOLUME_MUSIQUE);
		XGM2_setPSGVolume(SON_VOLUME_MUSIQUE);
	}
}

void son_musique_stop(void) { XGM2_stop(); }
void son_musique_fondu(void) { XGM2_fadeOutAndStop(90); }

/* priorité XGM2 (0..15) : celle de SZ2_PCM.CNF / 8, sauf le tir du vaisseau (joué en continu) qui passe après
   tout le reste : il ne prend jamais la voie d'une explosion ou d'un bonus */
static u16 prioriteXgm(u16 n)
{
	if (n == 0x20 || n == 0x21) return 0;
	u16 p = se_table[n].priorite >> 3;
	return p > 15 ? 15 : (p ? p : 1);
}

void son_direct(u16 n)
{
	if (n > 0xFF || !se_table[n].ech || crs_options.muet_se) return;   /* MUTE SE (configure) */
	const Bruitage *b = &se_table[n];
	son_nb_bruitages++;
	XGM2_playPCMEx(b->ech, b->taille, SOUND_PCM_CH_AUTO, prioriteXgm(n), FALSE, FALSE);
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
	XGM2_stop();
	for (u16 c = SOUND_PCM_CH1; c <= SOUND_PCM_CH3; c++) XGM2_stopPCM(c);
}
