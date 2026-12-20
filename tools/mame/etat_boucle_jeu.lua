-- etat_boucle_jeu.lua : sauvegarde les sections données + bss de SZ2.X à l'entrée de boucle_jeu
-- (début d'une partie ou de la démo), avec la commande « save » du débogueur MAME.
-- Lancement : mame x68000 ... -debug -debugger none -autoboot_script etat_boucle_jeu.lua
-- Variables : CRS_ETAT_FICHIER (sortie), CRS_ETAT_APRES (image à partir de laquelle on arme, défaut 5000),
--             CRS_ETAT_AVEC (script supplémentaire, ex. partie_auto.lua), CRS_BASE.
local base = tonumber(os.getenv("CRS_BASE") or "0x65AE0")
local apres = tonumber(os.getenv("CRS_ETAT_APRES") or "5000")
local fichier = (os.getenv("CRS_ETAT_FICHIER") or "etat.bin"):gsub("\\", "/")
local avec = os.getenv("CRS_ETAT_AVEC")
if avec and avec ~= "" then dofile(avec) end
local DEBUT, TAILLE = 0x3C104, 0xDEB0 + 0x48C56
local image, arme, fini = 0, false, 0
CRS_ETAT_SUB = emu.add_machine_frame_notifier(function()
	image = image + 1
	local cpu = manager.machine.devices[":maincpu"]
	if image == apres and not arme then
		arme = true
		-- point d'arrêt à l'entrée de boucle_jeu : sauvegarde puis reprise
		cpu.debug:bpset(base + 0x38a2, "1",
			string.format('save "%s",%x,%x; bpclear; g', fichier, base + DEBUT, TAILLE))
		manager.machine.debugger.execution_state = "run"
	end
	if arme then
		local f = io.open(fichier, "rb")
		if f then
			f:close()
			fini = fini + 1
			if fini > 2 then manager.machine:exit() end
		end
	end
end)
