"""Unit tests for Mooer GE200 V2.0.3 USB HID wire protocol framing, CRC16, and chunking."""

from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from ai_mooer.device_adapter import FileDeviceAdapter, UsbHidDeviceAdapter
from ai_mooer.mo_codec import MO_PAYLOAD_OFFSET, default_preset_dict, encode_mo
from ai_mooer.server import create_app
from ai_mooer.usb_protocol import (
    CMD_ACTIVE_SLOT,
    CMD_BLOCK_AMP,
    CMD_BLOCK_DELAY,
    CMD_CURRENT_PRESET,
    CMD_FULL_PRESET_PUSH,
    CMD_IR_NAMES,
    CMD_PRESET_SYNC,
    CMD_PRESET_VOL,
    CMD_USER_AMP_NAMES,
    HID_REPORT_SIZE,
    Ge200Frame,
    StreamFrameParser,
    apply_rx_block_update,
    chunk_hid_reports,
    cmd_init_sync,
    cmd_push_full_preset,
    cmd_request_state,
    cmd_save_preset_to_slot,
    cmd_select_preset,
    cmd_set_block_live,
    cmd_set_ctrl_live,
    cmd_set_module_onoff,
    cmd_set_preset_vol,
    crc16_ge200,
    decode_rx_ir_names,
    decode_rx_preset_512,
    decode_rx_preset_dump,
    decode_rx_user_amp_names,
    encode_frame,
    parse_handshake_reply,
)


def test_init_sync_frame_matches_mooer_studio_binary_exact():
    # Verified literal bytes extracted from Mooer Strdio GE200 For Mac V2.0.3 @ 0x1000463b0
    expected = bytes.fromhex("aa 55 03 00 84 00 00 f6 b7")
    assert cmd_init_sync() == expected
    assert crc16_ge200(bytes([0x03, 0x00, 0x84, 0x00, 0x00])) == 0xF6B7


def test_hid_chunking_and_stream_reassembly_512b_preset():
    preset = default_preset_dict("LIVE TEST")
    preset["preset_vol"] = 82
    preset["blocks"]["amp"] = {"model": 7, "enabled": True, "params": [74, 55, 62, 68, 60, 72]}
    preset["delay_time_a"] = 420

    frame = cmd_push_full_preset(preset)
    # 513-byte payload + 6 bytes header/crc = 519 bytes
    assert len(frame) == 519

    # Chunk into 64-byte HID reports (with leading Report ID 0x00 for hidapi -> 65 bytes each)
    reports_with_id = chunk_hid_reports(frame, include_report_id=True)
    assert len(reports_with_id) == 9  # ceil(519 / 63) = 9
    assert all(len(r) == HID_REPORT_SIZE + 1 and r[0] == 0x00 for r in reports_with_id)

    # Strip Report ID (simulating GE200 RX echoing 64-byte reports) and reassemble
    parser = StreamFrameParser()
    received = []
    # Prepend garbage noise before frame to test resync
    received.extend(parser.feed_stream(b"\x00\x11\xaa\x00"))
    for rep in reports_with_id:
        received.extend(parser.feed_hid_report(rep[1:]))

    assert len(received) == 1
    assert received[0].opcode == CMD_FULL_PRESET_PUSH
    assert len(received[0].payload) == 512

    # Decode 512-byte preset payload just like RX 0x86
    decoded = decode_rx_preset_512(received[0].payload)
    assert decoded["name"] == "LIVE TEST"
    assert decoded["preset_vol"] == 82
    assert decoded["blocks"]["amp"]["model"] == 7
    assert decoded["blocks"]["amp"]["params"] == [74, 55, 62, 68, 60, 72]
    assert decoded["delay_time_a"] == 420


