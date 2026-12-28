--[[
    EcosystemServer.luau
    Script -- place in ServerScriptService

    Server-side simulation for Ecosystem Survival.
    Runs the NPC AI loop, manages player species/energy,
    handles eating and reproduction, tracks population,
    and maintains the ecosystem health leaderboard.
]]

local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local ServerStorage = game:GetService("ServerStorage")

local Config = require(ReplicatedStorage:WaitForChild("EcosystemConfig"))
local Manager = require(ServerStorage:WaitForChild("CreatureManager"))

------------------------------------------------------------------------
-- Remote events
------------------------------------------------------------------------

local remotes = Instance.new("Folder")
remotes.Name = "EcosystemRemotes"
remotes.Parent = ReplicatedStorage

local chooseSpeciesEvent = Instance.new("RemoteEvent")
chooseSpeciesEvent.Name = "ChooseSpecies"
chooseSpeciesEvent.Parent = remotes

local playerStatsEvent = Instance.new("RemoteEvent")
playerStatsEvent.Name = "PlayerStats"
playerStatsEvent.Parent = remotes

local eatActionEvent = Instance.new("RemoteEvent")
eatActionEvent.Name = "EatAction"
eatActionEvent.Parent = remotes

local reproduceActionEvent = Instance.new("RemoteEvent")
reproduceActionEvent.Name = "ReproduceAction"
reproduceActionEvent.Parent = remotes

local sprintEvent = Instance.new("RemoteEvent")
sprintEvent.Name = "SprintState"
sprintEvent.Parent = remotes

local populationEvent = Instance.new("RemoteEvent")
populationEvent.Name = "PopulationUpdate"
populationEvent.Parent = remotes

local eventLogEvent = Instance.new("RemoteEvent")
eventLogEvent.Name = "EventLog"
eventLogEvent.Parent = remotes

local playerDiedEvent = Instance.new("RemoteEvent")
playerDiedEvent.Name = "PlayerDied"
playerDiedEvent.Parent = remotes

------------------------------------------------------------------------
-- World containers
------------------------------------------------------------------------

local npcFolder = Instance.new("Folder")
npcFolder.Name = "EcosystemNPCs"
npcFolder.Parent = workspace

------------------------------------------------------------------------
-- NPC state tables
------------------------------------------------------------------------

local plantData: { [string]: any } = {}      -- id -> plant data
local herbivoreData: { [string]: any } = {}   -- id -> NPC herbivore data
local predatorData: { [string]: any } = {}    -- id -> NPC predator data

------------------------------------------------------------------------
-- Player state
------------------------------------------------------------------------

local playerState: { [number]: {
    species: string?,
    energy: number,
    maxEnergy: number,
    sprinting: boolean,
    huntCooldown: number,
    alive: boolean,
    biteRest: number,       -- seconds until somebody can bite them again
    eatenBy: string?,       -- who took the last bite
    root: Vector3?,         -- plants only: where they stand,
    height: number,         -- how tall they are,
    light: number,          -- how much light they get,
    seedlings: { string },  -- and the plants that grew from their seeds
    model: Model?,
} } = {}

local function newState(species: string?): any
    local specData = species and Config.Species[species]
    return {
        species = species,
        energy = if specData then specData.startEnergy else 0,
        maxEnergy = if specData then specData.maxEnergy else 100,
        sprinting = false,
        huntCooldown = 0,
        alive = specData ~= nil,
        biteRest = 0,
        eatenBy = nil,
        root = nil,
        height = 1,
        light = 1,
        seedlings = {},
        model = nil,
    }
end

------------------------------------------------------------------------
-- Build terrain
------------------------------------------------------------------------

Manager.buildTerrain()

------------------------------------------------------------------------
-- Spawn initial NPCs
------------------------------------------------------------------------

