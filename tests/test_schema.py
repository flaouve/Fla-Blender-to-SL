import json
from pathlib import Path
from fla_blender_to_sl.handoff_instructions import build_ai_instructions_md
from fla_blender_to_sl.schema import (
    ALL_KEYCARD_PERMISSIONS,
    BlockType,
    DoorType,
    KeycardPermissions,
    LightType,
    PrimitiveFlags,
    PrimitiveType,
    SchematicObjectDataList,
    ShadowType,
    Vec2,
    Vec3,
    make_door_block,
    make_light_block,
    make_primitive_block,
    make_speaker_block,
    make_text_block,
)


def test_primitive_block_matches_fla_sl_schema():
    block = make_primitive_block(
        name="Wall_01",
        object_id=1001,
        parent_id=1000,
        position=Vec3(1.0, 2.0, 3.0),
        rotation=Vec3(0.0, 90.0, 0.0),
        scale=Vec3(4.0, 3.0, 0.2),
        primitive_type=PrimitiveType.CUBE,
        color="434B56FF",
        flags=PrimitiveFlags.COLLIDABLE | PrimitiveFlags.VISIBLE,
        static=True,
    )
    doc = SchematicObjectDataList(root_object_id=1000, blocks=[block])
    parsed = json.loads(doc.to_json())

    assert parsed["RootObjectId"] == 1000
    b = parsed["Blocks"][0]
    assert b["Name"] == "Wall_01"
    assert b["ObjectId"] == 1001
    assert b["ParentId"] == 1000
    assert b["BlockType"] == 1
    assert "AnimatorName" not in b
    assert b["Properties"] == {
        "PrimitiveType": 3,
        "Color": "434B56FF",
        "PrimitiveFlags": 3,
        "Static": True,
    }


def test_light_block_scales_intensity_and_range_by_100():
    block = make_light_block(
        name="CeilingLight",
        object_id=1002,
        parent_id=1000,
        position=Vec3(0.0, 3.0, 0.0),
        rotation=Vec3(90.0, 0.0, 0.0),
        light_type=LightType.POINT,
        color="FFFFFFFF",
        unity_intensity=1.5,
        unity_range=10.0,
        shadow_type=ShadowType.SOFT,
    )
    props = block.to_dict()["Properties"]
    assert props["LightType"] == 2
    assert props["Intensity"] == 150.0
    assert props["Range"] == 1000.0
    assert props["Shape"] == 0
    assert props["SpotAngle"] == 30.0
    assert props["InnerSpotAngle"] == 21.8
    assert props["ShadowStrength"] == 1.0
    assert props["ShadowType"] == 2


def test_text_block_formats_tmp_tags_and_omits_z_in_display_size():
    block = make_text_block(
        name="Sign",
        object_id=1003,
        parent_id=1000,
        position=Vec3(0.0, 2.0, 0.0),
        rotation=Vec3(0.0, 180.0, 0.0),
        scale=Vec3(0.03, 0.03, 0.03),
        text="SITE-83",
        color="FFFFFFFF",
        font_size=14.0,
        align="center",
        display_size=Vec2(20.0, 5.0),
    )
    props = block.to_dict()["Properties"]
    assert props["Text"] == "<align=center><color=#FFFFFFFF><size=14.0>SITE-83</size></color></align>"
    assert props["DisplaySize"] == {"x": 20.0, "y": 5.0}
    assert "z" not in props["DisplaySize"]


def test_primitive_type_includes_mer15_primitives():
    assert PrimitiveType.CONE == 6
    assert PrimitiveType.TRIANGLE == 7
    assert PrimitiveType.TRIANGLE_SOLID == 8
    assert PrimitiveType.TRIANGLE90 == 9
    assert PrimitiveType.TRIANGLE90_SOLID == 10


def test_ai_instructions_documents_mer15_primitives():
    md = build_ai_instructions_md("Scene.json", 1)
    for token in ("`6` (`Cone`)", "`7` (`Triangle`)", "`8` (`TriangleSolid`)", "`9` (`Triangle90`)", "`10` (`Triangle90Solid`)"):
        assert token in md


def test_block_type_includes_all_13_upstream_values():
    expected = {
        "EMPTY": 0,
        "PRIMITIVE": 1,
        "LIGHT": 2,
        "PICKUP": 3,
        "WORKSTATION": 4,
        "SCHEMATIC": 5,
        "TELEPORT": 6,
        "LOCKER": 7,
        "TEXT": 8,
        "INTERACTABLE": 9,
        "WAYPOINT": 10,
        "DOOR": 11,
        "SPEAKER": 12,
    }
    assert {bt.name: int(bt) for bt in BlockType} == expected


