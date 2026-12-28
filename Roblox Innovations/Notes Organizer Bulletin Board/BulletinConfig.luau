--[[
    BulletinConfig.luau
    ModuleScript -- place in ReplicatedStorage

    Shared configuration for Notes Organizer Bulletin Board, and the
    Markdown that signs and the reading view both use.
]]

local Config = {}

-- Note display settings
Config.NotePartSize = Vector3.new(8, 6, 0.3)       -- Physical note frame size
Config.NoteFrameColor = Color3.fromRGB(45, 40, 35)  -- Dark wood-ish frame
Config.NoteSurfaceColor = Color3.fromRGB(250, 245, 230)  -- Paper-white surface
Config.NoteMaterial = Enum.Material.SmoothPlastic
Config.NoteFrameMaterial = Enum.Material.Wood

-- Text settings for SurfaceGui
Config.TitleTextSize = 28
Config.BodyTextSize = 18
Config.TitleColor = Color3.fromRGB(30, 30, 30)
Config.BodyColor = Color3.fromRGB(50, 50, 50)
Config.MaxBodyLength = 500  -- Characters; truncate on the physical note

-- Placement settings
Config.PlacementRange = 30       -- Max studs from player to place a note
Config.SnapToSurface = true      -- Snap notes to wall/floor surfaces
Config.PlacementOffset = 0.2     -- Studs offset from surface to avoid z-fighting

-- Room settings (folders = rooms)
Config.RoomSize = Vector3.new(60, 20, 60)   -- Interior dimensions of each room
Config.WallThickness = 1
Config.WallColor = Color3.fromRGB(55, 60, 70)
Config.FloorColor = Color3.fromRGB(35, 38, 45)
Config.CeilingColor = Color3.fromRGB(40, 42, 50)
Config.WallMaterial = Enum.Material.Concrete
Config.FloorMaterial = Enum.Material.SmoothPlastic

-- Room layout: rooms are arranged in a grid
Config.RoomSpacing = 80          -- Distance between room centers
Config.MaxRooms = 12             -- Max folders/rooms per player
Config.DoorWidth = 6
Config.DoorHeight = 10

-- Lobby (shared public space)
Config.LobbySize = Vector3.new(100, 24, 100)
Config.LobbyPosition = Vector3.new(0, 0, 0)

-- Lighting per room
Config.RoomLightColor = Color3.fromRGB(255, 245, 220)
Config.RoomLightBrightness = 1.2
Config.RoomLightRange = 40

-- DataStore keys
Config.DataStoreKey = "BulletinBoardData_v1"
Config.MaxNotesPerPlayer = 50

-- Texts one player can have filtered at once, and how fast that fills up again.
-- Nobody writes this fast by hand. It stops a cheating client from using up the whole game's share
Config.FilterBurst = 30
Config.FiltersPerSecond = 1

-- Note visibility
Config.HiddenText = "(hidden)"      -- Shown when Roblox can't filter a text
Config.PublicByDefault = true     -- New notes start as public
Config.PrivateNoteTransparency = 0.6  -- How faded private notes look
Config.PrivateNoteTitle = "Private Note"  -- What others see instead of the title

-- Interaction
Config.InteractionRange = 12     -- How close you need to be to read/edit a note
Config.ProximityPromptHoldTime = 0.3

-- Colors for folder/room themes (cycle through these)
Config.RoomThemes = {
    { accent = Color3.fromRGB(80, 120, 180), name = "Blue" },
    { accent = Color3.fromRGB(120, 180, 80), name = "Green" },
    { accent = Color3.fromRGB(180, 120, 80), name = "Amber" },
    { accent = Color3.fromRGB(160, 80, 160), name = "Purple" },
    { accent = Color3.fromRGB(80, 170, 170), name = "Teal" },
    { accent = Color3.fromRGB(200, 80, 80),  name = "Red" },
    { accent = Color3.fromRGB(180, 170, 80), name = "Gold" },
    { accent = Color3.fromRGB(100, 100, 140), name = "Slate" },
}

-- Spawn
Config.SpawnPosition = Vector3.new(0, 5, 0)

------------------------------------------------------------------------
-- Markdown, turned into the rich text that Roblox labels understand
------------------------------------------------------------------------