def test_all_live_block_and_control_commands():
    preset = default_preset_dict("SHRED")
    expected_payload_lens = {
        "fx": 13,
        "ds": 11,
        "amp": 17,
        "cab": 13,
        "ns": 11,
        "eq": 23,
        "mod": 15,
        "delay": 17,
        "reverb": 13,
    }
    parser = StreamFrameParser()
    for bk, plen in expected_payload_lens.items():
        frame = cmd_set_block_live(preset, bk)
        assert len(frame) == plen + 6
        parsed = parser.feed_stream(frame)
        assert len(parsed) == 1
        assert len(parsed[0].raw_payload) == plen

    assert len(cmd_request_state()) == 1 + 6
    assert len(cmd_select_preset(152)) == 2 + 6
    assert cmd_select_preset(152)[5] == 151  # 0-based on wire
    assert len(cmd_set_preset_vol(77)) == 2 + 6
    assert len(cmd_set_module_onoff("amp", True)) == 3 + 6
    assert len(cmd_set_ctrl_live(preset)) == 11 + 6
    save_frame = cmd_save_preset_to_slot(152, "GILMOUR")
    assert len(save_frame) == 18 + 6
    assert save_frame[5] == 151


def test_decode_rx_ir_names_and_handshake_banner():
    raw_ir = bytearray(150)
    raw_ir[0:12] = b"OH_412_V30\x00\x00"
    raw_ir[15:26] = b"MARSHALL_GB"
    raw_ir[30:45] = b"\xff" * 15
    parsed = decode_rx_ir_names(bytes(raw_ir))
    assert len(parsed) == 10
    assert parsed[0] == {"slot": 1, "name": "OH_412_V30"}
    assert parsed[1] == {"slot": 2, "name": "MARSHALL_GB"}
    assert parsed[2] == {"slot": 3, "name": ""}

    banner = bytearray(64)
    banner[7:10] = b"2.0"
    banner[12:23] = b"MOOER_GE200"
    info = parse_handshake_reply(bytes(banner))
    assert info == {"device": "MOOER_GE200", "firmware": "2.0"}

    # Verified real GE200 V2.0.4 HID replies: 0x10 (offset 12) and 0x84 (offset 11)
    rep_0x10 = bytes.fromhex(
        "18 aa 55 12 00 10 84 32 2e 30 2e 34 4d 4f 4f 45 52 5f 47 45 32 30 30 60 25"
    ) + bytes(39)
    rep_0x84 = bytes.fromhex(
        "17 aa 55 11 00 84 32 2e 30 2e 34 4d 4f 4f 45 52 5f 47 45 32 30 30 7c ad"
    ) + bytes(40)
    assert parse_handshake_reply(rep_0x10) == {"device": "MOOER_GE200", "firmware": "2.0.4"}
    assert parse_handshake_reply(rep_0x84) == {"device": "MOOER_GE200", "firmware": "2.0.4"}


def test_usb_status_api_endpoint(tmp_path: Path):
    app = create_app(root_dir=tmp_path)
    client = TestClient(app)
    res = client.get("/api/usb/status")
    assert res.status_code == 200
    body = res.json()
    assert "connected" in body
    assert "live_sync" in body
    assert "auto_audition" in body
    assert client.get("/favicon.ico").status_code == 204


