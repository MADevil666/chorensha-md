-- capture_md.lua : prend des captures d'écran aux images listées dans CRS_SNAP_IMAGES puis quitte.
local snaps, last = {}, 0
for n in string.gmatch(os.getenv("CRS_SNAP_IMAGES") or "", "%d+") do
	n = tonumber(n); snaps[n] = true; if n > last then last = n end
end
local image = 0
CRS_CAPTURE_MD = emu.add_machine_frame_notifier(function()
	image = image + 1
	if snaps[image] then manager.machine.video:snapshot() end
	if image >= last then manager.machine:exit() end
end)
