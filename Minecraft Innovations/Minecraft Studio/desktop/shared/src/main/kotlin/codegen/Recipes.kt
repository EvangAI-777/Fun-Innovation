package mcstudio.codegen

import mcstudio.model.*

// Recipe Java codegen -- what recipe files can't do by themselves.

const val NBT_SERIALIZER = "with_nbt"
const val SMITHING_SERIALIZER = "smithing_with_nbt"
private const val CRAFTING = "net.minecraft.world.item.crafting"
// Names the fields of a recipe type can't have, because the Java class or every recipe file has them already
val RECIPE_FIELDS = setOf("ingredients", "result", "id", "type", "conditions")
const val MAX_FIELDS = 14  // Minecraft reads at most 16 parts at once, and two are the ingredients and the result
private val CODECS = mapOf(
    DataType.BOOLEAN to "Codec.BOOL", DataType.INTEGER to "Codec.INT", DataType.LONG to "Codec.LONG", DataType.DECIMAL to "Codec.FLOAT",
    DataType.TEXT to "Codec.STRING", DataType.BLOCK_POS to "BlockPos.CODEC",
)
private val JSON_READERS = mapOf(
    DataType.BOOLEAN to "getAsBoolean", DataType.INTEGER to "getAsInt", DataType.LONG to "getAsLong", DataType.DECIMAL to "getAsFloat",
    DataType.TEXT to "getAsString",
)

/**
 * Name and Java class of each serializer that `result_nbt` needs.
 *
 * Before 1.21 a recipe file had no place for extra data on what it makes. Smithing tables also replace the result's data
 * with that of the old item, so they need a recipe that adds it afterwards.
 */
fun nbtSerializers(project: ModProject, mc: McVersion): List<Pair<String, String>> {
    val recipes = if (mc.modern) emptyList() else project.recipes.filter { it.resultNbt.isNotEmpty() }
    val (smithing, others) = recipes.partition { it is SmithingRecipe }
    return listOfNotNull(
        (NBT_SERIALIZER to "WithNbt").takeIf { others.isNotEmpty() },
        (SMITHING_SERIALIZER to "SmithingWithNbtSerializer").takeIf { smithing.isNotEmpty() },
    )
}

fun writeNbtSerializers(w: JavaWriter, project: ModProject, mc: McVersion) {
    for ((name, _) in nbtSerializers(project, mc)) {
        if (name == SMITHING_SERIALIZER) writeSmithing(w, mc) else writeWithNbt(w, mc)
    }
}

/** The recipe file for one of these serializers, made from Minecraft's own. */
fun wrapWithNbt(project: ModProject, recipe: Recipe, data: Thing): Thing {
    if (recipe is SmithingRecipe) return data + mapOf("type" to "${project.modId}:$SMITHING_SERIALIZER", "nbt" to recipe.resultNbt)
    return mapOf("type" to "${project.modId}:$NBT_SERIALIZER", "recipe" to data, "nbt" to recipe.resultNbt)
}

