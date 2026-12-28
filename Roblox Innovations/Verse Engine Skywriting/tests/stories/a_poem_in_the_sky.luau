-- Every voice writes every form into the sky, and it rises, fades and is gone
math.randomseed(1)
start()
local Config = config()
local ann = join(1, "Ann") body(ann) run(1)
local function poems() return workspace.SkyPoems:GetChildren() end
for _, voice in Config.Voices do
	for _, form in Config.Forms do
		mail = {}
		send(ann, "RequestPoem", voice, form)
		local lines = last("PoemCreated", "all")[5]
		check(#lines > 0 and last("PoemCreated", "all")[4] == voice, voice .. " " .. form)
		for _, line in lines do
			if string.find(line, "[{}]") then check(false, "an unfilled word in: " .. line) end
			if line ~= "" and not sees(line) then check(false, "not in the sky: " .. line) end
		end
		if form == "haiku" then check(#lines == 3, "a haiku has three lines") end
		beat(Config.GenerationCooldown + 1)
		check(#poems() <= Config.MaxActivePoems, "never too many poems")
	end
end
beat(Config.FadeInDuration + Config.HoldDuration + Config.FadeOutDuration + 1)
check(#poems() == 0, "and the sky is empty again")

local unfilled = 0
for _ = 1, 500 do
	for _, form in Config.Forms do
		for _, line in module().generate(form).lines do if string.find(line, "[{}]") then unfilled += 1 end end
	end
end
check(unfilled == 0, "2,000 poems, and every blank has a word")

send(ann, "RequestPoem", "hopeful", "haiku")
send(ann, "RequestPoem", "hopeful", "haiku")
check(#poems() == 1, "one poem at a time")
local line = poems()[1]:GetChildren()[1]
local height = line.Position.Y beat(5)
check(line.Position.Y > height, "it drifts upward")
send(ann, "RequestPoem", "angry", "haiku")
send(ann, "RequestPoem", "hopeful", "novel")
send(ann, "RequestPoem", 7, nil) run(1)
check(#poems() == 1, "nonsense is ignored")
