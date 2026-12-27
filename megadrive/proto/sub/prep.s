/*
	Sprites préparés par le deuxième processeur du Mega-CD (sub/sub.c) pour crs_spr_a.s (crs_spr_emet_prep*) : les mêmes
	calculs que crs_spr_emet_obj et crs_spr_emet_spr (positions, bornes, miroirs, clés), sans le cache des motifs, que le
	principal garde.
	Une pièce : clé, index d'attributs, y, taille, x. Clé $FFFF : hors écran (sprites simples) ou fin (objets).
	Objets, en plus : paire = $8001, clé 1, clé 2, index, y, x ;
	bloc = $8002 (2 pièces) ou $8004, desc, case de recherche, index, y, taille, x, puis ses 2 ou 4 clés.
*/
	.text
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

/* a0 -> clé de la gauche ; d2, d3 : sa position */
.macro PAIRE sx, sens
	move.w	(%a0)+, %d0
	move.w	(%a0)+, %d1
	eor.w	%d4, %d1
.if \sx
	sub.w	(%a0)+, %d2
.else
	add.w	(%a0)+, %d2
.endif
	addq.l	#2, %a0
	move.w	(%a0)+, %d5
	addq.l	#2, %a0
	swap	%d7
	eor.w	%d7, %d0
	eor.w	%d7, %d5
	swap	%d7
	subq.w	#1, %d7
	move.w	%d3, %d6
	subi.w	#17+96, %d6
	cmpi.w	#238, %d6
	bhi.s	99\@f
	/* ordre de rangement : échangé si « B à gauche » (sens) et miroir du sprite diffèrent */
	btst	#7, %d1
.if \sens
	bne.s	98\@f
.else
	beq.s	98\@f
.endif
	exg	%d0, %d5
98\@:	move.w	%d2, %d6
.if \sens == 0
	subi.w	#16, %d6
.endif
	move.w	%d6, %a5
	subi.w	#112-15, %d6
	cmpi.w	#270, %d6
	bhi.s	99\@f
	move.w	#0x8001, (%a1)+
	andi.w	#0x7FFF, %d0
	move.w	%d0, (%a1)+
	andi.w	#0x7FFF, %d5
	move.w	%d5, (%a1)+
	move.w	%d1, (%a1)+
	move.w	%d3, (%a1)+
	move.w	%a5, (%a1)+
99\@:
.endm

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
/* comme BLOC de crs_spr_a.s ; les clés vont directement à leur place dans la sortie ; d0 = nombre d'entrées - 1 */
.macro BLOC sx, sy
bloc\sx\()\sy:
	movem.l	%d4/%d7, -(%sp)
	swap	%d7
	lea	14(%a1), %a5
	move.w	(%a0)+, %d0
	eor.w	%d7, %d0
	move.w	%d0, (%a5)+
	move.w	(%a0)+, %d1
	moveq	#0x60, %d5
	and.w	%d1, %d5
	lsr.w	#1, %d5
	eor.w	%d4, %d1
	andi.w	#0x19E, %d1
	move.w	%d2, %d4
	swap	%d4
	move.w	%d3, %d4
	POS	\sx, \sy
	move.w	(%a0)+, %d6
	eor.w	%d7, %d6
	ori.w	#0x8000, %d6
	move.w	%d6, (%a5)+
	move.w	(%a0)+, %d6
	btst	#0, %d6
	beq.s	1f
	addq.w	#2, %d5
1:	btst	#5, %d6
	beq.s	2f
	addq.w	#1, %d5
	eori.w	#0x80, %d1
2:	cmpi.b	#0x30, %d5
	bcs.s	3f
	POS	\sx, \sy
	move.w	(%a0)+, %d6
	eor.w	%d7, %d6
	ori.w	#0x8000, %d6
	move.w	%d6, (%a5)+
	move.w	(%a0)+, %d6
	btst	#0, %d6
	beq.s	1f
	addq.w	#4, %d5
1:	POS	\sx, \sy
	move.w	(%a0)+, %d6
	eor.w	%d7, %d6
	ori.w	#0x8000, %d6
	move.w	%d6, (%a5)+
	move.w	(%a0)+, %d6
	btst	#0, %d6
	beq.s	3f
	addq.w	#8, %d5
3:	cmp.w	%d3, %d4
	ble.s	4f
	move.w	%d3, %d4
4:	swap	%d4
	cmp.w	%d2, %d4
	ble.s	5f
	move.w	%d2, %d4
