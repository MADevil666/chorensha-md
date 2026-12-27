/* .set VERIF_BLOC, 1 : ROM de vérification (ancienne et nouvelle routine bloc comparées) */
/*
	Boucle chaude de l'affichage des sprites (voir crs_spr.c) : décomposition des objets composés XSP
	en pièces 16x16 et écriture directe dans la table des sprites Mega Drive.

	Registres pendant l'émission :
		a1 = prochaine entrée de la table des sprites    a2 = fin de la table (64 entrées)
		a3 = crs_spr_slotDe   a4 = crs_spr_cleDe   a5 = crs_spr_vuA   a6 = crs_spr_attr
		d2 = x + 112, d3 = y + 96 : coordonnées XSP déjà décalées comme celles de la table Mega Drive
		     (coin haut-gauche à l'écran = x - 16, y - 16 ; la table compte à partir de 128)
		d0 = clé du motif : motif (bits 0-10) | palette (bits 11-14)
		d1 = index de crs_spr_attr : (attributs X68000 >> 7) & $1FE
		d5, d6 = temporaires
	Les pièces des objets composés ont la clé et l'index déjà calculés (tools/paires_frm.py) : l'objet y
	applique les siens par un OU exclusif.
*/
	.text

/* bornes d'une pièce : y dans 17..255 (les 16 premières lignes X68000 sont masquées sur les 224 lignes
   Mega Drive), x dans 1..271 ; saute à \hors sinon */
.macro BORNES hors
	move.w	%d3, %d5
	subi.w	#17+96, %d5
	cmpi.w	#238, %d5
	bhi	\hors
	move.w	%d2, %d5
	subi.w	#1+112, %d5
	cmpi.w	#270, %d5
	bhi	\hors
.endm

/* ------------------------------------------------------------------ une pièce visible
   d0 = clé (bit 15 à 0), d1 = index d'attributs. Saute à \suite si la pièce ne peut pas être affichée. */
.macro PIECE suite, taille=#0x0500
	move.w	%d0, %d5		/* clé */
	andi.w	#0x7FF, %d0		/* motif */
	moveq	#0, %d6
	move.b	(%a3,%d0.w), %d6
	beq.s	91\@f
	subq.w	#1, %d6
	add.w	%d6, %d6
	cmp.w	(%a4,%d6.w), %d5
	bne.s	94\@f
	move.w	crs_spr_image, (%a5,%d6.w)
92\@:	/* d6 = emplacement * 2 */
	move.w	%d3, (%a1)+
	move.w	\taille, (%a1)+		/* 2x2 (sprites simples : d4) ; le lien est mis à la fin */
	move.w	(%a6,%d1.w), %d5	/* priorité, ligne de palette, miroirs, première tuile du cache */
	add.w	%d6, %d5
	add.w	%d6, %d5
	move.w	%d5, (%a1)+
	move.w	%d2, (%a1)+
	bra.s	93\@f
94\@:	move.w	%d0, %d6		/* second emplacement du motif (autre palette) : crs_spr_slotDe[2048 + motif] */
	addi.w	#2048, %d6
	move.b	(%a3,%d6.w), %d6
	andi.w	#0xFF, %d6
	beq.s	91\@f
	subq.w	#1, %d6
	add.w	%d6, %d6
	cmp.w	(%a4,%d6.w), %d5
	bne.s	91\@f
	move.w	crs_spr_image, (%a5,%d6.w)
	bra.s	92\@b
91\@:	bsr	manque
	bpl.s	92\@b
	bra	\suite
93\@:
.endm

/* motif absent de la VRAM : crs_spr_charge(motif, palette) avec d0 = motif, d5 = clé ;
   d6 = emplacement * 2, N si impossible */
manque:
	movem.l	%d0-%d1/%a0-%a1, -(%sp)
	moveq	#0, %d6
	move.w	%d5, %d6
	lsr.w	#8, %d6
	lsr.w	#3, %d6
	move.l	%d6, -(%sp)
	moveq	#0, %d6
	move.w	%d0, %d6
	move.l	%d6, -(%sp)
	jsr	crs_spr_charge
	addq.l	#8, %sp
	move.w	%d0, %d6
	movem.l	(%sp)+, %d0-%d1/%a0-%a1
	add.w	%d6, %d6		/* N = -1 : impossible */
	rts

/* ------------------------------------------------------------------ paire de pièces : un sprite 32x16
   Les deux motifs sont rangés l'un après l'autre dans deux emplacements consécutifs du cache (un sprite
   Mega Drive lit ses tuiles colonne par colonne). Le miroir horizontal du sprite inverse l'ordre des
   deux moitiés : avec miroir, on range (droite, gauche).
   Entrée : d0 = clé de A (bit 15 à 1), d5 = clé de B, d1 = index d'attributs, d2 = x de B, d3 = y,
   d6 = 1 si B est à gauche de A (objet en miroir horizontal). Garde d2-d4, d7, a0, a2-a6 ; a1 avance. */
paire:
	movem.l	%d2/%d4/%d7/%a0, -(%sp)
	tst.w	%d6
	bne.s	1f
	subi.w	#16, %d2		/* d2 = x de la moitié gauche */
1:	btst	#7, %d1			/* miroir horizontal */
	beq.s	2f
	eori.w	#1, %d6
2:	tst.w	%d6
	beq.s	3f
	exg	%d0, %d5		/* d0 = clé rangée en premier, d5 = en second */
