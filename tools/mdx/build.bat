@echo off
rem Compile mdx2vgm.exe avec MSVC (Build Tools 2022) et portable_mdx (tools\ext\portable_mdx-master)
setlocal
set ICI=%~dp0
set PMDX=%ICI%..\ext\portable_mdx-master
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
if not exist "%ICI%obj" mkdir "%ICI%obj"
cl /nologo /O2 /EHsc /utf-8 /DNDEBUG /D_CRT_SECURE_NO_WARNINGS /I"%PMDX%\include" /Fo"%ICI%obj\\" /Fe"%ICI%mdx2vgm.exe" ^
  "%ICI%mdx2vgm.c" ^
  "%PMDX%\src\mdx_util.c" ^
  "%PMDX%\src\mxdrv\mxdrv.cpp" "%PMDX%\src\mxdrv\mxdrv_context.cpp" "%PMDX%\src\mxdrv\sound_iocs.cpp" ^
  "%PMDX%\src\x68sound\x68sound.cpp" "%PMDX%\src\x68sound\x68sound_adpcm.cpp" "%PMDX%\src\x68sound\x68sound_context.cpp" ^
  "%PMDX%\src\x68sound\x68sound_lfo.cpp" "%PMDX%\src\x68sound\x68sound_op.cpp" "%PMDX%\src\x68sound\x68sound_opm.cpp" ^
  "%PMDX%\src\x68sound\x68sound_pcm8.cpp" user32.lib
endlocal
