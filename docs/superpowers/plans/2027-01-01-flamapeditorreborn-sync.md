# FlaMapEditorReborn & Fla-SL-CustomObjects Sync Plan

**Goal:** Update `Fla-Blender-to-SL` from `FlaProjectMER` targeting to `FlaMapEditorReborn` (`669cf23`, v0.2.0 / upstream MER `2026.12.29.1`) and `Fla-SL-CustomObjects` (`92c4378`, upstream SL-CustomObjects `2026.12.28.3`) using strict TDD and clean modular commits.

**Upstream References:**
- `FlaMapEditorReborn` (`669cf23`, 2026-12-30): `BlockType.cs`, `SchematicBlockData.cs`, `SpeakerObject.cs`, `docs/schematics-and-api.md`
- `Fla-SL-CustomObjects` (`92c4378`, 2026-12-30): `BlockType.cs`, `DoorType.cs`, `KeycardPermissions.cs`, `DoorComponent.cs`, `SpeakerComponent.cs`, `PrimitiveComponent.cs`, `LightComponent.cs`

## Global Constraints
- Follow strict TDD: write failing test(s) first, verify failure, implement minimal code, verify full suite passes.
- Preserve backwards compatibility for all existing exported JSON fields (`make_primitive_block` omits `Animated` when `False`).
- Strict type checks in `validator.py`: use `_is_strict_int` and `_is_strict_number` (booleans are never ints/numbers).
- Keep diff clean, concise, and focused. Do not introduce speculative features outside the upstream schema changes.
- Reference `FlaMapEditorReborn` (not `FlaProjectMER`) across metadata, docs, and AI instructions.
- Mask/reject invalid `KeycardPermissions` outside `0..0x7FF` (catching Unity Inspector `-1` "Everything").

---

### Task 1: Schema sync (`BlockType` 0–12, `DoorType`, `KeycardPermissions`, `Door`/`Speaker` builders, optional `Animated` primitive flag)
**Files:**
- Modify: `src/fla_blender_to_sl/schema.py`
- Modify: `tests/test_schema.py`

**Requirements:**
1. Expand `BlockType` IntEnum to all 13 upstream values:
   - `EMPTY = 0`, `PRIMITIVE = 1`, `LIGHT = 2`, `PICKUP = 3`, `WORKSTATION = 4`, `SCHEMATIC = 5`, `TELEPORT = 6`, `LOCKER = 7`, `TEXT = 8`, `INTERACTABLE = 9`, `WAYPOINT = 10`, `DOOR = 11`, `SPEAKER = 12`.
2. Add `DoorType` IntEnum (`0..17`):
   - `LCZ = 0`, `HCZ = 1`, `EZ = 2`, `BULKDOOR = 3`, `GATE = 4`, `LCZ_KEYCARD = 5`, `EZ_KEYCARD = 6`, `GATE_KEYCARD = 7`, `CHECKPOINT = 8`, `CHECKPOINT_GATE = 9`, `PRISON = 10`, `SZ_EXTERIOR = 11`, `SZ_EXTERIOR_DOUBLE = 12`, `SZ_INTERIOR = 13`, `GARAGE_YELLOW = 14`, `GARAGE_WHITE = 15`, `GARAGE_WHITE_TALL = 16`, `SCP914 = 17`.
3. Add `KeycardPermissions` IntFlag (`0..0x7FF`):
   - `NONE = 0`, `CHECKPOINTS = 1`, `EXIT_GATES = 2`, `INTERCOM = 4`, `ALPHA_WARHEAD = 8`, `CONTAINMENT_LEVEL_ONE = 16`, `CONTAINMENT_LEVEL_TWO = 32`, `CONTAINMENT_LEVEL_THREE = 64`, `ARMORY_LEVEL_ONE = 128`, `ARMORY_LEVEL_TWO = 256`, `ARMORY_LEVEL_THREE = 512`, `SCP_OVERRIDE = 1024`.
   - Export `ALL_KEYCARD_PERMISSIONS = 0x7FF`.