3:	move.w	%d3, %d4		/* lignes X68000 17..255 */
	subi.w	#17+96, %d4
	cmpi.w	#238, %d4
	bhi	9f
	move.w	%d2, %d4		/* une des deux moitiés au moins dans x = 1..271 */
	subi.w	#112-15, %d4
	cmpi.w	#270, %d4
	bhi	9f
	andi.w	#0x7FFF, %d0
	move.w	%d0, %d4		/* d4 = clé du premier */
	move.w	%d5, %d7
	andi.w	#0x7FFF, %d7		/* d7 = clé du second */
	andi.w	#0x7FF, %d0
	moveq	#0, %d6
	move.b	(%a3,%d0.w), %d6
	beq.s	5f
	subq.w	#1, %d6
	add.w	%d6, %d6
	lea	(%a4,%d6.w), %a0	/* emplacement s du premier ? (les clés au-delà du cache valent $FFFF) */
	cmp.w	(%a0), %d4
	bne.s	4f
	cmp.w	2(%a0), %d7
	beq.s	6f
4:	tst.w	%d6			/* ou s - 1 (même motif dans les deux moitiés) */
	beq.s	5f
	subq.w	#2, %d6
	cmp.w	-(%a0), %d4
	bne.s	5f
	cmp.w	2(%a0), %d7
	beq.s	6f
5:	movem.l	%d1/%a1, -(%sp)		/* crs_spr_charge2(premier, second, palette) */
	moveq	#0, %d6
	move.w	%d4, %d6
	lsr.w	#8, %d6
	lsr.w	#3, %d6
	move.l	%d6, -(%sp)
	moveq	#0, %d6
	move.w	%d7, %d6
	andi.w	#0x7FF, %d6
	move.l	%d6, -(%sp)
	moveq	#0, %d6
	move.w	%d0, %d6
	move.l	%d6, -(%sp)
	jsr	crs_spr_charge2
	lea	12(%sp), %sp
	movem.l	(%sp)+, %d1/%a1
	move.w	%d0, %d6
	bmi.s	9f
	add.w	%d6, %d6
6:	move.w	crs_spr_image, %d0	/* d6 = emplacement * 2 */
	move.w	%d0, (%a5,%d6.w)
	move.w	%d0, 2(%a5,%d6.w)
	move.w	%d3, (%a1)+
	move.w	#0x0D00, (%a1)+		/* 4x2 ; le lien est mis à la fin */
	move.w	(%a6,%d1.w), %d0
	add.w	%d6, %d0
	add.w	%d6, %d0
	move.w	%d0, (%a1)+
	move.w	%d2, (%a1)+
9:	movem.l	(%sp)+, %d2/%d4/%d7/%a0
	rts
/* ------------------------------------------------------------------ bloc de 2 ou 4 pièces : un sprite
   (tools/paires_frm.py) : n = 2 ou 4 entrées de la table FRM dans l'ordre de la VRAM. Première entrée : bit 15
   de la clé, index d'attributs bit 0 = bloc, bits 5-6 = forme (1 : 32x16, 2 : 16x32, 3 : 32x32) ; deuxième :
   bit 5 = première pièce retournée ; les autres : bit 0 = pièce retournée (rangée retournée en VRAM). Le
   miroir horizontal du sprite est celui de la première pièce, inversé si elle est retournée. Coin haut-gauche
   du sprite : (min(x0, xn), min(y0, yn)) (première et dernière entrées : coins opposés).
   Entrée : d2, d3 = position de la première, a0 -> sa clé, d4 = index d'attributs de l'objet, d7 = palette
   de l'objet (mot haut), d6 = sens (bit 0 : x en retrait, bit 1 : y en retrait).
   Sortie : d2, d3 = position de la dernière, a0 après elle, d0 = nombre d'entrées - 1, a1 avance si le sprite
   est mis. Garde d4, d7, a2-a6. */
/* Une variante par sens (BLOC 0/1 0/1 : bloc00, bloc01, bloc10, bloc11 ; x puis y en retrait), déroulée, tout en
   registres : d0 = clé de la première puis emplacement * 2, d1 = index d'attributs, d2/d3 = position courante,
   d4 = coin (y en mot bas, x en mot haut), d5 = desc (forme << 4 | pièces retournées), d6/d7 = temporaires,
   a2 = tables, a3 = clés. q_k reçoit les clés avec le bit 15 (comparées telles quelles à crs_spr_cleDe). */
.macro POS sx, sy
.if \sx
	sub.w	(%a0)+, %d2
.else
	add.w	(%a0)+, %d2
.endif
.if \sy
	sub.w	(%a0)+, %d3
.else
	add.w	(%a0)+, %d3
.endif
.endm
.macro BLOC sx, sy
bloc\sx\()\sy:
	movem.l	%d4/%d7/%a2-%a3, -(%sp)
	swap	%d7			/* d7 = palette de l'objet en position de clé */
	lea	q_k, %a3
	move.w	(%a0)+, %d0
	eor.w	%d7, %d0		/* clé (bit 15 : marque du bloc) */
	move.w	%d0, (%a3)+
	move.w	(%a0)+, %d1		/* index brut : forme en bits 5-6 */
	moveq	#0x60, %d5
	and.w	%d1, %d5
	lsr.w	#1, %d5			/* d5 = forme << 4 */
	eor.w	%d4, %d1
	andi.w	#0x19E, %d1
	move.w	%d2, %d4		/* première : x en mot haut, y en mot bas */
	swap	%d4
	move.w	%d3, %d4
	POS	\sx, \sy		/* deuxième entrée */
	move.w	(%a0)+, %d6
	eor.w	%d7, %d6
	ori.w	#0x8000, %d6
	move.w	%d6, (%a3)+
	move.w	(%a0)+, %d6		/* bit 0 : pièce retournée ; bit 5 : première retournée */
	btst	#0, %d6
	beq.s	1f
	addq.w	#2, %d5
1:	btst	#5, %d6
	beq.s	2f
	addq.w	#1, %d5
	eori.w	#0x80, %d1		/* miroir du sprite inversé */
