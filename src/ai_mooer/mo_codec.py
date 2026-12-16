"""Exact binary encoder/decoder for Mooer GE200 V2.0.3 `.mo` preset files (2048 bytes).

Verified byte-for-byte against real Mooer Studio GE200 V2.0.3 exports and binary deserializer:
- Total size: 2048 bytes (0x0800)
- 0x0000..0x0003: uint32_le = 2048 (0x00000800)
- 0x0008..0x000B: uint32_le = 1
- 0x01FC..0x01FF: uint32_le = sum(data[0x0200:0x0800])
- Payload base = 0x0200:
  - +0x000..+0x008 (9B): Signal chain order (1..9 permutation)
  - +0x00A (1B): Preset volume (0..100)
  - +0x00B (1B): EXP volume mode
  - +0x00C..+0x01B (16B): Preset name (null-terminated ASCII)
  - +0x01C..+0x063 (9 x 8B): Module structs [model_id, enabled, p1, p2, p3, p4, p5, p6]
      FX(+0x1C), DS(+0x24), AMP(+0x2C), CAB(+0x34), NS(+0x3C),
      EQ(+0x44), MOD(+0x4C), DELAY(+0x54), REVERB(+0x5C)
  - +0x068..+0x070 (9B): Inverted module bypass mirror (1 = bypassed, 0 = active)
  - +0x072 (1B): EXP volume position (0 = pre, 1 = post)
  - +0x074..+0x07C (9B): CTRL toggle targets for modules 1..9 (0/1)
  - +0x07D (1B): CTRL mode (0 = TAP, 1 = CTRL)
  - +0x07E..+0x07F (2B): EXP1/EXP2 merge/status flags
  - +0x158 (uint16_le): Custom EQ Freq 1 (Hz)
  - +0x15A (uint16_le): Custom EQ Freq 2 (Hz)
  - +0x15C (uint16_le): Custom EQ Freq 3 (Hz)
  - +0x15E (uint16_le): Delay Time A (ms)
  - +0x160 (uint16_le): Delay Time B (ms)
  - +0x162 (uint16_le): MOD extended rate/freq
  - +0x164..+0x167 (4B): [exp1_module, exp1_param, exp2_module, exp2_param]
"""

from __future__ import annotations

import struct
from typing import Any

from .catalog import BLOCK_BY_ID, BLOCK_BY_KEY, BLOCK_DEFS, MODELS_BY_BLOCK

MO_FILE_SIZE = 2048
MO_PAYLOAD_OFFSET = 0x0200
MO_CHECKSUM_OFFSET = 0x01FC


class MoFormatError(ValueError):
    """Raised when a `.mo` file is invalid or corrupted."""


def clamp_byte(val: int, lo: int = 0, hi: int = 255) -> int:
    return max(lo, min(hi, int(val)))


def clamp_u16(val: int, lo: int = 0, hi: int = 65535) -> int:
    return max(lo, min(hi, int(val)))


def compute_checksum(data: bytes | bytearray) -> int:
    return sum(data[MO_PAYLOAD_OFFSET:MO_FILE_SIZE])


def default_preset_dict(name: str = "NEW PRESET") -> dict[str, Any]:
    """Create a clean V2.0.3 preset matching GE200 factory defaults."""
    return {
        "name": name[:14].upper(),
        "preset_vol": 100,
        "chain": ["fx", "ds", "amp", "cab", "ns", "eq", "mod", "delay", "reverb"],
        "blocks": {
            "fx": {"model": 1, "enabled": False, "params": [50, 50, 50, 50, 0, 0]},
            "ds": {"model": 2, "enabled": False, "params": [50, 50, 50, 0, 0, 0]},
            "amp": {"model": 1, "enabled": True, "params": [40, 55, 50, 55, 50, 65]},
            "cab": {"model": 1, "enabled": True, "params": [0, 20, 35, 0, 0, 0]},
            "ns": {"model": 1, "enabled": False, "params": [20, 20, 20, 0, 0, 0]},
            "eq": {"model": 1, "enabled": False, "params": [12, 12, 12, 12, 12, 12]},
            "mod": {"model": 12, "enabled": False, "params": [40, 45, 50, 35, 0, 0]},
            "delay": {"model": 1, "enabled": False, "params": [25, 30, 0, 1, 0, 1]},
            "reverb": {"model": 1, "enabled": True, "params": [20, 25, 40, 45, 0, 0]},
        },
        "eq_freqs": [100, 600, 1250],
        "delay_time_a": 480,
        "delay_time_b": 1000,
        "mod_ext": 200,
        "bpm": 125,
        "ctrl": {
            "mode": "ctrl",  # "ctrl" or "tap"
            "targets": {b.key: False for b in BLOCK_DEFS},
        },
        "exp": {
            "vol_mode": 0,
            "vol_position": 0,
            "exp1_module": 1,
            "exp1_param": 0,
            "exp2_module": 2,
            "exp2_param": 5,
            "merge_a": 0,
            "merge_b": 0,
        },
    }


