-- Nobody does anything for ten minutes, and no species stays gone for longer than a minute
start()
local away, longest = { Plant_ = 0, Herbivore = 0, Predator = 0 }, { Plant_ = 0, Herbivore = 0, Predator = 0 }
for _ = 1, 60 do
	beat(10, 0.5)
	for name in away do
		local there = false
		for _, object in workspace.EcosystemNPCs:GetChildren() do
			if string.find(object.Name, name, 1, true) then there = true break end
		end
		away[name] = if there then 0 else away[name] + 10
		longest[name] = math.max(longest[name], away[name])
	end
end
for name, seconds in longest do check(seconds <= 60, name .. " was away for " .. seconds .. " seconds at most") end
