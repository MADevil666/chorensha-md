/*
	« Talons » : routines Mega Drive qui remplacent les fonctions système X68000 appelées par le code
	d'origine (sprites XSP, son, texte, manette, hasard). Elles respectent les registres de l'original :
	le code d'origine (compilateur XC et assembleur écrit à la main) suppose parfois que d1 / a0 / a1
	sont conservés (ex. appels du générateur aléatoire F_0345c8).
	Les correspondances adresse d'origine -> talon sont dans tools/recomp/config_proto.json.
*/
	.text

/* ------------------------------------------------------------------ appels depuis le C */
/* u32 crs_appel(u32 adresse, u32 a1, u32 a2, u32 a3) : appelle une fonction d'origine avec 3 arguments
   longs sur la pile (convention XC ; les arguments en trop sont sans effet). Sauve d2-d7 / a2-a6. */
	.globl	crs_appel
crs_appel:
	movem.l	%d2-%d7/%a2-%a6, -(%sp)
	movea.l	48(%sp), %a0
	move.l	60(%sp), -(%sp)
	move.l	60(%sp), -(%sp)
	move.l	60(%sp), -(%sp)
	jsr	(%a0)
	lea	12(%sp), %sp
	movem.l	(%sp)+, %d2-%d7/%a2-%a6
	rts
/* ------------------------------------------------------------------ tirs du vaisseau */
/* Remplace la boucle finale de vaisseau_tir (L_00671a .. L_006768, relogeur : « remplacements ») : pour chacun
   des 30 emplacements de tirs D_04cb9e - $80 * k, déplacement, inscription dans la grille des collisions
   (F_02f3cc, copiée en RAM : mêmes tables), demande de sprite (crs_t_spr_a0_t) et liste des emplacements libres
   D_0904a0. Mêmes écritures que l'original, sans les appels. Rend d3 = nombre d'emplacements libres (rangé dans
   D_09048c par la suite d'origine). Modifie d0-d6 / a0-a5. */
	.globl	crs_t_tirs_vaisseau
crs_t_tirs_vaisseau:
	clr.w	%d3
	lea	crs_ram+0x2786, %a2		/* D_04cb9e */
	moveq	#29, %d4
	lea	crs_ram+0x808C, %a3		/* D_0904a0 */
	movea.l	crs_sprt_ptr, %a4
	lea	crs_ram+0x843A, %a5		/* F_02f722 : grille (colonnes, lignes) */
1:	move.w	2(%a2), %d0
	beq	7f
	move.w	0x3C(%a2), %d1
	add.w	%d1, (%a2)
	add.w	0x3E(%a2), %d0
	move.w	%d0, 2(%a2)
	/* F_02f3cc : boîte dans F_02f822 + 8 * (n & 31), bit n dans les cases de 16 px couvertes */
	move.w	0xC(%a2), %d6
	andi.w	#31, %d6
	moveq	#0, %d2
	bset	%d6, %d2
	lsl.w	#3, %d6
	lea	crs_ram+0x853A, %a1		/* F_02f822 */
	adda.w	%d6, %a1
	lea	2(%a5), %a0
	tst.w	%d2
	bne.s	2f
	swap	%d2
	subq.l	#2, %a0
2:	move.w	(%a2), %d0
	asr.w	#6, %d0
	move.w	8(%a2), %d1
	sub.w	%d1, %d0
	add.w	%d1, %d1
	add.w	%d0, %d1
	move.w	%d0, (%a1)+
	move.w	%d1, (%a1)+
	asr.w	#4, %d0
	asr.w	#4, %d1
	sub.w	%d0, %d1
	lsl.w	#3, %d0
	andi.w	#0xFF, %d0
3:	or.w	%d2, (%a0, %d0.w)
	addq.b	#8, %d0
	dbra	%d1, 3b
	move.w	2(%a2), %d0
	asr.w	#6, %d0
	move.w	10(%a2), %d1
	sub.w	%d1, %d0
	add.w	%d1, %d1
	add.w	%d0, %d1
	move.w	%d0, (%a1)+
	move.w	%d1, (%a1)+
	asr.w	#4, %d0
	asr.w	#4, %d1
	sub.w	%d0, %d1
	lsl.w	#3, %d0
	andi.w	#0xFF, %d0
