-- Somebody whose save couldn't be read leaves and comes back
start()
failReads = 3
local ann = join(1, "Ann") run(1)
leave(ann) run(30)
failReads = 0
ann = join(1, "Ann") run(2)
send(ann, "CreateAssignment", "B", "Class", "Lab", "", "") run(2)
local calls = filterCalls
for i = 1, 20 do send(ann, "UpdateAssignment", "nothing", "abbreviation", "s" .. i) end
run(5)
check(filterCalls == calls, "editing nothing costs no filtering")
leave(ann) run(1)
check(store.planner_1 ~= nil, "it gets saved again")
