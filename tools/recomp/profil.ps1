# Mesure du temps de chaque étape d'une image sur la ROM Mega Drive (cumuls tenus par la ROM, lus par
# tools/mame/profil_md.lua). Une trame = 262 lignes vidéo.
#   profil.ps1 [-N 3000]
param([int]$N = 3000, [string]$Poke = "")
$R = (Resolve-Path "$PSScriptRoot\..\..").Path
$sym = Get-Content "$R\megadrive\proto\out\symbol.txt"
function Adresse($nom) { "0x{0:X}" -f ([Convert]::ToInt32((($sym | Select-String " $nom$").Line.Split(' ')[0]), 16) -band 0xFFFFFF) }
$env:CRS_PR_ADR = Adresse "crs_profil_somme"
$env:CRS_PR_ADR_N = Adresse "crs_profil_n"
$env:CRS_SANS_TITRE = Adresse "crs_sans_titre"
$env:CRS_PR_ADR_C = Adresse "crs_spr_compte"
$env:CRS_PR_ACTIF = Adresse "crs_profil_actif"; $env:CRS_PR_N = "$N"; $env:CRS_PR_POKE = $Poke
$env:CRS_PR_SORTIE = "$R\extraction\trace_cpu\profil_md.txt"
$a = @("genesis", "-cart", "`"$R\megadrive\proto\out\rom.bin`"", "-video", "none", "-sound", "none", "-skip_gameinfo",
	"-nothrottle", "-seconds_to_run", "300", "-autoboot_script", "`"$R\tools\mame\profil_md.lua`"")
$p = Start-Process -FilePath "$R\emulation\mame\mame.exe" -WorkingDirectory "$R\emulation\mame" -ArgumentList $a -PassThru -WindowStyle Hidden
$p.WaitForExit()
Get-Content "$R\extraction\trace_cpu\profil_md.txt"
