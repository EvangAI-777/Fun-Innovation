--[[
    BulletinServer.luau
    Script -- place in ServerScriptService

    Server-side logic for the Notes Organizer Bulletin Board.
    Handles DataStore persistence, note CRUD operations, room generation,
    and relays note data between clients.
]]

local Players = game:GetService("Players")
local DataStoreService = game:GetService("DataStoreService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local ServerStorage = game:GetService("ServerStorage")
local TextService = game:GetService("TextService")

local Config = require(ReplicatedStorage:WaitForChild("BulletinConfig"))
local NoteManager = require(ServerStorage:WaitForChild("NoteManager"))

------------------------------------------------------------------------
-- DataStore
------------------------------------------------------------------------

local bulletinStore = DataStoreService:GetDataStore(Config.DataStoreKey)

------------------------------------------------------------------------
-- Remote events
------------------------------------------------------------------------

local remotes = Instance.new("Folder")
remotes.Name = "BulletinRemotes"
remotes.Parent = ReplicatedStorage

local createNoteEvent = Instance.new("RemoteEvent")
createNoteEvent.Name = "CreateNote"
createNoteEvent.Parent = remotes

local updateNoteEvent = Instance.new("RemoteEvent")
updateNoteEvent.Name = "UpdateNote"
updateNoteEvent.Parent = remotes

local deleteNoteEvent = Instance.new("RemoteEvent")
deleteNoteEvent.Name = "DeleteNote"
deleteNoteEvent.Parent = remotes

local createFolderEvent = Instance.new("RemoteEvent")
createFolderEvent.Name = "CreateFolder"
createFolderEvent.Parent = remotes

local deleteFolderEvent = Instance.new("RemoteEvent")
deleteFolderEvent.Name = "DeleteFolder"
deleteFolderEvent.Parent = remotes

local toggleVisibilityEvent = Instance.new("RemoteEvent")
toggleVisibilityEvent.Name = "ToggleVisibility"
toggleVisibilityEvent.Parent = remotes

local requestDataEvent = Instance.new("RemoteFunction")
requestDataEvent.Name = "RequestData"
requestDataEvent.Parent = remotes

local readNoteEvent = Instance.new("RemoteFunction")
readNoteEvent.Name = "ReadNote"
readNoteEvent.Parent = remotes

local noteUpdatedEvent = Instance.new("RemoteEvent")
noteUpdatedEvent.Name = "NoteUpdated"
noteUpdatedEvent.Parent = remotes

------------------------------------------------------------------------
-- Player data cache
------------------------------------------------------------------------

local playerDataCache: { [number]: any } = {}  -- userId -> PlayerData
local noteModels: { [string]: Model } = {}     -- noteId -> Model
local roomModels: { [string]: Model } = {}     -- folderId -> Model
local playerSlots: { [number]: number } = {}   -- userId -> slot (for room grid offset)
local nextPlayerSlot = 0

------------------------------------------------------------------------
-- Notes folder in workspace
------------------------------------------------------------------------

local notesFolder = Instance.new("Folder")
notesFolder.Name = "BulletinNotes"
notesFolder.Parent = workspace

------------------------------------------------------------------------
-- Build the lobby
------------------------------------------------------------------------

NoteManager.buildLobby()

------------------------------------------------------------------------
-- Text filtering
------------------------------------------------------------------------

-- Roblox removes games that show unfiltered text of one player to others:
-- https://create.roblox.com/docs/ui/text-filtering
-- The saves keep what was written, and everybody sees the filtered version.
local filteredTexts: { [number]: { [string]: string } } = {}  -- userId -> written -> filtered

local beingFiltered: { [any]: { [string]: boolean } } = setmetatable({}, { __mode = "k" }) :: any  -- the table of a player's filtered texts -> written

-- Asks Roblox once per text. Yields, and the writer has to be in the game.
local function filterText(player: Player, text: string)
    local known = filteredTexts[player.UserId]
    if not known or text == "" or known[text] then return end

    -- Already on its way? Then its answer is good for this one too
    local busy = beingFiltered[known] or {}
    beingFiltered[known] = busy
    if busy[text] then
        while busy[text] do task.wait(0.1) end
        return
    end

    busy[text] = true
    local ok, result = pcall(function()
        return TextService:FilterStringAsync(text, player.UserId):GetNonChatStringForBroadcastAsync()
    end)
    busy[text] = nil
    if ok then
        known[text] = result
    else
        warn("[Bulletin] Failed to filter a text of " .. player.Name .. ": " .. tostring(result))
    end
end

-- Roblox only filters so many texts for the whole game. A client that sends them by the hundreds
-- must not use up what the others need, so every player has a budget that fills up again
local filterBudgets: { [number]: { left: number, at: number } } = {}

local function mayFilter(player: Player, ...: string?): boolean
    local known = filteredTexts[player.UserId]
    if not known then return false end
    local budget = filterBudgets[player.UserId] or { left = Config.FilterBurst, at = os.clock() }
    filterBudgets[player.UserId] = budget
    local now = os.clock()
    budget.left = math.min(Config.FilterBurst, budget.left + (now - budget.at) * Config.FiltersPerSecond)
    budget.at = now

    local cost = 0
    for i = 1, select("#", ...) do
        local text = select(i, ...)
        if text and text ~= "" and not known[text] then cost += 1 end
    end
    cost = math.max(cost, 1)  -- building a sign again is work too
    if cost > budget.left then return false end
    budget.left -= cost
    return true
end

-- What everybody may see. A text that couldn't be filtered stays hidden.
local function visibleText(userId: number, text: string): string
    if text == "" then return "" end
    local known = filteredTexts[userId]
    return known and known[text] or Config.HiddenText
end

-- Cuts a text without leaving half a character, which couldn't be saved
local function cutText(text: string, most: number): string
    text = string.sub(text, 1, most)
    local length, broken = utf8.len(text)
    return if length then text else string.sub(text, 1, broken - 1)
end

-- Filtering can finish in another order than it started. This gives each edit of a text a number,
-- and tells afterwards whether it is still the newest one
local editNumbers: { [any]: { [string]: number } } = setmetatable({}, { __mode = "k" }) :: any

local function startEdit(target, field: string): () -> boolean
    local numbers = editNumbers[target] or {}
    editNumbers[target] = numbers
    local number = (numbers[field] or 0) + 1
    numbers[field] = number
    return function()
        return numbers[field] == number
    end
end

------------------------------------------------------------------------
-- Data persistence
------------------------------------------------------------------------

-- Stand-ins for saves that couldn't be read. Their players play with those, and they never replace the real ones
local unreadableSaves: { [any]: boolean } = setmetatable({}, { __mode = "k" }) :: any

local function loadPlayerData(player: Player): any
    local key = "player_" .. tostring(player.UserId)
    local success, data
    for attempt = 1, 3 do
        success, data = pcall(function()
            return bulletinStore:GetAsync(key)
        end)
        if success or attempt == 3 then break end
        task.wait(2 ^ attempt)
    end

    if success and data == nil then
        return NoteManager.newPlayerData()  -- somebody new
    end
    local parsed = if success then NoteManager.deserialize(data) else nil
    if parsed then return parsed end

    warn("[Bulletin] Failed to load data for " .. player.Name .. ", so nothing gets saved this time: " .. tostring(data))
    local standIn = NoteManager.newPlayerData()
    unreadableSaves[standIn] = true
    return standIn
end

local function savePlayerData(player: Player)
    local data = playerDataCache[player.UserId]
    if not data or unreadableSaves[data] then return end

    local key = "player_" .. tostring(player.UserId)
    local ok, err = pcall(function()
        bulletinStore:SetAsync(key, NoteManager.serialize(data))
    end)
    if not ok then
        warn("[Bulletin] Failed to save data for " .. player.Name .. ": " .. tostring(err))
    end
end

------------------------------------------------------------------------
-- Rebuild all physical notes for a player
------------------------------------------------------------------------

-- The title for everybody. Only the writer gets to know what a private note says
local function publicTitle(note): string
    return if note.isPublic then visibleText(note.authorId, note.title) else Config.PrivateNoteTitle
end

local function buildNote(note)
    if noteModels[note.id] then
        noteModels[note.id]:Destroy()
    end
    local shown = table.clone(note)
    -- What stands on the sign reaches every client, so a private text can't be there at all
    shown.title = publicTitle(note)
    shown.body = if note.isPublic then visibleText(note.authorId, note.body) else ""
    noteModels[note.id] = NoteManager.buildNoteModel(shown, notesFolder)
end

local function rebuildPlayerNotes(player: Player)
    local data = playerDataCache[player.UserId]
    if not data then return end

    for _, note in data.notes do
        buildNote(note)
    end
end

------------------------------------------------------------------------
-- Rebuild rooms for a player
------------------------------------------------------------------------

local function buildRoom(player: Player, folder, index: number)
    local shown = table.clone(folder)
    shown.name = visibleText(player.UserId, folder.name)
    roomModels[folder.id] = NoteManager.buildRoom(shown, index, playerSlots[player.UserId] or 0)
end

local function rebuildPlayerRooms(player: Player)
    local data = playerDataCache[player.UserId]
    if not data then return end

    -- Remove old rooms
    for _, folder in data.folders do
        if roomModels[folder.id] then
            roomModels[folder.id]:Destroy()
            roomModels[folder.id] = nil
        end
    end

    -- Rebuild with player-specific slot to avoid room overlap between players
    for i, folder in data.folders do
        buildRoom(player, folder, i)
    end
end

------------------------------------------------------------------------
-- Player lifecycle
------------------------------------------------------------------------

local function onPlayerAdded(player: Player)
    local data = loadPlayerData(player)
    if not player.Parent then return end  -- left while it was loading
    filteredTexts[player.UserId] = {}
    playerDataCache[player.UserId] = data

    -- Assign a unique grid slot so this player's rooms don't overlap others
    nextPlayerSlot += 1
    playerSlots[player.UserId] = nextPlayerSlot

    -- Build rooms and notes. Filtering takes a moment, so each note appears when its text is ready
    for _, folder in table.clone(data.folders) do
        filterText(player, folder.name)
    end
    if playerDataCache[player.UserId] ~= data then return end  -- left in the meantime
    rebuildPlayerRooms(player)
    for _, note in table.clone(data.notes) do
        filterText(player, note.title)
        filterText(player, note.body)
        if playerDataCache[player.UserId] ~= data then return end
        if table.find(data.notes, note) then
            buildNote(note)
        end
    end
end

local function onPlayerRemoving(player: Player)
    savePlayerData(player)

    -- Clean up models
    local data = playerDataCache[player.UserId]
    if data then
        for _, note in data.notes do
            if noteModels[note.id] then
                noteModels[note.id]:Destroy()
                noteModels[note.id] = nil
            end
        end
        for _, folder in data.folders do
            if roomModels[folder.id] then
                roomModels[folder.id]:Destroy()
                roomModels[folder.id] = nil
            end
        end
    end

    playerDataCache[player.UserId] = nil
    filteredTexts[player.UserId] = nil
    filterBudgets[player.UserId] = nil
    playerSlots[player.UserId] = nil
end

Players.PlayerAdded:Connect(onPlayerAdded)
Players.PlayerRemoving:Connect(onPlayerRemoving)

for _, player in Players:GetPlayers() do
    task.spawn(onPlayerAdded, player)
end

-- Periodic auto-save
task.spawn(function()
    while true do
        task.wait(120)
        for _, player in Players:GetPlayers() do
            task.spawn(savePlayerData, player)
        end
    end
end)

------------------------------------------------------------------------
-- Remote handlers
------------------------------------------------------------------------

-- Create a new note
createNoteEvent.OnServerEvent:Connect(function(player, title, body, folderId, posX, posY, posZ, normX, normY, normZ)
    local data = playerDataCache[player.UserId]
    if not data then return end
    if #data.notes >= Config.MaxNotesPerPlayer then return end

    -- Validate strings
    if type(title) ~= "string" then return end
    if type(body) ~= "string" then return end
    title = cutText(title, 100)
    body = cutText(body, 2000)

    -- Validate position and normal are numbers
    if type(posX) ~= "number" or type(posY) ~= "number" or type(posZ) ~= "number" then return end
    if type(normX) ~= "number" or type(normY) ~= "number" or type(normZ) ~= "number" then return end

    if not mayFilter(player, title, body) then return end
    filterText(player, title)
    filterText(player, body)
    -- A lot can happen while Roblox filters
    if playerDataCache[player.UserId] ~= data or #data.notes >= Config.MaxNotesPerPlayer then return end

    local note = {
        id = NoteManager.generateId(),
        title = title,
        body = body,
        folderId = if type(folderId) == "string" and folderId ~= "" then folderId else nil,
        isPublic = Config.PublicByDefault,
        authorId = player.UserId,
        authorName = player.Name,
        position = { x = posX, y = posY, z = posZ },
        normal = { x = normX, y = normY, z = normZ },
        created = os.time(),
        modified = os.time(),
    }

    table.insert(data.notes, note)

    buildNote(note)

    -- Notify all clients
    noteUpdatedEvent:FireAllClients("created", player.Name, note.id, publicTitle(note))
end)

-- Update an existing note
updateNoteEvent.OnServerEvent:Connect(function(player, noteId, newTitle, newBody)
    local data = playerDataCache[player.UserId]
    if not data then return end
    local target
    for _, note in data.notes do
        if note.id == noteId and note.authorId == player.UserId then target = note end
    end
    if not target then return end

    newTitle = if type(newTitle) == "string" then cutText(newTitle, 100) else nil
    newBody = if type(newBody) == "string" then cutText(newBody, 2000) else nil
    if not mayFilter(player, newTitle, newBody) then return end
    local newestTitle = newTitle and startEdit(target, "title")
    local newestBody = newBody and startEdit(target, "body")
    if newTitle then filterText(player, newTitle) end
    if newBody then filterText(player, newBody) end
    -- Gone in the meantime?
    if playerDataCache[player.UserId] ~= data or not table.find(data.notes, target) then return end

    if newestTitle and newestTitle() then target.title = newTitle end
    if newestBody and newestBody() then target.body = newBody end
    target.modified = os.time()
    buildNote(target)

    noteUpdatedEvent:FireAllClients("updated", player.Name, noteId, publicTitle(target))
end)

-- Delete a note
deleteNoteEvent.OnServerEvent:Connect(function(player, noteId)
    local data = playerDataCache[player.UserId]
    if not data then return end

    for i, note in data.notes do
        if note.id == noteId and note.authorId == player.UserId then
            table.remove(data.notes, i)
            if noteModels[noteId] then
                noteModels[noteId]:Destroy()
                noteModels[noteId] = nil
            end
            noteUpdatedEvent:FireAllClients("deleted", player.Name, noteId, "")
            break
        end
    end
end)

-- Toggle note public/private
toggleVisibilityEvent.OnServerEvent:Connect(function(player, noteId)
    local data = playerDataCache[player.UserId]
    if not data then return end

    for _, note in data.notes do
        if note.id == noteId and note.authorId == player.UserId then
            note.isPublic = not note.isPublic
            note.modified = os.time()

            buildNote(note)
            break
        end
    end
end)

-- Create a folder (room)
createFolderEvent.OnServerEvent:Connect(function(player, folderName, request)
    local data = playerDataCache[player.UserId]
    if not data then return end
    if #data.folders >= Config.MaxRooms then return end
    if type(folderName) ~= "string" then return end

    folderName = cutText(folderName, 30)
    if not mayFilter(player, folderName) then return end
    filterText(player, folderName)
    if playerDataCache[player.UserId] ~= data or #data.folders >= Config.MaxRooms then return end

    local folder = {
        id = NoteManager.generateId(),
        name = folderName,
        themeIndex = (#data.folders % #Config.RoomThemes) + 1,
    }
    table.insert(data.folders, folder)

    buildRoom(player, folder, #data.folders)

    noteUpdatedEvent:FireAllClients("folderCreated", player.Name, folder.id, visibleText(player.UserId, folderName),
        if type(request) == "number" then request else nil)
end)

-- Delete a folder (room) -- notes move to lobby (no folder)
deleteFolderEvent.OnServerEvent:Connect(function(player, folderId)
    local data = playerDataCache[player.UserId]
    if not data then return end
    if type(folderId) ~= "string" then return end

    -- Move notes out of this folder
    for _, note in data.notes do
        if note.folderId == folderId then
            note.folderId = nil
        end
    end

    -- Remove the folder
    for i, folder in data.folders do
        if folder.id == folderId then
            table.remove(data.folders, i)
            break
        end
    end

    -- Destroy the room
    if roomModels[folderId] then
        roomModels[folderId]:Destroy()
        roomModels[folderId] = nil
    end

    -- Rebuild notes (some moved)
    rebuildPlayerNotes(player)
end)

-- Request all data (client asks on join)
requestDataEvent.OnServerInvoke = function(player)
    while player.Parent and not playerDataCache[player.UserId] do
        task.wait(0.1)  -- the client can be faster than the DataStore
    end
    local data = playerDataCache[player.UserId]
    if not data then return nil end
    return NoteManager.serialize(data)
end

-- Read a specific note's full content
readNoteEvent.OnServerInvoke = function(player, noteId)
    -- Search all players' notes for this noteId
    for userId, data in playerDataCache do
        for _, note in data.notes do
            if note.id == noteId then
                -- Check visibility
                if note.isPublic or note.authorId == player.UserId then
                    return {
                        title = visibleText(userId, note.title),
                        body = visibleText(userId, note.body),
                        authorName = note.authorName,
                        isPublic = note.isPublic,
                        isOwner = (note.authorId == player.UserId),
                        created = note.created,
                        modified = note.modified,
                    }
                else
                    return { title = Config.PrivateNoteTitle, body = "This note is private.", authorName = note.authorName, isPublic = false, isOwner = false }
                end
            end
        end
    end
    return nil
end

------------------------------------------------------------------------
-- Game close: save all
------------------------------------------------------------------------

game:BindToClose(function()
    for _, player in Players:GetPlayers() do
        savePlayerData(player)
    end
end)

print("[BulletinBoard] Server initialized")