3:	or.w	%d2, 4(%a0, %d0.w)
	addq.b	#8, %d0
	dbra	%d1, 3b
	/* crs_t_spr_a0_t : hors écran ou résultat nul -> emplacement libéré */
	move.l	(%a2), %d0
	cmpi.l	#0x44000000, %d0
	bcc.s	6f
	cmpi.w	#0x4400, %d0
	bcc.s	6f
	cmpa.l	#crs_sprt_tampon+8*64, %a4
	bcc.s	4f
	lsr.l	#6, %d0
	move.l	%d0, (%a4)+
	move.l	4(%a2), (%a4)+
4:	swap	%d0
	tst.w	%d0
	bne.s	8f
6:	clr.w	2(%a2)
7:	move.w	%d3, %d6
	add.w	%d6, %d6
	move.w	%d4, (%a3, %d6.w)
	addq.w	#1, %d3
8:	lea	-0x80(%a2), %a2
	dbra	%d4, 1b
	move.l	%a4, crs_sprt_ptr
	rts

/* ------------------------------------------------------------------ talons simples */	.globl	crs_t_rien
crs_t_rien:
	moveq	#0, %d0
	rts

/* fonction d'origine non reprise : on note l'adresse de retour (diagnostic) et on rend 0 */
	.globl	crs_t_inconnu
crs_t_inconnu:
	move.l	(%sp), crs_inconnu_retour
	addq.w	#1, crs_inconnu_nombre
	moveq	#0, %d0
	rts

/* ------------------------------------------------------------------ hasard (F_0345be, F_0345c8) */
/* F_0345be(n) : graine = n (mot de poids faible de l'argument) */
	.globl	crs_t_hasard_graine
crs_t_hasard_graine:
	move.w	6(%sp), crs_hasard_compteur
	rts

/* F_0345c8 : d0 = table[(++compteur) & $3ff] (table de 1024 mots à $0345e2 dans le code d'origine).
   Seul d0 est modifié, comme l'original. */
	.globl	crs_t_hasard
crs_t_hasard:
	move.w	crs_hasard_compteur, %d0
	addq.w	#1, %d0
	move.w	%d0, crs_hasard_compteur
	and.w	#0x3ff, %d0
	add.w	%d0, %d0
	move.l	%a0, -(%sp)
	lea	crs_texte+0x345e2, %a0
	move.w	(%a0, %d0.w), %d0
	movea.l	(%sp)+, %a0
	rts

/* ------------------------------------------------------------------ sprites (bibliothèque XSP) */
/* Les entrées vont dans crs_spr_tampon / crs_obj_tampon : 8 octets comme XSP (x, y, motif ou numéro,
   attributs), coordonnées en pixels XSP (écran + 16). Les effets (variantes _e, appelées par les
   talons filtrés plus bas) vont dans crs_spre_tampon / crs_obje_tampon : crs_spr.c les affiche après le
   reste, ce sont eux qui clignotent ou disparaissent les premiers quand la Mega Drive est saturée. */

/* relevé de mise au point : adresse de retour de chaque demande, dans <tampon>_appel (même indice que
   l'entrée). Coûte du temps : à n'activer que pour tools/recomp/releve_appelants.ps1. */
/*	.equ	CRS_RELEVE, 1 */
.macro APPELANT tampon, fin, dec
.ifdef CRS_RELEVE
	move.l	%d1, -(%sp)
	move.l	\fin, %d1
	sub.l	#\tampon+8, %d1
	lsr.l	#1, %d1
	move.l	%a0, -(%sp)
	lea	\tampon\()_appel, %a0
	move.l	8+\dec(%sp), (%a0,%d1.l)
	movea.l	(%sp)+, %a0
	move.l	(%sp)+, %d1
