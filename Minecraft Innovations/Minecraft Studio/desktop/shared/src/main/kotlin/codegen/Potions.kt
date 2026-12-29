package mcstudio.codegen

import mcstudio.model.*

// Potion Java codegen -- a mod's own potions, and how to brew them. Minecraft has no data files for either (since 26.4 it has some for brewing).

/** The end of the potion's translation keys. */
fun potionName(project: ModProject, potion: Potion): String = "${project.modId}.${potion.potionId.replace("/", ".")}"

fun newPotion(project: ModProject, potion: Potion): String {
    val effects = potion.effects.joinToString("") { ", new MobEffectInstance(effect(${toJavaString(full(it.effect))}), ${it.duration}, ${it.amplifier})" }
    return "new Potion(\"${potionName(project, potion)}\"$effects)"
}

fun writeEffectLookup(w: JavaWriter, mc: McVersion) {
    w.addImport(
        "net.minecraft.core.registries.BuiltInRegistries", "net.minecraft.resources.ResourceLocation",
        "net.minecraft.world.effect.MobEffect", "net.minecraft.world.effect.MobEffectInstance", "net.minecraft.world.item.alchemy.Potion",
    )
    w.line()
    writeLookup(w, mc, "effect", "MobEffect", "MOB_EFFECT")
}

private fun writeLookup(w: JavaWriter, mc: McVersion, name: String, typeName: String, registry: String) {
    if (mc.modern) w.addImport("net.minecraft.core.Holder")
    w.block("private static ${if (mc.modern) "Holder<$typeName>" else typeName} $name(String id)") {
        w.line("return BuiltInRegistries.$registry.get(ResourceLocation.tryParse(id))${if (mc.modern) ".orElseThrow()" else ""};")
    }
}

/** The class that tells the loader what a brewing stand can make. */
fun generateBrewingClass(project: ModProject, mc: McVersion, pkg: String, cls: String, loader: String): String {
    val w = JavaWriter(pkg)
    w.addImport(
        "net.minecraft.core.registries.BuiltInRegistries", "net.minecraft.resources.ResourceLocation", "net.minecraft.world.item.Item",
        "net.minecraft.world.item.alchemy.Potion",
    )
    val recipes = project.recipes.filterIsInstance<BrewingRecipe>()
    fun mixes(call: String) {
        for (r in recipes) {
            val (base, result) = listOf(r.base, r.result).map { toJavaString(fullPotionId(project, it)) }
            var item = "item(${toJavaString(fullItemId(project, r.ingredient))})"
            if (call.endsWith("registerPotionRecipe")) {
                w.addImport("net.minecraft.world.item.crafting.Ingredient")
                item = "Ingredient.of($item)"
            }
            w.line("$call(potion($base), $item, potion($result));")
        }
    }
    w.block("public class $cls") {
        if (loader in listOf("fabric", "quilt")) {
            w.block("public static void register()") {
                val api = "net.fabricmc.fabric.api.registry.FabricBrewingRecipeRegistry"
                if (mc.modern) {
                    w.addImport("${api}Builder")
                    w.block("FabricBrewingRecipeRegistryBuilder.BUILD.register(builder ->", ");") {
                        mixes("builder.addMix")
                    }
                } else {
                    w.addImport(api)
                    mixes("FabricBrewingRecipeRegistry.registerPotionRecipe")
                }
            }
        } else if (mc.modern) {
            val (root, bus, event) = if (loader == "neoforge") {
                Triple("net.neoforged.neoforge", "NeoForge", "RegisterBrewingRecipesEvent")
            } else {
                Triple("net.minecraftforge", "MinecraftForge", "BrewingRecipeRegisterEvent")
            }
            val ownBus = loader == "forge" && mc.newer  // each of Forge's events has its own now
            w.addImport("$root.event.brewing.$event")
            if (!ownBus) w.addImport("$root.common.$bus")
            w.block("public static void register()") {
                w.line("${if (ownBus) "$event.BUS" else "$bus.EVENT_BUS"}.addListener($cls::addRecipes);")
            }
            w.line()
            w.block("private static void addRecipes($event event)") {
                mixes("event.getBuilder().addMix")
            }
        } else {
            writeOldForge(w, cls, loader, ::mixes)
        }
        w.line()
        writeLookup(w, mc, "potion", "Potion", "POTION")
        w.line()
        w.block("private static Item item(String id)") {
            w.line("return BuiltInRegistries.ITEM.${if (mc.modern) "getValue" else "get"}(ResourceLocation.tryParse(id));")
        }
    }
    return w.build()
}

/** Forge and NeoForge took any recipe before 1.21, but had nothing ready for potions. */
private fun writeOldForge(w: JavaWriter, cls: String, loader: String, mixes: (String) -> Unit) {
    val (root, bus, fml) = if (loader == "neoforge") {
        Triple("net.neoforged.neoforge", "net.neoforged.bus", "net.neoforged.fml")
    } else {
        Triple("net.minecraftforge", "net.minecraftforge.eventbus", "net.minecraftforge.fml")
    }
    w.addImport(
        "$root.common.brewing.BrewingRecipeRegistry", "$root.common.brewing.IBrewingRecipe", "$bus.api.IEventBus",
        "$fml.event.lifecycle.FMLCommonSetupEvent", "net.minecraft.world.item.ItemStack", "net.minecraft.world.item.PotionItem",
        "net.minecraft.world.item.alchemy.PotionUtils",
    )
    w.block("public static void register(IEventBus modEventBus)") {
        w.line("modEventBus.addListener($cls::setUp);")
    }
    w.line()
    w.block("private static void setUp(FMLCommonSetupEvent event)") {
        w.block("event.enqueueWork(() ->", ");") {
            mixes("addMix")
        }
    }
    w.line()
    w.block("private static void addMix(Potion base, Item ingredient, Potion result)") {
        w.block("BrewingRecipeRegistry.addRecipe(new IBrewingRecipe()", ");") {
            w.annotation("Override")
            w.block("public boolean isInput(ItemStack bottle)") {
                w.line("return bottle.getItem() instanceof PotionItem && PotionUtils.getPotion(bottle) == base;")
            }
            w.line()
            w.annotation("Override")
            w.block("public boolean isIngredient(ItemStack stack)") {
                w.line("return stack.is(ingredient);")
            }
            w.line()
            w.annotation("Override")
            w.block("public ItemStack getOutput(ItemStack bottle, ItemStack stack)") {
                w.line("if (!isInput(bottle) || !isIngredient(stack)) return ItemStack.EMPTY;")
                w.comment("A splash potion stays one")
                w.line("return PotionUtils.setPotion(new ItemStack(bottle.getItem()), result);")
            }
        }
    }
}

private fun full(vanillaId: String): String = if (":" in vanillaId) vanillaId else "minecraft:$vanillaId"