def test_rx_preset_dump_0xA9_and_live_block_update():
    preset = default_preset_dict("BEST TIMES")
    preset["blocks"]["amp"] = {"model": 21, "enabled": True, "params": [63, 37, 36, 52, 64, 82]}
    payload_512 = encode_mo(preset)[MO_PAYLOAD_OFFSET : MO_PAYLOAD_OFFSET + 512]
    slot, decoded = decode_rx_preset_dump(bytes([111]) + payload_512)  # 0-based 111 -> P112
    assert slot == 112
    assert decoded["name"] == "BEST TIMES"
    assert decoded["blocks"]["amp"]["model"] == 21

    # Verify live block wire format matches real GE200 V2.0.4: [enabled, model, p1, p2, ...]
    preset_copy = dict(decoded)
    preset_copy["blocks"]["amp"] = {"model": 32, "enabled": True, "params": [88, 37, 36, 52, 64, 82]}
    amp_frame = cmd_set_block_live(preset_copy, "amp")
    amp_payload = amp_frame[5:-2]
    # First two u16_be words must be enabled=1, model=32 (NOT swapped!)
    assert amp_payload[:4] == bytes.fromhex("00 01 00 20")
    assert apply_rx_block_update(decoded, CMD_BLOCK_AMP, amp_payload) is True
    assert decoded["blocks"]["amp"]["enabled"] is True
    assert decoded["blocks"]["amp"]["model"] == 32
    assert decoded["blocks"]["amp"]["params"][0] == 88

    # Disabled block must preserve enabled=False and exact model ID
    ns_frame = cmd_set_block_live(
        {**preset_copy, "blocks": {**preset_copy["blocks"], "ns": {"model": 2, "enabled": False, "params": [20, 30, 20, 0, 0, 0]}}},
        "ns",
    )
    assert ns_frame[5:9] == bytes.fromhex("00 00 00 02")

    # Single-tap delay RX with 0x0000 in delay_time_b must NOT clamp existing delay_time_b down to 40
    decoded["delay_time_b"] = 990
    real_delay_rx = bytes.fromhex("00 01 00 02 00 1c 00 1a 01 ef 00 00 00 00 00 00")
    assert apply_rx_block_update(decoded, CMD_BLOCK_DELAY, real_delay_rx) is True
    assert decoded["blocks"]["delay"]["enabled"] is True
    assert decoded["blocks"]["delay"]["model"] == 2
    assert decoded["delay_time_a"] == 495
    assert decoded["delay_time_b"] == 990

    # RX 0x89 (global hardware register) must NOT clobber preset_vol!
    decoded["preset_vol"] = 100
    assert apply_rx_block_update(decoded, CMD_PRESET_VOL, bytes([0])) is False
    assert decoded["preset_vol"] == 100


def test_bulk_delete_and_smart_pull_upsert(tmp_path: Path):
    app = create_app(root_dir=tmp_path)
    store = app.state.store
    client = TestClient(app)

    # Create 3 presets & bulk delete 2 of them
    ids = []
    for i in range(3):
        r = client.post("/api/presets", json={"name": f"TEMP {i}", "slot": 160 + i})
        ids.append(r.json()["preset"]["id"])

    del_res = client.post("/api/presets/bulk-delete", json={"ids": ids[:2]})
    assert del_res.status_code == 200
    assert del_res.json()["count"] == 2

    remaining_ids = {p["id"] for p in client.get("/api/presets").json()}
    assert ids[0] not in remaining_ids
    assert ids[1] not in remaining_ids
    assert ids[2] in remaining_ids

    # Upsert pulled preset twice for slot 114 -> should reuse same record (no duplicate spam!)
    d1 = default_preset_dict("WHOLE LOVE")
    rec1, upd1 = store.upsert_pulled_preset(114, d1)
    assert upd1 is False
    d2 = default_preset_dict("WHOLE LOVE 2")
    rec2, upd2 = store.upsert_pulled_preset(114, d2)
    assert upd2 is True
    assert rec2.id == rec1.id
    assert rec2.data.name == "WHOLE LOVE 2"


