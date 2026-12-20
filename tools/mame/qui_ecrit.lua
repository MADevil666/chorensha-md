-- qui_ecrit.lua : note le PC du processeur à chaque écriture dans une plage d'adresses.
--   CRS_QE_DEBUT, CRS_QE_FIN (adresses), CRS_QE_SORTIE (fichier), CRS_QE_MAX (nombre d'écritures notées),
--   CRS_QE_IMAGE (image machine où l'on arme), CRS_QE_AVEC (script supplémentaire)
local function env(n, d) local v = os.getenv(n); if v == nil or v == "" then return d end; return v end
local d, f = tonumber(env("CRS_QE_DEBUT", "0")), tonumber(env("CRS_QE_FIN", "0"))
local sortie = io.open(env("CRS_QE_SORTIE", "qui_ecrit.txt"), "w")
local max, n = tonumber(env("CRS_QE_MAX", "200")), 0
local arme = tonumber(env("CRS_QE_IMAGE", "1"))
local avec = env("CRS_QE_AVEC", nil)
if avec then dofile(avec) end
local cpu = manager.machine.devices[":maincpu"]
local mem = cpu.spaces["program"]
local image, tap = 0, nil
CRS_QE_SUB = emu.add_machine_frame_notifier(function()
	image = image + 1
	if image == arme then
		tap = mem:install_write_tap(d, f, "qui_ecrit", function(offset, data, mask)
			sortie:write(string.format("image %d pc=%06x adr=%06x val=%04x masque=%04x\n", image,
				cpu.state["PC"].value, offset, data, mask))
			n = n + 1
			if n >= max then sortie:close(); manager.machine:exit() end
		end)
	end
end)
