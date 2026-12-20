@echo off
rem Lance la ROM du prototype dans le MAME du projet (pilote Mega Drive "genesis").
rem Commandes : flèches = déplacer le vaisseau. Échap = quitter.
set ICI=%~dp0
pushd "%ICI%..\..\emulation\mame"
mame.exe genesis -window -nomaximize -skip_gameinfo -cart "%ICI%out\rom.bin"
popd
