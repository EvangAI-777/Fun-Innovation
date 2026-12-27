"""Commands: the model, the Java they turn into and what the validator says about them."""

import pytest

from mcstudio.codegen.commands import generate_commands_class
from mcstudio.export.base import export_project
from mcstudio.model.command import ArgumentType, Command, CommandNode
from mcstudio.model.project import ModProject
from mcstudio.validate import validate

INT, WORD, TEXT = ArgumentType.INTEGER, ArgumentType.WORD, ArgumentType.TEXT


def found(*commands: Command) -> list[str]:
    return [str(p) for p in validate(ModProject("mm", "M", commands=list(commands)))]


def java(*commands: Command, loader: str = "fabric") -> str:
    return generate_commands_class(list(commands), "com.mm.mm", "Mm", loader)


HEAL = Command("heal", permission=2, aliases=["fix"], reply="Healed", children=[
    CommandNode("target", ArgumentType.PLAYER, reply="Healed {target}.", body_lines=["target.heal(20);"], children=[
        CommandNode("amount", ArgumentType.DECIMAL, 0.5, 20, body_lines=["target.heal(amount);", "return 7;"]),
    ]),
])


class TestModel:
    def test_round_trip(self, tmp_path):
        p = ModProject("mm", "M", commands=[HEAL, Command("x", reply="")])
        assert ModProject.load(p.save(tmp_path / "p.json")).commands == p.commands

    @pytest.mark.parametrize("make", [
        lambda: Command("/heal"), lambda: Command("two words"), lambda: Command("a", permission=5),
        lambda: Command("a", argument=WORD), lambda: Command("a", aliases=["b c"]), lambda: CommandNode(""),
    ])
    def test_limits(self, make):
        with pytest.raises(ValueError):
            make()

    def test_duplicate(self):
        with pytest.raises(ValueError, match="Duplicate command"):
            ModProject("mm", "M", commands=[HEAL]).add_command(Command("heal"))


class TestJava:
    def test_tree(self):
        code = java(HEAL)
        assert 'for (String name : new String[] {"heal", "fix"}) {' in code
        assert """
            dispatcher.register(Commands.literal(name)
                .requires(source -> source.hasPermission(2))
                .executes(MmCommands::runHeal)
                .then(Commands.argument("target", EntityArgument.player())
                    .executes(MmCommands::runHealTarget)
                    .then(Commands.argument("amount", FloatArgumentType.floatArg(0.5f, 20f))
                        .executes(MmCommands::runHealTargetAmount))));
""" in code

    def test_handlers(self):
        code = java(HEAL)
        handler = code[code.index("int runHealTarget("):code.index("int runHealTargetAmount(")]
        assert 'ServerPlayer target = EntityArgument.getPlayer(context, "target");' in handler
        assert 'Component.literal("Healed ").append(target.getDisplayName()).append(".")' in handler
        assert handler.index("sendSuccess") < handler.index("target.heal(20);") < handler.index("return 1;")
        # A body that already returned can't have another return after it
        assert "return 1;" not in code[code.index("int runHealTargetAmount("):]

    def test_same_method_name_twice(self):
        code = java(Command("a", children=[CommandNode("b-c", reply="1"), CommandNode("b_c", reply="2")]))
        assert "int runABC(" in code and "int runABC_1(" in code

    @pytest.mark.parametrize("low,high,expected", [
        (None, None, "integer()"), (1, None, "integer(1)"), (None, 5, "integer(Integer.MIN_VALUE, 5)"), (1, 5, "integer(1, 5)"),
    ])
    def test_limits(self, low, high, expected):
        assert expected in java(Command("a", children=[CommandNode("n", INT, low, high, reply="{n}")]))

    @pytest.mark.parametrize("loader,call", [
        ("fabric", "MmCommands.register();"), ("quilt", "MmCommands.register();"),
        ("forge", "MinecraftForge.EVENT_BUS.addListener(MmCommands::register);"),
        ("neoforge", "NeoForge.EVENT_BUS.addListener(MmCommands::register);"),
    ])
    def test_hooked_up(self, loader, call, tmp_path):
        root = export_project(ModProject("mm", "M", commands=[HEAL]), loader, tmp_path)
        assert call in next(root.rglob("Mm.java")).read_text()
        assert next(root.rglob("MmCommands.java")).read_text() == java(HEAL, loader=loader)


class TestValidate:
    def test_good(self):
        assert found(HEAL) == []

    @pytest.mark.parametrize("command,message", [
        (Command("a"), "warning: command '/a': does nothing"),
        (Command("give", reply=""), "Minecraft already has /give"),
        (Command("b", reply="", aliases=["tp"]), "Minecraft already has /tp"),
        (Command("a", reply="Hi {who}"), "the reply has {who}, but there is no argument"),
        (Command("a", children=[CommandNode("class", WORD, reply="")]), "argument 'class' can't be used as a name"),
        (Command("a", children=[CommandNode("source", WORD, reply="")]), "argument 'source' can't be used as a name"),
        (Command("a", children=[CommandNode("x-y", WORD, reply="")]), "error: command '/a <x-y>': argument 'x-y' can't"),
        (Command("a", children=[CommandNode("b", reply=""), CommandNode("b", reply="")]), "more than one 'b'"),
        (Command("a", children=[CommandNode("n", WORD, children=[CommandNode("n", INT, reply="")])]), "two arguments called 'n'"),
        (Command("a", children=[CommandNode("t", TEXT, children=[CommandNode("b", reply="")])]), "nothing can come after 't'"),
        (Command("a", children=[CommandNode("n", INT, 5, 1, reply="")]), "minimum of 'n' is above"),
        (Command("a", children=[CommandNode("n", INT, 0.5, reply="")]), "must each be a whole number"),
        (Command("a", children=[CommandNode("n", WORD, 1, reply="")]), "a word argument has no minimum"),
    ])
    def test_mistakes(self, command, message):
        problems = found(command)
        assert len(problems) == 1 and message in problems[0]

    def test_shared_names(self):
        assert "error: command 'fix': more than one command or alias has this name" in found(HEAL, Command("fix", reply=""))

    def test_wrong_types(self):
        command = Command("a", reply="", children=[CommandNode("b", reply="")])
        command.children[0].permission = "op"
        assert found(command) == ["error: command 'a': children 1 permission must be a whole number, got 'op'"]