.endif
.endm

/* F_02c9fe : d0 = x, d1 = y (1/64 px), d2 = motif, d3 = attributs. Rend d0 = 0 si hors écran. */
.macro SPR_REGS nom, tampon, ptr, max
	.globl	\nom
\nom:
	cmpi.w	#0x4400, %d0
	bcc.s	1f
	cmpi.w	#0x4400, %d1
	bcc.s	1f
	movea.l	\ptr, %a0
	cmpa.l	#\tampon+8*\max, %a0
	bcc.s	2f
	swap	%d0
	move.w	%d1, %d0
	lsr.l	#6, %d0
	move.l	%d0, (%a0)+
	swap	%d0
	move.w	%d2, (%a0)+
	move.w	%d3, (%a0)+
	move.l	%a0, \ptr
	APPELANT \tampon, %a0, 0
2:	rts
1:	moveq	#0, %d0
	rts
.endm

/* F_02ca2c : a0 -> { x, y (1/64 px), motif, attributs }. a0 avance de 8 (4 si hors écran / plein). */
.macro SPR_A0 nom, tampon, ptr, max
	.globl	\nom
\nom:
	move.l	(%a0)+, %d0
	cmpi.l	#0x44000000, %d0
	bcc.s	1f
	cmpi.w	#0x4400, %d0
	bcc.s	1f
	movea.l	\ptr, %a1
	cmpa.l	#\tampon+8*\max, %a1
	bcc.s	2f
	lsr.l	#6, %d0
	move.l	%d0, (%a1)+
	move.l	(%a0)+, (%a1)+
	move.l	%a1, \ptr
	APPELANT \tampon, %a1, 0
2:	swap	%d0
	rts
1:	moveq	#0, %d0
	rts
.endm

/* F_02ca5a : movem.w (a0), d0-d3 puis F_02ca5e
   F_02ca5e : objet composé (table REF de XSP). d0 = x, d1 = y (1/64 px), d2 = numéro d'objet,
   d3 = attributs. On garde l'objet entier (la Mega Drive l'affiche avec des sprites plus grands) :
   entrée de 8 octets : x, y (pixels XSP), numéro, attributs. */
.macro OBJ nom_a0, nom, tampon, ptr, max, effet=0
	.globl	\nom_a0, \nom
\nom_a0:
	movem.w	(%a0), %d0-%d3
\nom:
	movem.l	%d0-%d1/%a0, -(%sp)
	movea.l	\ptr, %a0
	cmpa.l	#\tampon+8*\max, %a0
	bcc.s	1f
	asr.w	#6, %d0
	asr.w	#6, %d1
	move.w	%d0, (%a0)+
	move.w	%d1, (%a0)+
.if \effet
	move.w	%d2, %d0			/* bit 15 : une pièce sur deux (crs_spr_a.s) */
	or.w	crs_pieces_courant, %d0
	move.w	%d0, (%a0)+
.else
	move.w	%d2, (%a0)+
.endif
	move.w	%d3, (%a0)+
	move.l	%a0, \ptr
	APPELANT \tampon, %a0, 12
1:	movem.l	(%sp)+, %d0-%d1/%a0
	rts
.endm

	SPR_REGS crs_t_spr_regs, crs_spr_tampon, crs_spr_ptr, 256
	SPR_A0	crs_t_spr_a0, crs_spr_tampon, crs_spr_ptr, 256

/* Bonus P (F_01747a) : la couleur 1 de sa palette (7) passe au blanc puis s'éteint en vert, toutes les 32 images
   (L_005b94). Les couleurs Mega Drive étant partagées, ses motifs existent en 3 versions : blanc rangé sous la palette 0,
   vert sous la palette 13 (tools/reduit_md.py, même ligne), noir sous la 7. Image 0-1, 2-16, 17-31. */
	.globl	crs_t_spr_bonus
