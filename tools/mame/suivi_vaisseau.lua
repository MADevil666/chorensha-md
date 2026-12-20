-- suivi_vaisseau.lua : relève à chaque image la position du vaisseau de Cho Ren Sha 68k (x68000).
-- Adresses du désassemblage + adresse de chargement de SZ2.X ($065AE0 sous MAME, démarrage sur disquette).
--   D_04cc9e = X, D_04cca0 = Y (1/64 de pixel), D_090490 = vitesse, D_04a0ba = mode lent
-- Variables d'environnement : CRS_SUIVI_FICHIER (sortie TSV), CRS_BASE (défaut 0x65AE0)
local out = os.getenv("CRS_SUIVI_FICHIER") or "vaisseau.tsv"
local base = tonumber(os.getenv("CRS_BASE") or "0x65AE0")
local f = io.open(out, "w")
-- + lecture du replay : D_03c22a = pointeur du flux des directions, D_081ffc = direction courante,
--   D_081ffe = images restantes, D_05939a = compteur de réapparition
f:write("image\tx\ty\tvitesse\tlent\tauto\trep_ptr\trep_dir\trep_reste\treapparition\n")
local frame = 0
-- CRS_SNAP_IMAGES : images où prendre une capture d'écran (liste séparée par des virgules)
local snaps = {}
for n in string.gmatch(os.getenv("CRS_SNAP_IMAGES") or "", "%d+") do snaps[tonumber(n)] = true end
local function s16(v) if v >= 0x8000 then return v - 0x10000 end return v end
local function on_frame()
	frame = frame + 1
	local mem = manager.machine.devices[":maincpu"].spaces["program"]
	f:write(string.format("%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\n", frame,
		s16(mem:read_u16(base + 0x4cc9e)), s16(mem:read_u16(base + 0x4cca0)),
		mem:read_u16(base + 0x90490), mem:read_u16(base + 0x4a0ba), mem:read_u16(base + 0x90494),
		mem:read_u32(base + 0x3c22a) - base - 0x61ffc, mem:read_u16(base + 0x81ffc),
		s16(mem:read_u16(base + 0x81ffe)), mem:read_u16(base + 0x5939a)))
	if snaps[frame] then manager.machine.video:snapshot() end
end
CRS_SUIVI_SUBS = { emu.add_machine_frame_notifier(on_frame),
	emu.add_machine_stop_notifier(function() f:close() end) }