2:	cmpi.b	#0x30, %d5
	bcs.s	3f
	POS	\sx, \sy		/* forme 3 : troisième et quatrième entrées */
	move.w	(%a0)+, %d6
	eor.w	%d7, %d6
	ori.w	#0x8000, %d6
	move.w	%d6, (%a3)+
	move.w	(%a0)+, %d6
	btst	#0, %d6
	beq.s	1f
	addq.w	#4, %d5
1:	POS	\sx, \sy
	move.w	(%a0)+, %d6
	eor.w	%d7, %d6
	ori.w	#0x8000, %d6
	move.w	%d6, (%a3)+
	move.w	(%a0)+, %d6
	btst	#0, %d6
	beq.s	3f
	addq.w	#8, %d5
3:	/* coin : (min(x0, xn), min(y0, yn)) */
	cmp.w	%d3, %d4
	ble.s	4f
	move.w	%d3, %d4
4:	swap	%d4
	cmp.w	%d2, %d4
	ble.s	5f
	move.w	%d2, %d4
5:	swap	%d4
	move.w	%d4, %d6		/* lignes : le bloc touche y = 1..255 XSP */
	subi.w	#97, %d6
	cmpi.w	#254, %d6
	bhi	9f
	swap	%d4
	move.w	%d4, %d6		/* colonnes : x = 1..271 */
	swap	%d4
	subi.w	#97, %d6
	cmpi.w	#286, %d6
	bhi	9f
	move.w	%d0, %d7		/* recherche : crs_spr_quadDe[h .. h + 3], h = (k0 ^ k0 >> 5 ^ desc) & 255 */
	lsr.w	#5, %d7
	eor.w	%d0, %d7
	eor.w	%d5, %d7
	andi.w	#0xFF, %d7
	moveq	#3, %d6
8:	lea	crs_spr_quadDe, %a2
	moveq	#0, %d0
	move.b	(%a2,%d7.w), %d0
	beq.s	10f
	subq.w	#1, %d0			/* emplacement */
	lea	crs_spr_blocDe, %a2
	cmp.b	(%a2,%d0.w), %d5
	bne.s	10f
	add.w	%d0, %d0
	lea	(%a4,%d0.w), %a2	/* clés du cache (au-delà : $FFFF) */
	lea	q_k, %a3
	cmpm.w	(%a3)+, (%a2)+
	bne.s	10f
	cmpm.w	(%a3)+, (%a2)+
	bne.s	10f
	cmpi.b	#0x30, %d5
	bcs.s	6f
	cmpm.w	(%a3)+, (%a2)+
	bne.s	10f
	cmpm.w	(%a3)+, (%a2)+
	beq.s	6f
10:	addq.b	#1, %d7
	dbra	%d6, 8b
	movem.l	%d1/%a0-%a1, -(%sp)	/* absent : crs_spr_charge_bloc(q_k, desc) */
	moveq	#0, %d0
	move.b	%d5, %d0
	move.l	%d0, -(%sp)
	pea	q_k
	jsr	crs_spr_charge_bloc
	addq.l	#8, %sp
	movem.l	(%sp)+, %d1/%a0-%a1
	tst.w	%d0
	bmi.s	9f
	add.w	%d0, %d0
6:	move.w	crs_spr_image, %d7	/* d0 = premier emplacement * 2 */
	lea	(%a5,%d0.w), %a2
	move.w	%d7, (%a2)+
	move.w	%d7, (%a2)+
	cmpi.b	#0x30, %d5
	bcs.s	7f
	move.w	%d7, (%a2)+
	move.w	%d7, (%a2)+
7:	move.w	%d4, (%a1)+
	moveq	#0x30, %d6		/* taille : 32x16, 16x32, 32x32 */
	and.w	%d5, %d6
	lsr.w	#3, %d6
	lea	tailles-2, %a2
	move.w	(%a2,%d6.w), (%a1)+
	move.w	(%a6,%d1.w), %d7
	add.w	%d0, %d7
	add.w	%d0, %d7
	move.w	%d7, (%a1)+
	swap	%d4
	move.w	%d4, (%a1)+
9:	moveq	#1, %d0			/* nombre d'entrées - 1 */
	cmpi.b	#0x30, %d5
	bcs.s	1f
	moveq	#3, %d0
1:	movem.l	(%sp)+, %d4/%d7/%a2-%a3
	rts
.endm
	BLOC	0, 0
	BLOC	0, 1
	BLOC	1, 0
	BLOC	1, 1
tailles:	.word	0x0D00, 0x0700, 0x0F00
.ifdef VERIF_BLOC
	.globl	crs_verif_err, crs_verif_n
bloc_ref:
	movem.l	%d4/%d7/%a2, -(%sp)
	swap	%d7
	move.w	%d2, q_x
	move.w	%d3, q_y
	move.w	(%a0)+, %d0
	eor.w	%d7, %d0
	andi.w	#0x7FFF, %d0
	move.w	%d0, q_k
	move.w	(%a0)+, %d1
	move.w	%d1, %d5
	lsr.w	#1, %d5
	andi.w	#0x30, %d5
	move.w	%d5, q_d
	eor.w	%d4, %d1
	andi.w	#0x19E, %d1
	lea	q_k+2, %a2
	moveq	#0, %d5
1:	addq.w	#1, %d5
	move.w	(%a0)+, %d4
	btst	#0, %d6
	beq.s	2f
	neg.w	%d4
2:	add.w	%d4, %d2
	move.w	(%a0)+, %d4
	btst	#1, %d6
	beq.s	3f
	neg.w	%d4
3:	add.w	%d4, %d3
	move.w	(%a0)+, %d4
	eor.w	%d7, %d4
	move.w	%d4, (%a2)+
	move.w	(%a0)+, %d4
	btst	#0, %d4
	beq.s	4f
	bset	%d5, q_d+1
