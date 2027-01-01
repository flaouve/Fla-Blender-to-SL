"""Audit validator for Fla-SL-CustomObjects / FlaMapEditorReborn schematic JSON."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any

from fla_blender_to_sl.schema import (
    ALL_KEYCARD_PERMISSIONS,
    BlockType,
    DoorType,
    PrimitiveFlags,
    PrimitiveType,
)
from fla_blender_to_sl.transforms import MIN_SCALE

_LDR_HEX_RE = re.compile(r"^[0-9A-F]{8}$")
_HDR_COLON_RE = re.compile(r"^\d+(?:\.\d+)?:\d+(?:\.\d+)?:\d+(?:\.\d+)?:\d+(?:\.\d+)?$")
_VALID_BLOCK_TYPES = {int(bt) for bt in BlockType}
_VALID_DOOR_TYPES = {int(dt) for dt in DoorType}
_VALID_PRIMITIVE_TYPES = {int(pt) for pt in PrimitiveType}
_VALID_PRIMITIVE_FLAGS_MASK = int(PrimitiveFlags.COLLIDABLE | PrimitiveFlags.VISIBLE)
_VALID_AUDIO_EXTENSIONS = {".wav", ".ogg", ".mp3"}


def _is_strict_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_strict_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_door_properties(idx: int, name: str, props: Any, errors: list[str]) -> None:
    if not isinstance(props, dict):
        errors.append(f"Door Block[{idx}] ({name}) missing Properties object.")
        return

    door_type = props.get("DoorType")
    if not _is_strict_int(door_type) or door_type not in _VALID_DOOR_TYPES:
        errors.append(f"Door Block[{idx}] ({name}) has invalid DoorType: {door_type!r}.")

    for key in ("IsOpen", "IsLocked", "RequireAll"):
        if key in props and not isinstance(props[key], bool):
            errors.append(f"Door Block[{idx}] ({name}) {key} property must be a boolean, got {props[key]!r}.")

    if "RequiredPermissions" in props:
        perms = props["RequiredPermissions"]
        if not _is_strict_int(perms) or perms < 0 or perms > ALL_KEYCARD_PERMISSIONS:
            errors.append(f"Door Block[{idx}] ({name}) has invalid RequiredPermissions: {perms!r}.")


def _validate_speaker_properties(
    idx: int, name: str, props: Any, errors: list[str], warnings: list[str]
) -> None:
    if not isinstance(props, dict):
        errors.append(f"Speaker Block[{idx}] ({name}) missing Properties object.")
        return

    volume = props.get("Volume")
    if not _is_strict_number(volume) or not (float(volume) >= 0.0):
        errors.append(f"Speaker Block[{idx}] ({name}) Volume must be a non-negative number, got {volume!r}.")

    for key in ("Loop", "IsSpatial"):
        if not isinstance(props.get(key), bool):
            errors.append(f"Speaker Block[{idx}] ({name}) {key} property must be a boolean, got {props.get(key)!r}.")

    min_dist = props.get("MinDistance")
    min_dist_valid = _is_strict_number(min_dist) and float(min_dist) >= 0.0
    if not min_dist_valid:
        errors.append(
            f"Speaker Block[{idx}] ({name}) MinDistance must be a non-negative number, got {min_dist!r}."
        )

    max_dist = props.get("MaxDistance")
    if not _is_strict_number(max_dist):
        errors.append(f"Speaker Block[{idx}] ({name}) MaxDistance must be a number, got {max_dist!r}.")
    elif _is_strict_number(min_dist) and not (float(max_dist) >= float(min_dist)):
        errors.append(
            f"Speaker Block[{idx}] ({name}) MaxDistance ({max_dist}) must be >= MinDistance ({min_dist})."
        )
    elif not _is_strict_number(min_dist) and not (float(max_dist) >= 0.0):
        errors.append(f"Speaker Block[{idx}] ({name}) MaxDistance must be non-negative, got {max_dist!r}.")

    if "AudioFile" in props:
        audio_file = props["AudioFile"]
        if not isinstance(audio_file, str) or not audio_file.strip():
            errors.append(f"Speaker Block[{idx}] ({name}) AudioFile must be a non-empty string.")
        elif any(bad in audio_file for bad in ("/", "\\", ":", "..")):
            errors.append(
                f"Speaker Block[{idx}] ({name}) AudioFile {audio_file!r} must be a bare filename "
                "without '/', '\\', ':', or '..'."
            )
        else:
            ext = os.path.splitext(audio_file.strip())[1].lower()
            if ext not in _VALID_AUDIO_EXTENSIONS:
                warnings.append(
                    f"Speaker Block[{idx}] ({name}) AudioFile {audio_file!r} has unsupported extension {ext!r}; "
                    "expected .wav, .ogg, or .mp3."
                )


def _validate_waypoint_properties(idx: int, name: str, props: Any, errors: list[str]) -> None:
    if not isinstance(props, dict):
        return
    if "Priority" in props:
        priority = props["Priority"]
        if not _is_strict_int(priority) or priority < 0 or priority > 255:
            errors.append(
                f"Waypoint Block[{idx}] ({name}) Priority must be an integer in 0..255, got {priority!r}."
            )


def _validate_teleport_properties(idx: int, name: str, props: Any, errors: list[str]) -> None:
    if not isinstance(props, dict):
        return
    if "Cooldown" in props:
        cooldown = props["Cooldown"]
        if not _is_strict_number(cooldown) or not (float(cooldown) >= 0.0):
            errors.append(
                f"Teleport Block[{idx}] ({name}) Cooldown must be a non-negative number, got {cooldown!r}."
            )
    if "Targets" in props:
        targets = props["Targets"]
        if not isinstance(targets, list) or any(not isinstance(t, str) or not t.strip() for t in targets):
            errors.append(f"Teleport Block[{idx}] ({name}) Targets must be a list of non-empty strings.")
    if "Id" in props:
        tid = props["Id"]
        if not isinstance(tid, str) or not tid.strip():
            errors.append(f"Teleport Block[{idx}] ({name}) Id must be a non-empty string.")


def _validate_pickup_properties(
    idx: int, name: str, props: Any, errors: list[str], warnings: list[str]
) -> None:
    if not isinstance(props, dict):
        return
    if "Chance" in props:
        chance = props["Chance"]
        if not _is_strict_number(chance) or not (0.0 <= float(chance) <= 100.0):
            errors.append(f"Pickup Block[{idx}] ({name}) Chance must be a number in 0..100, got {chance!r}.")
    if "Uses" in props:
        uses = props["Uses"]
        if not _is_strict_int(uses) or (uses != -1 and uses < 1):
            errors.append(f"Pickup Block[{idx}] ({name}) Uses must be -1 or >= 1, got {uses!r}.")
    if "Locked" in props:
        locked = props["Locked"]
        if not isinstance(locked, bool):
            errors.append(f"Pickup Block[{idx}] ({name}) Locked property must be a boolean, got {locked!r}.")
        elif locked is False:
            warnings.append(
                f"Pickup Block[{idx}] ({name}) sets Locked=false, but upstream FlaMapEditorReborn / "
                'Fla-SL-CustomObjects checks ContainsKey("Locked") and treats "Locked": false as locked; '
                "omit the Locked key instead."
            )


@dataclass
class ValidationReport:
    """Validation audit result for a schematic dictionary."""

    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    block_count: int = 0
    primitive_count: int = 0


def validate_schematic(data: dict[str, Any], max_primitives: int = 2000) -> ValidationReport:
    """Validate schematic JSON structure, IDs, scale floors, colors, and primitive budget."""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        return ValidationReport(valid=False, errors=["Root schematic payload must be a JSON object."])

    root_id = data.get("RootObjectId")
    if not isinstance(root_id, int) or isinstance(root_id, bool):
        errors.append("Missing or non-integer RootObjectId.")
    elif root_id != 1000:
        warnings.append(f"RootObjectId is {root_id}; expected 1000.")

    blocks = data.get("Blocks")
    if not isinstance(blocks, list):
        errors.append("Missing or non-list Blocks field.")
        return ValidationReport(valid=False, errors=errors, warnings=warnings)

    seen_ids: set[int] = set()
    primitive_count = 0

    for idx, block in enumerate(blocks):
        if not isinstance(block, dict):
            errors.append(f"Block[{idx}] is not an object.")
            continue

        obj_id = block.get("ObjectId")
        if not isinstance(obj_id, int) or isinstance(obj_id, bool):
            errors.append(f"Block[{idx}] has missing or non-integer ObjectId.")
        else:
            if obj_id == root_id:
                errors.append(f"Block[{idx}] ObjectId {obj_id} collides with RootObjectId.")
            if obj_id in seen_ids:
                errors.append(f"Duplicate ObjectId {obj_id} at Block[{idx}].")
            seen_ids.add(obj_id)

        block_type = block.get("BlockType")
        if not _is_strict_int(block_type) or block_type not in _VALID_BLOCK_TYPES:
            errors.append(f"Block[{idx}] ({block.get('Name', '?')}) has unsupported BlockType {block_type}.")
        elif block_type == int(BlockType.PRIMITIVE):
            primitive_count += 1

        scale = block.get("Scale")
        if not isinstance(scale, dict):
            errors.append(f"Block[{idx}] ({block.get('Name', '?')}) missing Scale object.")
        else:
            for axis in ("x", "y", "z"):
                val = scale.get(axis)
                if not isinstance(val, (int, float)) or isinstance(val, bool):
                    errors.append(f"Block[{idx}] Scale.{axis} is missing or non-numeric.")
                elif float(val) < MIN_SCALE:
                    errors.append(
                        f"Block[{idx}] ({block.get('Name', '?')}) Scale.{axis}={val} is below floor {MIN_SCALE}."
                    )
            if _is_strict_int(block_type) and block_type == int(BlockType.EMPTY):
                if any(abs(float(scale.get(a, 0.0)) - 1.0) > 1e-4 for a in ("x", "y", "z")):
                    errors.append(
                        f"Empty Block[{idx}] ({block.get('Name', '?')}) must have Scale (1, 1, 1), got {scale}."
                    )

        props = block.get("Properties")
        if isinstance(props, dict) and "Static" in props and not isinstance(props["Static"], bool):
            errors.append(
                f"Block[{idx}] ({block.get('Name', '?')}) Static property must be a boolean, got {props['Static']!r}."
            )
        if isinstance(props, dict) and "Color" in props:
            color = props["Color"]
            if not isinstance(color, str) or not (_LDR_HEX_RE.match(color) or _HDR_COLON_RE.match(color)):
                errors.append(
                    f"Block[{idx}] ({block.get('Name', '?')}) has invalid Color syntax: {color!r}."
                )
        if _is_strict_int(block_type) and block_type == int(BlockType.PRIMITIVE):
            if not isinstance(props, dict):
                errors.append(f"Primitive Block[{idx}] ({block.get('Name', '?')}) missing Properties object.")
            else:
                if "Color" not in props:
                    errors.append(f"Primitive Block[{idx}] ({block.get('Name', '?')}) missing required Color property.")
                prim_type = props.get("PrimitiveType")
                if not _is_strict_int(prim_type) or prim_type not in _VALID_PRIMITIVE_TYPES:
                    errors.append(
                        f"Primitive Block[{idx}] ({block.get('Name', '?')}) has invalid PrimitiveType: {prim_type!r}."
                    )
                if "PrimitiveFlags" in props:
                    flags = props["PrimitiveFlags"]
                    if not _is_strict_int(flags) or flags < 0 or (flags & ~_VALID_PRIMITIVE_FLAGS_MASK) != 0:
                        errors.append(
                            f"Primitive Block[{idx}] ({block.get('Name', '?')}) has invalid PrimitiveFlags: {flags!r}."
                        )
                if "Animated" in props and not isinstance(props["Animated"], bool):
                    errors.append(
                        f"Primitive Block[{idx}] ({block.get('Name', '?')}) Animated property must be a boolean, got {props['Animated']!r}."
                    )
        if _is_strict_int(block_type) and block_type == int(BlockType.LIGHT):
            required_light_keys = ("LightType", "Color", "Intensity", "Range", "Shape", "SpotAngle", "InnerSpotAngle", "ShadowStrength", "ShadowType")
            missing = [k for k in required_light_keys if not isinstance(props, dict) or k not in props]
            if missing:
                errors.append(
                    f"Light Block[{idx}] ({block.get('Name', '?')}) missing required Properties: {', '.join(missing)}."
                )
        if _is_strict_int(block_type) and block_type == int(BlockType.TEXT):
            if not isinstance(props, dict):
                errors.append(f"Text Block[{idx}] ({block.get('Name', '?')}) missing Properties object.")
            else:
                if not isinstance(props.get("Text"), str):
                    errors.append(f"Text Block[{idx}] ({block.get('Name', '?')}) missing or non-string Text property.")
                display_size = props.get("DisplaySize")
                if not isinstance(display_size, dict):
                    errors.append(f"Text Block[{idx}] ({block.get('Name', '?')}) missing DisplaySize object.")
                else:
                    if "z" in display_size:
                        errors.append(f"Text Block[{idx}] ({block.get('Name', '?')}) DisplaySize must not include 'z'.")
                    for axis in ("x", "y"):
                        if not _is_strict_number(display_size.get(axis)):
                            errors.append(
                                f"Text Block[{idx}] ({block.get('Name', '?')}) DisplaySize.{axis} is missing or non-numeric."
                            )
        if _is_strict_int(block_type):
            block_name = block.get("Name", "?")
            if block_type == int(BlockType.DOOR):
                _validate_door_properties(idx, block_name, props, errors)
            elif block_type == int(BlockType.SPEAKER):
                _validate_speaker_properties(idx, block_name, props, errors, warnings)
            elif block_type == int(BlockType.WAYPOINT):
                _validate_waypoint_properties(idx, block_name, props, errors)
            elif block_type == int(BlockType.TELEPORT):
                _validate_teleport_properties(idx, block_name, props, errors)
            elif block_type == int(BlockType.PICKUP):
                _validate_pickup_properties(idx, block_name, props, errors, warnings)

    valid_parents = seen_ids | ({root_id} if isinstance(root_id, int) and not isinstance(root_id, bool) else set())
    for idx, block in enumerate(blocks):
        if not isinstance(block, dict):
            continue
        parent_id = block.get("ParentId")
        obj_id = block.get("ObjectId")
        if not isinstance(parent_id, int) or isinstance(parent_id, bool):
            errors.append(f"Block[{idx}] has missing or non-integer ParentId.")
        elif parent_id not in valid_parents:
            errors.append(
                f"Block[{idx}] ({block.get('Name', '?')}) ParentId {parent_id} does not reference RootObjectId or any block."
            )
        elif parent_id == obj_id:
            errors.append(f"Block[{idx}] ({block.get('Name', '?')}) cannot parent itself (ObjectId {obj_id}).")

    if primitive_count > max_primitives:
        errors.append(
            f"Primitive count {primitive_count} exceeds max_primitives budget ({max_primitives})."
        )

    return ValidationReport(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        block_count=len(blocks),
        primitive_count=primitive_count,
    )
