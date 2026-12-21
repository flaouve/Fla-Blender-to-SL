"""Audit validator for Fla-SL-CustomObjects / FlaProjectMER schematic JSON."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from fla_blender_to_sl.schema import BlockType, PrimitiveFlags, PrimitiveType
from fla_blender_to_sl.transforms import MIN_SCALE

_LDR_HEX_RE = re.compile(r"^[0-9A-F]{8}$")
_HDR_COLON_RE = re.compile(r"^\d+(?:\.\d+)?:\d+(?:\.\d+)?:\d+(?:\.\d+)?:\d+(?:\.\d+)?$")
_VALID_BLOCK_TYPES = {int(bt) for bt in BlockType}
_VALID_PRIMITIVE_TYPES = {int(pt) for pt in PrimitiveType}
_VALID_PRIMITIVE_FLAGS_MASK = int(PrimitiveFlags.COLLIDABLE | PrimitiveFlags.VISIBLE)


def _is_strict_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_strict_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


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
