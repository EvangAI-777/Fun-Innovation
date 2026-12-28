-- One cheating client can't use up the text filter for everybody
start()
local ann, bob = join(1, "Ann"), join(2, "Bob") run(60)
local calls = filterCalls
for i = 1, 40 do send(ann, "CreateNote", "t" .. i, "b" .. i, "", 1, 2, 3, 0, 0, 1) end
run(5)
check(filterCalls - calls <= 30, "40 notes at once: " .. filterCalls - calls .. " texts filtered")
check(sees("t1"), "the first ones are there")
send(bob, "CreateNote", "Bobs", "own", "", 1, 2, 3, 0, 0, 1) run(1)
check(sees("Bobs"), "somebody else notices nothing") run(10)
send(ann, "CreateNote", "later", "on", "", 1, 2, 3, 0, 0, 1) run(1)
check(sees("later"), "and the budget fills up again") run(60)
local id = attribute("NoteId")
calls = filterCalls
for i = 1, 200 do
	send(ann, "UpdateNote", id, "e" .. i, nil)
	send(ann, "CreateFolder", "r" .. i, i)
end
run(5)
check(filterCalls - calls <= 30, "200 edits and rooms: " .. filterCalls - calls .. " texts filtered")
