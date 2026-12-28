package mcstudio.desktop.fx

import javafx.animation.AnimationTimer
import javafx.application.Application
import javafx.application.Platform
import javafx.embed.swing.SwingFXUtils
import javafx.geometry.Orientation
import javafx.scene.Node
import javafx.scene.Scene
import javafx.scene.canvas.Canvas
import javafx.scene.control.*
import javafx.scene.control.cell.TextFieldTableCell
import javafx.scene.input.ClipboardContent
import javafx.scene.input.KeyCombination
import javafx.scene.input.TransferMode
import javafx.scene.layout.*
import javafx.scene.paint.Color
import javafx.stage.FileChooser
import javafx.stage.Screen
import javafx.stage.Stage
import javafx.util.Callback
import mcstudio.desktop.*
import java.io.File
import java.io.IOException
import java.nio.file.Path
import javax.imageio.ImageIO
import kotlin.math.pow

fun main(args: Array<String>) = Application.launch(StudioApp::class.java, *args)

class StudioApp : Application() {
    private var mod = OpenMod.example()
    private var pick = Pick()
    private var theme = Theme.DARK
    private var layout = Layout()
    private val checking get() = parameters.unnamed.firstOrNull() == "--check"  // a check starts the same way every time

    private lateinit var stage: Stage
    private val root = BorderPane()
    private val tree = TreeView<Entry>()
    private val filter = TextField().apply { promptText = "Search" }
    private val table = TableView<Property>()
    private val output = TextArea().apply { isEditable = false; isWrapText = true }
    private val caption = Label()
    private val picture = PictureView()
    private val undo = button("Undo") { step(mod.undo(), "Undid") }
    private val redo = button("Redo") { step(mod.redo(), "Did again") }
    private val panels = mapOf(
        Panel.EXPLORER to panel(Panel.EXPLORER, VBox(filter, tree.grow())),
        Panel.PROPERTIES to panel(Panel.PROPERTIES, table),
        Panel.OUTPUT to panel(Panel.OUTPUT, output),
    )
    private val middle = BorderPane(picture).apply {
        top = HBox(8.0, caption, Region().apply { HBox.setHgrow(this, Priority.ALWAYS) }, button("Turn") { picture.turns++; draw() },
            button("Fit") { picture.reset() }).apply { styleClass += "tools" }
    }

    private class Entry(val pick: Pick?, val text: String) {
        override fun toString() = text
    }

    override fun start(stage: Stage) {
        this.stage = stage
        root.top = ToolBar(
            button("Open") { open() }, button("Save") { save() }, Separator(), undo, redo, Separator(), button("Light / dark") { restyle(theme.other) },
        )
        buildTree()
        buildTable()
        if (!checking) layout = Layout.remembered()
        arrange()
        val screen = Screen.getPrimary().visualBounds
        stage.scene = Scene(root, minOf(1280.0, screen.width - 16), minOf(780.0, screen.height - 40))
        for ((keys, action) in listOf("Shortcut+O" to ::open, "Shortcut+S" to ::save, "Shortcut+Z" to undo::fire, "Shortcut+Y" to redo::fire))
            stage.scene.accelerators[KeyCombination.valueOf(keys)] = Runnable { action() }
        restyle(theme)
        say("This is the test mod that checks the Studio itself. Drag a panel by its title to move it. Drag the picture, or zoom with the wheel.")
        refresh()
        stage.show()
        tree.requestFocus()
        if (checking) check(File(parameters.unnamed.getOrElse(1) { "check" }))
    }

    // --- Panels ---

    private fun panel(panel: Panel, inside: Node): VBox = VBox(Label(panel.title).apply {
        styleClass += "title"
        maxWidth = Double.MAX_VALUE
        setOnDragDetected { event ->
            startDragAndDrop(TransferMode.MOVE).setContent(ClipboardContent().apply { putString(panel.name) })
            event.consume()
        }
    }, inside.grow()).apply { styleClass += "panel" }