5:	swap	%d4
	move.w	%d4, %d6
	subi.w	#97, %d6
	cmpi.w	#254, %d6
	bhi.s	9f
	swap	%d4
	move.w	%d4, %d6
	swap	%d4
	subi.w	#97, %d6
	cmpi.w	#286, %d6
	bhi.s	9f
	move.w	%d0, %d7
	lsr.w	#5, %d7
	eor.w	%d0, %d7
	eor.w	%d5, %d7
	andi.w	#0xFF, %d7
	moveq	#0x30, %d6
	and.w	%d5, %d6
	move.w	#0x8002, %d0
	cmpi.w	#0x30, %d6
	bne.s	6f
	move.w	#0x8004, %d0
6:	move.w	%d0, (%a1)+
	move.w	%d5, (%a1)+
	move.w	%d7, (%a1)+
	move.w	%d1, (%a1)+
	move.w	%d4, (%a1)+
	lsr.w	#3, %d6
	lea	tailles-2, %a4
	move.w	(%a4,%d6.w), (%a1)+
	swap	%d4
	move.w	%d4, (%a1)+
	movea.l	%a5, %a1
9:	moveq	#1, %d0
	cmpi.b	#0x30, %d5
	bcs.s	1f
	moveq	#3, %d0
1:	movem.l	(%sp)+, %d4/%d7
	rts
.endm
	BLOC	0, 0
	BLOC	0, 1
tailles:	.word	0x0D00, 0x0700, 0x0F00
	BLOC	1, 0
	BLOC	1, 1

.macro BOUCLE opx, opy, moitie=0, sens=0, vsens=0
1:	\opx	(%a0)+, %d2
	\opy	(%a0)+, %d3
.if \moitie == 0
	tst.w	(%a0)
	bmi	95\@f
.else
	subq.w	#1, pieces_c
	bpl.s	2f
	move.w	pieces_n, pieces_c
.endif
	BORNES	2f
	move.w	(%a0)+, %d0
	move.w	(%a0)+, %d1
.if \moitie
	andi.w	#0x7FFF, %d0
	andi.w	#0x19E, %d1
.endif
	eor.w	%d4, %d1
	swap	%d7
	eor.w	%d7, %d0
	swap	%d7
	move.w	%d0, (%a1)+
	move.w	%d1, (%a1)+
	move.w	%d3, (%a1)+
	move.w	#0x0500, (%a1)+
	move.w	%d2, (%a1)+
	dbra	%d7, 1b
	bra	7f
2:	addq.l	#4, %a0
	dbra	%d7, 1b
	bra	7f
.if \moitie == 0
95\@:	btst	#0, 3(%a0)
	bne.s	96\@f
	PAIRE	\sens, \sens
	dbra	%d7, 1b
	bra	7f
96\@:	bsr	bloc\sens\()\vsens
	sub.w	%d0, %d7
	dbra	%d7, 1b
	bra	7f
.endif
.endm

/* u16 *prep_obj(const CrsObjet *o, u16 n, u16 *place, u16 *flux, u16 *fin, u16 *debut) : place[i] = position (octets) des
   pièces de l'objet i depuis « debut », $FFFF si le principal doit le décomposer ; renvoie la fin du flux */
	.globl	prep_obj
prep_obj:
	movem.l	%d2-%d7/%a2-%a6, -(%sp)		/* arguments à partir de 48(sp) */
	movea.l	48(%sp), %a3
	movea.l	56(%sp), %a2
	movea.l	60(%sp), %a1
	bra	8f
0:	movem.w	(%a3)+, %d2-%d4/%d7
	addi.w	#112, %d2
	addi.w	#96, %d3
	move.w	%d4, %d6
	andi.w	#0x1FFF, %d4
	cmpi.w	#CDM_REF_N, %d4
	bcc	absent
	add.w	%d4, %d4
	add.w	%d4, %d4
	lea	CDM_REF, %a0
	move.l	(%a0,%d4.w), %d0		/* nombre de pièces << 24 | adresse ; 0 : objet laissé au principal */
	beq	absent
	movea.l	%d0, %a0
	rol.l	#8, %d0
	andi.w	#0xFF, %d0
	move.w	%d0, %d1			/* place au pire : 10 octets par pièce, et la fin */
	add.w	%d1, %d1
	add.w	%d1, %d1
	add.w	%d0, %d1
	add.w	%d1, %d1
	lea	2(%a1,%d1.w), %a4
	cmpa.l	64(%sp), %a4
	bhi	absent
	move.l	%a1, %d1
	sub.l	68(%sp), %d1
	move.w	%d1, (%a2)+
	move.w	%d7, %d5
	move.w	%d0, %d7
	subq.w	#1, %d7
	swap	%d7
	move.w	%d5, %d7
	andi.w	#0x0F00, %d7
	lsl.w	#3, %d7
	swap	%d7
	move.w	%d5, %d4
	lsr.w	#7, %d4
	andi.w	#0x1FE, %d4
	tst.w	%d6
	bmi	9f
	btst	#14, %d5
	bne	6f
	tst.w	%d5
	bmi	4f
	BOUCLE	add.w, add.w
