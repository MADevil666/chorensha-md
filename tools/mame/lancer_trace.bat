@echo off
rem Lance Cho Ren Sha 68k (X68000) dans MAME avec l'espion crs_trace.lua,
rem puis analyse la trace pour produire extraction\palettes.json.
rem
rem Usage : lancer_trace.bat              (utilise le MAME du projet : emulation\mame)
rem         lancer_trace.bat "C:\autre\mame"
rem Touches utiles dans MAME : Arrêt défil. = clavier émulé on/off, Échap = quitter (la trace est alors enregistrée).

setlocal
set ICI=%~dp0
set PROJET=%ICI%..\..
set MAMEDIR=%PROJET%\emulation\mame
if not "%~1"=="" set MAMEDIR=%~1
set CRS_TRACE_DIR=%PROJET%\extraction\trace_mame
if not exist "%CRS_TRACE_DIR%" mkdir "%CRS_TRACE_DIR%"

pushd "%MAMEDIR%"
mame.exe x68000 -window -nomaximize -skip_gameinfo -flop1 "%PROJET%\original\x68000\CH68_110.xdf" -autoboot_script "%ICI%crs_trace.lua"
popd

python -I "%ICI%..\mame_palettes.py" "%CRS_TRACE_DIR%" "%PROJET%\original\x68000\extrait\CRS68K\assets_tgz\XSP_DAT" "%PROJET%\extraction\palettes.json"
endlocal
