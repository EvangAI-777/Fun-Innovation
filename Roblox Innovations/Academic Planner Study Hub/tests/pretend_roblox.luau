-- A pretend Roblox: enough of it to run the real scripts of a game without Roblox Studio.
-- Time only moves when a story says so, storage and the text filter can fail on purpose, and whatever this
-- file doesn't know answers with something harmless. It can't draw, and it doesn't replace playing the game.
-- pretend_roblox.py puts the game's scripts in SOURCES and a story below this file.

-- Time and threads ------------------------------------------------------------------------------------------
local now, waiting = 0, {}
os = setmetatable({ clock = function() return now end }, { __index = os })

local function resume(thread, ...)
	local ok, problem = coroutine.resume(thread, ...)
	if not ok then
		error("IN THE GAME: " .. tostring(problem) .. "\n" .. debug.traceback(thread))
	end
end

task = {}
function task.wait(seconds)
	table.insert(waiting, { at = now + (seconds or 0.03), thread = coroutine.running() })
	coroutine.yield()
	return seconds
end
function task.spawn(f, ...)
	local thread = if type(f) == "thread" then f else coroutine.create(f)
	resume(thread, ...)
	return thread
end
function task.delay(seconds, f, ...)
	local arguments = { ... }
	return task.spawn(function()
		task.wait(seconds)
		f(table.unpack(arguments))
	end)
end
task.defer = task.spawn
task.cancel = function() end

-- Let this many seconds pass
function run(seconds)
	local stop = now + seconds
	while true do
		local first
		for i, entry in waiting do
			if entry.at <= stop and (not first or entry.at < waiting[first].at) then first = i end
		end
		if not first then break end
		local entry = table.remove(waiting, first)
		now = math.max(now, entry.at)
		resume(entry.thread)
	end
	now = stop
end

-- Values ----------------------------------------------------------------------------------------------------
-- "Anything" can be called, indexed and calculated with, and stays anything
local Anything = {}
local function anything(x, y, z)
	return setmetatable({ X = x or 1, Y = y or 1, Z = z or 1 }, Anything)
end
Anything.__index = function(_, name) return if #name == 1 then 1 else anything() end
Anything.__call = function() return anything() end
Anything.__concat = function() return "anything" end
for _, sum in { "__add", "__sub", "__mul", "__div", "__unm" } do
	Anything[sum] = function() return anything() end
end
local library = setmetatable({ new = anything }, { __index = function() return anything end })
Color3, UDim2, UDim, Vector2, NumberRange, NumberSequence, ColorSequence = library, library, library, library, library, library, library
NumberSequenceKeypoint, ColorSequenceKeypoint, BrickColor, TweenInfo = library, library, library, library
Enum = anything()

Random = { new = function()
	return {
		NextInteger = function(_, from, to) return math.random(from, to) end,
		NextNumber = function(_, from, to) return (from or 0) + math.random() * ((to or 1) - (from or 0)) end,
	}
end }

-- Places are real, because the games calculate with them
local Vector = {}
local function vector(x, y, z) return setmetatable({ X = x or 0, Y = y or 0, Z = z or 0 }, Vector) end
Vector.__index = function(v, name)
	if name == "Magnitude" then return math.sqrt(v.X ^ 2 + v.Y ^ 2 + v.Z ^ 2) end
	if name == "Unit" then return v / v.Magnitude end
	return nil
end
Vector.__add = function(a, b) return vector(a.X + b.X, a.Y + b.Y, a.Z + b.Z) end
Vector.__sub = function(a, b) return vector(a.X - b.X, a.Y - b.Y, a.Z - b.Z) end
Vector.__unm = function(a) return vector(-a.X, -a.Y, -a.Z) end
Vector.__div = function(a, b) return vector(a.X / b, a.Y / b, a.Z / b) end
Vector.__mul = function(a, b)
	if type(a) == "number" then a, b = b, a end
	if type(b) == "number" then return vector(a.X * b, a.Y * b, a.Z * b) end
	return vector(a.X * b.X, a.Y * b.Y, a.Z * b.Z)
end
Vector3 = { new = vector, zero = vector(), one = vector(1, 1, 1) }

-- Only the place of a CFrame counts, it never turns
local Frame = { __mul = function(a) return a end }
Frame.__index = { VectorToObjectSpace = function(_, v) return v end }
local function frame(position) return setmetatable({ Position = position }, Frame) end
Frame.__add = function(a, v) return frame(a.Position + v) end
CFrame = {
	new = function(x, y, z) return frame(if type(x) == "table" then x else vector(x, y, z)) end,
	Angles = function() return frame(vector()) end,
	lookAt = frame,
}

-- Instances -------------------------------------------------------------------------------------------------
local SIGNALS = {}
for _, name in { "OnServerEvent", "OnClientEvent", "Changed", "Triggered", "Touched", "CharacterAdded", "Heartbeat",
	"PlayerAdded", "PlayerRemoving", "MouseButton1Click", "DescendantAdded" } do SIGNALS[name] = true end