private fun writeSmithing(w: JavaWriter, mc: McVersion) {
    w.addImport(
        "net.minecraft.core.RegistryAccess", "net.minecraft.nbt.CompoundTag", "net.minecraft.nbt.TagParser",
        "net.minecraft.network.FriendlyByteBuf", "net.minecraft.world.Container", "net.minecraft.world.item.ItemStack",
        "$CRAFTING.Ingredient", "$CRAFTING.RecipeSerializer", "$CRAFTING.SmithingTransformRecipe",
    )
    val old = !mc.atLeast("1.20.2")
    val (idType, idName) = if (old) "ResourceLocation id, " to "id, " else ("" to "")
    val parts = listOf("template", "base", "addition")
    w.line()
    w.line("/** A smithing recipe that puts a tag on what it makes, on top of what the old item had. */")
    w.block("private static class SmithingWithNbt extends SmithingTransformRecipe") {
        w.line("private final CompoundTag tag;")
        w.line()
        w.block("SmithingWithNbt($idType${parts.joinToString { "Ingredient $it" }}, ItemStack result, CompoundTag tag)") {
            w.line("super($idName${parts.joinToString()}, result);")
            w.line("this.tag = tag;")
            w.line("result.setTag(tag);")
        }
        w.line()
        w.line("@Override")
        w.block("public ItemStack assemble(Container container, RegistryAccess registries)") {
            w.line("ItemStack made = super.assemble(container, registries);")
            w.line("made.getOrCreateTag().merge(tag);")
            w.line("return made;")
        }
    }
    w.line()
    w.block("private static class SmithingWithNbtSerializer implements RecipeSerializer<SmithingWithNbt>") {
        if (old) {
            w.addImport(
                "com.google.gson.JsonObject", "com.google.gson.JsonSyntaxException", "com.mojang.brigadier.exceptions.CommandSyntaxException",
                "net.minecraft.resources.ResourceLocation", "net.minecraft.util.GsonHelper", "$CRAFTING.ShapedRecipe",
            )
            w.line("@Override")
            w.block("public SmithingWithNbt fromJson(ResourceLocation id, JsonObject json)") {
                w.block("try") {
                    w.line("return new SmithingWithNbt(id,")
                    for (part in parts) {
                        w.line("    Ingredient.fromJson(GsonHelper.getNonNull(json, \"$part\")),")
                    }
                    w.line("    ShapedRecipe.itemStackFromJson(GsonHelper.getAsJsonObject(json, \"result\")),")
                    w.line("    TagParser.parseTag(GsonHelper.getAsString(json, \"nbt\")));")
                }
                writeBadNbt(w)
            }
        } else {
            w.addImport(
                "com.mojang.serialization.Codec", "com.mojang.serialization.codecs.RecordCodecBuilder",
                "net.minecraft.core.registries.BuiltInRegistries",
            )
            w.line("private static final Codec<SmithingWithNbt> CODEC = RecordCodecBuilder.create(recipe -> recipe.group(")
            for (part in parts) {
                w.line("    Ingredient.CODEC.fieldOf(\"$part\").forGetter(r -> Ingredient.EMPTY),")
            }
            w.line("    BuiltInRegistries.ITEM.byNameCodec().fieldOf(\"item\").codec().xmap(ItemStack::new, ItemStack::getItem)")
            w.line("        .fieldOf(\"result\").forGetter(r -> r.getResultItem(RegistryAccess.EMPTY)),")
            w.line("    TagParser.AS_CODEC.fieldOf(\"nbt\").forGetter(r -> r.tag)")
            w.line(").apply(recipe, SmithingWithNbt::new));")
            w.line()
            w.line("@Override")
            w.block("public Codec<SmithingWithNbt> codec()") {
                w.line("return CODEC;")
            }
        }
        writeNeverSent(w, "SmithingWithNbt", idType)
    }
}

private fun writeBadNbt(w: JavaWriter) {
    w.block("catch (CommandSyntaxException e)") {
        w.line("throw new JsonSyntaxException(\"The nbt of the result can't be read\", e);")
    }
}

private fun writeNeverSent(w: JavaWriter, recipeType: String, idType: String) {
    w.line()
    w.line("// Minecraft sends these to players as its own kind of recipe, so these two are never used")
    w.line("@Override")
    w.block("public $recipeType fromNetwork(${idType}FriendlyByteBuf buffer)") {
        w.line("throw new UnsupportedOperationException();")
    }
    w.line()
    w.line("@Override")
    w.block("public void toNetwork(FriendlyByteBuf buffer, $recipeType recipe)") {
        w.line("throw new UnsupportedOperationException();")
    }
}

/**
 * A serializer that reads one of Minecraft's own recipes, and puts a tag on what it makes.
 *
 * What it returns is still Minecraft's own recipe, so crafting tables, furnaces and the recipe book treat it as usual.
 */
