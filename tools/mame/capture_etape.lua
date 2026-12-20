-- capture_etape.lua : capture d'écran quand le compteur image_jeu du jeu (D_04a0ca) atteint les valeurs
-- de CRS_CE_ETAPES (X68000 ou Mega Drive : adresse dans CRS_CE_IMAGE), à partir de l'image machine
-- CRS_CE_DEBUT. Quitte après la dernière. La capture est prise à l'image machine suivante (écran affiché).
local function env(n, d) local v = os.getenv(n); if v == nil or v == "" then return d end; return v end
local A = tonumber(env("CRS_CE_IMAGE"))
local debut = tonumber(env("CRS_CE_DEBUT", "1"))
local etapes, derniere = {}, 0
for n in string.gmatch(env("CRS_CE_ETAPES", ""), "%d+") do n = tonumber(n); etapes[n] = true; if n > derniere then derniere = n end end
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local image, tap, a_faire, fini = 0, nil, 0, false
CRS_CE_SUB = emu.add_machine_frame_notifier(function()
	image = image + 1
	if a_faire > 0 then
		a_faire = a_faire - 1
		if a_faire == 0 then
			manager.machine.video:snapshot()
			if fini then manager.machine:exit() end
		end
	end
	if image == debut then
		tap = mem:install_write_tap(A & ~1, (A & ~1) + 1, "capture_etape", function(offset, data, mask)
			local v = data & 0xFFFF
			if etapes[v] then
				a_faire = 2
				if v == derniere then fini = true end
			end
		end)
	end
end)
