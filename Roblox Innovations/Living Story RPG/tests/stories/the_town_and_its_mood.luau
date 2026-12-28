-- The town looks, sounds and stands different in every mood, and stays walkable
start()
local Config = config()
local town = workspace.LivingStoryTown
local function person(trait)
	return { personality = { [trait] = 5 }, memories = {}, visitedNPCs = {}, choiceCount = 1, name = "Ann" }
end
local function look()
	local parts, folder = {}, town:FindFirstChild("MoodLook")
	if folder then for _, part in folder:GetChildren() do parts[part.Name] = (parts[part.Name] or 0) + 1 end end
	return parts
end
local function place(id)
	local p = town.NPCs[id].Torso.Position
	return math.floor(p.X + 0.5) .. "," .. math.floor(p.Z + 0.5)
end
-- Does this part stand in the way of somebody at x, z?
local function blocks(part, x, z, room)
	local at, size = part._own.Position, part._own.Size
	return part._own.CanCollide == true and at and size and size.Y > 1.5 and at.Y - size.Y / 2 < 4
		and math.abs(x - at.X) < size.X / 2 + room and math.abs(z - at.Z) < size.Z / 2 + room
end

local home = place("merchant")
for id, mood in Config.WorldMoods do
	store["player_" .. id] = person(mood.dominantTrait)
	local player = join(id, "P" .. id) body(player) run(8)
	check(next(look()) ~= nil and town:FindFirstChild("OldMoodLook") == nil, mood.name .. " changes the town")
	if mood.name == "Tense" then
		for _, x in { -18.5, 18.5 } do
			local free = true
			for z = -100, 0 do
				for _, part in town:GetDescendants() do if blocks(part, x, z, 1) then free = false end end
			end
			check(free, "a way through the walls at x = " .. x)
		end
	end
	for _, npc in Config.NPCs do
		local at = town.NPCs[npc.id].Torso.Position
		for _, part in town.MoodLook:GetChildren() do
			check(not blocks(part, at.X, at.Z, 0.6), mood.name .. ": " .. npc.id .. " doesn't stand in the " .. part.Name)
		end
		for _, building in Config.Buildings do
			local inside = building.size.Y > 2 and math.abs(building.center.X - at.X) < building.size.X / 2
				and math.abs(building.center.Z - at.Z) < building.size.Z / 2
			check(not inside, mood.name .. ": " .. npc.id .. " isn't inside " .. building.name)
		end
	end
	local before = tweens run(65)
	check(tweens - before < 10, "it isn't built again while the mood stays")
	leave(player) run(1)
end
join(9, "New") run(8)
check(next(look()) == nil and place("merchant") == home, "back to normal, and the merchant is home")

local played = {}
methods.Play = function(sound) if string.find(sound.Name, "Note") then table.insert(played, sound.PlaybackSpeed) end end
methods.Stop = function() end
math.randomseed(1)
body(online[9])
client(online[9]) run(20)
local calm = #played
check(calm > 10, "music: " .. calm .. " notes in 20 seconds")
remote("WorldStateEvent").OnClientEvent:Fire("Tense", "") run(20)
check(#played - calm > calm, "a tense town plays faster: " .. #played - calm .. " notes")
for _, speed in played do if speed < 0.2 or speed > 2 then check(false, "a note at speed " .. speed) end end
check(#warnings == 0, "no warnings")