4:	cmpi.w	#1, %d5
	bne.s	5f
	btst	#5, %d4
	beq.s	5f
	bset	#0, q_d+1
	eori.w	#0x80, %d1
5:	cmpi.w	#0x30, q_d
	bcs.s	6f
	cmpi.w	#3, %d5
	bcs.s	1b
	bra.s	7f
6:	cmpi.w	#1, %d5
	bcs.s	1b
7:	move.w	%d5, -(%sp)
	move.w	q_x, %d4
	cmp.w	%d2, %d4
	ble.s	1f
	move.w	%d2, %d4
1:	move.w	q_y, %d5
	cmp.w	%d3, %d5
	ble.s	2f
	move.w	%d3, %d5
2:	move.w	%d5, %d6
	subi.w	#97, %d6
	cmpi.w	#254, %d6
	bhi	9f
	move.w	%d4, %d6
	subi.w	#97, %d6
	cmpi.w	#286, %d6
	bhi	9f
	move.w	%d0, %d6
	lsr.w	#5, %d6
	eor.w	%d0, %d6
	move.w	q_d, %d7
	eor.w	%d7, %d6
	andi.w	#0xFF, %d6
	move.w	%d6, q_h
	move.w	#3, q_p
8:	move.w	q_h, %d6
	lea	crs_spr_quadDe, %a2
	moveq	#0, %d7
	move.b	(%a2,%d6.w), %d7
	beq.s	10f
	subq.w	#1, %d7
	lea	crs_spr_blocDe, %a2
	move.b	(%a2,%d7.w), %d6
	cmp.b	q_d+1, %d6
	bne.s	10f
	add.w	%d7, %d7
	lea	(%a4,%d7.w), %a2
	move.w	(%sp), %d0
	move.l	%a0, -(%sp)
	lea	q_k, %a0
3:	move.w	(%a0)+, %d6
	bset	#15, %d6
	cmp.w	(%a2)+, %d6
	dbne	%d0, 3b
	movea.l	(%sp)+, %a0
	bne.s	10f
	move.w	%d7, %d6
	bra.s	6f
10:	move.w	q_h, %d6
	addq.w	#1, %d6
	andi.w	#0xFF, %d6
	move.w	%d6, q_h
	subq.w	#1, q_p
	bpl.s	8b
	bra.s	7f
6:	move.w	crs_spr_image, %d7
	lea	(%a5,%d6.w), %a2
	move.w	(%sp), %d0
1:	move.w	%d7, (%a2)+
	dbra	%d0, 1b
	move.w	%d5, (%a1)+
	move.w	q_d, %d0
	lsr.w	#3, %d0
	andi.w	#6, %d0
	lea	tailles-2, %a2
	move.w	(%a2,%d0.w), (%a1)+
	move.w	(%a6,%d1.w), %d7
	add.w	%d6, %d7
	add.w	%d6, %d7
	move.w	%d7, (%a1)+
	move.w	%d4, (%a1)+
	bra.s	9f
7:	movem.l	%d1/%a0-%a1, -(%sp)
	move.w	q_d, %d0
	ext.l	%d0
	move.l	%d0, -(%sp)
	pea	q_k
	jsr	crs_spr_charge_bloc
	addq.l	#8, %sp
	movem.l	(%sp)+, %d1/%a0-%a1
	move.w	%d0, %d6
	bmi.s	9f
	add.w	%d6, %d6
	bra.s	6b
9:	move.w	(%sp)+, %d0
	movem.l	(%sp)+, %d4/%d7/%a2
	rts
/* vérification : ancienne routine puis nouvelle sur le même bloc ; différences comptées dans crs_verif_err */
.macro VERIF sx, sy
verif\sx\()\sy:
	movem.l	%d1-%d7/%a0-%a1, -(%sp)
	moveq	#\sx+2*\sy, %d6
	bsr	bloc_ref
	move.w	%d0, v_d0
	move.w	%d2, v_d2
	move.w	%d3, v_d3
	move.l	%a0, v_a0
	move.l	%a1, v_a1
	movea.l	32(%sp), %a0		/* a1 d'entrée */
	move.l	(%a0)+, v_e
	move.l	(%a0)+, v_e+4
	movem.l	(%sp)+, %d1-%d7/%a0-%a1
	move.l	%a1, -(%sp)
	bsr	bloc\sx\()\sy
	addq.w	#1, crs_verif_n
	cmp.w	v_d0, %d0
	bne	1f
	cmp.w	v_d2, %d2
	bne	1f
	cmp.w	v_d3, %d3
	bne	1f
	cmpa.l	v_a0, %a0
	bne	1f
	cmpa.l	v_a1, %a1
	bne	1f
	cmpa.l	(%sp), %a1
	beq	2f
	move.l	%a0, -(%sp)
	movea.l	4(%sp), %a0
	move.l	(%a0)+, %d6
	cmp.l	v_e, %d6
	bne.s	3f
	move.l	(%a0)+, %d6
	cmp.l	v_e+4, %d6
3:	movea.l	(%sp)+, %a0
	beq	2f
1:	tst.w	crs_verif_err
	bne.s	4f
	movem.l	%d0/%d2/%d3/%a0/%a1, v_bad
	movea.l	(%sp), %a0
	move.l	(%a0)+, v_bad+20
	move.l	(%a0)+, v_bad+24
	movea.l	v_bad+12, %a0
	move.l	-16(%a0), v_bad+28
	move.l	-12(%a0), v_bad+32
	move.l	-8(%a0), v_bad+36
	move.l	-4(%a0), v_bad+40
	lea	v_d0, %a0
	move.l	(%a0)+, v_bad+44
	move.l	(%a0)+, v_bad+48
	move.l	(%a0)+, v_bad+52
	move.l	(%a0)+, v_bad+56
	move.l	(%a0)+, v_bad+60
	move.l	(%a0)+, v_bad+64
	movea.l	v_bad+12, %a0
