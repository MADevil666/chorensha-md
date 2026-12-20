# Désassemblage de SZ2.X (Cho Ren Sha 68k v1.10)

Généré par `tools\disasm\dis68k.py` (capstone, dans `outils_dev\venv`) :

    outils_dev\venv\Scripts\python.exe -I tools\disasm\dis68k.py original\x68000\extrait\CRS68K\SZ2.X extraction\desassemblage tools\disasm\noms.json

| Fichier | Contenu |
|---|---|
| `sz2.s` | listing complet commenté (adresses base 0, appels DOS/IOCS nommés, registres matériels annotés) |
| `fonctions.txt` | 675 fonctions : taille, nombre d'appelants, chaînes et registres matériels utilisés |
| `appels_systeme.txt` | tous les appels Human68k (DOS, IOCS, pilote son) |
| `chaines.txt` | chaînes de texte trouvées |
| `base.json` | données brutes (fonctions, appelants, tables de saut) pour les autres outils |

Pour renommer : compléter `tools\disasm\noms.json` puis relancer (le listing est régénéré en 2 s).

## Structure du programme

- Exécutable Human68k : code `$3C104` octets, données `$DEB0`, bss `$48C56`, 8454 relocations.
- Écrit en C, compilé avec XC v2.00 (SHARP/Hudson). Contient zlib et un lecteur tar (pour `assets.tgz`).
- 89 % de la section code est décodée. Le reste est surtout des tables et des données placées dans le code.
- Sous MAME (démo, 1 Mo de RAM), le programme est chargé à `$065AE0`. Adresse MAME = adresse du listing + `$065AE0`.

## Fonctions identifiées

| Adresse | Nom | Rôle |
|---|---|---|
| 0398fc | demarrage | démarrage de la bibliothèque C, puis main |
| 0038a2 | boucle_jeu | boucle d'une partie (pause, game over, infos debug) |
| 02cbda | attente_image | attente de la synchro : 21 % du CPU en démo |
| 005224 | chargement_donnees | assets.tgz, palettes, DEMO.REP, SCORE.DAT |
| 0053ba | chargement_carte | map.bg0/bg1/chp, bg_pcg.sp |
| 005a3a | init_video | CRTC et palettes graphiques |
| 02e0ca | xsp_affichage (?) | envoi des sprites au matériel (XSP) |
| 000c9c | lecture_replay | lecture de DEMO.REP (14 octets de réglages + entrées) |
| 0029b8 | menu_cache | menu caché « kakushi mode » |

## Réglages du menu caché (valeurs par défaut)

VWAIT=1, MUTEKI (invincibilité)=0, STAGE=1, TD_SPEED=$10, JK_SPEED=$30, BOSS_ONLY=0, DEBUG_MODE=0.

Ces réglages sont recopiés en tête de chaque replay (`D_04a0ce`, 14 octets). Pour rejouer DEMO.REP à l'identique sur Mega Drive, il faudra appliquer les mêmes réglages.

## Profil d'exécution (démo, niveau 1, 60 images)

Obtenu avec `tools\mame\trace_cpu.lua` et `tools\disasm\profil_trace.py`. Résultat dans `extraction\trace_cpu\profil.txt`.

- 134 fonctions s'exécutent en jeu, sur 675.
- En dehors de l'attente de synchro, les plus coûteuses sont :
  - F_02cf40 et F_02ca5e : probablement le moteur de sprites XSP ;
  - F_02f3cc ;
  - F_006470, F_0112cc, F_011198, F_0188d0 : candidats pour les objets (vaisseau, tirs, ennemis).

## Vaisseau (vérifié sous MAME pendant la démo : 99,2 % des images prédites exactement)

- `vaisseau_deplacement` (F_005e50) et `vaisseau_tir` (F_006470).
- Position (`vaisseau_x` et `vaisseau_y`) en 1/64 de pixel. Bornes : X de $400 à $4000 (16 à 256 px), Y de $400 à $3F00 (16 à 252 px).
- Pas par image = table de direction (64 en ligne droite, 45 en diagonale) × (JK_SPEED >> 4) :
  - par défaut (JK_SPEED $30) : 3 px par image en ligne droite, 2,11 px en diagonale ;
  - en mode lent (`mode_lent`), la vitesse est divisée par 2 avant le décalage de 4 bits : 1 px en ligne droite.
- Réapparition : le vaisseau remonte de 1 px par image tant que le compteur est au-dessus de $80. Le replay n'est pas lu pendant ce temps.
- Début de niveau : pilotage automatique jusqu'à (120, 136) px.
- Inclinaison : valeur de −8 à +8, qui sert à choisir l'image du vaisseau.
- Les 0,8 % d'images non prédites correspondent à des images vidéo où la logique a tourné 0 ou 2 fois (ralentissement).

## Format du replay (DEMO.REP)

Décodé par `tools\replay.py`. Le décodage est vérifié : la direction lue par le jeu en mémoire correspond au fichier à 100 %.

| Position | Contenu |
|---|---|
| +0 | 14 octets de réglages (dont BOSS_ONLY, TD_SPEED, JK_SPEED) |
| +14 | u32 n1, puis n1 octets de directions, codées par plages : (direction << 4) \| n, tenue n+1 images |
| ... | u32 n2, puis n2 octets de boutons : 2 bits par image, 4 images par octet, octets lus du dernier au premier |

- **Direction** : disposition du pavé numérique (8 haut, 2 bas, 4 gauche, 6 droite, 7/9/1/3 diagonales, 0 neutre).
- **Boutons** : bit 0 = A, bit 1 = B.
- **Lecture** : le jeu ne lit le replay que pendant les images où le vaisseau est pilotable.

Outils de vérification : `tools\mame\suivi_vaisseau.lua` (relevé image par image) et `tools\verif_replay.py`.

## À faire

- Ennemis et script d'apparition, défilement du décor (TD_SPEED ?), tirs du vaisseau (niveaux de puissance).
