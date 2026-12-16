"""End-to-end tests for FastAPI backend, LibraryStore, and MCP tools."""

from __future__ import annotations

import json
from pathlib import Path
from fastapi.testclient import TestClient

from ai_mooer.mo_codec import MO_FILE_SIZE, decode_mo
from ai_mooer.server import create_app
from ai_mooer import mcp_server


def test_api_lifecycle_and_mo_export(tmp_path: Path):
    app = create_app(root_dir=tmp_path)
    client = TestClient(app)

    # Catalog check
    cat = client.get("/api/catalog").json()
    assert cat["firmware"] == "V2.0.3"
    assert len(cat["models"]["amp"]) == 65  # 55 stock + 10 User AMPs
    assert len(cat["models"]["cab"]) == 36  # 26 stock + 10 User IRs
    assert len(cat["models"]["ds"]) == 20

    # Create preset
    res = client.post(
        "/api/presets",
        json={
            "name": "GILMOUR LEAD",
            "slot": 155,
            "artist": "Pink Floyd",
            "song": "Comfortably Numb",
            "section": "Solo",
            "tags": ["pink-floyd", "fuzz", "solo"],
            "ai_notes": "Big Muff (MUFFY) into Hiwatt DR103 (HWT 103) + Tape Delay.",
        },
    )
    assert res.status_code == 200
    body = res.json()
    preset_id = body["preset"]["id"]
    assert body["exported_path"] is not None
    assert Path(body["exported_path"]).exists()

    # Update & Undo/Redo
    upd = client.patch(
        f"/api/presets/{preset_id}",
        json={"data": {"preset_vol": 77, "blocks": {"amp": {"model": 35, "enabled": True}}}},
    )
    assert upd.status_code == 200
    assert upd.json()["preset"]["data"]["preset_vol"] == 77

    undone = client.post(f"/api/presets/{preset_id}/undo").json()
    assert undone["data"]["preset_vol"] == 100

    redone = client.post(f"/api/presets/{preset_id}/redo").json()
    assert redone["data"]["preset_vol"] == 77

    # A/B compare
    assert client.post(f"/api/presets/{preset_id}/ab/A/save").json()["A"] is True
    client.patch(f"/api/presets/{preset_id}", json={"data": {"preset_vol": 55}})
    recalled = client.post(f"/api/presets/{preset_id}/ab/A/recall").json()
    assert recalled["data"]["preset_vol"] == 77

    # User IR & User AMP slot registration
    ir_res = client.put(
        "/api/user-irs/1",
        json={"name": "OwnHammer 412 V30", "speaker": "Celestion V30", "mic": "SM57+R121", "description": "Tight modern metal"},
    )
    assert ir_res.status_code == 200
    amp_res = client.put(
        "/api/user-amps/1",
        json={"name": "CALI DUAL 1", "prototype": "Mesa Dual Rectifier Ch3", "gain_style": "High-Gain", "description": "Modern metal rhythm"},
    )
    assert amp_res.status_code == 200
    rig_ctx = client.get("/api/rig-context").json()
    assert len(rig_ctx["populated_user_irs"]) == 1
    assert rig_ctx["populated_user_irs"][0]["name"] == "OwnHammer 412 V30"
    assert rig_ctx["populated_user_irs"][0]["model_id"] == 27
    assert len(rig_ctx["populated_user_amps"]) == 1
    assert rig_ctx["populated_user_amps"][0]["name"] == "CALI DUAL 1"
    assert rig_ctx["populated_user_amps"][0]["model_id"] == 56

    # Binary .mo download verification
    dl = client.get(f"/api/presets/{preset_id}/export.mo")
    assert dl.status_code == 200
    assert len(dl.content) == MO_FILE_SIZE
    dec = decode_mo(dl.content)
    assert dec["checksum_ok"] is True
    assert dec["name"] == "GILMOUR LEAD"
    assert dec["blocks"]["amp"]["model"] == 35


def test_mcp_tools_local_fallback(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("AI_MOOER_ROOT", str(tmp_path))
    monkeypatch.setattr(mcp_server, "_studio_request", lambda *a, **kw: None)

    gear = json.loads(mcp_server.search_ge200_gear("Marshall", "amp"))
    assert any(g["code"] == "J800" for g in gear)

    created = json.loads(
        mcp_server.create_tone_preset(
            name="ENTER SANDMAN",
            slot=160,
            artist="Metallica",
            song="Enter Sandman",
            blocks={
                "amp": {"model": 17, "enabled": True, "params": [75, 65, 30, 70, 65, 70]},
                "cab": {"model": 10, "enabled": True, "params": [1, 20, 25, 3, 0, 0]},
                "ns": {"model": 1, "enabled": True, "params": [25, 30, 45, 0, 0, 0]},
            },
            ctrl_mode="ctrl",
            ctrl_targets={"ds": True, "delay": True},
            tags=["metallica", "metal"],
            ai_notes="Mesa Mark III + Rectifier 4x12 V30",
        )
    )
    assert Path(created["exported_path"]).exists()
    assert created["preset"]["readable_blocks"]["amp"]["code"] == "MARKIII DS"

    tweaked = json.loads(
        mcp_server.tweak_active_preset(
            blocks={"amp": {"params": [65, 65, 42, 68, 60, 70]}},
            ai_notes="Lowered gain slightly and bumped mids for warmer rhythm.",
        )
    )
    assert tweaked["preset"]["data"]["blocks"]["amp"]["params"][0] == 65


def test_mcp_studio_client_bypasses_proxy_for_loopback(monkeypatch):
    monkeypatch.setattr(mcp_server, "STUDIO_URL", "http://127.0.0.1:8765")
    with mcp_server._studio_client() as client:
        assert client._trust_env is False
    monkeypatch.setattr(mcp_server, "STUDIO_URL", "https://studio.example.com")
    with mcp_server._studio_client() as client:
        assert client._trust_env is True
