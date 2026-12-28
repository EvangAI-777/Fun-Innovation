-- The filter can answer in the wrong order, and the newest text still wins
start()
local ann = join(1, "Ann") run(1)
filterWait = function(text) return if text == "first" then 3 else 0.1 end
send(ann, "CreateAssignment", "B", "Class", "Lab", "", "") run(2)
local id = attribute("AssignmentId")
send(ann, "UpdateAssignment", id, "abbreviation", "first")
send(ann, "UpdateAssignment", id, "abbreviation", "second") run(8)
check(sees("second") and not sees("first"), "the newest abbreviation stays")
send(ann, "DeleteAssignment", id) run(1)
check(not sees("second"), "deleted")
