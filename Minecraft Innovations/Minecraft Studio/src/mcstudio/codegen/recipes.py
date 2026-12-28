"""Recipe Java codegen -- what recipe files can't do by themselves."""

from __future__ import annotations

from mcstudio.codegen import data
from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.java import JavaWriter, to_java_string
from mcstudio.model.project import ModProject
from mcstudio.model.recipe import CustomRecipeType, SmithingRecipe
from mcstudio.model.data import DataField, DataType

NBT_SERIALIZER = "with_nbt"
SMITHING_SERIALIZER = "smithing_with_nbt"
_CRAFTING = "net.minecraft.world.item.crafting"
# Names the fields of a recipe type can't have, because the Java class or every recipe file has them already
RESERVED_FIELDS = {"ingredients", "result", "id", "type", "conditions"}
MAX_FIELDS = 14  # Minecraft reads at most 16 parts at once, and two are the ingredients and the result
_CODECS = {
    DataType.BOOLEAN: "Codec.BOOL", DataType.INTEGER: "Codec.INT", DataType.LONG: "Codec.LONG",
    DataType.DECIMAL: "Codec.FLOAT", DataType.TEXT: "Codec.STRING", DataType.BLOCK_POS: "BlockPos.CODEC",
}
_JSON_READERS = {
    DataType.BOOLEAN: "getAsBoolean", DataType.INTEGER: "getAsInt", DataType.LONG: "getAsLong",
    DataType.DECIMAL: "getAsFloat", DataType.TEXT: "getAsString",
}


def nbt_serializers(project: ModProject, mc: McVersion) -> list[tuple[str, str]]:
    """Name and Java class of each serializer that ``result_nbt`` needs.

    Before 1.21 a recipe file had no place for extra data on what it makes. Smithing tables also replace the result's data
    with that of the old item, so they need a recipe that adds it afterwards.
    """
    recipes = [] if mc.modern else [r for r in project.recipes if getattr(r, "result_nbt", "")]
    smithing = [isinstance(r, SmithingRecipe) for r in recipes]
    return [(NBT_SERIALIZER, "WithNbt")] * (not all(smithing)) + [(SMITHING_SERIALIZER, "SmithingWithNbtSerializer")] * any(smithing)


def write_nbt_serializers(w: JavaWriter, project: ModProject, mc: McVersion) -> None:
    for name, _ in nbt_serializers(project, mc):
        (_write_smithing if name == SMITHING_SERIALIZER else _write_with_nbt)(w, mc)


def wrap_with_nbt(project: ModProject, recipe, data: dict) -> dict:
    """The recipe file for one of these serializers, made from Minecraft's own."""
    if isinstance(recipe, SmithingRecipe):
        return data | {"type": f"{project.mod_id}:{SMITHING_SERIALIZER}", "nbt": recipe.result_nbt}
    return {"type": f"{project.mod_id}:{NBT_SERIALIZER}", "recipe": data, "nbt": recipe.result_nbt}


