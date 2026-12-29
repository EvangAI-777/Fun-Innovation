package mcstudio.codegen

import mcstudio.model.*

/** Java for a typed value: its type, and its name in the methods of CompoundTag and of FriendlyByteBuf. */
private enum class JavaType(val java: String, val tag: String, val buffer: String) {
    BOOLEAN("boolean", "Boolean", "Boolean"), INTEGER("int", "Int", "VarInt"), LONG("long", "Long", "VarLong"),
    DECIMAL("float", "Float", "Float"), TEXT("String", "String", "Utf"), BLOCK_POS("BlockPos", "Long", "BlockPos"),
}

private val DataField.type get() = JavaType.valueOf(dataType.name)
val DataField.javaType: String get() = type.java

fun importsOf(fields: List<DataField>): List<String> =
    if (fields.any { it.dataType == DataType.BLOCK_POS }) listOf("net.minecraft.core.BlockPos") else emptyList()

/** A number as Java's float: 2 is 2.0f. */
/** The number as the file has it, for Java. */
internal fun float(number: Any?): String = "${(number as Number).shown}f"

/** The same, but always with a dot: 1.0f. */
internal fun decimal(number: Any?): String = "${(number as Number).d.shown}f"

/** A value as text, with numbers the way Python shows them. */
internal fun plain(value: Any?): String = if (value is Number) value.shown else value.toString()

val DataField.defaultJava: String
    get() {
        val value = default.takeIf { it.given }
        return when (dataType) {
            DataType.BOOLEAN -> (value != null).toString()
            DataType.INTEGER -> plain(value ?: 0)
            DataType.LONG -> "${plain(value ?: 0)}L"
            DataType.DECIMAL -> decimal(value ?: 0)
            DataType.TEXT -> toJavaString(plain(value ?: ""))
            DataType.BLOCK_POS -> "BlockPos.ZERO"
        }
    }

fun writeSave(w: JavaWriter, fields: List<DataField>, tag: String = "tag") {
    for (f in fields) {
        val value = if (f.dataType == DataType.BLOCK_POS) "${f.javaName}.asLong()" else f.javaName
        w.line("$tag.put${f.type.tag}(${toJavaString(f.name)}, $value);")
    }
}

/** Reads each field. One that an older save doesn't have keeps its default. */
fun writeLoad(w: JavaWriter, fields: List<DataField>, version: McVersion, tag: String = "tag") {
    for (f in fields) {
        val key = toJavaString(f.name)
        val position = f.dataType == DataType.BLOCK_POS
        val before = if (position) "${f.javaName}.asLong()" else f.javaName
        val read = "$tag.get${f.type.tag}${if (version.newer) "Or($key, $before)" else "($key)"}"
        w.line("${if (version.newer) "" else "if ($tag.contains($key)) "}${f.javaName} = ${if (position) "BlockPos.of($read)" else read};")
    }
}

/** Java that puts the field into a buffer. `of` is where the value is, if it isn't a variable. */
fun bufferWrite(field: DataField, of: String = ""): String = "buffer.write${field.type.buffer}($of${field.javaName})"

fun bufferRead(field: DataField): String = "buffer.read${field.type.buffer}()"

/** A getter and a setter for each field. `changed` runs after a new value is set. */
fun writeAccessors(w: JavaWriter, fields: List<DataField>, changed: String = "") {
    for (f in fields) {
        w.line()
        w.block("public ${f.javaType} get${f.javaSuffix}()") { w.line("return ${f.javaName};") }
        w.line()
        w.block("public void set${f.javaSuffix}(${f.javaType} ${f.javaName})") {
            w.line("this.${f.javaName} = ${f.javaName};")
            if (changed.isNotEmpty()) w.line(changed)
        }
    }
}
