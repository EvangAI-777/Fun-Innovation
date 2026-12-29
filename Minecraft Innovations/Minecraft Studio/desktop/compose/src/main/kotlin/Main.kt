package mcstudio.desktop.compose

import androidx.compose.foundation.*
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.key.*
import androidx.compose.ui.input.pointer.*
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.layout.positionInRoot
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.*
import androidx.compose.ui.window.*
import kotlinx.coroutines.delay
import mcstudio.export.TARGETS
import mcstudio.desktop.*
import java.awt.Cursor
import java.awt.FileDialog
import java.awt.Frame
import java.io.File
import java.io.IOException
import java.nio.file.Path
import javax.imageio.ImageIO
import javax.swing.JFileChooser
import kotlin.math.pow
import kotlin.system.exitProcess

/** 1280 x 780, or what the screen has room for. */
fun startSize(): DpSize {
    val room = java.awt.GraphicsEnvironment.getLocalGraphicsEnvironment().maximumWindowBounds
    return DpSize(minOf(1280, room.width).dp, minOf(780, room.height).dp)
}

fun main(args: Array<String>) = application {
    val checking = args.firstOrNull() == "--check"  // a check starts the same way every time
    val studio = remember { Studio(remembers = !checking) }
    Window(
        onCloseRequest = { studio.leave(::exitApplication) },
        title = "${if (studio.modified) "* " else ""}${studio.name} - Minecraft Studio (Compose)",
        state = rememberWindowState(position = WindowPosition(Alignment.Center), size = startSize()),
        onPreviewKeyEvent = {
            it.type == KeyEventType.KeyDown && if (it.key == Key.Escape) studio.escape() else
                Shortcuts.name(it.key.nativeKeyCode, it.isCtrlPressed || it.isMetaPressed, it.isAltPressed, it.isShiftPressed)?.let(studio::press) ?: false
        },
    ) {
        StudioWindow(studio)
        if (checking) LaunchedEffect(Unit) { check(studio, File(args.getOrElse(1) { "check" }), window) }
    }
}

/** A question in front of the window. */
enum class Ask { NEW, LEAVE, ADD, EXPORT, KEYS }

/** What the window shows. Changing any of it redraws whatever uses it. */
class Studio(private val remembers: Boolean) {
    private var mod = OpenMod.example()
    private var changes by mutableStateOf(0)  // the mod itself doesn't know about Compose, so this says when to look again
    var pick by mutableStateOf(Pick())
    var theme by mutableStateOf(Theme.DARK)
    var layout by mutableStateOf(if (remembers) Layout.remembered() else Layout())
        private set
    var shortcuts by mutableStateOf(if (remembers) Shortcuts.remembered() else Shortcuts())
        private set
    var listening by mutableStateOf<Action?>(null)  // what the next keys are going to be for
    var search by mutableStateOf("")
    var turns by mutableStateOf(0)
    var zoom by mutableStateOf(1f)
    var move by mutableStateOf(Offset.Zero)
    var ask by mutableStateOf<Ask?>(null)
    private var next: () -> Unit = {}  // what to do once the changes are saved or given up
    val opened = mutableStateMapOf<String, Boolean>()
    private var inside by mutableStateOf(setOf<Way>())  // the lists and maps that are open in the properties
    val output = mutableStateListOf(
        "This is the test mod that checks the Studio itself. Drag a panel by its title to move it. Drag the picture, or zoom with the wheel.")

    private fun <T> look(what: OpenMod.() -> T): T = changes.let { mod.what() }

    val name get() = look { name }
    val modified get() = look { modified }
    val undoLabel get() = look { undoLabel }
    val redoLabel get() = look { redoLabel }
    val properties get() = look { properties(pick, inside) }
    val picture by derivedStateOf { look { pictureOf(this, pick, turns) } }

    fun things(group: String) = look { things(group) }

    fun pick(to: Pick) {
        if (pick != to) inside = emptySet()
        pick = to
        fit()
    }

    fun fit() {
        zoom = 1f
        move = Offset.Zero
    }

    fun set(property: String, text: String) = set(listOf(property), text)

    fun set(way: Way, text: String): Unit = attempt { mod.set(pick, way, text) }

    fun isOpen(way: Way) = way in inside

    fun unfold(way: Way) {
        inside = if (way in inside) inside - setOf(way) else inside + setOf(way)
    }

    /** One more in a list or a map, and where it is. */
    fun add(way: Way, name: String? = null): Way? {
        var new: Way? = null
        attempt {
            new = mod.add(pick, way, name)
            inside = inside + setOf(way, new)
        }
        return new
    }

