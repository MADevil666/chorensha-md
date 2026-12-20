-- suivi_moteur_decor.lua : relève à chaque image l'état du moteur de défilement du décor de SZ2.X
-- (F_0056ae et son API : F_005998 init, F_0058de boucle, F_005906 boucle + curseur, F_005938 segment suivant).
-- Deux couches (0 = map.bg0, 1 = map.bg1). Sortie : CRS_DECOR_FICHIER (TSV).
local out = os.getenv("CRS_DECOR_FICHIER") or "moteur_decor.tsv"
local base = tonumber(os.getenv("CRS_BASE") or "0x65AE0")
local W = {  -- nom, adresse, taille (2 = mot signé, 4 = long signé)
	{"cible0", 0x5932a, 4}, {"cible1", 0x5932e, 4}, {"vit0", 0x59332, 4}, {"vit1", 0x59336, 4},
	{"pos0", 0x5933a, 4}, {"pos1", 0x5933e, 4}, {"curseur0", 0x9025e, 2}, {"curseur1", 0x90260, 2},
	{"ecran0", 0x90466, 2}, {"ecran1", 0x90468, 2},
	{"fin0", 0x9046a, 2}, {"fin1", 0x9046c, 2}, {"debut0", 0x90472, 2}, {"debut1", 0x90474, 2},
	{"suiv_debut0", 0x90476, 2}, {"suiv_debut1", 0x90478, 2}, {"suiv_fin0", 0x9047a, 2}, {"suiv_fin1", 0x9047c, 2},
	{"attente0", 0x9046e, 2}, {"attente1", 0x90470, 2}, {"banque", 0x90462, 2}, {"decal_x", 0x90464, 2},
	{"phase", 0x59328, 2}, {"minuterie", 0x59326, 2}, {"niveau", 0x4a0ee, 2},
}
local f = io.open(out, "w")
local names = {"image"}
for _, w in ipairs(W) do names[#names + 1] = w[1] end
f:write(table.concat(names, "\t") .. "\n")
local frame = 0
local function s(v, n)
	if n == 2 then if v >= 0x8000 then return v - 0x10000 end return v end
	if v >= 0x80000000 then return v - 0x100000000 end return v
end
CRS_DECOR_SUBS = {
	emu.add_machine_frame_notifier(function()
		frame = frame + 1
		if frame < 600 then return end
		local mem = manager.machine.devices[":maincpu"].spaces["program"]
		local t = {tostring(frame)}
		for _, w in ipairs(W) do
			local v = (w[3] == 2) and mem:read_u16(base + w[2]) or mem:read_u32(base + w[2])
			t[#t + 1] = tostring(s(v, w[3]))
		end
		f:write(table.concat(t, "\t") .. "\n")
	end),
	emu.add_machine_stop_notifier(function() f:close() end),
}
