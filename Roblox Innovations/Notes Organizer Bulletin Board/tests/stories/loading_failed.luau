-- Somebody whose save couldn't be read leaves and comes back
start()
failReads = 3
local ann = join(1, "Ann") run(1)
leave(ann) run(30)
failReads = 0
ann = join(1, "Ann") run(2)
send(ann, "CreateNote", "Kept", "yes", "", 1, 2, 3, 0, 0, 1) run(1)
local bob = join(2, "Bob") run(1)
local id, calls = attribute("NoteId"), filterCalls
for i = 1, 20 do
	send(bob, "UpdateNote", id, "spam " .. i, "spam")
	send(bob, "UpdateNote", "nothing", "spam", "x" .. i)
end
run(5)
check(filterCalls == calls, "editing someone else's note costs no filtering")
check(sees("Kept"), "and changes nothing")
send(ann, "UpdateNote", id, "Edited", nil) run(1)
check(sees("Edited"), "the writer can edit")
send(ann, "UpdateNote", id, "Ghost", nil)
send(ann, "DeleteNote", id) run(1)
check(not sees("Ghost"), "deleting during an edit leaves no ghost")
send(ann, "CreateNote", "Kept 2", "yes", "", 1, 2, 3, 0, 0, 1) run(1)
leave(ann) run(1)
check(store.player_1 ~= nil, "it gets saved again")