4:	addq.w	#1, crs_verif_err
2:	addq.l	#4, %sp
	rts
.endm
	VERIF	0, 0
	VERIF	0, 1
	VERIF	1, 0
	VERIF	1, 1
.endif
/* ------------------------------------------------------------------ prologue / épilogue communs */
.macro ENTREE
	movem.l	%d2-%d7/%a2-%a6, -(%sp)
	subq.l	#4, %sp			/* 0(sp) : nombre d'éléments traités ; arguments en 52(sp) et 58(sp) */
	clr.w	(%sp)
	movea.l	crs_spr_slotDe, %a3	/* tableau alloué dans le tas (crs_spr_init) */
	lea	crs_spr_cleDe, %a4
	lea	crs_spr_vuA, %a5
	lea	crs_spr_attr, %a6
	movea.l	crs_spr_out, %a1
	movea.l	crs_spr_out_fin, %a2
.endm

sortie:
	move.l	%a1, crs_spr_out
	moveq	#0, %d0
	move.w	(%sp), %d0
	addq.l	#4, %sp
	movem.l	(%sp)+, %d2-%d7/%a2-%a6
	rts

/* ------------------------------------------------------------------ objets composés (F_02ca5e)
   u16 crs_spr_emet_obj(const CrsObjet *o, u16 n) : renvoie le nombre d'objets affichés entièrement.
   XSP garde une pièce si x < $110 et y < $110 ; l'écran Mega Drive n'en montre qu'une partie.
   Pendant les pièces d'un objet : d4 = index d'attributs de l'objet, d7 = pièces restantes (mot bas) et
   palette de l'objet en position de clé (mot haut). */
.macro BOUCLE opx, opy, moitie=0, sens=0, vsens=0
1:	\opx	(%a0)+, %d2
	\opy	(%a0)+, %d3
.if \moitie == 0
	tst.w	(%a0)			/* bit 15 du motif : paire de pièces côte à côte (tools/paires_frm.py) */
	bmi	95\@f
.endif
.if \moitie
	subq.w	#1, pieces_c		/* effets allégés : une pièce sur N (positions toujours cumulées) */
	bpl	2f
	move.w	pieces_n, pieces_c
.endif
	BORNES	2f
	move.w	(%a0)+, %d0
.if \moitie
	andi.w	#0x7FFF, %d0		/* les paires sont ici affichées pièce par pièce */
.endif
	move.w	(%a0)+, %d1
.if \moitie
	andi.w	#0x19E, %d1		/* bits 0, 5, 6 : codage des blocs (affichés ici pièce par pièce) */
.endif
	eor.w	%d4, %d1
	swap	%d7
	eor.w	%d7, %d0
	swap	%d7
	PIECE	3f
	cmpa.l	%a2, %a1
	bcc	plein
3:	dbra	%d7, 1b
	bra	7f
2:	addq.l	#4, %a0
	dbra	%d7, 1b
	bra	7f
.if \moitie == 0
95\@:	btst	#0, 3(%a0)		/* bit 0 de l'index d'attributs : bloc (2 ou 4 pièces) */
	bne.s	96\@f
	move.w	(%a0)+, %d0		/* pièce de gauche (sans miroir d'objet) */
	move.w	(%a0)+, %d1
	eor.w	%d4, %d1
	\opx	(%a0)+, %d2		/* sa voisine : dx = 16, dy = 0, mêmes attributs */
	addq.l	#2, %a0
	move.w	(%a0)+, %d5
	addq.l	#2, %a0
	swap	%d7
	eor.w	%d7, %d0
	eor.w	%d7, %d5
	swap	%d7
	subq.w	#1, %d7
	moveq	#\sens, %d6
	bsr	paire
	cmpa.l	%a2, %a1
	bcc	plein
	dbra	%d7, 1b
	bra	7f
.ifdef VERIF_BLOC
96\@:	bsr	verif\sens\()\vsens
.else
96\@:	bsr	bloc\sens\()\vsens
.endif
	sub.w	%d0, %d7
	cmpa.l	%a2, %a1
	bcc	plein
	dbra	%d7, 1b
	bra	7f
.endif
.endm

	.globl	crs_spr_emet_obj
crs_spr_emet_obj:
	ENTREE
	bra	8f
0:	movea.l	52(%sp), %a0
	movem.w	(%a0)+, %d2-%d4/%d7	/* x, y, numéro, attributs */
	move.l	%a0, 52(%sp)
	addi.w	#112, %d2
	addi.w	#96, %d3
	lea	crs_xsp_ref, %a0
	move.w	%d4, %d6		/* bit 15 du numéro : effet allégé, une pièce sur N, (N-3)/2 en bits 13-14 (crs_talons.s) */
	andi.w	#0x1FFF, %d4
	lsl.w	#3, %d4
	move.w	0(%a0,%d4.w), %d1	/* nombre de pièces */
	move.l	4(%a0,%d4.w), %d0	/* première pièce */
	lsl.l	#3, %d0
	lea	crs_xsp_frm, %a0
	adda.l	%d0, %a0
	move.w	%d7, %d5		/* d5 = attributs de l'objet (miroirs bits 14/15) */
	move.w	%d1, %d7
	beq	7f
	subq.w	#1, %d7
	swap	%d7
	move.w	%d5, %d7		/* palette de l'objet en position de clé */
	andi.w	#0x0F00, %d7
	lsl.w	#3, %d7
	swap	%d7
	move.w	%d5, %d4		/* index d'attributs de l'objet */
	lsr.w	#7, %d4
	andi.w	#0x1FE, %d4
	tst.w	%d6
	bmi	9f
	btst	#14, %d5
	bne	6f
	tst.w	%d5
	bmi	4f
	BOUCLE	add.w, add.w