crs_t_spr_bonus:
	move.w	%d3, -(%sp)
	move.w	crs_ram+0x4A, %a0		/* image_jeu */
	exg	%d2, %a0
	andi.w	#31, %d2
	cmpi.w	#17, %d2
	bcc.s	2f
	cmpi.w	#2, %d2
	bcs.s	1f
	eori.w	#0x0A00, %d3
	bra.s	2f
1:	andi.w	#0xF0FF, %d3
2:	exg	%d2, %a0
	bsr	crs_t_spr_regs
	move.w	(%sp)+, %d3
	rts

	OBJ	crs_t_obj_a0, crs_t_obj_regs, crs_obj_tampon, crs_obj_ptr, 128
	SPR_REGS crs_t_spr_regs_e, crs_spre_tampon, crs_spre_ptr, 128
	SPR_A0	crs_t_spr_a0_e, crs_spre_tampon, crs_spre_ptr, 128
	SPR_A0	crs_t_spr_a0_t, crs_sprt_tampon, crs_sprt_ptr, 64	/* tirs du vaisseau (crs.c) */
	OBJ	crs_t_obj_a0_e, crs_t_obj_regs_e, crs_obje_tampon, crs_obje_ptr, 64, 1

/* ------------------------------------------------------------------ objets du jeu (objets_execute, F_004094)
   void crs_objets_execute(void *tete) : même boucle que l'original (handler($24)(objet), suivant = $1e lu
   après l'appel), en notant l'objet en cours dans crs_obj_courant pour le filtrage des effets. */
	.globl	crs_objets_execute
crs_objets_execute:
	movem.l	%d2-%d7/%a2-%a6, -(%sp)
	movea.l	48(%sp), %a0
	movea.l	(%a0), %a3
1:	cmpa.w	#0, %a3
	beq.s	2f
	move.l	%a3, crs_obj_courant
	move.l	%a3, -(%sp)
	movea.l	0x24(%a3), %a0
	jsr	(%a0)
	movea.l	0x1e(%a3), %a3
	addq.l	#4, %sp
	bra.s	1b
2:	move.l	#crs_obj_neutre, crs_obj_courant
	movem.l	(%sp)+, %d2-%d7/%a2-%a6
	rts

/* ------------------------------------------------------------------ effets allégés
   Les appels d'affichage des effets (impacts, débris, explosions, bombe...) sont redirigés un par un vers
   ces variantes (tools/recomp/config_proto.json, « appels_talons »). Un objet n'est affiché que si
   (numéro de création ($2a) & crs_filtre[catégorie]) == 0 : 0 = tous, 1 = un sur deux, 3 = un sur quatre,
   $FFFF = aucun. Le choix ne dépend que de l'objet : pas de clignotement. Un objet écarté se comporte
   pour le code d'origine exactement comme un objet affiché (mêmes valeurs rendues) : la logique du jeu
   ne change pas. */
/* EFFECTS AUTO (crs_adapt) : chaque effet est complet ou allégé (réglages de LIGHT) selon l'état de l'affichage
   (crs_adapt_leger, crs_spr.c) quand il est montré pour la première fois, et le reste jusqu'à sa fin. crs_naissance :
   un mot par objet de la réserve, numéro de création ($2a, bits 0-14) de l'objet jugé et choix (bit 15 : allégé) ; un
   autre numéro = nouvel objet. a0 = objet ; rend crs_leger (0 : complet). Aucun registre modifié. */
adapte:
	movem.l	%d0-%d2/%a1, -(%sp)
	move.l	%a0, %d0
	lea	crs_ram+0x2F86, %a1		/* D_04d39e : réserve de 128 objets de 128 octets */
	sub.w	%a1, %d0
	cmpi.w	#0x4000, %d0
	bcc.s	3f
	lsr.w	#6, %d0
	lea	crs_naissance, %a1
	adda.w	%d0, %a1
	move.w	0x2a(%a0), %d1
	move.w	(%a1), %d2
	eor.w	%d1, %d2
	add.w	%d2, %d2			/* bit 15 ignoré */
	beq.s	1f
	andi.w	#0x7FFF, %d1
	or.w	crs_adapt_leger, %d1
	move.w	%d1, (%a1)
	tst.w	%d1
	bmi.s	4f
	addq.w	#1, crs_adapt_ne
	bra.s	1f
