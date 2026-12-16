"""Persistent JSON library store for presets, guitar/output profiles, User IRs, undo/redo, and A/B slots."""

from __future__ import annotations

import copy
import json
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .mo_codec import decode_mo, default_preset_dict
from .models import (
    AppSettings,
    GuitarProfile,
    OutputProfile,
    PresetData,
    PresetRecord,
    UserAmpSlot,
    UserIRSlot,
)
from .usb_protocol import is_empty_hw_slot_name

LIVE_MIRROR_ID = "hw-live-mirror"
AUTO_HW_DESC_PREFIX = "Auto-read from Mooer GE200 USB HID"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _default_guitar_profiles() -> list[GuitarProfile]:
    return [
        GuitarProfile(
            id="gtr-humbucker",
            name="Humbucker Guitar (E Standard)",
            pickups="Dual Passive Humbuckers (Bridge/Neck)",
            tuning="E Standard",
            scale_notes="Warm, higher output; tighten bass slightly for high-gain amps.",
        ),
        GuitarProfile(
            id="gtr-single-coil",
            name="Strat / Single-Coil (E Standard)",
            pickups="3x Single Coils (SSS)",
            tuning="E Standard",
            scale_notes="Brighter attack, lower output; add a touch more amp gain/mids and watch 4kHz harshness.",
        ),
        GuitarProfile(
            id="gtr-drop-d",
            name="Metal / Drop-D Humbucker",
            pickups="High-Output Humbuckers",
            tuning="Drop D",
            scale_notes="Use TS808 boost (Drive 0-15, Level 80+) and NS Gate for tight palm mutes.",
        ),
    ]


def _default_output_profiles() -> list[OutputProfile]:
    return [
        OutputProfile(
            id="out-headphones",
            name="Studio Headphones (CAB ON)",
            mode="headphones",
            cab_sim_enabled=True,
            notes="CAB/IR enabled. Add subtle Room/Plate reverb (15-25%) to prevent dry direct fatigue.",
        ),
        OutputProfile(
            id="out-monitors",
            name="Studio Monitors / FRFR (CAB ON)",
            mode="monitors",
            cab_sim_enabled=True,
            notes="CAB/IR enabled. Balanced flat response.",
        ),
        OutputProfile(
            id="out-amp-fx",
            name="Guitar Amp FX Return (CAB OFF)",
            mode="amp_fx_return",
            cab_sim_enabled=False,
            notes="Real guitar cabinet handles speaker voicing — keep GE200 CAB block DISABLED.",
        ),
    ]


def _default_user_irs() -> list[UserIRSlot]:
    return [UserIRSlot(slot=i) for i in range(1, 11)]


def _default_user_amps() -> list[UserAmpSlot]:
    return [UserAmpSlot(slot=i) for i in range(1, 11)]


