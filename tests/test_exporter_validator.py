import numpy as np
import trimesh
from fla_blender_to_sl.exporter import ComplexMode, ExportConfig, export_scene
from fla_blender_to_sl.ir import MaterialInfo, MeshData, NodeKind, SceneGraph, SceneNode
from fla_blender_to_sl.schema import (
    ALL_KEYCARD_PERMISSIONS,
    BlockType,
    DoorType,
    KeycardPermissions,
    PrimitiveType,
    Vec3,
    make_door_block,
    make_primitive_block,
    make_speaker_block,
)
from fla_blender_to_sl.validator import validate_schematic


def _mat() -> MaterialInfo:
    return MaterialInfo(name="Concrete", base_color_linear=(0.4, 0.4, 0.4, 1.0))


def test_non_uniform_parent_scale_flattens_without_shear():
    # Review Focus #3: Parent Empty with non-uniform scale must export with scale (1,1,1)
    parent_mat = np.diag([2.0, 1.0, 3.0, 1.0])
    child_mat = np.eye(4)
    child_mat[:3, 3] = [1.0, 0.0, 0.0]
    box = trimesh.creation.box(extents=(1.0, 1.0, 1.0))

    graph = SceneGraph(
        name="Test Room",
        nodes=[
            SceneNode("p1", "RoomRoot", NodeKind.EMPTY, None, parent_mat),
            SceneNode("c1", "Wall", NodeKind.MESH, "p1", child_mat, mesh=MeshData(box.vertices, box.faces, _mat())),
        ],
    )
    result = export_scene(graph)
    blocks = result.schematic.to_dict()["Blocks"]
    empty_b = next(b for b in blocks if b["Name"] == "RoomRoot")
    wall_b = next(b for b in blocks if b["Name"] == "Wall")

    assert empty_b["Scale"] == {"x": 1.0, "y": 1.0, "z": 1.0}
    assert wall_b["Scale"]["x"] == 2.0
    assert wall_b["Scale"]["y"] == 3.0
    assert wall_b["Position"]["x"] == 2.0


def test_exporter_emits_handoff_manifest_for_complex_meshes():
    # Review Focus #4: Complex mesh in AI_HANDOFF mode creates Empty placeholder + HandoffEntry
    torus = trimesh.creation.torus(major_radius=1.0, minor_radius=0.25)
    graph = SceneGraph(
        name="LogoMap",
        nodes=[
            SceneNode("t1", "MTF_Ring", NodeKind.MESH, None, np.eye(4), mesh=MeshData(torus.vertices, torus.faces, _mat())),
        ],
    )
    res = export_scene(graph, ExportConfig(complex_mode=ComplexMode.AI_HANDOFF))
    assert len(res.handoff_entries) == 1
    assert res.handoff_entries[0].name == "MTF_Ring"
    blocks = res.schematic.to_dict()["Blocks"]
    assert blocks[0]["BlockType"] == 0  # Empty placeholder


def test_exporter_sanitizes_names_and_clamps_zero_scale():
    # Review Focus #5: Spaces removed from schematic name; zero thickness clamped >= 0.002
    quad = trimesh.creation.box(extents=(2.0, 2.0, 0.0))
    graph = SceneGraph(
        name="My SCP Map 01",
        nodes=[
            SceneNode("q1", "Floor", NodeKind.MESH, None, np.eye(4), mesh=MeshData(quad.vertices, quad.faces, _mat())),
            SceneNode("q2", "Floor", NodeKind.MESH, None, np.eye(4), mesh=MeshData(quad.vertices, quad.faces, _mat())),
        ],
    )
    res = export_scene(graph)
    assert " " not in res.schematic_name
    report = validate_schematic(res.schematic.to_dict())
    assert report.valid
    assert report.block_count == 2
    ids = [b["ObjectId"] for b in res.schematic.to_dict()["Blocks"]]
    assert len(set(ids)) == 2
    assert all(b["Scale"]["y"] >= 0.002 for b in res.schematic.to_dict()["Blocks"])


