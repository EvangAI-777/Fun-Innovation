"""Potion Java codegen -- a mod's own potions, and how to brew them. Minecraft has no data files for either (since 26.4 it has some for brewing)."""

from __future__ import annotations

from mcstudio.codegen.compat import McVersion
from mcstudio.codegen.java import JavaWriter, to_java_string
from mcstudio.model.potion import Potion
from mcstudio.model.project import ModProject
from mcstudio.model.recipe import BrewingRecipe


def potion_name(project: ModProject, potion: Potion) -> str:
    """The end of the potion's translation keys."""
    return f"{project.mod_id}.{potion.potion_id.replace('/', '.')}"


def new_potion(project: ModProject, potion: Potion) -> str:
    effects = "".join(
        f", new MobEffectInstance(effect({to_java_string(_full(e.effect))}), {e.duration}, {e.amplifier})" for e in potion.effects
    )
    return f'new Potion("{potion_name(project, potion)}"{effects})'


def write_effect_lookup(w: JavaWriter, mc: McVersion) -> None:
    w.add_import(
        "net.minecraft.core.registries.BuiltInRegistries", "net.minecraft.resources.ResourceLocation",
        "net.minecraft.world.effect.MobEffect", "net.minecraft.world.effect.MobEffectInstance",
        "net.minecraft.world.item.alchemy.Potion",
    )
    w.line()
    _write_lookup(w, mc, "effect", "MobEffect", "MOB_EFFECT")


def _write_lookup(w: JavaWriter, mc: McVersion, name: str, type_name: str, registry: str) -> None:
    if mc.modern:
        w.add_import("net.minecraft.core.Holder")
    w.open_block(f"private static {f'Holder<{type_name}>' if mc.modern else type_name} {name}(String id)")
    w.line(f"return BuiltInRegistries.{registry}.get(ResourceLocation.tryParse(id)){'.orElseThrow()' if mc.modern else ''};")
    w.close_block()


def generate_brewing_class(project: ModProject, mc: McVersion, package: str, cls: str, loader: str) -> str:
    """The class that tells the loader what a brewing stand can make."""
    w = JavaWriter().set_package(package)
    w.add_import(
        "net.minecraft.core.registries.BuiltInRegistries", "net.minecraft.resources.ResourceLocation",
        "net.minecraft.world.item.Item", "net.minecraft.world.item.alchemy.Potion",
    )
    recipes = [r for r in project.recipes if isinstance(r, BrewingRecipe)]

    def mixes(call: str) -> None:
        for r in recipes:
            base, item, result = (_text(project, r, part) for part in ("base", "ingredient", "result"))
            item = f"item({item})"
            if call.endswith("registerPotionRecipe"):
                w.add_import("net.minecraft.world.item.crafting.Ingredient")
                item = f"Ingredient.of({item})"
            w.line(f"{call}(potion({base}), {item}, potion({result}));")

    w.open_block(f"public class {cls}")
    if loader in ("fabric", "quilt"):
        w.open_block("public static void register()")
        api = "net.fabricmc.fabric.api.registry.FabricBrewingRecipeRegistry"
        if mc.modern:
            w.add_import(f"{api}Builder")
            w.open_block("FabricBrewingRecipeRegistryBuilder.BUILD.register(builder ->")
            mixes("builder.addMix")
            w.close_block(");")
        else:
            w.add_import(api)
            mixes("FabricBrewingRecipeRegistry.registerPotionRecipe")
        w.close_block()
    elif mc.modern:
        root, bus, event = {
            "neoforge": ("net.neoforged.neoforge", "NeoForge", "RegisterBrewingRecipesEvent"),
            "forge": ("net.minecraftforge", "MinecraftForge", "BrewingRecipeRegisterEvent"),
        }[loader]
        own_bus = loader == "forge" and mc.newer  # each of Forge's events has its own now
        w.add_import(f"{root}.event.brewing.{event}", *() if own_bus else [f"{root}.common.{bus}"])
        w.open_block("public static void register()")
        where = f"{event}.BUS" if own_bus else f"{bus}.EVENT_BUS"
        w.line(f"{where}.addListener({cls}::addRecipes);")
        w.close_block()
        w.line()
        w.open_block(f"private static void addRecipes({event} event)")
        mixes("event.getBuilder().addMix")
        w.close_block()
    else:
        _write_old_forge(w, cls, loader, mixes)
    w.line()
    _write_lookup(w, mc, "potion", "Potion", "POTION")
    w.line()
    w.open_block("private static Item item(String id)")
    w.line(f"return BuiltInRegistries.ITEM.{'getValue' if mc.modern else 'get'}(ResourceLocation.tryParse(id));")
    w.close_block()
    w.close_block()
    return w.build()


def _write_old_forge(w: JavaWriter, cls: str, loader: str, mixes) -> None:
    """Forge and NeoForge took any recipe before 1.21, but had nothing ready for potions."""
    root, bus, fml = {
        "neoforge": ("net.neoforged.neoforge", "net.neoforged.bus", "net.neoforged.fml"),
        "forge": ("net.minecraftforge", "net.minecraftforge.eventbus", "net.minecraftforge.fml"),
    }[loader]
    w.add_import(
        f"{root}.common.brewing.BrewingRecipeRegistry", f"{root}.common.brewing.IBrewingRecipe", f"{bus}.api.IEventBus",
        f"{fml}.event.lifecycle.FMLCommonSetupEvent", "net.minecraft.world.item.ItemStack", "net.minecraft.world.item.PotionItem",
        "net.minecraft.world.item.alchemy.PotionUtils",
    )
    w.open_block("public static void register(IEventBus modEventBus)")
    w.line(f"modEventBus.addListener({cls}::setUp);")
    w.close_block()
    w.line()
    w.open_block("private static void setUp(FMLCommonSetupEvent event)")
    w.open_block("event.enqueueWork(() ->")
    mixes("addMix")
    w.close_block(");")
    w.close_block()
    w.line()
    w.open_block("private static void addMix(Potion base, Item ingredient, Potion result)")
    w.open_block("BrewingRecipeRegistry.addRecipe(new IBrewingRecipe()")
    w.annotation("Override")
    w.open_block("public boolean isInput(ItemStack bottle)")
    w.line("return bottle.getItem() instanceof PotionItem && PotionUtils.getPotion(bottle) == base;")
    w.close_block()
    w.line()
    w.annotation("Override")
    w.open_block("public boolean isIngredient(ItemStack stack)")
    w.line("return stack.is(ingredient);")
    w.close_block()
    w.line()
    w.annotation("Override")
    w.open_block("public ItemStack getOutput(ItemStack bottle, ItemStack stack)")
    w.line("if (!isInput(bottle) || !isIngredient(stack)) return ItemStack.EMPTY;")
    w.comment("A splash potion stays one")
    w.line("return PotionUtils.setPotion(new ItemStack(bottle.getItem()), result);")
    w.close_block()
    w.close_block(");")
    w.close_block()


def _full(vanilla_id: str) -> str:
    return vanilla_id if ":" in vanilla_id else f"minecraft:{vanilla_id}"


def _text(project: ModProject, recipe: BrewingRecipe, part: str) -> str:
    from mcstudio.export.base import full_item_id, full_potion_id
    value = getattr(recipe, part)
    return to_java_string(full_item_id(project, value) if part == "ingredient" else full_potion_id(project, value))
