-- crs_trace.lua : espion pour Cho Ren Sha 68k sous MAME (pilote x68000)
--
-- Lancement (depuis le dossier de MAME) :
--   mame x68000 -flop1 <chemin>\CH68_110.xdf -autoboot_script <chemin>\crs_trace.lua
-- Variable d'environnement facultative CRS_TRACE_DIR = dossier de sortie (défaut : dossier courant).
--
-- Ce que le script enregistre (fichiers TSV, tabulations) :
--   crs_spr.tsv  : pour chaque minute de jeu, quel motif 16x16 (identifié par son CONTENU, 128 octets en hexa)
--                  a été affiché avec quelle palette (1..15), quels miroirs, combien de fois.
--                  XSP déplace les motifs dans la PCG RAM et réécrit la table des sprites plusieurs
--                  fois par image : on intercepte donc toutes les écritures, pas un instantané.
--   crs_pal.tsv  : copie des palettes à chaque changement : 512 couleurs = graphique (décor, 0xE82000)
--                  puis texte/sprites (0xE82200). Le décor du jeu est dessiné dans le plan graphique.
--   crs_regs.tsv : registres de priorité/affichage (vidéo R2/R3, contrôle BG) à chaque changement.
--   crs_order.tsv: une fois par seconde, la table des 128 sprites telle qu'elle est en fin d'image
--                  (n° de sprite, x, y, attribut, priorité) pour étudier l'ordre d'affichage.

local OUT = os.getenv("CRS_TRACE_DIR") or "."
local FRAMES_PER_BUCKET = 3600   -- 1 minute à 60 i/s

local SPR_BASE, SPR_END = 0xEB0000, 0xEB03FF   -- 128 sprites x 8 octets : x, y, attribut, priorité
local BGREG_BASE, BGREG_END = 0xEB0800, 0xEB0811
local PCG_BASE, PCG_END = 0xEB8000, 0xEBFFFF   -- 256 motifs 16x16 x 128 octets
-- palette graphique (décor, 0xE82000, 256 couleurs) + palette texte/sprites (0xE82200, 256 couleurs)
local PAL_BASE, PAL_END = 0xE82000, 0xE823FF
local VC_R2, VC_R3 = 0xE82500, 0xE82600

local cpu, mem
local installed = false
CRS_TRACE_TAPS = {}             -- global : les interceptions doivent rester référencées
local taps = CRS_TRACE_TAPS
local frame = 0

local pcg = {}          -- copie de la PCG RAM, mots de 16 bits, index 0..16383
local pcg_ver = {}      -- version de chaque motif (0..255), incrémentée à chaque écriture
local key_cache = {}    -- motif -> {ver, clé hexa}
local spr = {}          -- copie de la table des sprites, mots, index 0..511
local counts = {}       -- clé "hexa|palette|miroirs" -> nombre
local pal_dirty, regs_dirty = true, true

local f_spr, f_pal, f_regs, f_order

local function open_out(name, header)
	local f = assert(io.open(OUT .. "/" .. name, "w"))
	f:write(header, "\n")
	return f
end

local function merge(old, data, mask)
	return (old & ~mask & 0xFFFF) | (data & mask)
end