def test_usb_adapter_0xA5_sync_and_0xA6_manual_wheel_tracking(tmp_path: Path):
    adapter = UsbHidDeviceAdapter(fallback=FileDeviceAdapter(tmp_path / "exports"))
    adapter._connected = True
    adapter._dev = object()  # mock open handle

    p133 = default_preset_dict("80S ROCK")
    p133["blocks"]["amp"] = {"model": 7, "enabled": True, "params": [72, 50, 60, 65, 55, 70]}
    p146 = default_preset_dict("DAWN")
    p146["blocks"]["reverb"] = {"model": 3, "enabled": True, "params": [20, 60, 80, 50, 0, 0]}

    b133 = encode_mo(p133)[MO_PAYLOAD_OFFSET : MO_PAYLOAD_OFFSET + 512]
    b146 = encode_mo(p146)[MO_PAYLOAD_OFFSET : MO_PAYLOAD_OFFSET + 512]

    # Simulate GE200 streaming 0xA5 preset table for P133 (idx 132) and P146 (idx 145)
    adapter._handle_rx_frame(Ge200Frame(CMD_PRESET_SYNC, bytes([132]) + b133, bytes([CMD_PRESET_SYNC, 132]) + b133))
    adapter._handle_rx_frame(Ge200Frame(CMD_PRESET_SYNC, bytes([145]) + b146, bytes([CMD_PRESET_SYNC, 145]) + b146))

    # Simulate physical wheel turning to P133 -> name must be 80S ROCK
    adapter._handle_rx_frame(Ge200Frame(CMD_ACTIVE_SLOT, bytes([132]), bytes([CMD_ACTIVE_SLOT, 132])))
    assert adapter.usb_details()["hw_active_slot"] == 133
    assert adapter.usb_details()["hw_active_name"] == "80S ROCK"
    slot, pulled = adapter.pull_active_preset()
    assert slot == 133
    assert pulled["name"] == "80S ROCK"
    assert pulled["blocks"]["amp"]["model"] == 7

    # Simulate physical wheel turning to P146 -> BOTH slot AND name update to P146: DAWN!
    adapter._handle_rx_frame(Ge200Frame(CMD_ACTIVE_SLOT, bytes([145]), bytes([CMD_ACTIVE_SLOT, 145])))
    assert adapter.usb_details()["hw_active_slot"] == 146
    assert adapter.usb_details()["hw_active_name"] == "DAWN"
    slot2, pulled2 = adapter.pull_active_preset()
    assert slot2 == 146
    assert pulled2["name"] == "DAWN"
    assert pulled2["blocks"]["reverb"]["model"] == 3


def test_sleep_wake_detection_and_stale_handle_cleanup(tmp_path: Path):
    # Normal 40ms tick should NOT trigger sleep detection
    assert UsbHidDeviceAdapter._detect_sleep_gap(1000.0, 100.0, 1000.04, 100.04) is False
    # Mac slept 15 seconds (wall clock jumped +15s while monotonic only advanced 0.04s)
    assert UsbHidDeviceAdapter._detect_sleep_gap(1000.0, 100.0, 1015.04, 100.04) is True

    # Simulate RX error -> _rx_loop must ALWAYS close the stale handle & mark reconnecting=True
    events = []
    adapter = UsbHidDeviceAdapter(
        fallback=FileDeviceAdapter(tmp_path / "exports"),
        on_hardware_event=lambda name, data: events.append((name, data)),
    )

    class _FakeDeadHid:
        closed = False

        def read(self, _n, timeout_ms=40):
            raise OSError("device suspended")

        def close(self):
            self.closed = True

    fake = _FakeDeadHid()
    adapter._dev = fake
    adapter._connected = True
    adapter._want_connected = True
    adapter._rx_loop()

    assert fake.closed is True
    assert adapter._dev is None
    assert adapter.is_connected is False
    assert adapter.usb_details()["reconnecting"] is True
    assert events and events[-1][0] == "usb_disconnected"
    assert events[-1][1]["reconnecting"] is True

    # Explicit user disconnect must cancel auto-reconnect
    adapter.disconnect(user_initiated=True)
    assert adapter.usb_details()["reconnecting"] is False


