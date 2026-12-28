-- The filter can answer in the wrong order, and the newest text still wins
start()
local ann = join(1, "Ann") run(1)
filterWait = function(text) return if text == "first" or text == "Slow" then 3 else 0.1 end
send(ann, "CreateNote", "Note", "body", "", 1, 2, 3, 0, 0, 1) run(1)
local id = attribute("NoteId")
send(ann, "UpdateNote", id, "first", nil)
send(ann, "UpdateNote", id, "second", nil) run(5)
check(sees("second") and not sees("first"), "the newest title stays")
send(ann, "UpdateNote", id, "first", nil)
send(ann, "UpdateNote", id, nil, "words") run(5)
check(sees("first") and sees("words"), "a title and a text at the same time both count")

mail = {}
send(ann, "CreateFolder", "Slow", 1)
send(ann, "CreateFolder", "Quick", 2) run(5)
local rooms = 0
for _, letter in mail do
	if letter[3] == "folderCreated" then
		rooms += 1
		check(letter[7] == (if letter[6] == "Slow" then 1 else 2), "room " .. letter[6] .. " has its own number")
	end
end
check(rooms == 2, "two rooms, two answers: " .. rooms)
