-- A story survives a storage that doesn't answer
start()
store.player_1 = { personality = {}, memories = { "met the fox" }, visitedNPCs = {}, choiceCount = 7, name = "Ann" }
local ann = join(1, "Ann") run(3)
leave(ann) run(1)
check(store.player_1.choiceCount == 7, "a normal visit keeps the save")
failReads = 9
ann = join(1, "Ann") run(200)
failReads = 0
leave(ann) run(1)
check(store.player_1.choiceCount == 7, "a save that can't be read is never replaced")
