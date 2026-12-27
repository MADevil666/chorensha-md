@echo off
rem Compile le prototype Mega Drive -> out\rom.bin
rem   build.bat          : compile
rem   build.bat res      : r?g?n?re d'abord les ressources (images + musique) depuis les donn?es originales
setlocal
set ICI=%~dp0
set PROJET=%ICI%..\..
set GDK=%PROJET%\outils_dev\sgdk
set PATH=%GDK%\bin;%PATH%

if /i "%~1"=="res" (
  python -I "%PROJET%\tools\md_export.py" "%PROJET%\original\x68000\extrait\CRS68K\assets_tgz\XSP_DAT" "%ICI%res" "%PROJET%\extraction\palettes.json" "%PROJET%\extraction\palettes_jeu\niveau1_decor.pal" "%PROJET%\extraction\palettes_jeu\niveau1_sprites.pal" || exit /b 1
  python -I "%PROJET%\tools\opm2md.py" "%PROJET%\extraction\musique\sz2_s1.vgm" "%ICI%res\sz2_s1.vgm" || exit /b 1
  python -I "%PROJET%\tools\decor_md.py" "%PROJET%\original\x68000\extrait\CRS68K\assets_tgz\XSP_DAT" "%ICI%res" "%ICI%src\decor_pal.h" "%PROJET%\extraction\palettes_jeu\niveau1_decor.pal" || exit /b 1
  python -I "%PROJET%\tools\police_md.py" "%PROJET%\original\x68000\extrait\CRS68K\assets_tgz\XSP_DAT\SZ_TEXT.pcg" "%ICI%res\crs\police.bin" || exit /b 1
  copy /y "%PROJET%\original\x68000\extrait\CRS68K\ETC_DAT\DEMO.REP" "%ICI%res\demo.rep" >nul || exit /b 1
)

rem code d'origine de SZ2.X reloge : images binaires + carte avant compilation, adresses apres
python -I "%PROJET%\tools\recomp\relogeur.py" prepare "%PROJET%\tools\recomp\config_proto.json" > "%ICI%out_relogeur.txt" || exit /b 1

rem musiques et bruitages d'origine (MDX deja convertis en VGM YM2151, ADPCM) -> res\sons, res\sons.res, src\sons_table.h
python -I "%PROJET%\tools\sons_md.py" "%PROJET%\original\x68000\extrait\CRS68K" "%PROJET%\extraction\musique" "%ICI%." || exit /b 1

rem pieces des gros objets regroupees par paires (sprites 32x16)
python -I "%PROJET%\tools\paires_frm.py" "%ICI%res\crs\xsp_ref.bin" "%ICI%res\crs\xsp_frm.bin" "%ICI%res\crs\xsp_frm_md.bin" "%ICI%res\crs\xsp_ref_md.bin" || exit /b 1

rem controle : chaque objet regroupe donne la meme image que ses pieces d'origine (4 cas de miroirs)
python -I "%PROJET%\tools\verifie_blocs.py" "%ICI%res\crs\xsp_ref.bin" "%ICI%res\crs\xsp_frm.bin" "%ICI%res\crs\xsp_ref_md.bin" "%ICI%res\crs\xsp_frm_md.bin" "%ICI%res\crs\xsp_pcg.bin" || exit /b 1

rem motifs convertis retournes (pieces retournees des blocs de sprites)
python -I "%PROJET%\tools\reduit_md.py" "%ICI%res\crs\xsp_pcg.bin" "%ICI%res\crs\spr_conv.bin" "%ICI%res\crs\spr_index.bin" "%ICI%src\crs\crs_spr_pal.h" "%ICI%res\crs\xsp_frm.bin" "%ICI%res\crs" || exit /b 1
python -I "%PROJET%\tools\miroir_conv.py" "%ICI%res\crs\spr_conv.bin" "%ICI%res\crs\spr_conv_miroir.bin" "%ICI%res\crs\spr_index.bin" "%ICI%res\crs\xsp_ref_md.bin" "%ICI%res\crs\xsp_frm_md.bin" || exit /b 1

rem decor des boss du plan A, couche avant et fond reunis en une image (decor.c)
python -I "%PROJET%\tools\decor_fusion_md.py" "%ICI%res\bg_chips.png" "%ICI%res\bg_end.png" "%ICI%res\map_bg0.bin" "%ICI%res\map_bg1.bin" "%ICI%src\decor_pal.h" "%PROJET%\original\x68000\extrait\CRS68K\assets_tgz\XSP_DAT" "%ICI%src\decor_fusion.h" || exit /b 1

rem images des boss pour le plan A (crs_plan.c)
python -I "%PROJET%\tools\plan_boss_md.py" "%ICI%res\crs\xsp_ref.bin" "%ICI%res\crs\xsp_frm.bin" "%ICI%res\crs\xsp_pcg.bin" "%PROJET%\extraction\palettes_jeu\niveau1_sprites.pal" "%ICI%src\crs\plan_boss.h" || exit /b 1

rem effets pre-composes (explosions) : gros sprites a la place des pieces (crs_spr.c)
python -I "%PROJET%\tools\precompose_md.py" "%PROJET%\tools\recomp\config_proto.json" "%ICI%res\crs" "%ICI%src\crs" || exit /b 1

rem logo MD de l'ecran titre (menu.c)
python -I "%PROJET%\tools\logo_md.py" "%PROJET%\logo-md.webp" "%ICI%src\logo_md.h" || exit /b 1
python -I "%PROJET%\tools\intro_md.py" "%PROJET%\Astal_[OST]_(SEGA_SATURN)_-_SEGA_Logo_Intro_(Japanese_Ver.).wav" "%ICI%res" "%ICI%src" "%PROJET%\maxresdefault.jpg" || exit /b 1

rem programme du deuxieme processeur du Mega-CD
python -I "%ICI%sub\mk.py" || exit /b 1

rem les .bin inclus par .incbin ne sont pas suivis par make : on force le reassemblage
if exist "%ICI%out\src\crs\crs_bin.o" del "%ICI%out\src\crs\crs_bin.o"

pushd "%ICI%"
"%GDK%\bin\make.exe" -f "%GDK%\makefile.gen"
set ERR=%ERRORLEVEL%
popd
if not %ERR%==0 exit /b %ERR%
rem au-dela de 4 Mo, la fin de la ROM n'est plus lisible et le jeu part de travers
for %%F in ("%ICI%out\rom.bin") do if %%~zF GTR 4194304 (
  echo ERREUR : ROM de %%~zF octets, plus de 4194304
  exit /b 1
)
python -I "%PROJET%\tools\recomp\relogeur.py" patch "%PROJET%\tools\recomp\config_proto.json" "%ICI%out\rom.bin" "%ICI%out\symbol.txt" || exit /b 1
exit /b 0
