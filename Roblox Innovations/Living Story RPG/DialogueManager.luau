--[[
	DialogueManager.luau
	ModuleScript → ServerStorage

	Builds the town geometry (buildings, landmarks, ground) and NPC
	models.  Provides dialogue tree traversal with personality-aware
	template injection.  Also handles world mood application: lighting,
	fog and sky colour, what stands in the town, and where people are.
]]

local DialogueManager = {}

local StoryConfig = require(game:GetService("ReplicatedStorage"):WaitForChild("StoryConfig"))

------------------------------------------------------------------------
-- Town geometry builder
------------------------------------------------------------------------

-- Build a simple rectangular structure
local function buildBox(parent, center, size, color, material, name)
	local part = Instance.new("Part")
	part.Anchored = true
	part.CanCollide = true
	part.Size = size
	part.Position = center + Vector3.new(0, size.Y / 2, 0)
	part.Material = material
	part.Color = color
	part.TopSurface = Enum.SurfaceType.Smooth
	part.BottomSurface = Enum.SurfaceType.Smooth
	part.Name = name or "Structure"
	part.Parent = parent
	return part
end

-- Build a roof (slightly larger than the building, angled)
local function buildRoof(parent, center, size, color)
	local roof = Instance.new("Part")
	roof.Anchored = true
	roof.CanCollide = true
	roof.Size = Vector3.new(size.X + 2, 1.5, size.Z + 2)
	roof.Position = center + Vector3.new(0, size.Y + 0.75, 0)
	roof.Material = Enum.Material.WoodPlanks
	roof.Color = Color3.fromRGB(
		math.min(255, color.R * 255 * 0.7),
		math.min(255, color.G * 255 * 0.7),
		math.min(255, color.B * 255 * 0.7)
	)
	roof.TopSurface = Enum.SurfaceType.Smooth
	roof.BottomSurface = Enum.SurfaceType.Smooth
	roof.Name = "Roof"
	roof.Parent = parent
	return roof
end

-- Build the ground plane
local function buildGround(parent)
	local ground = Instance.new("Part")
	ground.Anchored = true
	ground.CanCollide = true
	ground.Size = Vector3.new(300, 1, 300)
	ground.Position = Vector3.new(0, -0.5, 0)
	ground.Material = Enum.Material.Grass
	ground.Color = Color3.fromRGB(80, 110, 70)
	ground.TopSurface = Enum.SurfaceType.Smooth
	ground.BottomSurface = Enum.SurfaceType.Smooth
	ground.Name = "Ground"
	ground.Parent = parent

	-- Stone path from gate to tower (center strip)
	local path = Instance.new("Part")
	path.Anchored = true
	path.CanCollide = true
	path.Size = Vector3.new(8, 0.15, 180)
	path.Position = Vector3.new(0, 0.075, -5)
	path.Material = Enum.Material.Slate
	path.Color = Color3.fromRGB(130, 125, 115)
	path.TopSurface = Enum.SurfaceType.Smooth
	path.BottomSurface = Enum.SurfaceType.Smooth
	path.Name = "MainPath"
	path.Parent = parent

	-- Cross path (east-west)
	local crossPath = Instance.new("Part")
	crossPath.Anchored = true
	crossPath.CanCollide = true
	crossPath.Size = Vector3.new(120, 0.15, 6)
	crossPath.Position = Vector3.new(0, 0.075, 0)
	crossPath.Material = Enum.Material.Slate
	crossPath.Color = Color3.fromRGB(130, 125, 115)
	crossPath.TopSurface = Enum.SurfaceType.Smooth
	crossPath.BottomSurface = Enum.SurfaceType.Smooth
	crossPath.Name = "CrossPath"
	crossPath.Parent = parent

	return ground
end

