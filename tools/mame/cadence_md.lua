-- cadence_md.lua : cadence réelle du jeu sur la ROM Mega Drive (tools/recomp/cadence.py). La partie est jouée par le
-- pilote automatique de la ROM (crs_auto, réglé sur les étapes de logique) : deux ROM de vitesses différentes jouent
-- exactement la même partie. Une ligne par trame vidéo : étapes affichées, score, saturations (sprites du jeu, tirs, effets, objets).
local function env(n, d) local v = os.getenv(n); if v == nil or v == "" then return d end; return v end
local A_N, A_AUTO, A_SCORE = tonumber(env("CRS_CD_N")), tonumber(env("CRS_CD_AUTO")), tonumber(env("CRS_CD_SCORE"))
local A_SAT, A_INTRO, A_TITRE = tonumber(env("CRS_CD_SAT")), tonumber(env("CRS_CD_INTRO")), tonumber(env("CRS_CD_TITRE"))
local pas_max, stage, boss = tonumber(env("CRS_CD_PAS", "4000")), tonumber(env("CRS_CD_STAGE", "0")), env("CRS_CD_BOSS", "0") == "1"
local demo = env("CRS_CD_DEMO", "0") == "1"
local pokes = {}
for a, v in string.gmatch(env("CRS_CD_POKE", ""), "(%w+)=(%w+)") do pokes[#pokes + 1] = { tonumber(a), tonumber(v) } end
local snaps = {}
for n in string.gmatch(env("CRS_CD_SNAP", ""), "%d+") do snaps[#snaps + 1] = tonumber(n) end
local f = io.open(env("CRS_CD_SORTIE"), "w")
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local pad = manager.machine.ioport.ports[":ctrl1:mdpad:PAD"]
local appuis, debut = {}, 0
if not demo then
	-- comme releve_appelants.lua : code du titre, CONFIGURE (MUTEKI, STAGE, tour, BOSS_ONLY, POWER 4, EFFECTS)
	local seq = { "Up", "Up", "Down", "Down", "Left", "Right", "Left", "Right", "Down", "Down", "A" }
	local function plus(n, k) for _ = 1, n do seq[#seq + 1] = k end end
	plus(7, "Down"); plus(1, "A"); plus(1, "Down"); plus(math.max(stage & 15, 1) - 1, "Right")
	plus(1, "Down"); plus(stage >> 4, "Right"); plus(3, "Down")
	if boss then plus(1, "A") end
	plus(1, "Down"); plus(4, "Right"); plus(1, "Down"); plus(({ 2, 3, 1, 0 })[tonumber(env("CRS_CD_EFFETS", "0")) + 1], "A")
	plus(1, "Start"); plus(1, "Up")
	if stage == 0 then plus(1, "Up") end
	plus(1, "A")
	for k, nom in ipairs(seq) do appuis[200 + 10 * k] = "P1 " .. nom end
	debut = 210 + 10 * #seq
end
-- CRS_CD_IMAGES = fichier : empreinte de chaque image affichée (cadence.py --images)
local g = env("CRS_CD_IMAGES", "") ~= "" and io.open(env("CRS_CD_IMAGES"), "w") or nil
local ecran = manager.machine.screens[":megadriv"]
if ecran == nil then for _, e in pairs(manager.machine.screens) do ecran = e end end
local image, tenu, n0 = 0, nil, nil
CRS_CD_SUB = emu.add_machine_frame_notifier(function()
	image = image + 1
	if tenu then pad.fields[tenu]:clear_value(); tenu = nil end
	if appuis[image] then tenu = appuis[image]; pad.fields[tenu]:set_value(1) end
	mem:write_u16(A_INTRO, 1)
	if demo then mem:write_u16(A_TITRE, 1) else mem:write_u16(A_AUTO, 240) end
	for _, p in ipairs(pokes) do mem:write_u16(p[1], p[2]) end
	if image <= debut then return end
	local n = mem:read_u32(A_N)
	if n0 == nil then n0 = n end
	n = n - n0
	for k, s in ipairs(snaps) do if s >= 0 and n >= s then snaps[k] = -1; manager.machine.video:snapshot() end end
	f:write(string.format("%d %d %d %d %d %d\n", n, mem:read_u32(A_SCORE), mem:read_u32(A_SAT), mem:read_u32(A_SAT + 4), mem:read_u32(A_SAT + 8), mem:read_u32(A_SAT + 12)))
	if g then
		-- empreinte de l'aire de jeu (256 x 224, sans le HUD) telle qu'affichée
		local px, larg = ecran:pixels()
		local h = 0
		for y = 0, 223 do
			local p = y * larg * 4 + 1
			for q = p, p + 255 * 4, 32 do
				local a1, b1, c1, d1 = string.unpack("<I8I8I8I8", px, q)
				h = ((((h * 1000003) ~ a1) * 1000003 ~ b1) * 1000003 ~ c1) * 1000003 ~ d1
			end
		end
		g:write(string.format("%d %x\n", n, h))
	end
	if n >= pas_max or image > 6 * pas_max + 3000 then f:close(); if g then g:close() end; manager.machine:exit() end
end)