4. Add `animated: bool = False` keyword parameter to `make_primitive_block`. Only include `"Animated": True` in `properties` when `animated` is truthy.
5. Add `make_door_block(*, name, object_id, parent_id, position=Vec3(), rotation=Vec3(), scale=Vec3(1,1,1), door_type=DoorType.LCZ, is_open=False, is_locked=False, required_permissions=KeycardPermissions.NONE, require_all=True, static=False)`. Mask `required_permissions` with `ALL_KEYCARD_PERMISSIONS` (`int(required_permissions) & ALL_KEYCARD_PERMISSIONS`).
6. Add `make_speaker_block(*, name, object_id, parent_id, position=Vec3(), rotation=Vec3(), scale=Vec3(1,1,1), volume=1.0, loop=True, is_spatial=True, min_distance=1.0, max_distance=15.0, audio_file=None, static=False)`. Only include `"AudioFile"` when `audio_file` is a non-empty string.
7. Update module/class docstrings from `FlaProjectMER` to `FlaMapEditorReborn`.
8. Write unit tests covering all new enums, builders, `KeycardPermissions` masking (including `-1`), `Speaker` optional `AudioFile`, and `Primitive` optional `Animated`.

---

### Task 2: Validator sync for `Door`, `Speaker`, `Waypoint`, `Teleport`, `Pickup`, and `Primitive.Animated`
**Files:**
- Modify: `src/fla_blender_to_sl/validator.py`
- Modify: `tests/test_exporter_validator.py`

**Requirements:**
1. Update docstrings from `FlaProjectMER` to `FlaMapEditorReborn`.
2. In `BlockType.PRIMITIVE`: if `"Animated"` is present, require `isinstance(val, bool)`.
3. In `BlockType.DOOR`:
   - Require `Properties` dict.
   - Require strict int `DoorType` in `0..17`.
   - Optional `IsOpen`, `IsLocked`, `RequireAll` must be `bool`.
   - Optional `RequiredPermissions` must be strict int in `0..ALL_KEYCARD_PERMISSIONS` (reject negative values like `-1` and undefined bits).
4. In `BlockType.SPEAKER`:
   - Require `Properties` dict.
   - Require `Volume` (strict number, `>= 0`), `Loop` (`bool`), `IsSpatial` (`bool`), `MinDistance` (strict number, `>= 0`), `MaxDistance` (strict number, `>= MinDistance`).
   - Optional `AudioFile`: if present, must be a non-empty `str`; add a warning if extension (lowercase) is not in `{".wav", ".ogg", ".mp3"}`.
5. In `BlockType.WAYPOINT`:
   - Optional `Priority`: must be strict int in `0..255`.
6. In `BlockType.TELEPORT`:
   - Optional `Cooldown`: strict number `>= 0`.
   - Optional `Targets`: list of non-empty strings.
   - Optional `Id`: non-empty string.
7. In `BlockType.PICKUP`:
   - Optional `Chance`: strict number in `0..100`.
   - Optional `Uses`: strict int, either `-1` (infinite) or `>= 1`.
   - Optional `Locked`: `bool`.
8. Write unit tests verifying valid and invalid payloads for every new validation rule.

---

### Task 3: Rebrand `FlaProjectMER` → `FlaMapEditorReborn`, update AI instructions, docs, addon metadata, and bump version to `0.4.0`
**Files:**
- Modify: `src/fla_blender_to_sl/handoff_instructions.py`
- Modify: `pyproject.toml`
- Modify: `README.md`
- Modify: `blender_addon/fla_blender_to_sl_addon/blender_manifest.toml`
- Modify: `blender_addon/fla_blender_to_sl_addon/__init__.py`
- Modify: `blender_addon/fla_blender_to_sl_addon/operators.py`
- Modify: `tests/test_schema.py` (or `tests/test_merger_cli.py` for instructions test)

**Requirements:**
1. Update `build_ai_instructions_md`:
   - Reference `Fla-SL-CustomObjects` / `FlaMapEditorReborn`.
   - Document all `BlockType` values (`0`–`12`), specifically including `Door = 11`, `Speaker = 12`, `Waypoint = 10`, `Interactable = 9`, `Locker = 7`, `Teleport = 6`, `Pickup = 3`, `Workstation = 4`.
   - Mention `Door` (`RequiredPermissions` masked to `0x7FF`, never `-1`), `Speaker` (`.wav`/`.ogg`/`.mp3` placed next to `.json`), and optional `Animated: true` on `Primitive`.
2. Replace `FlaProjectMER` with `FlaMapEditorReborn` in `pyproject.toml`, `README.md`, `blender_manifest.toml`, `blender_addon/fla_blender_to_sl_addon/__init__.py`, and `operators.py` (`bl_label = "Export to FlaMapEditorReborn (.json)"`).
3. Bump version from `0.3.0` to `0.4.0` in `pyproject.toml`, `blender_manifest.toml`, and `blender_addon/fla_blender_to_sl_addon/__init__.py` (`(0, 4, 0)`).
4. Add/update tests verifying `AI_INSTRUCTIONS.md` references `FlaMapEditorReborn`, `Door`, `Speaker`, and that no stale `FlaProjectMER` references remain.