class LibraryStore:
    """Thread-safe local JSON store with Undo/Redo stacks and A/B snapshot support."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir
        self.data_dir = root_dir / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "library.json"
        self._lock = threading.RLock()

        self.presets: dict[str, PresetRecord] = {}
        self.guitar_profiles: dict[str, GuitarProfile] = {}
        self.output_profiles: dict[str, OutputProfile] = {}
        self.user_irs: dict[int, UserIRSlot] = {}
        self.user_amps: dict[int, UserAmpSlot] = {}
        self.settings: AppSettings = AppSettings(export_dir=str(root_dir / "exports"))

        # In-memory undo/redo stacks and A/B snapshots per preset_id
        self._undo: dict[str, list[dict[str, Any]]] = {}
        self._redo: dict[str, list[dict[str, Any]]] = {}
        self._ab_slots: dict[str, dict[str, dict[str, Any]]] = {}

        self._load_or_init()

    def _load_or_init(self) -> None:
        with self._lock:
            if self.db_path.exists():
                self._load_from_disk()
            else:
                for g in _default_guitar_profiles():
                    self.guitar_profiles[g.id] = g
                for o in _default_output_profiles():
                    self.output_profiles[o.id] = o
                for ir in _default_user_irs():
                    self.user_irs[ir.slot] = ir
                for amp in _default_user_amps():
                    self.user_amps[amp.slot] = amp

                # Auto-import any .mo samples in workspace/samples on first launch
                samples_dir = self.root_dir / "samples"
                if samples_dir.exists():
                    for mo_file in sorted(samples_dir.glob("*.mo")):
                        try:
                            self.import_mo_file(mo_file, tags=["imported", "ge200-sample"])
                        except Exception:
                            pass

                if not self.presets:
                    self.create_preset(
                        name="CLEAN STUDIO",
                        slot=151,
                        tags=["clean", "starter"],
                        ai_notes="Default clean studio preset based on '65 Deluxe Reverb.",
                    )
                else:
                    first_id = next(iter(self.presets.keys()))
                    self.settings.active_preset_id = first_id

                self._save_to_disk()

    def _load_from_disk(self) -> None:
        raw = json.loads(self.db_path.read_text(encoding="utf-8"))
        self.presets = {
            item["id"]: PresetRecord.model_validate(item)
            for item in raw.get("presets", [])
        }
        self.guitar_profiles = {
            item["id"]: GuitarProfile.model_validate(item)
            for item in raw.get("guitar_profiles", [])
        }
        self.output_profiles = {
            item["id"]: OutputProfile.model_validate(item)
            for item in raw.get("output_profiles", [])
        }
        self.user_irs = {
            item["slot"]: UserIRSlot.model_validate(item)
            for item in raw.get("user_irs", [])
        }
        self.user_amps = {
            item["slot"]: UserAmpSlot.model_validate(item)
            for item in raw.get("user_amps", [])
        }
        if not self.guitar_profiles:
            for g in _default_guitar_profiles():
                self.guitar_profiles[g.id] = g
        if not self.output_profiles:
            for o in _default_output_profiles():
                self.output_profiles[o.id] = o
        for slot in range(1, 11):
            self.user_irs.setdefault(slot, UserIRSlot(slot=slot))
            self.user_amps.setdefault(slot, UserAmpSlot(slot=slot))

        if "settings" in raw:
            self.settings = AppSettings.model_validate(raw["settings"])
        if self.settings.active_preset_id not in self.presets and self.presets:
            self.settings.active_preset_id = next(iter(self.presets.keys()))

    def _save_to_disk(self) -> None:
        payload = {
            "presets": [p.model_dump() for p in self.presets.values()],
            "guitar_profiles": [g.model_dump() for g in self.guitar_profiles.values()],
            "output_profiles": [o.model_dump() for o in self.output_profiles.values()],
            "user_irs": [self.user_irs[s].model_dump() for s in sorted(self.user_irs.keys())],
            "user_amps": [self.user_amps[s].model_dump() for s in sorted(self.user_amps.keys())],
            "settings": self.settings.model_dump(),
        }
        tmp = self.db_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.db_path)

    def reload(self) -> None:
        """Reload state from disk (useful when MCP server and web server share library.json)."""
        with self._lock:
            if self.db_path.exists():
                self._load_from_disk()

    def flush_to_disk(self) -> None:
        """Persist current in-memory library state to disk (used after debounced live edits)."""
        with self._lock:
            self._save_to_disk()

    # ------------------------------------------------------------------
    # Presets CRUD & History
    # ------------------------------------------------------------------
    def list_presets(self, query: str = "", tag: str = "") -> list[PresetRecord]:
        with self._lock:
            q = query.strip().lower()
            t = tag.strip().lower()
            items = list(self.presets.values())
            out: list[PresetRecord] = []
            for p in items:
                if t and t not in [x.lower() for x in p.tags]:
                    continue
                if q:
                    hay = " ".join(
                        [p.data.name, p.song, p.artist, p.section, p.song_set, p.ai_notes, " ".join(p.tags)]
                    ).lower()
                    if not all(tok in hay for tok in q.split()):
                        continue
                out.append(p)
            out.sort(key=lambda r: (0 if r.id == LIVE_MIRROR_ID else 1, r.slot, r.updated_at))
            return out

    def get_preset(self, preset_id: str) -> PresetRecord | None:
        with self._lock:
            return self.presets.get(preset_id)

    def get_active_preset(self) -> PresetRecord | None:
        with self._lock:
            if self.settings.active_preset_id and self.settings.active_preset_id in self.presets:
                return self.presets[self.settings.active_preset_id]
            if self.presets:
                first_id = next(iter(self.presets.keys()))
                self.settings.active_preset_id = first_id
                return self.presets[first_id]
            return None

    def set_active_preset(self, preset_id: str) -> PresetRecord:
        with self._lock:
            if preset_id not in self.presets:
                raise KeyError(f"Preset {preset_id} not found")
            self.settings.active_preset_id = preset_id
            self._save_to_disk()
            return self.presets[preset_id]

    def create_preset(
        self,
        name: str = "NEW PRESET",
        slot: int = 151,
        data: dict[str, Any] | None = None,
        song: str = "",
        artist: str = "",
        section: str = "Full",
        tags: list[str] | None = None,
        ai_notes: str = "",
        rig_sources: list[str] | None = None,
        song_set: str = "",
        activate: bool = True,
    ) -> PresetRecord:
        with self._lock:
            now = _now_iso()
            base_data = default_preset_dict(name)
            if data:
                base_data.update(data)
                if "name" not in data:
                    base_data["name"] = name[:14].upper()
            preset_data = PresetData.model_validate(base_data)
            rec = PresetRecord(
                id=str(uuid.uuid4())[:8],
                slot=max(1, min(200, int(slot))),
                song=song,
                artist=artist,
                section=section,
                tags=list(dict.fromkeys([t.strip() for t in (tags or []) if t.strip()])),
                ai_notes=ai_notes,
                rig_sources=rig_sources or [],
                song_set=song_set,
                created_at=now,
                updated_at=now,
                data=preset_data,
            )
            self.presets[rec.id] = rec
            if activate:
                self.settings.active_preset_id = rec.id
            self._save_to_disk()
            return rec

    def _push_undo(self, preset_id: str, snapshot: dict[str, Any]) -> None:
        stack = self._undo.setdefault(preset_id, [])
        stack.append(copy.deepcopy(snapshot))
        if len(stack) > 40:
            stack.pop(0)
        self._redo[preset_id] = []

    def update_preset(self, preset_id: str, patch: dict[str, Any], record_undo: bool = True) -> PresetRecord:
        with self._lock:
            existing = self.presets.get(preset_id)
            if not existing:
                raise KeyError(f"Preset {preset_id} not found")
            if record_undo:
                self._push_undo(preset_id, existing.data.model_dump())

            merged = existing.model_dump()
            for field in ("slot", "song", "artist", "section", "tags", "ai_notes", "rig_sources", "song_set"):
                if field in patch and patch[field] is not None:
                    merged[field] = patch[field]

            if "data" in patch and isinstance(patch["data"], dict):
                cur_data = merged["data"]
                p_data = patch["data"]
                for k, v in p_data.items():
                    if k == "blocks" and isinstance(v, dict):
                        for bk, bv in v.items():
                            if bk in cur_data["blocks"] and isinstance(bv, dict):
                                cur_data["blocks"][bk].update(bv)
                    elif k == "ctrl" and isinstance(v, dict):
                        if "mode" in v:
                            cur_data["ctrl"]["mode"] = v["mode"]
                        if "targets" in v and isinstance(v["targets"], dict):
                            cur_data["ctrl"]["targets"].update(v["targets"])
                    elif k == "exp" and isinstance(v, dict):
                        cur_data["exp"].update(v)
                    else:
                        cur_data[k] = v

            merged["updated_at"] = _now_iso()
            updated = PresetRecord.model_validate(merged)
            self.presets[preset_id] = updated
            self._save_to_disk()
            return updated

    def delete_preset(self, preset_id: str) -> None:
        with self._lock:
            if preset_id not in self.presets:
                raise KeyError(f"Preset {preset_id} not found")
            del self.presets[preset_id]
            self._undo.pop(preset_id, None)
            self._redo.pop(preset_id, None)
            self._ab_slots.pop(preset_id, None)
            if self.settings.active_preset_id == preset_id:
                self.settings.active_preset_id = next(iter(self.presets.keys()), None)
            self._save_to_disk()

    def delete_presets_bulk(self, preset_ids: list[str]) -> list[str]:
        """Delete multiple presets at once; returns IDs actually deleted."""
        with self._lock:
            deleted: list[str] = []
            for pid in preset_ids:
                if pid in self.presets:
                    del self.presets[pid]
                    self._undo.pop(pid, None)
                    self._redo.pop(pid, None)
                    self._ab_slots.pop(pid, None)
                    deleted.append(pid)
            if self.settings.active_preset_id not in self.presets:
                self.settings.active_preset_id = next(iter(self.presets.keys()), None)
            if deleted:
                self._save_to_disk()
            return deleted

    def upsert_pulled_preset(self, slot: int, hw_data: dict[str, Any]) -> tuple[PresetRecord, bool]:
        """Update existing `from-ge200` preset for this slot if one exists, else create a new record."""
        with self._lock:
            slot_clamped = max(1, min(200, int(slot)))
            hw_name = str(hw_data.get("name", "GE200 LIVE")).strip() or "GE200 LIVE"
            # Reuse existing permanent hardware-pulled entry for the exact same slot so Pull never spams duplicates
            existing_match: PresetRecord | None = None
            for rec in self.presets.values():
                if rec.id != LIVE_MIRROR_ID and "from-ge200" in rec.tags and rec.slot == slot_clamped:
                    existing_match = rec
                    break

            if existing_match is not None:
                updated = self.update_preset(
                    existing_match.id,
                    {
                        "slot": slot_clamped,
                        "data": hw_data,
                        "ai_notes": f"Pulled live from Mooer GE200 over USB HID (Slot P{slot_clamped:03d}: {hw_name}).",
                    },
                    record_undo=True,
                )
                mirror = self.presets.get(LIVE_MIRROR_ID)
                if mirror and mirror.slot == slot_clamped:
                    self.presets.pop(LIVE_MIRROR_ID, None)
                self.settings.active_preset_id = updated.id
                self._save_to_disk()
                return updated, True

            created = self.create_preset(
                name=hw_name,
                slot=slot_clamped,
                data=hw_data,
                tags=["from-ge200", "hardware"],
                ai_notes=f"Pulled live from Mooer GE200 over USB HID (Slot P{slot_clamped:03d}: {hw_name}).",
                activate=True,
            )
            mirror = self.presets.get(LIVE_MIRROR_ID)
            if mirror and mirror.slot == slot_clamped:
                self.presets.pop(LIVE_MIRROR_ID, None)
                self._save_to_disk()
            return created, False

    def sync_live_hardware_preset(
        self,
        slot: int,
        hw_data: dict[str, Any],
        persist: bool = True,
        preferred_preset_id: str | None = None,
    ) -> tuple[PresetRecord, str]:
        """Mirror a physical GE200 slot or live knob edit into Studio without spamming library duplicates.

        Returns `(preset_record, target_mode)` where `target_mode` is one of:
        - `"pushed"`: updated the Studio/AI preset currently auditioned in GE200 RAM
        - `"active"`: updated the currently active matching preset in-place
        - `"library"`: activated and updated an existing saved `from-ge200` preset for this slot
        - `"mirror"`: updated/created the single reusable `hw-live-mirror` entry
        """
        with self._lock:
            slot_clamped = max(1, min(200, int(slot)))
            hw_name = str(hw_data.get("name", "GE200 LIVE")).strip() or "GE200 LIVE"
            base_data = default_preset_dict(hw_name)
            base_data.update(copy.deepcopy(hw_data))
            preset_data = PresetData.model_validate(base_data)
            now = _now_iso()

            # 0. If Studio/AI pushed a specific preset into live GE200 RAM, apply physical knob edits to it
            if preferred_preset_id and preferred_preset_id in self.presets:
                pushed = self.presets[preferred_preset_id]
                pushed.data = preset_data
                pushed.updated_at = now
                self.settings.active_preset_id = pushed.id
                if persist:
                    self._save_to_disk()
                return pushed, "pushed"

            # 1. If the currently active preset already tracks this hardware slot, update it in-place
            active = self.get_active_preset()
            if (
                active is not None
                and active.slot == slot_clamped
                and (active.id == LIVE_MIRROR_ID or "from-ge200" in active.tags or "ge200-live" in active.tags)
            ):
                active.data = preset_data
                active.updated_at = now
                if active.id == LIVE_MIRROR_ID:
                    active.ai_notes = (
                        f"Live mirror of GE200 hardware slot P{slot_clamped:03d} ({hw_name}). "
                        "Click 'Pull from GE200' to save permanently into your library."
                    )
                if persist:
                    self._save_to_disk()
                return active, "active"

            # 2. If a saved `from-ge200` library preset already exists for this slot, switch to & update it
            for rec in self.presets.values():
                if rec.id != LIVE_MIRROR_ID and "from-ge200" in rec.tags and rec.slot == slot_clamped:
                    rec.data = preset_data
                    rec.updated_at = now
                    self.settings.active_preset_id = rec.id
                    if persist:
                        self._save_to_disk()
                    return rec, "library"

            # 3. Otherwise reuse a single live-mirror record so spinning the GE200 wheel never spams library.json
            existing_mirror = self.presets.get(LIVE_MIRROR_ID)
            mirror_notes = (
                f"Live mirror of GE200 hardware slot P{slot_clamped:03d} ({hw_name}). "
                "Click 'Pull from GE200' to save permanently into your library."
            )
            if existing_mirror is not None:
                existing_mirror.slot = slot_clamped
                existing_mirror.data = preset_data
                existing_mirror.ai_notes = mirror_notes
                existing_mirror.updated_at = now
                rec = existing_mirror
            else:
                rec = PresetRecord(
                    id=LIVE_MIRROR_ID,
                    slot=slot_clamped,
                    section="Live",
                    tags=["ge200-live"],
                    ai_notes=mirror_notes,
                    created_at=now,
                    updated_at=now,
                    data=preset_data,
                )
                self.presets[LIVE_MIRROR_ID] = rec

            self.settings.active_preset_id = LIVE_MIRROR_ID
            if persist:
                self._save_to_disk()
            return rec, "mirror"

    def duplicate_preset(self, preset_id: str, new_name: str | None = None, new_slot: int | None = None) -> PresetRecord:
        with self._lock:
            src = self.presets.get(preset_id)
            if not src:
                raise KeyError(f"Preset {preset_id} not found")
            data_copy = copy.deepcopy(src.data.model_dump())
            data_copy["name"] = (new_name or f"{src.data.name[:10]} COPY")[:14].upper()
            return self.create_preset(
                name=data_copy["name"],
                slot=new_slot if new_slot is not None else min(200, src.slot + 1),
                data=data_copy,
                song=src.song,
                artist=src.artist,
                section=src.section,
                tags=list(src.tags),
                ai_notes=src.ai_notes,
                rig_sources=list(src.rig_sources),
                song_set=src.song_set,
                activate=True,
            )

    def undo(self, preset_id: str) -> PresetRecord:
        with self._lock:
            existing = self.presets.get(preset_id)
            if not existing:
                raise KeyError(f"Preset {preset_id} not found")
            stack = self._undo.get(preset_id, [])
            if not stack:
                return existing
            self._redo.setdefault(preset_id, []).append(copy.deepcopy(existing.data.model_dump()))
            prev_data = stack.pop()
            existing.data = PresetData.model_validate(prev_data)
            existing.updated_at = _now_iso()
            self._save_to_disk()
            return existing

    def redo(self, preset_id: str) -> PresetRecord:
        with self._lock:
            existing = self.presets.get(preset_id)
            if not existing:
                raise KeyError(f"Preset {preset_id} not found")
            stack = self._redo.get(preset_id, [])
            if not stack:
                return existing
            self._undo.setdefault(preset_id, []).append(copy.deepcopy(existing.data.model_dump()))
            next_data = stack.pop()
            existing.data = PresetData.model_validate(next_data)
            existing.updated_at = _now_iso()
            self._save_to_disk()
            return existing

    def history_counts(self, preset_id: str) -> dict[str, int]:
        with self._lock:
            return {
                "undo": len(self._undo.get(preset_id, [])),
                "redo": len(self._redo.get(preset_id, [])),
            }

    def save_ab_slot(self, preset_id: str, slot_label: str) -> dict[str, bool]:
        with self._lock:
            existing = self.presets.get(preset_id)
            if not existing:
                raise KeyError(f"Preset {preset_id} not found")
            ab = self._ab_slots.setdefault(preset_id, {})
            ab[slot_label.upper()] = copy.deepcopy(existing.data.model_dump())
            return {"A": "A" in ab, "B": "B" in ab}

    def recall_ab_slot(self, preset_id: str, slot_label: str) -> PresetRecord:
        with self._lock:
            existing = self.presets.get(preset_id)
            if not existing:
                raise KeyError(f"Preset {preset_id} not found")
            ab = self._ab_slots.get(preset_id, {})
            key = slot_label.upper()
            if key not in ab:
                raise KeyError(f"Slot {key} is empty")
            self._push_undo(preset_id, existing.data.model_dump())
            existing.data = PresetData.model_validate(copy.deepcopy(ab[key]))
            existing.updated_at = _now_iso()
            self._save_to_disk()
            return existing

    def ab_status(self, preset_id: str) -> dict[str, bool]:
        with self._lock:
            ab = self._ab_slots.get(preset_id, {})
            return {"A": "A" in ab, "B": "B" in ab}

    # ------------------------------------------------------------------
    # .mo File Import
    # ------------------------------------------------------------------
    def import_mo_bytes(
        self,
        raw: bytes,
        filename: str = "P151-IMPORTED.mo",
        tags: list[str] | None = None,
        activate: bool = True,
    ) -> PresetRecord:
        decoded = decode_mo(raw)
        slot = 151
        m = re.match(r"^P0*(\d{1,3})-", Path(filename).name, re.IGNORECASE)
        if m:
            slot = max(1, min(200, int(m.group(1))))
        decoded.pop("checksum_ok", None)
        return self.create_preset(
            name=decoded["name"],
            slot=slot,
            data=decoded,
            tags=tags or ["imported"],
            ai_notes=f"Imported from {Path(filename).name}",
            activate=activate,
        )

    def import_mo_file(self, path: Path, tags: list[str] | None = None) -> PresetRecord:
        return self.import_mo_bytes(path.read_bytes(), filename=path.name, tags=tags, activate=False)

    # ------------------------------------------------------------------
    # Profiles, User IRs & Settings
    # ------------------------------------------------------------------
    def upsert_guitar_profile(self, profile: GuitarProfile) -> GuitarProfile:
        with self._lock:
            self.guitar_profiles[profile.id] = profile
            self._save_to_disk()
            return profile

    def delete_guitar_profile(self, profile_id: str) -> None:
        with self._lock:
            if len(self.guitar_profiles) <= 1:
                raise ValueError("Cannot delete the last guitar profile")
            self.guitar_profiles.pop(profile_id, None)
            if self.settings.active_guitar_profile_id == profile_id:
                self.settings.active_guitar_profile_id = next(iter(self.guitar_profiles.keys()))
            self._save_to_disk()

    def upsert_output_profile(self, profile: OutputProfile) -> OutputProfile:
        with self._lock:
            self.output_profiles[profile.id] = profile
            self._save_to_disk()
            return profile

    def delete_output_profile(self, profile_id: str) -> None:
        with self._lock:
            if len(self.output_profiles) <= 1:
                raise ValueError("Cannot delete the last output profile")
            self.output_profiles.pop(profile_id, None)
            if self.settings.active_output_profile_id == profile_id:
                self.settings.active_output_profile_id = next(iter(self.output_profiles.keys()))
            self._save_to_disk()

    def update_user_ir(self, slot_data: UserIRSlot) -> UserIRSlot:
        with self._lock:
            self.user_irs[slot_data.slot] = slot_data
            self._save_to_disk()
            return slot_data

    def update_user_amp(self, slot_data: UserAmpSlot) -> UserAmpSlot:
        with self._lock:
            self.user_amps[slot_data.slot] = slot_data
            self._save_to_disk()
            return slot_data

    def sync_hw_user_names(self, kind: str, items: list[dict[str, Any]]) -> list[int]:
        """Auto-populate empty or previously auto-synced User IR / User AMP slots from GE200 USB."""
        updated_slots: list[int] = []
        with self._lock:
            registry = self.user_amps if kind == "amp" else self.user_irs
            for item in items:
                slot = int(item.get("slot", 0))
                if not 1 <= slot <= 10:
                    continue
                hw_name = str(item.get("name", "")).strip()
                if is_empty_hw_slot_name(hw_name):
                    continue
                existing = registry.get(slot)
                is_empty_or_auto = (
                    existing is None
                    or is_empty_hw_slot_name(existing.name)
                    or existing.description.startswith(AUTO_HW_DESC_PREFIX)
                )
                if is_empty_or_auto and (existing is None or existing.name != hw_name):
                    if kind == "amp":
                        registry[slot] = UserAmpSlot(
                            slot=slot,
                            name=hw_name,
                            prototype=existing.prototype if existing else "",
                            gain_style=existing.gain_style if existing else "",
                            description=existing.description if (existing and existing.description) else AUTO_HW_DESC_PREFIX,
                        )
                    else:
                        registry[slot] = UserIRSlot(
                            slot=slot,
                            name=hw_name,
                            speaker=existing.speaker if existing else "",
                            mic=existing.mic if existing else "",
                            description=existing.description if (existing and existing.description) else AUTO_HW_DESC_PREFIX,
                        )
                    updated_slots.append(slot)
            if updated_slots:
                self._save_to_disk()
        return updated_slots

    def update_settings(self, patch: dict[str, Any]) -> AppSettings:
        with self._lock:
            merged = self.settings.model_dump()
            merged.update({k: v for k, v in patch.items() if v is not None})
            self.settings = AppSettings.model_validate(merged)
            self._save_to_disk()
            return self.settings

    def get_active_rig_context(self) -> dict[str, Any]:
        """Return active guitar profile, output profile, populated User IRs (27..36) and User AMPs (56..65)."""
        with self._lock:
            guitar = self.guitar_profiles.get(self.settings.active_guitar_profile_id)
            output = self.output_profiles.get(self.settings.active_output_profile_id)
            populated_irs = [
                {**self.user_irs[s].model_dump(), "model_id": 26 + s}
                for s in sorted(self.user_irs.keys())
                if not is_empty_hw_slot_name(self.user_irs[s].name)
            ]
            populated_amps = [
                {**self.user_amps[s].model_dump(), "model_id": 55 + s}
                for s in sorted(self.user_amps.keys())
                if not is_empty_hw_slot_name(self.user_amps[s].name)
            ]
            return {
                "guitar_profile": guitar.model_dump() if guitar else None,
                "output_profile": output.model_dump() if output else None,
                "populated_user_irs": populated_irs,
                "all_user_irs": [self.user_irs[s].model_dump() for s in sorted(self.user_irs.keys())],
                "populated_user_amps": populated_amps,
                "all_user_amps": [self.user_amps[s].model_dump() for s in sorted(self.user_amps.keys())],
            }

    def full_state(self) -> dict[str, Any]:
        with self._lock:
            active = self.get_active_preset()
            active_id = active.id if active else None
            return {
                "presets": [p.model_dump() for p in self.list_presets()],
                "active_preset_id": active_id,
                "guitar_profiles": [g.model_dump() for g in self.guitar_profiles.values()],
                "output_profiles": [o.model_dump() for o in self.output_profiles.values()],
                "user_irs": [self.user_irs[s].model_dump() for s in sorted(self.user_irs.keys())],
                "user_amps": [self.user_amps[s].model_dump() for s in sorted(self.user_amps.keys())],
                "settings": self.settings.model_dump(),
                "history": self.history_counts(active_id) if active_id else {"undo": 0, "redo": 0},
                "ab": self.ab_status(active_id) if active_id else {"A": False, "B": False},
            }