    private fun arrange() {
        fun side(side: Side, how: Orientation): SplitPane? = layout.at(side).takeIf { it.isNotEmpty() }?.let { found ->
            SplitPane(*found.map { panels.getValue(it) }.toTypedArray()).apply { orientation = how }
        }
        val left = side(Side.LEFT, Orientation.VERTICAL)
        val right = side(Side.RIGHT, Orientation.VERTICAL)
        val bottom = side(Side.BOTTOM, Orientation.HORIZONTAL)
        val columns = SplitPane(*listOfNotNull(left, middle, right).toTypedArray())
        val rows = SplitPane(*listOfNotNull(columns, bottom).toTypedArray()).apply { orientation = Orientation.VERTICAL }
        columns.setDividerPositions(*listOfNotNull(left?.let { 0.2 }, right?.let { 0.74 }).toDoubleArray())
        rows.setDividerPositions(0.8)
        val goal = Region().apply { styleClass += "goal"; isManaged = false; isVisible = false; isMouseTransparent = true }
        rows.setOnDragOver { event ->
            if (event.dragboard.hasString()) event.acceptTransferModes(TransferMode.MOVE)
            val side = Layout.sideAt(event.x / rows.width, event.y / rows.height)
            goal.isVisible = side != null
            when (side) {
                Side.LEFT -> goal.resizeRelocate(0.0, 0.0, rows.width * 0.28, rows.height)
                Side.RIGHT -> goal.resizeRelocate(rows.width * 0.72, 0.0, rows.width * 0.28, rows.height)
                Side.BOTTOM -> goal.resizeRelocate(0.0, rows.height * 0.72, rows.width, rows.height * 0.28)
                null -> Unit
            }
            event.consume()
        }
        rows.setOnDragExited { goal.isVisible = false }
        rows.setOnDragDropped { event ->
            val panel = Panel.entries.find { it.name == event.dragboard.string }
            val side = Layout.sideAt(event.x / rows.width, event.y / rows.height)
            if (panel != null && side != null) Platform.runLater { move(panel, side) }
            event.isDropCompleted = true
        }
        root.center = StackPane(rows, goal)
    }

    private fun move(panel: Panel, side: Side) {
        layout = layout.move(panel, side)
        if (!checking) layout.remember()
        arrange()
    }

    // --- The explorer and the properties ---

    private fun buildTree() {
        tree.isShowRoot = false
        filter.textProperty().addListener { _ -> fillTree() }
        tree.selectionModel.selectedItemProperty().addListener { _, _, item ->
            item?.value?.pick?.takeIf { it != pick }?.let { pick = it; details(); draw() }
        }
    }

    private fun fillTree() {
        val opened = tree.root?.children.orEmpty().filter { it.isExpanded }.map { it.value.text.substringBefore(" (") }.toSet()
        val search = filter.text.trim()
        val top = TreeItem(Entry(null, ""))
        var chosen: TreeItem<Entry>? = TreeItem(Entry(Pick(), mod.name)).also { top.children += it }
        for ((title, group) in GROUPS) {
            val found = mod.things(group).mapIndexed { i, thing -> Entry(Pick(group, i), OpenMod.nameOf(thing)) }.filter { search in it.text }
            if (search.isNotEmpty() && found.isEmpty()) continue
            val parent = TreeItem(Entry(null, "$title (${found.size})"))
            parent.children += found.map { TreeItem(it) }
            parent.children.find { it.value.pick == pick }?.let { chosen = it }
            parent.isExpanded = search.isNotEmpty() || title in opened || pick.group == group
            top.children += parent
        }
        tree.root = top
        tree.selectionModel.select(chosen)
        val row = tree.selectionModel.selectedIndex
        if (row > 5) tree.scrollTo(row - 5)
    }

    private fun buildTable() {
        table.isEditable = true
        table.columnResizePolicy = TableView.CONSTRAINED_RESIZE_POLICY_FLEX_LAST_COLUMN
        table.columns += TableColumn<Property, String>("Property").apply {
            setCellValueFactory { javafx.beans.property.SimpleStringProperty(it.value.name) }
            prefWidth = 130.0
        }
        table.columns += TableColumn<Property, String>("Double-click to change").apply {
            setCellValueFactory { javafx.beans.property.SimpleStringProperty(it.value.text) }
            val fields = TextFieldTableCell.forTableColumn<Property>()
            cellFactory = Callback { column -> fields.call(column) }
            setOnEditStart { if (!it.rowValue.editable) Platform.runLater { say("${it.rowValue.name} can't be changed here yet."); details() } }
            setOnEditCommit { set(it.rowValue.name, it.newValue) }
        }
        table.setRowFactory {
            object : TableRow<Property>() {
                override fun updateItem(item: Property?, empty: Boolean) {
                    super.updateItem(item, empty)
                    styleClass -= "fixed"
                    if (item?.editable == false) styleClass += "fixed"
                }
            }
        }
    }

    private fun details() {
        table.items.setAll(mod.properties(pick))
    }

    private fun set(name: String, text: String) = attempt {
        mod.set(pick, name, text)
        refresh()
    }

    private fun refresh() {
        fillTree()
        details()
        draw()
        undo.isDisable = mod.undoLabel == null
        redo.isDisable = mod.redoLabel == null
        stage.title = "${if (mod.modified) "* " else ""}${mod.name} - Minecraft Studio (JavaFX)"
    }

