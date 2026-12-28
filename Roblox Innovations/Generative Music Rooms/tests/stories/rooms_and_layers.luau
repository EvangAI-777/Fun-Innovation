-- What people do in a room changes its music, and every room sounds like its own shape
start()
local Config = config()
local ann, bob = join(1, "Ann"), join(2, "Bob")
local rooms = {}
for _, folder in workspace.MusicWorld:GetChildren() do
	local index = folder:FindFirstChild("RoomIndex")
	if index then rooms[index.Value] = folder:FindFirstChild("RoomCenter").Value end
end
check(#rooms == #Config.Rooms, "all " .. #rooms .. " rooms are built")
local walker, friend = body(ann).HumanoidRootPart, body(bob).HumanoidRootPart
friend.Position = Vector3.new(0, 5000, 0)
for i, center in rooms do
	walker.Position = center + Vector3.new(0, 3, 0) beat(3)
	local state = last("MusicStateEvent", ann)[4][i]
	check(state.pc == 1, Config.Rooms[i].name .. " notices who walks in")
	check(last("MusicBeatEvent", ann)[6] == i, "and plays its own beat for them")
	for layer, people in Config.Rooms[i].music.layerThresholds do
		if people <= 1 then check(state.layers[layer] == true, layer .. " plays for one") end
	end
end
leave(ann) beat(3)
check(last("MusicStateEvent", bob)[4][#rooms].pc == 0, "an empty room is empty")

local echo = {}
for _, room in Config.Rooms do
	local a = Config.acoustics(room)
	check(a.decay > 0 and a.diffusion >= 0 and a.diffusion <= 1, room.name .. " has an echo Roblox accepts")
	echo[string.format("%.2f %.2f %.2f %.2f", a.decay, a.diffusion, a.chorusDepth, a.chorusRate)] = true
end
local different = 0
for _ in echo do different += 1 end
check(different == #Config.Rooms, "no two rooms sound the same")