local function signal()
	local listeners = {}
	return {
		Connect = function(_, f)
			table.insert(listeners, f)
			return { Disconnect = function()
				local i = table.find(listeners, f)
				if i then table.remove(listeners, i) end
			end }
		end,
		Fire = function(_, ...)
			for _, f in table.clone(listeners) do task.spawn(f, ...) end
		end,
	}
end

local services, players = {}, nil
local Object, methods, made = {}, {}, {}
local function new(class)
	local object = setmetatable({ _own = { ClassName = class, Name = class }, _children = {}, _attributes = {}, _signals = {} }, Object)
	table.insert(made, object)
	return object
end
Instance = { new = function(class, parent)
	local object = new(class)
	if parent then object.Parent = parent end
	return object
end }

Object.__index = function(object, name)
	if methods[name] then return methods[name] end
	local own = rawget(object, "_own")
	if own[name] ~= nil then return own[name] end
	for _, child in rawget(object, "_children") do
		if child._own.Name == name then return child end
	end
	if name == "Parent" or name == "PrimaryPart" then return nil end
	if name == "CFrame" and own.Position then return frame(own.Position) end
	if SIGNALS[name] then
		local signals = rawget(object, "_signals")
		signals[name] = signals[name] or signal()
		return signals[name]
	end
	return anything()
end

Object.__newindex = function(object, name, value)
	local own = object._own
	if name == "CFrame" and type(value) == "table" and rawget(value, "Position") then own.Position = value.Position return end
	if name ~= "Parent" then own[name] = value return end
	if own.Parent and own.Parent ~= value then
		local i = table.find(own.Parent._children, object)
		if i then table.remove(own.Parent._children, i) end
	end
	own.Parent = value
	if not value then return end
	table.insert(value._children, object)
	local top = value
	while top and top ~= services.Workspace do top = top._own.Parent end
	if top then
		services.Workspace.DescendantAdded:Fire(object)
		for _, part in object:GetDescendants() do services.Workspace.DescendantAdded:Fire(part) end
	end
end

function methods:Destroy()
	self.Parent = nil
	self._own.gone = true
	for _, child in table.clone(self._children) do child:Destroy() end
end
function methods:SetAttribute(name, value) self._attributes[name] = value end
function methods:GetAttribute(name) return self._attributes[name] end
function methods:FindFirstChild(name)
	for _, child in self._children do if child._own.Name == name then return child end end
	return nil
end
function methods:WaitForChild(name) return self:FindFirstChild(name) or error(self.Name .. " has no " .. name) end
function methods:FindFirstChildOfClass(class)
	for _, child in self._children do if child._own.ClassName == class then return child end end
	return nil
end
function methods:GetChildren() return table.clone(self._children) end
function methods:GetDescendants()
	local found = {}
	local function look(object)
		for _, child in object._children do table.insert(found, child) look(child) end
	end
	look(self)
	return found
end
function methods:IsA(class)
	return self._own.ClassName == class or class == "BasePart" and self._own.ClassName == "Part"
end
function methods:GetMouse() return new("Mouse") end

-- What the server and the clients tell each other. `mail` keeps it: { remote, player or "all", ... }
mail = {}
function methods:FireClient(player, ...)
	table.insert(mail, { self.Name, player, ... })
	if players._own.LocalPlayer == player then self.OnClientEvent:Fire(...) end
end
function methods:FireAllClients(...)
	table.insert(mail, { self.Name, "all", ... })
	self.OnClientEvent:Fire(...)
end
function methods:FireServer(...) self.OnServerEvent:Fire(players.LocalPlayer, ...) end
function methods:InvokeServer(...) return self.OnServerInvoke(players.LocalPlayer, ...) end

-- Services --------------------------------------------------------------------------------------------------
local function copy(value)
	if type(value) ~= "table" then return value end
	local result = {}
	for key, inner in value do result[key] = copy(inner) end
	return result
end

-- What is saved, and how many of the next reads fail
store, failReads = {}, 0
services.DataStoreService = { GetDataStore = function()
	return {
		GetAsync = function(_, key)
			task.wait(0.2)
			if failReads > 0 then failReads -= 1 error("storage is down") end
			return copy(store[key])
		end,
		SetAsync = function(_, key, value) store[key] = copy(value) end,
	}
end }

-- Refuses text that was cut in the middle of a character, like the real one
local packed = {}
local function checkText(value)
	if type(value) == "string" then assert(utf8.len(value), "Can't convert to JSON") end
	if type(value) == "table" then for _, inner in value do checkText(inner) end end
end
services.HttpService = {
	JSONEncode = function(_, value)
		checkText(value)
		table.insert(packed, copy(value))
		return "json" .. #packed
	end,
	JSONDecode = function(_, text) return copy(packed[tonumber(string.match(text, "%d+"))] or error("no JSON")) end,
}

-- Replaces "badword". filterFails takes it down, and filterWait(text) says how long it thinks
online, filterCalls, filterFails, filterWait = {}, 0, false, nil
services.TextService = { FilterStringAsync = function(_, text, userId)
	filterCalls += 1
	assert(online[userId], "the writer isn't online")
	task.wait(if filterWait then filterWait(text) else 0.1)
	if filterFails then error("the filter is down") end
	return { GetNonChatStringForBroadcastAsync = function() return (string.gsub(text, "badword", "#######")) end }
end }

