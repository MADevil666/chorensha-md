// Ressources du prototype (générées par tools/md_export.py et tools/opm2md.py)

// Décor : les 256 blocs de 32x32 du jeu original (map.chp), tuiles + table de tuiles par bloc,
// et les deux cartes de blocs (map.bg0 -> plan A, map.bg1 -> plan B), comme sur X68000.
// (non compressé : le moteur lit la table de tuiles des blocs directement en ROM)
IMAGE   img_bg_chips "bg_chips.png" NONE ALL
PALETTE pal_bg       "bg_chips.png"
// Blocs de la fin du jeu (« the real world », banque 1 : end.chp), chargés à la place des précédents (decor.c)
IMAGE   img_bg_fin   "bg_end.png" NONE ALL
BIN     map_bg0      "map_bg0.bin" 2
BIN     map_bg1      "map_bg1.bin" 2

// Vaisseau du joueur : 8 images de 2x6 tuiles (16x48), animation du réacteur
SPRITE  spr_player  "player.png" 2 6 NONE 3

// Replay de démonstration du jeu original (ETC_DAT/DEMO.REP, format décrit dans tools/replay.py)
BIN     demo_rep    "demo.rep" 2

// Musiques et bruitages : voir sons.res (généré par tools/sons_md.py)

// Repère provisoire des objets du jeu d'origine (avant la conversion de leurs sprites)
SPRITE  spr_boite   "boite.png" 2 2 NONE 0

// Intro SEGA (intro.c) : jingle du logo d'Astal fourni par l'utilisateur, préparé par tools/intro_md.py
WAV     snd_sega    "intro/sega.wav" PCM 32000
