-- releve_decor.lua : pendant une partie (scénario de scenario_md.lua chargé avant, via CRS_SCEN), relève à chaque
-- image les rangées de la carte du décor autour des curseurs des 2 couches et la palette graphique de travail.
-- CRS_RD_RAM = adresse de crs_ram ; CRS_RD_CUR = décalage de decor_curseur0 ; CRS_RD_PAL = décalage de D_04a11c ;
-- CRS_RD_NIV = décalage de D_04a0ee ; CRS_RD_SORTIE = fichier ; CRS_RD_FIN = dernière image.
-- Sortie : « R couche rangée nombre » et « P stage nombre 256 mots hexa » (palettes distinctes).
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local RAM = tonumber(os.getenv("CRS_RD_RAM"))
local CUR, PAL, NIV = tonumber(os.getenv("CRS_RD_CUR")), tonumber(os.getenv("CRS_RD_PAL")), tonumber(os.getenv("CRS_RD_NIV"))
local FIN = tonumber(os.getenv("CRS_RD_FIN") or "12000")
local rangs, pals, ordre = {}, {}, {}
local image = 0
CRS_RD = emu.add_machine_frame_notifier(function()
	image = image + 1
	if image > 200 then
		for c = 0, 1 do
			local r = mem:read_i16(RAM + CUR + 2 * c) >> 5
			for k = -1, 9 do
				local cle = c .. " " .. ((r + k) & 1023)
				rangs[cle] = (rangs[cle] or 0) + 1
			end
		end
		if image % 8 == 0 then
			local t = {}
			for i = 0, 255 do t[#t + 1] = string.format("%04X", mem:read_u16(RAM + PAL + 2 * i)) end
			local cle = (mem:read_u16(RAM + NIV) & 0xFF) .. " " .. table.concat(t, " ")
			if not pals[cle] then ordre[#ordre + 1] = cle end
			pals[cle] = (pals[cle] or 0) + 1
		end
	end
	if image == FIN then
		local f = io.open(os.getenv("CRS_RD_SORTIE"), "w")
		for k, n in pairs(rangs) do f:write("R " .. k .. " " .. n .. "\n") end
		for _, k in ipairs(ordre) do
			local niv, reste = k:match("^(%d+) (.*)$")
			f:write("P " .. niv .. " " .. pals[k] .. " " .. reste .. "\n")
		end
		f:close()
		manager.machine:exit()
	end
end)
