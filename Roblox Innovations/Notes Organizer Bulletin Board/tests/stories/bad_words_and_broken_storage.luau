-- Nobody sees unfiltered text, and a save survives a storage that doesn't answer
start()
local ann = join(1, "Ann") run(1)
send(ann, "CreateNote", "Hi badword", "my body badword", "", 1, 2, 3, 0, 0, 1) run(1)
send(ann, "CreateFolder", "badword room") run(1)
check(not sees("badword"), "nobody sees the bad word on notes and doors")
check(sees("Hi "), "the note is there")
check(not told("badword"), "nor in the feed")
local id = attribute("NoteId")
local bob = join(2, "Bob")
local read = ask(bob, "ReadNote", id)
check(read and not string.find(read.body, "badword"), "nor when reading it")

send(ann, "UpdateNote", id, nil, string.rep("a", 1999) .. "å") run(1)
leave(ann) run(1)
check(store.player_1 ~= nil, "a long text that ends in a special character gets saved")

ann = join(1, "Ann") run(10)
check(sees("Hi ") and not sees("badword"), "the note comes back, still filtered")

filterFails = true
leave(ann)
ann = join(1, "Ann") run(20)
check(not sees("Hi "), "hidden while the filter is down")
filterFails = false
leave(ann)

failReads = 1
ann = join(1, "Ann") run(20)
check(sees("Hi "), "one failed read is no problem")
leave(ann)

local before = store.player_1
failReads = 9
ann = join(1, "Ann") run(200)
failReads = 0
leave(ann) run(1)
check(store.player_1 == before, "a save that can't be read is never replaced")
ann = join(1, "Ann") run(20)
check(sees("Hi "), "and everything is still there afterwards")

check(ask(join(3, "Cid"), "RequestData") ~= nil, "asking for data right after joining works")
leave(join(4, "Dee")) run(5)
