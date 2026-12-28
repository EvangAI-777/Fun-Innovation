-- Being a plant: light, growing, seeds, being eaten and coming back
math.randomseed(4)
start()
local function count(name)
	local n = 0
	for _, object in workspace.EcosystemNPCs:GetChildren() do if string.find(object.Name, name, 1, true) then n += 1 end end
	return n
end
local function stats(player)
	local m = last("PlayerStats", player)
	return { energy = m[3], alive = m[6], light = m[7], height = m[8] }
end
local v = Vector3.new
local ann = join(1, "Ann") body(ann) run(1)
send(ann, "ChooseSpecies", "plant") beat(1)
local root, person = ann.Character.HumanoidRootPart, ann.Character.Humanoid
check(stats(ann).height == 1 and stats(ann).light > 0 and count("PlayerPlant") == 1, "a plant stands there, in the light")
check(root.Anchored and person.WalkSpeed == 0 and ann.Character.Head.Transparency == 1, "it can't walk, and nobody sees a person")
local before = stats(ann).energy beat(10)
check(stats(ann).energy > before, "light feeds it")
local eyes = root.Position.Y beat(20)
send(ann, "EatAction") beat(0.2)
check(stats(ann).height == 2 and root.Position.Y > eyes, "it grows, and sees further") beat(15)
local plants = count("Plant_")
send(ann, "ReproduceAction")
check(count("Plant_") == plants + 2, "it spreads two seeds")
send(ann, "SprintState", true)
check(person.WalkSpeed == 0, "it can't sprint away")

local Manager = module()
check(Manager.lightAt(v(0, 3, 0), 1, 1, { { position = v(2, 3, 0), height = 3 } }) < 0.7, "a taller neighbor takes light")
check(Manager.lightAt(v(0, 3, 0), 3, 1, { { position = v(2, 3, 0), height = 1 } }) == 1, "a smaller one doesn't")
check(Manager.lightAt(v(0, 3, 0), 1, 1, { { position = v(40, 3, 0), height = 6 } }) == 1, "and one far away doesn't")

local bo = join(2, "Bo") body(bo) run(1)
send(bo, "ChooseSpecies", "herbivore") beat(0.2)
local function bite()
	bo.Character.HumanoidRootPart.Position = v(root.Position.X, 3, root.Position.Z)
	send(bo, "EatAction")
end
local bitten = false
for _ = 1, 200 do
	bite()
	for _, letter in mail do if letter[2] == ann and letter[3] == "Bo bit you!" then bitten = true end end
	if bitten then break end
	beat(0.1)
end
check(bitten, "a herbivore player can bite it")
for _ = 1, 900 do
	if not stats(ann).alive then break end
	bite()
	send(ann, "EatAction") beat(0.5)
end
check(not stats(ann).alive and told("Ann (plant) got eaten!") and count("PlayerPlant") == 0, "eaten: it's gone")
send(bo, "ChooseSpecies", "predator") beat(6)
check(stats(ann).alive and count("PlayerPlant") == 1, "and back again")

local cy = join(3, "Cy") body(cy) run(1)
-- Far away from the wild predators: whoever one of them just bit gets a rest, and then Bo can't catch them
bo.Character.HumanoidRootPart.Position = v(900, 3, 900)
cy.Character.HumanoidRootPart.Position = v(901, 3, 900)
send(cy, "ChooseSpecies", "herbivore") beat(0.2)
local energy = stats(cy).energy
send(bo, "EatAction") beat(0.1)
check(stats(cy).energy < energy - 30 and told("Bo caught Cy!"), "a predator player catches a herbivore player")

send(ann, "ChooseSpecies", "herbivore") beat(0.2)
check(count("PlayerPlant") == 0 and not root.Anchored and ann.Character.Head.Transparency == 0, "a plant that becomes an animal is a person again")
send(ann, "ChooseSpecies", "plant")
leave(ann) beat(8)
check(count("PlayerPlant") == 0, "whoever leaves takes the plant along")
local di = join(4, "Di")
send(di, "ChooseSpecies", "dragon")
send(di, "ChooseSpecies", 7)
send(di, "EatAction") beat(1)
