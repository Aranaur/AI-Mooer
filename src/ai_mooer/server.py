"""FastAPI REST + WebSocket live-sync server for AI-Mooer Studio (Phase 1 .mo + Phase 2 Live USB HID)."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .ai_chat import AiChatManager
from .catalog import BLOCK_DEFS, export_catalog_dict, get_model, search_catalog
from .device_adapter import FileDeviceAdapter, UsbHidDeviceAdapter
from .mo_codec import MoFormatError, encode_mo, format_mooer_filename
from .models import GuitarProfile, OutputProfile, UserAmpSlot, UserIRSlot
from .storage import LIVE_MIRROR_ID, LibraryStore
from .usb_protocol import is_empty_hw_slot_name

log = logging.getLogger("ai_mooer.server")


def _resolve_root_dir() -> Path:
    env_root = os.environ.get("AI_MOOER_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()
    return Path(__file__).resolve().parents[2]


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws)

    async def broadcast(self, event: str, payload: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        msg = {"event": event, "payload": payload}
        for ws in list(self._connections):
            try:
                await ws.send_json(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections.discard(ws)


def create_app(root_dir: Path | None = None) -> FastAPI:
    root = root_dir or _resolve_root_dir()
    store = LibraryStore(root)
    export_path = Path(store.settings.export_dir)
    if not export_path.is_absolute():
        export_path = root / export_path
    file_adapter = FileDeviceAdapter(export_path)
    ws_manager = ConnectionManager()
    loop_holder: dict[str, asyncio.AbstractEventLoop | None] = {"loop": None}
    debounce_tasks: dict[str, asyncio.Task[Any] | None] = {"slot_follow": None, "disk_flush": None}

    async def _schedule_disk_flush(delay: float = 0.45) -> None:
        prev = debounce_tasks.get("disk_flush")
        if prev and not prev.done():
            prev.cancel()

        async def _flush() -> None:
            try:
                await asyncio.sleep(delay)
                store.flush_to_disk()
            except asyncio.CancelledError:
                pass

        debounce_tasks["disk_flush"] = asyncio.create_task(_flush())

    async def _handle_hardware_event_async(evt_name: str, evt_data: dict[str, Any]) -> None:
        if evt_name == "hw_live_edit" and usb_adapter.follow_hardware:
            slot = evt_data.get("slot")
            preset = evt_data.get("preset")
            if slot and isinstance(preset, dict):
                rec, mode = store.sync_live_hardware_preset(
                    int(slot),
                    preset,
                    persist=False,
                    preferred_preset_id=usb_adapter.pushed_preset_id,
                )
                await _schedule_disk_flush(0.45)
                await _broadcast_state(
                    "hw_live_edit",
                    {
                        "slot": int(slot),
                        "block": evt_data.get("block"),
                        "preset_id": rec.id,
                        "mode": mode,
                    },
                )
                return

        if evt_name in ("hw_slot_changed", "hw_preset_received") and usb_adapter.follow_hardware and evt_data.get("user_action"):
            # Debounce rapid physical VALUE wheel spinning (200ms settle window)
            prev = debounce_tasks.get("slot_follow")
            if prev and not prev.done():
                prev.cancel()

            async def _apply_slot_follow() -> None:
                try:
                    await asyncio.sleep(0.20)
                    slot = usb_adapter.hw_active_slot
                    hw_data = usb_adapter.hw_active_preset or (
                        usb_adapter.hw_presets_cache.get(slot) if slot else None
                    )
                    if slot and isinstance(hw_data, dict):
                        rec, mode = store.sync_live_hardware_preset(int(slot), hw_data, persist=True)
                        await _broadcast_state(
                            "hw_slot_followed",
                            {
                                "slot": int(slot),
                                "name": rec.data.name,
                                "preset_id": rec.id,
                                "mode": mode,
                            },
                        )
                except asyncio.CancelledError:
                    pass

            debounce_tasks["slot_follow"] = asyncio.create_task(_apply_slot_follow())
            # Also broadcast lightweight status immediately so the HW badge updates without delay
            await _broadcast_state(evt_name, {"slot": evt_data.get("slot"), "name": evt_data.get("name", "")})
            return

        if evt_name == "hw_ir_names":
            updated_slots = store.sync_hw_user_names("ir", evt_data.get("ir_names") or [])
            await _broadcast_state("hw_ir_names", {"updated_slots": updated_slots})
            return

        if evt_name == "hw_user_amp_names":
            updated_slots = store.sync_hw_user_names("amp", evt_data.get("user_amp_names") or [])
            await _broadcast_state("hw_user_amp_names", {"updated_slots": updated_slots})
            return

        # Strip large raw preset payload from generic WS metadata
        meta = {k: v for k, v in evt_data.items() if k != "preset"}
        await _broadcast_state(evt_name, meta)

    def _on_hardware_event(evt_name: str, evt_data: dict[str, Any]) -> None:
        loop = loop_holder.get("loop")
        if loop and loop.is_running():
            asyncio.run_coroutine_threadsafe(_handle_hardware_event_async(evt_name, evt_data), loop)

    usb_adapter = UsbHidDeviceAdapter(fallback=file_adapter, on_hardware_event=_on_hardware_event)
    chat_manager = AiChatManager(root)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        loop_holder["loop"] = asyncio.get_running_loop()
        usb_adapter.start_monitor()
        yield
        await chat_manager.shutdown()
        for task in debounce_tasks.values():
            if task and not task.done():
                task.cancel()
        store.flush_to_disk()
        usb_adapter.shutdown()

    app = FastAPI(title="AI-Mooer GE200 Studio", version="0.2.0", lifespan=lifespan)
    app.state.store = store
    app.state.file_adapter = file_adapter
    app.state.adapter = usb_adapter
    app.state.chat_manager = chat_manager
    app.state.ws_manager = ws_manager

    static_dir = Path(__file__).resolve().parent / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    def _build_state_payload(reason: str = "state_updated", extra: dict[str, Any] | None = None) -> dict[str, Any]:
        state = store.full_state()
        state["device"] = usb_adapter.status().model_dump()
        state["usb"] = usb_adapter.usb_details()
        state["reason"] = reason
        if extra:
            state["meta"] = extra
        return state

    async def _broadcast_state(reason: str = "state_updated", extra: dict[str, Any] | None = None) -> None:
        await ws_manager.broadcast("state", _build_state_payload(reason, extra))

    def _maybe_auto_export(preset_id: str) -> str | None:
        if not store.settings.auto_export_mo:
            return None
        rec = store.get_preset(preset_id)
        if not rec:
            return None
        out = file_adapter.export_preset(rec)
        return str(out)

    def _maybe_usb_sync_preset(preset_id: str, patch: dict[str, Any] | None = None) -> bool:
        """Push edits to live GE200 hardware if USB is connected and Auto-Sync is ON."""
        if not (usb_adapter.is_connected and usb_adapter.live_sync):
            return False
        rec = store.get_preset(preset_id)
        if not rec:
            return False
        data = rec.data.model_dump()
        try:
            usb_adapter.pushed_preset_id = rec.id
            if patch and isinstance(patch.get("data"), dict):
                pdata = patch["data"]
                keys = set(pdata.keys())
                if keys == {"preset_vol"}:
                    # 0x89 is a global hardware register (not per-preset volume); push full 512B RAM frame.
                    usb_adapter.sync_preset_live(data, full_push=True)
                    return True
                if keys == {"blocks"} and isinstance(pdata["blocks"], dict) and len(pdata["blocks"]) <= 2:
                    for bk in pdata["blocks"]:
                        usb_adapter.sync_block_live(data, bk)
                    # Changing AMP model causes GE200 firmware to auto-reset CAB to the amp's default cab/mic.
                    # Re-send CAB immediately when AMP is updated so Studio CAB/User IR settings stay intact.
                    if "amp" in pdata["blocks"] and "cab" not in pdata["blocks"]:
                        usb_adapter.sync_block_live(data, "cab")
                    return True
                if keys == {"delay_time_a"} or keys == {"delay_time_b"}:
                    usb_adapter.sync_block_live(data, "delay")
                    return True
                if keys == {"eq_freqs"}:
                    usb_adapter.sync_block_live(data, "eq")
                    return True
                if keys == {"ctrl"}:
                    usb_adapter.sync_preset_live(data, full_push=False)
                    return True
                if "chain" in keys or "exp" in keys:
                    usb_adapter.sync_preset_live(data, full_push=True)
                    return True
            usb_adapter.sync_preset_live(data, full_push=True)
            return True
        except Exception as exc:
            log.warning("Live USB sync failed: %s", exc)
            return False

    # ------------------------------------------------------------------
    # UI, Favicon & WebSocket
    # ------------------------------------------------------------------
    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(static_dir / "index.html")

    @app.get("/favicon.ico")
    async def favicon() -> Response:
        return Response(status_code=204)

    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket) -> None:
        await ws_manager.connect(ws)
        try:
            await ws.send_json({"event": "state", "payload": _build_state_payload("init")})
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            ws_manager.disconnect(ws)
        except Exception:
            ws_manager.disconnect(ws)

    # ------------------------------------------------------------------
    # Catalog & Device / USB Live Control
    # ------------------------------------------------------------------
    @app.get("/api/catalog")
    async def api_catalog() -> dict[str, Any]:
        return export_catalog_dict()

    @app.get("/api/catalog/search")
    async def api_catalog_search(
        q: str = Query("", description="Search term"),
        block: str | None = Query(None, description="Optional block key"),
    ) -> list[dict[str, Any]]:
        return search_catalog(q, block)

    @app.get("/api/state")
    async def api_state() -> dict[str, Any]:
        return _build_state_payload("fetch")

    @app.get("/api/rig-context")
    async def api_rig_context() -> dict[str, Any]:
        ctx = store.get_active_rig_context()
        ctx["usb_connected"] = usb_adapter.is_connected
        ctx["usb_live_sync"] = usb_adapter.live_sync
        ctx["usb_follow_hardware"] = usb_adapter.follow_hardware
        ctx["hw_active_slot"] = usb_adapter.hw_active_slot
        return ctx

    @app.get("/api/device/status")
    async def api_device_status() -> dict[str, Any]:
        return usb_adapter.status().model_dump()

    @app.get("/api/usb/status")
    async def api_usb_status() -> dict[str, Any]:
        return usb_adapter.usb_details()

    @app.post("/api/usb/connect")
    async def api_usb_connect() -> dict[str, Any]:
        try:
            details = await asyncio.to_thread(usb_adapter.connect)
        except RuntimeError as exc:
            await _broadcast_state("usb_connect_failed", {"error": str(exc)})
            raise HTTPException(status_code=400, detail=str(exc))
        await _broadcast_state("usb_connected", {"serial": details.get("serial")})
        return details

    @app.post("/api/usb/disconnect")
    async def api_usb_disconnect() -> dict[str, Any]:
        await asyncio.to_thread(usb_adapter.disconnect)
        await _broadcast_state("usb_disconnected")
        return usb_adapter.usb_details()

    @app.post("/api/usb/live-sync")
    async def api_usb_live_sync(body: dict[str, Any]) -> dict[str, Any]:
        was_following = usb_adapter.follow_hardware
        if "enabled" in body:
            usb_adapter.live_sync = bool(body["enabled"])
        if "auto_audition" in body:
            usb_adapter.auto_audition = bool(body["auto_audition"])
        if "follow_hardware" in body:
            usb_adapter.follow_hardware = bool(body["follow_hardware"])
        # When user explicitly turns Follow GE200 ON while connected, mirror current pedal slot right away
        if usb_adapter.follow_hardware and not was_following and usb_adapter.is_connected:
            slot = usb_adapter.hw_active_slot
            hw_data = usb_adapter.hw_active_preset or (
                usb_adapter.hw_presets_cache.get(slot) if slot else None
            )
            if slot and isinstance(hw_data, dict):
                store.sync_live_hardware_preset(int(slot), hw_data, persist=True)
        await _broadcast_state(
            "usb_live_sync_toggled",
            {
                "live_sync": usb_adapter.live_sync,
                "auto_audition": usb_adapter.auto_audition,
                "follow_hardware": usb_adapter.follow_hardware,
            },
        )
        return usb_adapter.usb_details()

    @app.post("/api/usb/pull")
    async def api_usb_pull() -> dict[str, Any]:
        """Pull active preset directly from physical GE200 into library (upserts by hardware slot)."""
        try:
            slot, hw_data = await asyncio.to_thread(usb_adapter.pull_active_preset)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        rec, updated = store.upsert_pulled_preset(slot, hw_data)
        await _broadcast_state("usb_pulled_preset", {"preset_id": rec.id, "slot": slot, "updated": updated})
        return {"preset": rec.model_dump(), "hw_slot": slot, "updated": updated}

    @app.post("/api/usb/select-slot")
    async def api_usb_select_slot(body: dict[str, Any]) -> dict[str, Any]:
        slot = int(body.get("slot", 1))
        pull_into_ui = bool(body.get("pull", False))
        try:
            res = await asyncio.to_thread(usb_adapter.select_hardware_slot, slot)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        rec_dump = None
        if pull_into_ui and res.get("preset"):
            rec, _ = store.upsert_pulled_preset(res["slot"], res["preset"])
            rec_dump = rec.model_dump()
        await _broadcast_state("usb_slot_selected", {"slot": res["slot"], "pulled": rec_dump is not None})
        return {**res, "library_preset": rec_dump}

    @app.post("/api/usb/push/{preset_id}")
    async def api_usb_push_preset(preset_id: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        rec = store.get_preset(preset_id)
        if not rec:
            raise HTTPException(status_code=404, detail="Preset not found")
        full_push = bool((body or {}).get("full_push", True))
        try:
            usb_adapter.pushed_preset_id = rec.id
            await asyncio.to_thread(usb_adapter.sync_preset_live, rec.data.model_dump(), full_push)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return {"ok": True, "preset_id": preset_id, "name": rec.data.name, "full_push": full_push}

    @app.post("/api/usb/save-to-hardware/{preset_id}")
    async def api_usb_save_to_hardware(preset_id: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        rec = store.get_preset(preset_id)
        if not rec:
            raise HTTPException(status_code=404, detail="Preset not found")
        slot_override = (body or {}).get("slot")
        try:
            res = await asyncio.to_thread(usb_adapter.save_preset_to_hardware, rec, slot_override)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        await _broadcast_state("usb_saved_to_hardware", res)
        return res

    @app.post("/api/usb/sync-ir-names")
    async def api_usb_sync_ir_names() -> dict[str, Any]:
        """Populate empty User IR slots 1..10 with actual IR names read from GE200 hardware."""
        if not usb_adapter.is_connected:
            raise HTTPException(status_code=400, detail="GE200 USB is not connected")
        updated_slots = store.sync_hw_user_names("ir", usb_adapter.hw_ir_names)
        await _broadcast_state("usb_ir_names_synced", {"updated_slots": updated_slots})
        return {"hw_ir_names": usb_adapter.hw_ir_names, "updated_slots": updated_slots}

    @app.post("/api/usb/sync-amp-names")
    async def api_usb_sync_amp_names() -> dict[str, Any]:
        """Populate empty User AMP slots 1..10 with actual AMP names read from GE200 hardware (`0xE3`)."""
        if not usb_adapter.is_connected:
            raise HTTPException(status_code=400, detail="GE200 USB is not connected")
        updated_slots = store.sync_hw_user_names("amp", usb_adapter.hw_user_amp_names)
        await _broadcast_state("usb_amp_names_synced", {"updated_slots": updated_slots})
        return {"hw_user_amp_names": usb_adapter.hw_user_amp_names, "updated_slots": updated_slots}

    def _summarize_hw_slot(slot: int, hw_data: dict[str, Any], saved_slots: set[int]) -> dict[str, Any]:
        name = str(hw_data.get("name", "")).strip() or "EMPTY"
        is_empty = is_empty_hw_slot_name(name)
        blocks = hw_data.get("blocks") or {}
        amp_blk = blocks.get("amp") or {}
        cab_blk = blocks.get("cab") or {}
        amp_id = int(amp_blk.get("model", 1))
        cab_id = int(cab_blk.get("model", 1))
        amp_m = get_model("amp", amp_id)
        cab_m = get_model("cab", cab_id)

        amp_code = amp_m.code if amp_m else f"AMP #{amp_id}"
        amp_proto = amp_m.prototype if amp_m else ""
        if amp_id >= 56:
            ua = store.user_amps.get(amp_id - 55)
            if ua and not is_empty_hw_slot_name(ua.name):
                amp_code = ua.name
                amp_proto = ua.prototype or f"User AMP Slot {ua.slot}"

        cab_code = cab_m.code if cab_m else f"CAB #{cab_id}"
        cab_proto = cab_m.prototype if cab_m else ""
        if cab_id >= 27:
            ui = store.user_irs.get(cab_id - 26)
            if ui and not is_empty_hw_slot_name(ui.name):
                cab_code = ui.name
                cab_proto = ui.speaker or f"User IR Slot {ui.slot}"

        chain = hw_data.get("chain") or [b.key for b in BLOCK_DEFS]
        enabled_blocks = [bk for bk in chain if (blocks.get(bk) or {}).get("enabled", False)]
        return {
            "slot": slot,
            "name": name,
            "is_empty": is_empty,
            "is_active": usb_adapter.hw_active_slot == slot,
            "in_library": slot in saved_slots,
            "amp_id": amp_id,
            "amp_code": amp_code,
            "amp_prototype": amp_proto,
            "amp_enabled": bool(amp_blk.get("enabled", False)),
            "cab_id": cab_id,
            "cab_code": cab_code,
            "cab_prototype": cab_proto,
            "cab_enabled": bool(cab_blk.get("enabled", False)),
            "enabled_blocks": enabled_blocks,
            "bpm": int(hw_data.get("bpm", 120)),
            "preset_vol": int(hw_data.get("preset_vol", 100)),
        }

    @app.get("/api/usb/bank")
    async def api_usb_bank(
        q: str = Query("", description="Filter by slot number, name, amp, or cab"),
        filter: str = Query("all", description="all | used | empty"),
    ) -> dict[str, Any]:
        """List all cached GE200 hardware presets (P001..P200) with amp/cab summary and empty counts."""
        snapshot = usb_adapter.get_hw_bank_snapshot()
        saved_slots = {p.slot for p in store.presets.values() if p.id != LIVE_MIRROR_ID}
        all_items = [_summarize_hw_slot(slot, data, saved_slots) for slot, data in snapshot]
        used_count = sum(1 for item in all_items if not item["is_empty"])
        empty_count = len(all_items) - used_count

        flt = filter.strip().lower()
        query = q.strip().lower()
        filtered: list[dict[str, Any]] = []
        for item in all_items:
            if flt == "used" and item["is_empty"]:
                continue
            if flt == "empty" and not item["is_empty"]:
                continue
            if query:
                slot_label = f"p{item['slot']:03d} {item['slot']}"
                hay = " ".join(
                    [
                        slot_label,
                        item["name"],
                        item["amp_code"],
                        item["amp_prototype"],
                        item["cab_code"],
                        item["cab_prototype"],
                        " ".join(item["enabled_blocks"]),
                    ]
                ).lower()
                if not all(tok in hay for tok in query.split()):
                    continue
            filtered.append(item)

        return {
            "connected": usb_adapter.is_connected,
            "firmware": usb_adapter.usb_details().get("firmware", "V2.0.3"),
            "hw_active_slot": usb_adapter.hw_active_slot,
            "synced_count": len(all_items),
            "used_count": used_count,
            "empty_count": empty_count,
            "total": len(filtered),
            "slots": filtered,
        }

    @app.post("/api/usb/bank/import")
    async def api_usb_bank_import(body: dict[str, Any]) -> dict[str, Any]:
        """Import one or multiple cached GE200 hardware slots directly into the Studio library."""
        raw_slots = body.get("slots")
        if raw_slots is None and "slot" in body:
            raw_slots = [body["slot"]]
        if not isinstance(raw_slots, list) or not raw_slots:
            raise HTTPException(status_code=400, detail="Expected non-empty list of hardware slot numbers")

        imported: list[dict[str, Any]] = []
        missing: list[int] = []
        for s in raw_slots:
            slot_num = max(1, min(200, int(s)))
            hw_data = usb_adapter.get_hw_cached_preset(slot_num)
            if hw_data is None:
                missing.append(slot_num)
                continue
            rec, updated = store.upsert_pulled_preset(slot_num, hw_data)
            imported.append({"slot": slot_num, "id": rec.id, "name": rec.data.name, "updated": updated})

        if not imported:
            raise HTTPException(status_code=404, detail=f"Requested hardware slot(s) not cached: {missing}")

        await _broadcast_state("usb_bank_imported", {"count": len(imported), "slots": [x["slot"] for x in imported]})
        return {"imported": imported, "count": len(imported), "missing": missing}

    @app.get("/api/usb/bank/backup.zip")
    async def api_usb_bank_backup_zip(
        only_used: bool = Query(False, description="When true, skip EMPTY slots in the backup archive"),
    ) -> Response:
        """Build and download a ZIP backup containing verified .mo files + manifest.json for GE200 hardware slots."""
        snapshot = usb_adapter.get_hw_bank_snapshot()
        if not snapshot:
            raise HTTPException(status_code=400, detail="No GE200 hardware presets synced yet. Connect USB and wait for sync.")

        saved_slots = {p.slot for p in store.presets.values() if p.id != LIVE_MIRROR_ID}
        selected = [
            (slot, data)
            for slot, data in snapshot
            if not (only_used and is_empty_hw_slot_name(str(data.get("name", ""))))
        ]
        if not selected:
            raise HTTPException(status_code=400, detail="No matching non-empty hardware presets to back up.")

        buf = io.BytesIO()
        usb_info = usb_adapter.usb_details()
        manifest_slots: list[dict[str, Any]] = []
        with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for slot, data in selected:
                mo_bytes = encode_mo(data)
                filename = format_mooer_filename(slot, str(data.get("name", "UNTITLED")))
                zf.writestr(f"presets/{filename}", mo_bytes)
                summary = _summarize_hw_slot(slot, data, saved_slots)
                summary["filename"] = f"presets/{filename}"
                manifest_slots.append(summary)

            manifest = {
                "exported_at": datetime.now(timezone.utc).isoformat(),
                "device": "Mooer GE200",
                "firmware": usb_info.get("firmware", "V2.0.3"),
                "serial": usb_info.get("serial", ""),
                "only_used": only_used,
                "preset_count": len(manifest_slots),
                "hw_user_amp_names": usb_info.get("hw_user_amp_names", []),
                "hw_ir_names": usb_info.get("hw_ir_names", []),
                "user_amps": [store.user_amps[s].model_dump() for s in sorted(store.user_amps.keys())],
                "user_irs": [store.user_irs[s].model_dump() for s in sorted(store.user_irs.keys())],
                "slots": manifest_slots,
            }
            zf.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))

        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        kind = "Used" if only_used else "Full"
        zip_name = f"GE200-{kind}-Backup-{stamp}.zip"
        return Response(
            content=buf.getvalue(),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{zip_name}"'},
        )

    @app.get("/api/usb/bank/{slot}/export.mo")
    async def api_usb_bank_export_mo(slot: int) -> Response:
        """Download a single cached GE200 hardware slot as a verified 2048-byte .mo file."""
        if not 1 <= slot <= 200:
            raise HTTPException(status_code=400, detail="GE200 slot must be 1..200")
        hw_data = usb_adapter.get_hw_cached_preset(slot)
        if hw_data is None:
            raise HTTPException(status_code=404, detail=f"Hardware slot P{slot:03d} is not cached yet")
        raw = encode_mo(hw_data)
        filename = format_mooer_filename(slot, str(hw_data.get("name", "UNTITLED")))
        return Response(
            content=raw,
            media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    # ------------------------------------------------------------------
    # Presets
    # ------------------------------------------------------------------
    @app.get("/api/presets")
    async def api_list_presets(q: str = "", tag: str = "") -> list[dict[str, Any]]:
        return [p.model_dump() for p in store.list_presets(query=q, tag=tag)]

    @app.post("/api/presets")
    async def api_create_preset(body: dict[str, Any]) -> dict[str, Any]:
        rec = store.create_preset(
            name=body.get("name", "NEW PRESET"),
            slot=body.get("slot", 151),
            data=body.get("data"),
            song=body.get("song", ""),
            artist=body.get("artist", ""),
            section=body.get("section", "Full"),
            tags=body.get("tags", []),
            ai_notes=body.get("ai_notes", ""),
            rig_sources=body.get("rig_sources", []),
            song_set=body.get("song_set", ""),
            activate=body.get("activate", True),
        )
        exported = _maybe_auto_export(rec.id)
        usb_synced = await asyncio.to_thread(_maybe_usb_sync_preset, rec.id, None)
        await _broadcast_state("preset_created", {"preset_id": rec.id, "exported_path": exported, "usb_synced": usb_synced})
        return {"preset": rec.model_dump(), "exported_path": exported, "usb_synced": usb_synced}

    @app.get("/api/presets/{preset_id}")
    async def api_get_preset(preset_id: str) -> dict[str, Any]:
        rec = store.get_preset(preset_id)
        if not rec:
            raise HTTPException(status_code=404, detail="Preset not found")
        return rec.model_dump()

    @app.patch("/api/presets/{preset_id}")
    async def api_update_preset(preset_id: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            record_undo = bool(body.pop("_record_undo", True))
            rec = store.update_preset(preset_id, body, record_undo=record_undo)
        except KeyError:
            raise HTTPException(status_code=404, detail="Preset not found")
        exported = _maybe_auto_export(rec.id)
        usb_synced = await asyncio.to_thread(_maybe_usb_sync_preset, rec.id, body)
        await _broadcast_state("preset_updated", {"preset_id": rec.id, "exported_path": exported, "usb_synced": usb_synced})
        return {"preset": rec.model_dump(), "exported_path": exported, "usb_synced": usb_synced}

    @app.post("/api/presets/{preset_id}/activate")
    async def api_activate_preset(preset_id: str) -> dict[str, Any]:
        try:
            rec = store.set_active_preset(preset_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Preset not found")
        usb_synced = False
        if usb_adapter.is_connected and usb_adapter.auto_audition:
            usb_synced = await asyncio.to_thread(_maybe_usb_sync_preset, rec.id, None)
        await _broadcast_state("preset_activated", {"preset_id": rec.id, "usb_synced": usb_synced})
        return rec.model_dump()

    @app.post("/api/presets/{preset_id}/duplicate")
    async def api_duplicate_preset(preset_id: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        body = body or {}
        try:
            rec = store.duplicate_preset(preset_id, body.get("name"), body.get("slot"))
        except KeyError:
            raise HTTPException(status_code=404, detail="Preset not found")
        exported = _maybe_auto_export(rec.id)
        await _broadcast_state("preset_duplicated", {"preset_id": rec.id, "exported_path": exported})
        return {"preset": rec.model_dump(), "exported_path": exported}

    @app.delete("/api/presets/{preset_id}")
    async def api_delete_preset(preset_id: str) -> dict[str, Any]:
        try:
            store.delete_preset(preset_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Preset not found")
        await _broadcast_state("preset_deleted", {"preset_id": preset_id})
        return {"ok": True}

    @app.post("/api/presets/bulk-delete")
    async def api_bulk_delete_presets(body: dict[str, Any]) -> dict[str, Any]:
        ids = body.get("ids") or []
        if not isinstance(ids, list):
            raise HTTPException(status_code=400, detail="Expected list of preset IDs")
        deleted = store.delete_presets_bulk([str(x) for x in ids])
        await _broadcast_state("presets_bulk_deleted", {"deleted": deleted, "count": len(deleted)})
        return {"ok": True, "deleted": deleted, "count": len(deleted)}

    @app.post("/api/presets/{preset_id}/undo")
    async def api_undo(preset_id: str) -> dict[str, Any]:
        try:
            rec = store.undo(preset_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Preset not found")
        exported = _maybe_auto_export(rec.id)
        usb_synced = await asyncio.to_thread(_maybe_usb_sync_preset, rec.id, None)
        await _broadcast_state("undo", {"preset_id": rec.id, "exported_path": exported, "usb_synced": usb_synced})
        return rec.model_dump()

    @app.post("/api/presets/{preset_id}/redo")
    async def api_redo(preset_id: str) -> dict[str, Any]:
        try:
            rec = store.redo(preset_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Preset not found")
        exported = _maybe_auto_export(rec.id)
        usb_synced = await asyncio.to_thread(_maybe_usb_sync_preset, rec.id, None)
        await _broadcast_state("redo", {"preset_id": rec.id, "exported_path": exported, "usb_synced": usb_synced})
        return rec.model_dump()

    @app.post("/api/presets/{preset_id}/ab/{slot_label}/save")
    async def api_save_ab(preset_id: str, slot_label: str) -> dict[str, bool]:
        if slot_label.upper() not in ("A", "B"):
            raise HTTPException(status_code=400, detail="Slot must be A or B")
        try:
            status = store.save_ab_slot(preset_id, slot_label)
        except KeyError:
            raise HTTPException(status_code=404, detail="Preset not found")
        await _broadcast_state("ab_saved", {"preset_id": preset_id, "slot": slot_label.upper()})
        return status

    @app.post("/api/presets/{preset_id}/ab/{slot_label}/recall")
    async def api_recall_ab(preset_id: str, slot_label: str) -> dict[str, Any]:
        if slot_label.upper() not in ("A", "B"):
            raise HTTPException(status_code=400, detail="Slot must be A or B")
        try:
            rec = store.recall_ab_slot(preset_id, slot_label)
        except KeyError as e:
            raise HTTPException(status_code=404, detail=str(e))
        exported = _maybe_auto_export(rec.id)
        usb_synced = await asyncio.to_thread(_maybe_usb_sync_preset, rec.id, None)
        await _broadcast_state("ab_recalled", {"preset_id": rec.id, "slot": slot_label.upper(), "exported_path": exported, "usb_synced": usb_synced})
        return rec.model_dump()

    # ------------------------------------------------------------------
    # .mo Import / Export
    # ------------------------------------------------------------------
    @app.post("/api/mo/import")
    async def api_import_mo(files: list[UploadFile] = File(...)) -> dict[str, Any]:
        imported: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []
        for f in files:
            raw = await f.read()
            try:
                rec = store.import_mo_bytes(raw, filename=f.filename or "P151-IMPORT.mo", activate=True)
                imported.append(rec.model_dump())
            except MoFormatError as e:
                errors.append({"file": f.filename or "unknown", "error": str(e)})
        if imported:
            await _broadcast_state("mo_imported", {"count": len(imported)})
        return {"imported": imported, "errors": errors}

    @app.get("/api/presets/{preset_id}/export.mo")
    async def api_download_mo(preset_id: str) -> Response:
        rec = store.get_preset(preset_id)
        if not rec:
            raise HTTPException(status_code=404, detail="Preset not found")
        raw = encode_mo(rec.data.model_dump())
        filename = format_mooer_filename(rec.slot, rec.data.name)
        return Response(
            content=raw,
            media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.post("/api/presets/{preset_id}/export-to-disk")
    async def api_export_mo_to_disk(preset_id: str) -> dict[str, Any]:
        rec = store.get_preset(preset_id)
        if not rec:
            raise HTTPException(status_code=404, detail="Preset not found")
        out_path = file_adapter.export_preset(rec)
        return {"exported_path": str(out_path), "filename": out_path.name}

    # ------------------------------------------------------------------
    # Guitar Profiles, Output Profiles, User IRs & Settings
    # ------------------------------------------------------------------
    @app.post("/api/profiles/guitar")
    async def api_upsert_guitar(profile: GuitarProfile) -> dict[str, Any]:
        saved = store.upsert_guitar_profile(profile)
        await _broadcast_state("guitar_profile_updated")
        return saved.model_dump()

    @app.delete("/api/profiles/guitar/{profile_id}")
    async def api_delete_guitar(profile_id: str) -> dict[str, Any]:
        try:
            store.delete_guitar_profile(profile_id)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        await _broadcast_state("guitar_profile_deleted")
        return {"ok": True}

    @app.post("/api/profiles/output")
    async def api_upsert_output(profile: OutputProfile) -> dict[str, Any]:
        saved = store.upsert_output_profile(profile)
        await _broadcast_state("output_profile_updated")
        return saved.model_dump()

    @app.delete("/api/profiles/output/{profile_id}")
    async def api_delete_output(profile_id: str) -> dict[str, Any]:
        try:
            store.delete_output_profile(profile_id)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        await _broadcast_state("output_profile_deleted")
        return {"ok": True}

    @app.put("/api/user-irs/{slot}")
    async def api_update_user_ir(slot: int, body: dict[str, Any]) -> dict[str, Any]:
        if not 1 <= slot <= 10:
            raise HTTPException(status_code=400, detail="User IR slot must be 1..10")
        ir = UserIRSlot(
            slot=slot,
            name=body.get("name", ""),
            speaker=body.get("speaker", ""),
            mic=body.get("mic", ""),
            description=body.get("description", ""),
        )
        saved = store.update_user_ir(ir)
        await _broadcast_state("user_ir_updated", {"slot": slot})
        return saved.model_dump()

    @app.put("/api/user-amps/{slot}")
    async def api_update_user_amp(slot: int, body: dict[str, Any]) -> dict[str, Any]:
        if not 1 <= slot <= 10:
            raise HTTPException(status_code=400, detail="User AMP slot must be 1..10")
        amp = UserAmpSlot(
            slot=slot,
            name=body.get("name", ""),
            prototype=body.get("prototype", ""),
            gain_style=body.get("gain_style", ""),
            description=body.get("description", ""),
        )
        saved = store.update_user_amp(amp)
        await _broadcast_state("user_amp_updated", {"slot": slot})
        return saved.model_dump()

    @app.patch("/api/settings")
    async def api_update_settings(body: dict[str, Any]) -> dict[str, Any]:
        saved = store.update_settings(body)
        new_exp = Path(saved.export_dir)
        if not new_exp.is_absolute():
            new_exp = root / new_exp
        file_adapter.set_export_dir(new_exp)
        await _broadcast_state("settings_updated")
        return saved.model_dump()

    # ------------------------------------------------------------------
    # Local CLI AI Chat (Claude Code / Antigravity CLI)
    # ------------------------------------------------------------------
    @app.get("/api/chat/status")
    async def api_chat_status() -> dict[str, Any]:
        return await chat_manager.status()

    @app.get("/api/chat/sessions")
    async def api_chat_list_sessions() -> list[dict[str, Any]]:
        return chat_manager.store.list_sessions()

    @app.post("/api/chat/sessions")
    async def api_chat_create_session(body: dict[str, Any] | None = None) -> dict[str, Any]:
        data = body or {}
        provider = str(data.get("provider") or "claude").strip().lower()
        if provider not in chat_manager.providers:
            raise HTTPException(status_code=400, detail=f"Unknown provider: {provider}")
        model = str(data.get("model") or "default").strip() or "default"
        title = str(data.get("title") or "New Chat").strip() or "New Chat"
        return chat_manager.store.create_session(provider=provider, model=model, title=title)

    @app.get("/api/chat/sessions/{session_id}")
    async def api_chat_get_session(session_id: str) -> dict[str, Any]:
        session = chat_manager.store.get_session(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Chat session not found")
        session["running"] = chat_manager.is_running(session_id)
        return session

    @app.delete("/api/chat/sessions/{session_id}")
    async def api_chat_delete_session(session_id: str) -> dict[str, Any]:
        await chat_manager.stop_session(session_id)
        try:
            chat_manager.store.delete_session(session_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Chat session not found")
        return {"ok": True}

    @app.post("/api/chat/sessions/{session_id}/stop")
    async def api_chat_stop_session(session_id: str) -> dict[str, Any]:
        stopped = await chat_manager.stop_session(session_id)
        return {"ok": True, "stopped": stopped}

    @app.post("/api/chat/sessions/{session_id}/messages")
    async def api_chat_send_message(session_id: str, body: dict[str, Any], request: Request) -> StreamingResponse:
        content = str(body.get("content") or "").strip()
        if not content:
            raise HTTPException(status_code=400, detail="Message content is required")
        provider = str(body.get("provider") or "claude").strip().lower()
        if provider not in chat_manager.providers:
            raise HTTPException(status_code=400, detail=f"Unknown provider: {provider}")
        model = str(body.get("model") or "default").strip() or "default"
        if chat_manager.store.get_session(session_id) is None:
            raise HTTPException(status_code=404, detail="Chat session not found")
        if chat_manager.is_running(session_id):
            raise HTTPException(status_code=409, detail="A response is already streaming in this chat")

        host = request.url.hostname or ""
        port = request.url.port
        if host and host != "testserver" and port:
            req_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
            studio_url = f"{request.url.scheme}://{req_host}:{port}"
        else:
            studio_url = chat_manager.default_studio_url()

        async def _sse_gen():
            try:
                async for ev_name, payload in chat_manager.stream_message(
                    session_id=session_id,
                    user_text=content,
                    provider_id=provider,
                    model=model,
                    studio_url=studio_url,
                ):
                    yield f"event: {ev_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            except Exception as exc:
                err_payload = {"error": str(exc), "raw_log": str(exc)}
                yield f"event: error\ndata: {json.dumps(err_payload, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            _sse_gen(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.post("/api/internal/reload")
    async def api_internal_reload(body: dict[str, Any] | None = None) -> dict[str, Any]:
        store.reload()
        reason = (body or {}).get("reason", "mcp_sync")
        await _broadcast_state(reason, body or {})
        return {"ok": True}

    return app


def main() -> None:
    host = os.environ.get("AI_MOOER_HOST", "127.0.0.1")
    port = int(os.environ.get("AI_MOOER_PORT", "8765"))
    app = create_app()
    print(f"\n  AI-Mooer GE200 Studio running at http://{host}:{port}\n")
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
