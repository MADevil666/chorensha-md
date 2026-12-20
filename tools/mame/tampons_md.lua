-- tampons_md.lua : relève à chaque image les demandes d'affichage du code d'origine sur la ROM Mega Drive
-- (crs_obj_tampon : objets composés, crs_spr_tampon : sprites simples).
--   CRS_TM_OBJ, CRS_TM_OBJ_PTR, CRS_TM_SPR, CRS_TM_SPR_PTR : adresses (symbol.txt)
--   CRS_TM_N : nombre d'images ; CRS_TM_SORTIE : fichier
local function env(n, d) local v = os.getenv(n); if v == nil or v == "" then return d end; return v end
local A_OBJ, A_OBJP = tonumber(env("CRS_TM_OBJ")), tonumber(env("CRS_TM_OBJ_PTR"))
local A_SPR, A_SPRP = tonumber(env("CRS_TM_SPR")), tonumber(env("CRS_TM_SPR_PTR"))
local n_max = tonumber(env("CRS_TM_N", "3000"))
local f = io.open(env("CRS_TM_SORTIE", "tampons.txt"), "w")
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local image = 0
CRS_TM_SUB = emu.add_machine_frame_notifier(function()
	image = image + 1
	local t = { "I " .. image }
	local no = ((mem:read_u32(A_OBJP) & 0xFFFFFF) - A_OBJ) // 8
	for k = 0, no - 1 do
		local a = A_OBJ + 8 * k
		t[#t + 1] = string.format("O %d %d %d %d", mem:read_i16(a), mem:read_i16(a + 2), mem:read_u16(a + 4), mem:read_u16(a + 6))
	end
	local ns = ((mem:read_u32(A_SPRP) & 0xFFFFFF) - A_SPR) // 8
	for k = 0, ns - 1 do
		local a = A_SPR + 8 * k
		t[#t + 1] = string.format("S %d %d %d %d", mem:read_u16(a), mem:read_u16(a + 2), mem:read_u16(a + 4), mem:read_u16(a + 6))
	end
	f:write(table.concat(t, "\n"), "\n")
	if image >= n_max then f:close(); manager.machine:exit() end
end)