private fun writeWithNbt(w: JavaWriter, mc: McVersion) {
    w.addImport(
        "net.minecraft.core.RegistryAccess", "net.minecraft.nbt.CompoundTag", "net.minecraft.nbt.TagParser",
        "net.minecraft.network.FriendlyByteBuf", "$CRAFTING.Recipe", "$CRAFTING.RecipeSerializer",
    )
    val old = !mc.atLeast("1.20.2")
    val name = if (old) "ResourceLocation id, " else ""
    w.line()
    w.line("/** Reads one of Minecraft's own recipes, and puts a tag on what it makes. */")
    w.block("private static class WithNbt implements RecipeSerializer<Recipe<?>>") {
        if (old) {
            w.addImport(
                "com.google.gson.JsonObject", "com.google.gson.JsonSyntaxException", "com.mojang.brigadier.exceptions.CommandSyntaxException",
                "net.minecraft.resources.ResourceLocation", "net.minecraft.util.GsonHelper", "$CRAFTING.RecipeManager",
            )
            w.line("@Override")
            w.block("public Recipe<?> fromJson(ResourceLocation id, JsonObject json)") {
                w.block("try") {
                    w.line("CompoundTag tag = TagParser.parseTag(GsonHelper.getAsString(json, \"nbt\"));")
                    w.line("return addTag(RecipeManager.fromJson(id, GsonHelper.getAsJsonObject(json, \"recipe\")), tag);")
                }
                writeBadNbt(w)
            }
        } else {
            w.addImport("com.mojang.serialization.Codec", "com.mojang.serialization.codecs.RecordCodecBuilder")
            w.line("private static final Codec<Recipe<?>> CODEC = RecordCodecBuilder.create(recipe -> recipe.group(")
            w.line("    Recipe.CODEC.fieldOf(\"recipe\").forGetter(r -> r),")
            w.line("    TagParser.AS_CODEC.fieldOf(\"nbt\").forGetter(r -> new CompoundTag())")
            w.line(").apply(recipe, WithNbt::addTag));")
            w.line()
            w.line("@Override")
            w.block("public Codec<Recipe<?>> codec()") {
                w.line("return CODEC;")
            }
        }
        w.line()
        w.block("private static Recipe<?> addTag(Recipe<?> recipe, CompoundTag tag)") {
            w.line("recipe.getResultItem(RegistryAccess.EMPTY).setTag(tag);")
            w.line("return recipe;")
        }
        writeNeverSent(w, "Recipe<?>", name)
    }
}

// Recipe types of the mod's own

/** One recipe of a type the mod adds, and how Minecraft reads, sends and finds it. */
fun generateRecipeClass(kind: CustomRecipeType, pkg: String, cls: String, mc: McVersion, get: String): String {
    val name = kind.javaClassName
    val old = !mc.atLeast("1.20.2")
    val (container, registries) = if (mc.modern) "Input" to "HolderLookup.Provider" else ("Container" to "RegistryAccess")
    val w = JavaWriter(pkg)
    w.addImport(
        "java.util.List", "java.util.Optional", "net.minecraft.server.level.ServerLevel", "net.minecraft.world.item.ItemStack",
        "net.minecraft.world.level.Level", "$CRAFTING.Ingredient", "$CRAFTING.Recipe", "$CRAFTING.RecipeSerializer", "$CRAFTING.RecipeType",
    )
    w.addImports(importsOf(kind.fields))
    val made = if (mc.newest) "ItemStackTemplate" else "ItemStack"  // items get their components after 26.4 has read the recipes
    if (mc.newest) w.addImport("net.minecraft.world.item.ItemStackTemplate")
    val parts = listOfNotNull(("ResourceLocation" to "id").takeIf { old }, "List<Ingredient>" to "ingredients", made to "result") +
        kind.fields.map { it.javaType to it.javaName }
    if (old) w.addImport("net.minecraft.resources.ResourceLocation")
    w.block("public class $name implements Recipe<${if (mc.modern) "$name.$container" else container}>") {
        if (mc.newest) {
            writeCodec(w, kind, mc)
            w.line()
        }
        for ((javaType, part) in parts) {
            w.line("public final $javaType $part;")
        }
        w.line()
        w.block("public $name(${parts.joinToString { (t, n) -> "$t $n" }})") {
            for ((_, part) in parts) {
                w.line("this.$part = $part;")
            }
        }
        w.line()
        w.line("/** Finds the recipe for what is in a machine's slots, in order. Use ItemStack.EMPTY for an empty slot. */")
        w.block("public static Optional<$name> find(ServerLevel level, ItemStack... slots)") {
            val manager = if (mc.modern) "recipeAccess" else "getRecipeManager"
            if (!mc.modern) w.addImport("net.minecraft.world.Container", "net.minecraft.world.SimpleContainer")
            val machine = if (mc.modern) "new Input(List.of(slots))" else "new SimpleContainer(slots)"
            if (!old) w.addImport("$CRAFTING.RecipeHolder")
            w.line(
                "return level.$manager().getRecipeFor(${cls}Recipes.${kind.javaConstant}$get, $machine, level)${if (old) "" else ".map(RecipeHolder::value)"};",
            )
        }
        fun method(signature: String, vararg lines: String) {
            w.line()
            w.line("@Override")
            w.block("public $signature") {
                lines.forEach { w.line(it) }
            }
        }
        val size = if (mc.modern) "size" else "getContainerSize"
        method(
            "boolean matches($container slots, Level level)", "if (slots.$size() < ingredients.size()) return false;",
            "for (int i = 0; i < slots.$size(); i++) {", "    ItemStack stack = slots.getItem(i);",
            "    if (i < ingredients.size() ? !ingredients.get(i).test(stack) : !stack.isEmpty()) return false;", "}", "return true;",
        )
        if (mc.newest) {
            method("ItemStack assemble(Input slots)", "return result.create();")
            method("String group()", "return \"\";")
            method("boolean showNotification()", "return false;")
        } else {
            method("ItemStack assemble($container slots, $registries registries)", "return result.copy();")
        }
        w.line()
        w.line("// Keeps it out of the recipe book, which only knows Minecraft's own machines")
        w.line("@Override")
        w.block("public boolean isSpecial()") {
            w.line("return true;")
        }
        val same = "Recipe<$container>"
        method(
            "${if (mc.modern) "RecipeSerializer<? extends $same>" else "RecipeSerializer<?>"} getSerializer()",
            "return ${cls}Recipes.${kind.javaConstant}_SERIALIZER$get;",
        )
        method(
            "${if (mc.modern) "RecipeType<? extends $same>" else "RecipeType<?>"} getType()",
            "return ${cls}Recipes.${kind.javaConstant}$get;",
        )
        if (mc.modern) {
            w.addImport(
                "$CRAFTING.PlacementInfo", "$CRAFTING.RecipeBookCategories", "$CRAFTING.RecipeBookCategory", "$CRAFTING.RecipeInput",
            )
            if (!mc.newest) w.addImport("net.minecraft.core.HolderLookup")
            method("PlacementInfo placementInfo()", "return PlacementInfo.NOT_PLACEABLE;")
            method("RecipeBookCategory recipeBookCategory()", "return RecipeBookCategories.CRAFTING_MISC;")
            w.line()
            w.line("/** What is in the machine's slots. */")
            w.block("public record Input(List<ItemStack> stacks) implements RecipeInput") {
                w.line("@Override")
                w.block("public ItemStack getItem(int slot)") {
                    w.line("return stacks.get(slot);")
                }
                method("int size()", "return stacks.size();")
            }
        } else {
            w.addImport("net.minecraft.core.RegistryAccess")
            method("ItemStack getResultItem(RegistryAccess registries)", "return result;")
            method("boolean canCraftInDimensions(int width, int height)", "return true;")
            if (old) method("ResourceLocation getId()", "return id;")
        }
        if (!mc.newest) {
            w.line()
            w.block("public static class Serializer implements RecipeSerializer<$name>") {
                if (old) {
                    writeJsonReader(w, kind)
                } else {
                    writeCodec(w, kind, mc)
                }
                if (!mc.modern) writeBuffer(w, kind, old)
            }
        }
    }
    return w.build()
}