def _write_smithing(w: JavaWriter, mc: McVersion) -> None:
    w.add_import(
        "net.minecraft.core.RegistryAccess", "net.minecraft.nbt.CompoundTag", "net.minecraft.nbt.TagParser",
        "net.minecraft.network.FriendlyByteBuf", "net.minecraft.world.Container", "net.minecraft.world.item.ItemStack",
        f"{_CRAFTING}.Ingredient", f"{_CRAFTING}.RecipeSerializer", f"{_CRAFTING}.SmithingTransformRecipe",
    )
    old = not mc.at_least("1.20.2")
    id_type, id_name = ("ResourceLocation id, ", "id, ") if old else ("", "")
    parts = ("template", "base", "addition")
    w.line()
    w.line("/** A smithing recipe that puts a tag on what it makes, on top of what the old item had. */")
    w.open_block("private static class SmithingWithNbt extends SmithingTransformRecipe")
    w.line("private final CompoundTag tag;")
    w.line()
    w.open_block(f"SmithingWithNbt({id_type}{', '.join(f'Ingredient {p}' for p in parts)}, ItemStack result, CompoundTag tag)")
    w.line(f"super({id_name}{', '.join(parts)}, result);")
    w.line("this.tag = tag;")
    w.line("result.setTag(tag);")
    w.close_block()
    w.line()
    w.line("@Override")
    w.open_block("public ItemStack assemble(Container container, RegistryAccess registries)")
    w.line("ItemStack made = super.assemble(container, registries);")
    w.line("made.getOrCreateTag().merge(tag);")
    w.line("return made;")
    w.close_block()
    w.close_block()
    w.line()
    w.open_block("private static class SmithingWithNbtSerializer implements RecipeSerializer<SmithingWithNbt>")
    if old:
        w.add_import(
            "com.google.gson.JsonObject", "com.google.gson.JsonSyntaxException", "com.mojang.brigadier.exceptions.CommandSyntaxException",
            "net.minecraft.resources.ResourceLocation", "net.minecraft.util.GsonHelper", f"{_CRAFTING}.ShapedRecipe",
        )
        w.line("@Override")
        w.open_block("public SmithingWithNbt fromJson(ResourceLocation id, JsonObject json)")
        w.open_block("try")
        w.line("return new SmithingWithNbt(id,")
        for part in parts:
            w.line(f'    Ingredient.fromJson(GsonHelper.getNonNull(json, "{part}")),')
        w.line('    ShapedRecipe.itemStackFromJson(GsonHelper.getAsJsonObject(json, "result")),')
        w.line('    TagParser.parseTag(GsonHelper.getAsString(json, "nbt")));')
        w.close_block()
        _write_bad_nbt(w)
        w.close_block()
    else:
        w.add_import(
            "com.mojang.serialization.Codec", "com.mojang.serialization.codecs.RecordCodecBuilder",
            "net.minecraft.core.registries.BuiltInRegistries",
        )
        w.line("private static final Codec<SmithingWithNbt> CODEC = RecordCodecBuilder.create(recipe -> recipe.group(")
        for part in parts:
            w.line(f'    Ingredient.CODEC.fieldOf("{part}").forGetter(r -> Ingredient.EMPTY),')
        w.line('    BuiltInRegistries.ITEM.byNameCodec().fieldOf("item").codec().xmap(ItemStack::new, ItemStack::getItem)')
        w.line('        .fieldOf("result").forGetter(r -> r.getResultItem(RegistryAccess.EMPTY)),')
        w.line('    TagParser.AS_CODEC.fieldOf("nbt").forGetter(r -> r.tag)')
        w.line(").apply(recipe, SmithingWithNbt::new));")
        w.line()
        w.line("@Override")
        w.open_block("public Codec<SmithingWithNbt> codec()")
        w.line("return CODEC;")
        w.close_block()
    _write_never_sent(w, "SmithingWithNbt", id_type)


def _write_bad_nbt(w: JavaWriter) -> None:
    w.open_block("catch (CommandSyntaxException e)")
    w.line('throw new JsonSyntaxException("The nbt of the result can\'t be read", e);')
    w.close_block()


def _write_never_sent(w: JavaWriter, recipe_type: str, id_type: str) -> None:
    w.line()
    w.line("// Minecraft sends these to players as its own kind of recipe, so these two are never used")
    w.line("@Override")
    w.open_block(f"public {recipe_type} fromNetwork({id_type}FriendlyByteBuf buffer)")
    w.line("throw new UnsupportedOperationException();")
    w.close_block()
    w.line()
    w.line("@Override")
    w.open_block(f"public void toNetwork(FriendlyByteBuf buffer, {recipe_type} recipe)")
    w.line("throw new UnsupportedOperationException();")
    w.close_block()
    w.close_block()


def _write_with_nbt(w: JavaWriter, mc: McVersion) -> None:
    """A serializer that reads one of Minecraft's own recipes, and puts a tag on what it makes.

    What it returns is still Minecraft's own recipe, so crafting tables, furnaces and the recipe book treat it as usual.
    """
    w.add_import(
        "net.minecraft.core.RegistryAccess", "net.minecraft.nbt.CompoundTag", "net.minecraft.nbt.TagParser",
        "net.minecraft.network.FriendlyByteBuf", f"{_CRAFTING}.Recipe", f"{_CRAFTING}.RecipeSerializer",
    )
    old = not mc.at_least("1.20.2")
    name = "ResourceLocation id, " if old else ""
    w.line()
    w.line("/** Reads one of Minecraft's own recipes, and puts a tag on what it makes. */")
    w.open_block("private static class WithNbt implements RecipeSerializer<Recipe<?>>")
    if old:
        w.add_import(
            "com.google.gson.JsonObject", "com.google.gson.JsonSyntaxException", "com.mojang.brigadier.exceptions.CommandSyntaxException",
            "net.minecraft.resources.ResourceLocation", "net.minecraft.util.GsonHelper", f"{_CRAFTING}.RecipeManager",
        )
        w.line("@Override")
        w.open_block("public Recipe<?> fromJson(ResourceLocation id, JsonObject json)")
        w.open_block("try")
        w.line('CompoundTag tag = TagParser.parseTag(GsonHelper.getAsString(json, "nbt"));')
        w.line('return addTag(RecipeManager.fromJson(id, GsonHelper.getAsJsonObject(json, "recipe")), tag);')
        w.close_block()
        _write_bad_nbt(w)
        w.close_block()
    else:
        w.add_import("com.mojang.serialization.Codec", "com.mojang.serialization.codecs.RecordCodecBuilder")
        w.line("private static final Codec<Recipe<?>> CODEC = RecordCodecBuilder.create(recipe -> recipe.group(")
        w.line('    Recipe.CODEC.fieldOf("recipe").forGetter(r -> r),')
        w.line('    TagParser.AS_CODEC.fieldOf("nbt").forGetter(r -> new CompoundTag())')
        w.line(").apply(recipe, WithNbt::addTag));")
        w.line()
        w.line("@Override")
        w.open_block("public Codec<Recipe<?>> codec()")
        w.line("return CODEC;")
        w.close_block()
    w.line()
    w.open_block("private static Recipe<?> addTag(Recipe<?> recipe, CompoundTag tag)")
    w.line("recipe.getResultItem(RegistryAccess.EMPTY).setTag(tag);")
    w.line("return recipe;")
    w.close_block()
    _write_never_sent(w, "Recipe<?>", name)