def test_stalled_path_marks_needs_replug_after_two_timeouts(tmp_path: Path, monkeypatch):
    import sys
    import types

    class _FakeTimeoutDevice:
        def open_path(self, _path):
            pass

        def set_nonblocking(self, _flag):
            pass

        def read(self, _n, timeout_ms=40):
            return b""

        def write(self, _data):
            return -1

        def error(self):
            return "IOHIDDeviceSetReport failed: (0xE00002D6) (iokit/common) I/O Timeout"

        def close(self):
            pass

    fake_hid = types.SimpleNamespace(
        enumerate=lambda _vid, _pid: [
            {"path": b"DevSrvsID:999999", "serial_number": "TEST123", "vendor_id": 0x0483, "product_id": 0x5703}
        ],
        device=lambda: _FakeTimeoutDevice(),
    )
    monkeypatch.setitem(sys.modules, "hid", fake_hid)

    adapter = UsbHidDeviceAdapter(fallback=FileDeviceAdapter(tmp_path / "exports"))

    # Attempt 1: fails with I/O Timeout, stays in reconnecting state (gives freshly booted pedal 1 retry)
    try:
        adapter.connect()
        assert False, "Expected RuntimeError on attempt 1"
    except RuntimeError as exc:
        assert "9V power" in str(exc)
    d1 = adapter.usb_details()
    assert d1["reconnecting"] is True
    assert d1["needs_replug"] is False

    # Attempt 2 on same DevSrvsID: marks needs_replug=True and stops retrying
    try:
        adapter.connect()
        assert False, "Expected RuntimeError on attempt 2"
    except RuntimeError:
        pass
    d2 = adapter.usb_details()
    assert d2["needs_replug"] is True
    assert d2["reconnecting"] is False


def test_bidirectional_hw_live_edit_and_tx_echo_guard(tmp_path: Path):
    import time

    events: list[tuple[str, dict]] = []
    adapter = UsbHidDeviceAdapter(
        fallback=FileDeviceAdapter(tmp_path / "exports"),
        on_hardware_event=lambda name, data: events.append((name, data)),
    )
    adapter._connected = True
    adapter._dev = object()

    p154 = default_preset_dict("FLOODS OUTRO")
    p154["blocks"]["amp"] = {"model": 32, "enabled": True, "params": [36, 56, 48, 68, 62, 98]}
    p154["blocks"]["cab"] = {"model": 16, "enabled": True, "params": [2, 25, 32, 0, 0, 0]}
    p032 = default_preset_dict("JCM808 RYHTHM")
    p032["blocks"]["amp"] = {"model": 7, "enabled": True, "params": [70, 50, 60, 65, 55, 75]}

    b154 = encode_mo(p154)[MO_PAYLOAD_OFFSET : MO_PAYLOAD_OFFSET + 512]
    b032 = encode_mo(p032)[MO_PAYLOAD_OFFSET : MO_PAYLOAD_OFFSET + 512]
    adapter._handle_rx_frame(Ge200Frame(CMD_PRESET_SYNC, bytes([153]) + b154, bytes([CMD_PRESET_SYNC, 153]) + b154))
    adapter._handle_rx_frame(Ge200Frame(CMD_PRESET_SYNC, bytes([31]) + b032, bytes([CMD_PRESET_SYNC, 31]) + b032))

    # First 0xA6 during initial connect -> user_action must be False
    adapter._handle_rx_frame(Ge200Frame(CMD_ACTIVE_SLOT, bytes([153]), bytes([CMD_ACTIVE_SLOT, 153])))
    slot_evts = [e for e in events if e[0] == "hw_slot_changed"]
    assert slot_evts[-1][1]["slot"] == 154
    assert slot_evts[-1][1]["user_action"] is False

    # Physical AMP knob turn (Gain 36 -> 75) -> must emit hw_live_edit with block="amp"
    edited = default_preset_dict("FLOODS OUTRO")
    edited["blocks"]["amp"] = {"model": 32, "enabled": True, "params": [75, 56, 48, 68, 62, 98]}
    amp_payload = cmd_set_block_live(edited, "amp")[5:-2]
    adapter._handle_rx_frame(Ge200Frame(CMD_BLOCK_AMP, amp_payload, bytes([CMD_BLOCK_AMP]) + amp_payload))
    live_evts = [e for e in events if e[0] == "hw_live_edit"]
    assert len(live_evts) == 1
    assert live_evts[0][1]["slot"] == 154
    assert live_evts[0][1]["block"] == "amp"
    assert live_evts[0][1]["preset"]["blocks"]["amp"]["params"][0] == 75

    # Simulate recent Studio TX -> firmware auto-linked CAB echo within 300ms MUST be ignored
    adapter._last_tx_mono = time.monotonic()
    cab_echo = default_preset_dict("FLOODS OUTRO")
    cab_echo["blocks"]["cab"] = {"model": 1, "enabled": True, "params": [4, 8, 70, 4, 0, 0]}
    cab_payload = cmd_set_block_live(cab_echo, "cab")[5:-2]
    adapter._handle_rx_frame(Ge200Frame(0x94, cab_payload, bytes([0x94]) + cab_payload))
    assert len([e for e in events if e[0] == "hw_live_edit"]) == 1
    assert adapter.hw_active_preset["blocks"]["cab"]["model"] == 16

    # Physical VALUE wheel turn to P032 -> user_action must be True and clears pushed_preset_id
    adapter.pushed_preset_id = "custom-ai-1"
    adapter._handle_rx_frame(Ge200Frame(CMD_ACTIVE_SLOT, bytes([31]), bytes([CMD_ACTIVE_SLOT, 31])))
    slot_evts = [e for e in events if e[0] == "hw_slot_changed"]
    assert slot_evts[-1][1]["slot"] == 32
    assert slot_evts[-1][1]["user_action"] is True
    assert adapter.pushed_preset_id is None