4:	BOUCLE	add.w, sub.w, 0, 0, 1
6:	tst.w	%d5
	bmi	5f
	BOUCLE	sub.w, add.w, 0, 1
5:	BOUCLE	sub.w, sub.w, 0, 1, 1
9:	rol.w	#3, %d6
	andi.w	#3, %d6
	add.w	%d6, %d6
	addq.w	#2, %d6
	move.w	%d6, pieces_n
	clr.w	pieces_c
	btst	#14, %d5
	bne	16f
	tst.w	%d5
	bmi	14f
	BOUCLE	add.w, add.w, 1
14:	BOUCLE	add.w, sub.w, 1
16:	tst.w	%d5
	bmi	15f
	BOUCLE	sub.w, add.w, 1
15:	BOUCLE	sub.w, sub.w, 1
absent:	move.w	#0xFFFF, (%a2)+
	bra.s	8f
7:	move.w	#0xFFFF, (%a1)+
8:	subq.w	#1, 54(%sp)
	bcc	0b
	move.l	%a1, %d0
	movem.l	(%sp)+, %d2-%d7/%a2-%a6
	rts

/* void prep_spr(const CrsSprite *s, u16 n, u16 *sortie) */
	.globl	prep_spr
prep_spr:
	movem.l	%d2-%d7/%a2-%a3, -(%sp)
	movea.l	36(%sp), %a0
	move.w	42(%sp), %d7
	movea.l	44(%sp), %a1
	lea	CDM_REDUIT, %a2
	bra	8f
0:	move.w	(%a0)+, %d2
	andi.w	#0x3FF, %d2
	addi.w	#112, %d2
	move.w	(%a0)+, %d3
	andi.w	#0x3FF, %d3
	addi.w	#96, %d3
	move.w	(%a0)+, %d0
	move.w	(%a0)+, %d1
	BORNES	7f
	andi.w	#0x7FF, %d0
	move.w	#0x0500, %d4
	move.w	%d0, %d5			/* motif réduit : u16 [motif] = position de ses 4 mots longs (V * 2 + H), 0 : aucun */
	add.w	%d5, %d5
	move.w	(%a2,%d5.w), %d5
	beq.s	3f
	move.w	%d1, %d6
	rol.w	#2, %d6
	andi.w	#3, %d6
	add.w	%d6, %d6
	add.w	%d6, %d6
	add.w	%d6, %d5
	move.w	(%a2,%d5.w), %d0
	move.w	2(%a2,%d5.w), %d4
	moveq	#15, %d5
	and.w	%d4, %d5
	add.w	%d5, %d2
	move.w	%d4, %d5
	lsr.w	#4, %d5
	andi.w	#15, %d5
	add.w	%d5, %d3
	andi.w	#0x0F00, %d4
3:	move.w	%d1, %d5
	andi.w	#0x0F00, %d5
	lsl.w	#3, %d5
	or.w	%d0, %d5
	move.w	%d5, (%a1)+
	lsr.w	#7, %d1
	andi.w	#0x1FE, %d1
	move.w	%d1, (%a1)+
	move.w	%d3, (%a1)+
	move.w	%d4, (%a1)+
	move.w	%d2, (%a1)+
8:	dbra	%d7, 0b
	movem.l	(%sp)+, %d2-%d7/%a2-%a3
	rts
7:	move.w	#0xFFFF, (%a1)
	lea	10(%a1), %a1
	dbra	%d7, 0b
	movem.l	(%sp)+, %d2-%d7/%a2-%a3
	rts
	.bss
	.even
pieces_n:	.space	2
pieces_c:	.space	2
	.text