    private fun draw() {
        val now = pictureOf(mod, pick, picture.turns)
        caption.text = now.caption
        picture.show(now)
    }

    // --- The buttons ---

    private fun chooser() = FileChooser().apply {
        extensionFilters += FileChooser.ExtensionFilter("Mod projects", "*.json")
        initialFileName = "${mod.mod["mod_id"]}.json"
    }

    private fun open() {
        chooser().showOpenDialog(stage)?.let { file -> attempt { openFile(file.toPath()) } }
    }

    private fun openFile(file: Path) {
        mod = OpenMod.open(file)
        pick = Pick()
        refresh()
        say("Opened $file")
    }

    private fun save() {
        val file = mod.file ?: chooser().showSaveDialog(stage)?.toPath() ?: return
        attempt { saveTo(file) }
    }

    private fun saveTo(file: Path) {
        mod.save(file)
        refresh()
        say("Saved $file")
    }

    private fun step(label: String?, what: String) {
        if (label == null) return
        refresh()
        say("$what: $label")
    }

    private fun attempt(action: () -> Unit) = try {
        action()
    } catch (e: IOException) {
        say("That didn't work: ${e.message}")
    } catch (e: IllegalArgumentException) {
        details()
        say(e.message.orEmpty())
    }

    private fun say(text: String) = output.appendText(text + "\n")

    private fun restyle(to: Theme) {
        theme = to
        root.style = "-fx-base: ${hex(to.raised)}; -fx-background: ${hex(to.panel)}; -fx-control-inner-background: ${hex(to.field)};" +
            "-fx-accent: ${hex(to.accent)}; -fx-focus-color: ${hex(to.accent)}; -fx-faint-focus-color: transparent; -fx-box-border: ${hex(to.line)};" +
            "-fx-text-background-color: ${hex(to.text)}; -fx-font-size: 13px;"
        stage.scene.stylesheets.setAll("data:text/css," + java.net.URLEncoder.encode(CSS, "utf-8").replace("+", "%20"))
        picture.sky = to.sky
    }

    // --- Trying everything out ---

    private fun check(folder: File) {
        folder.mkdirs()
        fun snap(name: String) = ImageIO.write(SwingFXUtils.fromFXImage(root.snapshot(null, null), null), "png", File(folder, "$name.png"))
        val steps = ArrayDeque<() -> Unit>()
        steps += { snap("dark") }
        steps += { pick = Pick("entities", mod.things("entities").indexOfFirst(::huntsChickens)); refresh() }
        steps += { set("height", "tall"); check(!mod.modified) { "a wrong value was taken" } }
        steps += { set("height", "2.5"); restyle(Theme.LIGHT); move(Panel.PROPERTIES, Side.LEFT) }
        steps += { snap("light"); undo.fire(); check(!mod.modified) { "undo" }; redo.fire(); check(mod.modified) { "redo" } }
        steps += { filter.text = "gem"; check(tree.root.children.size > 1) { "search" }; filter.text = "" }
        steps += { File(folder, "mod.json").toPath().let { saveTo(it); openFile(it) }; check(!mod.modified) { "save and open" } }
        for (group in GROUPS.values) steps += { mod.things(group).indices.forEach { pick = Pick(group, it); refresh() } }
        steps += { pick = Pick(); refresh(); ("Drawing the village 50 times: ${picture.time(50)} ms each").let { println(it); File(folder, "drawing.txt").writeText(it + "\n") } }
        steps += { File(folder, "result.txt").writeText("passed\n"); println("CHECK PASSED"); Platform.exit() }
        Thread.currentThread().setUncaughtExceptionHandler { _, e -> e.printStackTrace(); File(folder, "result.txt").writeText(e.stackTraceToString()); Runtime.getRuntime().halt(1) }
        object : AnimationTimer() {
            private var frame = 0
            override fun handle(now: Long) {
                if (++frame % 10 == 0) steps.removeFirstOrNull()?.invoke()
            }
        }.start()
    }
}

private fun button(text: String, action: () -> Unit) = Button(text).apply { setOnAction { action() }; isFocusTraversable = false }

private fun <T : Node> T.grow(): T = apply { VBox.setVgrow(this, Priority.ALWAYS) }

/** The picture in the middle: drag to move it, turn the wheel to zoom. */
private class PictureView : Pane() {
    private val canvas = Canvas()
    private var shown: Picture = Picture.Nothing("")
    private var zoom = 1.0
    private var moveX = 0.0
    private var moveY = 0.0
    private var from = 0.0 to 0.0
    private var frame = 0
    var turns = 0
    var sky = Theme.DARK.sky
        set(value) { field = value; paint() }