local function spawnInitialNPCs()
    -- Plants
    for _ = 1, Config.NPC.plantCount do
        local pos = Manager.randomWorldPosition()
        local _, data = Manager.buildPlant(pos, npcFolder)
        plantData[data.id] = data
    end

    -- NPC Herbivores
    for _ = 1, Config.NPC.herbivoreCount do
        local pos = Manager.randomWorldPosition()
        local _, data = Manager.buildNPCCreature("herbivore", pos, npcFolder)
        herbivoreData[data.id] = data
    end

    -- NPC Predators
    for _ = 1, Config.NPC.predatorCount do
        local pos = Manager.randomWorldPosition()
        local _, data = Manager.buildNPCCreature("predator", pos, npcFolder)
        predatorData[data.id] = data
    end
end

spawnInitialNPCs()

------------------------------------------------------------------------
-- Helper: count table entries
------------------------------------------------------------------------

local function countTable(t): number
    local n = 0
    for _ in t do n += 1 end
    return n
end

------------------------------------------------------------------------
-- Helper: collect values as array
------------------------------------------------------------------------

local function tableValues(t): { any }
    local arr = {}
    for _, v in t do
        table.insert(arr, v)
    end
    return arr
end

------------------------------------------------------------------------
-- Helper: get all herbivore positions (NPCs + players)
------------------------------------------------------------------------

local function getAllHerbivorePositions(): { any }
    local all = {}
    for _, data in herbivoreData do
        table.insert(all, data)
    end
    -- Add player herbivores
    for userId, state in playerState do
        if state.species == "herbivore" and state.alive then
            local player = Players:GetPlayerByUserId(userId)
            if player and player.Character then
                local hrp = player.Character:FindFirstChild("HumanoidRootPart")
                if hrp then
                    table.insert(all, {
                        id = "player_" .. userId,
                        type = "herbivore",
                        position = hrp.Position,
                        isPlayer = true,
                        userId = userId,
                    })
                end
            end
        end
    end
    return all
end

local function getAllPredatorPositions(): { any }
    local all = {}
    for _, data in predatorData do
        table.insert(all, data)
    end
    for userId, state in playerState do
        if state.species == "predator" and state.alive then
            local player = Players:GetPlayerByUserId(userId)
            if player and player.Character then
                local hrp = player.Character:FindFirstChild("HumanoidRootPart")
                if hrp then
                    table.insert(all, {
                        id = "player_" .. userId,
                        type = "predator",
                        position = hrp.Position,
                        isPlayer = true,
                        userId = userId,
                    })
                end
            end
        end
    end
    return all
end

------------------------------------------------------------------------
-- Remove an NPC entity
------------------------------------------------------------------------

local function removeEntity(data: any)
    if data.type == "plant" then
        if data.part then data.part:Destroy() end
        if data.glowPart then data.glowPart:Destroy() end
        plantData[data.id] = nil
    elseif data.type == "herbivore" then
        if data.model then data.model:Destroy() end
        herbivoreData[data.id] = nil
    elseif data.type == "predator" then
        if data.model then data.model:Destroy() end
        predatorData[data.id] = nil
    end
end

------------------------------------------------------------------------
-- Player plants
------------------------------------------------------------------------

-- The players who are plants, in the same shape as the NPC plants
local function getPlayerPlants(onlyBiteable: boolean?): { any }
    local all = {}
    for userId, state in playerState do
        if state.species == "plant" and state.alive and state.root and not (onlyBiteable and state.biteRest > 0) then
            table.insert(all, {
                id = "player_" .. userId,
                type = "plant",
                position = state.root,
                height = state.height,
                isPlayer = true,
                userId = userId,
            })
        end
    end
    return all
end

