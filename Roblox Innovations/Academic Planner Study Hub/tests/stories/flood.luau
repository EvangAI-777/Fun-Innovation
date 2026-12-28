-- One cheating client can't use up the text filter for everybody
start()
local ann = join(1, "Ann") run(60)
local calls = filterCalls
for i = 1, 45 do send(ann, "CreateAssignment", "B" .. i, "Class", "Lab", "", "") end
run(5)
check(filterCalls - calls <= 30, "45 at once: " .. filterCalls - calls .. " texts filtered")
check(sees("B1"), "the first is there")
local id = attribute("AssignmentId")
calls = filterCalls
for i = 1, 200 do send(ann, "UpdateAssignment", id, "abbreviation", "n" .. i) end
run(5)
check(filterCalls - calls <= 30, "200 edits: " .. filterCalls - calls .. " texts filtered") run(30)
send(ann, "UpdateAssignment", id, "abbreviation", "calm") run(2)
check(sees("calm"), "a calm edit works")
