-- trace_cpu.lua : trace des instructions du 68000 pendant quelques images de jeu (pilote x68000).
-- Lancement : mame x68000 -flop1 CH68_110.xdf -debug -debugger none -autoboot_script trace_cpu.lua ...
-- Variables d'environnement :
--   CRS_CPU_DIR    dossier de sortie
--   CRS_CPU_FRAME  image MAME de début (défaut 7600, en pleine démo du niveau 1)
--   CRS_CPU_COUNT  nombre d'images tracées (défaut 2)
-- Sorties : ram.bin (12 Mo de RAM au début, pour retrouver l'adresse de chargement de SZ2.X),
--           cpu.log (une ligne par instruction exécutée), images.txt (image -> compteur ordinal au début)
local dir = os.getenv("CRS_CPU_DIR") or "."
local start = tonumber(os.getenv("CRS_CPU_FRAME") or "7600")
local count = tonumber(os.getenv("CRS_CPU_COUNT") or "2")
local frame = 0
local marks

local function on_frame()
	frame = frame + 1
	local m = manager.machine
	local cpu = m.devices[":maincpu"]
	if frame == start then
		local mem = cpu.spaces["program"]
		local f = io.open(dir .. "/ram.bin", "wb")
		local chunk = {}
		for a = 0, 0xBFFFFF, 2 do
			local w = mem:read_u16(a)
			chunk[#chunk + 1] = string.char(w >> 8, w & 0xFF)
			if #chunk == 4096 then f:write(table.concat(chunk)); chunk = {} end
		end
		f:write(table.concat(chunk)); f:close()
		marks = io.open(dir .. "/images.txt", "w")
		m.debugger:command("trace " .. dir .. "/cpu.log,maincpu,noloop")
		print("[trace_cpu] trace démarrée à l'image " .. frame)
	end
	if marks and frame >= start and frame <= start + count then
		marks:write(string.format("%d\t%06x\n", frame, cpu.state["PC"].value))
	end
	if frame == start + count then
		m.debugger:command("trace off,maincpu")
		marks:close(); marks = nil
		print("[trace_cpu] trace arrêtée")
		m:exit()
	end
end

CRS_CPU_SUB = emu.add_machine_frame_notifier(on_frame)