def test_door_type_includes_all_18_upstream_values():
    expected = {
        "LCZ": 0,
        "HCZ": 1,
        "EZ": 2,
        "BULKDOOR": 3,
        "GATE": 4,
        "LCZ_KEYCARD": 5,
        "EZ_KEYCARD": 6,
        "GATE_KEYCARD": 7,
        "CHECKPOINT": 8,
        "CHECKPOINT_GATE": 9,
        "PRISON": 10,
        "SZ_EXTERIOR": 11,
        "SZ_EXTERIOR_DOUBLE": 12,
        "SZ_INTERIOR": 13,
        "GARAGE_YELLOW": 14,
        "GARAGE_WHITE": 15,
        "GARAGE_WHITE_TALL": 16,
        "SCP914": 17,
    }
    assert {dt.name: int(dt) for dt in DoorType} == expected


def test_keycard_permissions_flags_and_all_mask():
    expected = {
        "NONE": 0,
        "CHECKPOINTS": 1,
        "EXIT_GATES": 2,
        "INTERCOM": 4,
        "ALPHA_WARHEAD": 8,
        "CONTAINMENT_LEVEL_ONE": 16,
        "CONTAINMENT_LEVEL_TWO": 32,
        "CONTAINMENT_LEVEL_THREE": 64,
        "ARMORY_LEVEL_ONE": 128,
        "ARMORY_LEVEL_TWO": 256,
        "ARMORY_LEVEL_THREE": 512,
        "SCP_OVERRIDE": 1024,
    }
    for name, value in expected.items():
        assert int(KeycardPermissions[name]) == value
    assert ALL_KEYCARD_PERMISSIONS == 0x7FF
    assert sum(expected.values()) == ALL_KEYCARD_PERMISSIONS


def test_primitive_block_animated_flag_omitted_by_default_and_included_when_true():
    default_block = make_primitive_block(
        name="StaticPrim",
        object_id=1001,
        parent_id=1000,
        position=Vec3(),
        rotation=Vec3(),
        scale=Vec3(1.0, 1.0, 1.0),
        primitive_type=PrimitiveType.CUBE,
    )
    assert "Animated" not in default_block.to_dict()["Properties"]

    false_block = make_primitive_block(
        name="FalseAnimPrim",
        object_id=1002,
        parent_id=1000,
        position=Vec3(),
        rotation=Vec3(),
        scale=Vec3(1.0, 1.0, 1.0),
        primitive_type=PrimitiveType.CUBE,
        animated=False,
    )
    assert "Animated" not in false_block.to_dict()["Properties"]

    anim_block = make_primitive_block(
        name="AnimPrim",
        object_id=1003,
        parent_id=1000,
        position=Vec3(),
        rotation=Vec3(),
        scale=Vec3(1.0, 1.0, 1.0),
        primitive_type=PrimitiveType.CUBE,
        animated=True,
    )
    assert anim_block.to_dict()["Properties"]["Animated"] is True


def test_door_block_defaults_and_keycard_permissions_masking():
    default_door = make_door_block(
        name="Door_01",
        object_id=1004,
        parent_id=1000,
    )
    d_dict = default_door.to_dict()
    assert d_dict["BlockType"] == 11
    assert d_dict["Position"] == {"x": 0.0, "y": 0.0, "z": 0.0}
    assert d_dict["Rotation"] == {"x": 0.0, "y": 0.0, "z": 0.0}
    assert d_dict["Scale"] == {"x": 1.0, "y": 1.0, "z": 1.0}
    assert d_dict["Properties"] == {
        "DoorType": 0,
        "IsOpen": False,
        "IsLocked": False,
        "RequiredPermissions": 0,
        "RequireAll": True,
        "Static": False,
    }

    # Mask -1 (Unity Inspector Everything) and undefined high bits to 0x7FF
    masked_minus_one = make_door_block(
        name="Door_All",
        object_id=1005,
        parent_id=1000,
        door_type=DoorType.GATE_KEYCARD,
        is_open=True,
        is_locked=True,
        required_permissions=-1,
        require_all=False,
        static=True,
    )
    assert masked_minus_one.to_dict()["Properties"] == {
        "DoorType": 7,
        "IsOpen": True,
        "IsLocked": True,
        "RequiredPermissions": 0x7FF,
        "RequireAll": False,
        "Static": True,
    }

    combined = make_door_block(
        name="Door_Combo",
        object_id=1006,
        parent_id=1000,
        required_permissions=KeycardPermissions.CHECKPOINTS | KeycardPermissions.EXIT_GATES | 0x8000,
    )
    assert combined.to_dict()["Properties"]["RequiredPermissions"] == 3