-- What a player looks like: a plant instead of a person, or a person in the color of their species
local function dressCharacter(player: Player, state: any)
    if state.model then
        state.model:Destroy()
        state.model = nil
    end

    local isPlant = state.species == "plant"
    local top
    if isPlant and state.alive and state.root then
        state.model, top = Manager.buildPlayerPlant(state.root, state.height, npcFolder)
    end

    local character = player.Character
    if not character then return end
    local specData = Config.Species[state.species]

    for _, part in character:GetDescendants() do
        if part:IsA("BasePart") and part.Name ~= "HumanoidRootPart" then
            part.Color = specData.color
        end
        -- A plant's person is invisible. Remember how see-through each part was, to put it back
        if (part:IsA("BasePart") and part.Name ~= "HumanoidRootPart") or part:IsA("Decal") then
            if isPlant then
                if not part:GetAttribute("OldTransparency") then
                    part:SetAttribute("OldTransparency", part.Transparency)
                end
                part.Transparency = 1
            elseif part:GetAttribute("OldTransparency") then
                part.Transparency = part:GetAttribute("OldTransparency")
                part:SetAttribute("OldTransparency", nil)
            end
        end
    end

    local humanoid = character:FindFirstChildOfClass("Humanoid")
    if humanoid then
        humanoid.WalkSpeed = specData.baseSpeed
    end

    -- A plant looks out from its top, so whoever grows sees further
    local hrp = character:FindFirstChild("HumanoidRootPart")
    if hrp then
        hrp.Anchored = isPlant
        if top then
            hrp.CFrame = CFrame.new(top + Vector3.new(0, 2, 0))
        end
    end
end

-- A plant that died comes back as one of its own seedlings, if one is still standing
local function rootPlant(state: any)
    state.height = 1
    for i = #state.seedlings, 1, -1 do
        local seedling = plantData[table.remove(state.seedlings, i)]
        if seedling then
            state.root = seedling.position
            state.height = if seedling.mature then 2 else 1
            removeEntity(seedling)
            return true
        end
    end
    state.root = Manager.randomWorldPosition()
    return false
end

-- Somebody bit a player. A weak plant loses a height too
local function bite(userId: number, by: string): boolean
    local state = playerState[userId]
    if not state or not state.alive or state.biteRest > 0 then return false end
    local player = Players:GetPlayerByUserId(userId)

    state.eatenBy = by
    if state.species == "plant" then
        state.energy -= Config.PlayerPlant.biteDamage
        state.biteRest = Config.PlayerPlant.biteRest
        if state.height > 1 and state.energy < Config.PlayerPlant.stumpEnergy then
            state.height -= 1
            if player and state.energy > 0 then dressCharacter(player, state) end
        end
    else
        state.energy -= Config.CaughtDamage
        state.biteRest = Config.CaughtRest
    end
    if player then
        eventLogEvent:FireClient(player, by .. " bit you!")
    end
    return true
end

-- The closest one within range, among NPCs and players
local function nearestOf(npcs: { [string]: any }, players: { any }, position: Vector3, range: number): any
    local nearest, nearestDist = nil, range
    for _, list in { npcs, players } do
        for _, data in list do
            local dist = (data.position - position).Magnitude
            if dist < nearestDist then
                nearest, nearestDist = data, dist
            end
        end
    end
    return nearest
end

------------------------------------------------------------------------
-- Simulation: NPC AI tick
------------------------------------------------------------------------

local simAccum = 0
local plantAccum = 0
local popAccum = 0

