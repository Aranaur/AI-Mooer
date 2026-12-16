"""Pydantic data models for AI-Mooer presets, profiles, User IRs, and settings."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class BlockState(BaseModel):
    model: int = Field(1, ge=1, le=65)
    enabled: bool = False
    params: list[int] = Field(default_factory=lambda: [50, 50, 50, 50, 0, 0])


class CtrlConfig(BaseModel):
    mode: Literal["ctrl", "tap"] = "ctrl"
    targets: dict[str, bool] = Field(
        default_factory=lambda: {
            "fx": False,
            "ds": False,
            "amp": False,
            "cab": False,
            "ns": False,
            "eq": False,
            "mod": False,
            "delay": False,
            "reverb": False,
        }
    )


class ExpConfig(BaseModel):
    vol_mode: int = 0
    vol_position: int = 0  # 0 = pre, 1 = post
    exp1_module: int = 1
    exp1_param: int = 0
    exp2_module: int = 2
    exp2_param: int = 5
    merge_a: int = 0
    merge_b: int = 0


class PresetData(BaseModel):
    name: str = "NEW PRESET"
    preset_vol: int = Field(100, ge=0, le=100)
    chain: list[str] = Field(
        default_factory=lambda: ["fx", "ds", "amp", "cab", "ns", "eq", "mod", "delay", "reverb"]
    )
    blocks: dict[str, BlockState]
    eq_freqs: list[int] = Field(default_factory=lambda: [100, 600, 1250])
    delay_time_a: int = Field(480, ge=40, le=2500)
    delay_time_b: int = Field(1000, ge=40, le=2500)
    mod_ext: int = Field(200, ge=0, le=2500)
    bpm: int = Field(125, ge=40, le=260)
    ctrl: CtrlConfig = Field(default_factory=CtrlConfig)
    exp: ExpConfig = Field(default_factory=ExpConfig)


class PresetRecord(BaseModel):
    id: str
    slot: int = Field(151, ge=1, le=200)
    song: str = ""
    artist: str = ""
    section: str = "Full"  # Full, Clean, Rhythm, Lead, Solo, Ambient
    tags: list[str] = Field(default_factory=list)
    ai_notes: str = ""
    rig_sources: list[str] = Field(default_factory=list)
    song_set: str = ""
    created_at: str
    updated_at: str
    data: PresetData


class GuitarProfile(BaseModel):
    id: str
    name: str
    pickups: str = "Humbuckers (Passive)"
    tuning: str = "E Standard"
    scale_notes: str = ""


class OutputProfile(BaseModel):
    id: str
    name: str
    mode: Literal["headphones", "monitors", "frfr", "amp_fx_return", "amp_front"] = "headphones"
    cab_sim_enabled: bool = True
    notes: str = ""


class UserIRSlot(BaseModel):
    slot: int = Field(..., ge=1, le=10)
    name: str = ""
    speaker: str = ""
    mic: str = ""
    description: str = ""


class UserAmpSlot(BaseModel):
    slot: int = Field(..., ge=1, le=10)
    name: str = ""
    prototype: str = ""
    gain_style: str = ""
    description: str = ""


class AppSettings(BaseModel):
    active_guitar_profile_id: str = "gtr-humbucker"
    active_output_profile_id: str = "out-headphones"
    active_preset_id: str | None = None
    export_dir: str = "exports"
    auto_export_mo: bool = True


class DeviceStatus(BaseModel):
    adapter: str
    mode: Literal["file", "usb_hid"]
    connected: bool
    device_name: str
    firmware: str
    export_dir: str
    note: str = ""
