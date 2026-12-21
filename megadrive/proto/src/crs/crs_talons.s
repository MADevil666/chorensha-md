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
.macro GARDE cat, saut
	movem.l	%d0/%a0, -(%sp)
	movea.l	crs_obj_courant, %a0
	move.w	0x2a(%a0), %d0
	and.w	crs_filtre+2*\cat, %d0
	movem.l	(%sp)+, %d0/%a0		/* ne change pas les indicateurs */
	bne	\saut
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
	move.w	crs_pieces+2*\cat, crs_pieces_courant
	bra	crs_t_obj_regs_e
crs_t_obj_a0_\cat:
	GARDE	\cat, ecarte_obj
	move.w	crs_pieces+2*\cat, crs_pieces_courant
	bra	crs_t_obj_a0_e
.endm

	FILTRES	0
	FILTRES	1
	FILTRES	2
	FILTRES	3
	FILTRES	4
	FILTRES	5
	FILTRES	6
	FILTRES	7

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
