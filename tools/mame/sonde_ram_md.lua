-- sonde_ram_md.lua : à l'image CRS_SONDE_IMAGE, affiche le PC du 68000 et des mots de RAM
-- (CRS_SONDE = "nom=adresse_hex[:taille] ..."), puis quitte.
local cpu = manager.machine.devices[":maincpu"]
local mem = cpu.spaces["program"]
local cible = tonumber(os.getenv("CRS_SONDE_IMAGE") or "300")
local image = 0
CRS_SONDE = emu.add_machine_frame_notifier(function()
	image = image + 1
	if image ~= cible then return end
	print(string.format("PC = %06X  SR = %04X  SP = %08X", cpu.state["PC"].value, cpu.state["SR"].value, cpu.state["SP"].value))
	for nom, adr, t in string.gmatch(os.getenv("CRS_SONDE") or "", "([%w_]+)=(%x+):?(%d*)") do
		local a = tonumber(adr, 16)
		if t == "4" then print(nom, string.format("%08X", mem:read_u32(a)))
		else print(nom, string.format("%04X", mem:read_u16(a))) end
	end
	manager.machine:exit()
end)