def test_live_hardware_mirror_no_library_spam_and_pushed_priority(tmp_path: Path):
    from ai_mooer.storage import LIVE_MIRROR_ID, LibraryStore

    store = LibraryStore(tmp_path)
    initial_count = len(store.presets)

    # Spinning across 3 unpulled factory slots only uses the single LIVE_MIRROR_ID record
    for slot, name in ((32, "JCM808"), (33, "ANIMAL"), (34, "BOUTIWAH")):
        rec, mode = store.sync_live_hardware_preset(slot, default_preset_dict(name), persist=False)
        assert rec.id == LIVE_MIRROR_ID
        assert rec.slot == slot
        assert mode in ("mirror", "active")
    assert len(store.presets) == initial_count + 1
    assert store.settings.active_preset_id == LIVE_MIRROR_ID

    # Explicit Pull promotes P034 to a permanent `from-ge200` preset and cleans up LIVE_MIRROR_ID
    pulled, updated = store.upsert_pulled_preset(34, default_preset_dict("BOUTIWAH"))
    assert updated is False
    assert pulled.id != LIVE_MIRROR_ID
    assert LIVE_MIRROR_ID not in store.presets

    # Subsequent live edit on P034 updates the saved permanent preset in-place
    d34 = default_preset_dict("BOUTIWAH")
    d34["blocks"]["amp"]["params"][0] = 81
    rec2, mode2 = store.sync_live_hardware_preset(34, d34, persist=False)
    assert rec2.id == pulled.id
    assert mode2 == "active"
    assert rec2.data.blocks["amp"].params[0] == 81

    # When Studio/AI pushed a custom preset into GE200 RAM, physical knob edits update THAT preset
    ai_rec = store.create_preset(name="MASTER PUPPETS", slot=160, artist="Metallica", tags=["metal"])
    ai_edited = ai_rec.data.model_dump()
    ai_edited["blocks"]["amp"]["params"][2] = 44
    rec3, mode3 = store.sync_live_hardware_preset(
        34, ai_edited, persist=False, preferred_preset_id=ai_rec.id
    )
    assert rec3.id == ai_rec.id
    assert mode3 == "pushed"
    assert rec3.data.blocks["amp"].params[2] == 44