    /** Take a value out. What was open after it in the same list has moved, so that closes. */
    fun remove(way: Way): Unit = attempt {
        mod.remove(pick, way)
        val from = if (way.last() is Int) way.dropLast(1) else way
        inside = inside.filter { it.size <= from.size && it != way || it.take(from.size) != from }.toSet()
    }

    fun addThing(group: String, id: String, template: String): Unit = attempt {
        val new = mod.add(group, id, template)
        ask = null
        opened[group] = true
        search = ""
        pick(new)
        say("Added ${mod.undoLabel?.substringAfter(' ')}. Everything about it is in the properties.")
    }

    fun removeThing(): Unit = attempt {
        val name = OpenMod.nameOf(mod.thing(pick))
        mod.remove(pick)
        pick(Pick())
        say("Took out $name. Undo brings it back.")
    }

    fun export(target: String, to: Path?): Unit = attempt {
        ask = null
        val folder = to ?: chooseFolder("Where should the $target project go?") ?: return
        say("Exported for $target: ${mod.export(target, folder)}")
    }

    private fun chooseFolder(title: String): Path? = JFileChooser().run {
        dialogTitle = title
        fileSelectionMode = JFileChooser.DIRECTORIES_ONLY
        if (showDialog(null, "Export here") == JFileChooser.APPROVE_OPTION) selectedFile.toPath() else null
    }

    fun undo() = step(mod.undo(), "Undid")

    fun redo() = step(mod.redo(), "Did again")

    private fun step(label: String?, what: String) {
        changes++
        val group = pick.group
        if (group != null && pick.index >= mod.things(group).size) pick(Pick())
        if (label != null) say("$what: $label")
    }

    fun open(from: Path?): Unit = attempt {
        val file = from ?: choose("Open", FileDialog.LOAD) ?: return
        mod = OpenMod.open(file)
        pick(Pick())
        say("Opened $file")
    }

    fun new(id: String, name: String): Unit = attempt {
        mod = OpenMod.new(id, name)
        ask = null
        pick(Pick())
        say("${mod.name} is ready. Press Add for its first block, and Export when you like it.")
    }

    /** Whether it's saved. Nobody has to pick a file. */
    fun save(to: Path?): Boolean {
        val file = to ?: mod.file ?: choose("Save", FileDialog.SAVE) ?: return false
        attempt {
            mod.save(file)
            say("Saved $file")
        }
        return !mod.modified
    }

    /** Asks first if there are changes that would be lost. */
    fun leave(then: () -> Unit) {
        next = then
        listening = null
        if (mod.modified) ask = Ask.LEAVE else then()
    }

    fun leaveNow(saving: Boolean) {
        if (saving && !save(null)) return
        ask = null
        next()
    }

    fun move(panel: Panel, to: Side) {
        layout = layout.move(panel, to).also { if (remembers) it.remember() }
    }

    /** Does what these keys are for. In a dialog they do nothing, except when it asks for them. */
    fun press(keys: String): Boolean {
        val listener = listening
        if (listener != null) return true.also { setKeys(listener, keys) }
        val action = shortcuts.action(keys) ?: return false
        if (ask == null) run(action)
        return true
    }

    /** Closes what is in front. */
    fun escape(): Boolean {
        val open = listening != null || ask != null
        if (listening != null) listening = null else ask = null
        return open
    }

    fun run(action: Action) = when (action) {
        Action.NEW -> leave { ask = Ask.NEW }
        Action.OPEN -> leave { open(null) }
        Action.SAVE -> { save(null); Unit }
        Action.UNDO -> undo()
        Action.REDO -> redo()
        Action.ADD -> ask = Ask.ADD
        Action.TAKE_OUT -> if (pick.group != null) removeThing() else say("Pick something to take out first.")
        Action.EXPORT -> ask = Ask.EXPORT
        Action.TURN -> turns++
        Action.FIT -> fit()
        Action.LIGHT -> theme = theme.other
        Action.KEYS -> ask = Ask.KEYS
    }

    fun setKeys(action: Action, keys: String?): Unit = attempt {
        use(shortcuts.change(action, keys))
        say(if (keys == null) "${action.title} has no shortcut now." else "$keys is for ${action.title} now.")
    }

    fun usualKeys() {
        use(Shortcuts())
        say("The shortcuts are the usual ones again.")
    }

    private fun use(keys: Shortcuts) {
        shortcuts = keys
        listening = null
        if (remembers) keys.remember()
    }

    private fun choose(title: String, mode: Int): Path? = FileDialog(null as Frame?, title, mode).run {
        file = if (mode == FileDialog.LOAD) "*.json" else "${mod.mod["mod_id"]}.json"
        isVisible = true
        file?.let { Path.of(directory, it) }
    }