4:
	BOUCLE	add.w, sub.w, 0, 0, 1
6:
	tst.w	%d5
	bmi	5f
	BOUCLE	sub.w, add.w, 0, 1
5:
	BOUCLE	sub.w, sub.w, 0, 1, 1
9:	rol.w	#3, %d6		/* bits 13-14 -> 0-1 */
	andi.w	#3, %d6
	add.w	%d6, %d6
	addq.w	#2, %d6			/* N - 1 = 2, 4, 6 ou 8 */
	move.w	%d6, pieces_n		/* N-1 pièces sautées après chaque pièce affichée */
	clr.w	pieces_c
	btst	#14, %d5
	bne	16f
	tst.w	%d5
	bmi	14f
	BOUCLE	add.w, add.w, 1
14:
	BOUCLE	add.w, sub.w, 1
16:
	tst.w	%d5
	bmi	15f
	BOUCLE	sub.w, add.w, 1
15:
	BOUCLE	sub.w, sub.w, 1
7:	addq.w	#1, (%sp)
8:	subq.w	#1, 58(%sp)
	bcc	0b
	bra	sortie
plein:
	/* table pleine pendant cet élément : il ne compte pas comme affiché */
	bra	sortie

/* ------------------------------------------------------------------ sprites simples (F_02c9fe, F_02ca2c)
   u16 crs_spr_emet_spr(const CrsSprite *s, u16 n) : x, y, motif, attributs X68000 bruts */
	.globl	crs_spr_emet_spr
/* Tout en registres : a2 = crs_spr_reduit, d4 = fin de la table, d7 = éléments restants - 1 ; élément en cours =
   n - 1 - d7. */
crs_spr_emet_spr:
	ENTREE
	movea.l	52(%sp), %a0
	move.l	%a2, %d4
	lea	crs_spr_reduit, %a2
	move.w	58(%sp), %d7
	bra	8f
0:	move.w	(%a0)+, %d2
	andi.w	#0x3FF, %d2
	addi.w	#112, %d2
	move.w	(%a0)+, %d3
	andi.w	#0x3FF, %d3
	addi.w	#96, %d3
	move.l	(%a0)+, %d0		/* motif << 16 | attributs */
	BORNES	8f
	move.w	%d0, %d1		/* d1 = attributs X68000 */
	swap	%d0
	andi.w	#0x7FF, %d0
	/* motif réduit (tools/reduit_md.py) : crs_spr_reduit[motif * 4 + V * 2 + H] = motif réduit << 16 |
	   taille | dy << 4 | dx, 0 si le motif est gardé */
	move.w	%d1, %d6
	rol.w	#2, %d6			/* miroirs (bits 14-15) -> bits 0-1 */
	andi.w	#3, %d6
	move.w	%d0, %d5
	add.w	%d5, %d5
	add.w	%d5, %d5
	or.w	%d6, %d5
	add.w	%d5, %d5
	add.w	%d5, %d5
	move.l	(%a2,%d5.w), %d6
	swap	%d6
	tst.w	%d6
	bne.s	2f
	swap	%d1
	move.w	#0x0500, %d1		/* taille en mot haut de d1 */
	swap	%d1
	bra.s	3f
2:	move.w	%d6, %d0
	swap	%d6
	moveq	#15, %d5
	and.w	%d6, %d5
	add.w	%d5, %d2
	move.w	%d6, %d5
	lsr.w	#4, %d5
	andi.w	#15, %d5
	add.w	%d5, %d3
	andi.w	#0x0F00, %d6
	swap	%d1
	move.w	%d6, %d1
	swap	%d1
3:	move.w	%d1, %d5		/* clé = motif | palette << 11 */
	andi.w	#0x0F00, %d5
	lsl.w	#3, %d5
	or.w	%d0, %d5
	lsr.w	#7, %d1			/* index d'attributs */
	andi.w	#0x1FE, %d1
	moveq	#0, %d6
	move.b	(%a3,%d0.w), %d6
	beq.s	11f
	subq.w	#1, %d6
	add.w	%d6, %d6
	cmp.w	(%a4,%d6.w), %d5
	bne.s	14f
	move.w	crs_spr_image, (%a5,%d6.w)
12:	/* d6 = emplacement * 2 */
	move.w	(%a6,%d1.w), %d5	/* priorité, ligne de palette, miroirs, première tuile du cache */
	add.w	%d6, %d5
	add.w	%d6, %d5
	move.w	%d3, (%a1)+
	swap	%d1
	move.w	%d1, (%a1)+
	move.w	%d5, (%a1)+
	move.w	%d2, (%a1)+
	cmpa.l	%d4, %a1
	bcc.s	9f
8:	dbra	%d7, 0b
9:	move.w	58(%sp), %d0
	subq.w	#1, %d0
	sub.w	%d7, %d0
	move.w	%d0, (%sp)
	bra	sortie
14:	move.w	%d0, %d6		/* second emplacement du motif (autre palette) */
	addi.w	#2048, %d6
	move.b	(%a3,%d6.w), %d6
	andi.w	#0xFF, %d6
	beq.s	11f
	subq.w	#1, %d6
	add.w	%d6, %d6
	cmp.w	(%a4,%d6.w), %d5
	bne.s	11f
	move.w	crs_spr_image, (%a5,%d6.w)
	bra.s	12b
11:	bsr	manque
	bpl.s	12b
	bra.s	8b
/* ------------------------------------------------------------------ sprites préparés par le Mega-CD (sub/prep.s : formats)
   u16 crs_spr_emet_prep_spr(const u16 *pieces, u16 n) : comme crs_spr_emet_spr
   u16 crs_spr_emet_prep(const u16 *place, u16 n, const u16 *flux) : comme crs_spr_emet_obj ; s'arrête aussi à un objet non
   préparé (place $FFFF). d4 = fin de la table, d7 = image */