RunService.Heartbeat:Connect(function(dt)
    simAccum += dt
    plantAccum += dt
    popAccum += dt

    -- NPC AI tick
    if simAccum >= Config.SimTickRate then
        simAccum = 0
        local tickDt = Config.SimTickRate

        -- Light for the player plants: everything taller around them shades them
        local everyPlant = getPlayerPlants()
        for _, data in plantData do
            table.insert(everyPlant, data)
        end
        for _, state in playerState do
            if state.species == "plant" and state.alive and state.root then
                state.light = Manager.lightAt(state.root, state.height, (Manager.groundAt(state.root)), everyPlant)
            end
        end

        local allPlants = tableValues(plantData)
        for _, plant in getPlayerPlants(true) do
            table.insert(allPlants, plant)
        end
        local allPredators = getAllPredatorPositions()
        local allHerbivores = getAllHerbivorePositions()

        -- Update NPC herbivores
        local deadPlants = {}
        local herbsToRemove = {}

        for id, data in herbivoreData do
            local eatenPlant = Manager.updateNPCHerbivore(data, allPlants, allPredators, tickDt)
            if eatenPlant and not eatenPlant.isPlayer then
                deadPlants[eatenPlant.id] = true
            elseif eatenPlant then
                bite(eatenPlant.userId, "A herbivore")
            end
            if data.energy <= 0 then
                table.insert(herbsToRemove, id)
            end
        end

        -- Update NPC predators
        local deadHerbs = {}
        local predsToRemove = {}

        for id, data in predatorData do
            local eatenHerb = Manager.updateNPCPredator(data, allHerbivores, tickDt)
            if eatenHerb and not eatenHerb.isPlayer then
                deadHerbs[eatenHerb.id] = true
            elseif eatenHerb then
                bite(eatenHerb.userId, "A predator")
            end
            if data.energy <= 0 then
                table.insert(predsToRemove, id)
            end
        end

        -- Remove dead entities
        for plantId in deadPlants do
            if plantData[plantId] then
                removeEntity(plantData[plantId])
            end
        end
        for _, herbId in herbsToRemove do
            if herbivoreData[herbId] then
                removeEntity(herbivoreData[herbId])
            end
        end
        for herbId in deadHerbs do
            if herbivoreData[herbId] then
                removeEntity(herbivoreData[herbId])
            end
        end
        for _, predId in predsToRemove do
            if predatorData[predId] then
                removeEntity(predatorData[predId])
            end
        end

        -- NPC reproduction
        local newHerbs = {}
        for _, data in herbivoreData do
            if Manager.canReproduce(data) and countTable(herbivoreData) + #newHerbs < Config.NPC.maxHerbivores then
                data.energy -= Config.NPC.npcReproductionCost
                local offset = Vector3.new((math.random() - 0.5) * 20, 0, (math.random() - 0.5) * 20)
                table.insert(newHerbs, data.position + offset)
            end
        end
        for _, pos in newHerbs do
            local _, newData = Manager.buildNPCCreature("herbivore", pos, npcFolder)
            herbivoreData[newData.id] = newData
        end

        local newPreds = {}
        for _, data in predatorData do
            if Manager.canReproduce(data) and countTable(predatorData) + #newPreds < Config.NPC.maxPredators then
                data.energy -= Config.NPC.npcReproductionCost
                local offset = Vector3.new((math.random() - 0.5) * 20, 0, (math.random() - 0.5) * 20)
                table.insert(newPreds, data.position + offset)
            end
        end
        for _, pos in newPreds do
            local _, newData = Manager.buildNPCCreature("predator", pos, npcFolder)
            predatorData[newData.id] = newData
        end
    end

    -- Plant growth tick
    if plantAccum >= Config.PlantTickRate then
        plantAccum = 0

        -- Age plants. The ones in the shade of a player's plant grow up slower
        local playerPlants = getPlayerPlants()
        for _, data in plantData do
            data.age += math.min(Manager.lightAt(data.position, data.height, 1, playerPlants), 1)
            data.energy += 0.1

            -- Grow visually
            if data.age > Config.NPC.plantMaturityAge and not data.mature then
                data.mature = true
                data.height = Config.PlayerPlant.matureNPCHeight
                if data.part then
                    data.part.Size = Config.MaturePlantSize
                end
            end
        end

        -- Plant reproduction
        local plantCount = countTable(plantData)
        if plantCount < Config.NPC.maxPlants then
            local newPlants = {}
            for _, data in plantData do
                if data.mature and math.random() < Config.NPC.plantGrowthRate then
                    local angle = math.random() * math.pi * 2
                    local dist = 15 + math.random() * 25
                    local newPos = data.position + Vector3.new(math.cos(angle) * dist, 0, math.sin(angle) * dist)
                    -- Clamp to world
                    local half = Config.WorldSize / 2
                    newPos = Vector3.new(
                        math.clamp(newPos.X, -half, half),
                        3,
                        math.clamp(newPos.Z, -half, half)
                    )
                    table.insert(newPlants, newPos)
                    if plantCount + #newPlants >= Config.NPC.maxPlants then break end
                end
            end
            for _, pos in newPlants do
                local _, newData = Manager.buildPlant(pos, npcFolder)
                plantData[newData.id] = newData
            end
        end

        -- Emergency seeding
        if countTable(plantData) < Config.EmergencyPlantThreshold then
            for _ = 1, Config.EmergencyPlantSpawn do
                local pos = Manager.randomWorldPosition()
                local _, newData = Manager.buildPlant(pos, npcFolder)
                plantData[newData.id] = newData
            end
            eventLogEvent:FireAllClients("Emergency plant seeding triggered!")
        end

        -- Animals wander in when their kind is about to die out
        local rules = Config.Wanderers
        local herbCount = countTable(herbivoreData)
        if herbCount < rules.herbivoreThreshold and countTable(plantData) >= rules.minPlants then
            for _ = 1, rules.herbivoreArrivals do
                local _, newData = Manager.buildNPCCreature("herbivore", Manager.edgePosition(), npcFolder)
                herbivoreData[newData.id] = newData
            end
            eventLogEvent:FireAllClients("Herbivores wander in from far away!")
        end
        if countTable(predatorData) < rules.predatorThreshold and herbCount >= rules.herbivoresPredatorsNeed then
            for _ = 1, rules.predatorArrivals do
                local _, newData = Manager.buildNPCCreature("predator", Manager.edgePosition(), npcFolder)
                predatorData[newData.id] = newData
            end
            eventLogEvent:FireAllClients("Predators smell the herbivores, and come closer...")
        end
    end

    -- Player energy decay
    for userId, state in playerState do
        if state.species and state.alive then
            local specData = Config.Species[state.species]
            if specData then
                local decay = specData.energyDecayRate * dt
                if state.sprinting then
                    decay += specData.sprintEnergyDrain * dt
                end
                if state.species == "plant" then
                    decay += (state.height - 1) * Config.PlayerPlant.heightUpkeep * dt
                    decay -= state.light * Config.PlayerPlant.lightGain * dt
                end
                state.energy = math.min(state.energy - decay, state.maxEnergy)
                state.biteRest = math.max(state.biteRest - dt, 0)
                if state.huntCooldown > 0 then
                    state.huntCooldown -= dt
                end

                -- Death check
                if state.energy <= 0 then
                    state.energy = 0
                    state.alive = false
                    local player = Players:GetPlayerByUserId(userId)
                    if player then
                        -- Whoever bit them just now gets the blame
                        local eatenBy = if state.biteRest > 0 then state.eatenBy else nil
                        local how = if eatenBy then "got eaten!" else "ran out of energy!"
                        playerDiedEvent:FireClient(player, "You " .. how)
                        eventLogEvent:FireAllClients(player.Name .. " (" .. state.species .. ") " .. how)
                        if state.species == "plant" then dressCharacter(player, state) end

                        -- Respawn after delay
                        task.delay(Config.RespawnDelay, function()
                            -- Not if they left, or picked another species in the meantime
                            if playerState[userId] == state then
                                state.energy = specData.startEnergy
                                state.alive = true
                                state.huntCooldown = 0
                                state.biteRest = 0
                                if state.species == "plant" then
                                    if rootPlant(state) then
                                        eventLogEvent:FireClient(player, "You grew back from one of your own seeds!")
                                    end
                                    dressCharacter(player, state)
                                elseif player.Character then
                                    -- Teleport to random position
                                    local hrp = player.Character:FindFirstChild("HumanoidRootPart")
                                    if hrp then
                                        local pos = Manager.randomWorldPosition()
                                        hrp.CFrame = CFrame.new(pos + Vector3.new(0, Config.SpawnHeight, 0))
                                    end
                                end
                            end
                        end)
                    end
                end

                -- Send stats to player
                local player = Players:GetPlayerByUserId(userId)
                if player then
                    playerStatsEvent:FireClient(player, state.energy, state.maxEnergy, state.huntCooldown, state.alive, state.light, state.height)
                end
            end
        end
    end

    -- Population broadcast
    if popAccum >= Config.PopulationCheckRate then
        popAccum = 0

        local pCount = countTable(plantData)
        local hCount = countTable(herbivoreData)
        local prCount = countTable(predatorData)

        -- Count players by species
        pCount += #getPlayerPlants()
        local playerHerbs = 0
        local playerPreds = 0
        for _, state in playerState do
            if state.species == "herbivore" and state.alive then playerHerbs += 1 end
            if state.species == "predator" and state.alive then playerPreds += 1 end
        end

        local health = Manager.calculateEcosystemHealth(pCount, hCount + playerHerbs, prCount + playerPreds)
        local healthLabel = Manager.healthLabel(health)

        populationEvent:FireAllClients(pCount, hCount + playerHerbs, prCount + playerPreds, health, healthLabel)

        -- Log significant events
        if hCount == 0 and prCount > 0 then
            eventLogEvent:FireAllClients("NPC herbivores extinct! Predators starving...")
        elseif prCount == 0 and hCount > 0 then
            eventLogEvent:FireAllClients("NPC predators extinct! Herbivore boom incoming...")
        end
    end
end)