    private inline fun attempt(action: () -> Unit) {
        try {
            action()
        } catch (e: IOException) {
            say("That didn't work: ${e.message}")
        } catch (e: IllegalArgumentException) {
            say(e.message.orEmpty())
        }
        changes++
    }

    fun say(text: String) {
        output += text
    }
}

private val LocalTheme = compositionLocalOf { Theme.DARK }

private fun color(value: Int) = Color(value or (0xFF shl 24))

// --- The window ---

@Composable
fun StudioWindow(studio: Studio) = CompositionLocalProvider(LocalTheme provides studio.theme) {
    val theme = studio.theme
    var size by remember { mutableStateOf(IntSize(1, 1)) }
    var corner by remember { mutableStateOf(Offset.Zero) }
    var dragged by remember { mutableStateOf<Pair<Panel, Offset>?>(null) }
    if (studio.ask == null) studio.listening = null
    fun side(at: Offset) = (at - corner).let { Layout.sideAt(it.x / size.width.toDouble(), it.y / size.height.toDouble()) }

    val panel: @Composable (Panel) -> Unit = { which ->
        PanelFrame(which, { dragged = which to it }, {
            dragged?.let { (panel, at) -> side(at)?.let { studio.move(panel, it) } }
            dragged = null
        }) {
            when (which) {
                Panel.EXPLORER -> Explorer(studio)
                Panel.PROPERTIES -> Properties(studio)
                Panel.OUTPUT -> Output(studio)
            }
        }
    }
    Column(Modifier.fillMaxSize().background(color(theme.panel))) {
        Tools(studio)
        BoxWithConstraints(Modifier.fillMaxSize().onSizeChanged { size = it }.onGloballyPositioned { corner = it.positionInRoot() }) {
            var left by remember { mutableStateOf(250.dp) }
            var right by remember { mutableStateOf(330.dp) }
            var bottom by remember { mutableStateOf(140.dp) }
            val (wide, high) = maxWidth to maxHeight
            Column {
                Row(Modifier.weight(1f)) {
                    studio.layout.at(Side.LEFT).takeIf { it.isNotEmpty() }?.let { found ->
                        Column(Modifier.width(left)) { found.forEach { key(it) { Box(Modifier.weight(1f)) { panel(it) } } } }
                        Divider(true) { left = (left + it).coerceIn(120.dp, wide * 0.4f) }
                    }
                    PictureView(studio, Modifier.weight(1f))
                    studio.layout.at(Side.RIGHT).takeIf { it.isNotEmpty() }?.let { found ->
                        Divider(true) { right = (right - it).coerceIn(120.dp, wide * 0.4f) }
                        Column(Modifier.width(right)) { found.forEach { key(it) { Box(Modifier.weight(1f)) { panel(it) } } } }
                    }
                }
                studio.layout.at(Side.BOTTOM).takeIf { it.isNotEmpty() }?.let { found ->
                    Divider(false) { bottom = (bottom - it).coerceIn(60.dp, high * 0.6f) }
                    Row(Modifier.height(bottom)) { found.forEach { key(it) { Box(Modifier.weight(1f)) { panel(it) } } } }
                }
            }
            // Where a dragged panel would go
            dragged?.let { (_, at) -> side(at) }?.let { to ->
                val place = when (to) {
                    Side.LEFT -> Modifier.fillMaxHeight().fillMaxWidth(0.28f)
                    Side.RIGHT -> Modifier.align(Alignment.TopEnd).fillMaxHeight().fillMaxWidth(0.28f)
                    Side.BOTTOM -> Modifier.align(Alignment.BottomStart).fillMaxWidth().fillMaxHeight(0.28f)
                }
                Box(place.background(color(theme.accent).copy(alpha = 0.3f)))
            }
            when (studio.ask) {
                Ask.NEW -> Dialog(studio, "A new mod") { NewMod(studio) }
                Ask.LEAVE -> Dialog(studio, "Save the changes to ${studio.name}?") {
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Press("Save") { studio.leaveNow(saving = true) }
                        Press("Don't save") { studio.leaveNow(saving = false) }
                        Press("Never mind") { studio.ask = null }
                    }
                }
                Ask.ADD -> Dialog(studio, "Add something new") { AddThing(studio) }
                Ask.EXPORT -> Dialog(studio, "Make a project out of the mod") { ExportTo(studio) }
                Ask.KEYS -> Dialog(studio, "Your own shortcuts") { Keys(studio) }
                null -> Unit
            }
        }
    }
}

