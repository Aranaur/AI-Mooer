"""FastAPI REST + WebSocket live-sync server for AI-Mooer Studio (Phase 1 .mo + Phase 2 Live USB HID)."""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, File, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from .catalog import export_catalog_dict, search_catalog
from .device_adapter import FileDeviceAdapter, UsbHidDeviceAdapter
from .mo_codec import MoFormatError, encode_mo, format_mooer_filename
from .models import GuitarProfile, OutputProfile, UserAmpSlot, UserIRSlot
from .storage import LibraryStore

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

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        loop_holder["loop"] = asyncio.get_running_loop()
        usb_adapter.start_monitor()
        yield
        for task in debounce_tasks.values():
            if task and not task.done():
                task.cancel()
        store.flush_to_disk()
        usb_adapter.shutdown()

    app = FastAPI(title="AI-Mooer GE200 Studio", version="0.2.0", lifespan=lifespan)
    app.state.store = store
    app.state.file_adapter = file_adapter
    app.state.adapter = usb_adapter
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
