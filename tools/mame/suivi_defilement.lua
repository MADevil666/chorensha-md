-- suivi_defilement.lua : relève à chaque image les registres de défilement du plan graphique X68000
-- (CRTC R12..R19, $E80018-$E80027 : X/Y des pages graphiques 0 à 3) et la position du vaisseau.
-- Sortie : CRS_DEFIL_FICHIER (TSV). Les écritures sont interceptées (les registres ne se relisent pas).
local out = os.getenv("CRS_DEFIL_FICHIER") or "defilement.tsv"
local base = tonumber(os.getenv("CRS_BASE") or "0x65AE0")
local f = io.open(out, "w")
f:write("image\tg0x\tg0y\tg1x\tg1y\tg2x\tg2y\tg3x\tg3y\tvx\tvy\n")
local regs = {0, 0, 0, 0, 0, 0, 0, 0}
local frame = 0
local function s16(v) if v >= 0x8000 then return v - 0x10000 end return v end

local function install()
	local mem = manager.machine.devices[":maincpu"].spaces["program"]
	CRS_DEFIL_TAP = mem:install_write_tap(0xE80018, 0xE80027, "defil", function(offset, data, mask)
		local i = (offset - 0xE80018) // 2 + 1
		if mask == 0xFFFF or mask == 0xFFFF0000 or mask == 0x0000FFFF then
			regs[i] = data & 0xFFFF
		end
		return data
	end)
end

local function on_frame()
	frame = frame + 1
	if frame == 600 then install() end
	if frame < 600 then return end
	local mem = manager.machine.devices[":maincpu"].spaces["program"]
	f:write(string.format("%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\n", frame,
		regs[1], regs[2], regs[3], regs[4], regs[5], regs[6], regs[7], regs[8],
		s16(mem:read_u16(base + 0x4cc9e)), s16(mem:read_u16(base + 0x4cca0))))
end

CRS_DEFIL_SUBS = { emu.add_machine_frame_notifier(on_frame),
	emu.add_machine_reset_notifier(function() if frame >= 600 then install() end end),
	emu.add_machine_stop_notifier(function() f:close() end) }