def decode_mo(data: bytes) -> dict[str, Any]:
    """Decode a 2048-byte Mooer GE200 V2.0.3 `.mo` file into a structured preset dict."""
    if len(data) != MO_FILE_SIZE:
        raise MoFormatError(f"Expected {MO_FILE_SIZE} bytes, got {len(data)}")

    declared_size = struct.unpack_from("<I", data, 0x0000)[0]
    if declared_size != MO_FILE_SIZE:
        raise MoFormatError(f"Invalid .mo header size: {declared_size}")

    stored_checksum = struct.unpack_from("<I", data, MO_CHECKSUM_OFFSET)[0]
    calc_checksum = compute_checksum(data)
    checksum_ok = stored_checksum == calc_checksum

    p = data[MO_PAYLOAD_OFFSET:]

    # Signal chain order (9 bytes: IDs 1..9)
    raw_chain = list(p[0x000:0x009])
    if sorted(raw_chain) == list(range(1, 10)):
        chain = [BLOCK_BY_ID[i].key for i in raw_chain]
    else:
        chain = [b.key for b in BLOCK_DEFS]

    preset_vol = int(p[0x00A])
    exp_vol_mode = int(p[0x00B])

    raw_name = p[0x00C:0x01C]
    null_pos = raw_name.find(b"\x00")
    name_bytes = raw_name[:null_pos] if null_pos != -1 else raw_name
    name = name_bytes.decode("ascii", errors="replace").strip() or "UNTITLED"

    blocks: dict[str, Any] = {}
    for b in BLOCK_DEFS:
        off = b.payload_offset
        model_id = int(p[off])
        enabled = bool(p[off + 1])
        params = [int(p[off + 2 + i]) for i in range(6)]
        blocks[b.key] = {
            "model": model_id,
            "enabled": enabled,
            "params": params,
        }

    eq_freq_1 = struct.unpack_from("<H", p, 0x158)[0]
    eq_freq_2 = struct.unpack_from("<H", p, 0x15A)[0]
    eq_freq_3 = struct.unpack_from("<H", p, 0x15C)[0]
    delay_time_a = struct.unpack_from("<H", p, 0x15E)[0]
    delay_time_b = struct.unpack_from("<H", p, 0x160)[0]
    mod_ext = struct.unpack_from("<H", p, 0x162)[0]

    bpm = round(60000 / delay_time_a) if 40 <= delay_time_a <= 2500 else 120
    bpm = max(40, min(260, bpm))

    ctrl_targets = {
        BLOCK_DEFS[i].key: bool(p[0x74 + i])
        for i in range(9)
    }
    ctrl_mode = "ctrl" if p[0x7D] else "tap"

    return {
        "name": name,
        "preset_vol": preset_vol,
        "chain": chain,
        "blocks": blocks,
        "eq_freqs": [eq_freq_1, eq_freq_2, eq_freq_3],
        "delay_time_a": delay_time_a,
        "delay_time_b": delay_time_b,
        "mod_ext": mod_ext,
        "bpm": bpm,
        "ctrl": {
            "mode": ctrl_mode,
            "targets": ctrl_targets,
        },
        "exp": {
            "vol_mode": exp_vol_mode,
            "vol_position": int(p[0x72]),
            "exp1_module": int(p[0x164]),
            "exp1_param": int(p[0x165]),
            "exp2_module": int(p[0x166]),
            "exp2_param": int(p[0x167]),
            "merge_a": int(p[0x7E]),
            "merge_b": int(p[0x7F]),
        },
        "checksum_ok": checksum_ok,
    }