# --- Recipe types of the mod's own ---


def generate_recipe_class(kind: CustomRecipeType, package: str, cls: str, mc: McVersion, get: str) -> str:
    """One recipe of a type the mod adds, and how Minecraft reads, sends and finds it."""
    name = kind.java_class_name
    old = not mc.at_least("1.20.2")
    container, registries = ("Input", "HolderLookup.Provider") if mc.modern else ("Container", "RegistryAccess")
    w = JavaWriter().set_package(package)
    w.add_import(
        "java.util.List", "java.util.Optional", "net.minecraft.server.level.ServerLevel", "net.minecraft.world.item.ItemStack",
        "net.minecraft.world.level.Level", *data.imports(kind.fields),
        *(f"{_CRAFTING}.{c}" for c in ("Ingredient", "Recipe", "RecipeSerializer", "RecipeType")),
    )
    made = "ItemStackTemplate" if mc.newest else "ItemStack"  # items get their components after 26.4 has read the recipes
    if mc.newest:
        w.add_import("net.minecraft.world.item.ItemStackTemplate")
    parts = [("List<Ingredient>", "ingredients"), (made, "result"), *((data.java_type(f), f.java_name) for f in kind.fields)]
    if old:
        w.add_import("net.minecraft.resources.ResourceLocation")
        parts.insert(0, ("ResourceLocation", "id"))
    w.open_block(f"public class {name} implements Recipe<{f'{name}.{container}' if mc.modern else container}>")
    if mc.newest:
        _write_codec(w, kind, mc)
        w.line()
    for java_type, part in parts:
        w.line(f"public final {java_type} {part};")
    w.line()
    w.open_block(f"public {name}({', '.join(f'{t} {n}' for t, n in parts)})")
    for _, part in parts:
        w.line(f"this.{part} = {part};")
    w.close_block()
    w.line()
    w.line("/** Finds the recipe for what is in a machine's slots, in order. Use ItemStack.EMPTY for an empty slot. */")
    w.open_block(f"public static Optional<{name}> find(ServerLevel level, ItemStack... slots)")
    manager = "recipeAccess" if mc.modern else "getRecipeManager"
    if not mc.modern:
        w.add_import("net.minecraft.world.Container", "net.minecraft.world.SimpleContainer")
    machine = "new Input(List.of(slots))" if mc.modern else "new SimpleContainer(slots)"
    if not old:
        w.add_import(f"{_CRAFTING}.RecipeHolder")
    w.line(f"return level.{manager}().getRecipeFor({cls}Recipes.{kind.java_constant}{get}, {machine}, level)"
           f"{'' if old else '.map(RecipeHolder::value)'};")
    w.close_block()

    def method(signature: str, *lines: str) -> None:
        w.line()
        w.line("@Override")
        w.open_block(f"public {signature}")
        for line in lines:
            w.line(line)
        w.close_block()

    size = "size" if mc.modern else "getContainerSize"
    method(
        f"boolean matches({container} slots, Level level)",
        f"if (slots.{size}() < ingredients.size()) return false;",
        f"for (int i = 0; i < slots.{size}(); i++) {{",
        "    ItemStack stack = slots.getItem(i);",
        "    if (i < ingredients.size() ? !ingredients.get(i).test(stack) : !stack.isEmpty()) return false;",
        "}",
        "return true;",
    )
    if mc.newest:
        method("ItemStack assemble(Input slots)", "return result.create();")
        method("String group()", 'return "";')
        method("boolean showNotification()", "return false;")
    else:
        method(f"ItemStack assemble({container} slots, {registries} registries)", "return result.copy();")
    w.line()
    w.line("// Keeps it out of the recipe book, which only knows Minecraft's own machines")
    w.line("@Override")
    w.open_block("public boolean isSpecial()")
    w.line("return true;")
    w.close_block()
    same = f"Recipe<{container}>"
    method(f"{f'RecipeSerializer<? extends {same}>' if mc.modern else 'RecipeSerializer<?>'} getSerializer()",
           f"return {cls}Recipes.{kind.java_constant}_SERIALIZER{get};")
    method(f"{f'RecipeType<? extends {same}>' if mc.modern else 'RecipeType<?>'} getType()",
           f"return {cls}Recipes.{kind.java_constant}{get};")
    if mc.modern:
        w.add_import(
            f"{_CRAFTING}.PlacementInfo", f"{_CRAFTING}.RecipeBookCategories",
            f"{_CRAFTING}.RecipeBookCategory", f"{_CRAFTING}.RecipeInput",
        )
        if not mc.newest:
            w.add_import("net.minecraft.core.HolderLookup")
        method("PlacementInfo placementInfo()", "return PlacementInfo.NOT_PLACEABLE;")
        method("RecipeBookCategory recipeBookCategory()", "return RecipeBookCategories.CRAFTING_MISC;")
        w.line()
        w.line("/** What is in the machine's slots. */")
        w.open_block("public record Input(List<ItemStack> stacks) implements RecipeInput")
        w.line("@Override")
        w.open_block("public ItemStack getItem(int slot)")
        w.line("return stacks.get(slot);")
        w.close_block()
        method("int size()", "return stacks.size();")
        w.close_block()
    else:
        w.add_import("net.minecraft.core.RegistryAccess")
        method("ItemStack getResultItem(RegistryAccess registries)", "return result;")
        method("boolean canCraftInDimensions(int width, int height)", "return true;")
        if old:
            method("ResourceLocation getId()", "return id;")
    if mc.newest:
        w.close_block()
        return w.build()
    w.line()
    w.open_block(f"public static class Serializer implements RecipeSerializer<{name}>")
    if old:
        _write_json_reader(w, kind)
    else:
        _write_codec(w, kind, mc)
    if not mc.modern:
        _write_buffer(w, kind, old)
    w.close_block()
    w.close_block()
    return w.build()


