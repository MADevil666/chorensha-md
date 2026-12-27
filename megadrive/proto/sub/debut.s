| deuxieme processeur du Mega-CD : pile et adresse de depart (0 a 7 de sa memoire), puis le depart lui-meme
	.section .text.debut,"ax"
	.globl	debut
	.long	0x00080000, debut
	.section .text.depart,"ax"
debut:	move.w	#0x2700,%sr
	move.w	#0,0xFFFF8032			| aucune interruption
	lea	_debbss,%a0
	move.l	#_finbss,%d0
	sub.l	%a0,%d0
	lsr.l	#2,%d0
1:	clr.l	(%a0)+
	subq.l	#1,%d0
	bne.s	1b
	jsr	principal
1:	bra.s	1b
