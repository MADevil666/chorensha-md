-- dump_gvram.lua : copie la VRAM graphique du X68000 ($C00000-$CFFFFF) à une image donnée.
-- Mode 256 couleurs : page 0 = $C00000 (512x512, un pixel par mot, octet bas), page 1 = $C80000.
-- Variables : CRS_DUMP_FRAME (image MAME), CRS_DUMP_FICHIER (sortie binaire 1 Mo)
local target = tonumber(os.getenv("CRS_DUMP_FRAME") or "7889")
local out = os.getenv("CRS_DUMP_FICHIER") or "gvram.bin"
local frame = 0
local function on_frame()
	frame = frame + 1
	if frame ~= target then return end
	local mem = manager.machine.devices[":maincpu"].spaces["program"]
	local f = io.open(out, "wb")
	local chunk = {}
	for a = 0xC00000, 0xCFFFFF, 2 do
		local w = mem:read_u16(a)
		chunk[#chunk + 1] = string.char(w >> 8, w & 0xFF)
		if #chunk == 4096 then f:write(table.concat(chunk)); chunk = {} end
	end
	f:write(table.concat(chunk)); f:close()
	print("[dump_gvram] image " .. frame .. " -> " .. out)
	manager.machine:exit()
end
CRS_GVRAM_SUB = emu.add_machine_frame_notifier(on_frame)