def _base_primitive_doc(properties: dict) -> dict:
    return {
        "RootObjectId": 1000,
        "Blocks": [
            {
                "Name": "Prim",
                "ObjectId": 1001,
                "ParentId": 1000,
                "Position": {"x": 0.0, "y": 0.0, "z": 0.0},
                "Rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                "Scale": {"x": 1.0, "y": 1.0, "z": 1.0},
                "BlockType": 1,
                "Properties": properties,
            }
        ],
    }


def test_validator_accepts_all_mer15_primitive_types():
    for ptype in range(0, 11):
        doc = _base_primitive_doc(
            {"PrimitiveType": ptype, "Color": "FFFFFFFF", "PrimitiveFlags": 3, "Static": False}
        )
        report = validate_schematic(doc)
        assert report.valid, f"Expected PrimitiveType={ptype} to be valid, got {report.errors}"


def test_validator_rejects_invalid_primitive_type():
    for bad in (-1, 11, True, "3", None):
        doc = _base_primitive_doc(
            {"PrimitiveType": bad, "Color": "FFFFFFFF", "PrimitiveFlags": 3, "Static": False}
        )
        report = validate_schematic(doc)
        assert not report.valid, f"Expected PrimitiveType={bad!r} to fail"
        assert any("PrimitiveType" in e for e in report.errors)


def test_validator_rejects_invalid_primitive_flags():
    for bad in (-1, 4, True, "3"):
        doc = _base_primitive_doc(
            {"PrimitiveType": 3, "Color": "FFFFFFFF", "PrimitiveFlags": bad, "Static": False}
        )
        report = validate_schematic(doc)
        assert not report.valid, f"Expected PrimitiveFlags={bad!r} to fail"
        assert any("PrimitiveFlags" in e for e in report.errors)


def test_validator_rejects_non_bool_static():
    for bad in ("true", 1, 0):
        doc = _base_primitive_doc(
            {"PrimitiveType": 3, "Color": "FFFFFFFF", "PrimitiveFlags": 3, "Static": bad}
        )
        report = validate_schematic(doc)
        assert not report.valid, f"Expected Static={bad!r} to fail"
        assert any("Static" in e for e in report.errors)


def test_validator_checks_text_block_display_size_and_text():
    bad_display_size_z = {
        "RootObjectId": 1000,
        "Blocks": [
            {
                "Name": "Sign",
                "ObjectId": 1001,
                "ParentId": 1000,
                "Position": {"x": 0.0, "y": 0.0, "z": 0.0},
                "Rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                "Scale": {"x": 0.03, "y": 0.03, "z": 0.03},
                "BlockType": 8,
                "Properties": {
                    "Text": "Hello",
                    "DisplaySize": {"x": 20.0, "y": 5.0, "z": 0.0},
                    "Static": False,
                },
            }
        ],
    }
    report = validate_schematic(bad_display_size_z)
    assert not report.valid
    assert any("DisplaySize" in e for e in report.errors)

    missing_text = {
        "RootObjectId": 1000,
        "Blocks": [
            {
                "Name": "Sign",
                "ObjectId": 1001,
                "ParentId": 1000,
                "Position": {"x": 0.0, "y": 0.0, "z": 0.0},
                "Rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                "Scale": {"x": 0.03, "y": 0.03, "z": 0.03},
                "BlockType": 8,
                "Properties": {
                    "DisplaySize": {"x": 20.0, "y": 5.0},
                    "Static": False,
                },
            }
        ],
    }
    report_missing = validate_schematic(missing_text)
    assert not report_missing.valid
    assert any("Text" in e for e in report_missing.errors)

    bad_display_size_xy = {
        "RootObjectId": 1000,
        "Blocks": [
            {
                "Name": "Sign",
                "ObjectId": 1001,
                "ParentId": 1000,
                "Position": {"x": 0.0, "y": 0.0, "z": 0.0},
                "Rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                "Scale": {"x": 0.03, "y": 0.03, "z": 0.03},
                "BlockType": 8,
                "Properties": {
                    "Text": "Hello",
                    "DisplaySize": {"x": True, "y": "5"},
                    "Static": False,
                },
            }
        ],
    }
    report_xy = validate_schematic(bad_display_size_xy)
    assert not report_xy.valid
    assert any("DisplaySize.x" in e for e in report_xy.errors)
    assert any("DisplaySize.y" in e for e in report_xy.errors)