-- What each marker turns into. The longer ones come first, so ** isn't read as two *
local MARKERS = {
    { "**", "<b>", "</b>" }, { "__", "<b>", "</b>" }, { "~~", "<s>", "</s>" },
    { "*", "<i>", "</i>" }, { "_", "<i>", "</i>" },
}

-- Markers only count at the edges of words. Roblox's filter reads the text with the markers in it,
-- so b**ad**word must never lose them and turn into a word that the filter didn't see
local function isEdge(char: string, blocked: string): boolean
    return char == "" or not (string.find(char, "[%w\128-\255*_~`]") or string.find(blocked, char, 1, true))
end

local function inline(text: string): string
    local i = 1
    while i <= #text do
        local before = if i > 1 then string.sub(text, i - 1, i - 1) else ""
        if isEdge(before, ")") then
            -- `code` keeps everything in it as it is
            local code, afterCode = string.match(text, "^`([^`]+)`()", i)
            if code and isEdge(string.sub(text, afterCode, afterCode), "[") then
                return string.sub(text, 1, i - 1) .. '<font face="RobotoMono">' .. code .. "</font>" .. inline(string.sub(text, afterCode))
            end

            -- [text](address): Roblox has no links to other places, so only the text shows
            local label, afterLink = string.match(text, "^%[([^%[%]]+)%]%([^()%s]+%)()", i)
            if label and isEdge(string.sub(text, afterLink, afterLink), "[") then
                return string.sub(text, 1, i - 1) .. "<u>" .. inline(label) .. "</u>" .. inline(string.sub(text, afterLink))
            end

            for _, marker in MARKERS do
                local sign, open, close = marker[1], marker[2], marker[3]
                local first = i + #sign
                if string.sub(text, i, first - 1) == sign and string.find(text, "^%S", first) then
                    local at = first + 1
                    while true do
                        local stop = string.find(text, sign, at, true)
                        if not stop then break end
                        local after = stop + #sign
                        if isEdge(string.sub(text, after, after), "[") and string.find(text, "^%S", stop - 1) then
                            return string.sub(text, 1, i - 1) .. open .. inline(string.sub(text, first, stop - 1)) .. close .. inline(string.sub(text, after))
                        end
                        at = stop + 1
                    end
                end
            end
        end
        i += 1
    end
    return text
end

-- size is the label's normal text size. Headings are bigger than that
function Config.markdown(text: string, size: number): string
    -- What the writer typed is never a tag
    text = string.gsub(string.gsub(string.gsub(text, "&", "&amp;"), "<", "&lt;"), ">", "&gt;")

    local lines, inCode = {}, false
    for _, line in string.split(text, "\n") do
        if string.find(line, "^%s*```") then
            inCode = not inCode
            continue
        end
        if inCode then
            table.insert(lines, '<font face="RobotoMono">' .. line .. "</font>")
            continue
        end

        local hashes, heading = string.match(line, "^(#+)%s+(.+)$")
        local indent, item = string.match(line, "^(%s*)[-*+]%s+(.+)$")
        local quote = string.match(line, "^&gt;%s?(.*)$")
        if hashes and #hashes <= 6 then
            local bigger = math.max(10 - #hashes * 2, 2)
            table.insert(lines, `<font size="{size + bigger}"><b>{inline(heading)}</b></font>`)
        elseif string.find(line, "^%s*%-%-%-+%s*$") or string.find(line, "^%s*%*%*%*+%s*$") then
            table.insert(lines, string.rep("\u{2500}", 16))
        elseif item then
            local box, rest = string.match(item, "^%[([ xX])%]%s+(.+)$")
            local bullet = if not box then "\u{2022} " elseif box == " " then "\u{2610} " else "\u{2611} "
            table.insert(lines, indent .. bullet .. inline(rest or item))
        elseif quote then
            table.insert(lines, "\u{2502} <i>" .. inline(quote) .. "</i>")
        else
            table.insert(lines, inline(line))
        end
    end
    return table.concat(lines, "\n")
end

-- The text on a sign: cut off if it's long, but never in the middle of a character
function Config.signText(body: string): string
    if #body > Config.MaxBodyLength then
        local stop = Config.MaxBodyLength
        while stop > 0 and string.find(string.sub(body, stop + 1, stop + 1), "[\128-\191]") do
            stop -= 1
        end
        body = string.sub(body, 1, stop) .. "..."
    end
    return Config.markdown(body, Config.BodyTextSize)
end

return Config
