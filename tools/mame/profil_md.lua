-- profil_md.lua : après CRS_PR_N images, lit les cumuls de temps tenus par la ROM Mega Drive
-- (crs_profil_somme[6][3] : somme, maximum, nombre d'images de plus d'une trame ; crs_profil_n) et les écrit.
local function env(n, d) local v = os.getenv(n); if v == nil or v == "" then return d end; return v end
local A = tonumber(env("CRS_PR_ADR"))         -- crs_profil_somme
local AN = tonumber(env("CRS_PR_ADR_N"))      -- crs_profil_n
local n_max = tonumber(env("CRS_PR_N", "3000"))
local sortie = env("CRS_PR_SORTIE", "profil.txt")
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local noms = { "logique avant objets", "objets", "decor", "(entre)", "sprites + affichage", "total", " dont emission pieces", " dont liens table", " dont decor" }
local image = 0
-- CRS_PR_POKE = "adr=val,..." : mots écrits à chaque image (ex. crs_filtre pour comparer les réglages d'effets)
local pokes = {}
for a, v in string.gmatch(env("CRS_PR_POKE", ""), "(%w+)=(%w+)") do pokes[#pokes + 1] = { tonumber(a), tonumber(v) } end
CRS_PR_SUB = emu.add_machine_frame_notifier(function()
	image = image + 1
	mem:write_u16(tonumber(env("CRS_PR_ACTIF")), 1)     -- mesures de temps faites seulement à la demande (crs.c)
	for _, p in ipairs(pokes) do mem:write_u16(p[1], p[2]) end
	if image >= n_max then
		local n = mem:read_u32(AN)
		local f = io.open(sortie, "w")
		f:write(string.format("%d images de logique en %d trames\n", n, image))
		for i = 0, 8 do
			local s, m, t = mem:read_u32(A + 12 * i), mem:read_u32(A + 12 * i + 4), mem:read_u32(A + 12 * i + 8)
			f:write(string.format("%-22s moyenne %6.1f lignes  max %5d  (> 1 trame : %d)\n", noms[i + 1], s / math.max(1, n), m, t))
		end
		local AC = tonumber(env("CRS_PR_ADR_C", "0"))
		if AC ~= 0 then
			f:write(string.format("par image : chargements %.2f, echecs %.2f, conversions %.2f, elements %.1f, sprites %.1f\n",
				mem:read_u32(AC) / n, mem:read_u32(AC + 4) / n, mem:read_u32(AC + 8) / n, mem:read_u32(AC + 12) / n, mem:read_u32(AC + 16) / n))
		end
		f:close()
		manager.machine:exit()
	end
end)

-- ROM Mega Drive : CRS_SANS_TITRE = adresse de crs_sans_titre (menu.c) ; 1 à chaque image = pas d'écran titre,
-- la démonstration démarre tout de suite
local st = os.getenv("CRS_SANS_TITRE") or ""
local SANS_TITRE = tonumber(st) or tonumber(st, 16)
if SANS_TITRE then
	CRS_SANS_TITRE_SUB = emu.add_machine_frame_notifier(function()
		manager.machine.devices[":maincpu"].spaces["program"]:write_u16(SANS_TITRE, 1)
	end)
end