def test_validator_requires_color_on_primitive_block():
    doc = _base_primitive_doc({"PrimitiveType": 3, "PrimitiveFlags": 3, "Static": False})
    report = validate_schematic(doc)
    assert not report.valid
    assert any("Color" in e for e in report.errors)


def test_validator_rejects_bool_block_type():
    for bad_bool in (True, False):
        doc = {
            "RootObjectId": 1000,
            "Blocks": [
                {
                    "Name": "BoolPrim",
                    "ObjectId": 1001,
                    "ParentId": 1000,
                    "Position": {"x": 0.0, "y": 0.0, "z": 0.0},
                    "Rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                    "Scale": {"x": 2.0, "y": 2.0, "z": 2.0},
                    "BlockType": bad_bool,
                    "Properties": {"PrimitiveType": 3, "Color": "FFFFFFFF", "PrimitiveFlags": 3},
                }
            ],
        }
        report = validate_schematic(doc)
        assert not report.valid
        assert any("BlockType" in e for e in report.errors)
        assert not any("Empty Block" in e for e in report.errors)


def test_exporter_decompose_divides_cylinder_height_by_two():
    cyl = trimesh.creation.cylinder(radius=0.5, height=4.0, sections=24)
    sphere = trimesh.creation.uv_sphere(radius=0.5, count=[16, 16])
    sphere.apply_translation((3.0, 0.0, 0.0))
    combined = trimesh.util.concatenate([cyl, sphere])

    graph = SceneGraph(
        name="MixedDecompose",
        nodes=[
            SceneNode("m1", "Props", NodeKind.MESH, None, np.eye(4), mesh=MeshData(combined.vertices, combined.faces, _mat())),
        ],
    )
    res = export_scene(graph, ExportConfig(complex_mode=ComplexMode.DECOMPOSE, max_primitives_per_complex=8))
    blocks = res.schematic.to_dict()["Blocks"]
    cyl_blocks = [b for b in blocks if b.get("BlockType") == 1 and b["Properties"]["PrimitiveType"] == 2]
    assert len(cyl_blocks) == 1
    # Blender cylinder height 4.0 -> Unity Cylinder Scale.y = 4.0 / 2.0 = 2.0
    assert np.isclose(cyl_blocks[0]["Scale"]["y"], 2.0, atol=0.05)


def _base_block_doc(block_type: int | BlockType, properties: dict | None = None, name: str = "Obj") -> dict:
    block: dict = {
        "Name": name,
        "ObjectId": 1001,
        "ParentId": 1000,
        "Position": {"x": 0.0, "y": 0.0, "z": 0.0},
        "Rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
        "Scale": {"x": 1.0, "y": 1.0, "z": 1.0},
        "BlockType": int(block_type),
    }
    if properties is not None:
        block["Properties"] = properties
    return {"RootObjectId": 1000, "Blocks": [block]}


def test_validator_primitive_animated_bool():
    for val in (True, False):
        prim = make_primitive_block(
            name="AnimPrim",
            object_id=1001,
            parent_id=1000,
            position=Vec3(),
            rotation=Vec3(),
            scale=Vec3(1.0, 1.0, 1.0),
            primitive_type=PrimitiveType.CUBE,
            animated=val,
        )
        assert validate_schematic({"RootObjectId": 1000, "Blocks": [prim.to_dict()]}).valid

        doc = _base_primitive_doc(
            {"PrimitiveType": 3, "Color": "FFFFFFFF", "PrimitiveFlags": 3, "Static": False, "Animated": val}
        )
        report = validate_schematic(doc)
        assert report.valid, f"Expected Animated={val!r} to be valid, got {report.errors}"

    for bad in (1, 0, "true", None):
        doc = _base_primitive_doc(
            {"PrimitiveType": 3, "Color": "FFFFFFFF", "PrimitiveFlags": 3, "Static": False, "Animated": bad}
        )
        report = validate_schematic(doc)
        assert not report.valid, f"Expected Animated={bad!r} to fail"
        assert any("Animated" in e for e in report.errors)