tweens = 0
services.TweenService = { Create = function(_, object, _, goal)
	return { Play = function()
		tweens += 1
		for name, value in goal do object[name] = value end
	end }
end }

for _, name in { "ReplicatedStorage", "ServerStorage", "Workspace", "Lighting", "RunService", "Players" } do services[name] = new(name) end
services.RunService._own.IsStudio = function() return false end
players = services.Players
players._own.GetPlayers = function()
	local list = {}
	for _, player in online do table.insert(list, player) end
	return list
end
players._own.GetPlayerByUserId = function(_, id) return online[id] end
players._own.GetPlayerFromCharacter = function(_, character)
	for _, player in online do if player._own.Character == character then return player end end
	return nil
end
workspace = services.Workspace
game = setmetatable({
	GetService = function(_, name)
		services[name] = services[name] or new(name)
		return services[name]
	end,
	BindToClose = function() end,
}, { __index = function() return anything() end })

local loaded = {}
local function script(name) return assert(loadstring(SOURCES[name], name)) end
function require(module)
	if not loaded[module] then loaded[module] = script(module.Name)() end
	return loaded[module]
end
warnings = {}
warn = function(...)
	local words = {}
	for _, word in { ... } do table.insert(words, tostring(word)) end
	table.insert(warnings, table.concat(words, " "))
end
local say = print
print = function() end

-- For the stories -------------------------------------------------------------------------------------------
-- Start the server script, with the config and the shared module where SETUP.md puts them
function start()
	for name, place in { [CONFIG] = "ReplicatedStorage", [MODULE] = MODULE_PLACE } do
		local module = new("ModuleScript")
		module.Name = name
		module.Parent = services[place]
	end
	task.spawn(script(SERVER))
end
function config() return require(services.ReplicatedStorage[CONFIG]) end
function module() return require(services[MODULE_PLACE][MODULE]) end

function join(id, name)
	local player = new("Player")
	player.Name, player.DisplayName, player.UserId, player.Parent = name, name, id, players
	online[id] = player
	players.PlayerAdded:Fire(player)
	return player
end
function leave(player)
	players.PlayerRemoving:Fire(player)
	online[player.UserId] = nil
	player.Parent = nil
end
-- Give the player a body to walk around with
function body(player)
	local character = new("Model")
	character.Name = "Character"
	for _, name in { "HumanoidRootPart", "Head" } do
		local part = new("Part")
		part.Name, part.Position, part.Transparency = name, vector(0, 5, 0), 0
		part.AssemblyLinearVelocity, part.Parent = vector(), character
	end
	local humanoid = new("Humanoid")
	humanoid.WalkSpeed, humanoid.JumpPower, humanoid.Jump, humanoid.Parent = 16, 50, false, character
	player._own.Character = character
	player.CharacterAdded:Fire(character)
	return character
end
-- Run the client script on this player's screen
function client(player)
	players._own.LocalPlayer = player
	local screen = new("PlayerGui")
	screen.Name, screen.Parent = "PlayerGui", player
	task.spawn(script(CLIENT))
end
-- Let time pass with the game's heartbeat going
function beat(seconds, step)
	step = step or 0.1
	for _ = 1, math.floor(seconds / step + 0.5) do
		run(step)
		services.RunService.Heartbeat:Fire(step)
	end
end

function remote(name)
	for _, object in made do
		local class = object._own.ClassName
		if object._own.Name == name and (class == "RemoteEvent" or class == "RemoteFunction") then return object end
	end
	error("no remote called " .. name)
end
-- What a client would send, and what it would ask
function send(player, name, ...) remote(name).OnServerEvent:Fire(player, ...) end
function ask(player, name, ...)
	local arguments, answer = { ... }, nil
	task.spawn(function() answer = remote(name).OnServerInvoke(player, table.unpack(arguments)) end)
	run(2)
	return answer
end

function find(name)
	for _, object in made do if object._own.Name == name and not object._own.gone then return object end end
	return nil
end
function attribute(name)
	local value
	for _, object in workspace:GetDescendants() do value = object:GetAttribute(name) or value end
	return value
end
-- Is this written anywhere in the world?
function sees(text)
	for _, object in workspace:GetDescendants() do
		for _, name in { "Text", "ObjectText" } do
			local written = object._own[name]
			if type(written) == "string" and string.find(written, text, 1, true) then return true end
		end
	end
	return false
end
function last(name, player)
	for i = #mail, 1, -1 do if mail[i][1] == name and mail[i][2] == player then return mail[i] end end
	return nil
end
function told(text)
	for _, letter in mail do
		for i = 3, #letter do
			if type(letter[i]) == "string" and string.find(letter[i], text, 1, true) then return true end
		end
	end
	return false
end

function check(ok, what) say((if ok then "ok " else "WRONG ") .. what) end
