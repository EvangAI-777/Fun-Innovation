-- Falling brings you back to the start, or to your last checkpoint, and the platforms keep flowing
math.randomseed(1)
start()
local Config = config()
local ann = join(1, "Ann")
local root = body(ann).HumanoidRootPart
local function fall()
	root.Position = Vector3.new(0, Config.FallThreshold - 5, 0) beat(0.1)
	return root.Position
end
check(fall() == Config.SpawnPosition, "somebody without a checkpoint starts over")

local goals = {}
for _, object in workspace:GetDescendants() do
	local index = object:FindFirstChild("CheckpointIndex")
	if index then goals[index.Value] = object end
end
check(#goals == Config.CheckpointCount, "there are " .. #goals .. " checkpoints")
for i, goal in goals do check(goal.Position.Y > Config.FallThreshold, "checkpoint " .. i .. " isn't in the abyss") end

goals[3].Touched:Fire(root) run(0)
check(last("CheckpointReached", ann)[3] == 3, "touching one counts")
goals[2].Touched:Fire(root)
check((fall() - goals[3].Position).Magnitude < 6, "after a fall you stand on the furthest one")
root = body(ann).HumanoidRootPart run(1)
check((root.Position - goals[3].Position).Magnitude < 6, "after a reset too")

local at, still = {}, {}
for _, object in workspace:GetDescendants() do
	if object:FindFirstChild("FlowParticles") then at[object] = object.Position end
end
for i, goal in goals do still[i] = goal.Position end
beat(60)
local moved, all, lost = 0, 0, 0
for object, before in at do
	all += 1
	local now = object.Position
	if (now - before).Magnitude > 1 then moved += 1 end
	if math.max(math.abs(now.X), math.abs(now.Z)) > Config.WorldSize / 2 + 5 or now.Y < -25 or now.Y > 85 then lost += 1 end
end
check(all > 20 and moved > all / 2, moved .. " of " .. all .. " platforms moved in a minute")
check(lost == 0, "none of them left the world")
for i, goal in goals do check(goal.Position == still[i], "checkpoint " .. i .. " stands still") end