def test_validator_door_valid_and_invalid():
    # Valid across all DoorType 0..17 and helper builder
    for dtype in range(0, 18):
        door = make_door_block(
            name="Door",
            object_id=1001,
            parent_id=1000,
            door_type=DoorType(dtype),
            is_open=True,
            is_locked=False,
            required_permissions=KeycardPermissions.CHECKPOINTS | KeycardPermissions.EXIT_GATES,
            require_all=False,
        )
        doc = {"RootObjectId": 1000, "Blocks": [door.to_dict()]}
        report = validate_schematic(doc)
        assert report.valid, f"Expected DoorType={dtype} to be valid, got {report.errors}"

    # Optional fields omitted and max valid permissions
    min_doc = _base_block_doc(BlockType.DOOR, {"DoorType": 0, "RequiredPermissions": ALL_KEYCARD_PERMISSIONS})
    assert validate_schematic(min_doc).valid

    # Missing Properties
    no_props = _base_block_doc(BlockType.DOOR, None)
    r_no_props = validate_schematic(no_props)
    assert not r_no_props.valid
    assert any("Properties" in e for e in r_no_props.errors)

    # Invalid DoorType
    for bad_dt in (-1, 18, True, False, "0", 1.5, None):
        props = {"DoorType": bad_dt} if bad_dt is not None else {}
        r_dt = validate_schematic(_base_block_doc(BlockType.DOOR, props))
        assert not r_dt.valid, f"Expected DoorType={bad_dt!r} to fail"
        assert any("DoorType" in e for e in r_dt.errors)

    # Non-bool IsOpen / IsLocked / RequireAll
    for field_name in ("IsOpen", "IsLocked", "RequireAll"):
        for bad_bool in (1, 0, "true", None):
            r_bool = validate_schematic(_base_block_doc(BlockType.DOOR, {"DoorType": 0, field_name: bad_bool}))
            assert not r_bool.valid, f"Expected {field_name}={bad_bool!r} to fail"
            assert any(field_name in e for e in r_bool.errors)

    # Invalid RequiredPermissions (-1 Unity Everything, 0x800 undefined bit, bool, str)
    for bad_perm in (-1, 0x800, True, False, "1", None):
        r_perm = validate_schematic(_base_block_doc(BlockType.DOOR, {"DoorType": 0, "RequiredPermissions": bad_perm}))
        assert not r_perm.valid, f"Expected RequiredPermissions={bad_perm!r} to fail"
        assert any("RequiredPermissions" in e for e in r_perm.errors)


