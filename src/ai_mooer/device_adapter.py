"""Pluggable DeviceAdapter layer: Phase 1 (.mo file bridge) + Phase 2 (live USB HID driver)."""

from __future__ import annotations

import atexit
import copy
import logging
import os
import subprocess
import sys
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable

from .catalog import BLOCK_BY_ID
from .mo_codec import decode_mo, encode_mo, format_mooer_filename
from .models import DeviceStatus, PresetRecord
from .usb_protocol import (
    CMD_ACTIVE_SLOT,
    CMD_CURRENT_PRESET,
    CMD_IR_NAMES,
    CMD_MODULE_ONOFF,
    CMD_PRESET_DUMP,
    CMD_PRESET_LIST,
    CMD_PRESET_SYNC,
    CMD_PRESET_VOL,
    CMD_SAVE_PRESET,
    CMD_USER_AMP_NAMES,
    GE200_PID,
    GE200_VID,
    HID_REPORT_SIZE,
    OPCODE_TO_BLOCK,
    Ge200Frame,
    StreamFrameParser,
    apply_rx_block_update,
    chunk_hid_reports,
    cmd_handshake_probe,
    cmd_init_sync,
    cmd_push_full_preset,
    cmd_request_state,
    cmd_save_preset_to_slot,
    cmd_select_preset,
    cmd_set_block_live,
    cmd_set_ctrl_live,
    cmd_set_module_onoff,
    cmd_set_preset_vol,
    decode_rx_ir_names,
    decode_rx_preset_512,
    decode_rx_preset_dump,
    decode_rx_user_amp_names,
    parse_handshake_reply,
)

log = logging.getLogger("ai_mooer.usb")


class DeviceAdapter(ABC):
    @abstractmethod
    def status(self) -> DeviceStatus:
        ...

    @abstractmethod
    def export_preset(self, preset: PresetRecord) -> Path:
        ...

    @abstractmethod
    def import_mo_bytes(self, raw: bytes) -> dict:
        ...


class FileDeviceAdapter(DeviceAdapter):
    """Phase 1 adapter: writes verified V2.0.3 .mo files for 1-click import into Mooer Studio."""

    def __init__(self, export_dir: Path) -> None:
        self.export_dir = export_dir
        self.export_dir.mkdir(parents=True, exist_ok=True)

    def set_export_dir(self, export_dir: Path) -> None:
        self.export_dir = export_dir
        self.export_dir.mkdir(parents=True, exist_ok=True)

    def status(self) -> DeviceStatus:
        return DeviceStatus(
            adapter="FileDeviceAdapter",
            mode="file",
            connected=True,
            device_name="Mooer GE200 (.mo File Bridge)",
            firmware="V2.0.3",
            export_dir=str(self.export_dir),
            note="Presets auto-export as valid GE200 V2.0.3 .mo files. Connect USB Live to control hardware directly.",
        )

    def export_preset(self, preset: PresetRecord) -> Path:
        self.export_dir.mkdir(parents=True, exist_ok=True)
        raw = encode_mo(preset.data.model_dump())
        filename = format_mooer_filename(preset.slot, preset.data.name)
        out_path = self.export_dir / filename
        out_path.write_bytes(raw)
        return out_path

    def import_mo_bytes(self, raw: bytes) -> dict:
        return decode_mo(raw)