def test_speaker_block_with_and_without_audio_file():
    default_speaker = make_speaker_block(
        name="Speaker_Default",
        object_id=1007,
        parent_id=1000,
    )
    s_dict = default_speaker.to_dict()
    assert s_dict["BlockType"] == 12
    assert s_dict["Position"] == {"x": 0.0, "y": 0.0, "z": 0.0}
    assert s_dict["Rotation"] == {"x": 0.0, "y": 0.0, "z": 0.0}
    assert s_dict["Scale"] == {"x": 1.0, "y": 1.0, "z": 1.0}
    assert "AudioFile" not in s_dict["Properties"]
    assert s_dict["Properties"] == {
        "Volume": 1.0,
        "Loop": True,
        "IsSpatial": True,
        "MinDistance": 1.0,
        "MaxDistance": 15.0,
        "Static": False,
    }

    empty_audio_speaker = make_speaker_block(
        name="Speaker_EmptyAudio",
        object_id=1008,
        parent_id=1000,
        audio_file="",
    )
    assert "AudioFile" not in empty_audio_speaker.to_dict()["Properties"]

    whitespace_audio_speaker = make_speaker_block(
        name="Speaker_WhitespaceAudio",
        object_id=1010,
        parent_id=1000,
        audio_file="   ",
    )
    assert "AudioFile" not in whitespace_audio_speaker.to_dict()["Properties"]

    custom_speaker = make_speaker_block(
        name="Speaker_Alarm",
        object_id=1009,
        parent_id=1000,
        position=Vec3(1.0, 2.0, 3.0),
        rotation=Vec3(0.0, 45.0, 0.0),
        scale=Vec3(1.0, 1.0, 1.0),
        volume=0.75,
        loop=False,
        is_spatial=False,
        min_distance=2.5,
        max_distance=30.0,
        audio_file="alarm.ogg",
        static=True,
    )
    assert custom_speaker.to_dict()["Properties"] == {
        "Volume": 0.75,
        "Loop": False,
        "IsSpatial": False,
        "MinDistance": 2.5,
        "MaxDistance": 30.0,
        "AudioFile": "alarm.ogg",
        "Static": True,
    }


def test_ai_instructions_documents_flamapeditorreborn_and_new_block_types():
    md = build_ai_instructions_md("Scene.json", 1)
    assert "Fla-SL-CustomObjects" in md
    assert "FlaMapEditorReborn" in md
    assert "FlaProjectMER" not in md

    for token in (
        "`0` (`Empty`)",
        "`1` (`Primitive`)",
        "`2` (`Light`)",
        "`3` (`Pickup`)",
        "`4` (`Workstation`)",
        "`5` (`Schematic`)",
        "`6` (`Teleport`)",
        "`7` (`Locker`)",
        "`8` (`Text`)",
        "`9` (`Interactable`)",
        "`10` (`Waypoint`)",
        "`11` (`Door`)",
        "`12` (`Speaker`)",
    ):
        assert token in md

    assert "RequiredPermissions" in md
    assert "0x7FF" in md
    assert "-1" in md
    for ext in (".wav", ".ogg", ".mp3"):
        assert ext in md
    assert "Animated: true" in md


def test_no_stale_flaprojectmer_references_and_version_040():
    repo_root = Path(__file__).resolve().parent.parent
    targets = [
        repo_root / "README.md",
        repo_root / "pyproject.toml",
        *sorted((repo_root / "src").rglob("*.py")),
        *sorted((repo_root / "blender_addon").rglob("*.py")),
        *sorted((repo_root / "blender_addon").rglob("*.toml")),
    ]
    stale = [
        str(p.relative_to(repo_root))
        for p in targets
        if "FlaProjectMER" in p.read_text(encoding="utf-8")
    ]
    assert stale == []

    assert 'version = "0.4.0"' in (repo_root / "pyproject.toml").read_text(encoding="utf-8")
    manifest = (repo_root / "blender_addon/fla_blender_to_sl_addon/blender_manifest.toml").read_text(encoding="utf-8")
    assert 'version = "0.4.0"' in manifest
    init_py = (repo_root / "blender_addon/fla_blender_to_sl_addon/__init__.py").read_text(encoding="utf-8")
    assert '"version": (0, 4, 0)' in init_py
    operators_py = (repo_root / "blender_addon/fla_blender_to_sl_addon/operators.py").read_text(encoding="utf-8")
    assert 'bl_label = "Export to FlaMapEditorReborn (.json)"' in operators_py
    assert "ProjectMER" not in operators_py
    assert "ProjectMER" not in (repo_root / "README.md").read_text(encoding="utf-8")
