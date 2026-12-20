-- sonde_md.lua : liste les périphériques, espaces, zones partagées et régions du pilote genesis
-- (diagnostic), à l'image 200, puis quitte.
local image = 0
CRS_SONDE = emu.add_machine_frame_notifier(function()
	image = image + 1
	if image ~= 200 then return end
	local f = io.open(os.getenv("CRS_SONDE_FICHIER") or "sonde.txt", "w")
	for tag, dev in pairs(manager.machine.devices) do
		local s = ""
		for name, _ in pairs(dev.spaces) do s = s .. " " .. name end
		f:write("périph " .. tag .. " :" .. s .. "\n")
	end
	for tag, sh in pairs(manager.machine.memory.shares) do
		f:write(string.format("partage %s : %d octets, largeur %d\n", tag, sh.size, sh.bitwidth))
	end
	for tag, r in pairs(manager.machine.memory.regions) do
		f:write(string.format("région %s : %d octets\n", tag, r.size))
	end
	f:close()
	manager.machine:exit()
end)