private fun writeCodec(w: JavaWriter, kind: CustomRecipeType, mc: McVersion) {
    val name = kind.javaClassName
    val codec = if (mc.modern) "MapCodec" else "Codec"
    w.addImport("com.mojang.serialization.$codec", "com.mojang.serialization.codecs.RecordCodecBuilder")
    fun optional(field: DataField): String {
        val key = toJavaString(field.name)
        val codec = CODECS.getValue(field.dataType)
        val default = field.defaultJava
        // The usual way hides mistakes in this version, and quietly takes the default
        return if (mc.modern) "$codec.optionalFieldOf($key, $default)" else "ExtraCodecs.strictOptionalField($codec, $key, $default)"
    }
    var ingredient = "CODEC"
    var result = if (mc.newest) "ItemStackTemplate.CODEC" else "ItemStack.STRICT_CODEC"
    val access = if (mc.newest) "public" else "private"
    if (!mc.modern) {
        ingredient = "CODEC_NONEMPTY"
        result = "ItemStack.ITEM_WITH_COUNT_CODEC"
        if (kind.fields.isNotEmpty()) w.addImport("net.minecraft.util.ExtraCodecs")
    }
    val lines = listOf(
        "Ingredient.$ingredient.listOf().fieldOf(\"ingredients\").forGetter(r -> r.ingredients)",
        "$result.fieldOf(\"result\").forGetter(r -> r.result)",
    ) + kind.fields.map { "${optional(it)}.forGetter(r -> r.${it.javaName})" }
    if (kind.fields.any { it.dataType != DataType.BLOCK_POS }) w.addImport("com.mojang.serialization.Codec")
    w.line(
        "$access static final $codec<$name> CODEC = RecordCodecBuilder.${if (mc.modern) "mapCodec" else "create"}(recipe -> recipe.group(",
    )
    lines.dropLast(1).forEach { w.line("    $it,") }
    w.line("    ${lines.last()}")
    w.line(").apply(recipe, $name::new));")
    if (!mc.newest) {
        w.line()
        w.line("@Override")
        w.block("public $codec<$name> codec()") {
            w.line("return CODEC;")
        }
    }
    if (mc.modern) {
        w.addImport(
            "net.minecraft.network.RegistryFriendlyByteBuf", "net.minecraft.network.codec.ByteBufCodecs",
            "net.minecraft.network.codec.StreamCodec",
        )
        val stream = "StreamCodec<RegistryFriendlyByteBuf, $name>"
        w.line()
        w.line("$access static final $stream STREAM_CODEC = ByteBufCodecs.fromCodecWithRegistries(CODEC.codec());")
        if (mc.newest) return
        w.line()
        w.line("@Override")
        w.block("public $stream streamCodec()") {
            w.line("return STREAM_CODEC;")
        }
    }
}

