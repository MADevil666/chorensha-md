-- profil_images.lua : relève à chaque trame les instants crs_profil[0..7] de la ROM Mega Drive (lignes vidéo)
-- et le compteur image_jeu, pour situer les images lentes.
--   CRS_PI_PROFIL, CRS_PI_IMAGE : adresses ; CRS_PI_N : trames ; CRS_PI_SORTIE : fichier
--   CRS_PI_POKE = "adr=val,..." : mots écrits à chaque trame
local function env(n, d) local v = os.getenv(n); if v == nil or v == "" then return d end; return v end
local A, AI = tonumber(env("CRS_PI_PROFIL")), tonumber(env("CRS_PI_IMAGE"))
local n_max = tonumber(env("CRS_PI_N", "3000"))
local pokes = {}
for a, v in string.gmatch(env("CRS_PI_POKE", ""), "(%w+)=(%w+)") do pokes[#pokes + 1] = { tonumber(a), tonumber(v) } end
local f = io.open(env("CRS_PI_SORTIE", "profil_images.txt"), "w")
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local image, dernier = 0, -1
CRS_PI_SUB = emu.add_machine_frame_notifier(function()
	image = image + 1
	for _, p in ipairs(pokes) do mem:write_u16(p[1], p[2]) end
	local ij = mem:read_u16(AI)
	if ij ~= dernier then
		dernier = ij
		local p = {}
		for i = 0, 7 do p[i] = mem:read_u32(A + 4 * i) end
		-- image_jeu, logique avant objets, objets, décor, sprites (émission), total
		f:write(string.format("%d %d %d %d %d %d %d\n", image, ij, p[1] - p[0], p[2] - p[1], p[3] - p[2], p[6] - p[4], p[5] - p[0]))
	end
	if image >= n_max then f:close(); manager.machine:exit() end
end)
