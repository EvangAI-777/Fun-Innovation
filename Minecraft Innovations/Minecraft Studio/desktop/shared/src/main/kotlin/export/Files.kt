package mcstudio.export

import mcstudio.desktop.Json
import mcstudio.model.*
import java.io.ByteArrayOutputStream
import java.io.DataOutputStream
import java.nio.file.Path
import java.util.zip.CRC32
import java.util.zip.Deflater
import java.util.zip.DeflaterOutputStream
import kotlin.io.path.createParentDirectories
import kotlin.io.path.writeBytes

/** What an export is made of, by path. Nothing is on the disk until [write]. */
class Files {
    private val found = linkedMapOf<String, ByteArray>()
    val all: Map<String, ByteArray> get() = found

    fun bytes(path: String, content: ByteArray) {
        found[path] = content
    }

    fun text(path: String, content: String) = bytes(path, content.toByteArray())

    fun json(path: String, data: Thing) = text(path, Json.write(data) + "\n")

    fun write(folder: Path) = found.forEach { (path, content) -> folder.resolve(path).createParentDirectories().writeBytes(content) }
}

/** A PNG picture. The pixels are red, green, blue and alpha for each one, row by row. */
fun png(width: Int, height: Int, pixels: ByteArray): ByteArray {
    require(pixels.size == width * height * 4) { "${width}x$height needs ${width * height * 4} bytes, got ${pixels.size}" }

    fun bytes(write: DataOutputStream.() -> Unit) = ByteArrayOutputStream().also { DataOutputStream(it).write() }.toByteArray()
    val rows = ByteArrayOutputStream()
    DeflaterOutputStream(rows, Deflater(Deflater.BEST_COMPRESSION)).use {
        for (y in 0 until height) {
            it.write(0)  // the row is as it is, without a filter
            it.write(pixels, y * width * 4, width * 4)
        }
    }
    val size = bytes {
        writeInt(width)
        writeInt(height)
        write(byteArrayOf(8, 6, 0, 0, 0))  // 8 bits for each of the four
    }
    return bytes {
        write(byteArrayOf(0x89.toByte()) + "PNG\r\n\u001a\n".toByteArray())
        for ((kind, data) in listOf("IHDR" to size, "IDAT" to rows.toByteArray(), "IEND" to ByteArray(0))) {
            val chunk = kind.toByteArray() + data
            writeInt(data.size)
            write(chunk)
            writeInt(CRC32().apply { update(chunk) }.value.toInt())
        }
    }
}
