"""Antigravity MCP server for AI-Mooer GE200 Studio.

Talks to the running Studio web server (live WebSocket sync to UI) when available,
and falls back seamlessly to local LibraryStore + FileDeviceAdapter when UI is closed.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlparse

import httpx
try:
    from mcp.server.mcpserver import MCPServer as _MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as _MCPServer

from .catalog import BLOCK_DEFS, export_catalog_dict, get_model, search_catalog
from .device_adapter import FileDeviceAdapter
from .mo_codec import default_preset_dict
from .storage import LibraryStore

STUDIO_URL = os.environ.get("AI_MOOER_URL", "http://127.0.0.1:8765").rstrip("/")
VALID_BLOCK_KEYS: tuple[str, ...] = tuple(b.key for b in BLOCK_DEFS)


def _validate_chain(chain: list[str] | None) -> tuple[list[str] | None, str | None]:
    """Validate that `chain` is an exact permutation of all 9 unique GE200 block keys."""
    if chain is None:
        return None, None
    if not isinstance(chain, list):
        return None, f"Invalid chain: expected a list of 9 unique block keys {list(VALID_BLOCK_KEYS)}."
    normalized = [str(k).strip().lower() for k in chain]
    valid_set = set(VALID_BLOCK_KEYS)
    unknown = [k for k in normalized if k not in valid_set]
    missing = [k for k in VALID_BLOCK_KEYS if k not in normalized]
    dupes = sorted({k for k in normalized if normalized.count(k) > 1})
    if len(normalized) != len(VALID_BLOCK_KEYS) or unknown or missing or dupes:
        parts: list[str] = []
        if unknown:
            parts.append(f"unknown={unknown}")
        if missing:
            parts.append(f"missing={missing}")
        if dupes:
            parts.append(f"duplicates={dupes}")
        detail = ", ".join(parts) if parts else f"got {len(normalized)} items"
        return (
            None,
            f"Invalid chain ({detail}): must contain all 9 unique GE200 blocks exactly once: {list(VALID_BLOCK_KEYS)}.",
        )
    return normalized, None


def _root_dir() -> Path:
    env_root = os.environ.get("AI_MOOER_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()
    return Path(__file__).resolve().parents[2]


def _studio_client(timeout: float = 4.0) -> httpx.Client:
    """Create an httpx.Client for STUDIO_URL, bypassing system HTTP_PROXY for loopback hosts."""
    host = (urlparse(STUDIO_URL).hostname or "").lower()
    is_loopback = host in ("127.0.0.1", "localhost", "::1")
    return httpx.Client(timeout=timeout, trust_env=not is_loopback)


def _studio_request(method: str, path: str, json_body: dict[str, Any] | None = None) -> dict[str, Any] | list[Any] | None:
    """Attempt live request to running AI-Mooer Studio server; return None if unreachable."""
    try:
        with _studio_client(timeout=4.0) as client:
            resp = client.request(method, f"{STUDIO_URL}{path}", json=json_body)
            if resp.status_code < 400:
                return resp.json()
    except Exception:
        return None
    return None


def _local_store_and_adapter() -> tuple[LibraryStore, FileDeviceAdapter]:
    root = _root_dir()
    store = LibraryStore(root)
    exp = Path(store.settings.export_dir)
    if not exp.is_absolute():
        exp = root / exp
    return store, FileDeviceAdapter(exp)


def _annotate_preset(rec: dict[str, Any], rig_ctx: dict[str, Any] | None = None) -> dict[str, Any]:
    """Attach human-readable GE200 model codes and real-world prototype names to a preset dict."""
    annotated = dict(rec)
    data = rec.get("data", {})
    blocks = data.get("blocks", {})
    user_amps_by_id = {
        int(a["model_id"]): a
        for a in (rig_ctx or {}).get("populated_user_amps", [])
        if "model_id" in a
    }
    user_irs_by_id = {
        int(ir["model_id"]): ir
        for ir in (rig_ctx or {}).get("populated_user_irs", [])
        if "model_id" in ir
    }
    summary_blocks: dict[str, Any] = {}
    for b in BLOCK_DEFS:
        blk = blocks.get(b.key, {})
        model_id = int(blk.get("model", 1))
        m = get_model(b.key, model_id)
        code = m.code if m else f"ID {model_id}"
        proto = m.prototype if m else "Unknown"
        if b.key == "amp" and model_id in user_amps_by_id:
            ua = user_amps_by_id[model_id]
            code = ua.get("name") or code
            proto = ua.get("prototype") or f"User AMP Slot {ua['slot']}: {code}"
        elif b.key == "cab" and model_id in user_irs_by_id:
            ui = user_irs_by_id[model_id]
            code = ui.get("name") or code
            proto = ui.get("speaker") or f"User IR Slot {ui['slot']}: {code}"
        summary_blocks[b.key] = {
            **blk,
            "code": code,
            "prototype": proto,
        }
    annotated["readable_blocks"] = summary_blocks
    return annotated


def _current_rig_context() -> dict[str, Any]:
    live = _studio_request("GET", "/api/rig-context")
    if isinstance(live, dict):
        return live
    store, _ = _local_store_and_adapter()
    return store.get_active_rig_context()


mcp = _MCPServer(
    "ai-mooer-ge200",
    instructions=(
        "Mooer GE200 (V2.0.x) Tone Engineer MCP Server. Always inspect get_rig_context() first "
        "to respect the guitarist's active guitar pickups/tuning, output mode (CAB ON vs OFF), "
        "custom User AMP slots 1-10 (amp model IDs 56-65), and custom User IR slots 1-10 (cab model IDs 27-36). "
        "Use search_ge200_gear() to pick exact GE200 model IDs."
    ),
)


@mcp.tool()
def get_rig_context() -> str:
    """Return active guitar profile, output profile (CAB ON/OFF), User AMP slots 1-10 (IDs 56-65), and User IR slots 1-10 (IDs 27-36)."""
    return json.dumps(_current_rig_context(), indent=2, ensure_ascii=False)


@mcp.tool()
def search_ge200_gear(query: str = "", block: str | None = None) -> str:
    """Search Mooer GE200 V2.0.3 gear by real-world prototype, Mooer code, or tone tags.

    Args:
        query: Keywords like 'Marshall', 'Tube Screamer', 'Mesa', 'Fender', 'V30', 'Chorus', 'Tape'.
        block: Optional block key: fx, ds, amp, cab, ns, eq, mod, delay, reverb.
    """
    results = search_catalog(query, block)
    return json.dumps(results, indent=2, ensure_ascii=False)


@mcp.tool()
def get_ge200_catalog(block: str | None = None) -> str:
    """Return the exact GE200 V2.0.3 model IDs, real-world prototypes, and parameter specs.

    Args:
        block: Optional single block key (fx, ds, amp, cab, ns, eq, mod, delay, reverb).
               If omitted, returns block list, cab mics, power tubes, delay subdivisions, and EXP targets.
    """
    full = export_catalog_dict()
    if block and block in full["models"]:
        return json.dumps(
            {
                "block": block,
                "models": full["models"][block],
                "cab_mics": full["cab_mics"] if block == "cab" else None,
                "cab_tubes": full["cab_tubes"] if block == "cab" else None,
                "delay_subdivisions": full["delay_subdivisions"] if block == "delay" else None,
            },
            indent=2,
            ensure_ascii=False,
        )
    summary = {
        "firmware": full["firmware"],
        "blocks": full["blocks"],
        "model_counts": {k: len(v) for k, v in full["models"].items()},
        "cab_mics": full["cab_mics"],
        "cab_tubes": full["cab_tubes"],
        "delay_subdivisions": full["delay_subdivisions"],
        "exp_targets": full["exp_targets"],
    }
    return json.dumps(summary, indent=2, ensure_ascii=False)


@mcp.tool()
def list_presets(query: str = "", tag: str = "") -> str:
    """List presets in the AI-Mooer library with slot numbers, songs, artists, sections, and tags."""
    live = _studio_request("GET", f"/api/presets?q={query}&tag={tag}")
    if live is None:
        store, _ = _local_store_and_adapter()
        live = [p.model_dump() for p in store.list_presets(query=query, tag=tag)]
    compact = [
        {
            "id": p["id"],
            "slot": p["slot"],
            "name": p["data"]["name"],
            "artist": p.get("artist", ""),
            "song": p.get("song", ""),
            "section": p.get("section", "Full"),
            "song_set": p.get("song_set", ""),
            "tags": p.get("tags", []),
        }
        for p in live
    ]
    return json.dumps(compact, indent=2, ensure_ascii=False)


@mcp.tool()
def get_active_preset() -> str:
    """Get the currently active preset in AI-Mooer Studio with human-readable model names."""
    rig_ctx = _current_rig_context()
    live = _studio_request("GET", "/api/state")
    if live and isinstance(live, dict):
        active_id = live.get("active_preset_id")
        for p in live.get("presets", []):
            if p["id"] == active_id:
                return json.dumps(_annotate_preset(p, rig_ctx), indent=2, ensure_ascii=False)
    store, _ = _local_store_and_adapter()
    active = store.get_active_preset()
    if not active:
        return json.dumps({"error": "No presets in library"})
    return json.dumps(_annotate_preset(active.model_dump(), rig_ctx), indent=2, ensure_ascii=False)


@mcp.tool()
def create_tone_preset(
    name: str,
    blocks: dict[str, dict[str, Any]],
    slot: int = 151,
    preset_vol: int = 90,
    chain: list[str] | None = None,
    eq_freqs: list[int] | None = None,
    delay_time_a: int = 480,
    delay_time_b: int = 1000,
    bpm: int = 120,
    ctrl_mode: str = "ctrl",
    ctrl_targets: dict[str, bool] | None = None,
    exp: dict[str, int] | None = None,
    song: str = "",
    artist: str = "",
    section: str = "Full",
    tags: list[str] | None = None,
    ai_notes: str = "",
    rig_sources: list[str] | None = None,
    song_set: str = "",
) -> str:
    """Create a complete Mooer GE200 V2.0.3 tone preset, sync it live to the Studio UI, and export .mo.

    Args:
        name: Short GE200 display name (max 14 ASCII chars, e.g. 'MASTER PUPPETS').
        blocks: Dict keyed by block ('fx','ds','amp','cab','ns','eq','mod','delay','reverb').
                Each value: {"model": int, "enabled": bool, "params": [p1,p2,p3,p4,p5,p6]}.
                Note: EQ graphic bands are stored 0..24 where 12 = 0dB (0 = -12dB, 24 = +12dB).
                CAB params: [mic(0..9: 0=SM57, 1=U47, 2=U87, 3=NT1, 4=MD421, 5=MD441, 6=MXL2001, 7=MXL2003, 8=C3000, 9=C4000B), center(0..100), distance(0..100), tube(0..4: 0=OFF, 1=EL34, 2=EL84, 3=6L6, 4=6V6), 0, 0].
                User AMP 1..10 uses amp model IDs 56..65.
                User IR 1..10 uses cab model IDs 27..36.
        slot: GE200 preset slot number (1..200).
        preset_vol: Patch volume 0..100.
        chain: Optional 9-item permutation ordering all 9 unique signal blocks ('fx','ds','amp','cab','ns','eq','mod','delay','reverb').
               Tip: put 'mod' before 'ds'/'amp' for Pitch Shift (9/20) or vintage Phaser/Flanger; place 'ns' after 'amp'/'cab' for high-gain amps (always before 'delay'/'reverb').
        eq_freqs: Optional 3 custom EQ center frequencies in Hz (60..18000).
        delay_time_a: Delay Time A in ms (40..2500).
        delay_time_b: Delay Time B in ms (40..2500).
        bpm: Song tempo BPM (40..260).
        ctrl_mode: 'ctrl' (toggles selected blocks) or 'tap' (tap tempo).
        ctrl_targets: Dict of block_key -> bool specifying which blocks the CTRL footswitch toggles.
        exp: Optional EXP config dict (exp1_module 0..8, exp1_param, exp2_module 0..8, exp2_param).
        song: Track title.
        artist: Artist or guitarist name.
        section: 'Full', 'Clean', 'Rhythm', 'Lead', 'Solo', or 'Ambient'.
        tags: Searchable genre/style tags.
        ai_notes: Clear tone-engineering explanation of why each block & setting was chosen.
        rig_sources: List of reference gear/sources researched for this tone.
        song_set: Optional shared song set label when creating Clean/Rhythm/Lead sibling presets.
    """
    validated_chain, chain_err = _validate_chain(chain)
    if chain_err:
        return json.dumps({"error": chain_err}, indent=2, ensure_ascii=False)

    data = default_preset_dict(name)
    data["name"] = name[:14].upper()
    data["preset_vol"] = max(0, min(100, int(preset_vol)))
    if validated_chain is not None:
        data["chain"] = validated_chain
    for bk, bv in (blocks or {}).items():
        if bk in data["blocks"] and isinstance(bv, dict):
            if "model" in bv:
                data["blocks"][bk]["model"] = int(bv["model"])
            if "enabled" in bv:
                data["blocks"][bk]["enabled"] = bool(bv["enabled"])
            if "params" in bv and isinstance(bv["params"], list):
                padded = [int(x) for x in bv["params"][:6]]
                padded += [0] * (6 - len(padded))
                if bk == "cab":
                    padded[0] = max(0, min(9, padded[0]))
                    padded[3] = max(0, min(4, padded[3]))
                data["blocks"][bk]["params"] = padded
    if eq_freqs and len(eq_freqs) == 3:
        data["eq_freqs"] = [int(x) for x in eq_freqs]
    data["delay_time_a"] = max(40, min(2500, int(delay_time_a)))
    data["delay_time_b"] = max(40, min(2500, int(delay_time_b)))
    data["bpm"] = max(40, min(260, int(bpm)))
    data["ctrl"]["mode"] = "tap" if str(ctrl_mode).lower() == "tap" else "ctrl"
    if ctrl_targets:
        for bk, flag in ctrl_targets.items():
            if bk in data["ctrl"]["targets"]:
                data["ctrl"]["targets"][bk] = bool(flag)
    if exp:
        data["exp"].update({k: int(v) for k, v in exp.items() if k in data["exp"]})

    payload = {
        "name": data["name"],
        "slot": slot,
        "data": data,
        "song": song,
        "artist": artist,
        "section": section,
        "tags": tags or [],
        "ai_notes": ai_notes,
        "rig_sources": rig_sources or [],
        "song_set": song_set,
        "activate": True,
    }

    rig_ctx = _current_rig_context()
    live = _studio_request("POST", "/api/presets", payload)
    if live and isinstance(live, dict):
        return json.dumps(
            {
                "synced_live_ui": True,
                "synced_usb_hardware": bool(live.get("usb_synced", False)),
                "exported_path": live.get("exported_path"),
                "preset": _annotate_preset(live["preset"], rig_ctx),
            },
            indent=2,
            ensure_ascii=False,
        )

    store, adapter = _local_store_and_adapter()
    rec = store.create_preset(**payload)
    out_path = adapter.export_preset(rec)
    return json.dumps(
        {
            "synced_live_ui": False,
            "exported_path": str(out_path),
            "preset": _annotate_preset(rec.model_dump(), rig_ctx),
        },
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
def tweak_active_preset(
    preset_id: str | None = None,
    blocks: dict[str, dict[str, Any]] | None = None,
    chain: list[str] | None = None,
    preset_vol: int | None = None,
    eq_freqs: list[int] | None = None,
    delay_time_a: int | None = None,
    delay_time_b: int | None = None,
    bpm: int | None = None,
    ctrl: dict[str, Any] | None = None,
    exp: dict[str, int] | None = None,
    name: str | None = None,
    ai_notes: str | None = None,
    tags: list[str] | None = None,
) -> str:
    """Iteratively tweak the active (or specified) preset and push changes live to the Studio UI.

    Automatically records an Undo snapshot before modifying the preset and re-exports the `.mo` file.
    """
    target_id = preset_id
    if not target_id:
        state = _studio_request("GET", "/api/state")
        if isinstance(state, dict):
            target_id = state.get("active_preset_id")
        if not target_id:
            store, _ = _local_store_and_adapter()
            active = store.get_active_preset()
            if not active:
                return json.dumps({"error": "No active preset found"})
            target_id = active.id

    validated_chain, chain_err = _validate_chain(chain)
    if chain_err:
        return json.dumps({"error": chain_err}, indent=2, ensure_ascii=False)

    data_patch: dict[str, Any] = {}
    if name is not None:
        data_patch["name"] = name[:14].upper()
    if preset_vol is not None:
        data_patch["preset_vol"] = max(0, min(100, int(preset_vol)))
    if validated_chain is not None:
        data_patch["chain"] = validated_chain
    if blocks is not None:
        data_patch["blocks"] = blocks
    if eq_freqs is not None:
        data_patch["eq_freqs"] = eq_freqs
    if delay_time_a is not None:
        data_patch["delay_time_a"] = delay_time_a
    if delay_time_b is not None:
        data_patch["delay_time_b"] = delay_time_b
    if bpm is not None:
        data_patch["bpm"] = bpm
    if ctrl is not None:
        data_patch["ctrl"] = ctrl
    if exp is not None:
        data_patch["exp"] = exp

    patch: dict[str, Any] = {}
    if data_patch:
        patch["data"] = data_patch
    if ai_notes is not None:
        patch["ai_notes"] = ai_notes
    if tags is not None:
        patch["tags"] = tags

    rig_ctx = _current_rig_context()
    live = _studio_request("PATCH", f"/api/presets/{target_id}", patch)
    if live and isinstance(live, dict):
        return json.dumps(
            {
                "synced_live_ui": True,
                "synced_usb_hardware": bool(live.get("usb_synced", False)),
                "exported_path": live.get("exported_path"),
                "preset": _annotate_preset(live["preset"], rig_ctx),
            },
            indent=2,
            ensure_ascii=False,
        )

    store, adapter = _local_store_and_adapter()
    rec = store.update_preset(target_id, patch)
    out_path = adapter.export_preset(rec)
    return json.dumps(
        {
            "synced_live_ui": False,
            "exported_path": str(out_path),
            "preset": _annotate_preset(rec.model_dump(), rig_ctx),
        },
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
def export_preset_mo(preset_id: str | None = None) -> str:
    """Export a preset as a verified Mooer GE200 V2.0.3 `.mo` file ready for Mooer Studio."""
    target_id = preset_id
    if not target_id:
        state = _studio_request("GET", "/api/state")
        if isinstance(state, dict):
            target_id = state.get("active_preset_id")
    if target_id:
        live = _studio_request("POST", f"/api/presets/{target_id}/export-to-disk")
        if live is not None:
            return json.dumps(live, indent=2, ensure_ascii=False)

    store, adapter = _local_store_and_adapter()
    rec = store.get_preset(target_id) if target_id else store.get_active_preset()
    if not rec:
        return json.dumps({"error": "Preset not found"})
    out = adapter.export_preset(rec)
    return json.dumps({"exported_path": str(out), "filename": out.name}, indent=2, ensure_ascii=False)


@mcp.tool()
def usb_status() -> str:
    """Check Mooer GE200 live USB HID connection status, detected USB devices, active slot, and hardware IR/AMP names."""
    live = _studio_request("GET", "/api/usb/status")
    if live is not None:
        return json.dumps(live, indent=2, ensure_ascii=False)
    return json.dumps({"error": "AI-Mooer Studio server is not running on http://127.0.0.1:8765"}, indent=2)


@mcp.tool()
def list_hw_presets(query: str = "", only_empty: bool = False, only_used: bool = False) -> str:
    """Inspect all 200 preset slots currently stored on the connected Mooer GE200 hardware.

    Useful for checking which slots are free (`EMPTY`) before choosing a slot number,
    or searching existing factory/user presets on the physical pedal by name, amp, or cab.

    Args:
        query: Optional search filter (slot number like 'P154', preset name, amp, or cab).
        only_empty: When True, list only free EMPTY slots on the GE200.
        only_used: When True, list only non-empty slots on the GE200.
    """
    flt = "empty" if only_empty else ("used" if only_used else "all")
    qs = urlencode({"q": query, "filter": flt})
    live = _studio_request("GET", f"/api/usb/bank?{qs}")
    if live is None or not isinstance(live, dict):
        return json.dumps({"error": "AI-Mooer Studio server is not running on http://127.0.0.1:8765"}, indent=2)

    all_empty = _studio_request("GET", "/api/usb/bank?filter=empty")
    first_empty = (
        [s["slot"] for s in all_empty.get("slots", [])[:12]]
        if isinstance(all_empty, dict)
        else []
    )
    compact_slots = [
        {
            "slot": s["slot"],
            "name": s["name"],
            "is_empty": s["is_empty"],
            "is_active": s["is_active"],
            "in_library": s["in_library"],
            "amp": s["amp_code"] if s["amp_enabled"] else "AMP OFF",
            "cab": s["cab_code"] if s["cab_enabled"] else "CAB OFF",
            "enabled_blocks": s["enabled_blocks"],
        }
        for s in live.get("slots", [])
    ]
    return json.dumps(
        {
            "connected": live.get("connected", False),
            "synced_count": live.get("synced_count", 0),
            "used_count": live.get("used_count", 0),
            "empty_count": live.get("empty_count", 0),
            "hw_active_slot": live.get("hw_active_slot"),
            "first_empty_slots": first_empty,
            "matched_count": len(compact_slots),
            "slots": compact_slots,
        },
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
def usb_connect() -> str:
    """Connect AI-Mooer Studio directly to Mooer GE200 over USB HID (quit Mooer Studio first)."""
    try:
        with _studio_client(timeout=8.0) as client:
            resp = client.post(f"{STUDIO_URL}/api/usb/connect")
            return json.dumps(resp.json(), indent=2, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error": f"Could not reach AI-Mooer Studio server: {exc}"})


@mcp.tool()
def usb_disconnect() -> str:
    """Disconnect live USB HID from Mooer GE200 (releases USB so official Mooer Studio can connect)."""
    live = _studio_request("POST", "/api/usb/disconnect")
    if live is not None:
        return json.dumps(live, indent=2, ensure_ascii=False)
    return json.dumps({"error": "AI-Mooer Studio server is not running"})


@mcp.tool()
def pull_from_ge200() -> str:
    """Read the currently active preset straight off the physical Mooer GE200 over USB HID into the Studio library."""
    try:
        with _studio_client(timeout=8.0) as client:
            resp = client.post(f"{STUDIO_URL}/api/usb/pull")
            data = resp.json()
            if resp.status_code < 400 and "preset" in data:
                data["preset"] = _annotate_preset(data["preset"], _current_rig_context())
            return json.dumps(data, indent=2, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error": f"Pull failed: {exc}"})


@mcp.tool()
def push_to_ge200(preset_id: str | None = None, full_push: bool = True) -> str:
    """Push the active (or specified) library preset directly to the live Mooer GE200 DSP for instant auditioning."""
    target_id = preset_id
    if not target_id:
        state = _studio_request("GET", "/api/state")
        if isinstance(state, dict):
            target_id = state.get("active_preset_id")
    if not target_id:
        return json.dumps({"error": "No active preset found"})
    try:
        with _studio_client(timeout=8.0) as client:
            resp = client.post(f"{STUDIO_URL}/api/usb/push/{target_id}", json={"full_push": full_push})
            return json.dumps(resp.json(), indent=2, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error": f"Push failed: {exc}"})


@mcp.tool()
def save_to_ge200_slot(slot: int | None = None, preset_id: str | None = None) -> str:
    """Permanently commit the active (or specified) preset into Mooer GE200 flash memory slot 1..200.

    Only call this when the user explicitly asks to save a preset permanently onto their GE200 hardware.
    """
    target_id = preset_id
    if not target_id:
        state = _studio_request("GET", "/api/state")
        if isinstance(state, dict):
            target_id = state.get("active_preset_id")
    if not target_id:
        return json.dumps({"error": "No active preset found"})
    body = {"slot": slot} if slot is not None else {}
    try:
        with _studio_client(timeout=10.0) as client:
            resp = client.post(f"{STUDIO_URL}/api/usb/save-to-hardware/{target_id}", json=body)
            return json.dumps(resp.json(), indent=2, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error": f"Save to hardware failed: {exc}"})


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
