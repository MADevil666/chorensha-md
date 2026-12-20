-- couverture.lua : relève quelles fonctions de SZ2.X s'exécutent (et à quelle image pour la première fois).
-- Lancement : mame x68000 ... -debug -debugger none -autoboot_script couverture.lua
-- Variables :
--   CRS_COUV_FONCTIONS : fichier des adresses de fonctions (hexa, base 0 du listing), une par ligne
--   CRS_COUV_DEBUT / CRS_COUV_FIN : images MAME de début et de fin du relevé
--   CRS_COUV_SORTIE : fichier de sortie (adresse listing \t première image)
--   CRS_COUV_NIVEAU_FIN : arrête aussi quand le niveau (D_04a0ee) dépasse cette valeur
--   CRS_BASE : adresse de chargement (défaut $065AE0)
--   CRS_COUV_AVEC : script supplémentaire chargé avec dofile (ex. partie_auto.lua, avec CRS_RELEVE vide)
local base = tonumber(os.getenv("CRS_BASE") or "0x65AE0")
local debut = tonumber(os.getenv("CRS_COUV_DEBUT") or "6017")
local fin = tonumber(os.getenv("CRS_COUV_FIN") or "10800")
local niveau_fin = tonumber(os.getenv("CRS_COUV_NIVEAU_FIN") or "99")
local sortie = os.getenv("CRS_COUV_SORTIE") or "couverture.txt"
local avec = os.getenv("CRS_COUV_AVEC")
if avec and avec ~= "" then dofile(avec) end

local adresses = {}
for l in io.lines(os.getenv("CRS_COUV_FONCTIONS")) do
	if l ~= "" then adresses[#adresses + 1] = tonumber(l, 16) end
end
local idx = {}        -- index de point d'arrêt -> adresse listing
local premiere = {}   -- adresse listing -> première image
local image = 0
local actif = false

local function termine()
	local f = io.open(sortie, "w")
	for _, a in ipairs(adresses) do
		f:write(string.format("%06x\t%s\n", a, premiere[a] and tostring(premiere[a]) or "-"))
	end
	f:close()
	manager.machine:exit()
end

CRS_COUV_SUB = emu.add_machine_frame_notifier(function()
	image = image + 1
	local cpu = manager.machine.devices[":maincpu"]
	if image == debut then
		cpu.debug:bpclear()
		for _, a in ipairs(adresses) do
			-- l'action désactive le point d'arrêt (index connu après création) puis repart
			local i = cpu.debug:bpset(base + a, "1", "")
			cpu.debug:bpclear(i)
			-- (les nombres des commandes du débogueur MAME sont en hexadécimal)
			local j = cpu.debug:bpset(base + a, "1", string.format("bpdisable %x; g", i + 1))
			if j ~= i + 1 then print("[couverture] index inattendu", i, j) end
			idx[j] = a
		end
		actif = true
		manager.machine.debugger.execution_state = "run"
		return
	end
	if not actif then return end
	for i, bp in pairs(cpu.debug:bplist()) do
		if not bp.enabled and idx[i] and not premiere[idx[i]] then premiere[idx[i]] = image end
	end
	local niveau = cpu.spaces["program"]:read_u16(base + 0x4a0ee)
	if image >= fin or niveau > niveau_fin then termine() end
end)
