OUTPUT_ARCH(m68k)
/* memoire du deuxieme processeur : 0-3FF debut de la ROM (protege), 400-FFFF variables, 10000 programme, puis le code et
   les donnees d'origine (adr.ld, relogeur.py) ; pile en 80000. Banque d'echange en C0000 (cd_partage.h). */
MEMORY { sys : ORIGIN = 0, LENGTH = 8  vive : ORIGIN = 0x400, LENGTH = 0x9C00  prog : ORIGIN = 0x10000, LENGTH = 0x4000 }
INCLUDE sub/adr.ld
crs_spr_tampon = 0xC0000;
crs_obj_tampon = 0xC0810;
crs_spre_tampon = 0xC0C20;
crs_obje_tampon = 0xC1030;
crs_sprt_tampon = 0xC1240;
crs_ch_tampon = 0xC1450;
SECTIONS {
  .debut 0 : { *(.text.debut) } > sys
  .bss 0x400 (NOLOAD) : { _debbss = .; *(.bss .bss.*) *(COMMON) . = ALIGN(4); _finbss = .; } > vive
  .text 0x10000 : { *(.text.depart) *(.text .text.*) *(.rodata .rodata.*) . = ALIGN(4); *(.data .data.*) . = ALIGN(4); _fin = .; } > prog
  /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