4:	addq.w	#1, crs_adapt_ne+2
1:	move.w	(%a1), %d0
	andi.w	#0x8000, %d0
2:	move.w	%d0, crs_leger
	movem.l	(%sp)+, %d0-%d2/%a1
	rts
3:	move.w	crs_adapt_leger, %d0		/* hors de la réserve : état du moment */
	bra.s	2b

/* crs_leger : toujours 1 hors du mode AUTO (crs_effets) */
.macro GARDE cat, saut
	movem.l	%d0/%a0, -(%sp)
	movea.l	crs_obj_courant, %a0
	tst.w	crs_adapt
	beq.s	88\@f
	bsr	adapte
88\@:	move.w	crs_leger, %d0
	beq.s	89\@f
	move.w	0x2a(%a0), %d0
	and.w	crs_filtre+2*\cat, %d0
89\@:	movem.l	(%sp)+, %d0/%a0		/* ne change pas les indicateurs */
	bne	\saut
.endm
.macro PIECES cat
	clr.w	crs_pieces_courant
	tst.w	crs_leger
	beq.s	88\@f
	move.w	crs_pieces+2*\cat, crs_pieces_courant
88\@:
.endm

.macro FILTRES cat
	.globl	crs_t_spr_regs_\cat, crs_t_spr_a0_\cat, crs_t_obj_regs_\cat, crs_t_obj_a0_\cat
crs_t_spr_regs_\cat:
	GARDE	\cat, ecarte_spr_regs
	bra	crs_t_spr_regs_e
crs_t_spr_a0_\cat:
	GARDE	\cat, ecarte_spr_a0
	bra	crs_t_spr_a0_e
crs_t_obj_regs_\cat:
	GARDE	\cat, ecarte_obj
	PIECES	\cat
	bra	crs_t_obj_regs_e
crs_t_obj_a0_\cat:
	GARDE	\cat, ecarte_obj
	PIECES	\cat
	bra	crs_t_obj_a0_e
.endm

	FILTRES	0
	FILTRES	1
	FILTRES	2
	FILTRES	3
	FILTRES	4
	FILTRES	5
	FILTRES	7

/* fumée bleue des missiles téléguidés (F_0109d0). Allégée (LIGHT, MIN) : seulement la moitié de la traînée proche du
   missile ($4e = âge de la bouffée, 0..$7f), et là une bouffée sur 2 (LIGHT : 1re, 3e, 5e, 7e) ou sur 4 (MIN).
   Le rang est compté missile par missile (crs_fumee_rang, un octet par objet de la réserve : compteur du missile,
   rang de la bouffée) : espacement régulier, quel que soit le nombre de missiles. FULL : toutes, comme l'original. */
/* remplace F_0040b6 (nouvel objet) à la création d'une bouffée ; modifie d0-d1 / a0-a1 comme elle */
	.globl	crs_t_fumee_alloue
crs_t_fumee_alloue:
	jsr	crs_texte+0x40b6
	tst.l	%d0
	beq.s	1f
	move.l	%d0, -(%sp)
	lea	crs_fumee_rang, %a0
	lea	crs_ram+0x2F86, %a1		/* D_04d39e : réserve de 128 objets de 128 octets */
	move.l	crs_obj_courant, %d1
	sub.w	%a1, %d1			/* mots : pointeurs du jeu sur 24 bits, symboles sur 32 */
	cmpi.w	#0x4000, %d1
	bcc.s	2f
	lsr.w	#7, %d1
	addq.b	#1, (%a0,%d1.w)
	move.b	(%a0,%d1.w), %d1
	sub.w	%a1, %d0
	lsr.w	#7, %d0
	move.b	%d1, (%a0,%d0.w)
2:	move.l	(%sp)+, %d0
1:	rts
/* affichage (a0 = la bouffée) */
	.globl	crs_t_fumee
