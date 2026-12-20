-- objets_trace.lua : à chaque fin d'image de logique du jeu (écriture du compteur image_jeu, D_04a0ca),
-- relève l'état du jeu et la liste des objets actifs. Marche sur X68000 (SZ2.X) et sur Mega Drive
-- (code d'origine relogé) : toutes les adresses sont données par variables d'environnement, ce qui
-- permet de comparer les deux relevés ligne à ligne (tools/compare_objets.py).
--   CRS_OT_IMAGE   adresse de image_jeu            CRS_OT_TETE   adresse du pointeur de tête de liste
--   CRS_OT_VAISSEAU adresse de vaisseau_x (y à +2)  CRS_OT_HASARD adresse du compteur du hasard (mot)
--   CRS_OT_PHASE, CRS_OT_MINUTERIE, CRS_OT_LIBRES, CRS_OT_RANG : mots
--   CRS_OT_TEXTE   adresse du code d'origine (pour ramener les pointeurs de fonction à l'adresse d'origine)
--   CRS_OT_DEBUT   image machine où commence le relevé ; CRS_OT_N nombre d'images de logique ; CRS_OT_SORTIE
--   CRS_OT_AVEC    script supplémentaire
local function env(n, d) local v = os.getenv(n); if v == nil or v == "" then return d end; return v end
local function adr(n) return tonumber(env(n, "0")) end
local A_IMAGE, A_TETE, A_VAIS = adr("CRS_OT_IMAGE"), adr("CRS_OT_TETE"), adr("CRS_OT_VAISSEAU")
local A_HASARD, A_PHASE, A_MIN = adr("CRS_OT_HASARD"), adr("CRS_OT_PHASE"), adr("CRS_OT_MINUTERIE")
local A_LIBRES, A_RANG, A_TEXTE = adr("CRS_OT_LIBRES"), adr("CRS_OT_RANG"), adr("CRS_OT_TEXTE")
local debut = tonumber(env("CRS_OT_DEBUT", "1"))
local n_max = tonumber(env("CRS_OT_N", "3000"))
local sortie = env("CRS_OT_SORTIE", "objets_trace.txt")
local avec = env("CRS_OT_AVEC", nil)
if avec then dofile(avec) end

-- copies de la mémoire à certaines images de logique : CRS_OT_COPIES="50,200" ; CRS_OT_COPIE_ADR, CRS_OT_COPIE_TAILLE,
-- fichiers CRS_OT_COPIE_PREFIXE<image>.bin
local copies = {}
for k in string.gmatch(env("CRS_OT_COPIES", ""), "%d+") do copies[tonumber(k)] = true end
local copie_adr, copie_taille = adr("CRS_OT_COPIE_ADR"), adr("CRS_OT_COPIE_TAILLE")
local copie_prefixe = env("CRS_OT_COPIE_PREFIXE", "copie_")

local f = io.open(sortie, "w")
local image, n, tap = 0, 0, nil
local mem = manager.machine.devices[":maincpu"].spaces["program"]

local function fn(v)
	v = v & 0xFFFFFF
	if v >= A_TEXTE and v < A_TEXTE + 0x3C104 then return v - A_TEXTE end
	return v | 0x1000000      -- hors du code d'origine (talon, RAM)
end

local function releve(valeur)
	local t = {}
	t[#t + 1] = string.format("I %d v=%04x,%04x h=%04x ph=%04x mi=%04x li=%d rg=%d tr=%d", valeur,
		mem:read_u16(A_VAIS), mem:read_u16(A_VAIS + 2), mem:read_u16(A_HASARD) & 0x3ff,
		mem:read_u16(A_PHASE), mem:read_u16(A_MIN), mem:read_u16(A_LIBRES), mem:read_u16(A_RANG), image)
	local p, k = mem:read_u32(A_TETE) & 0xFFFFFF, 0
	while p ~= 0 and k < 400 do
		t[#t + 1] = string.format(" %04x,%04x f=%06x s=%04x c=%04x v=%04x,%04x", mem:read_u16(p), mem:read_u16(p + 2),
			fn(mem:read_u32(p + 0x24)), mem:read_u16(p + 0x16), mem:read_u16(p + 0x22),
			mem:read_u16(p + 0x3c), mem:read_u16(p + 0x3e))
		p = mem:read_u32(p + 0x1e) & 0xFFFFFF
		k = k + 1
	end
	f:write(table.concat(t, "\n"), "\n")
end

CRS_OT_SUB = emu.add_machine_frame_notifier(function()
	image = image + 1
	if image == debut then
		tap = mem:install_write_tap(A_IMAGE & ~1, (A_IMAGE & ~1) + 1, "objets_trace", function(offset, data, mask)
			local v = data & 0xFFFF
			if v == 0 then f:write("RAZ\n"); return end
			releve(v)
			if copies[v] then
				local c = io.open(copie_prefixe .. v .. ".bin", "wb")
				c:write(mem:read_range(copie_adr, copie_adr + copie_taille - 1, 8))
				c:close()
			end
			n = n + 1
			if n >= n_max then f:close(); manager.machine:exit() end
		end)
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