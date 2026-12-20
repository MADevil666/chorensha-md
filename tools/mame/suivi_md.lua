-- suivi_md.lua : relève à chaque image la position du vaisseau dans le prototype Mega Drive (pilote genesis).
-- Adresses lues dans megadrive/proto/out/symbol.txt, passées par variables d'environnement :
--   CRS_MD_VX, CRS_MD_VY, CRS_MD_READS (adresses hexadécimales), CRS_SUIVI_FICHIER (sortie TSV)
--   CRS_SNAP_IMAGES : liste d'images où prendre une capture, séparées par des virgules
local out = os.getenv("CRS_SUIVI_FICHIER") or "md.tsv"
local ax = tonumber(os.getenv("CRS_MD_VX"), 16)
local ay = tonumber(os.getenv("CRS_MD_VY"), 16)
local ar = tonumber(os.getenv("CRS_MD_READS"), 16)
local snaps = {}
for n in string.gmatch(os.getenv("CRS_SNAP_IMAGES") or "", "%d+") do snaps[tonumber(n)] = true end
local f = io.open(out, "w")
f:write("image\tx\ty\tlectures\n")
local frame = 0
local function s16(v) if v >= 0x8000 then return v - 0x10000 end return v end
local function on_frame()
	frame = frame + 1
	local mem = manager.machine.devices[":maincpu"].spaces["program"]
	f:write(string.format("%d\t%d\t%d\t%d\n", frame, s16(mem:read_u16(ax)), s16(mem:read_u16(ay)), mem:read_u16(ar)))
	if snaps[frame] then manager.machine.video:snapshot() end
end
CRS_MD_SUBS = { emu.add_machine_frame_notifier(on_frame),
	emu.add_machine_stop_notifier(function() f:close() end) }
