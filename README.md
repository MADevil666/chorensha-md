# Cho Ren Sha 68k — Mega Drive port

*[Version française plus bas](#cho-ren-sha-68k--portage-mega-drive).*

Unofficial Mega Drive / Genesis port of **Cho Ren Sha 68k** (超連射68k), a vertical shoot'em up by
**Yosshin** (X68000, 1995-1997). Hobby project, non-commercial.

The ROM is available in the repository's *Releases*. It has been tested on real hardware (Wondermega RG-M1, and
Mega Drive without a Mega-CD, with a Mega EverDrive Pro) and in emulators. The separate MegaSD version is experimental.

**Download the ROM**: [GitHub Releases](https://github.com/MADevil666/chorensha-md/releases/latest) or [itch.io](https://madevil666.itch.io/cho-ren-sha-md).

**[Illustrated guide](https://claude.ai/artifact/JNAJnnv1zDwtCkUMQ2fYZS)**: history of the game, how to play, secret code, options and every optimisation
(also [in French](https://claude.ai/artifact/GEbNYCTMBeBcmxTze38ueL)).

This repository contains **only the port's tools and source code**: no file from the original game, no graphics,
no sound. To build it, you need the original game (freeware) and to regenerate the data (see below).

## Credits

- Original game (Cho Ren Sha 68k, v1.10): code and graphics by **Famibe no Yosshin**, sound by
  **Loser Kashiwagi**. All rights to the game, its graphics and its music belong to them.
- Mega Drive port: MADevil.
- [SGDK](https://github.com/Stephane-D/SGDK) (Stephane Dallongeville);
  [portable_mdx](https://github.com/yosshin4004/portable_mdx) (Yosshin) to convert the MDX music.
- SEGA, Mega Drive and the SEGA logo are trademarks of SEGA. The ROM's SEGA intro uses the logo jingle from
  *Astal* (Saturn). The repository contains neither this sound nor the logos.

## How it works

The game's original 68000 code (`SZ2.X`) runs **as is** on the Mega Drive: it is relocated into the ROM
(`tools/recomp/relogeur.py`), and calls to the X68000 hardware (XSP sprites, sound, joypad, text) are
redirected to stubs written for the Mega Drive (`megadrive/proto/src/crs`). The game logic is therefore
the original's: the `DEMO.REP` demo replays identically.

**With a Mega-CD** (Sega CD, Wondermega...), the same ROM runs the game logic on the Mega-CD's second 68000 while the
Mega Drive draws the previous frame (`src/crs/cd.c`, `sub/`): no disc is needed and no BIOS code is used. Without one,
everything runs on the Mega Drive as before.

**Mega EverDrive Pro or MegaSD, without a Mega-CD:** these cartridges can provide the Mega-CD themselves. Two separate ROMs ask for it (only the header changes, `tools/variantes.py`):

- Mega EverDrive Pro: launch `chorensha_md_v1.6.2_everdrive_pro.bin` directly; firmware 4.12 or later, Mega-CD BIOS files on the SD card. Tested on a real Mega Drive with a real cartridge.
- MegaSD (experimental): unzip `chorensha_md_v1.6.2_megasd.zip` and keep the three files together in their folder. Not tried on a real MegaSD yet, only in an emulator. Please tell me if it works! High scores may not be kept after power-off with this version.

"MEGA-CD" on the title screen means it is working.

**Lights of a real Mega-CD** (Mega-CD / Sega CD, Wondermega / X'Eye, Multi-Mega / CDX; checked on a Wondermega and a Mega-CD 2, which has no READY light): ACCESS blinks when the ship is hit, READY when a boss, a mid-boss or one of a boss's phases is destroyed.

| Folder | Contents |
|---|---|
| `megadrive/proto/src` | Mega Drive code (SGDK): game loop, sprite rendering, background, sound, menus, intro |
| `megadrive/proto/sub` | program of the Mega-CD's second processor (game logic, sprite preparation) |
| `megadrive/proto/build.bat` | full build (`build.bat res` also regenerates images and background) |
| `tools/` | converters (sprites, background, font, MDX music → XGM2, sound effects), relocator, disassembler |
| `tools/mame/` | Lua scripts for MAME: captures on the original X68000 and on the Mega Drive ROM |
| `tools/recomp/` | relocator, capture and comparison tools (objects identical to the X68000, frame by frame) |
| `tools/gpgx/` | test scripts for the Genesis Plus GX libretro core (not included): same game with and without a Mega-CD, compared step by step |
| `extraction/` | MAME captures of the original game (executed and written addresses), captured palettes |

## Requirements

- Windows, Python 3 with `numpy`, `scipy`, `Pillow`, `capstone` (`py -m pip install numpy scipy pillow capstone`)
- [SGDK 2.11](https://github.com/Stephane-D/SGDK) in `outils_dev/sgdk`
- MAME (`x68000` and `genesis` drivers) in `emulation/mame` for captures and testing
- The original game **Cho Ren Sha 68k v1.10**, distributed for free by its author: files extracted to
  `original/x68000/extrait/CRS68K` (`SZ2.X`, `assets_tgz/XSP_DAT`, `BGM_DAT`, `ETC_DAT/DEMO.REP`, ...)
- [portable_mdx](https://github.com/yosshin4004/portable_mdx) in `tools/ext/portable_mdx-master`, then
  `tools/mdx/build.bat` (MSVC) to build `mdx2vgm.exe`

## Data to regenerate

Once the original game is in place:

1. **Disassembly** (used by the relocator):
   `python -I tools/disasm/dis68k.py original/x68000/extrait/CRS68K/SZ2.X extraction/desassemblage tools/disasm/noms.json`
2. **Music**: `python -I tools/convert_mdx.py <MDX folder> extraction/musique` (YM2151 VGM + reference WAV);
   `build.bat` then converts them to XGM2 (`tools/sons_md.py`, `tools/opm2md.py`).
3. **XSP sprites** (`megadrive/proto/res/crs/xsp_pcg.bin`, `xsp_ref.bin`, `xsp_frm.bin`): tables built by the
   game at load time, extracted by `tools/xsp_extrait.py` from a full dump of the X68000 RAM (1 MB, absolute
   addresses, program loaded at `$065AE0` as during the demo) taken in MAME during gameplay, for instance with
   the debugger command `save ram.bin,0,100000`.
4. **Converted patterns** (`spr_conv.bin`, `spr_index.bin`, `src/crs/crs_spr_pal.h` included): `tools/sprites_md.py`,
   from a `tools/mame/tampons_md.lua` capture, then completed by `tools/ajoute_couples.py` with the lists in `tools/couples`.
5. **Initial game state** (`extraction/trace_cpu/etat_boucle_jeu_demo.bin`, read by the relocator): SZ2.X data +
   bss sections at the start of the demo, saved in MAME by `tools/mame/etat_boucle_jeu.lua`.
6. **Stage 3 paths** (`res/crs/chemins.bin`): tables computed at startup by the game's `F_015ee8` function,
   to be copied from the X68000 RAM.
7. Then `megadrive/proto/build.bat res` (images, background, font, demo) and `megadrive/proto/build.bat`.
   The ROM is written to `megadrive/proto/out/rom.bin`.

Steps 3 to 6 go through MAME and are not automated. The scripts used are in `tools/mame`, and their usage is
described at the top of each file.

Optional files, at the root (not in the repository):
- `logo-md.webp`: Mega Drive logo on the title screen (without it, no logo);
- `maxresdefault.jpg` (reference SEGA logo) and
  `Astal_[OST]_(SEGA_SATURN)_-_SEGA_Logo_Intro_(Japanese_Ver.).wav` (jingle): SEGA intro (without them, no intro).

## Playing

- A: shot, B: bomb, C: auto-fire, Start: pause.
- CONFIGURE, MEGA DRIVE section: EFFECTS (AUTO / FULL / LIGHT / MIN explosions, debris and smoke; AUTO, the
  default, draws full effects while there is room and lightens those that start on a busy screen; AUTO, LIGHT and MIN also
  space out the ship's shots at POWER 2 to 4, each shot being stronger so that the total damage is the same; MIN also
  removes one enemy bullet in three and one boss explosion in three, hence its [EASY] tag), BOSS PLANE (large bosses drawn on a
  background plane instead of sprites, with the parts the original draws behind them kept behind; during the
  bosses of stages 2, 5, 6 and 7, the two background layers are merged into a single picture, and they come back at
  the end-of-stage bonus count; on stage 3 the front layer slides away and the far background stays), TURRETS (stage 5 turrets merged into fewer sprites: less flicker, about
  7 % slower there), SHADOW (background drawn with the VDP shadow mode: its dark tones, which normal Mega Drive
  levels turn to black, come back; about 1 % slower). Three gauges (NO FLICKER, SPEED, QUALITY: more green is better) show the effect of the
  chosen settings, with or without a Mega-CD.
- Mega-CD: detected at power-on, `MEGA-CD` is then shown on the title screen. TURRETS is merged by default, and with
  EFFECTS on AUTO, explosions are thinned out when the screen is full instead of flickering. Hold C at power-on to play
  without it.
- On the title screen, up up down down left right left right unlocks, in CONFIGURE, the original hidden menu
  (invincibility, starting stage, second loop, bullet and ship speed, boss only). To use the starting stage or the
  second loop, start the game with CONTINUE: START always begins at stage 1 of the first loop.
- The pad in port 1 works even if it does not answer at power-on, as with some wireless receivers (`src/joy.c`, modified
  copy of SGDK's).
- The SEGA intro can be skipped with Start, A, B or C.

---

# Cho Ren Sha 68k — portage Mega Drive

Portage non officiel sur Mega Drive / Genesis de **Cho Ren Sha 68k** (超連射68k), shoot'em up vertical de
**Yosshin** (X68000, 1995-1997). Projet d'amateur, sans but commercial.

La ROM est disponible dans les *Releases* du dépôt. Elle a été testée sur de vraies consoles (Wondermega RG-M1, et
Mega Drive sans Mega-CD, avec un Mega EverDrive Pro) et en émulateur. La version à part pour MegaSD est expérimentale.

**Télécharger la ROM** : [Releases GitHub](https://github.com/MADevil666/chorensha-md/releases/latest) ou [itch.io](https://madevil666.itch.io/cho-ren-sha-md).

**[Page illustrée](https://claude.ai/artifact/GEbNYCTMBeBcmxTze38ueL)** : histoire du jeu, règles, code secret, réglages et toutes les optimisations
(aussi [en anglais](https://claude.ai/artifact/JNAJnnv1zDwtCkUMQ2fYZS)).

Ce dépôt ne contient **que les outils et les sources du portage** : aucun fichier du jeu d'origine, aucune image,
aucun son. Pour compiler, il faut récupérer le jeu d'origine (gratuit) et régénérer les données (voir plus bas).

## Crédits

- Jeu original (Cho Ren Sha 68k, v1.10) : code et graphismes de **Famibe no Yosshin**, son de
  **Loser Kashiwagi**. Tous les droits sur le jeu, ses graphismes et ses musiques leur appartiennent.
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

**Avec un Mega-CD** (Wondermega...), la même ROM fait tourner la logique du jeu sur le deuxième 68000 du Mega-CD pendant
que la Mega Drive affiche l'image d'avant (`src/crs/cd.c`, `sub/`) : aucun disque n'est nécessaire et aucun code du BIOS
n'est utilisé. Sans Mega-CD, tout tourne sur la Mega Drive comme avant.

**Mega EverDrive Pro ou MegaSD, sans Mega-CD :** ces cartouches peuvent fournir elles-mêmes le Mega-CD. Deux ROM à part le demandent (seul l'en-tête change, `tools/variantes.py`) :

- Mega EverDrive Pro : lancer directement `chorensha_md_v1.6.2_everdrive_pro.bin` ; firmware 4.12 ou plus récent, BIOS Mega-CD sur la carte SD. Essayée sur une vraie Mega Drive avec une vraie cartouche.
- MegaSD (expérimental) : décompresser `chorensha_md_v1.6.2_megasd.zip` et garder les trois fichiers ensemble dans leur dossier. Pas encore essayée sur un vrai MegaSD, seulement en émulateur. Dites-moi si elle marche ! Les meilleurs scores ne sont peut-être pas gardés après extinction avec cette version.

Si « MEGA-CD » s'affiche à l'écran titre, ça marche.

**Voyants d'un vrai Mega-CD** (Mega-CD / Sega CD, Wondermega / X'Eye, Multi-Mega / CDX ; vérifié sur une Wondermega et un Mega-CD 2, qui n'a pas de voyant READY) : ACCESS clignote quand le vaisseau est touché, READY quand un boss, un mini-boss ou une phase de boss est détruit.

| Dossier | Contenu |
|---|---|
| `megadrive/proto/src` | code Mega Drive (SGDK) : boucle du jeu, rendu des sprites, décor, son, menus, intro |
| `megadrive/proto/sub` | programme du deuxième processeur du Mega-CD (logique du jeu, préparation des sprites) |
| `megadrive/proto/build.bat` | compilation complète (`build.bat res` régénère aussi images et décor) |
| `tools/` | conversions (sprites, décor, police, musiques MDX → XGM2, bruitages), relogeur, désassembleur |
| `tools/mame/` | scripts Lua pour MAME : relevés sur le X68000 d'origine et sur la ROM Mega Drive |
| `tools/recomp/` | relogeur, outils de relevé et de comparaison (objets identiques au X68000 image par image) |
| `tools/gpgx/` | scripts de test pour le cœur libretro Genesis Plus GX (non fourni) : même partie avec et sans Mega-CD, comparée étape par étape |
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
   à partir d'un relevé `tools/mame/tampons_md.lua`, puis complétés par `tools/ajoute_couples.py` avec les listes de `tools/couples`.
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
- CONFIGURE, partie MEGA DRIVE : EFFECTS (explosions, débris et fumées AUTO / FULL / LIGHT / MIN ; AUTO, le réglage
  par défaut, affiche les effets complets quand il y a de la place et allège ceux qui naissent sur un écran chargé ; AUTO, LIGHT et MIN
  espacent aussi les tirs du vaisseau aux niveaux POWER 2 à 4, chaque tir étant renforcé pour garder les mêmes dégâts au total ; MIN retire
  aussi un tir ennemi sur trois et une explosion de boss sur trois, d'où la mention [EASY]), BOSS PLANE (gros boss dessinés sur un
  plan du décor plutôt qu'en sprites, les pièces que l'original dessine derrière eux restant derrière ; pendant
  les boss des stages 2, 5, 6 et 7, les deux couches du décor sont réunies en une seule image, et elles reviennent au
  décompte des bonus de fin de stage ; au stage 3, la couche avant glisse hors de l'écran et le fond reste), TURRETS (tourelles du stage 5 regroupées en moins de sprites : moins de
  clignotement, environ 7 % plus lent à cet endroit), SHADOW (décor affiché avec le mode shadow du VDP : ses tons
  sombres, que les niveaux normaux de la Mega Drive mettent au noir, reviennent ; environ 1 % plus lent). Trois jauges (NO FLICKER, SPEED, QUALITY : plus de vert,
  c'est mieux) montrent l'effet des réglages choisis, avec ou sans Mega-CD.
- Mega-CD : détecté à l'allumage, `MEGA-CD` s'affiche alors à l'écran titre. TURRETS est regroupé par défaut et, avec
  EFFECTS sur AUTO, les explosions sont éclaircies quand l'écran est plein au lieu de clignoter. Tenir C à l'allumage
  pour jouer sans lui.
- Sur l'écran titre, haut haut bas bas gauche droite gauche droite donne accès, dans CONFIGURE, au menu caché
  d'origine (invincibilité, stage de départ, deuxième tour, vitesse des tirs ennemis et du vaisseau, boss seul).
  Pour utiliser le stage de départ ou le deuxième tour, lancer la partie avec CONTINUE : START commence toujours au
  stage 1 du premier tour.
- La manette du port 1 marche même si elle ne répond pas à l'allumage, comme certains récepteurs sans fil (`src/joy.c`,
  copie modifiée de celui de SGDK).
- L'intro SEGA se passe avec Start, A, B ou C.