/* d5 = clé, a0 -> index d'attributs, y, taille, x ; \suite : motif impossible à charger, a0 sur la pièce suivante */
.macro PRETE suite
	move.w	%d5, %d0
	andi.w	#0x7FF, %d0
	moveq	#0, %d6
	move.b	(%a3,%d0.w), %d6
	beq.s	91\@f
	subq.w	#1, %d6
	add.w	%d6, %d6
	cmp.w	(%a4,%d6.w), %d5
	beq.s	90\@f
	move.w	%d0, %d6
	addi.w	#2048, %d6
	move.b	(%a3,%d6.w), %d6
	andi.w	#0xFF, %d6
	beq.s	91\@f
	subq.w	#1, %d6
	add.w	%d6, %d6
	cmp.w	(%a4,%d6.w), %d5
	beq.s	90\@f
91\@:	bsr	manque
	bpl.s	90\@f
	addq.l	#8, %a0
	bra	\suite
90\@:	move.w	%d7, (%a5,%d6.w)
	move.w	(%a0)+, %d1
	move.w	(%a6,%d1.w), %d1
	add.w	%d6, %d1
	add.w	%d6, %d1
	move.l	(%a0)+, (%a1)+
	move.w	%d1, (%a1)+
	move.w	(%a0)+, (%a1)+
.endm
	.globl	crs_spr_emet_prep_spr
crs_spr_emet_prep_spr:
	ENTREE
	movea.l	52(%sp), %a0
	move.l	%a2, %d4
	move.w	crs_spr_image, %d7
	move.w	58(%sp), %d3
	bra	8f
0:	move.w	(%a0)+, %d5
	bmi.s	7f
	PRETE	8f
	cmpa.l	%d4, %a1
	bcc.s	9f
8:	dbra	%d3, 0b
9:	move.w	58(%sp), %d0
	subq.w	#1, %d0
	sub.w	%d3, %d0
	move.w	%d0, (%sp)
	bra	sortie
7:	addq.l	#8, %a0
	dbra	%d3, 0b
	bra.s	9b

	.globl	crs_spr_emet_prep
crs_spr_emet_prep:
	ENTREE
	move.l	%a2, %d4
	move.w	crs_spr_image, %d7
	bra	8f
0:	movea.l	52(%sp), %a2
	moveq	#0, %d0
	move.w	(%a2)+, %d0
	cmpi.w	#0xFFFF, %d0
	beq	sortie
	move.l	%a2, 52(%sp)
	movea.l	60(%sp), %a0
	adda.l	%d0, %a0
1:	move.w	(%a0)+, %d5
	bmi.s	3f
	PRETE	1b
	cmpa.l	%d4, %a1
	bcs.s	1b
	bra	sortie
3:	cmpi.w	#0x8001, %d5
	beq.s	20f
	cmpi.w	#0xFFFF, %d5
	bne	30f
	addq.w	#1, (%sp)
8:	subq.w	#1, 58(%sp)
	bcc	0b
	bra	sortie
	/* paire (voir « paire ») : d2, d3 = clés dans l'ordre de rangement */
20:	move.w	(%a0)+, %d2
	move.w	(%a0)+, %d3
	move.w	%d2, %d0
	andi.w	#0x7FF, %d0
	moveq	#0, %d6
	move.b	(%a3,%d0.w), %d6
	beq.s	5f
	subq.w	#1, %d6
	add.w	%d6, %d6
	lea	(%a4,%d6.w), %a2
	cmp.w	(%a2), %d2
	bne.s	4f
	cmp.w	2(%a2), %d3
	beq.s	6f
4:	tst.w	%d6
	beq.s	5f
	subq.w	#2, %d6
	cmp.w	-(%a2), %d2
	bne.s	5f
	cmp.w	2(%a2), %d3
	beq.s	6f
5:	movem.l	%a0-%a1, -(%sp)
	moveq	#0, %d6
	move.w	%d2, %d6
	lsr.w	#8, %d6
	lsr.w	#3, %d6
	move.l	%d6, -(%sp)
	moveq	#0, %d6
	move.w	%d3, %d6
	andi.w	#0x7FF, %d6
	move.l	%d6, -(%sp)
	moveq	#0, %d6
	move.w	%d0, %d6
	move.l	%d6, -(%sp)
	jsr	crs_spr_charge2
	lea	12(%sp), %sp
	movem.l	(%sp)+, %a0-%a1
	move.w	%d0, %d6
	bpl.s	7f
	addq.l	#6, %a0
	bra	1b
7:	add.w	%d6, %d6
6:	move.w	%d7, (%a5,%d6.w)
	move.w	%d7, 2(%a5,%d6.w)
	move.w	(%a0)+, %d1
	move.w	(%a6,%d1.w), %d1
	add.w	%d6, %d1
	add.w	%d6, %d1
	move.w	(%a0)+, (%a1)+
	move.w	#0x0D00, (%a1)+
	move.w	%d1, (%a1)+
	move.w	(%a0)+, (%a1)+
	cmpa.l	%d4, %a1
	bcs	1b
	bra	sortie
	/* bloc : d2 = desc, d3 = case ; a0 -> index, y, taille, x, clés */
30:	move.w	(%a0)+, %d2
	move.w	(%a0)+, %d3
	moveq	#3, %d6