private fun writeJsonReader(w: JavaWriter, kind: CustomRecipeType) {
    w.addImport("com.google.gson.JsonObject", "java.util.ArrayList", "net.minecraft.util.GsonHelper", "$CRAFTING.ShapedRecipe")
    w.line("@Override")
    w.block("public ${kind.javaClassName} fromJson(ResourceLocation id, JsonObject json)") {
        w.line("List<Ingredient> ingredients = new ArrayList<>();")
        w.line("for (var part : GsonHelper.getAsJsonArray(json, \"ingredients\")) ingredients.add(Ingredient.fromJson(part));")
        w.line("return new ${kind.javaClassName}(id, List.copyOf(ingredients),")
        val values = listOf(
            "ShapedRecipe.itemStackFromJson(GsonHelper.getAsJsonObject(json, \"result\"))",
        ) + kind.fields.map { readJson(w, it) }
        values.dropLast(1).forEach { w.line("    $it,") }
        w.line("    ${values.last()});")
    }
}

private fun readJson(w: JavaWriter, field: DataField): String {
    val key = toJavaString(field.name)
    if (field.dataType == DataType.BLOCK_POS) {
        w.addImport("com.mojang.serialization.JsonOps")
        return "json.has($key) ? BlockPos.CODEC.parse(JsonOps.INSTANCE, json.get($key)).getOrThrow(false, message -> {}) : BlockPos.ZERO"
    }
    return "GsonHelper.${JSON_READERS.getValue(field.dataType)}(json, $key, ${field.defaultJava})"
}

private fun writeBuffer(w: JavaWriter, kind: CustomRecipeType, old: Boolean) {
    val name = kind.javaClassName
    w.addImport("net.minecraft.network.FriendlyByteBuf")
    val values = listOf("buffer.readList(Ingredient::fromNetwork)", "buffer.readItem()") + kind.fields.map { bufferRead(it) }
    w.line()
    w.line("@Override")
    w.block("public $name fromNetwork(${if (old) "ResourceLocation id, " else ""}FriendlyByteBuf buffer)") {
        w.line("return new $name(${(listOfNotNull("id".takeIf { old }) + values).joinToString()});")
    }
    w.line()
    w.line("@Override")
    w.block("public void toNetwork(FriendlyByteBuf buffer, $name recipe)") {
        w.line("buffer.writeCollection(recipe.ingredients, (to, ingredient) -> ingredient.toNetwork(to));")
        w.line("buffer.writeItem(recipe.result);")
        for (f in kind.fields) {
            w.line("${bufferWrite(f).replace("(${f.javaName})", "(recipe.${f.javaName})")};")
        }
    }
}

/** What a recipe type is registered with. 26.4 takes the two codecs as they are. */
fun newSerializer(kind: CustomRecipeType, mc: McVersion): String {
    val name = kind.javaClassName
    return if (mc.newest) "new RecipeSerializer<>($name.CODEC, $name.STREAM_CODEC)" else "new $name.Serializer()"
}

/** A recipe type is only a name. Minecraft wants it to say its ID in error messages. */
fun newRecipeType(project: ModProject, kind: CustomRecipeType): String = "simpleType(\"${project.modId}:${kind.typeId}\")"

fun writeSimpleType(w: JavaWriter) {
    w.addImport("$CRAFTING.Recipe")
    w.line()
    w.block("private static <T extends Recipe<?>> RecipeType<T> simpleType(String name)") {
        w.block("return new RecipeType<>()", ";") {
            w.line("@Override")
            w.block("public String toString()") {
                w.line("return name;")
            }
        }
    }
}

