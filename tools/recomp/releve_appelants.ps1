# Relevé des demandes de sprites avec leur appelant d'origine (ROM compilée avec CRS_RELEVE : décommenter la ligne .equ CRS_RELEVE de crs_talons.s).
#   releve_appelants.ps1 [-N 3000] [-Jeu] [-Snap "300,900"] [-Poke "0x...=0x..."] [-Sortie nom] [-Video]
param([int]$N = 3000, [switch]$Jeu, [string]$Snap = "", [string]$Poke = "", [string]$Sortie = "appelants_demo", [int]$Bombe = 240, [switch]$Video, [int]$Effets = 2, [switch]$Echant, [switch]$Couples, [switch]$Table, [int]$Stage = 0, [switch]$Boss, [int]$SnapTous = 0, [string]$Rom = "", [string]$SnapDir = "")
$R = (Resolve-Path "$PSScriptRoot\..\..").Path
$sym = Get-Content "$R\megadrive\proto\out\symbol.txt"
function Adresse($nom) { $l = $sym | Select-String " $nom$"; if (-not $l) { return "0" }; "0x{0:X}" -f ([Convert]::ToInt32(($l.Line.Split(' ')[0]), 16) -band 0xFFFFFF) }
$env:CRS_RA_OBJ = Adresse "crs_obj_tampon"; $env:CRS_RA_OBJ_PTR = Adresse "crs_obj_ptr"
$env:CRS_RA_SPR = Adresse "crs_spr_tampon"; $env:CRS_RA_SPR_PTR = Adresse "crs_spr_ptr"
$env:CRS_RA_OBJ_APP = Adresse "crs_obj_tampon_appel"; $env:CRS_RA_SPR_APP = Adresse "crs_spr_tampon_appel"
$env:CRS_RA_TEXTE = Adresse "crs_texte"
$env:CRS_RA_OBJE = Adresse "crs_obje_tampon"; $env:CRS_RA_OBJE_PTR = Adresse "crs_obje_ptr"; $env:CRS_RA_OBJE_APP = Adresse "crs_obje_tampon_appel"
$env:CRS_RA_SPRE = Adresse "crs_spre_tampon"; $env:CRS_RA_SPRE_PTR = Adresse "crs_spre_ptr"; $env:CRS_RA_SPRE_APP = Adresse "crs_spre_tampon_appel"
$env:CRS_RA_COUPLES = $(if ($Couples) { "1" } else { "0" }); $env:CRS_RA_SPRT = Adresse "crs_sprt_tampon"; $env:CRS_RA_SPRT_PTR = Adresse "crs_sprt_ptr"; $env:CRS_RA_SPRT_APP = Adresse "crs_sprt_tampon_appel"; $env:CRS_RA_IMG = Adresse "crs_spr_image"; $env:CRS_RA_PN = Adresse "crs_profil_n"; $env:CRS_RA_PRET = Adresse "crs_table_pret"; $env:CRS_RA_SATDUMP = $(if ($Table) { "1" } else { "0" }); $env:CRS_RA_N = "$N"; $env:CRS_RA_JEU = $(if ($Jeu) { "1" } else { "0" }); $env:CRS_RA_SNAP = $Snap; $si = Adresse "crs_sans_intro"; if ($si -ne "0") { $Poke = (@("$si=0x1") + @($Poke | Where-Object { $_ })) -join "," }   # intro SEGA passée (intro.c)
$env:CRS_RA_POKE = $Poke
$env:CRS_RA_BOMBE = "$Bombe"; $env:CRS_RA_SAT = Adresse "vdpSpriteCache"; $env:CRS_RA_SATURE = Adresse "crs_spr_sature"; $env:CRS_RA_EFFETS = "$Effets"
$env:CRS_RA_STAGE = "$Stage"; $env:CRS_RA_BOSS = $(if ($Boss) { "1" } else { "0" }); $env:CRS_RA_SNAPTOUS = "$SnapTous"
if (-not $Rom) { $Rom = "$R\megadrive\proto\out\rom.bin" }
$env:CRS_RA_SORTIE = "$R\extraction\trace_cpu\$Sortie.txt"
if ($Echant) { $env:CRS_RA_ECH_D = Adresse "crs_echant_demande"; $env:CRS_RA_ECH_I = Adresse "crs_echant_i"; $env:CRS_RA_ECH_T = Adresse "crs_echant_tampon"; $env:CRS_RA_ECH_SORTIE = "$R\extraction\trace_cpu\${Sortie}_echant.txt" } else { $env:CRS_RA_ECH_D = "" }
$env:CRS_RA_CPT = Adresse "crs_spr_compte"
$env:CRS_SANS_TITRE = $(if ($Jeu) { "" } else { Adresse "crs_sans_titre" })
$v = if ($Video -or $Snap -or $SnapTous) { @() } else { @("-video", "none") }
$sd = if ($SnapDir) { @("-snapshot_directory", "`"$SnapDir`"") } else { @() }
$a = @("genesis", "-cart", "`"$Rom`"") + $v + $sd + @("-sound", "none", "-skip_gameinfo",
	"-nothrottle", "-seconds_to_run", "7200", "-window", "-autoboot_script", "`"$R\tools\mame\releve_appelants.lua`"")
$p = Start-Process -FilePath "$R\emulation\mame\mame.exe" -WorkingDirectory "$R\emulation\mame" -ArgumentList $a -PassThru -WindowStyle Hidden
$p.WaitForExit()
"fini : $env:CRS_RA_SORTIE"

