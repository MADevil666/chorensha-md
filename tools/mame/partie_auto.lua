-- partie_auto.lua : lance une vraie partie de Cho Ren Sha 68k sans intervention, vaisseau invincible.
--   - appuie sur le bouton A de la manette 1 pendant l'écran titre (choix START) ;
--   - force à chaque image la variable MUTEKI du menu caché (cfg_muteki = D_04a104) ;
--   - charge en plus le script de relevé indiqué par CRS_RELEVE (ex. suivi_moteur_decor.lua).
-- Variables : CRS_APPUIS (images où appuyer, défaut "3000,3200,3400,3600"), CRS_SNAP_PAS (capture
-- toutes les N images, 0 = aucune), CRS_BASE (adresse de chargement, défaut $065AE0).
local base = tonumber(os.getenv("CRS_BASE") or "0x65AE0")
local appuis = {}
for n in string.gmatch(os.getenv("CRS_APPUIS") or "3000,3200,3400,3600", "%d+") do appuis[tonumber(n)] = true end
local snap_pas = tonumber(os.getenv("CRS_SNAP_PAS") or "0")
local tir_depuis = tonumber(os.getenv("CRS_TIR_DEPUIS") or "0")
local releve = os.getenv("CRS_RELEVE")
if releve and releve ~= "" then dofile(releve) end

local frame = 0
local bouton
CRS_AUTO_SUB = emu.add_machine_frame_notifier(function()
	frame = frame + 1
	if not bouton then
		bouton = manager.machine.ioport.ports[":joy1:townspad:PAD"].fields["P1 A"]
	end
	if appuis[frame] then bouton:set_value(1) end
	if appuis[frame - 8] then bouton:clear_value() end
	-- CRS_TIR_DEPUIS : à partir de cette image, le bouton A (tir) reste enfoncé
	if tir_depuis > 0 and frame >= tir_depuis then bouton:set_value(1) end
	if frame > 600 then
		manager.machine.devices[":maincpu"].spaces["program"]:write_u16(base + 0x4a104, 1)
	end
	if snap_pas > 0 and frame % snap_pas == 0 then manager.machine.video:snapshot() end
end)