@Composable
private fun Tools(studio: Studio) = Row(
    Modifier.fillMaxWidth().background(color(studio.theme.raised)).padding(6.dp), Arrangement.spacedBy(6.dp), Alignment.CenterVertically,
) {
    Press("New") { studio.run(Action.NEW) }
    Press("Open") { studio.run(Action.OPEN) }
    Press("Save") { studio.run(Action.SAVE) }
    Spacer(Modifier.width(10.dp))
    Press("Undo", studio.undoLabel != null) { studio.undo() }
    Press("Redo", studio.redoLabel != null) { studio.redo() }
    Spacer(Modifier.width(10.dp))
    Press("Add") { studio.ask = Ask.ADD }
    Press("Take out", studio.pick.group != null) { studio.removeThing() }
    Press("Export") { studio.ask = Ask.EXPORT }
    Spacer(Modifier.width(10.dp))
    Press("Light / dark") { studio.run(Action.LIGHT) }
    Press("Shortcuts") { studio.run(Action.KEYS) }
}

/** A question in the middle of the window. A click beside it closes it. */
@Composable
private fun Dialog(studio: Studio, title: String, inside: @Composable () -> Unit) = Box(
    Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.45f)).pointerInput(Unit) { detectTapGestures { studio.ask = null } }, Alignment.Center,
) {
    Column(Modifier.width(440.dp).background(color(studio.theme.panel)).border(1.dp, color(studio.theme.line)).pointerInput(Unit) { detectTapGestures { } }
        .padding(16.dp), Arrangement.spacedBy(10.dp)) {
        Write(title, bold = true)
        inside()
    }
}

@Composable
private fun NewMod(studio: Studio) {
    var name by remember { mutableStateOf("") }
    var id by remember { mutableStateOf<String?>(null) }  // null as long as it follows the name
    var problem by remember { mutableStateOf("") }
    val focus = remember { FocusRequester() }
    fun make() {
        studio.new(id ?: OpenMod.idFor(name), name)
        if (studio.ask != null) problem = studio.output.last()
    }
    val enter = Modifier.fillMaxWidth().onPreviewKeyEvent {
        (it.type == KeyEventType.KeyDown && it.key == Key.Enter && name.isNotBlank()).also { yes -> if (yes) make() }
    }
    Write("What is your mod called?", color = studio.theme.soft)
    Field(name, { name = it }, enter.focusRequester(focus), "Shiny Things")
    Write("Its ID. It can't change later", color = studio.theme.soft)
    Field(id ?: OpenMod.idFor(name), { id = it }, enter, "shiny_things")
    if (problem.isNotEmpty()) Write(problem, lines = 3)
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Press("Make it", name.isNotBlank()) { make() }
        Press("Never mind") { studio.ask = null }
    }
    LaunchedEffect(Unit) { focus.requestFocus() }
}

@Composable
private fun AddThing(studio: Studio) {
    var group by remember { mutableStateOf(studio.pick.group.takeIf { it in KINDS } ?: "blocks") }
    val kind = KINDS.getValue(group)
    var template by remember(group) { mutableStateOf(kind.templates[0]) }
    var id by remember { mutableStateOf("") }
    val focus = remember { FocusRequester() }
    var problem by remember { mutableStateOf("") }
    fun add() {
        studio.addThing(group, id, template)
        if (studio.ask != null) problem = studio.output.last()
    }
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) { for ((name, one) in KINDS) Press(one.name, picked = name == group) { group = name } }
    Write("What should it be like?", color = studio.theme.soft)
    val list = remember(group) { LazyListState() }
    Box(Modifier.fillMaxWidth().height(220.dp).background(color(studio.theme.field))) {
        Scrolled(list) {
            LazyColumn(Modifier.fillMaxSize(), list) {
                items(kind.templates) { TreeRow(it.replace('_', ' '), 0, it == template) { template = it } }
            }
        }
    }
    Write("Its ID, with small letters and _ instead of spaces", color = studio.theme.soft)
    Field(id, { id = it }, Modifier.fillMaxWidth().focusRequester(focus).onPreviewKeyEvent {
        when {
            it.type != KeyEventType.KeyDown -> false
            it.key == Key.Enter -> true.also { add() }
            else -> false
        }
    }, "ruby_${kind.name}")
    if (problem.isNotEmpty()) Write(problem, lines = 3)
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Press("Add it", id.isNotBlank()) { add() }
        Press("Never mind") { studio.ask = null }
    }
    LaunchedEffect(Unit) { focus.requestFocus() }
}

@Composable
private fun ExportTo(studio: Studio) {
    for (target in TARGETS.keys) Press(target) { studio.export(target, null) }
    Press("Never mind") { studio.ask = null }
}

