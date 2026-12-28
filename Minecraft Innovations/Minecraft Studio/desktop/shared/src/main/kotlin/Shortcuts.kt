package mcstudio.desktop

import java.util.prefs.Preferences

/** What a shortcut can do, and the keys it starts with. */
enum class Action(val title: String, val start: String) {
    NEW("New", "Ctrl+N"),
    OPEN("Open", "Ctrl+O"),
    SAVE("Save", "Ctrl+S"),
    UNDO("Undo", "Ctrl+Z"),
    REDO("Redo", "Ctrl+Y"),
    ADD("Add", "Ctrl+Shift+A"),
    TAKE_OUT("Take out", "Ctrl+Shift+D"),
    EXPORT("Export", "Ctrl+E"),
    TURN("Turn the picture", "Ctrl+T"),
    FIT("Fit the picture", "Ctrl+0"),
    LIGHT("Light / dark", "Ctrl+L"),
    KEYS("Shortcuts", "Ctrl+K"),
}

/** The keys for everything, such as Ctrl+Shift+A. What isn't in here has none. */
data class Shortcuts(val keys: Map<Action, String> = START) {
    fun action(pressed: String): Action? = keys.entries.find { it.value == pressed }?.key

    /** Other keys for something, or none at all. */
    fun change(action: Action, to: String?): Shortcuts {
        if (to == null) return Shortcuts(keys - action)
        val (held, key) = to.substringBeforeLast('+', "") to to.substringAfterLast('+')
        require(held.isNotEmpty() && held != "Shift" || isFunctionKey(key)) { "$to is needed for typing. Hold Ctrl or Alt with it, or use F1 to F12" }
        require("Ctrl+Alt" !in held) { "Ctrl and Alt together write letters such as @ on some keyboards. Hold only one of them" }
        require(to !in TAKEN) { "$to already means something everywhere: ${TAKEN[to]}" }
        action(to)?.let { require(it == action) { "$to is already for ${it.title}" } }
        return Shortcuts(keys + (action to to))
    }

    /** Such as "OPEN=Ctrl+O;SAVE=". */
    override fun toString() = Action.entries.joinToString(";") { "$it=${keys[it].orEmpty()}" }

    /** For the next time a window opens. */
    fun remember() = place.put("keys", toString())

    companion object {
        private val START = Action.entries.associateWith { it.start }
        private val TAKEN = mapOf("Ctrl+C" to "copy", "Ctrl+V" to "paste", "Ctrl+X" to "cut", "Ctrl+A" to "select all", "Alt+F4" to "close the window")
        private val place get() = Preferences.userRoot().node("mcstudio/desktop")

        private fun isFunctionKey(key: String) = Regex("F\\d+").matches(key)

        fun remembered(): Shortcuts = parse(place.get("keys", ""))

        /** Reads what toString wrote. Something new since then gets its usual keys, if they are free. */
        fun parse(text: String): Shortcuts {
            val saved = text.split(";").filter { "=" in it }.associate { it.substringBefore("=") to it.substringAfter("=") }
            val (known, new) = Action.entries.partition { it.name in saved }
            fun Shortcuts.with(action: Action, to: String) = try {
                change(action, to.ifEmpty { null })
            } catch (_: IllegalArgumentException) {
                this
            }
            val found = known.fold(Shortcuts(emptyMap())) { all, action -> all.with(action, saved.getValue(action.name)) }
            return new.fold(found) { all, action -> all.with(action, action.start) }
        }

        /** The name of what is pressed, by Java's number for the key. Null for keys that can't be a shortcut, and for Ctrl alone. */
        fun name(code: Int, ctrl: Boolean, alt: Boolean, shift: Boolean): String? {
            val key = when (code) {
                in 'A'.code..'Z'.code, in '0'.code..'9'.code -> code.toChar().toString()
                in 112..123 -> "F${code - 111}"
                else -> return null
            }
            return listOfNotNull("Ctrl".takeIf { ctrl }, "Alt".takeIf { alt }, "Shift".takeIf { shift }, key).joinToString("+")
        }
    }
}
