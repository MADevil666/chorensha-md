# Relevé des objets du jeu (tools/mame/objets_trace.lua) sur l'original X68000 (démo) ou sur la ROM Mega Drive.
#   trace_objets.ps1 -Machine x68 -N 3000 [-Copies "50,600"]
#   trace_objets.ps1 -Machine md  -N 3000 [-Copies "50,600"]
# Sorties : extraction\trace_cpu\objets_<machine>_demo.txt et copies_<machine>\<image>.bin
param([string]$Machine = "md", [int]$N = 3000, [string]$Copies = "", [string]$Disquette = "CH68_110_b.xdf")
$P = (Resolve-Path "$PSScriptRoot\..\..").Path
$sortie = "$P\extraction\trace_cpu"
$dossierCopies = "$sortie\copies_$Machine"
New-Item -ItemType Directory -Force $dossierCopies | Out-Null
function Hexa($v) { "0x{0:X}" -f $v }
if ($Machine -eq "x68") {
	$b = 0x65AE0
	$env:CRS_OT_IMAGE = Hexa($b + 0x4a0ca); $env:CRS_OT_TETE = Hexa($b + 0x4d33c); $env:CRS_OT_VAISSEAU = Hexa($b + 0x4cc9e)
	$env:CRS_OT_HASARD = Hexa($b + 0x345e0); $env:CRS_OT_PHASE = Hexa($b + 0x59328); $env:CRS_OT_MINUTERIE = Hexa($b + 0x59326)
	$env:CRS_OT_LIBRES = Hexa($b + 0x59322); $env:CRS_OT_RANG = Hexa($b + 0x4a0c8); $env:CRS_OT_TEXTE = Hexa($b)
	$env:CRS_OT_DEBUT = "5900"
	$env:CRS_SANS_TITRE = ""
	$env:CRS_OT_COPIE_ADR = Hexa($b + 0x3C104); $env:CRS_OT_COPIE_TAILLE = Hexa(0xDEB0 + 0x48C56)
	$args_mame = @("x68000", "-flop1", "`"$P\emulation\copies_disquette\$Disquette`"")
} else {
	$sym = Get-Content "$P\megadrive\proto\out\symbol.txt"
	function S($n) { [Convert]::ToInt32((($sym | Select-String " $n$").Line.Split(' ')[0]), 16) -band 0xFFFFFF }
	$r = S "crs_ram"
	$carte = Get-Content "$P\megadrive\proto\src\crs\crs_carte.h"
	function O($n) { [Convert]::ToInt32((($carte | Select-String "CRS_OFF_$n ").Line.Split(' ')[2]).Substring(2), 16) }
	$env:CRS_OT_IMAGE = Hexa($r + (O "image_jeu")); $env:CRS_OT_TETE = Hexa($r + (O "liste_tete")); $env:CRS_OT_VAISSEAU = Hexa($r + (O "vaisseau_x"))
	$env:CRS_OT_HASARD = Hexa(S "crs_hasard_compteur"); $env:CRS_OT_PHASE = Hexa($r + (O "phase")); $env:CRS_OT_MINUTERIE = Hexa($r + (O "minuterie"))
	$env:CRS_OT_LIBRES = Hexa($r + (O "objets_libres")); $env:CRS_OT_RANG = Hexa($r + (O "fin_partie") + 4); $env:CRS_OT_TEXTE = Hexa(S "crs_texte")
	$env:CRS_OT_DEBUT = "1"
	$env:CRS_SANS_TITRE = "{0:x}" -f (S "crs_sans_titre")
	$taille = [int](($carte | Select-String "CRS_RAM_TAILLE").Line.Split(' ')[2])
	$env:CRS_OT_COPIE_ADR = Hexa($r); $env:CRS_OT_COPIE_TAILLE = Hexa($taille)
	$args_mame = @("genesis", "-cart", "`"$P\megadrive\proto\out\rom.bin`"")
}
$env:CRS_OT_N = "$N"; $env:CRS_OT_COPIES = $Copies
$env:CRS_OT_SORTIE = "$sortie\objets_${Machine}_demo.txt"; $env:CRS_OT_COPIE_PREFIXE = "$dossierCopies\".Replace("\", "/")
$env:CRS_OT_AVEC = ""
$a = $args_mame + @("-video", "none", "-sound", "none", "-nothrottle", "-skip_gameinfo", "-seconds_to_run", "900",
	"-autoboot_script", "`"$P\tools\mame\objets_trace.lua`"")
$p = Start-Process -FilePath "$P\emulation\mame\mame.exe" -WorkingDirectory "$P\emulation\mame" -ArgumentList $a -PassThru -WindowStyle Hidden
$p.WaitForExit()
"fini : $env:CRS_OT_SORTIE"
