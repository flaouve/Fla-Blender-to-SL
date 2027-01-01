"""Exact Fla-SL-CustomObjects / FlaMapEditorReborn JSON schema types and builders."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import IntEnum, IntFlag
from typing import Any


def _clean_float(value: float, ndigits: int = 5) -> float:
    """Round float to ndigits and normalize -0.0 to 0.0."""
    rounded = round(float(value), ndigits)
    return 0.0 if rounded == 0.0 else rounded


class BlockType(IntEnum):
    """Supported Fla-SL-CustomObjects BlockType values (BlockType.cs)."""

    EMPTY = 0
    PRIMITIVE = 1
    LIGHT = 2
    PICKUP = 3
    WORKSTATION = 4
    SCHEMATIC = 5
    TELEPORT = 6
    LOCKER = 7
    TEXT = 8
    INTERACTABLE = 9
    WAYPOINT = 10
    DOOR = 11
    SPEAKER = 12


class DoorType(IntEnum):
    """Fla-SL-CustomObjects DoorType enum values (DoorType.cs)."""

    LCZ = 0
    HCZ = 1
    EZ = 2
    BULKDOOR = 3
    GATE = 4
    LCZ_KEYCARD = 5
    EZ_KEYCARD = 6
    GATE_KEYCARD = 7
    CHECKPOINT = 8
    CHECKPOINT_GATE = 9
    PRISON = 10
    SZ_EXTERIOR = 11
    SZ_EXTERIOR_DOUBLE = 12
    SZ_INTERIOR = 13
    GARAGE_YELLOW = 14
    GARAGE_WHITE = 15
    GARAGE_WHITE_TALL = 16
    SCP914 = 17


class KeycardPermissions(IntFlag):
    """Fla-SL-CustomObjects KeycardPermissions bitmask (KeycardPermissions.cs)."""

    NONE = 0
    CHECKPOINTS = 1
    EXIT_GATES = 2
    INTERCOM = 4
    ALPHA_WARHEAD = 8
    CONTAINMENT_LEVEL_ONE = 16
    CONTAINMENT_LEVEL_TWO = 32
    CONTAINMENT_LEVEL_THREE = 64
    ARMORY_LEVEL_ONE = 128
    ARMORY_LEVEL_TWO = 256
    ARMORY_LEVEL_THREE = 512
    SCP_OVERRIDE = 1024


ALL_KEYCARD_PERMISSIONS = 0x7FF


class PrimitiveType(IntEnum):
    """Fla-SL-CustomObjects / MapEditorReborn 15.0 PrimitiveToyType enum values."""

    SPHERE = 0
    CAPSULE = 1
    CYLINDER = 2
    CUBE = 3
    PLANE = 4
    QUAD = 5
    CONE = 6
    TRIANGLE = 7
    TRIANGLE_SOLID = 8
    TRIANGLE90 = 9
    TRIANGLE90_SOLID = 10


class PrimitiveFlags(IntFlag):
    """Fla-SL-CustomObjects PrimitiveFlags bitmask (PrimitiveFlags.cs)."""

    NONE = 0
    COLLIDABLE = 1
    VISIBLE = 2


class LightType(IntEnum):
    """Unity LightType values supported by SCP:SL."""

    SPOT = 0
    POINT = 2


class ShadowType(IntEnum):
    """Unity LightShadows values supported by SCP:SL."""

    NONE = 0
    HARD = 1
    SOFT = 2


@dataclass(frozen=True)
class Vec3:
    """3D vector serialized with lowercase x/y/z keys."""

    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def to_dict(self) -> dict[str, float]:
        return {
            "x": _clean_float(self.x),
            "y": _clean_float(self.y),
            "z": _clean_float(self.z),
        }


@dataclass(frozen=True)
class Vec2:
    """2D vector serialized with lowercase x/y keys (no z key, SerializableVector.cs:13)."""

    x: float = 0.0
    y: float = 0.0

    def to_dict(self) -> dict[str, float]:
        return {
            "x": _clean_float(self.x),
            "y": _clean_float(self.y),
        }


@dataclass
class SchematicBlockData:
    """Single block entry in a Fla-SL-CustomObjects schematic."""

    name: str
    object_id: int
    parent_id: int
    position: Vec3 = field(default_factory=Vec3)
    rotation: Vec3 = field(default_factory=Vec3)
    scale: Vec3 = field(default_factory=lambda: Vec3(1.0, 1.0, 1.0))
    block_type: BlockType = BlockType.EMPTY
    properties: dict[str, Any] | None = None
    animator_name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "Name": self.name,
            "ObjectId": int(self.object_id),
            "ParentId": int(self.parent_id),
            "Position": self.position.to_dict(),
            "Rotation": self.rotation.to_dict(),
            "Scale": self.scale.to_dict(),
            "BlockType": int(self.block_type),
        }
        if self.animator_name is not None:
            data["AnimatorName"] = self.animator_name
        if self.properties is not None:
            data["Properties"] = self.properties
        return data


@dataclass
class SchematicObjectDataList:
    """Root container for a Fla-SL-CustomObjects / FlaMapEditorReborn schematic JSON."""

    root_object_id: int = 1000
    blocks: list[SchematicBlockData] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "RootObjectId": int(self.root_object_id),
            "Blocks": [block.to_dict() for block in self.blocks],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)


def make_empty_block(
    *,
    name: str,
    object_id: int,
    parent_id: int,
    position: Vec3 = Vec3(0.0, 0.0, 0.0),
    rotation: Vec3 = Vec3(0.0, 0.0, 0.0),
    scale: Vec3 = Vec3(1.0, 1.0, 1.0),
    static: bool = False,
) -> SchematicBlockData:
    """Create an Empty grouping/placeholder block (BlockType.EMPTY)."""
    return SchematicBlockData(
        name=name,
        object_id=object_id,
        parent_id=parent_id,
        position=position,
        rotation=rotation,
        scale=scale,
        block_type=BlockType.EMPTY,
        properties={"Static": bool(static)},
    )


def make_primitive_block(
    *,
    name: str,
    object_id: int,
    parent_id: int,
    position: Vec3,
    rotation: Vec3,
    scale: Vec3,
    primitive_type: PrimitiveType,
    color: str = "FFFFFFFF",
    flags: PrimitiveFlags = PrimitiveFlags.COLLIDABLE | PrimitiveFlags.VISIBLE,
    static: bool = False,
    animated: bool = False,
) -> SchematicBlockData:
    """Create a Primitive block (BlockType.PRIMITIVE)."""
    props: dict[str, Any] = {
        "PrimitiveType": int(primitive_type),
        "Color": color,
        "PrimitiveFlags": int(flags),
        "Static": bool(static),
    }
    if animated:
        props["Animated"] = True
    return SchematicBlockData(
        name=name,
        object_id=object_id,
        parent_id=parent_id,
        position=position,
        rotation=rotation,
        scale=scale,
        block_type=BlockType.PRIMITIVE,
        properties=props,
    )


def make_light_block(
    *,
    name: str,
    object_id: int,
    parent_id: int,
    position: Vec3,
    rotation: Vec3,
    light_type: LightType = LightType.POINT,
    color: str = "FFFFFFFF",
    unity_intensity: float = 1.0,
    unity_range: float = 10.0,
    shadow_type: ShadowType = ShadowType.NONE,
    shape: int = 0,
    spot_angle: float | None = None,
    inner_spot_angle: float | None = None,
    shadow_strength: float = 1.0,
    static: bool = False,
) -> SchematicBlockData:
    """Create a Light block (BlockType.LIGHT), scaling intensity and range by 100.0."""
    resolved_spot = float(spot_angle) if spot_angle is not None else 30.0
    resolved_inner = (
        float(inner_spot_angle)
        if inner_spot_angle is not None
        else min(resolved_spot, 21.8 if spot_angle is None else resolved_spot * 0.72)
    )
    props: dict[str, Any] = {
        "LightType": int(light_type),
        "Color": color,
        "Intensity": _clean_float(unity_intensity * 100.0),
        "Range": _clean_float(unity_range * 100.0),
        "Shape": int(shape),
        "SpotAngle": _clean_float(resolved_spot),
        "InnerSpotAngle": _clean_float(resolved_inner),
        "ShadowStrength": _clean_float(shadow_strength),
        "ShadowType": int(shadow_type),
        "Static": bool(static),
    }

    return SchematicBlockData(
        name=name,
        object_id=object_id,
        parent_id=parent_id,
        position=position,
        rotation=rotation,
        scale=Vec3(1.0, 1.0, 1.0),
        block_type=BlockType.LIGHT,
        properties=props,
    )


def make_text_block(
    *,
    name: str,
    object_id: int,
    parent_id: int,
    position: Vec3,
    rotation: Vec3,
    scale: Vec3,
    text: str,
    color: str = "FFFFFFFF",
    font_size: float = 14.0,
    align: str = "center",
    display_size: Vec2 | None = None,
    static: bool = False,
) -> SchematicBlockData:
    """Create a TextMeshPro Text block (BlockType.TEXT)."""
    clean_color = color.lstrip("#")
    formatted_text = (
        f"<align={align}><color=#{clean_color}>"
        f"<size={_clean_float(font_size)}>{text}</size></color></align>"
    )
    resolved_display_size = display_size if display_size is not None else Vec2(20.0, 5.0)
    return SchematicBlockData(
        name=name,
        object_id=object_id,
        parent_id=parent_id,
        position=position,
        rotation=rotation,
        scale=scale,
        block_type=BlockType.TEXT,
        properties={
            "Text": formatted_text,
            "DisplaySize": resolved_display_size.to_dict(),
            "Static": bool(static),
        },
    )


def make_door_block(
    *,
    name: str,
    object_id: int,
    parent_id: int,
    position: Vec3 = Vec3(0.0, 0.0, 0.0),
    rotation: Vec3 = Vec3(0.0, 0.0, 0.0),
    scale: Vec3 = Vec3(1.0, 1.0, 1.0),
    door_type: DoorType = DoorType.LCZ,
    is_open: bool = False,
    is_locked: bool = False,
    required_permissions: KeycardPermissions | int = KeycardPermissions.NONE,
    require_all: bool = True,
    static: bool = False,
) -> SchematicBlockData:
    """Create a Door block (BlockType.DOOR)."""
    masked_permissions = int(required_permissions) & ALL_KEYCARD_PERMISSIONS
    return SchematicBlockData(
        name=name,
        object_id=object_id,
        parent_id=parent_id,
        position=position,
        rotation=rotation,
        scale=scale,
        block_type=BlockType.DOOR,
        properties={
            "DoorType": int(door_type),
            "IsOpen": bool(is_open),
            "IsLocked": bool(is_locked),
            "RequiredPermissions": masked_permissions,
            "RequireAll": bool(require_all),
            "Static": bool(static),
        },
    )


def make_speaker_block(
    *,
    name: str,
    object_id: int,
    parent_id: int,
    position: Vec3 = Vec3(0.0, 0.0, 0.0),
    rotation: Vec3 = Vec3(0.0, 0.0, 0.0),
    scale: Vec3 = Vec3(1.0, 1.0, 1.0),
    volume: float = 1.0,
    loop: bool = True,
    is_spatial: bool = True,
    min_distance: float = 1.0,
    max_distance: float = 15.0,
    audio_file: str | None = None,
    static: bool = False,
) -> SchematicBlockData:
    """Create a Speaker block (BlockType.SPEAKER)."""
    props: dict[str, Any] = {
        "Volume": _clean_float(volume),
        "Loop": bool(loop),
        "IsSpatial": bool(is_spatial),
        "MinDistance": _clean_float(min_distance),
        "MaxDistance": _clean_float(max_distance),
        "Static": bool(static),
    }
    if isinstance(audio_file, str) and audio_file.strip():
        props["AudioFile"] = audio_file
    return SchematicBlockData(
        name=name,
        object_id=object_id,
        parent_id=parent_id,
        position=position,
        rotation=rotation,
        scale=scale,
        block_type=BlockType.SPEAKER,
        properties=props,
    )
