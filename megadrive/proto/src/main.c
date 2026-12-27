/*
	Cho Ren Sha 68k - prototype Mega Drive
	  - mode H40 (320 x 224) : aire de jeu X68000 de 256 px collée à gauche, HUD dans les 64 px de droite
	    (hud.c). Des 256 lignes du X68000, on montre les lignes 16 à 239 ; en jeu, les bornes du vaisseau sont
	    resserrées (crs.c, crs_mode_jeu) ; la démonstration garde celles d'origine.
	  - logique du jeu : le code 68000 d'origine de SZ2.X, relogé pour la Mega Drive
	    (tools/recomp/relogeur.py) : vaisseau, tirs, ennemis, script du niveau, rang, collisions.
	    La boucle de jeu (boucle_jeu) est reconstituée dans src/crs/crs.c ; vérifiée image par image
	    contre le jeu original sous MAME (tools/compare_objets.py).
	  - sprites : les demandes d'affichage XSP du code d'origine sont converties en sprites Mega Drive
	    (src/crs/crs_spr.c), motifs et tables d'objets d'origine, palettes réduites à 2 lignes
	  - décor : moteur de défilement porté en C (decor.c), piloté par les variables d'origine
	  - démonstration : le replay ETC_DAT/DEMO.REP est lu par le code d'origine
	  - musiques et bruitages d'origine (son.c, tables de tools/sons_md.py), déclenchés par le code d'origine
	  - déroulement, comme l'original : écran titre (menu.c : logo, START / CONTINUE / CONFIGURE / CREDITS) ;
	    sans action, la démonstration, puis retour au titre (Start l'interrompt). En jeu : Start = pause ;
	    game over ou fin du jeu -> table des scores (score.c, saisie du nom, sauvegarde SRAM) -> titre.
*/
#include <genesis.h>
#include "resources.h"
#include "decor.h"
#include "hud.h"
#include "menu.h"
#include "score.h"
#include "intro.h"
#include "crs/crs.h"
#include "crs/cd.h"

/* plus de sprites (logo du titre) pendant la préparation de la partie */
static void logo_efface(void)
{
	crs_tampons_vides();
	crs_spr_affiche();
}

static void lance(u16 mode)
{
	logo_efface();
	hud_jeu();
	SYS_disableInts();
	crs_partie(mode);
	SYS_enableInts();
	hud_affiche();
}

extern void crs_echant(void);
u16 crs_echant_demande __attribute__((used));
u16 crs_mem_libre __attribute__((used));        /* contrôle : tas SGDK libre après l'initialisation */
/* mesure de la file DMA vidée au retour de trame (lue sous MAME par une sonde, ligne V de releve_appelants) :
   [0] = numéro d'image, [1] = octets << 16 | transferts, [2] = motifs du cache << 16 | transferts du cache,
   [3] = chargements refusés << 16 | ligne V lue après le vidage (MAME fait la DMA instantanément : indicatif) */
extern u16 crs_spr_envois, crs_spr_ndma, crs_spr_refus;
u32 crs_dma_mesure[4] __attribute__((used));
static void crs_dma_vbl(void) { decor_vbl(); crs_dma_mesure[3] = (crs_dma_mesure[3] & 0xFFFF0000) | GET_VCOUNTER; }

/* Avance de la logique. Une image prête (table des sprites, tuiles et palette dans la file DMA, défilements) est
   envoyée au VDP par l'interruption du retour de trame, sans que la boucle l'attende : la logique de l'image suivante
   commence tout de suite. Seul l'affichage suivant (crs_spr_affiche, qui réécrit la table et la file) attend que
   l'envoi soit fait (crs_attend_envoi). Avant, une boucle de 300 lignes attendait la fin de la 2e trame (524 lignes,
   soit 30 images/s) ; elle n'en coûte plus que 300 environ, et un pic isolé est absorbé par l'avance prise.
   Pendant la logique, une image peut donc être en attente : tout code de la logique qui remplit la file DMA ou change
   ce que cette image montre doit appeler crs_attend_envoi d'abord (decor.c, crs_plan.c), et les écritures directes
   dans le VDP se font interruptions coupées (dessine_bloc). */