@Composable
private fun Keys(studio: Studio) {
    val said = remember { studio.output.size }
    Write("Click one, then press the keys you want for it.", color = studio.theme.soft)
    Column { for (action in Action.entries) Row(verticalAlignment = Alignment.CenterVertically) {
        val waiting = studio.listening == action
        Write(action.title, Modifier.width(170.dp))
        Press(if (waiting) "Press the keys..." else studio.shortcuts.keys[action] ?: "none", picked = waiting) { studio.listening = if (waiting) null else action }
        if (action in studio.shortcuts.keys) Sign("×") { studio.setKeys(action, null) }
    } }
    if (studio.output.size > said) Write(studio.output.last(), lines = 3)
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Press("Done") { studio.ask = null }
        Press("Back to the usual ones") { studio.usualKeys() }
    }
}

@Composable
private fun PanelFrame(panel: Panel, drag: (Offset) -> Unit, drop: () -> Unit, inside: @Composable () -> Unit) {
    var place by remember { mutableStateOf(Offset.Zero) }
    val (onDrag, onDrop) = rememberUpdatedState(drag) to rememberUpdatedState(drop)
    Column(Modifier.fillMaxSize()) {
        Write(panel.title, Modifier.fillMaxWidth().background(color(LocalTheme.current.raised)).pointerHoverIcon(PointerIcon(Cursor(Cursor.MOVE_CURSOR)))
            .onGloballyPositioned { place = it.positionInRoot() }
            .pointerInput(panel) { detectDragGestures(onDragEnd = { onDrop.value() }) { change, _ -> onDrag.value(place + change.position) } }
            .padding(10.dp, 6.dp), bold = true)
        inside()
    }
}

@Composable
private fun Explorer(studio: Studio) = Column {
    Field(studio.search, { studio.search = it }, Modifier.fillMaxWidth().padding(4.dp), "Search")
    val search = studio.search.trim()
    val list = rememberLazyListState()
    Scrolled(list) {
        LazyColumn(Modifier.fillMaxSize(), list) {
            item { TreeRow(studio.name, 0, studio.pick == Pick()) { studio.pick(Pick()) } }
            for ((title, group) in GROUPS) {
                val found = studio.things(group).mapIndexed { i, thing -> Pick(group, i) to OpenMod.nameOf(thing) }.filter { search in it.second }
                if (search.isNotEmpty() && found.isEmpty()) continue
                val open = search.isNotEmpty() || studio.opened[group] == true
                item(group) { TreeRow("${if (open) "▾" else "▸"} $title (${found.size})", 0, false) { studio.opened[group] = !open } }
                if (open) items(found) { (pick, name) -> TreeRow(name, 1, studio.pick == pick) { studio.pick(pick) } }
            }
        }
    }
}

