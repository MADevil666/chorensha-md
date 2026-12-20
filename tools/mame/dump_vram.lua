-- dump_vram.lua : à une image donnée, sauvegarde la mémoire vidéo du X68000 (PCG + données BG),
-- les palettes et les registres BG, puis prend une capture d'écran.
-- Variables d'environnement : CRS_DUMP_FRAME (image MAME, défaut 7600), CRS_DUMP_DIR (dossier de sortie).
local target = tonumber(os.getenv("CRS_DUMP_FRAME") or "7600")
local outdir = os.getenv("CRS_DUMP_DIR") or "."
local n = 0

local function dump(mem, a0, a1, name)
	local f = assert(io.open(outdir .. "/" .. name, "wb"))
	for a = a0, a1, 2 do
		local w = mem:read_u16(a)
		f:write(string.char((w >> 8) & 0xFF, w & 0xFF))
	end
	f:close()
end

CRS_DUMP_SUB = emu.add_machine_frame_notifier(function()
	n = n + 1
	if n == target then
		local mem = manager.machine.devices[":maincpu"].spaces["program"]
		dump(mem, 0xEB8000, 0xEBFFFF, "pcg_bg.bin")       -- PCG + pages BG0/BG1 (0xEBC000 / 0xEBE000)
		dump(mem, 0xE82000, 0xE823FF, "palettes.bin")     -- graphique (256) + texte/sprites/BG (256)
		dump(mem, 0xEB0000, 0xEB03FF, "sprites.bin")
		dump(mem, 0xEB0800, 0xEB0811, "bg_regs.bin")
		dump(mem, 0xE82400, 0xE82601, "video_ctrl.bin")
		manager.machine.video:snapshot()
		print("[dump_vram] image " .. n .. " sauvegardée dans " .. outdir)
	end
end)
