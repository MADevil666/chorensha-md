-- ecritures.lua : relève les octets écrits par le jeu dans ses sections données + bss (SZ2.X), et le
-- nombre minimal d'objets libres (D_059322), entre deux images. Sert à dimensionner la RAM Mega Drive.
-- Variables : CRS_ECR_DEBUT, CRS_ECR_FIN (images), CRS_ECR_SORTIE (fichier), CRS_ECR_NIVEAU_FIN,
--             CRS_BASE (défaut $065AE0), CRS_ECR_AVEC (script supplémentaire, ex. partie_auto.lua)
local base = tonumber(os.getenv("CRS_BASE") or "0x65AE0")
local debut = tonumber(os.getenv("CRS_ECR_DEBUT") or "6017")
local fin = tonumber(os.getenv("CRS_ECR_FIN") or "20000")
local niveau_fin = tonumber(os.getenv("CRS_ECR_NIVEAU_FIN") or "99")
local sortie = os.getenv("CRS_ECR_SORTIE") or "ecritures.txt"
local avec = os.getenv("CRS_ECR_AVEC")
if avec and avec ~= "" then dofile(avec) end
local DEBUT_DONNEES, FIN_BSS = 0x3C104, 0x3C104 + 0xDEB0 + 0x48C56
local ecrits = {}
local image, libres_min, tap = 0, 9999, nil
local function termine()
	local f = io.open(sortie, "w")
	f:write(string.format("objets_libres_min\t%d\n", libres_min))
	local t = {}
	for a, _ in pairs(ecrits) do t[#t + 1] = a end
	table.sort(t)
	for _, a in ipairs(t) do f:write(string.format("%06x\n", a)) end
	f:close()
	manager.machine:exit()
end
CRS_ECR_SUB = emu.add_machine_frame_notifier(function()
	image = image + 1
	local mem = manager.machine.devices[":maincpu"].spaces["program"]
	if image == debut then
		tap = mem:install_write_tap(base + DEBUT_DONNEES, base + FIN_BSS - 1, "ecritures", function(offset, data, mask)
			local a = offset - base
			if mask & 0xff00 ~= 0 then ecrits[a & ~1] = true end
			if mask & 0x00ff ~= 0 then ecrits[a | 1] = true end
		end)
	end
	if image > debut then
		local l = mem:read_u16(base + 0x59322)
		if l < libres_min then libres_min = l end
		if image >= fin or mem:read_u16(base + 0x4a0ee) > niveau_fin then termine() end
	end
end)
