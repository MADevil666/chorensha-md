/* Profileur par échantillonnage (mise au point) : l'interruption de ligne (H-int, toutes les 4 lignes) range
   l'adresse du code interrompu dans un anneau de 256 entrées, que tools/mame/echant.lua vide à chaque image.
   Installé seulement si la ROM est compilée avec CRS_ECHANT (main.c). */
	.text
	.globl	crs_echant
crs_echant:
	move.l	%a0, -(%sp)
	move.l	%d0, -(%sp)
	move.w	crs_echant_i, %d0
	addq.w	#1, crs_echant_i
	andi.w	#255, %d0
	lsl.w	#2, %d0
	lea	crs_echant_tampon, %a0
	move.l	10(%sp), 0(%a0,%d0.w)	/* pile : d0, a0, SR, PC */
	move.l	(%sp)+, %d0
	movea.l	(%sp)+, %a0
	rte

	.bss
	.even
	.globl	crs_echant_i, crs_echant_tampon
crs_echant_i:		.space	2
crs_echant_tampon:	.space	4*256
	.text