def test_server_follow_hardware_toggle_and_ws_live_edit(tmp_path: Path):
    app = create_app(root_dir=tmp_path)
    adapter = app.state.adapter

    with TestClient(app) as client:
        assert client.get("/api/usb/status").json()["follow_hardware"] is True
        assert client.get("/api/rig-context").json()["usb_follow_hardware"] is True

        res = client.post("/api/usb/live-sync", json={"follow_hardware": False})
        assert res.status_code == 200
        assert res.json()["follow_hardware"] is False

        res2 = client.post("/api/usb/live-sync", json={"follow_hardware": True})
        assert res2.status_code == 200
        assert res2.json()["follow_hardware"] is True

        # Seed connected hardware state and connect WebSocket to verify live HW -> UI broadcast
        adapter._connected = True
        adapter._dev = object()
        base = default_preset_dict("LIVE AMP")
        base["blocks"]["amp"] = {"model": 7, "enabled": True, "params": [50, 50, 50, 50, 50, 70]}
        adapter.hw_active_slot = 154
        adapter.hw_active_preset = base

        with client.websocket_connect("/ws") as ws:
            init_msg = ws.receive_json()
            assert init_msg["event"] == "state"

            tweaked = default_preset_dict("LIVE AMP")
            tweaked["blocks"]["amp"] = {"model": 7, "enabled": True, "params": [84, 50, 50, 50, 50, 70]}
            amp_payload = cmd_set_block_live(tweaked, "amp")[5:-2]
            adapter._handle_rx_frame(Ge200Frame(CMD_BLOCK_AMP, amp_payload, bytes([CMD_BLOCK_AMP]) + amp_payload))

            msg = ws.receive_json()
            assert msg["event"] == "state"
            assert msg["payload"]["reason"] == "hw_live_edit"
            assert msg["payload"]["meta"]["block"] == "amp"
            active_id = msg["payload"]["active_preset_id"]
            active = next(p for p in msg["payload"]["presets"] if p["id"] == active_id)
            assert active["data"]["blocks"]["amp"]["params"][0] == 84


def test_decode_rx_0xE3_user_amp_names_and_auto_sync(tmp_path: Path):
    raw_amps = bytearray(150)
    raw_amps[0:15] = b"CALI DUAL 1\x00   "
    raw_amps[15:30] = b"CALI LS CH1\x00   "
    raw_amps[30:45] = b"EMPTY          "
    raw_amps[45:60] = b"\xff" * 15
    parsed = decode_rx_user_amp_names(bytes(raw_amps))
    assert len(parsed) == 10
    assert parsed[0] == {"slot": 1, "name": "CALI DUAL 1"}
    assert parsed[1] == {"slot": 2, "name": "CALI LS CH1"}
    assert parsed[2] == {"slot": 3, "name": "EMPTY"}
    assert parsed[3] == {"slot": 4, "name": ""}

    app = create_app(root_dir=tmp_path)
    adapter = app.state.adapter
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()  # init
            adapter._handle_rx_frame(
                Ge200Frame(CMD_USER_AMP_NAMES, bytes(raw_amps), bytes([CMD_USER_AMP_NAMES]) + bytes(raw_amps))
            )
            msg = ws.receive_json()
            assert msg["payload"]["reason"] == "hw_user_amp_names"
            assert msg["payload"]["meta"]["updated_slots"] == [1, 2]

        rig = client.get("/api/rig-context").json()
        # Slot 3 ("EMPTY") and slot 4 (blank) must NOT appear as populated User AMPs
        assert [(a["slot"], a["model_id"], a["name"]) for a in rig["populated_user_amps"]] == [
            (1, 56, "CALI DUAL 1"),
            (2, 57, "CALI LS CH1"),
        ]


