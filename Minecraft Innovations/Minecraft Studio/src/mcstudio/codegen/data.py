"""Java for typed data fields: how each type is declared, saved and sent."""

from __future__ import annotations

from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.java import JavaWriter, to_java_string
from mcstudio.model.data import DataField, DataType

# Type -> (Java type, name in CompoundTag's methods, name in FriendlyByteBuf's methods)
_TYPES = {
    DataType.BOOLEAN: ("boolean", "Boolean", "Boolean"),
    DataType.INTEGER: ("int", "Int", "VarInt"),
    DataType.LONG: ("long", "Long", "VarLong"),
    DataType.DECIMAL: ("float", "Float", "Float"),
    DataType.TEXT: ("String", "String", "Utf"),
    DataType.BLOCK_POS: ("BlockPos", "Long", "BlockPos"),
}


def java_type(field: DataField) -> str:
    return _TYPES[field.data_type][0]


def imports(fields: list[DataField]) -> list[str]:
    return ["net.minecraft.core.BlockPos"] if any(f.data_type == DataType.BLOCK_POS for f in fields) else []


def default_value(field: DataField) -> str:
    value = field.default
    match field.data_type:
        case DataType.BOOLEAN:
            return "true" if value else "false"
        case DataType.INTEGER:
            return str(value or 0)
        case DataType.LONG:
            return f"{value or 0}L"
        case DataType.DECIMAL:
            return f"{float(value or 0)}f"
        case DataType.TEXT:
            return to_java_string(value or "")
    return "BlockPos.ZERO"


def write_save(w: JavaWriter, fields: list[DataField], tag: str = "tag") -> None:
    for f in fields:
        value = f"{f.java_name}.asLong()" if f.data_type == DataType.BLOCK_POS else f.java_name
        w.line(f"{tag}.put{_TYPES[f.data_type][1]}({to_java_string(f.name)}, {value});")


def write_load(w: JavaWriter, fields: list[DataField], version: McVersion, tag: str = "tag") -> None:
    """Read each field. One that an older save doesn't have keeps its default."""
    for f in fields:
        key = to_java_string(f.name)
        value = f"{tag}.get{_TYPES[f.data_type][1]}({key})"
        if version.newer:
            before = f"{f.java_name}.asLong()" if f.data_type == DataType.BLOCK_POS else f.java_name
            value = f"{tag}.get{_TYPES[f.data_type][1]}Or({key}, {before})"
        if f.data_type == DataType.BLOCK_POS:
            value = f"BlockPos.of({value})"
        known = "" if version.newer else f"if ({tag}.contains({key})) "
        w.line(f"{known}{f.java_name} = {value};")


def buffer_write(field: DataField, buffer: str = "buffer") -> str:
    return f"{buffer}.write{_TYPES[field.data_type][2]}({field.java_name})"


def buffer_read(field: DataField, buffer: str = "buffer") -> str:
    return f"{buffer}.read{_TYPES[field.data_type][2]}()"


def write_accessors(w: JavaWriter, fields: list[DataField], changed: str = "") -> None:
    """A getter and a setter for each field. ``changed`` runs after a new value is set."""
    for f in fields:
        w.line()
        w.open_block(f"public {java_type(f)} get{f.java_suffix}()")
        w.line(f"return {f.java_name};")
        w.close_block()
        w.line()
        w.open_block(f"public void set{f.java_suffix}({java_type(f)} {f.java_name})")
        w.line(f"this.{f.java_name} = {f.java_name};")
        if changed:
            w.line(changed)
        w.close_block()