class UsbHidDeviceAdapter(DeviceAdapter):
    """Phase 2 live USB HID driver for Mooer GE200 (VID=0x0483, PID=0x5703)."""

    def __init__(
        self,
        fallback: FileDeviceAdapter,
        on_hardware_event: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.fallback = fallback
        self.on_hardware_event = on_hardware_event
        self._lock = threading.RLock()
        self._dev: Any = None
        self._connected = False
        self._want_connected = False
        self._live_sync = True
        self._auto_audition = False
        self._follow_hardware = True
        self._firmware = "V2.0.3"
        self._serial = ""
        self._last_error = ""
        self._stop_evt = threading.Event()
        self._rx_thread: threading.Thread | None = None
        self._monitor_stop_evt = threading.Event()
        self._monitor_thread: threading.Thread | None = None
        self._last_detected_paths: tuple[str, ...] = ()
        self._stalled_path: str | None = None
        self._path_fail_counts: dict[str, int] = {}
        self._caffeinate_proc: subprocess.Popen | None = None
        self._win_keep_awake = False
        self._parser = StreamFrameParser()
        self._last_tx_mono: float = 0.0
        self._last_select_slot_mono: float = 0.0
        self._pending_host_select_slot: int | None = None
        self._initial_sync_done: bool = False
        self.pushed_preset_id: str | None = None

        # Cached state pulled from hardware
        self.hw_active_slot: int | None = None
        self.hw_active_preset: dict[str, Any] | None = None
        self.hw_ir_names: list[dict[str, Any]] = []
        self.hw_user_amp_names: list[dict[str, Any]] = []
        self.hw_preset_names: dict[int, str] = {}
        self.hw_presets_cache: dict[int, dict[str, Any]] = {}
        self._rx_log: list[str] = []
        self._preset_rx_event = threading.Event()
        self._slot_rx_event = threading.Event()
        self._sync_complete_event = threading.Event()
        self._ir_rx_event = threading.Event()
        self._amp_names_rx_event = threading.Event()
        atexit.register(self.shutdown)

    def start_monitor(self) -> None:
        """Start background USB hotplug & wake-from-sleep auto-reconnect watcher."""
        if self._monitor_thread and self._monitor_thread.is_alive():
            return
        self._monitor_stop_evt.clear()
        self._last_detected_paths = tuple(d["path"] for d in self.probe_usb_devices())
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop, name="ge200-usb-monitor", daemon=True
        )
        self._monitor_thread.start()

    def shutdown(self) -> None:
        """Stop monitor thread and cleanly release any open HID handle."""
        self._monitor_stop_evt.set()
        self.disconnect(user_initiated=True)
        mon = self._monitor_thread
        if mon and mon.is_alive() and threading.current_thread() != mon:
            mon.join(timeout=1.5)
        self._monitor_thread = None

    @staticmethod
    def probe_usb_devices() -> list[dict[str, Any]]:
        """Non-intrusively list connected Mooer GE200 USB HID devices."""
        try:
            import hid  # type: ignore

            found = hid.enumerate(GE200_VID, GE200_PID)
            return [
                {
                    "path": d["path"].decode("utf-8", errors="ignore") if isinstance(d.get("path"), bytes) else str(d.get("path", "")),
                    "vendor_id": d.get("vendor_id"),
                    "product_id": d.get("product_id"),
                    "release_number": d.get("release_number"),
                    "manufacturer": d.get("manufacturer_string", ""),
                    "product": d.get("product_string", ""),
                    "serial": d.get("serial_number", ""),
                    "interface_number": d.get("interface_number"),
                }
                for d in found
            ]
        except Exception as exc:
            log.debug("HID enumerate failed: %s", exc)
            return []

    @property
    def is_connected(self) -> bool:
        return self._connected and self._dev is not None

    @property
    def live_sync(self) -> bool:
        return self._live_sync

    @live_sync.setter
    def live_sync(self, val: bool) -> None:
        self._live_sync = bool(val)

    @property
    def auto_audition(self) -> bool:
        return self._auto_audition

    @auto_audition.setter
    def auto_audition(self, val: bool) -> None:
        self._auto_audition = bool(val)

    @property
    def follow_hardware(self) -> bool:
        return self._follow_hardware

    @follow_hardware.setter
    def follow_hardware(self, val: bool) -> None:
        self._follow_hardware = bool(val)

    def update_hw_active_cache(self, preset_data: dict[str, Any], preset_id: str | None = None) -> None:
        """Keep cached live RAM preset aligned with edits pushed from Studio UI."""
        with self._lock:
            self.hw_active_preset = copy.deepcopy(preset_data)
            if preset_id is not None:
                self.pushed_preset_id = preset_id

    def status(self) -> DeviceStatus:
        detected = self.probe_usb_devices()
        if self.is_connected:
            slot_info = f" • HW Slot P{self.hw_active_slot:03d}" if self.hw_active_slot else ""
            return DeviceStatus(
                adapter="UsbHidDeviceAdapter",
                mode="usb_hid",
                connected=True,
                device_name=f"Mooer GE200 Live USB ({self._serial or 'HID'}){slot_info}",
                firmware=self._firmware,
                export_dir=str(self.fallback.export_dir),
                note=f"Live USB HID connected (Auto-Sync: {'ON' if self._live_sync else 'OFF'}). Close Mooer Studio while using USB Live.",
            )
        if detected:
            note = self._last_error or "GE200 detected on USB! Close Mooer Studio and click 'Connect USB' for real-time live control."
            return DeviceStatus(
                adapter="UsbHidDeviceAdapter",
                mode="file",
                connected=False,
                device_name="Mooer GE200 Detected (Click Connect USB)",
                firmware=self._firmware,
                export_dir=str(self.fallback.export_dir),
                note=note,
            )
        return DeviceStatus(
            adapter="FileDeviceAdapter",
            mode="file",
            connected=False,
            device_name="Mooer GE200 (.mo Bridge — USB Not Connected)",
            firmware="V2.0.3",
            export_dir=str(self.fallback.export_dir),
            note=self._last_error or "Connect Mooer GE200 via USB (and close Mooer Studio) for live control, or export .mo files.",
        )

    def usb_details(self) -> dict[str, Any]:
        active_name = ""
        if self.hw_active_slot and self.hw_active_slot in self.hw_preset_names:
            active_name = self.hw_preset_names[self.hw_active_slot]
        elif self.hw_active_preset:
            active_name = str(self.hw_active_preset.get("name", ""))
        return {
            "connected": self.is_connected,
            "reconnecting": bool(self._want_connected and not self.is_connected and not self._stalled_path),
            "needs_replug": bool(self._stalled_path is not None and not self.is_connected),
            "keep_awake": bool(
                self._win_keep_awake or (self._caffeinate_proc is not None and self._caffeinate_proc.poll() is None)
            ),
            "live_sync": self._live_sync,
            "auto_audition": self._auto_audition,
            "follow_hardware": self._follow_hardware,
            "firmware": self._firmware,
            "serial": self._serial,
            "hw_active_slot": self.hw_active_slot,
            "hw_active_name": active_name,
            "hw_cached_count": len(self.hw_presets_cache),
            "hw_slots": [
                {"slot": s, "name": self.hw_preset_names[s]}
                for s in sorted(self.hw_preset_names.keys())
            ],
            "hw_ir_names": self.hw_ir_names,
            "hw_user_amp_names": self.hw_user_amp_names,
            "detected_devices": self.probe_usb_devices(),
            "rx_log": list(self._rx_log[-15:]),
            "last_error": self._last_error,
        }

    def _start_keep_awake(self) -> None:
        """Prevent host idle sleep while actively connected to GE200 USB."""
        if sys.platform == "darwin":
            if self._caffeinate_proc is not None and self._caffeinate_proc.poll() is None:
                return
            if os.path.exists("/usr/bin/caffeinate"):
                try:
                    self._caffeinate_proc = subprocess.Popen(
                        ["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                except Exception as exc:
                    log.debug("Could not start caffeinate: %s", exc)
        elif sys.platform == "win32":
            try:
                import ctypes

                ES_CONTINUOUS = 0x80000000
                ES_SYSTEM_REQUIRED = 0x00000001
                ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
                self._win_keep_awake = True
            except Exception as exc:
                log.debug("Could not set Windows execution state: %s", exc)

    def _stop_keep_awake(self) -> None:
        if self._win_keep_awake and sys.platform == "win32":
            self._win_keep_awake = False
            try:
                import ctypes

                ES_CONTINUOUS = 0x80000000
                ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
            except Exception as exc:
                log.debug("Could not clear Windows execution state: %s", exc)
        proc = self._caffeinate_proc
        self._caffeinate_proc = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def connect(self) -> dict[str, Any]:
        """Open the GE200 USB HID interface, run handshake, and start background RX loop."""
        with self._lock:
            if self.is_connected:
                return self.usb_details()
            # Ensure any stale handle from a prior sleep/error is completely closed first
            self._close_handle_locked()
            try:
                import hid  # type: ignore
            except ImportError as exc:
                self._last_error = "hidapi not installed. Run `uv sync`."
                raise RuntimeError(self._last_error) from exc

            devs = hid.enumerate(GE200_VID, GE200_PID)
            if not devs:
                self._stalled_path = None
                self._last_error = "No Mooer GE200 found on USB. Check cable/power."
                raise RuntimeError(self._last_error)

            target = next((d for d in devs if d.get("interface_number") == 3), devs[0])
            target_path_str = (
                target["path"].decode("utf-8", errors="ignore")
                if isinstance(target.get("path"), bytes)
                else str(target.get("path", ""))
            )
            dev = hid.device()
            try:
                dev.open_path(target["path"])
                dev.set_nonblocking(False)
            except Exception as exc:
                if sys.platform == "darwin":
                    hint = "Make sure Mooer Studio is completely quit (Cmd+Q) and macOS Input Monitoring allows terminal/Python."
                else:
                    hint = "Make sure Mooer Studio is completely closed and no other app is holding the GE200 HID interface."
                self._last_error = f"Could not open GE200 USB HID ({exc}). {hint}"
                raise RuntimeError(self._last_error) from exc

            self._dev = dev
            self._serial = target.get("serial_number", "")
            self._connected = True
            self._want_connected = True
            self._last_error = ""
            self._parser = StreamFrameParser()
            self._last_tx_mono = 0.0
            self._last_select_slot_mono = 0.0
            self._pending_host_select_slot = None
            self._initial_sync_done = False
            self.pushed_preset_id = None
            self.hw_active_slot = None
            self.hw_active_preset = None
            self.hw_ir_names = []
            self.hw_user_amp_names = []
            self.hw_presets_cache.clear()
            self.hw_preset_names.clear()
            self._rx_log.clear()
            self._stop_evt.clear()
            self._preset_rx_event.clear()
            self._slot_rx_event.clear()
            self._sync_complete_event.clear()
            self._ir_rx_event.clear()
            self._amp_names_rx_event.clear()

            # Start background RX reader before sending handshake
            self._rx_thread = threading.Thread(target=self._rx_loop, name="ge200-hid-rx", daemon=True)
            self._rx_thread.start()

            # Step 1: Send 64-byte zero handshake probe
            try:
                self._write_raw_report(cmd_handshake_probe(include_report_id=True))
                time.sleep(0.08)
                # Step 2: Send 0x84 init sync + 0xE0 request state
                self._send_frame(cmd_init_sync())
                time.sleep(0.06)
                self._send_frame(cmd_request_state())
            except Exception as exc:
                hid_err = ""
                try:
                    hid_err = str(dev.error() or "")
                except Exception:
                    pass
                self.disconnect(user_initiated=False)
                if "0xE00002D6" in hid_err or "Timeout" in hid_err or "HID write failed" in str(exc):
                    fails = self._path_fail_counts.get(target_path_str, 0) + 1
                    self._path_fail_counts[target_path_str] = fails
                    if fails >= 2:
                        self._stalled_path = target_path_str
                    self._last_error = (
                        "GE200 USB HID endpoint froze during system sleep (GE200 9V STM32 firmware quirk). "
                        "Power-cycle the GE200 (unplug/replug 9V power) — AI-Mooer will reconnect automatically once it boots."
                    )
                else:
                    self._last_error = f"Handshake failed: {hid_err or exc}"
                raise RuntimeError(self._last_error) from exc

            self._stalled_path = None
            self._path_fail_counts.clear()
            self._start_keep_awake()
            # Wait briefly for initial active slot and start of 200-preset sync
            self._slot_rx_event.wait(timeout=1.2)
            self._sync_complete_event.wait(timeout=1.8)
            return self.usb_details()

    def _close_handle_locked(self) -> None:
        dev = self._dev
        self._dev = None
        if dev is not None:
            try:
                dev.close()
            except Exception:
                pass

    def disconnect(self, user_initiated: bool = True) -> None:
        if user_initiated:
            self._want_connected = False
            self._stalled_path = None
            self._path_fail_counts.clear()
        self._stop_evt.set()
        self._connected = False
        self._stop_keep_awake()
        rx_thread = self._rx_thread
        if rx_thread and rx_thread.is_alive() and threading.current_thread() != rx_thread:
            rx_thread.join(timeout=1.0)
        self._rx_thread = None
        with self._lock:
            self._close_handle_locked()

    def _write_raw_report(self, report: bytes) -> None:
        with self._lock:
            if not self._dev:
                raise RuntimeError("GE200 USB not connected")
            written = self._dev.write(report)
            if written < 0:
                self._connected = False
                self._last_error = "HID write interrupted — auto-reconnecting…"
                self._stop_evt.set()
                if self.on_hardware_event:
                    self.on_hardware_event(
                        "usb_disconnected",
                        {"error": self._last_error, "reconnecting": self._want_connected},
                    )
                raise RuntimeError("HID write failed (device disconnected or system woke from sleep)")

    def _send_frame(self, frame: bytes, inter_chunk_delay: float = 0.004) -> None:
        reports = chunk_hid_reports(frame, include_report_id=True)
        for rep in reports:
            self._write_raw_report(rep)
            if len(reports) > 1:
                time.sleep(inter_chunk_delay)

    @staticmethod
    def _detect_sleep_gap(prev_wall: float, prev_mono: float, now_wall: float, now_mono: float, threshold: float = 3.0) -> bool:
        """Detect macOS sleep/wake: wall clock advances much faster than monotonic clock across sleep."""
        wall_dt = now_wall - prev_wall
        mono_dt = now_mono - prev_mono
        return (wall_dt - mono_dt) > threshold or wall_dt > max(10.0, threshold * 3)

    def _rx_loop(self) -> None:
        last_wall = time.time()
        last_mono = time.monotonic()
        disconnect_reason = ""
        try:
            while not self._stop_evt.is_set():
                now_wall = time.time()
                now_mono = time.monotonic()
                if self._detect_sleep_gap(last_wall, last_mono, now_wall, now_mono):
                    disconnect_reason = "System woke from sleep — refreshing USB HID connection…"
                    log.info(disconnect_reason)
                    break
                last_wall = now_wall
                last_mono = now_mono

                dev = self._dev
                if dev is None:
                    break
                try:
                    raw = dev.read(HID_REPORT_SIZE, timeout_ms=40)
                except Exception as exc:
                    if not self._stop_evt.is_set():
                        disconnect_reason = f"USB disconnected: {exc}"
                        log.warning(disconnect_reason)
                    break

                if not raw:
                    continue

                report_bytes = bytes(raw)
                banner = parse_handshake_reply(report_bytes)
                if banner:
                    self._firmware = f"V{banner['firmware']}"
                    continue

                frames = self._parser.feed_hid_report(report_bytes)
                for frame in frames:
                    self._handle_rx_frame(frame)
        finally:
            # Always release stale macOS IOHIDDeviceRef immediately on exit (sleep/unplug/error)
            was_unplanned = not self._stop_evt.is_set() or bool(disconnect_reason)
            self._connected = False
            self._stop_keep_awake()
            with self._lock:
                self._close_handle_locked()
            if was_unplanned and disconnect_reason:
                self._last_error = disconnect_reason
                if self.on_hardware_event:
                    self.on_hardware_event(
                        "usb_disconnected",
                        {"error": disconnect_reason, "reconnecting": self._want_connected},
                    )

    def _monitor_loop(self) -> None:
        """Watch USB hotplug and automatically reconnect GE200 after Mac wake or 9V power reboot."""
        backoff = 3.0
        while not self._monitor_stop_evt.wait(timeout=1.2):
            if self.is_connected:
                backoff = 3.0
                continue

            detected = self.probe_usb_devices()
            paths = tuple(d["path"] for d in detected)

            # Clear stalled marker & fail counts as soon as the GE200 powers off or gets a fresh DevSrvsID
            if self._stalled_path is not None and self._stalled_path not in paths:
                self._stalled_path = None
                self._path_fail_counts.clear()
                backoff = 3.0  # Give GE200 ~3s to finish DSP boot after USB enumerates
                if self.on_hardware_event:
                    self.on_hardware_event("usb_hotplug", {"detected": len(paths) > 0})

            if self._want_connected and detected:
                # If this exact DevSrvsID already failed twice with I/O Timeout, wait passively for 9V reboot
                if self._stalled_path is not None and paths == (self._stalled_path,):
                    continue
                if self._monitor_stop_evt.wait(timeout=backoff):
                    break
                if not self._want_connected or self.is_connected:
                    continue
                try:
                    details = self.connect()
                    backoff = 3.0
                    self._last_detected_paths = tuple(d["path"] for d in details.get("detected_devices", []))
                    log.info("Auto-reconnected to Mooer GE200 after wake/reboot!")
                    if self.on_hardware_event:
                        self.on_hardware_event("usb_reconnected", {"slot": self.hw_active_slot})
                except Exception as exc:
                    backoff = 3.0
                    log.debug("Auto-reconnect attempt failed: %s", exc)
                    if self._stalled_path and self.on_hardware_event:
                        self.on_hardware_event(
                            "usb_needs_replug",
                            {"error": self._last_error},
                        )
                continue

            # Hotplug detection while idle: notify browser immediately when GE200 is plugged/unplugged
            if paths != self._last_detected_paths:
                self._last_detected_paths = paths
                if self.on_hardware_event:
                    self.on_hardware_event("usb_hotplug", {"detected": len(paths) > 0})

    def _log_rx(self, entry: str) -> None:
        self._rx_log.append(entry)
        if len(self._rx_log) > 40:
            self._rx_log.pop(0)

    def _handle_rx_frame(self, frame: Ge200Frame) -> None:
        op = frame.opcode
        if op in (CMD_PRESET_SYNC, CMD_PRESET_DUMP) and len(frame.payload) >= 513:
            try:
                slot, decoded = decode_rx_preset_dump(frame.payload)
                if 1 <= slot <= 200:
                    self.hw_presets_cache[slot] = decoded
                    self.hw_preset_names[slot] = decoded["name"]
                    if self.hw_active_slot == slot:
                        self.hw_active_preset = copy.deepcopy(decoded)
                        self._preset_rx_event.set()
                    count = len(self.hw_presets_cache)
                    if slot == 200 or count >= 200:
                        self._sync_complete_event.set()
                        self._log_rx(f"0x{op:02x} sync complete ({count}/200)")
                        if self.on_hardware_event:
                            self.on_hardware_event("hw_presets_synced", {"count": count})
                    elif count % 40 == 0:
                        if self.on_hardware_event:
                            self.on_hardware_event("hw_presets_progress", {"count": count})
            except Exception as exc:
                log.warning("Failed to decode RX 0x%02x preset dump: %s", op, exc)
        elif op == CMD_ACTIVE_SLOT and len(frame.payload) >= 1:
            slot = int(frame.payload[0]) + 1
            if 1 <= slot <= 200:
                prev_slot = self.hw_active_slot
                is_host_select = (
                    self._pending_host_select_slot == slot
                    and (time.monotonic() - self._last_select_slot_mono) < 1.5
                )
                user_action = (prev_slot is not None or self._initial_sync_done) and not is_host_select
                if is_host_select:
                    self._pending_host_select_slot = None
                self.pushed_preset_id = None
                self.hw_active_slot = slot
                self._slot_rx_event.set()
                if slot in self.hw_presets_cache:
                    self.hw_active_preset = copy.deepcopy(self.hw_presets_cache[slot])
                    self._preset_rx_event.set()
                else:
                    # Do NOT keep previous slot's stale preset/name while waiting for cache
                    self.hw_active_preset = None
                name = self.hw_preset_names.get(slot, "")
                self._log_rx(f"0xA6 active_slot=P{slot:03d} ({name})")
                if self.on_hardware_event:
                    self.on_hardware_event(
                        "hw_slot_changed",
                        {
                            "slot": slot,
                            "name": name,
                            "user_action": user_action,
                            "preset": copy.deepcopy(self.hw_active_preset) if self.hw_active_preset else None,
                        },
                    )
        elif op == CMD_CURRENT_PRESET and len(frame.payload) >= 512:
            try:
                decoded = decode_rx_preset_512(frame.payload)
                was_ready = self._initial_sync_done
                self._initial_sync_done = True
                is_host_select = (
                    self._pending_host_select_slot == self.hw_active_slot
                    and (time.monotonic() - self._last_select_slot_mono) < 1.5
                )
                self._log_rx(f"0x86 current_preset={decoded['name']!r} (slot={self.hw_active_slot})")
                self.hw_active_preset = decoded
                if self.hw_active_slot and self.hw_active_slot not in self.hw_presets_cache:
                    self.hw_presets_cache[self.hw_active_slot] = copy.deepcopy(decoded)
                    self.hw_preset_names[self.hw_active_slot] = decoded["name"]
                self._preset_rx_event.set()
                if self.on_hardware_event:
                    self.on_hardware_event(
                        "hw_preset_received",
                        {
                            "slot": self.hw_active_slot,
                            "name": decoded["name"],
                            "user_action": was_ready and not is_host_select,
                            "preset": copy.deepcopy(decoded),
                        },
                    )
            except Exception as exc:
                log.warning("Failed to decode RX 0x86 preset: %s", exc)
        elif op == CMD_IR_NAMES and len(frame.payload) >= 10:
            try:
                self.hw_ir_names = decode_rx_ir_names(frame.payload)
                self._ir_rx_event.set()
                self._log_rx("0x85 ir_names")
                if self.on_hardware_event:
                    self.on_hardware_event("hw_ir_names", {"ir_names": self.hw_ir_names})
            except Exception as exc:
                log.warning("Failed to decode RX 0x85 IR names: %s", exc)
        elif op == CMD_USER_AMP_NAMES and len(frame.payload) >= 10:
            try:
                self.hw_user_amp_names = decode_rx_user_amp_names(frame.payload)
                self._amp_names_rx_event.set()
                self._log_rx("0xe3 user_amp_names")
                if self.on_hardware_event:
                    self.on_hardware_event("hw_user_amp_names", {"user_amp_names": self.hw_user_amp_names})
            except Exception as exc:
                log.warning("Failed to decode RX 0xE3 User AMP names: %s", exc)
        elif op in OPCODE_TO_BLOCK or op == CMD_MODULE_ONOFF:
            if self.hw_active_preset is not None:
                # Ignore firmware TX echoes (e.g. GE200 auto-linked CAB 0x94 after Studio sends AMP 0x93)
                if (time.monotonic() - self._last_tx_mono) < 0.30:
                    self._log_rx(f"0x{op:02x} tx_echo_ignored")
                    return
                before = copy.deepcopy(self.hw_active_preset)
                changed = apply_rx_block_update(self.hw_active_preset, op, frame.payload)
                block_key = OPCODE_TO_BLOCK.get(op)
                if block_key is None and op == CMD_MODULE_ONOFF and len(frame.payload) >= 1:
                    bdef = BLOCK_BY_ID.get(int(frame.payload[0]))
                    block_key = bdef.key if bdef else None
                self._log_rx(f"0x{op:02x} hw_edit:{block_key or '?'}")
                if changed and self.hw_active_preset != before and self.on_hardware_event:
                    self.on_hardware_event(
                        "hw_live_edit",
                        {
                            "slot": self.hw_active_slot,
                            "block": block_key,
                            "preset": copy.deepcopy(self.hw_active_preset),
                        },
                    )
        elif op == CMD_SAVE_PRESET and len(frame.payload) >= 1:
            self._log_rx(f"0xA8 save_ack ({len(frame.payload)}B)")
        elif op == CMD_PRESET_LIST and len(frame.payload) >= 2:
            self._log_rx(f"0xE1 list ({len(frame.payload)}B)")
        else:
            self._log_rx(f"0x{op:02x} ({len(frame.payload)}B)")

    # ------------------------------------------------------------------
    # Live Hardware Control Methods
    # ------------------------------------------------------------------
    def get_hw_bank_snapshot(self) -> list[tuple[int, dict[str, Any]]]:
        """Return a thread-safe sorted snapshot of all cached hardware slots `[(slot, preset_data), ...]`."""
        with self._lock:
            return [
                (slot, copy.deepcopy(self.hw_presets_cache[slot]))
                for slot in sorted(self.hw_presets_cache.keys())
            ]

    def get_hw_cached_preset(self, slot: int) -> dict[str, Any] | None:
        """Return a deep copy of a single cached hardware slot 1..200, or None if not synced."""
        with self._lock:
            data = self.hw_presets_cache.get(int(slot))
            return copy.deepcopy(data) if data is not None else None

    def pull_active_preset(self, timeout: float = 2.0) -> tuple[int, dict[str, Any]]:
        """Return the real active (slot, preset_data) currently loaded on the physical GE200."""
        if not self.is_connected:
            raise RuntimeError("GE200 USB is not connected")

        # Wait briefly if initial 0xA5 sync is still finishing
        if self.hw_active_slot is None:
            self._slot_rx_event.wait(timeout=1.0)

        slot = self.hw_active_slot or 151

        # If we already have the exact active preset in memory (from 0xA5/0xA6 + live 0x90..0x99 edits),
        # return it immediately without re-sending 0xE0 (which Mooer Studio only sends once at startup!).
        if self.hw_active_preset is not None:
            # Verify name matches the active slot cache if present (protects against stale 0x86 mismatch)
            cached = self.hw_presets_cache.get(slot)
            if cached is None or self.hw_active_preset.get("name") == cached.get("name"):
                return slot, copy.deepcopy(self.hw_active_preset)
            return slot, copy.deepcopy(cached)

        if slot in self.hw_presets_cache:
            self.hw_active_preset = copy.deepcopy(self.hw_presets_cache[slot])
            return slot, copy.deepcopy(self.hw_active_preset)

        # Fallback: wait for initial 0xA5 sync or request via 0xE0
        self._preset_rx_event.clear()
        self._send_frame(cmd_request_state())
        self._preset_rx_event.wait(timeout=timeout)
        slot = self.hw_active_slot or slot
        if slot in self.hw_presets_cache:
            return slot, copy.deepcopy(self.hw_presets_cache[slot])
        if self.hw_active_preset is not None:
            return slot, copy.deepcopy(self.hw_active_preset)
        raise TimeoutError("Timed out waiting for GE200 active preset response")

    def select_hardware_slot(self, slot_1_to_200: int) -> dict[str, Any]:
        """Switch physical GE200 to preset slot 1..200 and read its state."""
        if not self.is_connected:
            raise RuntimeError("GE200 USB is not connected")
        slot = max(1, min(200, int(slot_1_to_200)))
        self._preset_rx_event.clear()
        self._pending_host_select_slot = slot
        self._last_select_slot_mono = time.monotonic()
        self.pushed_preset_id = None
        self._send_frame(cmd_select_preset(slot))
        self.hw_active_slot = slot
        got_live = self._preset_rx_event.wait(timeout=0.7)
        if not got_live and slot in self.hw_presets_cache:
            self.hw_active_preset = copy.deepcopy(self.hw_presets_cache[slot])
        return {"slot": slot, "preset": copy.deepcopy(self.hw_active_preset) if self.hw_active_preset else None}

    def sync_block_live(self, preset_data: dict[str, Any], block_key: str) -> None:
        """Send a single-packet RAM-only live update for one block (`0x90..0x99`)."""
        if not self.is_connected:
            return
        self._last_tx_mono = time.monotonic()
        self._send_frame(cmd_set_block_live(preset_data, block_key))
        self.update_hw_active_cache(preset_data)

    def sync_module_toggle_live(self, block_key: str, enabled: bool) -> None:
        """Send a single-packet live module ON/OFF toggle (`0x82`)."""
        if not self.is_connected:
            return
        self._last_tx_mono = time.monotonic()
        self._send_frame(cmd_set_module_onoff(block_key, enabled))

    def sync_preset_vol_live(self, vol: int) -> None:
        """Send live preset volume (`0x89`)."""
        if not self.is_connected:
            return
        self._last_tx_mono = time.monotonic()
        self._send_frame(cmd_set_preset_vol(vol))

    def sync_preset_live(self, preset_data: dict[str, Any], full_push: bool = False) -> None:
        """Push preset to GE200 live sound engine.

        When full_push=False (default safe audition), sends RAM-only block/CTRL packets
        without touching GE200 flash memory.
        When full_push=True, sends atomic 512-byte 0x83 preset payload.
        """
        if not self.is_connected:
            raise RuntimeError("GE200 USB is not connected")
        self._last_tx_mono = time.monotonic()
        if full_push:
            self._send_frame(cmd_push_full_preset(preset_data), inter_chunk_delay=0.005)
            self.update_hw_active_cache(preset_data)
            return

        # Safe RAM-only full sync (all 9 blocks + CTRL; note: 0x89 is NOT preset_vol, use full_push=True for vol/chain)
        for key in ("fx", "ds", "amp", "cab", "ns", "eq", "mod", "delay", "reverb"):
            self._send_frame(cmd_set_block_live(preset_data, key))
            time.sleep(0.01)
        self._send_frame(cmd_set_ctrl_live(preset_data))
        self.update_hw_active_cache(preset_data)

    def save_preset_to_hardware(self, preset: PresetRecord, slot_override: int | None = None) -> dict[str, Any]:
        """Explicitly upload full 512-byte preset and commit it to GE200 flash slot 1..200."""
        if not self.is_connected:
            raise RuntimeError("GE200 USB is not connected")
        target_slot = max(1, min(200, int(slot_override if slot_override is not None else preset.slot)))
        self._last_tx_mono = time.monotonic()
        self._pending_host_select_slot = target_slot
        self._last_select_slot_mono = time.monotonic()
        # 1. Select target slot on hardware
        self._send_frame(cmd_select_preset(target_slot))
        time.sleep(0.08)
        # 2. Push full 512-byte preset payload (chain + all 9 blocks + EQ freqs + Delay A/B + EXP + CTRL)
        self._send_frame(cmd_push_full_preset(preset.data.model_dump()), inter_chunk_delay=0.005)
        time.sleep(0.08)
        # 3. Commit to flash with preset name
        self._send_frame(cmd_save_preset_to_slot(target_slot, preset.data.name))
        time.sleep(0.06)
        self.hw_active_slot = target_slot
        saved_copy = copy.deepcopy(preset.data.model_dump())
        self.hw_presets_cache[target_slot] = saved_copy
        self.hw_preset_names[target_slot] = preset.data.name
        self.hw_active_preset = copy.deepcopy(saved_copy)
        return {"saved_slot": target_slot, "name": preset.data.name}

    # ------------------------------------------------------------------
    # FileDeviceAdapter pass-throughs
    # ------------------------------------------------------------------
    def export_preset(self, preset: PresetRecord) -> Path:
        return self.fallback.export_preset(preset)

    def import_mo_bytes(self, raw: bytes) -> dict:
        return self.fallback.import_mo_bytes(raw)