------------------------------------------------------------------------
-- Remote: Choose species
------------------------------------------------------------------------

chooseSpeciesEvent.OnServerEvent:Connect(function(player, species)
    if type(species) ~= "string" then return end
    local specData = Config.Species[species]
    if not specData then return end

    local before = playerState[player.UserId]
    if before and before.model then before.model:Destroy() end

    local state = newState(species)
    playerState[player.UserId] = state
    if species == "plant" then
        rootPlant(state)
    end
    dressCharacter(player, state)

    eventLogEvent:FireAllClients(player.Name .. " joined as " .. specData.name)
end)

------------------------------------------------------------------------
-- Remote: Sprint state
------------------------------------------------------------------------

sprintEvent.OnServerEvent:Connect(function(player, isSprinting)
    local state = playerState[player.UserId]
    if not state or not state.species or not state.alive then return end
    if state.species == "plant" then return end

    state.sprinting = (isSprinting == true)

    local specData = Config.Species[state.species]
    if player.Character then
        local humanoid = player.Character:FindFirstChildOfClass("Humanoid")
        if humanoid then
            if state.sprinting then
                humanoid.WalkSpeed = specData.baseSpeed * specData.sprintMultiplier
            else
                humanoid.WalkSpeed = specData.baseSpeed
            end
        end
    end
end)