@Composable
private fun TreeRow(text: String, depth: Int, picked: Boolean, click: () -> Unit) {
    val theme = LocalTheme.current
    Write(text, Modifier.fillMaxWidth().background(if (picked) color(theme.accent) else Color.Transparent).clickable(onClick = click)
        .padding(start = (10 + depth * 20).dp, top = 4.dp, bottom = 4.dp), if (picked) 0xFFFFFF else theme.text)
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun Properties(studio: Studio) {
    val theme = LocalTheme.current
    var changing by remember(studio.pick) { mutableStateOf<Way?>(null) }
    var naming by remember(studio.pick) { mutableStateOf<Way?>(null) }  // the map that gets something new, which needs a name first
    val list = rememberLazyListState()
    fun add(way: Way, name: String?) {
        naming = null
        val new = studio.add(way, name) ?: return
        changing = new.takeIf { to -> studio.properties.any { it.way == to && it.editable } }
    }
    Scrolled(list) {
        LazyColumn(Modifier.fillMaxSize(), list) {
            items(studio.properties, { it.way.joinToString("\n") }) { property ->
                val way = property.way
                val text = if (property.editable || property.holds) theme.text else theme.soft
                Column {
                    Row(Modifier.fillMaxWidth().heightIn(min = 27.dp).border(0.5.dp, color(theme.line)).combinedClickable(onDoubleClick = {
                        if (property.editable) changing = way else if (!property.holds) studio.say("${property.name} can't be changed.")
                    }, onClick = { if (property.holds) studio.unfold(way) }), verticalAlignment = Alignment.CenterVertically) {
                        val sign = if (!property.holds) "" else if (studio.isOpen(way)) "▾ " else "▸ "
                        Write(sign + property.name, Modifier.width(130.dp).padding(start = (8 + (way.size - 1) * 12).dp, top = 4.dp, bottom = 4.dp), text)
                        Box(Modifier.weight(1f)) {
                            if (changing == way) Editor(property.text) { typed ->
                                changing = null
                                if (typed != null) studio.set(way, typed)
                            } else Write(property.text, Modifier.padding(8.dp, 4.dp), text)
                        }
                        if (property.grows) Sign("+") { if (property.asks) naming = way else add(way, null) }
                        if (property.goes) Sign("×") { studio.remove(way) }
                        Spacer(Modifier.width(10.dp))  // for the scroll bar
                    }
                    if (naming == way) Row(Modifier.fillMaxWidth().padding(start = 20.dp), verticalAlignment = Alignment.CenterVertically) {
                        if (property.names.isEmpty()) {
                            Write("Its name:", Modifier.padding(8.dp, 4.dp), theme.soft)
                            Editor("") { name -> if (name == null) naming = null else add(way, name) }
                        } else for (name in property.names) Sign(name) { add(way, name) }
                    }
                }
            }
        }
    }
}

/** A field to change a value in. Enter takes it, Escape or a click somewhere else leaves it as it was. */
@Composable
private fun Editor(start: String, done: (String?) -> Unit) {
    var text by remember { mutableStateOf(start) }
    val focus = remember { FocusRequester() }
    var entered by remember { mutableStateOf(false) }
    Field(text, { text = it }, Modifier.fillMaxWidth().focusRequester(focus).onFocusChanged { if (it.isFocused) entered = true else if (entered) done(null) }
        .onPreviewKeyEvent {
            when {
                it.type != KeyEventType.KeyDown -> false
                it.key == Key.Enter -> true.also { done(text) }
                it.key == Key.Escape -> true.also { done(null) }
                else -> false
            }
        })
    LaunchedEffect(Unit) { focus.requestFocus() }
}

@Composable
private fun Output(studio: Studio) {
    val list = rememberLazyListState()
    Scrolled(list) {
        LazyColumn(Modifier.fillMaxSize().background(color(LocalTheme.current.field)).padding(8.dp, 6.dp), list) {
            items(studio.output) { Write(it, lines = Int.MAX_VALUE) }
        }
    }
    LaunchedEffect(studio.output.size) { list.scrollToItem(studio.output.size - 1) }
}

// --- The picture ---

private const val NIGHT = 0x1C2230

@OptIn(ExperimentalComposeUiApi::class)
@Composable
private fun PictureView(studio: Studio, modifier: Modifier) = Column(modifier) {
    val picture = studio.picture
    Row(Modifier.fillMaxWidth().padding(8.dp, 5.dp), Arrangement.spacedBy(6.dp), Alignment.CenterVertically) {
        Write(picture.caption, Modifier.weight(1f))
        Press("Turn") { studio.turns++ }
        Press("Fit") { studio.fit() }
    }
    var frame by remember(picture) { mutableStateOf(0) }
    if (picture is Picture.Sparkles) LaunchedEffect(picture) {
        while (true) {
            delay(50)
            frame++
        }
    }
    val sky = LocalTheme.current.sky
    Canvas(Modifier.fillMaxSize().clipToBounds()
        .pointerInput(Unit) { detectDragGestures { _, by -> studio.move += by } }
        .onPointerEvent(PointerEventType.Scroll) {
            val change = it.changes.first()
            val by = 1.0015.pow(change.scrollDelta.y * -40.0).toFloat()
            val from = change.position - Offset(size.width / 2f, size.height / 2f)
            studio.zoom *= by
            studio.move = from * (1 - by) + studio.move * by
        }) { paint(picture, frame, sky, studio.zoom, studio.move) }
}

fun DrawScope.paint(picture: Picture, frame: Int, sky: Int, zoom: Float, move: Offset) {
    drawRect(color(if (picture is Picture.Sparkles) NIGHT else sky))
    when (picture) {
        is Picture.Shapes -> {
            val fit = fit(picture.shapes, size.width.toDouble(), size.height.toDouble())
            val path = Path()
            fun x(at: Double) = ((at * fit.size + fit.right).toFloat() - center.x) * zoom + center.x + move.x
            fun y(at: Double) = ((at * fit.size + fit.down).toFloat() - center.y) * zoom + center.y + move.y
            for (shape in picture.shapes) {
                path.rewind()
                path.moveTo(x(shape.xs[0]), y(shape.ys[0]))
                for (i in 1..3) path.lineTo(x(shape.xs[i]), y(shape.ys[i]))
                path.close()
                drawPath(path, color(shape.color))
                drawPath(path, color(if (fit.size * zoom < 5) shape.color else shade(shape.color, 0.93)), style = Stroke(1f))
            }
        }
        is Picture.Sparkles -> {
            val unit = size.minDimension / 9 * zoom
            for (dot in picture.frames[frame % picture.frames.size]) drawRect(
                color(mix(dot.color, NIGHT, dot.alpha)),
                Offset(center.x + across(dot.x, dot.z).toFloat() * unit + move.x - unit / 16, size.height * 0.55f + down(dot.x, dot.y, dot.z).toFloat() * unit + move.y - unit / 16),
                Size(unit / 8, unit / 8),
            )
        }
        is Picture.Nothing -> Unit  // the caption says why
    }
}

// --- Small parts ---

@Composable
private fun Write(text: String, modifier: Modifier = Modifier, color: Int = LocalTheme.current.text, bold: Boolean = false, lines: Int = 1) =
    BasicText(text, modifier, TextStyle(color(color), 13.sp, if (bold) FontWeight.Bold else null), overflow = TextOverflow.Ellipsis, maxLines = lines)

@Composable
private fun Press(text: String, enabled: Boolean = true, picked: Boolean = false, click: () -> Unit) = Write(
    text, Modifier.alpha(if (enabled) 1f else 0.4f).background(color(LocalTheme.current.run { if (picked) accent else line }))
        .clickable(enabled, onClick = click).padding(12.dp, 5.dp), if (picked) 0xFFFFFF else LocalTheme.current.text)

/** A small button at the end of a row. */
@Composable
private fun Sign(text: String, click: () -> Unit) =
    Write(text, Modifier.clickable(onClick = click).padding(7.dp, 4.dp), LocalTheme.current.soft, bold = true)

@Composable
private fun Field(text: String, change: (String) -> Unit, modifier: Modifier = Modifier, hint: String = "") {
    val theme = LocalTheme.current
    BasicTextField(text, change, modifier.background(color(theme.field)).border(1.dp, color(theme.line)).padding(6.dp, 4.dp),
        textStyle = TextStyle(color(theme.text), 13.sp), singleLine = true, cursorBrush = SolidColor(color(theme.text)),
        decorationBox = { inside -> Box { if (text.isEmpty()) Write(hint, color = theme.soft); inside() } })
}

@Composable
private fun Scrolled(list: LazyListState, inside: @Composable () -> Unit) = Box(Modifier.fillMaxSize()) {
    inside()
    val soft = color(LocalTheme.current.soft)
    VerticalScrollbar(rememberScrollbarAdapter(list), Modifier.align(Alignment.CenterEnd).fillMaxHeight(),
        style = defaultScrollbarStyle().copy(unhoverColor = soft.copy(alpha = 0.4f), hoverColor = soft))
}

/** The line between two panels, to drag. */
@Composable
private fun Divider(upright: Boolean, moved: (Dp) -> Unit) = Box(
    (if (upright) Modifier.width(5.dp).fillMaxHeight() else Modifier.height(5.dp).fillMaxWidth()).background(color(LocalTheme.current.line))
        .pointerHoverIcon(PointerIcon(Cursor(if (upright) Cursor.E_RESIZE_CURSOR else Cursor.N_RESIZE_CURSOR)))
        .pointerInput(upright) { detectDragGestures { _, by -> moved((if (upright) by.x else by.y).toDp()) } })

// --- Trying everything out ---

private suspend fun check(studio: Studio, folder: File, window: java.awt.Window): Nothing = try {
    folder.mkdirs()
    fun snap(name: String) = ImageIO.write(java.awt.Robot().createScreenCapture(window.bounds), "png", File(folder, "$name.png"))
    delay(1500)
    snap("dark")
    studio.pick(Pick("entities", studio.things("entities").indexOfFirst(::huntsChickens)))
    studio.opened["entities"] = true
    studio.set("height", "tall")
    check(!studio.modified) { "a wrong value was taken" }
    studio.set("height", "2.5")
    studio.theme = Theme.LIGHT
    studio.move(Panel.PROPERTIES, Side.LEFT)
    delay(800)
    snap("light")
    studio.undo()
    check(!studio.modified) { "undo" }
    studio.redo()
    check(studio.modified) { "redo" }
    studio.search = "gem"
    delay(300)
    studio.search = ""
    File(folder, "mod.json").toPath().let { studio.save(it); studio.open(it) }
    check(!studio.modified) { "save and open" }
    // The keys, really pressed
    fun type(code: Int, held: Int = 0) = (java.awt.KeyboardFocusManager.getCurrentKeyboardFocusManager().focusOwner ?: window).let { at ->
        at.dispatchEvent(java.awt.event.KeyEvent(at, java.awt.event.KeyEvent.KEY_PRESSED, System.currentTimeMillis(), held, code, java.awt.event.KeyEvent.CHAR_UNDEFINED))
    }
    val ctrl = java.awt.event.InputEvent.CTRL_DOWN_MASK
    val dark = studio.theme
    type('L'.code, ctrl)
    check(studio.theme != dark) { "Ctrl+L" }
    type('K'.code, ctrl)
    check(studio.ask == Ask.KEYS) { "Ctrl+K" }
    studio.listening = Action.LIGHT
    type('O'.code, ctrl)
    check(studio.listening == Action.LIGHT) { "keys that are taken" }
    delay(200)
    snap("shortcuts")
    type(java.awt.event.KeyEvent.VK_F2)
    check(studio.shortcuts.action("F2") == Action.LIGHT) { "new keys" }
    type(java.awt.event.KeyEvent.VK_ESCAPE)
    check(studio.ask == null) { "Escape" }
    type(java.awt.event.KeyEvent.VK_F2)
    check(studio.theme == dark) { "F2" }
    studio.usualKeys()
    for ((group, kind) in KINDS) {
        studio.ask = Ask.ADD
        delay(100)
        studio.addThing(group, "Not good", kind.templates[0])
        check(studio.ask == Ask.ADD && !studio.modified) { "a wrong ID was taken" }
        if (group == "blocks") snap("add")
        studio.addThing(group, "checked", kind.templates.last())
        check(studio.ask == null && studio.modified && studio.pick.group == group) { "adding to $group" }
        for (row in studio.properties) if (row.holds) studio.unfold(row.way)
        delay(200)
        if (group == "entities") snap("lists")
        studio.properties.filter { it.grows && !it.asks }.forEach { check(studio.add(it.way) != null) { "adding to ${it.way}" } }
        delay(100)
        while (studio.modified) studio.undo()
    }
    studio.addThing("items", "checked_gem", "bread")
    studio.ask = Ask.EXPORT
    delay(200)
    snap("export")
    for (target in TARGETS.keys) File(folder, target).let {
        it.mkdirs()
        studio.export(target, it.toPath())
        check(it.walk().any { file -> file.name == if (target == "datapack") "pack.mcmeta" else "checked_gem.png" }) { "exporting for $target" }
    }
    studio.removeThing()
    check(studio.things("items").none { OpenMod.nameOf(it) == "checked_gem" }) { "taking out" }
    while (studio.modified) studio.undo()
    for (group in GROUPS.values) for (i in studio.things(group).indices) {
        studio.pick(Pick(group, i))
        delay(20)
    }
    studio.pick(Pick())
    // Every loader, for every Minecraft that one of them has. The ones a loader doesn't have make no files
    for (version in TARGETS.values.flatMap { it.versions.orEmpty() }.distinct()) {
        studio.set("mc_version", version)
        for ((target, made) in TARGETS) File(folder, "$version/$target").let {
            it.mkdirs()
            studio.export(target, it.toPath())
            check(it.list()!!.isNotEmpty() == (made.versions == null || version in made.versions!!)) { "exporting for $target $version" }
        }
        delay(200)
        snap("minecraft-$version")
    }
    while (studio.modified) studio.undo()
    // A mod from the very start
    studio.set("version", "9.9.9")
    type('N'.code, ctrl)
    check(studio.ask == Ask.LEAVE) { "changes that would be lost" }
    delay(200)
    snap("leave")
    studio.leaveNow(saving = true)
    check(studio.ask == Ask.NEW && !studio.modified) { "saving first" }
    delay(200)
    snap("new")
    studio.new("4 eggs", "4 eggs")
    check(studio.ask == Ask.NEW) { "a wrong mod ID was taken" }
    studio.new("shiny_things", "Shiny Things")
    type('N'.code, ctrl)
    check(studio.ask == Ask.LEAVE) { "a new mod that isn't saved" }
    studio.escape()
    studio.addThing("blocks", "ruby_ore", "ore")
    delay(200)
    snap("started")
    studio.export("fabric", folder.toPath())
    check(File(folder, "shiny_things-fabric/build.gradle").exists()) { "exporting a new mod" }
    studio.open(File(folder, "mod.json").toPath())
    check(studio.properties.any { it.text == "9.9.9" }) { "the saved change" }
    val image = ImageBitmap(670, 560)
    val start = System.nanoTime()
    repeat(50) {
        androidx.compose.ui.graphics.drawscope.CanvasDrawScope().draw(Density(1f), LayoutDirection.Ltr, Canvas(image), Size(670f, 560f)) {
            paint(studio.picture, 0, Theme.DARK.sky, 1f, Offset.Zero)
        }
    }
    ("Drawing the village 50 times: ${(System.nanoTime() - start) / 5e7} ms each").let { println(it); File(folder, "drawing.txt").writeText(it + "\n") }
    File(folder, "result.txt").writeText("passed\n")
    println("CHECK PASSED")
    exitProcess(0)
} catch (e: Exception) {
    e.printStackTrace()
    File(folder, "result.txt").writeText(e.stackTraceToString())
    exitProcess(1)
}