def test_validator_speaker_valid_warnings_and_invalid():
    # Valid via builder with supported extensions
    for ext in (".wav", ".OGG", ".mp3"):
        spk = make_speaker_block(
            name="Alarm",
            object_id=1001,
            parent_id=1000,
            volume=1.0,
            loop=True,
            is_spatial=True,
            min_distance=1.0,
            max_distance=15.0,
            audio_file=f"alarm{ext}",
        )
        r = validate_schematic({"RootObjectId": 1000, "Blocks": [spk.to_dict()]})
        assert r.valid, f"Expected {ext} speaker to be valid, got {r.errors}"
        assert r.warnings == []

    # Valid boundary: Volume=0, MinDistance=0, MaxDistance=0, no AudioFile
    boundary_doc = _base_block_doc(
        BlockType.SPEAKER,
        {"Volume": 0, "Loop": False, "IsSpatial": False, "MinDistance": 0, "MaxDistance": 0},
    )
    r_bound = validate_schematic(boundary_doc)
    assert r_bound.valid, f"Expected boundary speaker to be valid, got {r_bound.errors}"
    assert r_bound.warnings == []

    # Unsupported audio extension emits warning but remains valid
    for bad_ext_file in ("alarm.flac", "alarm_no_ext"):
        warn_doc = _base_block_doc(
            BlockType.SPEAKER,
            {
                "Volume": 1.0,
                "Loop": True,
                "IsSpatial": True,
                "MinDistance": 1.0,
                "MaxDistance": 10.0,
                "AudioFile": bad_ext_file,
            },
        )
        r_warn = validate_schematic(warn_doc)
        assert r_warn.valid
        assert any("AudioFile" in w for w in r_warn.warnings)

    # Missing Properties
    r_no_props = validate_schematic(_base_block_doc(BlockType.SPEAKER, None))
    assert not r_no_props.valid
    assert any("Properties" in e for e in r_no_props.errors)

    # Missing required keys
    r_missing = validate_schematic(_base_block_doc(BlockType.SPEAKER, {}))
    assert not r_missing.valid
    for key in ("Volume", "Loop", "IsSpatial", "MinDistance", "MaxDistance"):
        assert any(key in e for e in r_missing.errors)

    # Invalid Volume, MinDistance, MaxDistance < MinDistance, Loop, IsSpatial, AudioFile
    bad_cases = [
        ({"Volume": -0.1, "Loop": True, "IsSpatial": True, "MinDistance": 1.0, "MaxDistance": 5.0}, "Volume"),
        ({"Volume": True, "Loop": True, "IsSpatial": True, "MinDistance": 1.0, "MaxDistance": 5.0}, "Volume"),
        ({"Volume": 1.0, "Loop": 1, "IsSpatial": True, "MinDistance": 1.0, "MaxDistance": 5.0}, "Loop"),
        ({"Volume": 1.0, "Loop": True, "IsSpatial": "yes", "MinDistance": 1.0, "MaxDistance": 5.0}, "IsSpatial"),
        ({"Volume": 1.0, "Loop": True, "IsSpatial": True, "MinDistance": -1, "MaxDistance": 5.0}, "MinDistance"),
        ({"Volume": 1.0, "Loop": True, "IsSpatial": True, "MinDistance": True, "MaxDistance": 5.0}, "MinDistance"),
        ({"Volume": 1.0, "Loop": True, "IsSpatial": True, "MinDistance": 10.0, "MaxDistance": 5.0}, "MaxDistance"),
        ({"Volume": 1.0, "Loop": True, "IsSpatial": True, "MinDistance": 1.0, "MaxDistance": False}, "MaxDistance"),
        ({"Volume": 1.0, "Loop": True, "IsSpatial": True, "MinDistance": 1.0, "MaxDistance": 5.0, "AudioFile": ""}, "AudioFile"),
        ({"Volume": 1.0, "Loop": True, "IsSpatial": True, "MinDistance": 1.0, "MaxDistance": 5.0, "AudioFile": "   "}, "AudioFile"),
        ({"Volume": 1.0, "Loop": True, "IsSpatial": True, "MinDistance": 1.0, "MaxDistance": 5.0, "AudioFile": 123}, "AudioFile"),
        ({"Volume": 1.0, "Loop": True, "IsSpatial": True, "MinDistance": 1.0, "MaxDistance": 5.0, "AudioFile": "sounds/alarm.wav"}, "AudioFile"),
        ({"Volume": 1.0, "Loop": True, "IsSpatial": True, "MinDistance": 1.0, "MaxDistance": 5.0, "AudioFile": "../alarm.wav"}, "AudioFile"),
        ({"Volume": 1.0, "Loop": True, "IsSpatial": True, "MinDistance": 1.0, "MaxDistance": 5.0, "AudioFile": "a\\alarm.wav"}, "AudioFile"),
        ({"Volume": 1.0, "Loop": True, "IsSpatial": True, "MinDistance": 1.0, "MaxDistance": 5.0, "AudioFile": "C:alarm.wav"}, "AudioFile"),
    ]
    for props, expected_key in bad_cases:
        r_bad = validate_schematic(_base_block_doc(BlockType.SPEAKER, props))
        assert not r_bad.valid, f"Expected {props!r} to fail"
        assert any(expected_key in e for e in r_bad.errors)