crs_t_fumee:
	tst.w	crs_filtre+2*6
	beq	crs_t_spr_a0_e
	tst.w	crs_adapt
	beq.s	1f
	bsr	adapte
	tst.w	crs_leger
	beq	crs_t_spr_a0_e
1:	cmpi.w	#0x40, 0x4E(%a0)
	bge	ecarte_spr_a0
	move.l	%a0, %d0
	lea	crs_ram+0x2F86, %a1
	sub.w	%a1, %d0
	lsr.w	#7, %d0
	lea	crs_fumee_rang, %a1		/* d0 et a1 : modifiés aussi par crs_t_spr_a0 */
	move.b	(%a1,%d0.w), %d0
	and.b	crs_filtre+2*6+1, %d0
	bne	ecarte_spr_a0
	bra	crs_t_spr_a0_e

/* chaînes (tourelles du stage 5, F_0167a8 et F_016bf0) : talon de la première pièce (F_02c9fe), a1 = angle
   ($54 de l'objet), d0/d1 = centre. Note l'indice de la prochaine pièce écrite, type << 8 | angle et le centre
   dans crs_ch_tampon, puis affiche la pièce normalement : crs_spr.c vérifie les pièces écrites avant de les
   remplacer par l'image pré-composée. */
.macro CHAINE n
	.globl	crs_t_chaine_\n
crs_t_chaine_\n:
	tst.w	crs_options+36			/* crs_options.tourelles (crs.h) : réglage éteint, rien à noter */
	beq	crs_t_spr_regs
	movem.l	%d4/%a0, -(%sp)
	movea.l	crs_ch_ptr, %a0
	cmpa.l	#crs_ch_tampon+8*16, %a0
	bcc.s	1f
	move.l	crs_spr_ptr, %d4
	subi.l	#crs_spr_tampon, %d4
	lsr.w	#3, %d4
	move.w	%d4, (%a0)+
	move.w	%a1, %d4
	andi.w	#0xFF, %d4
	ori.w	#\n<<8, %d4
	move.w	%d4, (%a0)+
	move.w	%d0, %d4			/* centre : x, y en 1/64 de pixel (d0, d1 de F_02c9fe) */
	asr.w	#6, %d4
	move.w	%d4, (%a0)+
	move.w	%d1, %d4
	asr.w	#6, %d4
	move.w	%d4, (%a0)+
	move.l	%a0, crs_ch_ptr
1:	movem.l	(%sp)+, %d4/%a0
	bra	crs_t_spr_regs
.endm
	CHAINE	0
	CHAINE	1

/* ------------------------------------------------------------------ cadence des tirs du vaisseau
   Niveaux de tir 2 à 4 (D_090480 = 1) : l'original lance une salve toutes les 2 images, sur un cycle de 12 (tirs
   latéraux aux images 0 à 10, tir central, deux fois plus fort, aux images 0 à 6). LIGHT : toutes les 3 images,
   MIN : toutes les 4 (le rythme des niveaux 0 et 1). Les dégâts d'un cycle entier sont exactement conservés :
   latéraux 6 * b, central 8 * b (b = D_09048a). */
/* remplace 0064ee..0064fc : d3 = image du cycle -> d3 = 0 et Z = 1 s'il faut tirer ; prépare crs_tir_degats */
	.globl	crs_t_tir_cadence
crs_t_tir_cadence:
	movem.l	%d0-%d2, -(%sp)
	move.w	crs_ram+0x8076, %d0		/* D_09048a : dégâts d'un tir latéral */
	move.w	%d0, %d1			/* d0 = latéral, d1 = central */
	add.w	%d1, %d1
	cmpi.w	#1, crs_ram+0x806C		/* D_090480 */
	bne.s	5f
	move.w	crs_tir_pas, %d2
	beq.s	5f
	subq.w	#1, %d2
	beq.s	2f
	/* MIN : images 0, 4, 8 */
	add.w	%d0, %d0
	add.w	%d1, %d1
	andi.w	#3, %d3
	bra.s	6f
	/* LIGHT : images 0, 3, 6, 9 ; arrondis répartis sur le cycle */