-- Build a fountain in the town square
local function buildFountain(parent)
	local base = Instance.new("Part")
	base.Anchored = true
	base.CanCollide = true
	base.Shape = Enum.PartType.Cylinder
	base.Size = Vector3.new(2, 10, 10)  -- height, diameter, diameter
	base.CFrame = CFrame.new(0, 1, 0) * CFrame.Angles(0, 0, math.rad(90))
	base.Material = Enum.Material.Marble
	base.Color = Color3.fromRGB(180, 175, 170)
	base.Name = "FountainBase"
	base.Parent = parent

	local pillar = Instance.new("Part")
	pillar.Anchored = true
	pillar.CanCollide = true
	pillar.Shape = Enum.PartType.Cylinder
	pillar.Size = Vector3.new(5, 2, 2)
	pillar.CFrame = CFrame.new(0, 3.5, 0) * CFrame.Angles(0, 0, math.rad(90))
	pillar.Material = Enum.Material.Marble
	pillar.Color = Color3.fromRGB(190, 185, 180)
	pillar.Name = "FountainPillar"
	pillar.Parent = parent

	-- Water particles
	local emitter = Instance.new("ParticleEmitter")
	emitter.Rate = 15
	emitter.Lifetime = NumberRange.new(1, 2.5)
	emitter.Speed = NumberRange.new(2, 5)
	emitter.SpreadAngle = Vector2.new(30, 30)
	emitter.Color = ColorSequence.new(Color3.fromRGB(150, 180, 220))
	emitter.Size = NumberSequence.new({
		NumberSequenceKeypoint.new(0, 0.2),
		NumberSequenceKeypoint.new(0.5, 0.4),
		NumberSequenceKeypoint.new(1, 0),
	})
	emitter.Transparency = NumberSequence.new({
		NumberSequenceKeypoint.new(0, 0.3),
		NumberSequenceKeypoint.new(1, 0.8),
	})
	emitter.LightEmission = 0.3
	emitter.Parent = pillar

	-- Town name sign on the fountain
	local sign = Instance.new("Part")
	sign.Anchored = true
	sign.CanCollide = false
	sign.Transparency = 1
	sign.Size = Vector3.new(8, 2, 0.2)
	sign.Position = Vector3.new(0, 7, 0)
	sign.Name = "TownSign"

	local gui = Instance.new("SurfaceGui")
	gui.Face = Enum.NormalId.Front
	gui.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
	gui.PixelsPerStud = 25
	gui.Parent = sign

	local label = Instance.new("TextLabel")
	label.Size = UDim2.new(1, 0, 1, 0)
	label.BackgroundTransparency = 1
	label.Text = "LIVING STORY"
	label.Font = Enum.Font.BuilderSansBold
	label.TextColor3 = Color3.fromRGB(200, 195, 185)
	label.TextScaled = true
	label.Parent = gui

	-- Second face
	local gui2 = gui:Clone()
	gui2.Face = Enum.NormalId.Back
	gui2.Parent = sign

	sign.Parent = parent
end

-- Build a name sign for a building
local function buildBuildingSign(parent, position, text, color)
	local sign = Instance.new("Part")
	sign.Anchored = true
	sign.CanCollide = false
	sign.Transparency = 0.3
	sign.Size = Vector3.new(10, 2.5, 0.3)
	sign.Position = position
	sign.Material = Enum.Material.SmoothPlastic
	sign.Color = color or Color3.fromRGB(80, 70, 60)
	sign.Name = "Sign_" .. text

	local gui = Instance.new("SurfaceGui")
	gui.Face = Enum.NormalId.Front
	gui.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
	gui.PixelsPerStud = 20
	gui.Parent = sign

	local label = Instance.new("TextLabel")
	label.Size = UDim2.new(1, 0, 1, 0)
	label.BackgroundTransparency = 1
	label.Text = text
	label.Font = Enum.Font.BuilderSansBold
	label.TextColor3 = Color3.fromRGB(220, 210, 200)
	label.TextScaled = true
	label.Parent = gui

	sign.Parent = parent
	return sign
end

------------------------------------------------------------------------
-- NPC model builder
------------------------------------------------------------------------

