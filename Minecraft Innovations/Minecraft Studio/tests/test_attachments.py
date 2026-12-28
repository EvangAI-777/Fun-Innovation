"""Data attachments: the model, their Java for each loader and what the validator says about them."""

import pytest

from mcstudio.codegen.attachments import generate_attachments_class, generate_data_class
from mcstudio.codegen.compat import McVersion
from mcstudio.export.base import export_project
from mcstudio.model.attachment import Attachment, AttachmentTarget
from mcstudio.model.data import DataField, DataType
from mcstudio.model.project import ModProject
from mcstudio.validate import validate

COUNT = [DataField("count", default=3)]


def attachments_java(loader: str, *attachments: Attachment, version: str = "1.21.4") -> str:
    return generate_attachments_class(list(attachments), "com.mm.mm", "Mm", loader, McVersion(version))


def found(*attachments: Attachment) -> list[str]:
    return [str(p) for p in validate(ModProject("mm", "M", attachments=list(attachments)))]


class TestModel:
    def test_round_trip(self, tmp_path):
        p = ModProject("mm", "M", attachments=[
            Attachment("mana", fields=[DataField("a", DataType.TEXT, "x")], copy_on_death=True),
            Attachment("info", AttachmentTarget.CHUNK, COUNT),
        ])
        assert ModProject.load(p.save(tmp_path / "p.json")).attachments == p.attachments

    def test_bad_and_duplicate_ids(self):
        with pytest.raises(ValueError):
            Attachment("Mana")
        p = ModProject("mm", "M")
        p.add_attachment(Attachment("mana"))
        with pytest.raises(ValueError):
            p.add_attachment(Attachment("mana"))

    def test_names(self):
        a = Attachment("skill/tree-1")
        assert (a.java_name, a.java_class_name, a.java_constant) == ("SkillTree1", "SkillTree1Data", "SKILL_TREE_1")


class TestJava:
    def test_data_class(self):
        code = generate_data_class(Attachment("mana", fields=COUNT), "p", "fabric", McVersion("1.21.4"))
        for line in (
            "private int count = 3;", "public int getCount() {", "public void setCount(int count) {",
            'tag.putInt("count", count);', "CompoundTag.CODEC.xmap(ManaData::new, ManaData::save)",
        ):
            assert line in code
        assert "Codec" not in generate_data_class(Attachment("mana", fields=COUNT), "p", "forge", McVersion("1.21.4"))

    @pytest.mark.parametrize("loader,lines", [
        ("fabric", [".persistent(ManaData.CODEC).initializer(ManaData::new).copyOnDeath()", "getAttachedOrCreate(MANA)"]),
        ("quilt", ["AttachmentRegistry.<ManaData>builder()"]),
        ("neoforge", [".serialize(ManaData.CODEC).copyOnDeath().build()", "target.getData(MANA)"]),
        ("forge", ["target.getCapability(MANA).orElseGet(ManaData::new)", "addGenericListener(Entity.class",
                   "getMana(event.getEntity()).load(getMana(event.getOriginal()).save());"]),
    ])
    def test_registration(self, loader, lines):
        code = attachments_java(loader, Attachment("mana", fields=COUNT, copy_on_death=True))
        assert "public static ManaData getMana(Player target) {" in code
        for line in lines:
            assert line in code

    def test_lost_on_death(self):
        a = Attachment("mana", fields=COUNT)
        assert "copyOnDeath" not in attachments_java("fabric", a) + attachments_java("neoforge", a)
        assert "if (!event.isWasDeath()) getMana(" in attachments_java("forge", a)

    @pytest.mark.parametrize("target,java,event", [
        (AttachmentTarget.ENTITY, "Entity", "Entity"), (AttachmentTarget.CHUNK, "LevelChunk", "LevelChunk"),
        (AttachmentTarget.WORLD, "ServerLevel", "Level"),
    ])
    def test_targets(self, target, java, event):
        code = attachments_java("forge", Attachment("info", target, COUNT))
        assert f"getInfo({java} target)" in code and f"AttachCapabilitiesEvent<{event}> event" in code
        assert "PlayerEvent" not in code

    @pytest.mark.parametrize("version,line", [
        ("1.20.4", "target.setUnsaved(true);"), ("1.21.4", "target.markUnsaved();"),
    ])
    def test_chunks_are_marked_to_be_saved(self, version, line):
        a = Attachment("info", AttachmentTarget.CHUNK, COUNT)
        for loader in ("fabric", "neoforge", "forge"):
            assert line in attachments_java(loader, a, version=version)

    @pytest.mark.parametrize("loader", ["fabric", "quilt", "forge", "neoforge"])
    def test_export(self, loader, tmp_path):
        root = export_project(ModProject("mm", "M", attachments=[Attachment("mana", fields=COUNT)]), loader, tmp_path)
        files = {f.name: f.read_text() for f in root.rglob("*.java")}
        assert "MmAttachments.register(" in files["Mm.java"] and {"ManaData.java", "MmAttachments.java"} <= set(files)


class TestValidate:
    def test_good(self):
        assert found(Attachment("mana", fields=COUNT, copy_on_death=True), Attachment("b", AttachmentTarget.WORLD, COUNT)) == []

    @pytest.mark.parametrize("bad,message", [
        (Attachment("a"), "warning: attachment 'a': has no fields"),
        (Attachment("a", AttachmentTarget.CHUNK, COUNT, True), "copy_on_death does nothing for a chunk"),
        (Attachment("a", fields=[DataField("tag")]), "error: attachment 'a': field 'tag' has a name"),
        (Attachment("a", fields=[DataField("a", default="x")]), "must be a whole number"),
    ])
    def test_mistakes(self, bad, message):
        problems = found(bad)
        assert len(problems) == 1 and message in problems[0]

    def test_clashes(self):
        assert "turns into the same Java name" in found(Attachment("a_b", fields=COUNT), Attachment("a.b", fields=COUNT))[0]
