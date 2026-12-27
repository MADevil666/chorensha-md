/* programme du deuxième processeur du Mega-CD : ce que crs.c y trouve à la place de l'affichage, du son et de la manette */
#ifndef SUB_H
#define SUB_H
void sub_resultats(void);
extern u16 sub_joy;
extern u32 crs_profil_n;
#define JOY_readJoypad(j)       sub_joy
#endif
