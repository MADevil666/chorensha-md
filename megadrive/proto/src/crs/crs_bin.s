/*
	Code et données d'origine de SZ2.X (Cho Ren Sha 68k), placés tels quels dans la ROM.
	Les adresses absolues qu'ils contiennent sont recalculées après l'édition de liens par
	tools/recomp/relogeur.py (commande patch), qui écrit directement dans out/rom.bin.
	Fichiers produits par « relogeur.py prepare » dans res/crs/.
*/
	.section .rodata

	.balign 4
	.globl	crs_texte
crs_texte:
	.incbin	"res/crs/crs_texte.bin"

	.balign 4
	.globl	crs_donnees
crs_donnees:
	.incbin	"res/crs/crs_donnees.bin"

	.balign 4
	.globl	crs_ram_init
crs_ram_init:
	.incbin	"res/crs/crs_ram_init.bin"

/* tampon du replay : commence à l'adresse impaire $061ffb dans l'original, on garde la parité */
	.balign 2
	.byte	0
	.globl	crs_replay_zone
crs_replay_zone:
	.incbin	"res/crs/replay_zone.bin"	/* début : directions */
	.balign 2
	.globl	crs_replay_fin
crs_replay_fin:					/* fin : boutons, lus à rebours (adresse paire comme $0817fc) */
	.incbin	"res/crs/replay_fin.bin"
	.balign 2

/* programme du deuxième processeur du Mega-CD (sub/mk.py) et table des adresses à y recalculer (relogeur.py sub) */
	.globl	crs_sub_bin, crs_sub_bin_fin, crs_sub_reloc, crs_sub_reloc_fin
crs_sub_bin:
	.incbin	"res/crs/sub.bin"
	.balign 2
crs_sub_bin_fin:
crs_sub_reloc:
	.incbin	"res/crs/sub_reloc.bin"
	.balign 2
crs_sub_reloc_fin:

/* données de la bibliothèque XSP construites par SZ2.X au chargement (tools/xsp_extrait.py) :
   motifs 16x16 (128 octets), objets composés (REF) et leurs pièces (FRM) */
	.balign 2
	.globl	crs_xsp_pcg
crs_xsp_pcg:
	.incbin	"res/crs/xsp_pcg_r.bin"	/* + motifs réduits : tools/reduit_md.py */
	.balign 2
	.globl	crs_xsp_ref
crs_xsp_ref:
	.incbin	"res/crs/xsp_ref_md.bin"	/* nombres de pièces des objets allégés : tools/paires_frm.py */
	.balign 2
	.globl	crs_xsp_frm
crs_xsp_frm:
	.incbin	"res/crs/xsp_frm_md.bin"	/* pièces regroupées par paires : tools/paires_frm.py */
	.balign 2
/* effets pré-composés : tuiles des gros sprites (tools/precompose_md.py, crs_spr.c) */
	.globl	crs_pre_tuiles
crs_pre_tuiles:
	.incbin	"res/crs/pre_tuiles.bin"
	.balign 2

/* motifs déjà convertis vers les palettes Mega Drive (tools/sprites_md.py) et leur index [palette][motif] */
	.balign 2
	.globl	crs_spr_conv_rom
crs_spr_conv_rom:
	.incbin	"res/crs/spr_conv_r.bin"	/* + motifs réduits */
	.balign 2
	.globl	crs_spr_conv_miroir
crs_spr_conv_miroir:
	.incbin	"res/crs/spr_conv_miroir.bin"	/* motifs retournés : tools/miroir_conv.py */
	.globl	crs_spr_conv_miroir_fin
crs_spr_conv_miroir_fin:
	.balign 2
	.globl	crs_spr_index
crs_spr_index:
	.incbin	"res/crs/spr_index_r.bin"	/* + motifs réduits */
	.balign 2
	.globl	crs_spr_reduit
crs_spr_reduit:
	.incbin	"res/crs/spr_reduit.bin"	/* sprites simples réduits : tools/reduit_md.py */
	.balign 2

/* police de la couche texte (tools/police_md.py) */
	.balign 2
	.globl	crs_police
crs_police:
	.incbin	"res/crs/police.bin"

/* D_0904fc : chemins des vaisseaux en file du stage 3 (F_015ee8 les calcule au début du stage, F_015b84 les
   suit) : 0x732 couples (x, y), 7368 octets. Le contenu ne dépend que de constantes du programme : table
   relevée sur l'original (MAME, après F_015ee8) et mise en ROM pour ne pas prendre 7 Ko de RAM. Les
   écritures de F_015ee8 vers la ROM restent sans effet. */
	.balign 2
	.globl	crs_chemins
crs_chemins:
	.incbin	"res/crs/chemins.bin"
