# Cho Ren Sha 68k — portage Mega Drive

Portage non officiel sur Mega Drive / Genesis de **Cho Ren Sha 68k** (超連射68k), shoot'em up vertical de
**Yosshin** (X68000, 1995-1997). Projet d'amateur, sans but commercial.

La ROM est disponible dans les *Releases* du dépôt. Elle a été testée sur une vraie console (Wondermega RG-M1 +
Mega EverDrive Pro) et sous MAME.

Ce dépôt ne contient **que les outils et les sources du portage** : aucun fichier du jeu d'origine, aucune image,
aucun son. Pour compiler, il faut récupérer le jeu d'origine (gratuit) et régénérer les données (voir plus bas).

## Crédits

- Jeu original : **Yosshin** (Cho Ren Sha 68k, v1.10). Tous les droits sur le jeu, ses graphismes et ses musiques
  lui appartiennent.
- Portage Mega Drive : MADevil.
- [SGDK](https://github.com/Stephane-D/SGDK) (Stephane Dallongeville) ;
  [portable_mdx](https://github.com/yosshin4004/portable_mdx) (Yosshin) pour convertir les musiques MDX.
- SEGA, Mega Drive et le logo SEGA sont des marques de SEGA. L'intro SEGA de la ROM utilise le jingle du logo
  d'*Astal* (Saturn). Le dépôt ne contient ni ce son ni les logos.

## Principe

Le code 68000 d'origine du jeu (`SZ2.X`) tourne **tel quel** sur la Mega Drive : il est relogé dans la ROM
(`tools/recomp/relogeur.py`), et les appels au matériel du X68000 (sprites XSP, son, manette, texte) sont
redirigés vers des « talons » écrits pour la Mega Drive (`megadrive/proto/src/crs`). La logique est donc
celle de l'original : la démo `DEMO.REP` se rejoue à l'identique.

| Dossier | Contenu |
|---|---|
| `megadrive/proto/src` | code Mega Drive (SGDK) : boucle du jeu, rendu des sprites, décor, son, menus, intro |
| `megadrive/proto/build.bat` | compilation complète (`build.bat res` régénère aussi images et décor) |
| `tools/` | conversions (sprites, décor, police, musiques MDX → XGM2, bruitages), relogeur, désassembleur |
| `tools/mame/` | scripts Lua pour MAME : relevés sur le X68000 d'origine et sur la ROM Mega Drive |
| `tools/recomp/` | relogeur, outils de relevé et de comparaison (objets identiques au X68000 image par image) |
| `extraction/` | relevés MAME du jeu d'origine (adresses exécutées et écrites), palettes relevées |

## Prérequis

- Windows, Python 3 avec `numpy`, `scipy`, `Pillow`, `capstone` (`py -m pip install numpy scipy pillow capstone`)
- [SGDK 2.11](https://github.com/Stephane-D/SGDK) dans `outils_dev/sgdk`
- MAME (pilotes `x68000` et `genesis`) dans `emulation/mame` pour les relevés et les tests
- Le jeu d'origine **Cho Ren Sha 68k v1.10**, distribué gratuitement par son auteur : fichiers extraits dans
  `original/x68000/extrait/CRS68K` (`SZ2.X`, `assets_tgz/XSP_DAT`, `BGM_DAT`, `ETC_DAT/DEMO.REP`, ...)
- [portable_mdx](https://github.com/yosshin4004/portable_mdx) dans `tools/ext/portable_mdx-master`, puis
  `tools/mdx/build.bat` (MSVC) pour compiler `mdx2vgm.exe`

## Données à régénérer

Une fois le jeu d'origine en place :

1. **Désassemblage** (utilisé par le relogeur) :
   `python -I tools/disasm/dis68k.py original/x68000/extrait/CRS68K/SZ2.X extraction/desassemblage tools/disasm/noms.json`
2. **Musiques** : `python -I tools/convert_mdx.py <dossier des MDX> extraction/musique` (VGM YM2151 + WAV de
   référence) ; `build.bat` les convertit ensuite en XGM2 (`tools/sons_md.py`, `tools/opm2md.py`).
3. **Sprites XSP** (`megadrive/proto/res/crs/xsp_pcg.bin`, `xsp_ref.bin`, `xsp_frm.bin`) : tables construites
   par le jeu au chargement, extraites par `tools/xsp_extrait.py` d'une copie complète de la RAM du X68000
   (1 Mo, adresses absolues, programme chargé en `$065AE0` comme pendant la démo) prise sous MAME en cours de
   partie, par exemple avec la commande `save ram.bin,0,100000` du débogueur.
4. **Motifs convertis** (`spr_conv.bin`, `spr_index.bin`, `src/crs/crs_spr_pal.h` fourni) : `tools/sprites_md.py`,
   à partir d'un relevé `tools/mame/tampons_md.lua`.
5. **État initial du jeu** (`extraction/trace_cpu/etat_boucle_jeu_demo.bin`, lu par le relogeur) : sections
   données + bss de SZ2.X au début de la démo, sauvegardées sous MAME par `tools/mame/etat_boucle_jeu.lua`.
6. **Chemins du stage 3** (`res/crs/chemins.bin`) : tables calculées au démarrage par la fonction `F_015ee8` du
   jeu, à copier depuis la RAM du X68000.
7. Puis `megadrive/proto/build.bat res` (images, décor, police, démo) et `megadrive/proto/build.bat`.
   La ROM est écrite dans `megadrive/proto/out/rom.bin`.

Les étapes 3 à 6 passent par MAME et ne sont pas automatisées. Les scripts utilisés sont dans `tools/mame`, et
leur usage est décrit en tête de chaque fichier.

Fichiers facultatifs, à la racine (absents du dépôt) :
- `logo-md.webp` : logo Mega Drive de l'écran titre (sans lui, pas de logo) ;
- `maxresdefault.jpg` (logo SEGA de référence) et
  `Astal_[OST]_(SEGA_SATURN)_-_SEGA_Logo_Intro_(Japanese_Ver.).wav` (jingle) : intro SEGA (sans eux, pas d'intro).

## Jouer

- A : tir, B : bombe, C : tir automatique, Start : pause.
- Sur l'écran titre, haut haut bas bas gauche droite gauche droite donne accès, dans CONFIGURE, au menu caché
  d'origine et aux réglages propres à la Mega Drive.
- L'intro SEGA se passe avec Start, A, B ou C.
