/* Moteur de défilement du décor (F_0056ae) : inclus par decor.c et par le deuxième processeur du Mega-CD (sub/sub.c),
   qui fait le même calcul sans rien dessiner. Inclus deux fois : variables, puis (DECOR_COUCHE) couche_image, qui
   appelle dessine_bloc(couche, colonne, tranche, rang). */
#ifndef DECOR_COUCHE
/* variables d'origine, indexées par couche */
#define CIBLE(i)        CRS_L(CRS_OFF_decor_cible0 + 4 * (i))
#define VIT(i)          CRS_L(CRS_OFF_decor_vit0 + 4 * (i))
#define POS(i)          CRS_L(CRS_OFF_decor_pos0 + 4 * (i))
#define ECRAN(i)        CRS_W(CRS_OFF_decor_ecran0 + 2 * (i))
#define CURSEUR(i)      CRS_W(CRS_OFF_decor_curseur0 + 2 * (i))
#define FIN(i)          CRS_W(CRS_OFF_decor_fin0 + 2 * (i))
#define ATTENTE(i)      CRS_W(CRS_OFF_decor_attente0 + 2 * (i))
#define DEBUT(i)        CRS_W(CRS_OFF_decor_debut0 + 2 * (i))
#define SUIV_DEBUT(i)   CRS_W(CRS_OFF_decor_suiv_debut0 + 2 * (i))
#define SUIV_FIN(i)     CRS_W(CRS_OFF_decor_suiv_fin0 + 2 * (i))
#define BANQUE          CRS_W(CRS_OFF_decor_banque)
#else
/* F_0056ae, même arithmétique que l'original (mots de 16 bits) */
static void couche_image(u16 i)
{
	s32 v = VIT(i), cible = CIBLE(i);
	if (v < cible) v++;
	if (v > cible) v--;
	VIT(i) = v;
	s32 ancienne = POS(i);
	s32 nouvelle = ancienne + v;
	POS(i) = nouvelle;
	s16 nouv = (s16)(nouvelle >> 8), anc = (s16)(ancienne >> 8);
	s16 ecran = ECRAN(i);
	s16 curseur = CURSEUR(i);
	s16 n1 = ~(s16)(nouv - anc);          /* nombre de lignes franchies - 1 */
	for (s16 d6 = n1; d6 >= 0; d6--)
	{
		s16 l = ecran - n1 + d6;
		if (l & 3) continue;
		u16 col = (l >> 2) & 7;
		s16 rang = curseur >> 5;
		dessine_bloc(i, col, ((l >> 5) - 2) & 15, rang);
		if (col == 0)
		{
			if (rang == FIN(i))
			{
				if (ATTENTE(i))
				{
					ATTENTE(i) = 0;
					rang = SUIV_DEBUT(i);
					FIN(i) = SUIV_FIN(i);
					DEBUT(i) = rang;
				}
				else rang = DEBUT(i);
			}
			rang--;
			curseur = rang << 5;
		}
	}
	ECRAN(i) = ecran + (n1 < -1 ? 0 : (s16)(nouv - anc));
	CURSEUR(i) = curseur;
}
#endif
