-- scenario_md.lua : suite d'actions à des images données, puis quitte.
-- CRS_SCEN = "image:action image:action ..." ; action = snap (capture d'écran) ou le nom d'un champ de la
-- manette 1 sans espace ("P1_Down", "P1_A", "P1_Start"...) : appui tenu 4 images. "fin" : quitter.
-- "w16_ADRESSE_VALEUR" / "w32_ADRESSE_VALEUR" (hexadécimal) : écriture en mémoire du 68000.
local port = manager.machine.ioport.ports[":ctrl1:mdpad:PAD"]
local actions, image, tenus = {}, 0, {}
for n, a in string.gmatch(os.getenv("CRS_SCEN") or "", "(%d+):([%w_]+)") do
	n = tonumber(n); actions[n] = actions[n] or {}; table.insert(actions[n], a)
end
CRS_SCENARIO = emu.add_machine_frame_notifier(function()
	image = image + 1
	for nom, fin in pairs(tenus) do
		if image >= fin then port.fields[nom]:set_value(0); tenus[nom] = nil end
	end
	for _, a in ipairs(actions[image] or {}) do
		if a == "snap" then manager.machine.video:snapshot()
		elseif a == "fin" then manager.machine:exit()
		elseif a:match("^w%d%d_") then
			local t, ad, v = a:match("^w(%d%d)_(%x+)_(%x+)$")
			local mem = manager.machine.devices[":maincpu"].spaces["program"]
			if t == "16" then mem:write_u16(tonumber(ad, 16), tonumber(v, 16)) else mem:write_u32(tonumber(ad, 16), tonumber(v, 16)) end
		else
			local nom = a:gsub("_", " ")
			port.fields[nom]:set_value(1); tenus[nom] = image + 4
		end
	end
end)