2:	move.w	#0x249, %d2
	btst	%d3, %d2
	beq.s	4f
	move.w	%d0, %d2
	add.w	%d0, %d0
	add.w	%d2, %d0			/* 3 b */
	lsl.w	#2, %d1				/* 8 b */
	btst	#0, %d3
	bne.s	3f
	addq.w	#1, %d0
3:	lsr.w	#1, %d0				/* (3 b + 1) / 2 aux images 0 et 6, 3 b / 2 à 3 et 9 */
	ext.l	%d1
	addq.l	#2, %d1
	ext.l	%d3
	divu.w	#3, %d3				/* salve 0 à 3 */
	sub.w	%d3, %d1			/* (8 b + 2, + 1, + 0) / 3 ; la salve 3 n'a pas de tir central */
	divu.w	#3, %d1
	moveq	#0, %d3
	bra.s	6f
4:	moveq	#1, %d3
	bra.s	6f
5:	and.w	crs_ram+0x806C, %d3		/* cadence d'origine */
6:	move.w	%d1, crs_tir_degats
	move.w	%d0, crs_tir_degats+2
	or.w	crs_ram+0x7004, %d3		/* D_059398 : tir interdit */
	movem.l	(%sp)+, %d0-%d2
	tst.w	%d3
	rts
/* remplace 006578..006584 : dégâts du tir central */
	.globl	crs_t_tir_centre
crs_t_tir_centre:
	move.w	crs_tir_degats, 0x64(%a0)
	rts
/* remplacent 006644..006652 et 0066c4..0066d0 : dégâts des tirs latéraux (et l'instruction suivante) */
	.globl	crs_t_tir_cote1, crs_t_tir_cote2
crs_t_tir_cote1:
	move.w	crs_tir_degats+2, 0x64(%a0)
	move.w	crs_ram+0x808A, %d2		/* D_09049e */
	rts
crs_t_tir_cote2:
	move.w	crs_tir_degats+2, 0x64(%a0)
	move.w	#0x423A, %d3
	rts

/* ------------------------------------------------------------------ EFFECTS MIN : moins de tirs et d'explosions
   (crs_moins, crs.c : en jeu seulement, la démonstration reste identique) */
/* remplace « tst.w D_059390 » à la création d'un tir ennemi (relogeur : « tests_detournes ») : Z = 0 -> tir refusé,
   comme pendant une bombe (l'objet est rendu aussitôt). Avec crs_moins, 3 tirs sur 9 sont refusés, aux rangs 0, 5
   et 7 : une gerbe de 3 perd chaque fois une branche différente (pas de couloir toujours libre).
   Aucun registre modifié. */
	.globl	crs_t_tir_permis
crs_t_tir_permis:
	tst.w	crs_ram+0x6FFC			/* D_059390 : bombe en cours */
	bne.s	9f
	tst.w	crs_moins
	beq.s	9f
	movem.l	%d0-%d1, -(%sp)
	move.w	crs_tir_rang, %d0
	addq.w	#1, %d0
	cmpi.w	#9, %d0
	bcs.s	1f
	moveq	#0, %d0
1:	move.w	%d0, crs_tir_rang
	move.w	#0xA1, %d1
	btst	%d0, %d1
	movem.l	(%sp)+, %d0-%d1			/* ne change pas les indicateurs */
9:	rts

/* remplace F_0040b6 (nouvel objet) à la création d'une explosion : 0 (réserve vide, cas prévu par l'original) pour
   celles qui sont supprimées. Registres modifiés : d0-d1 / a0-a1, comme F_0040b6. */
	.globl	crs_t_explosion_alloue
crs_t_explosion_alloue:
	tst.w	crs_moins
	beq.s	1f
	jsr	crs_c_explosion_boss
	tst.w	%d0
	beq.s	1f
	moveq	#0, %d0
	rts
1:	jmp	crs_texte+0x40b6

