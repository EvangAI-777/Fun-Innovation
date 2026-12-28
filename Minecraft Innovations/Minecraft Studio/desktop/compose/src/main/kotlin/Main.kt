package mcstudio.desktop.compose

import androidx.compose.foundation.*
import androidx.compose.foundation.gestures.detectDragGestures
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
import mcstudio.desktop.*
import java.awt.Cursor
import java.awt.FileDialog
import java.awt.Frame
import java.io.File
import java.io.IOException
import java.nio.file.Path
import javax.imageio.ImageIO
import kotlin.math.pow
import kotlin.system.exitProcess

/** 1280 x 780, or what the screen has room for. */
fun startSize(): DpSize {
    val room = java.awt.GraphicsEnvironment.getLocalGraphicsEnvironment().maximumWindowBounds
    return DpSize(minOf(1280, room.width).dp, minOf(780, room.height).dp)
}

fun main(args: Array<String>) = application {
    val checking = args.firstOrNull() == "--check"  // a check starts the same way every time
    val studio = remember { Studio().apply { if (!checking) layout = Layout.remembered() } }
    Window(
        onCloseRequest = ::exitApplication,
        title = "${if (studio.modified) "* " else ""}${studio.name} - Minecraft Studio (Compose)",
        state = rememberWindowState(position = WindowPosition(Alignment.Center), size = startSize()),
        onPreviewKeyEvent = { key ->
            val action = if (key.type == KeyEventType.KeyDown && (key.isCtrlPressed || key.isMetaPressed)) when (key.key) {
                Key.O -> { { studio.open(null) } }
                Key.S -> { { studio.save(null) } }
                Key.Z -> studio::undo
                Key.Y -> studio::redo
                else -> null
            } else null
            action?.invoke()
            action != null
        },
    ) {
        StudioWindow(studio)
        if (checking) LaunchedEffect(Unit) { check(studio, File(args.getOrElse(1) { "check" }), window) }
    }
}

/** What the window shows. Changing any of it redraws whatever uses it. */
class Studio {
    private var mod = OpenMod.example()
    private var changes by mutableStateOf(0)  // the mod itself doesn't know about Compose, so this says when to look again
    var pick by mutableStateOf(Pick())
    var theme by mutableStateOf(Theme.DARK)
    var layout by mutableStateOf(Layout())
    var search by mutableStateOf("")
    var turns by mutableStateOf(0)
    var zoom by mutableStateOf(1f)
    var move by mutableStateOf(Offset.Zero)
    val opened = mutableStateMapOf<String, Boolean>()
    val output = mutableStateListOf(
        "This is the test mod that checks the Studio itself. Drag a panel by its title to move it. Drag the picture, or zoom with the wheel.")

    private fun <T> look(what: OpenMod.() -> T): T = changes.let { mod.what() }

    val name get() = look { name }
    val modified get() = look { modified }
    val undoLabel get() = look { undoLabel }
    val redoLabel get() = look { redoLabel }
    val properties get() = look { properties(pick) }
    val picture by derivedStateOf { look { pictureOf(this, pick, turns) } }

    fun things(group: String) = look { things(group) }

    fun pick(to: Pick) {
        pick = to
        fit()
    }

    fun fit() {
        zoom = 1f
        move = Offset.Zero
    }

    fun set(property: String, text: String) = attempt { mod.set(pick, property, text) }

    fun undo() = step(mod.undo(), "Undid")

    fun redo() = step(mod.redo(), "Did again")

    private fun step(label: String?, what: String) {
        changes++
        if (label != null) say("$what: $label")
    }

    fun open(from: Path?) = attempt {
        val file = from ?: choose("Open", FileDialog.LOAD) ?: return
        mod = OpenMod.open(file)
        pick(Pick())
        say("Opened $file")
    }

    fun save(to: Path?) = attempt {
        val file = to ?: mod.file ?: choose("Save", FileDialog.SAVE) ?: return
        mod.save(file)
        say("Saved $file")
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
    fun side(at: Offset) = (at - corner).let { Layout.sideAt(it.x / size.width.toDouble(), it.y / size.height.toDouble()) }

    val panel: @Composable (Panel) -> Unit = { which ->
        PanelFrame(which, { dragged = which to it }, {
            dragged?.let { (panel, at) -> side(at)?.let { studio.layout = studio.layout.move(panel, it).also(Layout::remember) } }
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
        }
    }
}

@Composable
private fun Tools(studio: Studio) = Row(
    Modifier.fillMaxWidth().background(color(studio.theme.raised)).padding(6.dp), Arrangement.spacedBy(6.dp), Alignment.CenterVertically,
) {
    Press("Open") { studio.open(null) }
    Press("Save") { studio.save(null) }
    Spacer(Modifier.width(10.dp))
    Press("Undo", studio.undoLabel != null) { studio.undo() }
    Press("Redo", studio.redoLabel != null) { studio.redo() }
    Spacer(Modifier.width(10.dp))
    Press("Light / dark") { studio.theme = studio.theme.other }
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
    var changing by remember(studio.pick) { mutableStateOf<String?>(null) }
    val list = rememberLazyListState()
    Scrolled(list) {
        LazyColumn(Modifier.fillMaxSize(), list) {
            items(studio.properties, { it.name }) { property ->
                Row(Modifier.fillMaxWidth().heightIn(min = 27.dp).border(0.5.dp, color(theme.line)).combinedClickable(onDoubleClick = {
                    if (property.editable) changing = property.name else studio.say("${property.name} can't be changed here yet.")
                }, onClick = {}), verticalAlignment = Alignment.CenterVertically) {
                    Write(property.name, Modifier.width(130.dp).padding(8.dp, 4.dp), if (property.editable) theme.text else theme.soft)
                    if (changing == property.name) Editor(property.text) { text ->
                        changing = null
                        if (text != null) studio.set(property.name, text)
                    } else Write(property.text, Modifier.padding(8.dp, 4.dp), if (property.editable) theme.text else theme.soft)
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
private fun Press(text: String, enabled: Boolean = true, click: () -> Unit) = Write(
    text, Modifier.alpha(if (enabled) 1f else 0.4f).background(color(LocalTheme.current.line)).clickable(enabled, onClick = click).padding(12.dp, 5.dp))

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
    studio.layout = studio.layout.move(Panel.PROPERTIES, Side.LEFT)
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
    for (group in GROUPS.values) for (i in studio.things(group).indices) {
        studio.pick(Pick(group, i))
        delay(20)
    }
    studio.pick(Pick())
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