def _write_codec(w: JavaWriter, kind: CustomRecipeType, mc: McVersion) -> None:
    name, codec = kind.java_class_name, "MapCodec" if mc.modern else "Codec"
    w.add_import(f"com.mojang.serialization.{codec}", "com.mojang.serialization.codecs.RecordCodecBuilder")

    def optional(field: DataField) -> str:
        key, codec, default = to_java_string(field.name), _CODECS[field.data_type], data.default_value(field)
        # The usual way hides mistakes in this version, and quietly takes the default
        return f"{codec}.optionalFieldOf({key}, {default})" if mc.modern else f"ExtraCodecs.strictOptionalField({codec}, {key}, {default})"

    ingredient, result = "CODEC", "ItemStackTemplate.CODEC" if mc.newest else "ItemStack.STRICT_CODEC"
    if not mc.modern:
        ingredient, result = "CODEC_NONEMPTY", "ItemStack.ITEM_WITH_COUNT_CODEC"
        if kind.fields:
            w.add_import("net.minecraft.util.ExtraCodecs")
    lines = [
        f'Ingredient.{ingredient}.listOf().fieldOf("ingredients").forGetter(r -> r.ingredients)',
        f'{result}.fieldOf("result").forGetter(r -> r.result)',
        *(f"{optional(f)}.forGetter(r -> r.{f.java_name})" for f in kind.fields),
    ]
    if any(f.data_type != DataType.BLOCK_POS for f in kind.fields):
        w.add_import("com.mojang.serialization.Codec")
    w.line(f"{'public' if mc.newest else 'private'} static final {codec}<{name}> CODEC = RecordCodecBuilder.{'mapCodec' if mc.modern else 'create'}(recipe -> recipe.group(")
    for line in lines[:-1]:
        w.line(f"    {line},")
    w.line(f"    {lines[-1]}")
    w.line(f").apply(recipe, {name}::new));")
    if not mc.newest:
        w.line()
        w.line("@Override")
        w.open_block(f"public {codec}<{name}> codec()")
        w.line("return CODEC;")
        w.close_block()
    if mc.modern:
        w.add_import(
            "net.minecraft.network.RegistryFriendlyByteBuf", "net.minecraft.network.codec.ByteBufCodecs",
            "net.minecraft.network.codec.StreamCodec",
        )
        stream = f"StreamCodec<RegistryFriendlyByteBuf, {name}>"
        w.line()
        w.line(f"{'public' if mc.newest else 'private'} static final {stream} STREAM_CODEC = ByteBufCodecs.fromCodecWithRegistries(CODEC.codec());")
        if mc.newest:
            return
        w.line()
        w.line("@Override")
        w.open_block(f"public {stream} streamCodec()")
        w.line("return STREAM_CODEC;")
        w.close_block()