def test_validator_waypoint_priority():
    assert validate_schematic(_base_block_doc(BlockType.WAYPOINT, None)).valid
    assert validate_schematic(_base_block_doc(BlockType.WAYPOINT, {})).valid
    for p in (0, 128, 255):
        assert validate_schematic(_base_block_doc(BlockType.WAYPOINT, {"Priority": p})).valid

    for bad_p in (-1, 256, True, False, 1.5, "10", None):
        r = validate_schematic(_base_block_doc(BlockType.WAYPOINT, {"Priority": bad_p}))
        assert not r.valid, f"Expected Priority={bad_p!r} to fail"
        assert any("Priority" in e for e in r.errors)


def test_validator_teleport_properties():
    assert validate_schematic(_base_block_doc(BlockType.TELEPORT, None)).valid
    assert validate_schematic(
        _base_block_doc(BlockType.TELEPORT, {"Cooldown": 0, "Targets": ["dest_1", "dest_2"], "Id": "tp_1"})
    ).valid
    assert validate_schematic(_base_block_doc(BlockType.TELEPORT, {"Cooldown": 2.5, "Targets": [], "Id": "a"})).valid

    for bad_cd in (-0.1, True, False, "1"):
        r = validate_schematic(_base_block_doc(BlockType.TELEPORT, {"Cooldown": bad_cd}))
        assert not r.valid
        assert any("Cooldown" in e for e in r.errors)

    for bad_targets in ("dest_1", [""], ["  "], [123], [None], None):
        r = validate_schematic(_base_block_doc(BlockType.TELEPORT, {"Targets": bad_targets}))
        assert not r.valid, f"Expected Targets={bad_targets!r} to fail"
        assert any("Targets" in e for e in r.errors)

    for bad_id in ("", "   ", 123, None):
        r = validate_schematic(_base_block_doc(BlockType.TELEPORT, {"Id": bad_id}))
        assert not r.valid, f"Expected Id={bad_id!r} to fail"
        assert any("Id" in e for e in r.errors)


def test_validator_pickup_properties():
    assert validate_schematic(_base_block_doc(BlockType.PICKUP, None)).valid
    r_unlocked = validate_schematic(
        _base_block_doc(BlockType.PICKUP, {"Chance": 0, "Uses": -1, "Locked": False})
    )
    assert r_unlocked.valid
    assert any("Locked" in w for w in r_unlocked.warnings)

    r_locked = validate_schematic(
        _base_block_doc(BlockType.PICKUP, {"Chance": 100.0, "Uses": 1, "Locked": True})
    )
    assert r_locked.valid
    assert r_locked.warnings == []

    r_default = validate_schematic(
        _base_block_doc(BlockType.PICKUP, {"Chance": 50.5, "Uses": 5})
    )
    assert r_default.valid
    assert r_default.warnings == []

    for bad_chance in (-0.1, 100.1, True, False, "50", None):
        r = validate_schematic(_base_block_doc(BlockType.PICKUP, {"Chance": bad_chance}))
        assert not r.valid, f"Expected Chance={bad_chance!r} to fail"
        assert any("Chance" in e for e in r.errors)

    for bad_uses in (0, -2, True, False, 1.5, "1", None):
        r = validate_schematic(_base_block_doc(BlockType.PICKUP, {"Uses": bad_uses}))
        assert not r.valid, f"Expected Uses={bad_uses!r} to fail"
        assert any("Uses" in e for e in r.errors)

    for bad_locked in (1, 0, "true", None):
        r = validate_schematic(_base_block_doc(BlockType.PICKUP, {"Locked": bad_locked}))
        assert not r.valid, f"Expected Locked={bad_locked!r} to fail"
        assert any("Locked" in e for e in r.errors)
