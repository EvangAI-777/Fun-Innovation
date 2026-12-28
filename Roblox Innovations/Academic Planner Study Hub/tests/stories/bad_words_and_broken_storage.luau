-- Nobody sees unfiltered text, and a save survives a storage that doesn't answer
start()
local ann = join(1, "Ann") run(1)
send(ann, "CreateAssignment", "badword1", "Class", "Essay badword", "2/7/2027", "3:00 PM") run(2)
check(not sees("badword"), "nobody sees the bad word on the desk or in the library")
check(sees("Essay ") and sees("2/7/2027"), "the sticky note is there, with its date")
check(sees("Ann: "), "and the library lists the class")
leave(ann) run(1)
ann = join(1, "Ann") run(5)
check(sees("Essay ") and not sees("badword"), "it comes back, still filtered")
local ids = {}
for _, object in workspace:GetDescendants() do table.insert(ids, object:GetAttribute("AssignmentId")) end
check(#ids == 1, "one sticky note, not " .. #ids)
send(ann, "UpdateAssignment", ids[1], "assignment", "Quiz badword")
send(ann, "ToggleComplete", ids[1]) run(2)
check(sees("Quiz ") and not sees("Essay ") and not sees("badword"), "an edit and a tick at the same moment")
send(ann, "DeleteAssignment", ids[1]) run(2)
check(not sees("Quiz "), "deleted")

send(ann, "CreateAssignment", "B", "Class", "Lab", "", "") run(2)
leave(ann) run(1)
local before = store.planner_1
failReads = 9
ann = join(1, "Ann") run(200)
failReads = 0
leave(ann) run(1)
check(before ~= nil and store.planner_1 == before, "a save that can't be read is never replaced")