def encode_mo(preset: dict[str, Any], base_raw: bytes | None = None) -> bytes:
    """Encode a structured preset dict into a valid 2048-byte Mooer GE200 V2.0.3 `.mo` binary."""
    if base_raw is not None and len(base_raw) == MO_FILE_SIZE:
        buf = bytearray(base_raw)
    else:
        buf = bytearray(MO_FILE_SIZE)
        struct.pack_into("<I", buf, 0x0000, MO_FILE_SIZE)
        struct.pack_into("<I", buf, 0x0008, 1)

    base = MO_PAYLOAD_OFFSET

    # Chain order (9 bytes)
    chain = preset.get("chain") or [b.key for b in BLOCK_DEFS]
    chain_ids = [BLOCK_BY_KEY[k].id for k in chain if k in BLOCK_BY_KEY]
    if len(chain_ids) != 9 or sorted(chain_ids) != list(range(1, 10)):
        chain_ids = [b.id for b in BLOCK_DEFS]
    for i, cid in enumerate(chain_ids):
        buf[base + i] = cid

    buf[base + 0x00A] = clamp_byte(preset.get("preset_vol", 100), 0, 100)
    exp = preset.get("exp") or {}
    buf[base + 0x00B] = clamp_byte(exp.get("vol_mode", 0), 0, 255)

    # Preset name (16 bytes null-padded ASCII)
    name = str(preset.get("name", "UNTITLED")).encode("ascii", errors="ignore")[:15]
    buf[base + 0x00C : base + 0x01C] = b"\x00" * 16
    buf[base + 0x00C : base + 0x00C + len(name)] = name

    # 9 effect blocks + inverted bypass mirror at +0x68..+0x70
    blocks = preset.get("blocks") or {}
    for idx, b in enumerate(BLOCK_DEFS):
        blk = blocks.get(b.key) or {}
        max_model = max(m.id for m in MODELS_BY_BLOCK[b.key])
        model_id = clamp_byte(blk.get("model", 1), 1, max_model)
        enabled = 1 if blk.get("enabled", False) else 0
        params = list(blk.get("params") or [0] * 6)
        params = (params + [0] * 6)[:6]

        off = base + b.payload_offset
        buf[off] = model_id
        buf[off + 1] = enabled
        for pi in range(6):
            buf[off + 2 + pi] = clamp_byte(params[pi], 0, 255)

        # Keep +0x68..+0x70 inverted bypass state synchronized
        buf[base + 0x68 + idx] = 0 if enabled else 1

    # EXP volume position & merge flags
    buf[base + 0x72] = clamp_byte(exp.get("vol_position", 0), 0, 255)
    buf[base + 0x7E] = clamp_byte(exp.get("merge_a", 0), 0, 255)
    buf[base + 0x7F] = clamp_byte(exp.get("merge_b", 0), 0, 255)

    # CTRL targets (+0x74..+0x7C) and mode (+0x7D)
    ctrl = preset.get("ctrl") or {}
    targets = ctrl.get("targets") or {}
    for idx, b in enumerate(BLOCK_DEFS):
        buf[base + 0x74 + idx] = 1 if targets.get(b.key, False) else 0
    buf[base + 0x7D] = 0 if str(ctrl.get("mode", "ctrl")).lower() == "tap" else 1

    # 16-bit extended fields (+0x158..+0x163)
    eq_freqs = list(preset.get("eq_freqs") or [100, 600, 1250])
    eq_freqs = (eq_freqs + [100, 600, 1250])[:3]
    struct.pack_into("<H", buf, base + 0x158, clamp_u16(eq_freqs[0], 60, 18000))
    struct.pack_into("<H", buf, base + 0x15A, clamp_u16(eq_freqs[1], 60, 18000))
    struct.pack_into("<H", buf, base + 0x15C, clamp_u16(eq_freqs[2], 60, 18000))

    struct.pack_into("<H", buf, base + 0x15E, clamp_u16(preset.get("delay_time_a", 480), 40, 2500))
    struct.pack_into("<H", buf, base + 0x160, clamp_u16(preset.get("delay_time_b", 1000), 40, 2500))
    struct.pack_into("<H", buf, base + 0x162, clamp_u16(preset.get("mod_ext", 200), 0, 2500))

    # EXP1 & EXP2 assignments (+0x164..+0x167)
    buf[base + 0x164] = clamp_byte(exp.get("exp1_module", 1), 0, 8)
    buf[base + 0x165] = clamp_byte(exp.get("exp1_param", 0), 0, 20)
    buf[base + 0x166] = clamp_byte(exp.get("exp2_module", 2), 0, 8)
    buf[base + 0x167] = clamp_byte(exp.get("exp2_param", 5), 0, 20)

    # Checksum at 0x01FC
    struct.pack_into("<I", buf, MO_CHECKSUM_OFFSET, compute_checksum(buf))
    return bytes(buf)


def format_mooer_filename(slot: int, name: str) -> str:
    """Format filename compatible with Mooer Studio batch import regex: P112-HELL COWBOYS.mo."""
    slot_clamped = max(1, min(200, int(slot)))
    safe_name = "".join(c for c in name.upper() if c.isalnum() or c == " ").strip()[:14] or "PRESET"
    return f"P{slot_clamped:03d}-{safe_name}.mo"
