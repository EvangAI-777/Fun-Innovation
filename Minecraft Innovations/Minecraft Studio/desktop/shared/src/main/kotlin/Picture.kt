package mcstudio.desktop

import mcstudio.model.Thing

/** What the middle of the window shows. */
sealed interface Picture {
    val caption: String

    class Shapes(override val caption: String, val shapes: List<Shape>) : Picture
    class Sparkles(override val caption: String, val frames: List<List<Dot>>) : Picture
    class Nothing(override val caption: String) : Picture
}

/** The picture for what is picked. Anything without one of its own gets the picture of the whole mod. */
fun pictureOf(open: OpenMod, pick: Pick, turns: Int): Picture {
    val thing = open.thing(pick)
    when (pick.group) {
        "entities" -> return Picture.Shapes("${thing["entity_id"]}: a stand-in, ${thing["height"]} blocks high", meadow(thing))
        "structure_pieces" -> return piece(thing, turns)
        "particles" -> sparkles[thing["particle_id"]]?.let { return Picture.Sparkles("${thing["particle_id"]}: ${thing["count"]} at once", it) }
    }
    if (open.mod["mod_id"] == "fullmod") return Picture.Shapes("The village, ${village.size} blocks", drawBlocks(village, turns))
    return open.things("structure_pieces").firstOrNull()?.let { piece(it, turns) } ?: Picture.Nothing("${open.name} has nothing to show yet")
}

private fun piece(thing: Thing, turns: Int): Picture {
    val blocks = (thing["blocks"] as? Map<*, *>).orEmpty().entries.associate { (place, state) ->
        val (x, y, z) = place.toString().split(' ').map(String::toInt)
        Place(x, y, z) to state.toString()
    }
    val shapes = drawBlocks(blocks, turns)
    return if (shapes.isEmpty()) Picture.Nothing("${thing["piece_id"]} is empty") else Picture.Shapes("${thing["piece_id"]}: ${blocks.size} blocks", shapes)
}