function DialogueManager.buildNPC(npcDef: table, parent: Instance): Instance
	local npcModel = Instance.new("Model")
	npcModel.Name = npcDef.id

	-- Torso
	local torso = Instance.new("Part")
	torso.Anchored = true
	torso.CanCollide = true
	torso.Size = Vector3.new(2, 2.5, 1.2)
	torso.Position = npcDef.position + Vector3.new(0, 3.25, 0)
	torso.Material = Enum.Material.SmoothPlastic
	torso.Color = npcDef.shirtColor
	torso.Name = "Torso"
	torso.Parent = npcModel

	-- Head
	local head = Instance.new("Part")
	head.Anchored = true
	head.CanCollide = false
	head.Shape = Enum.PartType.Ball
	head.Size = Vector3.new(StoryConfig.NPCHeadSize, StoryConfig.NPCHeadSize, StoryConfig.NPCHeadSize)
	head.Position = npcDef.position + Vector3.new(0, 5, 0)
	head.Material = Enum.Material.SmoothPlastic
	head.Color = npcDef.bodyColor
	head.Name = "Head"
	head.Parent = npcModel

	-- Eyes
	for _, side in {-0.25, 0.25} do
		local eye = Instance.new("Part")
		eye.Anchored = true
		eye.CanCollide = false
		eye.Size = Vector3.new(0.15, 0.15, 0.1)
		eye.Position = head.Position + Vector3.new(side, 0.1, -0.55)
		eye.Material = Enum.Material.Neon
		eye.Color = Color3.fromRGB(220, 220, 230)
		eye.Name = "Eye"
		eye.Parent = npcModel
	end

	-- Legs
	for _, side in {-0.5, 0.5} do
		local leg = Instance.new("Part")
		leg.Anchored = true
		leg.CanCollide = true
		leg.Size = Vector3.new(0.8, 2, 0.8)
		leg.Position = npcDef.position + Vector3.new(side, 1, 0)
		leg.Material = Enum.Material.SmoothPlastic
		leg.Color = Color3.fromRGB(60, 55, 50)
		leg.Name = "Leg"
		leg.Parent = npcModel
	end

	-- Arms
	for _, side in {-1.2, 1.2} do
		local arm = Instance.new("Part")
		arm.Anchored = true
		arm.CanCollide = false
		arm.Size = Vector3.new(0.6, 2.2, 0.6)
		arm.Position = npcDef.position + Vector3.new(side, 3.1, 0)
		arm.Material = Enum.Material.SmoothPlastic
		arm.Color = npcDef.bodyColor
		arm.Name = "Arm"
		arm.Parent = npcModel
	end

	-- Name label (floating above)
	local nameSign = Instance.new("Part")
	nameSign.Anchored = true
	nameSign.CanCollide = false
	nameSign.Transparency = 1
	nameSign.Size = Vector3.new(6, 1.5, 0.2)
	nameSign.Position = npcDef.position + Vector3.new(0, 6.5, 0)
	nameSign.Name = "NameSign"

	local gui = Instance.new("BillboardGui")
	gui.Size = UDim2.new(6, 0, 1.5, 0)
	gui.StudsOffset = Vector3.new(0, 0, 0)
	gui.AlwaysOnTop = false
	gui.MaxDistance = 30
	gui.Parent = nameSign

	local nameLabel = Instance.new("TextLabel")
	nameLabel.Size = UDim2.new(1, 0, 0.6, 0)
	nameLabel.Position = UDim2.new(0, 0, 0, 0)
	nameLabel.BackgroundTransparency = 1
	nameLabel.Text = npcDef.name
	nameLabel.Font = Enum.Font.BuilderSansBold
	nameLabel.TextColor3 = Color3.fromRGB(220, 215, 200)
	nameLabel.TextScaled = true
	nameLabel.Parent = gui

	local roleLabel = Instance.new("TextLabel")
	roleLabel.Size = UDim2.new(1, 0, 0.4, 0)
	roleLabel.Position = UDim2.new(0, 0, 0.6, 0)
	roleLabel.BackgroundTransparency = 1
	roleLabel.Text = npcDef.role
	roleLabel.Font = Enum.Font.BuilderSans
	roleLabel.TextColor3 = Color3.fromRGB(160, 155, 145)
	roleLabel.TextScaled = true
	roleLabel.Parent = gui

	nameSign.Parent = npcModel

	-- ProximityPrompt on the torso
	local prompt = Instance.new("ProximityPrompt")
	prompt.ActionText = "Talk"
	prompt.ObjectText = npcDef.name
	prompt.MaxActivationDistance = StoryConfig.InteractionRange
	prompt.HoldDuration = 0
	prompt.RequiresLineOfSight = false
	prompt.Parent = torso

	-- Store NPC data
	local idVal = Instance.new("StringValue")
	idVal.Name = "NPCID"
	idVal.Value = npcDef.id
	idVal.Parent = npcModel

	local dialogueVal = Instance.new("StringValue")
	dialogueVal.Name = "DialogueKey"
	dialogueVal.Value = npcDef.dialogueKey
	dialogueVal.Parent = npcModel

	local descVal = Instance.new("StringValue")
	descVal.Name = "Description"
	descVal.Value = npcDef.description
	descVal.Parent = npcModel

	npcModel.PrimaryPart = torso
	npcModel.Parent = parent
	return npcModel