31:	lea	crs_spr_quadDe, %a2
	moveq	#0, %d0
	move.b	(%a2,%d3.w), %d0
	beq.s	32f
	subq.w	#1, %d0
	lea	crs_spr_blocDe, %a2
	cmp.b	(%a2,%d0.w), %d2
	bne.s	32f
	add.w	%d0, %d0
	lea	(%a4,%d0.w), %a2
	move.l	8(%a0), %d1
	cmp.l	(%a2)+, %d1
	bne.s	32f
	cmpi.b	#0x30, %d2
	bcs.s	33f
	move.l	12(%a0), %d1
	cmp.l	(%a2), %d1
	beq.s	33f
32:	addq.b	#1, %d3
	dbra	%d6, 31b
	movem.l	%a0-%a1, -(%sp)
	moveq	#0, %d0
	move.b	%d2, %d0
	move.l	%d0, -(%sp)
	pea	8(%a0)
	jsr	crs_spr_charge_bloc
	addq.l	#8, %sp
	movem.l	(%sp)+, %a0-%a1
	add.w	%d0, %d0
	bpl.s	33f
	lea	12(%a0), %a0
	cmpi.b	#0x30, %d2
	bcs	1b
	addq.l	#4, %a0
	bra	1b
33:	lea	(%a5,%d0.w), %a2		/* d0 = premier emplacement * 2 */
	move.w	%d7, (%a2)+
	move.w	%d7, (%a2)+
	move.w	(%a0)+, %d1
	move.w	(%a6,%d1.w), %d1
	add.w	%d0, %d1
	add.w	%d0, %d1
	move.l	(%a0)+, (%a1)+
	move.w	%d1, (%a1)+
	move.w	(%a0)+, (%a1)+
	addq.l	#4, %a0
	cmpi.b	#0x30, %d2
	bcs.s	34f
	move.w	%d7, (%a2)+
	move.w	%d7, (%a2)+
	addq.l	#4, %a0
34:	cmpa.l	%d4, %a1
	bcs	1b
	bra	sortie
/* ------------------------------------------------------------------ liens de la table
   void crs_spr_liens(VDPSprite *t, u16 n) : entrée i -> i + 1, la dernière -> 0 (n >= 1) */
	.globl	crs_spr_liens
crs_spr_liens:
	movea.l	4(%sp), %a0
	move.w	10(%sp), %d1
	addq.l	#3, %a0
	moveq	#1, %d0
	subq.w	#2, %d1
	bmi.s	2f
1:	move.b	%d0, (%a0)+
	addq.l	#7, %a0
	addq.b	#1, %d0
	dbra	%d1, 1b
2:	clr.b	(%a0)
	rts

/* crs_spr_liens_sh(VDPSprite *t, u16 n) : liens, comme crs_spr_liens, en mode shadow/highlight. Les sprites
   passent en priorité haute (sinon assombris par le décor) et passeraient donc devant le HUD (plan window,
   x >= 256, x matériel >= 384 ; la priorité est déjà dans crs_spr_attr, voir crs_spr_mode_sh) : ceux qui débordent sont rognés par colonnes de 8 px (une colonne qui
   déborde, même d'un pixel, est retirée : le HUD reste net), ceux qui sont entièrement au-delà sont cachés
   (y = 0). En miroir
   horizontal, les colonnes gardées sont les dernières du motif : la première tuile avance de (colonnes
   retirées x hauteur). */
	.globl	crs_spr_liens_sh
crs_spr_liens_sh:
	movea.l	4(%sp), %a0
	move.w	10(%sp), %d1
	movem.l	%d2-%d4, -(%sp)
	moveq	#1, %d0
	subq.w	#1, %d1
1:	move.b	%d0, 3(%a0)
	cmpi.w	#384 - 32, 6(%a0)	/* cas courant : loin du bord, même à 32 px de large */
	bhi.s	3f
	addq.l	#8, %a0
	addq.b	#1, %d0
	dbra	%d1, 1b
	bra.s	6f
3:	move.w	6(%a0), %d2
	cmpi.w	#384, %d2
	bhs.s	5f
	moveq	#0, %d3
	move.b	2(%a0), %d3		/* taille : largeur - 1 (bits 2-3), hauteur - 1 (bits 0-1) */
	move.w	%d3, %d4
	andi.w	#0x0C, %d4
	add.w	%d4, %d4		/* (largeur - 1) * 8 */
	add.w	%d2, %d4
	subi.w	#384 - 8, %d4		/* débordement en pixels */
	ble.s	4f
	addq.w	#7, %d4
	lsr.w	#3, %d4			/* colonnes retirées */
	beq.s	4f
	move.w	%d3, %d2
	lsr.w	#2, %d2			/* largeur - 1 */
	cmp.w	%d2, %d4
	bhi.s	5f
	sub.w	%d4, %d2
	lsl.w	#2, %d2
	andi.w	#3, %d3
	or.w	%d3, %d2
	move.b	%d2, 2(%a0)
	btst	#3, 4(%a0)		/* miroir horizontal (bit 11) */
	beq.s	4f
	addq.w	#1, %d3
	mulu.w	%d3, %d4
	add.w	%d4, 4(%a0)
	bra.s	4f
5:	clr.w	(%a0)
4:	addq.l	#8, %a0
	addq.b	#1, %d0
	dbra	%d1, 1b
6:	clr.b	-5(%a0)
	movem.l	(%sp)+, %d2-%d4
	rts

/* une pièce sur N (objets d'effets allégés) : pas (N-1) et compteur */
	.bss
	.even
pieces_n:	.space	2
pieces_c:	.space	2
q_x:	.space	2
	.even
.ifdef VERIF_BLOC
v_d0:	.space	2
v_d2:	.space	2
v_d3:	.space	2
v_a0:	.space	4
v_a1:	.space	4
v_e:	.space	8
crs_verif_err:	.space	2
crs_verif_n:	.space	2
v_bad:	.space	68
.endif
q_y:	.space	2
q_k:	.space	8
q_d:	.space	2
q_h:	.space	2
q_p:	.space	2
	.text