def _write_json_reader(w: JavaWriter, kind: CustomRecipeType) -> None:
    w.add_import("com.google.gson.JsonObject", "java.util.ArrayList", "net.minecraft.util.GsonHelper", f"{_CRAFTING}.ShapedRecipe")
    w.line("@Override")
    w.open_block(f"public {kind.java_class_name} fromJson(ResourceLocation id, JsonObject json)")
    w.line("List<Ingredient> ingredients = new ArrayList<>();")
    w.line('for (var part : GsonHelper.getAsJsonArray(json, "ingredients")) ingredients.add(Ingredient.fromJson(part));')
    w.line(f"return new {kind.java_class_name}(id, List.copyOf(ingredients),")
    values = ['ShapedRecipe.itemStackFromJson(GsonHelper.getAsJsonObject(json, "result"))', *(_read_json(w, f) for f in kind.fields)]
    for value in values[:-1]:
        w.line(f"    {value},")
    w.line(f"    {values[-1]});")
    w.close_block()


def _read_json(w: JavaWriter, field: DataField) -> str:
    key = to_java_string(field.name)
    if field.data_type == DataType.BLOCK_POS:
        w.add_import("com.mojang.serialization.JsonOps")
        return f"json.has({key}) ? BlockPos.CODEC.parse(JsonOps.INSTANCE, json.get({key})).getOrThrow(false, message -> {{}}) : BlockPos.ZERO"
    return f"GsonHelper.{_JSON_READERS[field.data_type]}(json, {key}, {data.default_value(field)})"


def _write_buffer(w: JavaWriter, kind: CustomRecipeType, old: bool) -> None:
    name = kind.java_class_name
    w.add_import("net.minecraft.network.FriendlyByteBuf")
    values = ["buffer.readList(Ingredient::fromNetwork)", "buffer.readItem()", *(data.buffer_read(f) for f in kind.fields)]
    w.line()
    w.line("@Override")
    w.open_block(f"public {name} fromNetwork({'ResourceLocation id, ' if old else ''}FriendlyByteBuf buffer)")
    w.line(f"return new {name}({', '.join(['id'] * old + values)});")
    w.close_block()
    w.line()
    w.line("@Override")
    w.open_block(f"public void toNetwork(FriendlyByteBuf buffer, {name} recipe)")
    w.line("buffer.writeCollection(recipe.ingredients, (to, ingredient) -> ingredient.toNetwork(to));")
    w.line("buffer.writeItem(recipe.result);")
    for f in kind.fields:
        w.line(f"{data.buffer_write(f).replace(f'({f.java_name})', f'(recipe.{f.java_name})')};")
    w.close_block()


def new_serializer(kind: CustomRecipeType, mc: McVersion) -> str:
    """What a recipe type is registered with. 26.4 takes the two codecs as they are."""
    name = kind.java_class_name
    return f"new RecipeSerializer<>({name}.CODEC, {name}.STREAM_CODEC)" if mc.newest else f"new {name}.Serializer()"


def new_recipe_type(project: ModProject, kind: CustomRecipeType) -> str:
    """A recipe type is only a name. Minecraft wants it to say its ID in error messages."""
    return f"simpleType(\"{project.mod_id}:{kind.type_id}\")"


def write_simple_type(w: JavaWriter) -> None:
    w.add_import(f"{_CRAFTING}.Recipe")
    w.line()
    w.open_block("private static <T extends Recipe<?>> RecipeType<T> simpleType(String name)")
    w.open_block("return new RecipeType<>()")
    w.line("@Override")
    w.open_block("public String toString()")
    w.line("return name;")
    w.close_block()
    w.close_block(";")
    w.close_block()