    init {
        children += canvas
        minWidth = 100.0
        minHeight = 100.0
        canvas.widthProperty().bind(widthProperty())
        canvas.heightProperty().bind(heightProperty())
        widthProperty().addListener { _ -> paint() }
        heightProperty().addListener { _ -> paint() }
        setOnMousePressed { from = it.x - moveX to it.y - moveY }
        setOnMouseDragged { moveX = it.x - from.first; moveY = it.y - from.second; paint() }
        setOnScroll {
            val by = 1.0015.pow(it.deltaY)
            zoom *= by
            moveX = (it.x - width / 2) * (1 - by) + moveX * by
            moveY = (it.y - height / 2) * (1 - by) + moveY * by
            paint()
        }
        object : AnimationTimer() {
            private var last = 0L
            override fun handle(now: Long) {
                if (shown is Picture.Sparkles && now - last >= 50_000_000) { last = now; frame++; paint() }
            }
        }.start()
    }

    fun show(picture: Picture) {
        shown = picture
        frame = 0
        reset()
    }

    fun reset() {
        zoom = 1.0
        moveX = 0.0
        moveY = 0.0
        paint()
    }

    fun time(times: Int): Double {
        val start = System.nanoTime()
        repeat(times) { paint(); canvas.snapshot(null, null) }
        return (System.nanoTime() - start) / 1e6 / times
    }

    private fun paint() {
        val g = canvas.graphicsContext2D
        if (width < 1 || height < 1) return
        val picture = shown
        g.fill = color(if (picture is Picture.Sparkles) NIGHT else sky)
        g.fillRect(0.0, 0.0, width, height)
        when (picture) {
            is Picture.Shapes -> {
                val fit = fit(picture.shapes, width, height)
                val xs = DoubleArray(4)
                val ys = DoubleArray(4)
                g.lineWidth = 1.0
                for (shape in picture.shapes) {
                    for (i in 0..3) {
                        xs[i] = ((shape.xs[i] * fit.size + fit.right) - width / 2) * zoom + width / 2 + moveX
                        ys[i] = ((shape.ys[i] * fit.size + fit.down) - height / 2) * zoom + height / 2 + moveY
                    }
                    g.fill = color(shape.color)
                    g.stroke = color(if (fit.size * zoom < 5) shape.color else shade(shape.color, 0.93))
                    g.fillPolygon(xs, ys, 4)
                    g.strokePolygon(xs, ys, 4)
                }
            }
            is Picture.Sparkles -> {
                val size = minOf(width, height) / 9 * zoom
                for (dot in picture.frames[frame % picture.frames.size]) {
                    g.fill = color(mix(dot.color, NIGHT, dot.alpha))
                    g.fillRect(width / 2 + across(dot.x, dot.z) * size + moveX - size / 16, height * 0.55 + down(dot.x, dot.y, dot.z) * size + moveY - size / 16, size / 8, size / 8)
                }
            }
            is Picture.Nothing -> {
                g.fill = color(0x33475A)
                g.fillText(picture.caption, 20.0, 30.0)
            }
        }
    }

    private companion object {
        const val NIGHT = 0x1C2230
        val colors = HashMap<Int, Color>()
        fun color(value: Int): Color = colors.getOrPut(value) { Color.rgb(value shr 16 and 255, value shr 8 and 255, value and 255) }
    }
}

private const val CSS = """
.panel > .title { -fx-padding: 6 10; -fx-font-weight: bold; -fx-background-color: -fx-base; -fx-cursor: move; }
.goal { -fx-background-color: -fx-accent; -fx-opacity: 0.3; }
.text-field { -fx-prompt-text-fill: derive(-fx-text-background-color, -40%); }
.tools { -fx-padding: 5 8; -fx-alignment: center-left; -fx-background-color: -fx-background; }
.split-pane { -fx-padding: 0; -fx-background-insets: 0; }
.split-pane-divider { -fx-padding: 0 2; }
.tree-view, .table-view, .text-area { -fx-background-insets: 0; -fx-padding: 0; }
.fixed .table-cell { -fx-opacity: 0.6; }
.tree-cell:filled:selected { -fx-background-color: -fx-accent; -fx-text-fill: white; }
.table-row-cell:filled:selected { -fx-background-color: -fx-accent; }
.table-row-cell:filled:selected .table-cell { -fx-text-fill: white; }
.tree-cell:filled:selected .arrow { -fx-background-color: white; }
"""