/* boss, mini-boss, ou une de leurs phases, détruit (prime, explosion sans prime, bruitage du boss 3 qui se déplie) : signalé au voyant READY du Mega-CD (sub.c) */
	.globl	crs_t_boss_detruit, crs_t_boss_explose, crs_t_boss_deplie
crs_t_boss_detruit:
#ifdef SUB
	move.w	#1, sub_boss_detruit
#endif
	jmp	crs_texte+0x6d9a
crs_t_boss_explose:
#ifdef SUB
	move.w	#1, sub_boss_detruit
#endif
	jmp	crs_texte+0xea1a
crs_t_boss_deplie:
#ifdef SUB
	move.w	#1, sub_boss_detruit
#endif
	jmp	crs_t_pcm

/* écartés : mêmes résultats que crs_t_spr_regs / crs_t_spr_a0 quand l'entrée est écrite */
ecarte_spr_regs:
	cmpi.w	#0x4400, %d0
	bcc.s	1f
	cmpi.w	#0x4400, %d1
	bcc.s	1f
	movea.l	crs_spr_ptr, %a0
	swap	%d0
	move.w	%d1, %d0
	lsr.l	#6, %d0
	swap	%d0
	rts
1:	moveq	#0, %d0
	rts
ecarte_spr_a0:
	move.l	(%a0)+, %d0
	cmpi.l	#0x44000000, %d0
	bcc.s	1f
	cmpi.w	#0x4400, %d0
	bcc.s	1f
	movea.l	crs_spr_ptr, %a1
	lsr.l	#6, %d0
	addq.l	#4, %a0
	swap	%d0
	rts
1:	moveq	#0, %d0
	rts
ecarte_obj:
	rts

/* ------------------------------------------------------------------ talons écrits en C */
/* Enveloppe : conserve d1 / a0 / a1 (le C les modifie) et repasse jusqu'à 4 arguments. */
.macro TALON_C nom, fonction
	.globl	\nom
\nom:
	movem.l	%d1/%a0-%a1, -(%sp)
	move.l	28(%sp), -(%sp)
	move.l	28(%sp), -(%sp)
	move.l	28(%sp), -(%sp)
	move.l	28(%sp), -(%sp)
	jsr	\fonction
	lea	16(%sp), %sp
	movem.l	(%sp)+, %d1/%a0-%a1
	rts
.endm

	TALON_C	crs_t_manette_a, crs_c_manette_a
	TALON_C	crs_t_manette_b, crs_c_manette_b
	TALON_C	crs_t_direction, crs_c_direction
	TALON_C	crs_t_bitsns, crs_c_bitsns
	TALON_C	crs_t_pcm, crs_c_pcm
	TALON_C	crs_t_pcm_direct, crs_c_pcm_direct
	TALON_C	crs_t_musique_stop, crs_c_musique_stop
	TALON_C	crs_t_musique_fondu, crs_c_musique_fondu
	TALON_C	crs_t_musique, crs_c_musique
	/* couche texte (texte.c) */
	TALON_C	crs_t_texte_ch, crs_c_texte_ch
	TALON_C	crs_t_texte_dec, crs_c_texte_dec
	TALON_C	crs_t_texte_hex, crs_c_texte_hex
	TALON_C	crs_t_car, crs_c_car
	TALON_C	crs_t_texte_efface, crs_c_texte_efface

/* tableaux du relevé (CRS_RELEVE) : même taille que les tampons de crs.c, + 1 */
.ifdef CRS_RELEVE
	.bss
	.even
	.globl	crs_spr_tampon_appel, crs_obj_tampon_appel, crs_spre_tampon_appel, crs_obje_tampon_appel, crs_sprt_tampon_appel
crs_spr_tampon_appel:	.space	4*257
crs_obj_tampon_appel:	.space	4*129
crs_spre_tampon_appel:	.space	4*129
crs_obje_tampon_appel:	.space	4*65
crs_sprt_tampon_appel:	.space	4*65
	.text
.endif
