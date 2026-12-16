"""Mooer GE200 (Firmware V2.0.3) USB HID Wire Protocol Codec.

Reverse-engineered & verified against Mooer Studio GE200 For Mac V2.0.3:
- USB VID: 0x0483 (1155), PID: 0x5703 (22275), Release: 0x00C8 (200), Interface: 3
- Transport: 64-byte USB HID Input/Output reports (Report ID 0).
  Each 64-byte report has byte[0] = valid payload length (1..63), followed by bytes[1..len].
- Stream framing:
  [0xAA, 0x55, len_lo, len_hi, payload..., crc_hi, crc_lo]
  where crc = crc16_ge200(bytes([len_lo, len_hi]) + payload)
  and crc16_ge200 is CCITT poly 0x1021, init 0x0000, xorout 0xFFFF.
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from typing import Any

from .catalog import BLOCK_BY_KEY, BLOCK_DEFS
from .mo_codec import MO_FILE_SIZE, MO_PAYLOAD_OFFSET, clamp_byte, clamp_u16, decode_mo, encode_mo

GE200_VID = 0x0483
GE200_PID = 0x5703
GE200_RELEASE = 0x00C8
HID_REPORT_SIZE = 64
HID_CHUNK_SIZE = 63

# TX / RX Opcodes
CMD_MODULE_ONOFF = 0x82
CMD_FULL_PRESET_PUSH = 0x83
CMD_INIT_SYNC = 0x84
CMD_IR_NAMES = 0x85
CMD_CURRENT_PRESET = 0x86
CMD_SELECT_PRESET = 0x87
CMD_PRESET_VOL = 0x89
CMD_BLOCK_FX = 0x90
CMD_BLOCK_DS = 0x91
CMD_BLOCK_AMP = 0x93
CMD_BLOCK_CAB = 0x94
CMD_BLOCK_NS = 0x95
CMD_BLOCK_EQ = 0x96
CMD_BLOCK_MOD = 0x97
CMD_BLOCK_DELAY = 0x98
CMD_BLOCK_REVERB = 0x99
CMD_CTRL = 0xA1
CMD_EXP = 0xA3
CMD_CHAIN = 0xA4
CMD_PRESET_SYNC = 0xA5
CMD_ACTIVE_SLOT = 0xA6
CMD_SAVE_PRESET = 0xA8
CMD_PRESET_DUMP = 0xA9
CMD_REQUEST_STATE = 0xE0
CMD_PRESET_LIST = 0xE1
CMD_USER_AMP_NAMES = 0xE3

OPCODE_TO_BLOCK: dict[int, str] = {
    CMD_BLOCK_FX: "fx",
    CMD_BLOCK_DS: "ds",
    CMD_BLOCK_AMP: "amp",
    CMD_BLOCK_CAB: "cab",
    CMD_BLOCK_NS: "ns",
    CMD_BLOCK_EQ: "eq",
    CMD_BLOCK_MOD: "mod",
    CMD_BLOCK_DELAY: "delay",
    CMD_BLOCK_REVERB: "reverb",
}

BLOCK_OPCODES: dict[str, int] = {
    "fx": CMD_BLOCK_FX,
    "ds": CMD_BLOCK_DS,
    "amp": CMD_BLOCK_AMP,
    "cab": CMD_BLOCK_CAB,
    "ns": CMD_BLOCK_NS,
    "eq": CMD_BLOCK_EQ,
    "mod": CMD_BLOCK_MOD,
    "delay": CMD_BLOCK_DELAY,
    "reverb": CMD_BLOCK_REVERB,
}

# Precomputed CRC-16/CCITT table (poly 0x1021)
_CRC16_TABLE: tuple[int, ...] = tuple(
    (
        lambda i: (
            (lambda c: [
                c := (((c << 1) ^ 0x1021) & 0xFFFF) if (c & 0x8000) else ((c << 1) & 0xFFFF)
                for _ in range(8)
            ][-1])(i << 8)
        )
    )(idx)
    for idx in range(256)
)


def crc16_ge200(data: bytes | bytearray) -> int:
    """Compute Mooer GE200 CRC-16 (poly 0x1021, init 0x0000, xorout 0xFFFF)."""
    crc = 0x0000
    for b in data:
        crc = ((crc << 8) & 0xFFFF) ^ _CRC16_TABLE[((crc >> 8) ^ b) & 0xFF]
    return (~crc) & 0xFFFF


def encode_frame(payload: bytes | bytearray) -> bytes:
    """Wrap a command payload into `[AA 55 len_lo len_hi payload crc_hi crc_lo]`."""
    plen = len(payload)
    if plen > 0x03FA:
        raise ValueError(f"GE200 frame payload too large: {plen} bytes")
    body = struct.pack("<H", plen) + bytes(payload)
    crc = crc16_ge200(body)
    return b"\xaa\x55" + body + struct.pack(">H", crc)


def chunk_hid_reports(frame: bytes, include_report_id: bool = True) -> list[bytes]:
    """Split a framed packet into 64-byte HID Output reports (optionally prefixed with Report ID 0x00)."""
    reports: list[bytes] = []
    for off in range(0, len(frame), HID_CHUNK_SIZE):
        chunk = frame[off : off + HID_CHUNK_SIZE]
        report = bytes([len(chunk)]) + chunk + bytes(HID_REPORT_SIZE - 1 - len(chunk))
        if include_report_id:
            reports.append(b"\x00" + report)
        else:
            reports.append(report)
    return reports


@dataclass
class Ge200Frame:
    opcode: int
    payload: bytes  # bytes after opcode (does not include opcode byte)
    raw_payload: bytes  # full payload including opcode


class StreamFrameParser:
    """Incremental parser for GE200 USB HID Input reports -> verified Ge200Frame objects."""

    def __init__(self) -> None:
        self._buf = bytearray()

    def feed_hid_report(self, report: bytes | list[int]) -> list[Ge200Frame]:
        """Feed one raw 64-byte HID Input report and return all complete validated frames."""
        raw = bytes(report)
        if not raw:
            return []
        valid_len = raw[0]
        if valid_len == 0 or valid_len > HID_CHUNK_SIZE:
            return []
        return self.feed_stream(raw[1 : 1 + valid_len])

    def feed_stream(self, data: bytes) -> list[Ge200Frame]:
        """Feed raw stream bytes and extract all valid CRC-checked frames."""
        self._buf.extend(data)
        frames: list[Ge200Frame] = []

        while len(self._buf) >= 6:
            # Find header 0xAA 0x55
            idx = self._buf.find(b"\xaa\x55")
            if idx == -1:
                # Keep trailing 0xAA in case 0x55 arrives next packet
                if self._buf[-1:] == b"\xaa":
                    self._buf = bytearray(b"\xaa")
                else:
                    self._buf.clear()
                break
            if idx > 0:
                del self._buf[:idx]
            if len(self._buf) < 4:
                break

            plen = struct.unpack_from("<H", self._buf, 2)[0]
            if plen == 0 or plen >= 0x03FB:
                # Invalid length -> resync past 0xAA
                del self._buf[:2]
                continue

            total = plen + 6
            if len(self._buf) < total:
                break

            frame_bytes = bytes(self._buf[:total])
            expected_crc = struct.unpack_from(">H", frame_bytes, 4 + plen)[0]
            actual_crc = crc16_ge200(frame_bytes[2 : 4 + plen])
            if expected_crc != actual_crc:
                # Bad CRC -> resync past 0xAA
                del self._buf[:2]
                continue

            del self._buf[:total]
            raw_payload = frame_bytes[4 : 4 + plen]
            frames.append(
                Ge200Frame(
                    opcode=raw_payload[0],
                    payload=raw_payload[1:],
                    raw_payload=raw_payload,
                )
            )
        return frames


# ---------------------------------------------------------------------------
# TX Command Builders
# ---------------------------------------------------------------------------
def cmd_handshake_probe(include_report_id: bool = True) -> bytes:
    """Initial 64-byte zero report sent after opening HID device (triggers version reply)."""
    return bytes(HID_REPORT_SIZE + (1 if include_report_id else 0))


def cmd_init_sync() -> bytes:
    """Initial sync frame (`AA 55 03 00 84 00 00 F6 B7`)."""
    return encode_frame(bytes([CMD_INIT_SYNC, 0x00, 0x00]))


def cmd_request_state() -> bytes:
    """Request current preset, preset list, and IR names (`0xE0`)."""
    return encode_frame(bytes([CMD_REQUEST_STATE]))


def cmd_select_preset(slot_1_to_200: int) -> bytes:
    """Switch GE200 hardware to preset slot 1..200 (`0x87`, 0-based on wire)."""
    idx = max(0, min(199, int(slot_1_to_200) - 1))
    return encode_frame(bytes([CMD_SELECT_PRESET, idx]))


def cmd_set_preset_vol(vol: int) -> bytes:
    """Set live preset volume 0..100 (`0x89`)."""
    return encode_frame(bytes([CMD_PRESET_VOL, clamp_byte(vol, 0, 100)]))


def cmd_set_module_onoff(block_key: str, enabled: bool) -> bytes:
    """Toggle a single module ON/OFF live (`0x82`)."""
    bdef = BLOCK_BY_KEY[block_key]
    return encode_frame(bytes([CMD_MODULE_ONOFF, bdef.id, 1 if enabled else 0]))


def _pack_u16_be(vals: list[int]) -> bytes:
    return b"".join(struct.pack(">H", clamp_u16(v)) for v in vals)


def cmd_set_block_live(preset_data: dict[str, Any], block_key: str) -> bytes:
    """Build RAM-only live update packet (`0x90..0x99`) for one effect block.

    Verified against real GE200 V2.0.4 hardware: every block packet encodes
    `[enabled, model, p1, p2, ...]` as big-endian u16 values (enabled FIRST, model SECOND).
    """
    blk = preset_data["blocks"][block_key]
    model = int(blk.get("model", 1))
    enabled = 1 if blk.get("enabled", False) else 0
    p = list(blk.get("params") or [0] * 6)
    p = (p + [0] * 6)[:6]

    if block_key == "fx":
        return encode_frame(bytes([CMD_BLOCK_FX]) + _pack_u16_be([enabled, model, p[0], p[1], p[2], p[3]]))
    if block_key == "ds":
        return encode_frame(bytes([CMD_BLOCK_DS]) + _pack_u16_be([enabled, model, p[0], p[1], p[2]]))
    if block_key == "amp":
        return encode_frame(bytes([CMD_BLOCK_AMP]) + _pack_u16_be([enabled, model, p[0], p[1], p[2], p[3], p[4], p[5]]))
    if block_key == "cab":
        return encode_frame(bytes([CMD_BLOCK_CAB]) + _pack_u16_be([enabled, model, p[0], p[1], p[2], p[3]]))
    if block_key == "ns":
        return encode_frame(bytes([CMD_BLOCK_NS]) + _pack_u16_be([enabled, model, p[0], p[1], p[2]]))
    if block_key == "eq":
        eq_freqs = list(preset_data.get("eq_freqs") or [100, 600, 1250])
        eq_freqs = (eq_freqs + [100, 600, 1250])[:3]
        return encode_frame(
            bytes([CMD_BLOCK_EQ])
            + _pack_u16_be([enabled, model, p[0], p[1], p[2], p[3], p[4], p[5], eq_freqs[0], eq_freqs[1], eq_freqs[2]])
        )
    if block_key == "mod":
        mod_ext = int(preset_data.get("mod_ext", 200))
        return encode_frame(bytes([CMD_BLOCK_MOD]) + _pack_u16_be([enabled, model, p[0], p[1], p[2], p[3], mod_ext]))
    if block_key == "delay":
        time_a = clamp_u16(preset_data.get("delay_time_a", 480), 40, 2500)
        time_b = clamp_u16(preset_data.get("delay_time_b", 1000), 40, 2500)
        head = _pack_u16_be([enabled, model, p[0], p[1], time_a, p[3]])
        tail = struct.pack(">HBB", time_b, clamp_byte(p[5], 0, 9), 0)
        return encode_frame(bytes([CMD_BLOCK_DELAY]) + head + tail)
    if block_key == "reverb":
        return encode_frame(bytes([CMD_BLOCK_REVERB]) + _pack_u16_be([enabled, model, p[0], p[1], p[2], p[3]]))

    raise ValueError(f"Unknown block key: {block_key}")


def cmd_set_ctrl_live(preset_data: dict[str, Any]) -> bytes:
    """Build RAM-only CTRL/TAP update packet (`0xA1`, 10 bytes after opcode)."""
    ctrl = preset_data.get("ctrl") or {}
    targets = ctrl.get("targets") or {}
    flags = [1 if targets.get(b.key, False) else 0 for b in BLOCK_DEFS]
    mode = 0 if str(ctrl.get("mode", "ctrl")).lower() == "tap" else 1
    return encode_frame(bytes([CMD_CTRL, *flags, mode]))


def cmd_set_chain_live(preset_data: dict[str, Any]) -> bytes:
    """Build RAM-only signal chain order packet (`0xA4`)."""
    chain = preset_data.get("chain") or [b.key for b in BLOCK_DEFS]
    ids = [BLOCK_BY_KEY[k].id for k in chain if k in BLOCK_BY_KEY]
    if len(ids) != 9:
        ids = [b.id for b in BLOCK_DEFS]
    blocks = preset_data.get("blocks") or {}
    # Order bytes + active/bypass bits
    onoff = [1 if (blocks.get(BLOCK_DEFS[i].key) or {}).get("enabled", False) else 0 for i in range(9)]
    # Mooer Studio 0xA4 sends 18 bytes in EffectChainChangeAction (9 order + 9 on/off) or 12 bytes
    return encode_frame(bytes([CMD_CHAIN, *ids, *onoff]))


def cmd_push_full_preset(preset_data: dict[str, Any]) -> bytes:
    """Encode full 512-byte preset payload (`0x83`, len=513) matching `.mo` 0x0200..0x03FF."""
    mo_bytes = encode_mo(preset_data)
    payload_512 = mo_bytes[MO_PAYLOAD_OFFSET : MO_PAYLOAD_OFFSET + 512]
    return encode_frame(bytes([CMD_FULL_PRESET_PUSH]) + payload_512)


def cmd_save_preset_to_slot(slot_1_to_200: int, name: str) -> bytes:
    """Commit current live preset into GE200 flash memory slot 1..200 (`0xA8`, len=18)."""
    idx = max(0, min(199, int(slot_1_to_200) - 1))
    raw_name = name.upper().encode("ascii", errors="ignore")[:15]
    padded = raw_name + bytes(16 - len(raw_name))
    return encode_frame(bytes([CMD_SAVE_PRESET, idx]) + padded)


# ---------------------------------------------------------------------------
# RX Decoders
# ---------------------------------------------------------------------------
def decode_rx_preset_512(payload_512: bytes) -> dict[str, Any]:
    """Decode a 512-byte live preset payload received from GE200 opcode `0x86`."""
    if len(payload_512) < 512:
        raise ValueError(f"Expected >=512 bytes for 0x86 preset, got {len(payload_512)}")
    buf = bytearray(MO_FILE_SIZE)
    struct.pack_into("<I", buf, 0x0000, MO_FILE_SIZE)
    struct.pack_into("<I", buf, 0x0008, 1)
    buf[MO_PAYLOAD_OFFSET : MO_PAYLOAD_OFFSET + 512] = payload_512[:512]
    struct.pack_into("<I", buf, 0x01FC, sum(buf[MO_PAYLOAD_OFFSET:]))
    decoded = decode_mo(bytes(buf))
    decoded.pop("checksum_ok", None)
    return decoded


def is_empty_hw_slot_name(name: str) -> bool:
    """Return True if a GE200 User IR / User AMP slot name represents an unpopulated slot."""
    cleaned = name.strip()
    return not cleaned or cleaned.upper() == "EMPTY"


def _decode_rx_10_slot_names(payload: bytes) -> list[dict[str, Any]]:
    """Decode 10 x 15-byte slot name tables (`0x85` User IRs or `0xE3` User AMPs)."""
    out: list[dict[str, Any]] = []
    stride = 15 if len(payload) >= 150 else max(1, len(payload) // 10)
    for slot in range(1, 11):
        chunk = payload[(slot - 1) * stride : slot * stride]
        nul = chunk.find(b"\x00")
        if nul != -1:
            chunk = chunk[:nul]
        name = chunk.decode("ascii", errors="ignore").strip()
        # Filter uninitialized 0xFF flash bytes
        if any(ord(c) < 32 or ord(c) > 126 for c in name):
            name = ""
        out.append({"slot": slot, "name": name})
    return out


def decode_rx_ir_names(payload: bytes) -> list[dict[str, Any]]:
    """Decode 10 User IR slot names from GE200 opcode `0x85` (150 bytes = 10 x 15-byte strings)."""
    return _decode_rx_10_slot_names(payload)


def decode_rx_user_amp_names(payload: bytes) -> list[dict[str, Any]]:
    """Decode 10 User AMP / Tone Capture slot names from GE200 opcode `0xE3` (150 bytes = 10 x 15-byte strings)."""
    return _decode_rx_10_slot_names(payload)


def decode_rx_preset_dump(payload: bytes) -> tuple[int, dict[str, Any]]:
    """Decode one slot from GE200 opcode `0xA9` (`[slot_0_based, 512-byte preset]`)."""
    if len(payload) < 513:
        raise ValueError(f"Expected >=513 bytes for 0xA9 preset dump, got {len(payload)}")
    slot = int(payload[0]) + 1
    decoded = decode_rx_preset_512(payload[1:513])
    return slot, decoded


def apply_rx_block_update(preset_data: dict[str, Any], opcode: int, payload: bytes) -> bool:
    """Apply a live hardware block update (`0x90..0x99` or `0x82`) into a preset dict.

    Note: `0x89` is a separate global hardware register (NOT per-preset `preset_vol`),
    so it is intentionally ignored here to avoid clobbering `preset_data["preset_vol"]`.
    """
    if opcode == CMD_PRESET_VOL:
        return False
    if opcode == CMD_MODULE_ONOFF and len(payload) >= 2:
        mod_id = int(payload[0])
        enabled = bool(payload[1])
        for b in BLOCK_DEFS:
            if b.id == mod_id and b.key in preset_data.get("blocks", {}):
                preset_data["blocks"][b.key]["enabled"] = enabled
                return True
        return False
    block_key = OPCODE_TO_BLOCK.get(opcode)
    if not block_key or block_key not in preset_data.get("blocks", {}):
        return False
    # Each block packet starts with u16_be values: [enabled, model, p1, p2, ...]
    n_words = len(payload) // 2
    if n_words < 2:
        return False
    words = [struct.unpack_from(">H", payload, i * 2)[0] for i in range(n_words)]
    blk = preset_data["blocks"][block_key]
    blk["enabled"] = bool(words[0])
    blk["model"] = int(words[1])
    params = list(blk.get("params") or [0] * 6)
    params = (params + [0] * 6)[:6]

    if block_key == "eq" and len(words) >= 11:
        for i in range(6):
            params[i] = clamp_byte(words[2 + i], 0, 24)
        preset_data["eq_freqs"] = [int(words[8]), int(words[9]), int(words[10])]
    elif block_key == "mod" and len(words) >= 7:
        for i in range(4):
            params[i] = clamp_byte(words[2 + i])
        preset_data["mod_ext"] = int(words[6])
    elif block_key == "delay" and len(words) >= 6:
        params[0] = clamp_byte(words[2])
        params[1] = clamp_byte(words[3])
        if words[4] > 0:
            preset_data["delay_time_a"] = clamp_u16(words[4], 40, 2500)
        params[3] = clamp_byte(words[5], 0, 9)
        if len(payload) >= 15:
            raw_time_b = struct.unpack_from(">H", payload, 12)[0]
            if raw_time_b >= 40:
                preset_data["delay_time_b"] = clamp_u16(raw_time_b, 40, 2500)
            params[5] = clamp_byte(payload[14], 0, 9)
    else:
        for i, val in enumerate(words[2:8]):
            params[i] = clamp_byte(val)

    blk["params"] = params
    return True


def parse_handshake_reply(report: bytes) -> dict[str, str] | None:
    """Check whether a raw 64-byte HID Input report is a GE200 version banner (`0x10` or `0x84`)."""
    if len(report) < 16:
        return None
    marker = b"MOOER_GE200"
    idx = report.find(marker)
    if idx == -1:
        return None
    prefix = report[max(0, idx - 8) : idx]
    match = re.search(rb"(\d+\.\d+(?:\.\d+)?)", prefix)
    ver = match.group(1).decode("ascii") if match else "2.0"
    return {"device": "MOOER_GE200", "firmware": ver}