------------------------------------------------------------------------
-- Remote: Eat action
------------------------------------------------------------------------

eatActionEvent.OnServerEvent:Connect(function(player)
    local state = playerState[player.UserId]
    if not state or not state.species or not state.alive then return end

    -- A plant eats light all by itself. What it does with the energy is grow
    if state.species == "plant" then
        local rules = Config.PlayerPlant
        if state.height < rules.maxHeight and state.energy > rules.growCost then
            state.energy -= rules.growCost
            state.height += 1
            dressCharacter(player, state)
        end
        return
    end

    local character = player.Character
    if not character then return end
    local hrp = character:FindFirstChild("HumanoidRootPart")
    if not hrp then return end

    local playerPos = hrp.Position
    local specData = Config.Species[state.species]

    if state.species == "herbivore" then
        -- The nearest plant within eat range, players included
        local plant = nearestOf(plantData, getPlayerPlants(true), playerPos, specData.eatRange)
        if plant then
            if plant.isPlayer then
                if not bite(plant.userId, player.Name) then return end
            else
                removeEntity(plant)
            end
            state.energy = math.min(state.energy + specData.eatGain, state.maxEnergy)
        end

    elseif state.species == "predator" then
        if state.huntCooldown > 0 then return end

        -- The nearest herbivore within eat range, players included
        local playerHerbivores = {}
        for _, herbivore in getAllHerbivorePositions() do
            if herbivore.isPlayer and playerState[herbivore.userId].biteRest <= 0 then
                table.insert(playerHerbivores, herbivore)
            end
        end
        local prey = nearestOf(herbivoreData, playerHerbivores, playerPos, specData.eatRange)
        if prey then
            local caught = "a herbivore"
            if prey.isPlayer then
                if not bite(prey.userId, player.Name) then return end
                local other = Players:GetPlayerByUserId(prey.userId)
                caught = if other then other.Name else caught
            else
                removeEntity(prey)
            end
            state.energy = math.min(state.energy + specData.eatGain, state.maxEnergy)
            state.huntCooldown = specData.huntCooldown
            eventLogEvent:FireAllClients(player.Name .. " caught " .. caught .. "!")
        end
    end
end)