local function pattern_key(n)
	local c = key_cache[n]
	local v = pcg_ver[n] or 0
	if c and c[1] == v then return c[2] end
	local parts = {}
	local base = n * 64
	local nonzero = false
	for i = 0, 63 do
		local w = pcg[base + i] or 0
		if w ~= 0 then nonzero = true end
		parts[#parts + 1] = string.format("%04x", w)
	end
	local k = nonzero and table.concat(parts) or false
	key_cache[n] = { v, k }
	return k
end

-- Un sprite est compté quand son mot d'attribut est écrit (XSP écrit x, y, attribut, priorité).
local function on_sprite_attr(index, attr)
	local pt = attr & 0xFF
	local color = (attr >> 8) & 0x0F
	local flips = (attr >> 14) & 3
	local k = pattern_key(pt)
	if not k then return end
	local ck = k .. "\t" .. color .. "\t" .. flips
	counts[ck] = (counts[ck] or 0) + 1
end

local function flush_counts(bucket)
	for ck, n in pairs(counts) do
		f_spr:write(bucket, "\t", ck, "\t", n, "\n")
	end
	f_spr:flush()
	counts = {}
end

local function dump_palette()
	local parts = {}
	for a = PAL_BASE, PAL_END, 2 do
		parts[#parts + 1] = string.format("%04x", mem:read_u16(a))
	end
	f_pal:write(frame, "\t", table.concat(parts), "\n")
	f_pal:flush()
end

local last_regs = ""
local function dump_regs()
	local vals = {
		string.format("%04x", mem:read_u16(VC_R2)),
		string.format("%04x", mem:read_u16(VC_R3)),
	}
	for a = BGREG_BASE, BGREG_END, 2 do
		vals[#vals + 1] = string.format("%04x", mem:read_u16(a))
	end
	local s = table.concat(vals, "\t")
	if s ~= last_regs then
		f_regs:write(frame, "\t", s, "\n")
		f_regs:flush()
		last_regs = s
	end
end

local function dump_order()
	for i = 0, 127 do
		local b = i * 4
		local prw = (spr[b + 3] or 0) & 3
		if prw ~= 0 then
			f_order:write(frame, "\t", i, "\t", (spr[b] or 0) & 0x3FF, "\t", (spr[b + 1] or 0) & 0x3FF,
				"\t", string.format("%04x", spr[b + 2] or 0), "\t", prw, "\n")
		end
	end
	f_order:flush()
end

local function install()
	if installed then return end
	cpu = manager.machine.devices[":maincpu"]
	mem = cpu.spaces["program"]

	f_spr = open_out("crs_spr.tsv", "minute\tmotif_hex\tpalette\tmiroirs\tnombre")
	f_pal = open_out("crs_pal.tsv", "image\tpalettes_E82000_E823FF_hex")
	f_regs = open_out("crs_regs.tsv", "image\tR2_E82500\tR3_E82600\tBG_EB0800..EB0810")
	f_order = open_out("crs_order.tsv", "image\tsprite\tx\ty\tattribut\tpriorite")

	-- état initial
	for i = 0, 16383 do pcg[i] = mem:read_u16(PCG_BASE + i * 2) end
	for i = 0, 511 do spr[i] = mem:read_u16(SPR_BASE + i * 2) end

	taps[#taps + 1] = mem:install_write_tap(PCG_BASE, PCG_END, "crs_pcg", function(offset, data, mask)
		local i = (offset - PCG_BASE) >> 1
		pcg[i] = merge(pcg[i] or 0, data, mask)
		local n = i >> 6
		pcg_ver[n] = (pcg_ver[n] or 0) + 1
	end)

	taps[#taps + 1] = mem:install_write_tap(SPR_BASE, SPR_END, "crs_spr", function(offset, data, mask)
		local i = (offset - SPR_BASE) >> 1
		spr[i] = merge(spr[i] or 0, data, mask)
		if (i & 3) == 2 then on_sprite_attr(i >> 2, spr[i]) end
	end)

	taps[#taps + 1] = mem:install_write_tap(PAL_BASE, PAL_END, "crs_pal", function()
		pal_dirty = true
	end)

	taps[#taps + 1] = mem:install_write_tap(BGREG_BASE, BGREG_END, "crs_bgreg", function()
		regs_dirty = true
	end)
	taps[#taps + 1] = mem:install_write_tap(VC_R2, VC_R3 + 1, "crs_vc", function()
		regs_dirty = true
	end)

	installed = true
	print("[crs_trace] espion installé, sortie dans " .. OUT)
end

-- MAME retire les interceptions quand le pilote remanie la carte mémoire (démarrage de l'IPL,
-- réinitialisation) : on attend la fin du démarrage pour les poser, et on les repose à chaque reset.
local BOOT_DELAY = 600   -- images (10 s) avant installation
local boot_frames = 0

local function on_reset()
	if installed then
		for _, t in ipairs(taps) do t:reinstall() end
		print("[crs_trace] réinitialisation : interceptions reposées")
	end
end

local function on_frame()
	if not installed then
		boot_frames = boot_frames + 1
		if boot_frames >= BOOT_DELAY then install() end
		return
	end
	frame = frame + 1
	if pal_dirty then dump_palette(); pal_dirty = false end
	if regs_dirty then dump_regs(); regs_dirty = false end
	if frame % 60 == 0 then dump_order() end
	if frame % FRAMES_PER_BUCKET == 0 then flush_counts(frame // FRAMES_PER_BUCKET - 1) end
end

local function on_stop()
	if not installed then return end
	flush_counts(frame // FRAMES_PER_BUCKET)
	for _, f in ipairs({ f_spr, f_pal, f_regs, f_order }) do f:close() end
	for _, t in ipairs(taps) do t:remove() end
	taps = {}
	print("[crs_trace] terminé : " .. frame .. " images enregistrées")
end

-- Abonnements gardés dans une variable GLOBALE : sinon le ramasse-miettes Lua les libère
-- et MAME cesse d'appeler les fonctions.
CRS_TRACE_SUBS = {
	emu.add_machine_reset_notifier(on_reset),
	emu.add_machine_frame_notifier(on_frame),
	emu.add_machine_stop_notifier(on_stop),
}