static volatile u8 envoi;               /* image prête, pas encore envoyée */
extern vu16 VBlankProcess;              /* SGDK : tâches du retour de trame (sys.c) */
extern bool VDP_doVBlankScrollProcess(void);
extern bool XGM2_doVBlankFadeProcess(void);
static void envoi_vint(void)
{
	if (!envoi) return;
	Z80_enableBusProtection();
	DMA_flushQueue();
	Z80_disableBusProtection();
	if ((VBlankProcess & PROCESS_VDP_SCROLL_TASK) && !VDP_doVBlankScrollProcess()) VBlankProcess &= ~PROCESS_VDP_SCROLL_TASK;
	crs_dma_vbl();
	envoi = FALSE;
}
void crs_attend_envoi(void) { while (envoi); }
bool crs_envoi_en_attente(void) { return envoi; }
/* image prête : reste de SYS_doVBlankProcess (fondu de la musique, manette), hors interruption */
static void envoie(void)
{
	envoi = TRUE;
	if ((VBlankProcess & PROCESS_XGM2_FADE_TASK) && !XGM2_doVBlankFadeProcess())
	{
		SYS_disableInts();
		VBlankProcess &= ~PROCESS_XGM2_FADE_TASK;
		SYS_enableInts();
	}
	JOY_update();
}

int main(bool hardReset)
{
	/* tampon de copie de la file DMA (mode DMA_QUEUE_COPY, jamais utilisé ici) : 8 Ko par défaut, 2 Ko suffisent ;
	   la RAM ainsi libérée sert au cache des sprites (crs_spr.c) */
	DMA_setBufferSize(DMA_BUFFER_SIZE_MIN);
	VDP_setScreenWidth320();
	cd_demarre();                                    /* deuxième processeur du Mega-CD, s'il y en a un (crs/cd.c) */
	intro_sega();                                    /* logo SEGA et jingle (intro.c) ; rend l'écran coupé */
	VDP_setPlaneSize(32, 64, TRUE);

	/* palettes : PAL0-PAL1 sprites (crs_spr_init), PAL2-PAL3 décor */
	PAL_setPalette(PAL2, pal_bg.data, DMA);
	PAL_setPalette(PAL3, pal_bg.data + 16, DMA);
	VDP_setBackgroundColor(0);

	SYS_disableInts();
	VDP_setEnable(FALSE);
	decor_init(TILE_USER_INDEX);
	hud_init(TILE_USER_INDEX + decor_tuiles());
	crs_spr_init(TILE_USER_INDEX + decor_tuiles() + hud_tuiles(), TILE_FONT_INDEX);
	hud_jeu();
	score_init();
	crs_partie(CRS_DEMO);
	VDP_setEnable(TRUE);
	SYS_enableInts();


	crs_mem_libre = MEM_getFree();
	SYS_setVBlankCallback(crs_dma_vbl);
	SYS_setVIntCallback(envoi_vint);
	bool pause = FALSE;
	u16 mode = titre();
	lance(mode);
	decor_sh(TRUE);
	u16 ancien = JOY_readJoypad(JOY_1);
	while (TRUE)
	{
		/* profileur par échantillonnage (tools/recomp/echant.ps1) : demandé en écrivant 1 dans crs_echant_demande */
		if (crs_echant_demande == 1)
		{
			crs_echant_demande = 2;
			SYS_setHIntCallback(crs_echant);
			VDP_setHIntCounter(3);
			VDP_setHInterrupt(TRUE);
		}
		u16 j = JOY_readJoypad(JOY_1), appui = j & ~ancien;
		ancien = j;
		bool fin = FALSE;
		if (appui & BUTTON_START)
		{
			crs_attend_envoi();
			if (mode != CRS_DEMO)
			{
				/* pause de boucle_jeu (lecture_manette_b dans l'original), message « PAUSE » */
				pause = !pause;
				hud_message(pause ? "pause" : NULL);
				if (pause) XGM2_pause(); else XGM2_resume();   /* musique ; les bruitages en cours finissent seuls */
			}
			else fin = TRUE;                             /* démonstration : Start revient au titre */
		}
		if (!fin && !pause && !crs_image())
		{
			crs_attend_envoi();
			/* fin de partie : point de reprise, puis titre ; fin de la démonstration : titre */
			if (mode != CRS_DEMO)
			{
				for (u16 k = 0; k < 120; k++) SYS_doVBlankProcess();
				decor_sh(FALSE);
				crs_fin_partie();
			}
			fin = TRUE;
		}
		if (fin)
		{
			decor_sh(FALSE);
			mode = titre();
			lance(mode);
			decor_sh(TRUE);
			ancien = JOY_readJoypad(JOY_1);
			continue;
		}
		if (crs_profil_actif) crs_profil[4] = crs_maintenant();
		crs_spr_affiche();
		decor_affiche();
		hud_affiche();
		if (crs_profil_actif) crs_profil[5] = crs_maintenant();
		crs_profil_cumul();
		crs_dma_mesure[0]++;
		crs_dma_mesure[1] = ((u32)DMA_getQueueTransferSize() << 16) | DMA_getQueueSize();
		crs_dma_mesure[2] = ((u32)crs_spr_envois << 16) | crs_spr_ndma;
		crs_dma_mesure[3] = (u32)crs_spr_refus << 16;
		envoie();
	}
	return 0;
}