def test_hw_bank_api_import_export_and_zip_backup(tmp_path: Path):
    import io
    import json
    import zipfile
    from ai_mooer.mo_codec import MO_FILE_SIZE, decode_mo

    app = create_app(root_dir=tmp_path)
    adapter = app.state.adapter

    with TestClient(app) as client:
        # Register User AMP slot 1 (#56) so bank summary resolves custom AMP name
        client.put("/api/user-amps/1", json={"name": "CALI DUAL 1", "prototype": "Mesa Dual Rec"})

        p032 = default_preset_dict("JCM808 RYHTHM")
        p032["blocks"]["amp"] = {"model": 7, "enabled": True, "params": [70, 50, 60, 65, 55, 75]}
        p151 = default_preset_dict("EMPTY")
        p154 = default_preset_dict("FLOODS OUTRO")
        p154["blocks"]["amp"] = {"model": 56, "enabled": True, "params": [50, 55, 48, 65, 60, 80]}

        adapter._connected = True
        adapter._dev = object()
        adapter.hw_active_slot = 154
        adapter.hw_presets_cache = {32: p032, 151: p151, 154: p154}
        adapter.hw_preset_names = {32: "JCM808 RYHTHM", 151: "EMPTY", 154: "FLOODS OUTRO"}

        # Full bank listing + counts + User AMP resolution
        bank = client.get("/api/usb/bank").json()
        assert bank["synced_count"] == 3
        assert bank["used_count"] == 2
        assert bank["empty_count"] == 1
        by_slot = {s["slot"]: s for s in bank["slots"]}
        assert by_slot[151]["is_empty"] is True
        assert by_slot[154]["is_active"] is True
        assert by_slot[154]["amp_code"] == "CALI DUAL 1"

        # Filter & search checks
        assert [s["slot"] for s in client.get("/api/usb/bank?filter=empty").json()["slots"]] == [151]
        assert [s["slot"] for s in client.get("/api/usb/bank?filter=used").json()["slots"]] == [32, 154]
        assert [s["slot"] for s in client.get("/api/usb/bank?q=cali").json()["slots"]] == [154]

        # Batch import slots 32 & 154 into library
        imp = client.post("/api/usb/bank/import", json={"slots": [32, 154]})
        assert imp.status_code == 200
        assert imp.json()["count"] == 2
        bank_after = {s["slot"]: s for s in client.get("/api/usb/bank").json()["slots"]}
        assert bank_after[32]["in_library"] is True
        assert bank_after[154]["in_library"] is True

        # Single-slot direct .mo export from hardware cache
        mo_resp = client.get("/api/usb/bank/154/export.mo")
        assert mo_resp.status_code == 200
        assert len(mo_resp.content) == MO_FILE_SIZE
        dec = decode_mo(mo_resp.content)
        assert dec["checksum_ok"] is True
        assert dec["name"] == "FLOODS OUTRO"
        assert dec["blocks"]["amp"]["model"] == 56

        # Full ZIP backup (all 3 slots + manifest.json)
        z_all = client.get("/api/usb/bank/backup.zip?only_used=false")
        assert z_all.status_code == 200
        with zipfile.ZipFile(io.BytesIO(z_all.content)) as zf:
            names = set(zf.namelist())
            assert "manifest.json" in names
            assert "presets/P032-JCM808 RYHTHM.mo" in names
            assert "presets/P151-EMPTY.mo" in names
            assert "presets/P154-FLOODS OUTRO.mo" in names
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            assert manifest["preset_count"] == 3
            assert len(zf.read("presets/P154-FLOODS OUTRO.mo")) == MO_FILE_SIZE

        # Used-only ZIP backup (skips P151 EMPTY)
        z_used = client.get("/api/usb/bank/backup.zip?only_used=true")
        assert z_used.status_code == 200
        with zipfile.ZipFile(io.BytesIO(z_used.content)) as zf:
            names = set(zf.namelist())
            assert "presets/P151-EMPTY.mo" not in names
            assert "presets/P032-JCM808 RYHTHM.mo" in names
            assert "presets/P154-FLOODS OUTRO.mo" in names




