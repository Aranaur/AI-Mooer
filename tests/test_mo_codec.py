"""Byte-level round-trip tests for Mooer GE200 V2.0.3 .mo binary codec."""

from __future__ import annotations

from pathlib import Path
import pytest

from ai_mooer.catalog import get_model
from ai_mooer.mo_codec import (
    MO_FILE_SIZE,
    MoFormatError,
    decode_mo,
    default_preset_dict,
    encode_mo,
    format_mooer_filename,
)

SAMPLES_DIR = Path(__file__).resolve().parents[1] / "samples"


@pytest.mark.parametrize(
    "filename,expected_name,expected_vol,expected_chain_5_6",
    [
        ("P112-HELL COWBOYS.mo", "HELL COWBOYS", 70, ("mod", "eq")),
        ("P114-WHOLE LOVE.mo", "WHOLE LOVE", 100, ("eq", "mod")),
        ("P115-COME AS WE R.mo", "COME AS WE R", 100, ("eq", "mod")),
        ("P151-EMPTY.mo", "EMPTY", 100, ("eq", "mod")),
    ],
)
def test_real_sample_roundtrip(filename, expected_name, expected_vol, expected_chain_5_6):
    path = SAMPLES_DIR / filename
    raw = path.read_bytes()
    assert len(raw) == MO_FILE_SIZE

    decoded = decode_mo(raw)
    assert decoded["checksum_ok"] is True
    assert decoded["name"] == expected_name
    assert decoded["preset_vol"] == expected_vol
    assert (decoded["chain"][5], decoded["chain"][6]) == expected_chain_5_6

    reencoded = encode_mo(decoded)
    assert len(reencoded) == MO_FILE_SIZE
    redecoded = decode_mo(reencoded)
    assert redecoded == decoded

    # Byte-exact outside name padding after null terminator and header checksum
    for i in range(MO_FILE_SIZE):
        if 0x020C <= i < 0x021C or 0x01FC <= i < 0x0200:
            continue
        assert reencoded[i] == raw[i], f"Byte mismatch at 0x{i:04x} for {filename}"


def test_synthetic_preset_with_user_ir_and_ctrl():
    p = default_preset_dict("MASTER PUPPET")
    p["preset_vol"] = 85
    p["chain"] = ["fx", "ds", "ns", "amp", "cab", "eq", "mod", "delay", "reverb"]
    p["blocks"]["ds"] = {"model": 2, "enabled": True, "params": [85, 60, 10, 0, 0, 0]}
    p["blocks"]["amp"] = {"model": 17, "enabled": True, "params": [78, 65, 28, 72, 68, 70]}
    p["blocks"]["cab"] = {"model": 27, "enabled": True, "params": [1, 20, 35, 3, 0, 0]}  # User IR-1 + 6L6
    p["blocks"]["eq"] = {"model": 1, "enabled": True, "params": [16, 13, 5, 14, 17, 12]}
    p["ctrl"] = {"mode": "ctrl", "targets": {k: (k in ("ds", "delay")) for k in p["chain"]}}
    p["delay_time_a"] = 360
    p["eq_freqs"] = [120, 750, 3200]

    raw = encode_mo(p)
    assert len(raw) == MO_FILE_SIZE
    dec = decode_mo(raw)
    assert dec["checksum_ok"] is True
    assert dec["name"] == "MASTER PUPPET"
    assert dec["blocks"]["amp"]["model"] == 17
    assert get_model("amp", 17).code == "MARKIII DS"
    assert dec["blocks"]["cab"]["model"] == 27
    assert dec["ctrl"]["mode"] == "ctrl"
    assert dec["ctrl"]["targets"]["ds"] is True
    assert dec["ctrl"]["targets"]["delay"] is True
    assert dec["ctrl"]["targets"]["reverb"] is False
    assert dec["delay_time_a"] == 360
    assert dec["eq_freqs"] == [120, 750, 3200]


def test_invalid_mo_raises():
    with pytest.raises(MoFormatError):
        decode_mo(b"short")


def test_format_mooer_filename():
    assert format_mooer_filename(112, "Hell Cowboys!") == "P112-HELL COWBOYS.mo"
    assert format_mooer_filename(7, "clean") == "P007-CLEAN.mo"