end

------------------------------------------------------------------------
-- Dialogue tree traversal
------------------------------------------------------------------------

-- Get a dialogue node, handling return visits
function DialogueManager.getNode(dialogueKey: string, nodeId: string, hasVisited: boolean): table?
	local tree = StoryConfig.DialogueTrees[dialogueKey]
	if not tree then return nil end

	-- If player has visited before and there's a returnVisit node
	if hasVisited and nodeId == "start" and tree.returnVisit then
		return tree.returnVisit
	end

	return tree[nodeId]
end

-- Apply template substitutions to dialogue text
function DialogueManager.resolveText(text: string, playerData: table): string
	local result = text

	-- {name}
	result = result:gsub("{name}", playerData.name or "Stranger")

	-- {tendency}
	local tendency = "uncertain"
	if playerData.dominantTrait and StoryConfig.Tendencies[playerData.dominantTrait] then
		tendency = StoryConfig.Tendencies[playerData.dominantTrait]
	end
	result = result:gsub("{tendency}", tendency)

	-- {memory_reflection}
	local reflection = "You have walked quietly through this place."
	if playerData.memories and #playerData.memories > 0 then
		local mem = playerData.memories[math.random(#playerData.memories)]
		reflection = "I remember when you " .. mem .. "."
	end
	result = result:gsub("{memory_reflection}", reflection)

	-- {ending_truth}, {ending_escape}, {ending_confront}, {ending_lie}
	local function getEnding()
		local dom = playerData.dominantTrait
		if dom and StoryConfig.Endings[dom .. "_dominant"] then
			return table.concat(StoryConfig.Endings[dom .. "_dominant"], "\n")
		end
		return table.concat(StoryConfig.Endings.default, "\n")
	end
	result = result:gsub("{ending_truth}", getEnding())
	result = result:gsub("{ending_escape}", getEnding())
	result = result:gsub("{ending_confront}", getEnding())
	result = result:gsub("{ending_lie}", getEnding())

	return result
end

-- Resolve a full node's text (array of lines) with substitutions
function DialogueManager.resolveNodeText(node: table, playerData: table): {string}
	local lines = {}
	local textSource = node.text
	if type(textSource) == "string" then
		textSource = {textSource}
	end
	for _, line in textSource do
		table.insert(lines, DialogueManager.resolveText(line, playerData))
	end
	return lines
end

-- Get dominant trait from a personality table
function DialogueManager.getDominantTrait(personality: {[string]: number}): string?
	local best = nil
	local bestVal = 0
	for trait, val in personality do
		if val > bestVal then
			best = trait
			bestVal = val
		end
	end
	return best
end

------------------------------------------------------------------------
-- Build the full town
------------------------------------------------------------------------
function DialogueManager.buildTown(): Instance
	local townFolder = Instance.new("Folder")
	townFolder.Name = "LivingStoryTown"
	townFolder.Parent = workspace

	-- Ground
	buildGround(townFolder)

	-- Fountain
	buildFountain(townFolder)

	-- Buildings
	local buildingsFolder = Instance.new("Folder")
	buildingsFolder.Name = "Buildings"
	buildingsFolder.Parent = townFolder

	for _, bldg in StoryConfig.Buildings do
		local folder = Instance.new("Folder")
		folder.Name = bldg.name
		folder.Parent = buildingsFolder

		if bldg.size.Y > 2 then  -- actual structure, not just a ground marker
			buildBox(folder, bldg.center, bldg.size, bldg.color, bldg.material, "Walls")
			if bldg.hasRoof then
				buildRoof(folder, bldg.center, bldg.size, bldg.color)
			end
		else
			-- Ground-level platform
			buildBox(folder, bldg.center, bldg.size, bldg.color, bldg.material, "Platform")
		end

		-- Building sign
		local signPos = bldg.center + Vector3.new(0, bldg.size.Y + 2, -bldg.size.Z / 2 - 1)
		buildBuildingSign(folder, signPos, bldg.name, bldg.color)
	end

	-- NPCs
	local npcFolder = Instance.new("Folder")
	npcFolder.Name = "NPCs"
	npcFolder.Parent = townFolder

	for _, npcDef in StoryConfig.NPCs do
		DialogueManager.buildNPC(npcDef, npcFolder)
	end

	-- Spawn location at the gate
	local spawn = Instance.new("SpawnLocation")
	spawn.Anchored = true
	spawn.CanCollide = true
	spawn.Size = Vector3.new(8, 1, 8)
	spawn.Position = Vector3.new(0, 0, -100)
	spawn.Material = Enum.Material.SmoothPlastic
	spawn.Color = Color3.fromRGB(100, 95, 85)
	spawn.TopSurface = Enum.SurfaceType.Smooth
	spawn.BottomSurface = Enum.SurfaceType.Smooth
	spawn.Name = "GateSpawn"
	spawn.Parent = townFolder

	-- Ambient lighting (default)
	local lighting = game:GetService("Lighting")
	lighting.Ambient = StoryConfig.DefaultMood.ambientColor
	lighting.Brightness = StoryConfig.DefaultMood.brightness
	lighting.FogEnd = StoryConfig.DefaultMood.fogEnd
	lighting.FogColor = Color3.fromRGB(180, 175, 170)

	return townFolder
end

------------------------------------------------------------------------
-- What the mood builds in the town
------------------------------------------------------------------------
local TweenService = game:GetService("TweenService")

local WOOD = Color3.fromRGB(110, 80, 50)
local DARK_WOOD = Color3.fromRGB(75, 55, 38)
local FLAME = Color3.fromRGB(255, 170, 70)
local BRIGHT = {
	Color3.fromRGB(210, 70, 60), Color3.fromRGB(240, 190, 70), Color3.fromRGB(80, 150, 200),
	Color3.fromRGB(110, 180, 90), Color3.fromRGB(190, 110, 190),
}

-- One part of it. center is where its bottom stands
local function piece(parent, name, center, size, color, material, solid)
	local part = buildBox(parent, center, size, color, material, name)
	part.CanCollide = solid == true
	return part
end

local function glow(part, range)
	local light = Instance.new("PointLight")
	light.Color = part.Color
	light.Range = range
	light.Brightness = 1.5
	light.Parent = part
end

-- count places in a circle, starting between the paths
local function circle(count, radius)
	local places = {}
	for i = 1, count do
		local angle = (i - 0.5) / count * math.pi * 2
		table.insert(places, Vector3.new(math.cos(angle) * radius, 0, math.sin(angle) * radius))
	end
	return places
end

local STALLS = {
	Vector3.new(27, 0, 12), Vector3.new(27, 0, -12), Vector3.new(-27, 0, 12), Vector3.new(13, 0, 27), Vector3.new(-13, 0, 27),
}

local function buildStall(parent, center, color)
	piece(parent, "StallTable", center, Vector3.new(6, 3, 3), WOOD, Enum.Material.WoodPlanks, true)
	for _, side in {-2.8, 2.8} do
		piece(parent, "StallPost", center + Vector3.new(side, 0, -1.3), Vector3.new(0.3, 7, 0.3), DARK_WOOD, Enum.Material.Wood)
	end
	piece(parent, "StallAwning", center + Vector3.new(0, 7, 0), Vector3.new(7, 0.4, 5), color, Enum.Material.Fabric)
	for i = -1, 1 do
		piece(parent, "Goods", center + Vector3.new(i * 1.8, 3, 0), Vector3.new(1, 0.8, 1), BRIGHT[i + 2], Enum.Material.SmoothPlastic)
	end
end

-- Four walls, with a gap to walk through on each side of the gate
local function buildPalisade(parent)
	local p = StoryConfig.Palisade
	local length, middle = p.back - p.front, (p.back + p.front) / 2
	local open = p.gateHalf + p.gap
	local front, frontMiddle = p.halfWidth - open, (p.halfWidth + open) / 2
	local walls = {
		{Vector3.new(-p.halfWidth, 0, middle), Vector3.new(2, p.height, length)},
		{Vector3.new(p.halfWidth, 0, middle), Vector3.new(2, p.height, length)},
		{Vector3.new(0, 0, p.back), Vector3.new(p.halfWidth * 2, p.height, 2)},
		{Vector3.new(-frontMiddle, 0, p.front), Vector3.new(front, p.height, 2)},
		{Vector3.new(frontMiddle, 0, p.front), Vector3.new(front, p.height, 2)},
	}
	for _, wall in walls do
		piece(parent, "Palisade", wall[1], wall[2], DARK_WOOD, Enum.Material.Wood, true)
	end
	for _, x in {-p.halfWidth, p.halfWidth} do
		for _, z in {p.front, p.back} do
			piece(parent, "Watchtower", Vector3.new(x, 0, z), Vector3.new(8, p.height + 8, 8), WOOD, Enum.Material.WoodPlanks, true)
			local fire = piece(parent, "WatchFire", Vector3.new(x, p.height + 8, z), Vector3.new(2, 2, 2), FLAME, Enum.Material.Neon)
			glow(fire, 40)
		end
	end
end

-- Boards across the front of every building with a roof
local function boardUp(parent)
	for _, bldg in StoryConfig.Buildings do
		if bldg.hasRoof then
			for i = 0, 2 do
				local board = piece(parent, "Board", bldg.center + Vector3.new(0, 2 + i * 2, -bldg.size.Z / 2 - 0.3),
					Vector3.new(bldg.size.X * 0.7, 0.8, 0.4), WOOD, Enum.Material.WoodPlanks)
				board.Orientation = Vector3.new(0, 0, (i - 1) * 7)
			end
		end
	end
end

-- Everything one mood's town = {...} asks for
local function buildLook(parent, look)
	for i = 1, math.min(look.stalls or 0, #STALLS) do
		buildStall(parent, STALLS[i], BRIGHT[(i - 1) % #BRIGHT + 1])
	end
	for _, place in circle(look.lanterns or 0, 21) do
		piece(parent, "LanternPost", place, Vector3.new(0.3, 6, 0.3), DARK_WOOD, Enum.Material.Wood)
		glow(piece(parent, "Lantern", place + Vector3.new(0, 6, 0), Vector3.new(1, 1.2, 1), Color3.fromRGB(255, 220, 140), Enum.Material.Neon), 16)
	end
	for i, place in circle(look.flowers or 0, 9) do
		piece(parent, "Flower", place + Vector3.new(0, 1, 0), Vector3.new(0.8, 1.4, 0.8), BRIGHT[(i - 1) % #BRIGHT + 1], Enum.Material.SmoothPlastic)
	end
	for _, place in circle(look.torches or 0, 24) do
		piece(parent, "TorchPost", place, Vector3.new(0.4, 5, 0.4), DARK_WOOD, Enum.Material.Wood)
		glow(piece(parent, "Torch", place + Vector3.new(0, 5, 0), Vector3.new(0.8, 1.2, 0.8), FLAME, Enum.Material.Neon), 18)
	end
	for i, place in circle(look.crates or 0, 30) do
		piece(parent, "Crate", place, Vector3.new(3, 2 + i % 3, 3), WOOD, Enum.Material.WoodPlanks, true)
	end
	for i, place in circle(look.books or 0, 16) do
		piece(parent, "BookStand", place, Vector3.new(1.2, 3, 1.2), DARK_WOOD, Enum.Material.Wood, true)
		piece(parent, "Book", place + Vector3.new(0, 3, 0), Vector3.new(1.6, 0.3, 1.2), BRIGHT[(i - 1) % #BRIGHT + 1], Enum.Material.SmoothPlastic)
	end
	for _, place in circle(look.telescopes or 0, 34) do
		piece(parent, "TelescopeStand", place, Vector3.new(0.5, 4, 0.5), DARK_WOOD, Enum.Material.Wood, true)
		local tube = piece(parent, "Telescope", place + Vector3.new(0, 4, 0), Vector3.new(0.8, 0.8, 4), Color3.fromRGB(190, 160, 90), Enum.Material.Metal)
		tube.Orientation = Vector3.new(35, 0, 0)
	end
	if look.candles then
		for _, npc in StoryConfig.NPCs do
			local place = (look.npcs and look.npcs[npc.id]) or npc.position
			glow(piece(parent, "Candle", place + Vector3.new(2.5, 0, -1), Vector3.new(0.4, 1.2, 0.4), FLAME, Enum.Material.Neon), 10)
		end
	end
	if look.boards then boardUp(parent) end
	if look.palisade then buildPalisade(parent) end
end

-- Everybody walks to where this mood has them, or back to where they live
local function movePeople(town, places)
	local npcFolder = town:FindFirstChild("NPCs")
	if not npcFolder then return end
	local walk = TweenInfo.new(StoryConfig.TownChangeTime, Enum.EasingStyle.Sine, Enum.EasingDirection.InOut)

	for _, npc in StoryConfig.NPCs do
		local model = npcFolder:FindFirstChild(npc.id)
		if model then
			local place = places[npc.id] or npc.position
			for _, part in model:GetDescendants() do
				if part:IsA("BasePart") then
					-- Where this part belongs on the body, remembered from before the first walk
					local offset = part:GetAttribute("BodyOffset")
					if not offset then
						offset = part.Position - npc.position
						part:SetAttribute("BodyOffset", offset)
					end
					TweenService:Create(part, walk, {Position = place + offset}):Play()
				end
			end
		end
	end
end

local currentLook = nil

function DialogueManager.applyTownLook(mood: table)
	local town = workspace:FindFirstChild("LivingStoryTown")
	if not town or currentLook == mood.name then return end
	currentLook = mood.name
	local look = mood.town or {}
	local rise = TweenInfo.new(StoryConfig.TownChangeTime, Enum.EasingStyle.Quad, Enum.EasingDirection.Out)
	local depth = Vector3.new(0, StoryConfig.Palisade.height + 14, 0)

	-- The old mood sinks into the ground
	local old = town:FindFirstChild("MoodLook")
	if old then
		old.Name = "OldMoodLook"
		for _, part in old:GetChildren() do
			TweenService:Create(part, rise, {Position = part.Position - depth}):Play()
		end
		task.delay(StoryConfig.TownChangeTime, function() old:Destroy() end)
	end

	-- And the new one comes out of it
	local folder = Instance.new("Folder")
	folder.Name = "MoodLook"
	buildLook(folder, look)
	for _, part in folder:GetChildren() do
		local place = part.Position
		part.Position = place - depth
		TweenService:Create(part, rise, {Position = place}):Play()
	end
	folder.Parent = town

	movePeople(town, look.npcs or {})
end

------------------------------------------------------------------------
-- World mood application
------------------------------------------------------------------------
function DialogueManager.applyWorldMood(mood: table)
	local lighting = game:GetService("Lighting")
	DialogueManager.applyTownLook(mood)

	-- Smoothly transition lighting properties
	local tweenInfo = TweenInfo.new(3, Enum.EasingStyle.Quad, Enum.EasingDirection.InOut)

	TweenService:Create(lighting, tweenInfo, {
		Ambient = mood.ambientColor,
		Brightness = mood.brightness,
		FogEnd = mood.fogEnd,
	}):Play()

	-- Sky color via Atmosphere if available
	local atmo = lighting:FindFirstChildOfClass("Atmosphere")
	if not atmo then
		atmo = Instance.new("Atmosphere")
		atmo.Parent = lighting
	end
	atmo.Color = mood.skyColor
	atmo.Decay = Color3.fromRGB(120, 115, 110)
	atmo.Density = 0.3
end

return DialogueManager
