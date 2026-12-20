-- vram_md.lua : prototype Mega Drive (pilote genesis). Relève la VRAM vidéo (64 Ko) quand la couche 0
-- du moteur de décor atteint une position donnée, pour vérification par tools/verif_decor_md.py.
--   CRS_MD_COUCHES : adresse hexadécimale de la variable « couches » (megadrive/proto/out/symbol.txt)
--   CRS_MD_ECRANS  : positions écran (pos >> 8) de la couche 0 à relever, séparées par des virgules
--   CRS_MD_SORTIE  : préfixe des fichiers de sortie (<préfixe>_<position>.bin + .txt)
local base = tonumber(os.getenv("CRS_MD_COUCHES"), 16)
local pref = os.getenv("CRS_MD_SORTIE") or "vram_md"
local cibles, reste = {}, 0
for n in string.gmatch(os.getenv("CRS_MD_ECRANS") or "", "-?%d+") do cibles[tonumber(n)] = true; reste = reste + 1 end
local TAILLE = 28    -- sizeof(Couche) : cible, vit, pos (s32), ecran, curseur, debut, fin (s16), carte, plan
local function s16(v) if v >= 0x8000 then return v - 0x10000 end return v end
local image = 0
CRS_VRAM_MD = emu.add_machine_frame_notifier(function()
	image = image + 1
	local mem = manager.machine.devices[":maincpu"].spaces["program"]
	local e0 = s16(mem:read_u16(base + 12))
	if image % 300 == 0 then
		local j = io.open(pref .. "_journal.txt", "a")
		j:write(string.format("%d\t%d\t%d\t%d\n", image, e0, s16(mem:read_u16(base + 14)), mem:read_u32(base + 8)))
		j:close()
	end
	if not cibles[e0] then return end
	cibles[e0] = nil
	-- MAME n'expose pas la VRAM du VDP : on la lit par les ports, comme le 68000 (commande de lecture
	-- VRAM à l'adresse 0, auto-incrément de 2 réglé par SGDK). Cela modifie l'adresse courante du VDP :
	-- un seul relevé par lancement (CRS_MD_ECRANS ne doit contenir qu'une position).
	mem:write_u16(0xC00004, 0x0000)
	mem:write_u16(0xC00004, 0x0000)
	local t = {}
	for a = 0, 0xFFFF, 2 do
		local w = mem:read_u16(0xC00000)
		t[#t + 1] = string.char(w >> 8, w & 0xFF)
	end
	local f = io.open(string.format("%s_%d.bin", pref, e0), "wb")
	f:write(table.concat(t))
	f:close()
	f = io.open(string.format("%s_%d.txt", pref, e0), "w")
	for i = 0, 1 do
		local b = base + i * TAILLE
		f:write(string.format("%d\t%d\t%d\n", s16(mem:read_u16(b + 12)), s16(mem:read_u16(b + 14)), image))
	end
	f:close()
	reste = reste - 1
	if reste == 0 then manager.machine:exit() end
end)