------------------------------------------------------------------------
-- Remote: Reproduce action
------------------------------------------------------------------------

reproduceActionEvent.OnServerEvent:Connect(function(player)
    local state = playerState[player.UserId]
    if not state or not state.species or not state.alive then return end

    local specData = Config.Species[state.species]
    if state.energy < specData.reproductionThreshold then return end

    if state.species == "plant" then
        local free = Config.NPC.maxPlants - countTable(plantData)
        local seeds = math.min(Config.PlayerPlant.seedsPerSpread, free)
        if seeds <= 0 then return end
        state.energy -= specData.reproductionCost
        for _ = 1, seeds do
            local _, newData = Manager.buildPlant(Manager.seedPosition(state.root), npcFolder)
            plantData[newData.id] = newData
            table.insert(state.seedlings, newData.id)
        end
        eventLogEvent:FireAllClients(player.Name .. " spread some seeds!")
        return
    end

    local character = player.Character
    if not character then return end
    local hrp = character:FindFirstChild("HumanoidRootPart")
    if not hrp then return end

    local offset = Vector3.new((math.random() - 0.5) * Config.ReproduceNPCSpawnOffset * 2, 0, (math.random() - 0.5) * Config.ReproduceNPCSpawnOffset * 2)
    local spawnPos = hrp.Position + offset
    spawnPos = Vector3.new(spawnPos.X, 3, spawnPos.Z)

    state.energy -= specData.reproductionCost

    if state.species == "herbivore" then
        if countTable(herbivoreData) < Config.NPC.maxHerbivores then
            local _, newData = Manager.buildNPCCreature("herbivore", spawnPos, npcFolder)
            herbivoreData[newData.id] = newData
            eventLogEvent:FireAllClients(player.Name .. " spawned a new herbivore!")
        end
    elseif state.species == "predator" then
        if countTable(predatorData) < Config.NPC.maxPredators then
            local _, newData = Manager.buildNPCCreature("predator", spawnPos, npcFolder)
            predatorData[newData.id] = newData
            eventLogEvent:FireAllClients(player.Name .. " spawned a new predator!")
        end
    end
end)

------------------------------------------------------------------------
-- Player lifecycle
------------------------------------------------------------------------

local function onPlayerAdded(player: Player)
    playerState[player.UserId] = newState(nil)

    -- Dress the character when it loads
    player.CharacterAdded:Connect(function()
        task.wait(0.5)
        local state = playerState[player.UserId]
        if state and state.species then
            dressCharacter(player, state)
        end
    end)
end

local function onPlayerRemoving(player: Player)
    local state = playerState[player.UserId]
    if state and state.model then state.model:Destroy() end
    playerState[player.UserId] = nil
end

Players.PlayerAdded:Connect(onPlayerAdded)
Players.PlayerRemoving:Connect(onPlayerRemoving)

for _, player in Players:GetPlayers() do
    task.spawn(onPlayerAdded, player)
end

print("[Ecosystem] Server initialized")
