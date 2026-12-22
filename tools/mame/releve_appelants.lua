-- releve_appelants.lua : relève à chaque image les demandes d'affichage du code d'origine sur la ROM Mega Drive
-- compilée avec CRS_RELEVE (crs_talons.s) : pour chaque entrée, l'adresse d'origine de l'appel (retour du jsr).
--   CRS_RA_OBJ, CRS_RA_OBJ_PTR, CRS_RA_SPR, CRS_RA_SPR_PTR, CRS_RA_OBJ_APP, CRS_RA_SPR_APP, CRS_RA_TEXTE : adresses
--   CRS_RA_N : nombre d'images ; CRS_RA_SORTIE : fichier ; CRS_RA_SNAP : images à capturer ("300,900")
--   CRS_RA_JEU = 1 : partie à la manette (menu : MUTEKI ON puis GAME START), tir tenu, bombe toutes les
--   CRS_RA_BOMBE images, va-et-vient horizontal ; CRS_RA_POKE = "adr=val,..." mots écrits à chaque image
local function env(n, d) local v = os.getenv(n); if v == nil or v == "" then return d end; return v end
local A_OBJ, A_OBJP = tonumber(env("CRS_RA_OBJ")), tonumber(env("CRS_RA_OBJ_PTR"))
local A_SPR, A_SPRP = tonumber(env("CRS_RA_SPR")), tonumber(env("CRS_RA_SPR_PTR"))
local A_OAPP, A_SAPP = tonumber(env("CRS_RA_OBJ_APP")), tonumber(env("CRS_RA_SPR_APP"))
local A_TEXTE = tonumber(env("CRS_RA_TEXTE"))
local n_max = tonumber(env("CRS_RA_N", "3000"))
local jeu = env("CRS_RA_JEU", "0") == "1"
local bombe = tonumber(env("CRS_RA_BOMBE", "240"))
local snaps = {}
for n in string.gmatch(env("CRS_RA_SNAP", ""), "%d+") do snaps[tonumber(n)] = true end
local snap_tous = tonumber(env("CRS_RA_SNAPTOUS", "0"))    -- capture toutes les n images
local pokes = {}
for a, v in string.gmatch(env("CRS_RA_POKE", ""), "(%w+)=(%w+)") do pokes[#pokes + 1] = { tonumber(a), tonumber(v) } end
local f = io.open(env("CRS_RA_SORTIE", "appelants.txt"), "w")
local mem = manager.machine.devices[":maincpu"].spaces["program"]
local function app(a)
	if a == nil or a < 0x100000 then return 0 end   -- ROM sans CRS_RELEVE : pas de tableaux d'appelants
	local v = mem:read_u32(a) & 0xFFFFFF
	if v >= A_TEXTE and v < A_TEXTE + 0x3C104 then return v - A_TEXTE end
	return v | 0x1000000
end

-- manette : suite d'appuis (image -> champs)
local pad = manager.machine.ioport.ports[":ctrl1:mdpad:PAD"]
local appuis = {}
local function appui(i, nom) appuis[i] = appuis[i] or {}; table.insert(appuis[i], nom) end
local debut_jeu = 0
local pas0 = nil
if jeu then
	-- écran titre (menu.c) : CONFIGURE ; MUTEKI ON, POWER = CRS_RA_POWER, EFFECTS = CRS_RA_EFFETS ;
	-- retour au titre (Start), START
	-- code de l'écran titre (menu.c) : réglages cachés visibles ; le curseur revient sur START
	local seq = { "P1 Up", "P1 Up", "P1 Down", "P1 Down", "P1 Left", "P1 Right", "P1 Left", "P1 Right",
		"P1 Down", "P1 Down", "P1 A" }
	for _ = 1, 7 do seq[#seq + 1] = "P1 Down" end      -- MUTEKI (après HI-SCORES)
	seq[#seq + 1] = "P1 A"
	-- CRS_RA_STAGE = point de reprise (tour << 4 | stage, ex. 0x17) : CONTINUE au lieu de START ;
	-- CRS_RA_BOSS = 1 : BOSS_ONLY
	local st = tonumber(env("CRS_RA_STAGE", "0"))
	local boss = env("CRS_RA_BOSS", "0") == "1"
	seq[#seq + 1] = "P1 Down"
	for _ = 2, math.max(st & 15, 1) do seq[#seq + 1] = "P1 Right" end
	seq[#seq + 1] = "P1 Down"
	for _ = 1, st >> 4 do seq[#seq + 1] = "P1 Right" end
	for _ = 1, 3 do seq[#seq + 1] = "P1 Down" end
	if boss then seq[#seq + 1] = "P1 A" end
	seq[#seq + 1] = "P1 Down"
	for _ = 1, tonumber(env("CRS_RA_POWER", "4")) do seq[#seq + 1] = "P1 Right" end
	seq[#seq + 1] = "P1 Down"
	for _ = 1, ({ 2, 3, 1, 0 })[tonumber(env("CRS_RA_EFFETS", "2")) + 1] do      -- 0 LIGHT, 1 MIN, 2 FULL, 3 AUTO
	 seq[#seq + 1] = "P1 A" end
	seq[#seq + 1] = "P1 Start"
	seq[#seq + 1] = "P1 Up"
	if st == 0 then seq[#seq + 1] = "P1 Up" end
	seq[#seq + 1] = "P1 A"
	-- CRS_RA_MENU = 1 : seulement CONFIGURE, sans le code (capture du menu par défaut), puis TURRETS changé
	if env("CRS_RA_MENU", "0") == "1" then seq = { "P1 Down", "P1 Down", "P1 A", "P1 Up", "P1 Up", "P1 Right" } end
	for k, nom in ipairs(seq) do appui(200 + 10 * k, nom) end
	debut_jeu = 210 + 10 * #seq
end
local tenus = {}
local image = 0
table_derniere = -1
-- profileur par échantillonnage (crs_echant.s) : CRS_RA_ECH_D = crs_echant_demande, CRS_RA_ECH_I / _T = anneau,
-- CRS_RA_ECH_SORTIE = histogramme « adresse nombre » écrit à la fin
local ECH_D, ECH_I, ECH_T = tonumber(env("CRS_RA_ECH_D", "0")), tonumber(env("CRS_RA_ECH_I", "0")), tonumber(env("CRS_RA_ECH_T", "0"))
local ech_h, ech_der, ech_perdus = {}, 0, 0
-- CRS_RA_COUPLES = 1 : seulement les couples distincts (numéro d'objet ou motif, attributs), écrits à la fin
local couples_seuls = env("CRS_RA_COUPLES", "0") == "1"
local couples = {}
-- CRS_RA_CJ_I / _T : journal des conversions à la volée (crs_spr.c), écrit dans CRS_RA_CJ_SORTIE
local CJ_I, CJ_T = tonumber(env("CRS_RA_CJ_I", "0")), tonumber(env("CRS_RA_CJ_T", "0"))
local cj_h, cj_der = {}, 0
-- CRS_RA_TAP_CLE / _CPT : clé écrite dans crs_spr_cleDe, puis comptée à chaque conversion à la volée (crs_spr_compte[2])
local TAP_CLE, TAP_CPT = tonumber(env("CRS_RA_TAP_CLE", "0")), tonumber(env("CRS_RA_TAP_CPT", "0"))
local derniere_cle, taps = 0, {}
if TAP_CLE ~= 0 then
	taps[1] = mem:install_write_tap(TAP_CLE, TAP_CLE + 511, "cle", function(o, d, m) derniere_cle = d & 0xFFFF end)
	taps[2] = mem:install_write_tap(TAP_CPT + 8, TAP_CPT + 11, "cpt", function(o, d, m) if o == TAP_CPT + 10 or m & 0xFFFF ~= 0 then cj_h[derniere_cle] = (cj_h[derniere_cle] or 0) + 1 end end)
end
CRS_RA_SUB = emu.add_machine_frame_notifier(function()
	image = image + 1
	for _, n in ipairs(tenus) do pad.fields[n]:clear_value() end
	tenus = {}
	local function tiens(n) pad.fields[n]:set_value(1); tenus[#tenus + 1] = n end
	if appuis[image] then for _, n in ipairs(appuis[image]) do tiens(n) end end
	if jeu and image > debut_jeu then
		-- CRS_RA_PAS = 1 : entrées réglées sur les étapes de logique (crs_profil_n) et non sur les images vidéo :
		-- deux ROM de vitesses différentes jouent exactement la même partie (comparaisons A/B)
		local t = image - debut_jeu
		if env("CRS_RA_PAS", "0") == "1" then
			local pn = mem:read_u32(tonumber(env("CRS_RA_PN")))
			if pas0 == nil then pas0 = pn end
			t = pn - pas0
		end
		if (t + debut_jeu) % 4 < 2 then tiens("P1 A") end      -- le jeu tire sur l'appui : on tapote
		if t % bombe == bombe // 2 then tiens("P1 B") end
		if (t // 90) % 2 == 0 then tiens("P1 Left") else tiens("P1 Right") end
		if (t // 40) % 2 == 0 then tiens("P1 Up") else tiens("P1 Down") end
	end
	for _, p in ipairs(pokes) do mem:write_u16(p[1], p[2]) end
	if ECH_D ~= 0 then
		if image == tonumber(env("CRS_RA_ECH_IMG", "2")) then mem:write_u16(ECH_D, 1) end   -- CRS_RA_ECH_IMG : image de départ
		local i = mem:read_u16(ECH_I)
		local n = (i - ech_der) & 0xFFFF
		if n > 256 then ech_perdus = ech_perdus + n - 256; ech_der = (i - 256) & 0xFFFF; n = 256 end
		for k = 0, n - 1 do
			local pc = mem:read_u32(ECH_T + 4 * ((ech_der + k) & 255)) & 0xFFFFFF
			ech_h[pc] = (ech_h[pc] or 0) + 1
		end
		ech_der = i
	end
	if CJ_I ~= 0 then
		local i = mem:read_u16(CJ_I)
		local n = (i - cj_der) & 0xFFFF
		if n > 256 then n = 256 end
		for k = 0, n - 1 do
			local v = mem:read_u16(CJ_T + 2 * ((i - n + k) & 255))
			cj_h[v] = (cj_h[v] or 0) + 1
		end
		cj_der = i
	end
	if snaps[image] or (snap_tous > 0 and image % snap_tous == 0) then manager.machine.video:snapshot() end

	local t = { "I " .. image }
	-- CRS_RA_SONDE = "adr,adr,..." (hexadécimal) : mots longs relevés à chaque image (ligne V)
	if sondes == nil then
		sondes = {}
		for a in string.gmatch(env("CRS_RA_SONDE", ""), "%x+") do sondes[#sondes + 1] = tonumber(a, 16) end
	end
	if #sondes > 0 then
		local v = {}
		for _, a in ipairs(sondes) do v[#v + 1] = string.format("%d", mem:read_i32(a)) end
		t[#t + 1] = "V " .. table.concat(v, " ")
	end
	local function vide(tag, A, AP, AA)
		if not A or A == 0 then return end
		local n = ((mem:read_u32(AP) & 0xFFFFFF) - A) // 8
		for k = 0, n - 1 do
			local a = A + 8 * k
			if tag == "O" then
				if couples_seuls then couples[string.format("O 0 0 0 %d %d", mem:read_u16(a + 4) & 0x1FFF, mem:read_u16(a + 6))] = true
				else t[#t + 1] = string.format("O %06x %d %d %d %d", app(AA + 4 * k), mem:read_i16(a), mem:read_i16(a + 2), mem:read_u16(a + 4), mem:read_u16(a + 6)) end
			else
				if couples_seuls then couples[string.format("S 0 0 0 %d %d", mem:read_u16(a + 4), mem:read_u16(a + 6))] = true
				else t[#t + 1] = string.format("S %06x %d %d %d %d", app(AA + 4 * k), mem:read_u16(a), mem:read_u16(a + 2), mem:read_u16(a + 4), mem:read_u16(a + 6)) end
			end
		end
	end
	vide("O", A_OBJ, A_OBJP, A_OAPP)
	vide("S", A_SPR, A_SPRP, A_SAPP)
	-- effets (tampons affichés en dernier)
	vide("O", tonumber(env("CRS_RA_OBJE", "0")), tonumber(env("CRS_RA_OBJE_PTR", "0")), tonumber(env("CRS_RA_OBJE_APP", "0")))
	vide("S", tonumber(env("CRS_RA_SPRE", "0")), tonumber(env("CRS_RA_SPRE_PTR", "0")), tonumber(env("CRS_RA_SPRE_APP", "0")))
	-- tirs du vaisseau (groupe à part)
	vide("S", tonumber(env("CRS_RA_SPRT", "0")), tonumber(env("CRS_RA_SPRT_PTR", "0")), tonumber(env("CRS_RA_SPRT_APP", "0")))
	-- table des sprites Mega Drive (copie en RAM, vdpSpriteCache) : sprites, maximum par ligne, lignes saturées
	local A_SAT = tonumber(env("CRS_RA_SAT", "0"))
	if A_SAT ~= 0 then
		local nb, px = {}, {}
		local k, total = 0, 0
		repeat
			local a = A_SAT + 8 * k
			local y, sl, x = mem:read_u16(a) & 0x3FF, mem:read_u16(a + 2), mem:read_u16(a + 6) & 0x1FF
			local w, h = ((sl >> 10) & 3) + 1, ((sl >> 8) & 3) + 1
			total = total + 1
			for l = y - 128, y - 128 + 8 * h - 1 do
				if l >= 0 and l < 224 then nb[l] = (nb[l] or 0) + 1; px[l] = (px[l] or 0) + 8 * w end
			end
			k = sl & 0x7F
		until k == 0 or total >= 80
		if env("CRS_RA_SATDUMP", "0") == "1" then
			-- table complète seulement : au repos, crs_spr_image (augmenté au début de l'affichage) = crs_profil_n
			-- (augmenté à la fin de la boucle) ; numérotée par la boucle, une seule fois
			local A_IMG, A_PN = tonumber(env("CRS_RA_IMG")), tonumber(env("CRS_RA_PN"))
			local nb = mem:read_u32(A_PN)
			local A_PRET = tonumber(env("CRS_RA_PRET", "0"))
			local fini = (A_PRET ~= nil and A_PRET ~= 0) and (mem:read_u16(A_PRET) == mem:read_u16(A_IMG)) or ((mem:read_u16(A_IMG) - nb) & 0xFFFF == 0)
			if fini and nb ~= table_derniere then
				table_derniere = nb
				local e = {}
				for j = 0, total - 1 do
					local a = A_SAT + 8 * j
					e[#e + 1] = string.format("%04x%04x%04x%04x", mem:read_u16(a), mem:read_u16(a + 2), mem:read_u16(a + 4), mem:read_u16(a + 6))
				end
				t[#t + 1] = "T " .. nb .. " " .. table.concat(e, " ")
			end
		end
		local mn, mp, l20, l320 = 0, 0, 0, 0
		for l = 0, 223 do
			local n, p = nb[l] or 0, px[l] or 0
			if n > mn then mn = n end
			if p > mp then mp = p end
			if n > 20 then l20 = l20 + 1 end
			if p > 320 then l320 = l320 + 1 end
		end
		t[#t + 1] = string.format("L %d %d %d %d %d", total, mn, l20, mp, l320)
		local A_SAT2 = tonumber(env("CRS_RA_SATURE", "0"))
		if A_SAT2 ~= 0 then
			local A_CPT = tonumber(env("CRS_RA_CPT", "0"))
			-- vaisseau / sprites du jeu, tirs du vaisseau, effets, objets composés du jeu (crs_spr.c)
			t[#t + 1] = string.format("C %d %d %d %d", mem:read_u32(A_SAT2), mem:read_u32(A_SAT2 + 4), mem:read_u32(A_SAT2 + 8), mem:read_u32(A_SAT2 + 12))
			if A_CPT ~= 0 then t[#t + 1] = string.format("K %d %d %d %d %d", mem:read_u32(A_CPT), mem:read_u32(A_CPT + 4), mem:read_u32(A_CPT + 8), mem:read_u32(A_CPT + 12), mem:read_u32(A_CPT + 16)) end
		end
	end
	if not couples_seuls then f:write(table.concat(t, "\n"), "\n") end
	if image >= n_max then
		if couples_seuls then for k in pairs(couples) do f:write(k, "\n") end end
		if CJ_I ~= 0 or TAP_CLE ~= 0 then
			local g = io.open(env("CRS_RA_CJ_SORTIE", "conv.txt"), "w")
			for v, c in pairs(cj_h) do g:write(string.format("%d %d %d\n", v & 0x7FF, v >> 11, c)) end
			g:close()
		end
		f:close()
		if ECH_D ~= 0 then
			local g = io.open(env("CRS_RA_ECH_SORTIE", "echant.txt"), "w")
			g:write(string.format("# perdus %d\n", ech_perdus))
			for pc, c in pairs(ech_h) do g:write(string.format("%06x %d\n", pc, c)) end
			g:close()
		end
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