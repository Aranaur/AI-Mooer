/* AI-Mooer GE200 Studio — Interactive Dark Studio Frontend (ESM, Zero-Build) */

import { initChat } from "./chat.js";
import {
  getGearVisual,
  renderCabStageConeSvg,
  renderGearSvg,
  renderKnobSvg,
  renderMicSvg,
  renderTubeSvg,
} from "./gear-visuals.js";

const state = {
  catalog: null,
  presets: [],
  activePresetId: null,
  selectedBlock: "amp",
  guitarProfiles: [],
  outputProfiles: [],
  userIRs: [],
  userAmps: [],
  settings: {},
  history: { undo: 0, redo: 0 },
  ab: { A: false, B: false },
  device: null,
  usb: null,
  searchQuery: "",
  selectMode: false,
  selectedIds: new Set(),
  dragSourceKey: null,
  tapTimestamps: [],
  hwBank: {
    slots: [],
    syncedCount: 0,
    usedCount: 0,
    emptyCount: 0,
    query: "",
    filter: "all",
    selectedSlots: new Set(),
  },
};

let ws = null;
let patchDebounceTimer = null;
let chatController = null;
let pendingPatchNeedsUndo = false;
let isDraggingKnob = false;
let pendingServerState = null;
let hwPulseTimer = null;
let wheelSessionTimer = null;
let wheelSessionActive = false;
let modelPickerOpen = false;
let modelPickerHighlightIdx = 0;
let modelPickerFiltered = [];

// ---------------------------------------------------------------------------
// API Helpers
// ---------------------------------------------------------------------------
async function api(path, options = {}) {
  const opts = { ...options };
  if (opts.body && !(opts.body instanceof FormData)) {
    opts.headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
    opts.body = JSON.stringify(opts.body);
  }
  const resp = await fetch(path, opts);
  if (!resp.ok) {
    const errText = await resp.text();
    throw new Error(errText || resp.statusText);
  }
  return resp.json();
}

function toast(msg) {
  const wrap = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = msg;
  wrap.appendChild(el);
  setTimeout(() => el.remove(), 3000);
}

function activePreset() {
  return state.presets.find((p) => p.id === state.activePresetId) || state.presets[0] || null;
}

function getBlockDef(key) {
  return state.catalog?.blocks.find((b) => b.key === key);
}

function getModelDef(blockKey, modelId) {
  const list = state.catalog?.models[blockKey] || [];
  return list.find((m) => m.id === Number(modelId)) || list[0] || null;
}

function getUserIR(slot) {
  return state.userIRs.find((u) => u.slot === slot) || { slot, name: "", speaker: "", mic: "", description: "" };
}

function getUserAmp(slot) {
  return state.userAmps.find((u) => u.slot === slot) || { slot, name: "", prototype: "", gain_style: "", description: "" };
}

function getGearCtx(blockKey, modelId) {
  const id = Number(modelId) || 1;
  if (blockKey === "amp" && id >= 56) return { userAmp: getUserAmp(id - 55) };
  if (blockKey === "cab" && id >= 27) return { userIr: getUserIR(id - 26) };
  return {};
}

function pulseHwBadge() {
  const badge = document.getElementById("usb-live-badge");
  if (!badge) return;
  badge.classList.add("hw-pulse");
  clearTimeout(hwPulseTimer);
  hwPulseTimer = setTimeout(() => badge.classList.remove("hw-pulse"), 450);
}

function applyServerState(payload) {
  if (isDraggingKnob) {
    pendingServerState = payload;
    return;
  }
  state.presets = payload.presets || [];
  state.activePresetId = payload.active_preset_id || (state.presets[0]?.id ?? null);
  state.guitarProfiles = payload.guitar_profiles || [];
  state.outputProfiles = payload.output_profiles || [];
  state.userIRs = payload.user_irs || [];
  state.userAmps = payload.user_amps || [];
  state.settings = payload.settings || {};
  state.history = payload.history || { undo: 0, redo: 0 };
  state.ab = payload.ab || { A: false, B: false };
  state.device = payload.device || null;
  state.usb = payload.usb || null;

  if (payload.reason === "hw_live_edit") {
    if (payload.meta?.block && getBlockDef(payload.meta.block)) {
      state.selectedBlock = payload.meta.block;
    }
    renderAll();
    pulseHwBadge();
    return;
  }

  if (payload.reason === "hw_slot_followed" && payload.meta?.slot) {
    const slotStr = `P${String(payload.meta.slot).padStart(3, "0")}`;
    const name = payload.meta.name ? `: ${payload.meta.name}` : "";
    toast(`Following GE200 ${slotStr}${name}`);
  } else if (payload.reason && payload.reason.includes("mcp")) {
    toast("Live update synced from Antigravity AI");
  } else if (payload.reason === "usb_reconnected") {
    toast("Auto-reconnected to Mooer GE200!");
  } else if (payload.reason === "usb_needs_replug") {
    toast("GE200 USB froze during system sleep — reboot GE200 power (9V) to auto-reconnect");
  } else if (payload.reason === "usb_hotplug" && payload.meta?.detected) {
    toast("Mooer GE200 detected on USB");
  } else if (payload.reason === "usb_disconnected" && payload.meta?.error) {
    toast(payload.meta.reconnecting ? `USB interrupted — waiting to reconnect…` : `GE200 USB disconnected: ${payload.meta.error}`);
  }
  renderAll();
  const bankModal = document.getElementById("bank-modal");
  if (
    bankModal &&
    !bankModal.classList.contains("hidden") &&
    ["hw_presets_synced", "hw_presets_progress", "hw_slot_changed", "hw_slot_followed", "usb_bank_imported", "usb_saved_to_hardware", "usb_slot_selected"].includes(
      payload.reason
    )
  ) {
    loadHwBank();
  }
}

// ---------------------------------------------------------------------------
// Live WebSocket Connection
// ---------------------------------------------------------------------------
function connectWebSocket() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(`${proto}//${location.host}/ws`);
  const pill = document.getElementById("ws-status");

  ws.onopen = () => {
    pill.className = "status-pill status-live";
    pill.innerHTML = '<span class="dot"></span> Live';
    pill.title = "Live Sync Ready — connected to Studio server";
  };

  ws.onmessage = (evt) => {
    try {
      const msg = JSON.parse(evt.data);
      if (msg.event === "state" && msg.payload) {
        applyServerState(msg.payload);
      }
    } catch (e) {
      console.error("WS parse error", e);
    }
  };

  ws.onclose = () => {
    pill.className = "status-pill status-connecting";
    pill.innerHTML = '<span class="dot"></span> Offline';
    pill.title = "Disconnected from Studio server — reconnecting…";
    setTimeout(connectWebSocket, 1800);
  };
}

// ---------------------------------------------------------------------------
// Preset Mutations
// ---------------------------------------------------------------------------
async function patchActivePreset(patch, immediate = false, recordUndo = true) {
  const p = activePreset();
  if (!p) return;
  pendingPatchNeedsUndo = pendingPatchNeedsUndo || recordUndo;
  const run = async () => {
    const shouldRecord = pendingPatchNeedsUndo;
    pendingPatchNeedsUndo = false;
    try {
      const body = shouldRecord ? patch : { ...patch, _record_undo: false };
      await api(`/api/presets/${p.id}`, { method: "PATCH", body });
    } catch (e) {
      toast(`Save error: ${e.message}`);
    }
  };
  if (immediate) {
    clearTimeout(patchDebounceTimer);
    await run();
  } else {
    clearTimeout(patchDebounceTimer);
    patchDebounceTimer = setTimeout(run, 100);
  }
}

// ---------------------------------------------------------------------------
// Rendering
// ---------------------------------------------------------------------------
function renderAll() {
  renderTopbar();
  renderSidebar();
  renderPatchStrip();
  renderSignalChain();
  renderBlockEditor();
  renderPerformanceControls();
  renderMetadata();
}

function renderTopbar() {
  const gSel = document.getElementById("active-guitar-select");
  gSel.innerHTML = state.guitarProfiles
    .map((g) => `<option value="${g.id}" ${g.id === state.settings.active_guitar_profile_id ? "selected" : ""}>${escapeHtml(g.name)}</option>`)
    .join("");

  const oSel = document.getElementById("active-output-select");
  oSel.innerHTML = state.outputProfiles
    .map((o) => `<option value="${o.id}" ${o.id === state.settings.active_output_profile_id ? "selected" : ""}>${escapeHtml(o.name)}</option>`)
    .join("");

  const activeOut = state.outputProfiles.find((o) => o.id === state.settings.active_output_profile_id);
  const warn = document.getElementById("cab-output-warning");
  if (activeOut && !activeOut.cab_sim_enabled) {
    warn.classList.remove("hidden");
  } else {
    warn.classList.add("hidden");
  }

  document.getElementById("undo-count").textContent = state.history.undo;
  document.getElementById("redo-count").textContent = state.history.redo;
  document.getElementById("btn-undo").disabled = state.history.undo <= 0;
  document.getElementById("btn-redo").disabled = state.history.redo <= 0;

  const btnA = document.getElementById("btn-ab-load-a");
  const btnB = document.getElementById("btn-ab-load-b");
  btnA.disabled = !state.ab.A;
  btnB.disabled = !state.ab.B;
  btnA.classList.toggle("has-data", !!state.ab.A);
  btnB.classList.toggle("has-data", !!state.ab.B);

  const usbBtn = document.getElementById("btn-usb-toggle");
  const usbText = document.getElementById("usb-btn-text");
  const usbBar = document.getElementById("usb-live-bar");
  const syncIrBtn = document.getElementById("btn-sync-hw-irs");
  const syncAmpBtn = document.getElementById("btn-sync-hw-amps");
  const fwBadge = document.getElementById("fw-badge");
  if (fwBadge && state.usb?.firmware) {
    fwBadge.textContent = `GE200 ${state.usb.firmware}`;
  }

  if (state.usb?.connected) {
    usbBtn.className = "status-pill status-usb-btn usb-connected";
    const slotTag = state.usb.hw_active_slot ? ` P${String(state.usb.hw_active_slot).padStart(3, "0")}` : "";
    usbText.textContent = slotTag ? `USB${slotTag}` : "USB Live";
    usbBtn.title = state.device?.note || `Connected to GE200${slotTag} via USB HID. Click to disconnect.`;
    usbBar.classList.remove("hidden");

    const liveBadge = document.getElementById("usb-live-badge");
    const cachedCount = state.usb.hw_cached_count || 0;
    const syncNote = cachedCount > 0 && cachedCount < 200 ? ` (${cachedCount}/200)` : "";
    const bankBtn = document.getElementById("btn-hw-bank-modal");
    if (bankBtn) {
      bankBtn.textContent = cachedCount > 0 ? `GE200 Memory (${cachedCount})` : "GE200 Memory";
    }
    if (state.usb.hw_active_slot) {
      const hwName = state.usb.hw_active_name ? `: ${state.usb.hw_active_name}` : "";
      liveBadge.innerHTML = `<span class="dot"></span> GE200 P${String(state.usb.hw_active_slot).padStart(3, "0")}${escapeHtml(hwName)}${syncNote}`;
    } else {
      liveBadge.innerHTML = `<span class="dot"></span> GE200 LIVE${syncNote}`;
    }

    document.getElementById("toggle-usb-live-sync").checked = !!state.usb.live_sync;
    const followEl = document.getElementById("toggle-usb-follow");
    if (followEl) followEl.checked = state.usb.follow_hardware !== false;
    document.getElementById("toggle-usb-auto-audition").checked = !!state.usb.auto_audition;

    const hwSlotSel = document.getElementById("usb-hw-slot-select");
    const hwSlotInput = document.getElementById("usb-hw-slot");
    const hwSlots = state.usb.hw_slots || [];
    if (hwSlots.length > 0) {
      hwSlotSel.classList.remove("hidden");
      hwSlotInput.classList.add("hidden");
      const curSlot = state.usb.hw_active_slot || hwSlots[0].slot;
      if (document.activeElement !== hwSlotSel) {
        hwSlotSel.innerHTML = hwSlots
          .map(
            (s) =>
              `<option value="${s.slot}" ${s.slot === curSlot ? "selected" : ""}>P${String(s.slot).padStart(3, "0")} ${escapeHtml(s.name)}</option>`
          )
          .join("");
      }
    } else {
      hwSlotSel.classList.add("hidden");
      hwSlotInput.classList.remove("hidden");
      if (document.activeElement !== hwSlotInput && state.usb.hw_active_slot) {
        hwSlotInput.value = state.usb.hw_active_slot;
      }
    }
    syncIrBtn?.classList.remove("hidden");
    syncAmpBtn?.classList.remove("hidden");
  } else if (state.usb?.needs_replug) {
    usbBtn.className = "status-pill status-usb-btn usb-replug";
    usbText.textContent = "USB • Replug";
    usbBtn.title = state.usb.last_error || "GE200 HID endpoint froze during system sleep. Power-cycle GE200 (9V) — Studio reconnects automatically once it boots.";
    usbBar.classList.add("hidden");
    syncIrBtn?.classList.add("hidden");
    syncAmpBtn?.classList.add("hidden");
  } else if (state.usb?.reconnecting) {
    usbBtn.className = "status-pill status-usb-btn usb-detected";
    usbText.textContent = "USB…";
    usbBtn.title = state.usb.last_error || "Waiting for GE200 after system wake or cable replug. Click to cancel.";
    usbBar.classList.add("hidden");
    syncIrBtn?.classList.add("hidden");
    syncAmpBtn?.classList.add("hidden");
  } else if (state.usb?.detected_devices?.length > 0) {
    usbBtn.className = "status-pill status-usb-btn usb-detected";
    usbText.textContent = "Connect USB";
    usbBtn.title = state.device?.note || "GE200 detected! Quit Mooer Studio and click to connect live.";
    usbBar.classList.add("hidden");
    syncIrBtn?.classList.add("hidden");
    syncAmpBtn?.classList.add("hidden");
  } else {
    usbBtn.className = "status-pill status-usb-btn";
    usbText.textContent = "USB";
    usbBtn.title = state.device?.note || "Connect Mooer GE200 via USB or use .mo export.";
    usbBar.classList.add("hidden");
    syncIrBtn?.classList.add("hidden");
    syncAmpBtn?.classList.add("hidden");
  }
}

function getFilteredPresets() {
  const q = state.searchQuery.trim().toLowerCase();
  return state.presets.filter((p) => {
    if (!q) return true;
    const hay = [p.data.name, p.song, p.artist, p.section, p.song_set, p.ai_notes, ...(p.tags || [])]
      .join(" ")
      .toLowerCase();
    return q.split(/\s+/).every((tok) => hay.includes(tok));
  });
}

function renderSidebar() {
  // Prune any selected IDs that no longer exist
  const validIds = new Set(state.presets.map((p) => p.id));
  for (const id of Array.from(state.selectedIds)) {
    if (!validIds.has(id)) state.selectedIds.delete(id);
  }

  // Update Select Mode UI
  const selBtn = document.getElementById("btn-toggle-select-mode");
  const bulkBar = document.getElementById("bulk-bar");
  const bulkDelBtn = document.getElementById("btn-bulk-delete");
  selBtn.textContent = state.selectMode ? "Done" : "Select";
  selBtn.classList.toggle("btn-secondary", state.selectMode);
  bulkBar.classList.toggle("hidden", !state.selectMode);
  bulkDelBtn.textContent = `Delete (${state.selectedIds.size})`;
  bulkDelBtn.disabled = state.selectedIds.size === 0;

  // Filtered preset cards
  const filtered = getFilteredPresets();
  const list = document.getElementById("preset-list");
  list.innerHTML = "";
  for (const p of filtered) {
    const isChecked = state.selectedIds.has(p.id);
    const isLiveMirror = p.id === "hw-live-mirror";
    const card = document.createElement("div");
    card.className = `preset-card ${p.id === state.activePresetId ? "active" : ""} ${isLiveMirror ? "preset-card-live" : ""} ${state.selectMode && isChecked ? "bulk-selected" : ""}`;
    const ampModelId = p.data.blocks.amp?.model;
    const cabModelId = p.data.blocks.cab?.model;
    const ampEnabled = !!p.data.blocks.amp?.enabled;
    const cabEnabled = !!p.data.blocks.cab?.enabled;
    const ampM = getModelDef("amp", ampModelId);
    const cabM = getModelDef("cab", cabModelId);
    const userAmpName = ampModelId >= 56 ? getUserAmp(ampModelId - 55).name : "";
    const userIrName = cabModelId >= 27 ? getUserIR(cabModelId - 26).name : "";
    const metaLine = isLiveMirror
      ? "GE200 Live Mirror • Click Pull to save"
      : [p.artist, p.song].filter(Boolean).join(" — ") || p.song_set || "Custom Patch";
    const ampText = ampEnabled ? userAmpName || ampM?.code || "AMP" : "AMP OFF";
    const cabText = cabEnabled ? userIrName || cabM?.code || "CAB" : "CAB OFF";
    const ampIcon = renderGearSvg("amp", ampModelId, getGearCtx("amp", ampModelId), { enabled: ampEnabled, size: "mini" });
    const cabIcon = renderGearSvg("cab", cabModelId, getGearCtx("cab", cabModelId), { enabled: cabEnabled, size: "mini" });

    card.innerHTML = `
      <div class="preset-card-top">
        ${state.selectMode ? `<input type="checkbox" class="preset-select-cb" ${isChecked ? "checked" : ""} />` : ""}
        <span class="preset-slot-badge">P${String(p.slot).padStart(3, "0")}</span>
        <span class="preset-card-name">${escapeHtml(p.data.name)}</span>
        <span class="section-badge ${isLiveMirror ? "badge-live" : ""}">${escapeHtml(isLiveMirror ? "LIVE" : p.section || "Full")}</span>
        ${!state.selectMode ? `<button class="preset-card-del" title="Delete preset">✕</button>` : ""}
      </div>
      <div class="preset-card-meta">${escapeHtml(metaLine)}</div>
      <div class="preset-card-gear-row">
        <span class="preset-gear-thumbs">${ampIcon}${cabIcon}</span>
        <span class="preset-card-gear">${escapeHtml(ampText)} → ${escapeHtml(cabText)}</span>
      </div>
    `;

    if (state.selectMode) {
      const cb = card.querySelector(".preset-select-cb");
      const toggle = () => {
        if (state.selectedIds.has(p.id)) state.selectedIds.delete(p.id);
        else state.selectedIds.add(p.id);
        renderSidebar();
      };
      cb.onclick = (e) => {
        e.stopPropagation();
        toggle();
      };
      card.onclick = toggle;
    } else {
      card.querySelector(".preset-card-del").onclick = async (e) => {
        e.stopPropagation();
        if (!confirm(`Delete preset "P${String(p.slot).padStart(3, "0")} ${p.data.name}"?`)) return;
        await api(`/api/presets/${p.id}`, { method: "DELETE" });
        toast(`Deleted "${p.data.name}"`);
      };
      card.onclick = async () => {
        await api(`/api/presets/${p.id}/activate`, { method: "POST" });
      };
    }
    list.appendChild(card);
  }
}

function renderPatchStrip() {
  const p = activePreset();
  if (!p) return;

  const slotEl = document.getElementById("preset-slot");
  if (document.activeElement !== slotEl) slotEl.value = p.slot;

  const nameEl = document.getElementById("preset-name");
  if (document.activeElement !== nameEl) nameEl.value = p.data.name;

  const volSlider = document.getElementById("preset-vol-slider");
  volSlider.value = p.data.preset_vol;
  document.getElementById("preset-vol-val").textContent = p.data.preset_vol;

  const bpmEl = document.getElementById("preset-bpm");
  if (document.activeElement !== bpmEl) bpmEl.value = p.data.bpm;

  document.getElementById("toggle-auto-export").checked = !!state.settings.auto_export_mo;
}

function renderSignalChain() {
  const p = activePreset();
  const container = document.getElementById("signal-chain");
  if (!p || !state.catalog) {
    container.innerHTML = "";
    return;
  }

  container.innerHTML = "";
  for (const key of p.data.chain) {
    const def = getBlockDef(key);
    const blk = p.data.blocks[key];
    if (!def || !blk) continue;

    const model = getModelDef(key, blk.model);
    let protoLabel = model ? model.prototype : "";
    let codeLabel = model ? model.code : `#${blk.model}`;

    if (key === "amp" && blk.model >= 56) {
      const ua = getUserAmp(blk.model - 55);
      if (ua.name) {
        codeLabel = ua.name;
        protoLabel = ua.prototype || `User AMP Slot ${ua.slot}`;
      }
    } else if (key === "cab" && blk.model >= 27) {
      const ir = getUserIR(blk.model - 26);
      if (ir.name) {
        protoLabel = ir.name;
      }
    }

    const gearCtx = getGearCtx(key, blk.model);
    const visual = getGearVisual(key, blk.model, gearCtx);
    const gearSvg = renderGearSvg(key, blk.model, gearCtx, { enabled: blk.enabled, size: "chain" });

    const tile = document.createElement("div");
    tile.className = `chain-tile ${state.selectedBlock === key ? "selected" : ""} ${blk.enabled ? "is-active" : "bypassed"}`;
    tile.style.setProperty("--block-color", def.color);
    tile.style.setProperty("--gear-accent", visual.accent || def.color);
    tile.style.setProperty("--gear-tint", visual.faceTint || "rgba(255,255,255,0.03)");
    tile.draggable = true;
    tile.dataset.key = key;

    const isCtrl = !!p.data.ctrl?.targets?.[key];
    tile.innerHTML = `
      <div class="tile-top">
        <span class="tile-label">${escapeHtml(def.label)}</span>
        <div class="tile-top-right">
          ${isCtrl ? '<span class="tile-ctrl-tag">CTRL</span>' : ""}
          <button class="tile-led ${blk.enabled ? "on" : ""}" title="Toggle ${escapeHtml(def.label)} ON/OFF"></button>
        </div>
      </div>
      <div class="tile-visual" title="${escapeHtml(protoLabel || codeLabel)}">${gearSvg}</div>
      <div class="tile-footer">
        <div class="tile-code">${escapeHtml(codeLabel)}</div>
        <div class="tile-proto">${escapeHtml(protoLabel)}</div>
      </div>
    `;

    tile.querySelector(".tile-led").onclick = (e) => {
      e.stopPropagation();
      blk.enabled = !blk.enabled;
      renderSignalChain();
      if (state.selectedBlock === key) renderBlockEditor();
      patchActivePreset({ data: { blocks: { [key]: { enabled: blk.enabled } } } }, true);
    };

    tile.onclick = () => {
      closeModelPicker();
      state.selectedBlock = key;
      renderSignalChain();
      renderBlockEditor();
    };

    // Drag-and-drop signal chain reordering
    tile.addEventListener("dragstart", (e) => {
      state.dragSourceKey = key;
      tile.classList.add("dragging");
      e.dataTransfer.effectAllowed = "move";
    });
    tile.addEventListener("dragend", () => {
      tile.classList.remove("dragging");
      container.querySelectorAll(".drag-target").forEach((el) => el.classList.remove("drag-target"));
      state.dragSourceKey = null;
    });
    tile.addEventListener("dragover", (e) => {
      e.preventDefault();
      if (state.dragSourceKey && state.dragSourceKey !== key) {
        tile.classList.add("drag-target");
      }
    });
    tile.addEventListener("dragleave", () => {
      tile.classList.remove("drag-target");
    });
    tile.addEventListener("drop", (e) => {
      e.preventDefault();
      tile.classList.remove("drag-target");
      const src = state.dragSourceKey;
      if (!src || src === key) return;
      const chain = [...p.data.chain];
      const fromIdx = chain.indexOf(src);
      const toIdx = chain.indexOf(key);
      if (fromIdx === -1 || toIdx === -1) return;
      chain.splice(fromIdx, 1);
      chain.splice(toIdx, 0, src);
      p.data.chain = chain;
      renderSignalChain();
      patchActivePreset({ data: { chain } }, true);
    });

    container.appendChild(tile);
  }
}

function getModelDisplayInfo(blockKey, m) {
  let code = m.code;
  let proto = m.prototype;
  let badge = "";
  if (blockKey === "amp" && m.id >= 56) {
    const ua = getUserAmp(m.id - 55);
    badge = `AMP-${ua.slot}`;
    if (ua.name) {
      code = ua.name;
      proto = ua.prototype ? `User AMP: ${ua.prototype}` : `User AMP Slot ${ua.slot} (#${m.id})`;
    }
  } else if (blockKey === "cab" && m.id >= 27) {
    const ir = getUserIR(m.id - 26);
    badge = `IR-${ir.slot}`;
    if (ir.name) {
      code = ir.name;
      proto = ir.speaker ? `User IR: ${ir.speaker}` : `User IR Slot ${ir.slot} (#${m.id})`;
    }
  }
  return { code, proto, badge };
}

function closeModelPicker() {
  modelPickerOpen = false;
  document.getElementById("model-picker-popover")?.classList.add("hidden");
  document.getElementById("editor-model-trigger")?.setAttribute("aria-expanded", "false");
}

function selectModelFromPicker(modelId) {
  const p = activePreset();
  if (!p) return;
  const key = state.selectedBlock;
  const blk = p.data.blocks[key];
  if (!blk) return;
  closeModelPicker();
  if (blk.model === Number(modelId)) return;
  blk.model = Number(modelId);
  renderSignalChain();
  renderBlockEditor();
  patchActivePreset({ data: { blocks: { [key]: { model: blk.model } } } }, true, true);
}

function renderModelPickerList(query = "") {
  const p = activePreset();
  if (!p || !state.catalog) return;
  const key = state.selectedBlock;
  const blk = p.data.blocks[key];
  const models = state.catalog.models[key] || [];
  const q = query.trim().toLowerCase();

  modelPickerFiltered = models.filter((m) => {
    if (!q) return true;
    const info = getModelDisplayInfo(key, m);
    const hay = [
      String(m.id),
      m.code,
      m.prototype,
      m.character,
      info.code,
      info.proto,
      info.badge,
      ...(m.tags || []),
    ]
      .join(" ")
      .toLowerCase();
    return q.split(/\s+/).every((tok) => hay.includes(tok));
  });

  if (modelPickerHighlightIdx >= modelPickerFiltered.length) {
    modelPickerHighlightIdx = Math.max(0, modelPickerFiltered.length - 1);
  }

  const list = document.getElementById("model-picker-list");
  if (!list) return;
  if (modelPickerFiltered.length === 0) {
    list.innerHTML = `<div class="model-picker-empty">No matching models for "${escapeHtml(query)}"</div>`;
    return;
  }

  list.innerHTML = modelPickerFiltered
    .map((m, idx) => {
      const info = getModelDisplayInfo(key, m);
      const isSelected = m.id === blk.model;
      const isHighlighted = idx === modelPickerHighlightIdx;
      const isUser = (key === "amp" && m.id >= 56) || (key === "cab" && m.id >= 27);
      const tagHtml = (m.tags || [])
        .slice(0, 3)
        .map((t) => `<span class="mp-tag">${escapeHtml(t)}</span>`)
        .join("");
      const thumbSvg = renderGearSvg(key, m.id, getGearCtx(key, m.id), { enabled: true, size: "mini" });
      return `
        <button type="button" class="model-picker-item ${isSelected ? "is-selected" : ""} ${isHighlighted ? "is-highlighted" : ""} ${isUser ? "is-user" : ""}" data-model-id="${m.id}" data-idx="${idx}" role="option" aria-selected="${isSelected}">
          <span class="mp-thumb" aria-hidden="true">${thumbSvg}</span>
          <span class="mp-id">#${String(m.id).padStart(2, "0")}</span>
          <div class="mp-main">
            <div class="mp-top">
              <span class="mp-code">${escapeHtml(info.code)}</span>
              ${info.badge ? `<span class="mp-badge">${escapeHtml(info.badge)}</span>` : ""}
              <span class="mp-tags">${tagHtml}</span>
            </div>
            <div class="mp-proto">${escapeHtml(info.proto)}</div>
          </div>
        </button>`;
    })
    .join("");

  list.querySelectorAll(".model-picker-item").forEach((btn) => {
    btn.onmouseenter = () => {
      modelPickerHighlightIdx = Number(btn.dataset.idx);
      list.querySelectorAll(".model-picker-item").forEach((el, i) => {
        el.classList.toggle("is-highlighted", i === modelPickerHighlightIdx);
      });
    };
    btn.onclick = () => selectModelFromPicker(Number(btn.dataset.modelId));
  });

  const activeEl = list.querySelector(".model-picker-item.is-highlighted") || list.querySelector(".model-picker-item.is-selected");
  activeEl?.scrollIntoView({ block: "nearest" });
}

function openModelPicker() {
  const p = activePreset();
  if (!p || !state.catalog) return;
  const key = state.selectedBlock;
  const blk = p.data.blocks[key];
  const models = state.catalog.models[key] || [];
  modelPickerOpen = true;
  const pop = document.getElementById("model-picker-popover");
  const search = document.getElementById("model-picker-search");
  const trig = document.getElementById("editor-model-trigger");
  if (!pop || !search) return;

  search.value = "";
  search.placeholder = `Search ${getBlockDef(key)?.label || key.toUpperCase()} (${models.length} models)…`;
  modelPickerHighlightIdx = Math.max(0, models.findIndex((m) => m.id === blk.model));
  pop.classList.remove("hidden");
  trig?.setAttribute("aria-expanded", "true");
  renderModelPickerList("");
  search.focus();
}

function renderBlockEditor() {
  const p = activePreset();
  if (!p || !state.catalog) return;

  const key = state.selectedBlock;
  const def = getBlockDef(key);
  const blk = p.data.blocks[key];
  const model = getModelDef(key, blk.model);
  const gearCtx = getGearCtx(key, blk.model);
  const visual = getGearVisual(key, blk.model, gearCtx);

  // Adaptive Dark Studio Hardware faceplate tinting on Block Editor
  const editorCard = document.getElementById("block-editor");
  if (editorCard) {
    editorCard.style.setProperty("--editor-accent", visual.accent || def.color);
    editorCard.style.setProperty("--editor-tint", visual.faceTint || "rgba(255,255,255,0.04)");
    editorCard.style.setProperty("--editor-trim", visual.trim || def.color);
    editorCard.classList.toggle("editor-bypassed", !blk.enabled);
  }
  const isGraphicEq = key === "eq" && blk.model >= 1 && blk.model <= 3;
  const usesHardwareStage = key !== "cab" && !isGraphicEq;

  const heroWrap = document.getElementById("editor-gear-hero");
  if (heroWrap) {
    if (usesHardwareStage) {
      heroWrap.classList.add("hidden");
      heroWrap.innerHTML = "";
    } else {
      heroWrap.classList.remove("hidden");
      heroWrap.innerHTML = renderGearSvg(key, blk.model, gearCtx, { enabled: blk.enabled, size: "hero" });
    }
  }

  const pill = document.getElementById("editor-block-pill");
  pill.textContent = def.label;
  pill.style.background = def.color;

  const enabledChk = document.getElementById("editor-block-enabled");
  enabledChk.checked = !!blk.enabled;
  document.getElementById("editor-block-state-text").textContent = blk.enabled ? "ON" : "BYPASS";
  enabledChk.onchange = () => {
    blk.enabled = enabledChk.checked;
    document.getElementById("editor-block-state-text").textContent = blk.enabled ? "ON" : "BYPASS";
    renderSignalChain();
    renderBlockEditor();
    patchActivePreset({ data: { blocks: { [key]: { enabled: blk.enabled } } } }, true);
  };

  // Searchable dual-named model trigger button with mini SVG gear icon
  const triggerIcon = document.getElementById("editor-model-trigger-icon");
  if (triggerIcon) {
    triggerIcon.innerHTML = renderGearSvg(key, blk.model, gearCtx, { enabled: blk.enabled, size: "mini" });
  }
  const triggerText = document.getElementById("editor-model-trigger-text");
  if (triggerText && model) {
    const info = getModelDisplayInfo(key, model);
    triggerText.textContent = `#${String(model.id).padStart(2, "0")} ${info.code} — ${info.proto}`;
  }
  if (modelPickerOpen) {
    renderModelPickerList(document.getElementById("model-picker-search")?.value || "");
  }

  // Prototype & character bar
  let protoText = model?.prototype || "";
  let charText = model?.character || "";
  if (key === "amp" && blk.model >= 56) {
    const ua = getUserAmp(blk.model - 55);
    if (ua.name) {
      protoText = ua.prototype ? `${ua.name} (${ua.prototype})` : `${ua.name} (User AMP Slot ${ua.slot})`;
      charText = ua.description || (ua.gain_style ? `Style: ${ua.gain_style}` : "Loaded on Mooer GE200 User AMP slot.");
    }
  } else if (key === "cab" && blk.model >= 27) {
    const ir = getUserIR(blk.model - 26);
    if (ir.name) {
      protoText = `${ir.name} (${ir.speaker || "Custom IR"})`;
      charText = ir.description || `Mic: ${ir.mic || "Custom"}`;
    }
  }
  const charEl = document.getElementById("model-character");
  if (charEl) {
    charEl.textContent = charText;
    charEl.title = protoText && charText ? `${protoText} — ${charText}` : charText || protoText;
  }

  // Extra block actions (e.g., Sync Delay to BPM)
  const extraWrap = document.getElementById("editor-extra-actions");
  extraWrap.innerHTML = "";
  if (key === "delay") {
    const syncBtn = document.createElement("button");
    syncBtn.className = "btn btn-sm btn-secondary";
    syncBtn.textContent = `Sync Time to ${p.data.bpm} BPM`;
    syncBtn.onclick = () => {
      const subIdx = blk.params[3] || 1;
      const quarterMs = 60000 / (p.data.bpm || 120);
      const multMap = [1, 1, 2 / 3, 1.5, 0.5, 1 / 3, 0.75, 0.25, 1 / 6, 0.375];
      const ms = Math.max(40, Math.min(2500, Math.round(quarterMs * (multMap[subIdx] || 1))));
      p.data.delay_time_a = ms;
      renderBlockEditor();
      patchActivePreset({ data: { delay_time_a: ms } }, true);
      toast(`Delay Time synced to ${ms} ms`);
    };
    extraWrap.appendChild(syncBtn);
  } else if (key === "eq") {
    const flatBtn = document.createElement("button");
    flatBtn.className = "btn btn-sm btn-ghost";
    flatBtn.textContent = "Flatten EQ (0 dB)";
    flatBtn.onclick = () => {
      blk.params = [12, 12, 12, 12, 12, 12];
      renderBlockEditor();
      patchActivePreset({ data: { blocks: { eq: { params: blk.params } } } }, true);
    };
    extraWrap.appendChild(flatBtn);
  }

  // EQ Curve Visualizer
  const eqWrap = document.getElementById("eq-visualizer-wrap");
  if (key === "eq") {
    eqWrap.classList.remove("hidden");
    renderEqCurve(model, blk, p.data.eq_freqs);
  } else {
    eqWrap.classList.add("hidden");
  }

  // Controls grid
  const controls = document.getElementById("editor-controls");
  controls.innerHTML = "";
  controls.classList.toggle("controls-eq-faders", isGraphicEq);
  controls.classList.toggle("controls-hardware-mode", usesHardwareStage);

  if (key === "amp" && blk.model >= 56) {
    const ua = getUserAmp(blk.model - 55);
    const banner = document.createElement("div");
    banner.className = "user-ir-banner user-amp-banner";
    banner.innerHTML = `
      <h4>User AMP Slot ${ua.slot} (#${blk.model}): ${escapeHtml(ua.name || "Unregistered Slot")}</h4>
      <p>${escapeHtml(ua.description || "Open 'Rig, AMPs & IRs' to add prototype/gain notes so Antigravity AI can use this custom amp model.")}</p>
    `;
    controls.appendChild(banner);
  } else if (key === "cab" && blk.model >= 27) {
    const ir = getUserIR(blk.model - 26);
    const banner = document.createElement("div");
    banner.className = "user-ir-banner";
    banner.innerHTML = `
      <h4>User IR Slot ${ir.slot}: ${escapeHtml(ir.name || "Unregistered Slot")}</h4>
      <p>${escapeHtml(ir.description || "Click 'Rig, AMPs & IRs' in the top bar to register this IR's cabinet/speaker/mic details so AI can choose it accurately.")}</p>
    `;
    controls.appendChild(banner);
  }

  // Interactive CAB + Draggable Mic & Power Tube Stage
  if (key === "cab") {
    controls.appendChild(createCabInteractiveStage(p, blk, visual));
    return;
  }

  const knobAccent = visual.accent || def.color;
  if (isGraphicEq) {
    for (const param of model?.params || []) {
      const currentVal = readParamValue(p, key, param);
      controls.appendChild(createEqFader(p, key, knobAccent, param, currentVal));
    }
    return;
  }

  // Full-width 2-part Hardware Stage: [Left Gear Showcase Unit] + [Right Symmetrical Faceplate Knob Bay]
  const stage = document.createElement("div");
  stage.className = "editor-hardware-stage";

  const info = model ? getModelDisplayInfo(key, model) : { code: def.label, proto: "" };
  const showcase = document.createElement("button");
  showcase.type = "button";
  showcase.className = `editor-rig-showcase ${blk.enabled ? "is-on" : "is-off"}`;
  showcase.title = `Click to toggle ${info.code} ON / BYPASS`;
  showcase.innerHTML = `
    <div class="showcase-top">
      <span class="showcase-family">${escapeHtml(visual.family || def.label)}</span>
      <span class="showcase-led ${blk.enabled ? "on" : ""}"></span>
    </div>
    <div class="showcase-svg-box">${renderGearSvg(key, blk.model, gearCtx, { enabled: blk.enabled, size: "hero" })}</div>
    <div class="showcase-foot">
      <span class="showcase-code">${escapeHtml(info.code)}</span>
      <span class="showcase-state">${blk.enabled ? "ACTIVE" : "BYPASSED"}</span>
    </div>
  `;
  showcase.onclick = () => {
    blk.enabled = !blk.enabled;
    renderSignalChain();
    renderBlockEditor();
    patchActivePreset({ data: { blocks: { [key]: { enabled: blk.enabled } } } }, true, true);
  };

  const faceplate = document.createElement("div");
  faceplate.className = "editor-faceplate-bay";
  const knobsGrid = document.createElement("div");
  knobsGrid.className = "faceplate-knobs-grid";

  for (const param of model?.params || []) {
    const currentVal = readParamValue(p, key, param);
    if (param.options && param.options.length > 0) {
      const card = document.createElement("div");
      card.className = "option-card";
      const minVal = param.min_val;
      card.innerHTML = `
        <span class="knob-label">${escapeHtml(param.label)}</span>
        <select>
          ${param.options
            .map((opt, idx) => {
              const v = minVal + idx;
              return `<option value="${v}" ${v === currentVal ? "selected" : ""}>${escapeHtml(opt)}</option>`;
            })
            .join("")}
        </select>
      `;
      card.querySelector("select").onchange = (e) => {
        writeParamValue(p, key, param, Number(e.target.value), true);
      };
      knobsGrid.appendChild(card);
    } else {
      knobsGrid.appendChild(createRotaryKnob(p, key, knobAccent, param, currentVal, visual.knobStyle));
    }
  }

  faceplate.appendChild(knobsGrid);
  stage.append(showcase, faceplate);
  controls.appendChild(stage);
}

function createCabInteractiveStage(preset, blk, visual) {
  const wrap = document.createElement("div");
  wrap.className = "cab-stage-wrap";
  const mics = state.catalog?.cab_mics || ["SM57", "U47", "U87", "NT1", "MD421", "MD441", "MXL2001", "MXL2003", "C3000", "C4000B"];
  const tubes = state.catalog?.cab_tubes || ["OFF", "EL34", "EL84", "6L6", "6V6"];
  const isUserIr = blk.model >= 27;

  if (!isUserIr) {
    // 1. Draggable Speaker Cone + Mic Position Stage (X = CENTER, Y = DISTANCE)
    const coneCard = document.createElement("div");
    coneCard.className = "cab-cone-card";
    const coneHeader = document.createElement("div");
    coneHeader.className = "cab-stage-head";
    const readout = document.createElement("span");
    readout.className = "cab-pos-readout";
    coneHeader.innerHTML = `<span class="knob-label">MIC PLACEMENT <small>(DRAG ON CONE)</small></span>`;
    coneHeader.appendChild(readout);

    const coneHost = document.createElement("div");
    coneHost.className = "cab-cone-host";
    coneHost.title = "Drag horizontally for CENTER (0=center, 100=edge) • Drag vertically for DISTANCE (0=close, 100=far)";

    const renderCone = () => {
      const center = Math.max(0, Math.min(100, Number(blk.params[1] ?? 20)));
      const dist = Math.max(0, Math.min(100, Number(blk.params[2] ?? 35)));
      readout.textContent = `CTR ${center} • DIST ${dist}`;
      coneHost.innerHTML = renderCabStageConeSvg(visual, center, dist);
    };
    renderCone();

    let draggingMic = false;
    let micUndoPending = false;
    let micChanged = false;
    const applyPointerToMic = (e, immediate) => {
      const svg = coneHost.querySelector("svg");
      if (!svg) return;
      const rect = svg.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const svgX = ((e.clientX - rect.left) / rect.width) * 236;
      const svgY = ((e.clientY - rect.top) / rect.height) * 168;
      const nextCenter = Math.max(0, Math.min(100, Math.round(((svgX - 104) / 66) * 100)));
      const nextDist = Math.max(0, Math.min(100, Math.round(((svgY - 66) / 78) * 100)));
      if (nextCenter !== blk.params[1] || nextDist !== blk.params[2] || immediate) {
        blk.params[1] = nextCenter;
        blk.params[2] = nextDist;
        micChanged = true;
        renderCone();
        const shouldRecord = micUndoPending;
        micUndoPending = false;
        patchActivePreset({ data: { blocks: { cab: { params: [...blk.params] } } } }, immediate, shouldRecord);
      }
    };

    coneHost.addEventListener("pointerdown", (e) => {
      draggingMic = true;
      micUndoPending = true;
      micChanged = false;
      isDraggingKnob = true;
      coneHost.setPointerCapture(e.pointerId);
      applyPointerToMic(e, false);
    });
    coneHost.addEventListener("pointermove", (e) => {
      if (!draggingMic) return;
      applyPointerToMic(e, false);
    });
    const endMicDrag = (e) => {
      if (!draggingMic) return;
      draggingMic = false;
      isDraggingKnob = false;
      if (micChanged) {
        applyPointerToMic(e, true);
      }
      if (pendingServerState && pendingServerState.reason !== "preset_updated") {
        const queued = pendingServerState;
        pendingServerState = null;
        applyServerState(queued);
      } else {
        pendingServerState = null;
      }
    };
    coneHost.addEventListener("pointerup", endMicDrag);
    coneHost.addEventListener("pointercancel", endMicDrag);

    coneCard.append(coneHeader, coneHost);
    wrap.appendChild(coneCard);

    // 2. Visual Microphone Silhouette & Selector
    const micIdx = Math.max(0, Math.min(mics.length - 1, Number(blk.params[0] ?? 0)));
    const micCard = document.createElement("div");
    micCard.className = "cab-mic-card";
    micCard.innerHTML = `
      <span class="knob-label">MICROPHONE</span>
      <div class="cab-mic-preview">
        <span class="cab-mic-svg">${renderMicSvg(micIdx, 36)}</span>
        <div class="cab-mic-meta">
          <strong>${escapeHtml(mics[micIdx] || "SM57")}</strong>
          <small>Index #${micIdx}</small>
        </div>
      </div>
      <div class="cab-mic-grid">
        ${mics
          .map(
            (name, idx) =>
              `<button type="button" class="cab-mic-btn ${idx === micIdx ? "active" : ""}" data-mic="${idx}">${escapeHtml(name)}</button>`
          )
          .join("")}
      </div>
    `;
    micCard.querySelectorAll(".cab-mic-btn").forEach((btn) => {
      btn.onclick = () => {
        const nextMic = Number(btn.dataset.mic);
        blk.params[0] = nextMic;
        renderBlockEditor();
        patchActivePreset({ data: { blocks: { cab: { params: [...blk.params] } } } }, true, true);
      };
    });
    wrap.appendChild(micCard);
  }

  // 3. Glowing Glass Power Tube Selector (OFF / EL34 / EL84 / 6L6 / 6V6)
  const tubeIdx = Math.max(0, Math.min(tubes.length - 1, Number(blk.params[3] ?? 0)));
  const tubeCard = document.createElement("div");
  tubeCard.className = "cab-tube-card";
  tubeCard.innerHTML = `
    <span class="knob-label">POWER AMP TUBE</span>
    <div class="cab-tube-rack">
      ${tubes
        .map(
          (tname, idx) => `
          <button type="button" class="cab-tube-btn ${idx === tubeIdx ? "active" : ""} ${idx === 0 ? "is-off" : ""}" data-tube="${idx}" title="Power Tube: ${escapeHtml(tname)}">
            ${idx === 0 ? `<span class="tube-off-mark" aria-hidden="true"><svg viewBox="0 0 24 38" width="20" height="32"><circle cx="12" cy="19" r="7" fill="none" stroke="currentColor" stroke-width="1.5"/><line x1="7.1" y1="23.9" x2="16.9" y2="14.1" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg></span>` : renderTubeSvg(idx === tubeIdx)}
            <span class="tube-name">${escapeHtml(tname)}</span>
          </button>`
        )
        .join("")}
    </div>
  `;
  tubeCard.querySelectorAll(".cab-tube-btn").forEach((btn) => {
    btn.onclick = () => {
      const nextTube = Number(btn.dataset.tube);
      blk.params[3] = nextTube;
      renderBlockEditor();
      patchActivePreset({ data: { blocks: { cab: { params: [...blk.params] } } } }, true, true);
    };
  });
  wrap.appendChild(tubeCard);
  return wrap;
}

function createEqFader(preset, blockKey, accentColor, param, initialVal) {
  let val = initialVal;
  const card = document.createElement("div");
  card.className = "eq-fader-card";

  const label = document.createElement("span");
  label.className = "knob-label";
  label.textContent = param.label;

  const trackWrap = document.createElement("div");
  trackWrap.className = "eq-fader-track-wrap";
  trackWrap.title = "Drag vertically or scroll wheel • Double-click for 0 dB";
  trackWrap.innerHTML = `
    <div class="eq-fader-rail">
      <div class="eq-fader-zero"></div>
      <div class="eq-fader-fill"></div>
      <div class="eq-fader-thumb"></div>
    </div>
  `;

  const fillEl = trackWrap.querySelector(".eq-fader-fill");
  const thumbEl = trackWrap.querySelector(".eq-fader-thumb");
  const valEl = document.createElement("span");
  valEl.className = "knob-value";

  const renderFader = () => {
    const pct = (val - param.min_val) / Math.max(1, param.max_val - param.min_val); // 0 = -12dB (bottom), 1 = +12dB (top)
    const topPct = (1 - pct) * 100;
    thumbEl.style.top = `${topPct.toFixed(1)}%`;
    fillEl.style.background = accentColor;
    if (Math.abs(pct - 0.5) < 0.01) {
      fillEl.style.top = "50%";
      fillEl.style.height = "0%";
    } else if (pct > 0.5) {
      fillEl.style.top = `${topPct.toFixed(1)}%`;
      fillEl.style.height = `${((pct - 0.5) * 100).toFixed(1)}%`;
    } else {
      fillEl.style.top = "50%";
      fillEl.style.height = `${((0.5 - pct) * 100).toFixed(1)}%`;
    }
    valEl.textContent = formatParamDisplay(param, val);
  };
  renderFader();

  let dragging = false;
  let faderUndoPending = false;
  let faderChanged = false;
  const updateFromClientY = (clientY, immediate) => {
    const rail = trackWrap.querySelector(".eq-fader-rail");
    const rect = rail.getBoundingClientRect();
    if (rect.height <= 0) return;
    const pct = Math.max(0, Math.min(1, 1 - (clientY - rect.top) / rect.height));
    const next = Math.max(param.min_val, Math.min(param.max_val, Math.round(param.min_val + pct * (param.max_val - param.min_val))));
    if (next !== val || immediate) {
      val = next;
      faderChanged = true;
      renderFader();
      const shouldRecord = faderUndoPending;
      faderUndoPending = false;
      writeParamValue(preset, blockKey, param, val, immediate, shouldRecord);
    }
  };

  trackWrap.addEventListener("pointerdown", (e) => {
    dragging = true;
    faderUndoPending = true;
    faderChanged = false;
    isDraggingKnob = true;
    trackWrap.setPointerCapture(e.pointerId);
    updateFromClientY(e.clientY, false);
  });
  trackWrap.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    updateFromClientY(e.clientY, false);
  });
  const endFader = (e) => {
    if (!dragging) return;
    dragging = false;
    isDraggingKnob = false;
    if (faderChanged) updateFromClientY(e.clientY, true);
    if (pendingServerState && pendingServerState.reason !== "preset_updated") {
      const queued = pendingServerState;
      pendingServerState = null;
      applyServerState(queued);
    } else {
      pendingServerState = null;
    }
  };
  trackWrap.addEventListener("pointerup", endFader);
  trackWrap.addEventListener("pointercancel", endFader);

  trackWrap.addEventListener("wheel", (e) => {
    e.preventDefault();
    const dir = e.deltaY < 0 ? 1 : -1;
    const next = Math.max(param.min_val, Math.min(param.max_val, val + dir));
    if (next !== val) {
      val = next;
      renderFader();
      const shouldRecord = !wheelSessionActive;
      wheelSessionActive = true;
      clearTimeout(wheelSessionTimer);
      wheelSessionTimer = setTimeout(() => {
        wheelSessionActive = false;
      }, 600);
      writeParamValue(preset, blockKey, param, val, false, shouldRecord);
    }
  });

  trackWrap.addEventListener("dblclick", () => {
    if (val === param.default) return;
    val = param.default;
    renderFader();
    writeParamValue(preset, blockKey, param, val, true, true);
  });

  card.append(label, trackWrap, valEl);
  return card;
}

function readParamValue(preset, blockKey, param) {
  if (param.byte_index === 10) return preset.data.eq_freqs[0] ?? 100;
  if (param.byte_index === 11) return preset.data.eq_freqs[1] ?? 600;
  if (param.byte_index === 12) return preset.data.eq_freqs[2] ?? 1250;
  if (param.byte_index === 13) return preset.data.delay_time_a ?? 480;
  if (param.byte_index === 14) return preset.data.delay_time_b ?? 1000;
  return preset.data.blocks[blockKey].params[param.byte_index] ?? param.default;
}

function writeParamValue(preset, blockKey, param, value, immediate = false, recordUndo = true) {
  const clamped = Math.max(param.min_val, Math.min(param.max_val, Math.round(value)));
  if (param.byte_index === 10 || param.byte_index === 11 || param.byte_index === 12) {
    preset.data.eq_freqs[param.byte_index - 10] = clamped;
    if (blockKey === "eq") {
      renderEqCurve(getModelDef("eq", preset.data.blocks.eq.model), preset.data.blocks.eq, preset.data.eq_freqs);
    }
    patchActivePreset({ data: { eq_freqs: [...preset.data.eq_freqs] } }, immediate, recordUndo);
    return;
  }
  if (param.byte_index === 13) {
    preset.data.delay_time_a = clamped;
    patchActivePreset({ data: { delay_time_a: clamped } }, immediate, recordUndo);
    return;
  }
  if (param.byte_index === 14) {
    preset.data.delay_time_b = clamped;
    patchActivePreset({ data: { delay_time_b: clamped } }, immediate, recordUndo);
    return;
  }

  preset.data.blocks[blockKey].params[param.byte_index] = clamped;
  if (blockKey === "eq") {
    renderEqCurve(getModelDef("eq", preset.data.blocks.eq.model), preset.data.blocks.eq, preset.data.eq_freqs);
  }
  patchActivePreset(
    { data: { blocks: { [blockKey]: { params: [...preset.data.blocks[blockKey].params] } } } },
    immediate,
    recordUndo
  );
}

function formatParamDisplay(param, val) {
  const disp = val + (param.display_offset || 0);
  const sign = param.display_offset && disp > 0 ? "+" : "";
  return `${sign}${disp}${param.unit ? " " + param.unit : ""}`;
}

function createRotaryKnob(preset, blockKey, accentColor, param, initialVal, knobStyle = "studio") {
  let val = initialVal;
  const card = document.createElement("div");
  card.className = "knob-card";

  const label = document.createElement("span");
  label.className = "knob-label";
  label.textContent = param.label;

  const svgWrap = document.createElement("div");
  svgWrap.className = "knob-svg-wrap";
  svgWrap.title = "Drag vertically or scroll wheel • Double-click to reset";

  const valEl = document.createElement("span");
  valEl.className = "knob-value";

  const renderSvg = () => {
    const pct = (val - param.min_val) / Math.max(1, param.max_val - param.min_val);
    svgWrap.innerHTML = renderKnobSvg(knobStyle, accentColor, pct);
    valEl.textContent = formatParamDisplay(param, val);
  };

  renderSvg();

  // Drag vertical interaction (1 clean Undo snapshot per entire drag gesture)
  let dragging = false;
  let dragUndoPending = false;
  let dragChanged = false;
  let startY = 0;
  let startVal = val;

  svgWrap.addEventListener("pointerdown", (e) => {
    dragging = true;
    dragUndoPending = true;
    dragChanged = false;
    isDraggingKnob = true;
    startY = e.clientY;
    startVal = val;
    svgWrap.setPointerCapture(e.pointerId);
  });

  svgWrap.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    const dy = startY - e.clientY;
    const span = param.max_val - param.min_val;
    const sensitivity = span > 500 ? span / 180 : span > 50 ? span / 130 : span / 110;
    const next = Math.max(param.min_val, Math.min(param.max_val, Math.round(startVal + dy * sensitivity)));
    if (next !== val) {
      val = next;
      dragChanged = true;
      renderSvg();
      const shouldRecord = dragUndoPending;
      dragUndoPending = false;
      writeParamValue(preset, blockKey, param, val, false, shouldRecord);
    }
  });

  const endDrag = () => {
    if (!dragging) return;
    dragging = false;
    isDraggingKnob = false;
    if (dragChanged) {
      const shouldRecord = dragUndoPending;
      dragUndoPending = false;
      writeParamValue(preset, blockKey, param, val, true, shouldRecord);
    }
    if (pendingServerState && pendingServerState.reason !== "preset_updated") {
      const queued = pendingServerState;
      pendingServerState = null;
      applyServerState(queued);
    } else {
      pendingServerState = null;
    }
  };
  svgWrap.addEventListener("pointerup", endDrag);
  svgWrap.addEventListener("pointercancel", endDrag);

  svgWrap.addEventListener("wheel", (e) => {
    e.preventDefault();
    const step = param.max_val - param.min_val > 500 ? 25 : 1;
    const dir = e.deltaY < 0 ? 1 : -1;
    const next = Math.max(param.min_val, Math.min(param.max_val, val + dir * step));
    if (next !== val) {
      val = next;
      renderSvg();
      const shouldRecord = !wheelSessionActive;
      wheelSessionActive = true;
      clearTimeout(wheelSessionTimer);
      wheelSessionTimer = setTimeout(() => {
        wheelSessionActive = false;
      }, 600);
      writeParamValue(preset, blockKey, param, val, false, shouldRecord);
    }
  });

  svgWrap.addEventListener("dblclick", () => {
    if (val === param.default) return;
    val = param.default;
    renderSvg();
    writeParamValue(preset, blockKey, param, val, true, true);
  });

  card.append(label, svgWrap, valEl);
  return card;
}

function polarToCartesian(cx, cy, r, angleDeg) {
  const rad = ((angleDeg - 90) * Math.PI) / 180;
  return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
}

function describeArc(cx, cy, r, startAngle, endAngle) {
  if (Math.abs(endAngle - startAngle) < 0.5) return "";
  const start = polarToCartesian(cx, cy, r, endAngle);
  const end = polarToCartesian(cx, cy, r, startAngle);
  const largeArcFlag = endAngle - startAngle <= 180 ? "0" : "1";
  return `M ${start.x.toFixed(1)} ${start.y.toFixed(1)} A ${r} ${r} 0 ${largeArcFlag} 0 ${end.x.toFixed(1)} ${end.y.toFixed(1)}`;
}

// ---------------------------------------------------------------------------
// Interactive SVG EQ Frequency Response Graph
// ---------------------------------------------------------------------------
function renderEqCurve(model, blk, eqFreqs) {
  const svg = document.getElementById("eq-curve-svg");
  if (!svg || !model || !blk) return;
  const W = Math.max(480, Math.round(svg.clientWidth || svg.parentElement?.clientWidth || 720));
  const H = Math.max(130, Math.round(svg.clientHeight || 154));
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const midY = Math.round(H / 2);
  const ampY = Math.round(H * 0.33);

  let bands = [];
  if (model.id === 1) {
    bands = [
      { label: "100Hz", db: (blk.params[0] ?? 12) - 12 },
      { label: "250Hz", db: (blk.params[1] ?? 12) - 12 },
      { label: "630Hz", db: (blk.params[2] ?? 12) - 12 },
      { label: "1.6kHz", db: (blk.params[3] ?? 12) - 12 },
      { label: "4kHz", db: (blk.params[4] ?? 12) - 12 },
    ];
  } else if (model.id === 2) {
    bands = [
      { label: "80Hz", db: (blk.params[0] ?? 12) - 12 },
      { label: "240Hz", db: (blk.params[1] ?? 12) - 12 },
      { label: "750Hz", db: (blk.params[2] ?? 12) - 12 },
      { label: "2.2kHz", db: (blk.params[3] ?? 12) - 12 },
      { label: "6.6kHz", db: (blk.params[4] ?? 12) - 12 },
    ];
  } else if (model.id === 3) {
    bands = [
      { label: "100Hz", db: (blk.params[0] ?? 12) - 12 },
      { label: "200Hz", db: (blk.params[1] ?? 12) - 12 },
      { label: "400Hz", db: (blk.params[2] ?? 12) - 12 },
      { label: "800Hz", db: (blk.params[3] ?? 12) - 12 },
      { label: "1.6kHz", db: (blk.params[4] ?? 12) - 12 },
      { label: "3.2kHz", db: (blk.params[5] ?? 12) - 12 },
    ];
  } else {
    bands = [
      { label: `${eqFreqs[0] || 100}Hz`, db: (blk.params[0] ?? 12) - 12 },
      { label: `${eqFreqs[1] || 600}Hz`, db: (blk.params[1] ?? 12) - 12 },
      { label: `${eqFreqs[2] || 1250}Hz`, db: (blk.params[2] ?? 12) - 12 },
    ];
  }

  const isGraphic = model.id >= 1 && model.id <= 3;
  const pts = bands.map((b, i) => {
    let x;
    if (isGraphic) {
      // Align each node dead-center above its corresponding .eq-fader-card column
      const sideInset = 9; // matches 18px fader padding minus 9px visualizer border+padding
      const gap = 10;
      const colW = (W - sideInset * 2 - gap * (bands.length - 1)) / bands.length;
      x = sideInset + i * (colW + gap) + colW / 2;
    } else {
      const padX = Math.max(70, Math.round(W * 0.14));
      const usableW = W - padX * 2;
      x = padX + (usableW * i) / Math.max(1, bands.length - 1);
    }
    const y = midY - (b.db / 12) * ampY;
    return { x, y, ...b };
  });

  // Smooth cubic path
  let d = `M 0 ${midY} C ${pts[0].x * 0.45} ${midY}, ${pts[0].x * 0.55} ${pts[0].y}, ${pts[0].x} ${pts[0].y}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i];
    const p1 = pts[i + 1];
    const cx = (p0.x + p1.x) / 2;
    d += ` C ${cx} ${p0.y}, ${cx} ${p1.y}, ${p1.x} ${p1.y}`;
  }
  const last = pts[pts.length - 1];
  d += ` C ${last.x + (W - last.x) * 0.45} ${last.y}, ${last.x + (W - last.x) * 0.55} ${midY}, ${W} ${midY}`;

  const area = `${d} L ${W} ${midY} L 0 ${midY} Z`;

  svg.innerHTML = `
    <defs>
      <linearGradient id="eqFill" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#3b82f6" stop-opacity="0.34" />
        <stop offset="100%" stop-color="#3b82f6" stop-opacity="0.04" />
      </linearGradient>
    </defs>
    <line x1="0" y1="${midY - ampY}" x2="${W}" y2="${midY - ampY}" stroke="rgba(255,255,255,0.06)" stroke-dasharray="4 4"/>
    <line x1="0" y1="${midY}" x2="${W}" y2="${midY}" stroke="rgba(255,255,255,0.18)"/>
    <line x1="0" y1="${midY + ampY}" x2="${W}" y2="${midY + ampY}" stroke="rgba(255,255,255,0.06)" stroke-dasharray="4 4"/>
    <text x="10" y="${midY - ampY - 4}" fill="#7b879e" font-size="10.5" font-family="ui-monospace, monospace">+12dB</text>
    <text x="10" y="${midY - 5}" fill="#7b879e" font-size="10.5" font-family="ui-monospace, monospace">0dB</text>
    <text x="10" y="${midY + ampY + 12}" fill="#7b879e" font-size="10.5" font-family="ui-monospace, monospace">-12dB</text>
    ${pts
      .map(
        (pt) =>
          `<line x1="${pt.x.toFixed(1)}" y1="${midY - ampY}" x2="${pt.x.toFixed(1)}" y2="${H - 22}" stroke="rgba(148,163,184,0.09)" stroke-dasharray="2 3"/>`
      )
      .join("")}
    <path d="${area}" fill="url(#eqFill)" />
    <path d="${d}" fill="none" stroke="#60a5fa" stroke-width="2.4" />
    ${pts
      .map(
        (pt) => `
      <circle cx="${pt.x.toFixed(1)}" cy="${pt.y.toFixed(1)}" r="5" fill="#1d4ed8" stroke="#93c5fd" stroke-width="2"/>
      <text x="${pt.x.toFixed(1)}" y="${H - 7}" text-anchor="middle" fill="#b4bfd4" font-size="11" font-family="ui-monospace, monospace">${escapeHtml(pt.label)}</text>
      <text x="${pt.x.toFixed(1)}" y="${(pt.y - 10).toFixed(1)}" text-anchor="middle" fill="#e2e8f0" font-size="10.5" font-weight="600" font-family="ui-monospace, monospace">${pt.db > 0 ? "+" : ""}${pt.db}dB</text>
    `
      )
      .join("")}
  `;
}

// ---------------------------------------------------------------------------
// Performance Controls (CTRL / TAP & EXP 1 / EXP 2)
// ---------------------------------------------------------------------------
function renderPerformanceControls() {
  const p = activePreset();
  if (!p || !state.catalog) return;

  // CTRL vs TAP segmented switch
  document.querySelectorAll("#ctrl-mode-toggle .seg-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.mode === p.data.ctrl.mode);
    btn.onclick = () => {
      p.data.ctrl.mode = btn.dataset.mode;
      renderPerformanceControls();
      patchActivePreset({ data: { ctrl: { mode: p.data.ctrl.mode } } }, true);
    };
  });

  // CTRL toggle targets
  const ctrlGrid = document.getElementById("ctrl-targets-grid");
  ctrlGrid.innerHTML = "";
  for (const b of state.catalog.blocks) {
    const active = !!p.data.ctrl.targets[b.key];
    const btn = document.createElement("button");
    btn.className = `ctrl-pill ${active ? "active" : ""}`;
    btn.textContent = b.label;
    btn.onclick = () => {
      p.data.ctrl.targets[b.key] = !active;
      renderPerformanceControls();
      renderSignalChain();
      patchActivePreset({ data: { ctrl: { targets: { [b.key]: !active } } } }, true);
    };
    ctrlGrid.appendChild(btn);
  }

  // EXP1 & EXP2 dropdowns
  const targets = state.catalog.exp_targets;
  const populateExp = (modSelId, paramSelId, modKey, paramKey) => {
    const mSel = document.getElementById(modSelId);
    const pSel = document.getElementById(paramSelId);
    const curMod = p.data.exp[modKey] ?? 0;
    const curParam = p.data.exp[paramKey] ?? 0;

    mSel.innerHTML = Object.entries(targets)
      .map(([id, info]) => `<option value="${id}" ${Number(id) === curMod ? "selected" : ""}>${escapeHtml(info.module)}</option>`)
      .join("");

    const params = targets[String(curMod)]?.params || ["LEVEL"];
    pSel.innerHTML = params
      .map((name, idx) => `<option value="${idx}" ${idx === curParam ? "selected" : ""}>${escapeHtml(name)}</option>`)
      .join("");

    mSel.onchange = () => {
      p.data.exp[modKey] = Number(mSel.value);
      p.data.exp[paramKey] = 0;
      renderPerformanceControls();
      patchActivePreset({ data: { exp: { [modKey]: p.data.exp[modKey], [paramKey]: 0 } } }, true);
    };
    pSel.onchange = () => {
      p.data.exp[paramKey] = Number(pSel.value);
      patchActivePreset({ data: { exp: { [paramKey]: p.data.exp[paramKey] } } }, true);
    };
  };

  populateExp("exp1-module", "exp1-param", "exp1_module", "exp1_param");
  populateExp("exp2-module", "exp2-param", "exp2_module", "exp2_param");

  const volPos = document.getElementById("exp-vol-pos");
  volPos.value = String(p.data.exp.vol_position ?? 0);
  volPos.onchange = () => {
    p.data.exp.vol_position = Number(volPos.value);
    patchActivePreset({ data: { exp: { vol_position: p.data.exp.vol_position } } }, true);
  };
}

// ---------------------------------------------------------------------------
// Song Metadata & AI Notes
// ---------------------------------------------------------------------------
function renderMetadata() {
  const p = activePreset();
  if (!p) return;

  const setIfUnfocused = (id, val) => {
    const el = document.getElementById(id);
    if (document.activeElement !== el) el.value = val ?? "";
  };

  setIfUnfocused("meta-artist", p.artist);
  setIfUnfocused("meta-song", p.song);
  setIfUnfocused("meta-section", p.section || "Full");
  setIfUnfocused("meta-song-set", p.song_set);
  setIfUnfocused("meta-tags", (p.tags || []).join(", "));
  setIfUnfocused("meta-ai-notes", p.ai_notes);

  const srcWrap = document.getElementById("rig-sources-wrap");
  const srcList = document.getElementById("rig-sources-list");
  if (p.rig_sources && p.rig_sources.length > 0) {
    srcWrap.classList.remove("hidden");
    srcList.innerHTML = p.rig_sources.map((s) => `<span class="source-pill">${escapeHtml(s)}</span>`).join("");
  } else {
    srcWrap.classList.add("hidden");
  }
}

// ---------------------------------------------------------------------------
// Rig & User IR Modal
// ---------------------------------------------------------------------------
function renderRigModal() {
  const gList = document.getElementById("guitar-profiles-list");
  gList.innerHTML = state.guitarProfiles
    .map(
      (g) => `
    <div class="profile-item">
      <div>
        <strong>${escapeHtml(g.name)}</strong>
        <small>${escapeHtml(g.pickups)} • ${escapeHtml(g.tuning)} ${g.scale_notes ? "— " + escapeHtml(g.scale_notes) : ""}</small>
      </div>
      <button class="btn btn-xs btn-danger-ghost" data-del-gtr="${g.id}">Remove</button>
    </div>`
    )
    .join("");
  gList.querySelectorAll("[data-del-gtr]").forEach((btn) => {
    btn.onclick = async () => {
      try {
        await api(`/api/profiles/guitar/${btn.dataset.delGtr}`, { method: "DELETE" });
        renderRigModal();
      } catch (e) {
        toast(e.message);
      }
    };
  });

  const oList = document.getElementById("output-profiles-list");
  oList.innerHTML = state.outputProfiles
    .map(
      (o) => `
    <div class="profile-item">
      <div>
        <strong>${escapeHtml(o.name)}</strong>
        <small>Mode: ${escapeHtml(o.mode)} • CAB Sim: ${o.cab_sim_enabled ? "ON" : "OFF"} ${o.notes ? "— " + escapeHtml(o.notes) : ""}</small>
      </div>
      <button class="btn btn-xs btn-danger-ghost" data-del-out="${o.id}">Remove</button>
    </div>`
    )
    .join("");
  oList.querySelectorAll("[data-del-out]").forEach((btn) => {
    btn.onclick = async () => {
      try {
        await api(`/api/profiles/output/${btn.dataset.delOut}`, { method: "DELETE" });
        renderRigModal();
      } catch (e) {
        toast(e.message);
      }
    };
  });

  const ampGrid = document.getElementById("user-amps-grid");
  if (ampGrid) {
    ampGrid.innerHTML = state.userAmps
      .map(
        (ua) => `
      <div class="ir-row" data-slot="${ua.slot}">
        <span class="ir-slot-tag amp-slot-tag">AMP-${ua.slot}</span>
        <input class="amp-name" type="text" placeholder="GE200 Name (e.g. CALI DUAL 1)" value="${escapeHtml(ua.name)}" />
        <input class="amp-proto" type="text" placeholder="Real Amp Prototype" value="${escapeHtml(ua.prototype)}" />
        <input class="amp-gain" type="text" placeholder="Clean / Crunch / High-Gain" value="${escapeHtml(ua.gain_style)}" />
        <input class="amp-desc" type="text" placeholder="Character / notes for AI" value="${escapeHtml(ua.description)}" />
        <button class="btn btn-xs btn-primary amp-save">Save</button>
      </div>`
      )
      .join("");
    ampGrid.querySelectorAll(".ir-row").forEach((row) => {
      row.querySelector(".amp-save").onclick = async () => {
        const slot = Number(row.dataset.slot);
        await api(`/api/user-amps/${slot}`, {
          method: "PUT",
          body: {
            name: row.querySelector(".amp-name").value.trim(),
            prototype: row.querySelector(".amp-proto").value.trim(),
            gain_style: row.querySelector(".amp-gain").value.trim(),
            description: row.querySelector(".amp-desc").value.trim(),
          },
        });
        toast(`Saved User AMP-${slot} (#${55 + slot})`);
      };
    });
  }

  const irGrid = document.getElementById("user-irs-grid");
  irGrid.innerHTML = state.userIRs
    .map(
      (ir) => `
    <div class="ir-row" data-slot="${ir.slot}">
      <span class="ir-slot-tag">IR-${ir.slot}</span>
      <input class="ir-name" type="text" placeholder="IR Name (e.g. OwnHammer 412 V30)" value="${escapeHtml(ir.name)}" />
      <input class="ir-speaker" type="text" placeholder="Speaker" value="${escapeHtml(ir.speaker)}" />
      <input class="ir-mic" type="text" placeholder="Mic" value="${escapeHtml(ir.mic)}" />
      <input class="ir-desc" type="text" placeholder="Character / notes for AI" value="${escapeHtml(ir.description)}" />
      <button class="btn btn-xs btn-primary ir-save">Save</button>
    </div>`
    )
    .join("");
  irGrid.querySelectorAll(".ir-row").forEach((row) => {
    row.querySelector(".ir-save").onclick = async () => {
      const slot = Number(row.dataset.slot);
      await api(`/api/user-irs/${slot}`, {
        method: "PUT",
        body: {
          name: row.querySelector(".ir-name").value.trim(),
          speaker: row.querySelector(".ir-speaker").value.trim(),
          mic: row.querySelector(".ir-mic").value.trim(),
          description: row.querySelector(".ir-desc").value.trim(),
        },
      });
      toast(`Saved User IR-${slot}`);
    };
  });
}

// ---------------------------------------------------------------------------
// GE200 Hardware Bank Browser (P001..P200) & ZIP Backup
// ---------------------------------------------------------------------------
async function loadHwBank() {
  try {
    const data = await api("/api/usb/bank");
    state.hwBank.slots = data.slots || [];
    state.hwBank.syncedCount = data.synced_count || 0;
    state.hwBank.usedCount = data.used_count || 0;
    state.hwBank.emptyCount = data.empty_count || 0;
    renderBankModal();
  } catch (e) {
    toast(`Failed to load GE200 memory: ${e.message}`);
  }
}

const BLOCK_SHORT_LABELS = {
  fx: "FX",
  ds: "DS",
  amp: "AMP",
  cab: "CAB",
  ns: "NS",
  eq: "EQ",
  mod: "MOD",
  delay: "DLY",
  reverb: "REV",
};

function renderBankModal() {
  const { slots, syncedCount, usedCount, emptyCount, query, filter, selectedSlots } = state.hwBank;
  const statsEl = document.getElementById("bank-stats-pill");
  if (statsEl) {
    statsEl.textContent =
      syncedCount < 200
        ? `Syncing ${syncedCount}/200 • ${usedCount} Used • ${emptyCount} Empty`
        : `${usedCount} Used • ${emptyCount} Empty (200/200 Synced)`;
  }

  const filterBtns = document.querySelectorAll("#bank-filter-group .seg-btn");
  filterBtns.forEach((btn) => {
    const f = btn.dataset.filter;
    btn.classList.toggle("active", f === filter);
    if (f === "all") btn.textContent = `All (${syncedCount})`;
    else if (f === "used") btn.textContent = `Used (${usedCount})`;
    else if (f === "empty") btn.textContent = `Empty (${emptyCount})`;
  });

  const impBtn = document.getElementById("btn-bank-import-selected");
  if (impBtn) {
    impBtn.textContent = `Import Selected (${selectedSlots.size})`;
    impBtn.disabled = selectedSlots.size === 0;
  }

  const backupAllBtn = document.getElementById("btn-bank-backup-all");
  const backupUsedBtn = document.getElementById("btn-bank-backup-used");
  if (backupAllBtn) backupAllBtn.disabled = syncedCount === 0;
  if (backupUsedBtn) backupUsedBtn.disabled = usedCount === 0;

  const q = query.trim().toLowerCase();
  const filtered = slots.filter((item) => {
    if (filter === "used" && item.is_empty) return false;
    if (filter === "empty" && !item.is_empty) return false;
    if (!q) return true;
    const hay = [
      `p${String(item.slot).padStart(3, "0")}`,
      String(item.slot),
      item.name,
      item.amp_code,
      item.amp_prototype,
      item.cab_code,
      item.cab_prototype,
      ...(item.enabled_blocks || []),
    ]
      .join(" ")
      .toLowerCase();
    return q.split(/\s+/).every((tok) => hay.includes(tok));
  });

  const list = document.getElementById("bank-slots-list");
  if (!list) return;
  if (syncedCount === 0) {
    list.innerHTML = `<div class="bank-empty-state">Waiting for GE200 preset table sync (0xA5)… Connect USB and wait a few seconds.</div>`;
    return;
  }
  if (filtered.length === 0) {
    list.innerHTML = `<div class="bank-empty-state">No hardware slots match "${escapeHtml(query)}".</div>`;
    return;
  }

  const activeHwSlot = state.usb?.hw_active_slot;
  list.innerHTML = "";
  for (const item of filtered) {
    const isActive = item.slot === activeHwSlot;
    const isChecked = selectedSlots.has(item.slot);
    const row = document.createElement("div");
    row.className = `bank-row ${isActive ? "is-active" : ""} ${item.is_empty ? "is-empty" : ""}`;

    const ampLabel = item.amp_enabled ? item.amp_code : "AMP OFF";
    const cabLabel = item.cab_enabled ? item.cab_code : "CAB OFF";
    const ampIcon = renderGearSvg("amp", item.amp_id, getGearCtx("amp", item.amp_id), { enabled: item.amp_enabled, size: "mini" });
    const cabIcon = renderGearSvg("cab", item.cab_id, getGearCtx("cab", item.cab_id), { enabled: item.cab_enabled, size: "mini" });
    const chipsHtml = (item.enabled_blocks || [])
      .map((bk) => {
        const bdef = getBlockDef(bk);
        const col = bdef?.color || "#64748b";
        return `<span class="bank-mini-chip" style="border-color:${col}66;color:${col}">${BLOCK_SHORT_LABELS[bk] || bk.toUpperCase()}</span>`;
      })
      .join("");

    row.innerHTML = `
      <input type="checkbox" class="preset-select-cb bank-cb" ${isChecked ? "checked" : ""} />
      <span class="preset-slot-badge bank-slot-num">P${String(item.slot).padStart(3, "0")}</span>
      <div class="bank-name-col">
        <div class="bank-name-line">
          <span class="bank-preset-name">${escapeHtml(item.name)}</span>
          ${isActive ? `<span class="section-badge badge-live">ON PEDAL</span>` : ""}
          ${item.in_library ? `<span class="section-badge badge-inlib">IN LIB</span>` : ""}
        </div>
        <div class="bank-gear-line">
          <span class="bank-gear-thumbs">${ampIcon}${cabIcon}</span>
          <span>${escapeHtml(ampLabel)} → ${escapeHtml(cabLabel)}</span>
        </div>
      </div>
      <div class="bank-block-chips">${chipsHtml || `<span class="bank-muted">Bypassed</span>`}</div>
      <div class="bank-row-actions">
        <button class="btn btn-xs btn-ghost bank-btn-switch" title="Switch physical GE200 to P${String(item.slot).padStart(3, "0")}">Switch</button>
        <button class="btn btn-xs btn-secondary bank-btn-import" title="Import into Studio Library">Import</button>
        <button class="btn btn-xs btn-ghost bank-btn-mo" title="Download P${String(item.slot).padStart(3, "0")}-${escapeHtml(item.name)}.mo">.mo</button>
      </div>
    `;

    row.querySelector(".bank-cb").onchange = (e) => {
      if (e.target.checked) selectedSlots.add(item.slot);
      else selectedSlots.delete(item.slot);
      if (impBtn) {
        impBtn.textContent = `Import Selected (${selectedSlots.size})`;
        impBtn.disabled = selectedSlots.size === 0;
      }
    };

    row.querySelector(".bank-btn-switch").onclick = async () => {
      try {
        await api("/api/usb/select-slot", { method: "POST", body: { slot: item.slot, pull: false } });
        toast(`Switched GE200 to P${String(item.slot).padStart(3, "0")}: ${item.name}`);
        await loadHwBank();
      } catch (e) {
        toast(`Switch failed: ${e.message}`);
      }
    };

    row.querySelector(".bank-btn-import").onclick = async () => {
      try {
        await api("/api/usb/bank/import", { method: "POST", body: { slots: [item.slot] } });
        toast(`Imported P${String(item.slot).padStart(3, "0")} "${item.name}" to Library`);
        await loadHwBank();
      } catch (e) {
        toast(`Import failed: ${e.message}`);
      }
    };

    row.querySelector(".bank-btn-mo").onclick = () => {
      window.location.href = `/api/usb/bank/${item.slot}/export.mo`;
    };

    list.appendChild(row);
  }
}

// ---------------------------------------------------------------------------
// File Import / Export & Event Wiring
// ---------------------------------------------------------------------------
async function importMoFiles(fileList) {
  if (!fileList || fileList.length === 0) return;
  const fd = new FormData();
  for (const f of fileList) fd.append("files", f);
  try {
    const res = await api("/api/mo/import", { method: "POST", body: fd });
    if (res.imported?.length) {
      toast(`Imported ${res.imported.length} .mo preset(s)`);
    }
    if (res.errors?.length) {
      toast(`Import error: ${res.errors[0].error}`);
    }
  } catch (e) {
    toast(`Import failed: ${e.message}`);
  }
}

function wireEvents() {
  // USB Live Hardware Controls
  document.getElementById("btn-usb-toggle").onclick = async () => {
    try {
      if (state.usb?.connected || state.usb?.reconnecting || state.usb?.needs_replug) {
        await api("/api/usb/disconnect", { method: "POST" });
        toast("Disconnected GE200 USB (Mooer Studio can connect now)");
      } else {
        toast("Connecting to Mooer GE200 USB HID…");
        await api("/api/usb/connect", { method: "POST" });
        toast("Connected live to Mooer GE200!");
      }
    } catch (e) {
      let msg = e.message;
      try {
        msg = JSON.parse(e.message).detail || msg;
      } catch {}
      toast(`USB Error: ${msg}`);
    }
  };

  document.getElementById("toggle-usb-live-sync").onchange = async (e) => {
    await api("/api/usb/live-sync", { method: "POST", body: { enabled: e.target.checked } });
    toast(`Live Edits to GE200: ${e.target.checked ? "ON" : "OFF"}`);
  };

  document.getElementById("toggle-usb-follow").onchange = async (e) => {
    await api("/api/usb/live-sync", { method: "POST", body: { follow_hardware: e.target.checked } });
    toast(`Follow GE200 (HW → UI): ${e.target.checked ? "ON" : "OFF"}`);
  };

  document.getElementById("toggle-usb-auto-audition").onchange = async (e) => {
    await api("/api/usb/live-sync", { method: "POST", body: { auto_audition: e.target.checked } });
    toast(`Auto-Audition on Click: ${e.target.checked ? "ON" : "OFF"}`);
  };

  document.getElementById("btn-usb-select-slot").onclick = async () => {
    const hwSlotSel = document.getElementById("usb-hw-slot-select");
    const rawSlot = !hwSlotSel.classList.contains("hidden")
      ? hwSlotSel.value
      : document.getElementById("usb-hw-slot").value;
    const slot = Math.max(1, Math.min(200, Number(rawSlot) || 1));
    try {
      const res = await api("/api/usb/select-slot", { method: "POST", body: { slot, pull: true } });
      const name = res.preset?.name || `P${String(slot).padStart(3, "0")}`;
      toast(`Loaded GE200 P${String(slot).padStart(3, "0")}: ${name}`);
    } catch (e) {
      toast(`Switch failed: ${e.message}`);
    }
  };

  document.getElementById("btn-usb-pull").onclick = async () => {
    try {
      const res = await api("/api/usb/pull", { method: "POST" });
      const verb = res.updated ? "Updated" : "Pulled";
      toast(`${verb} P${String(res.hw_slot).padStart(3, "0")} "${res.preset.data.name}" from GE200!`);
    } catch (e) {
      toast(`Pull failed: ${e.message}`);
    }
  };

  // Sidebar Bulk Select & Delete
  document.getElementById("btn-toggle-select-mode").onclick = () => {
    state.selectMode = !state.selectMode;
    if (!state.selectMode) state.selectedIds.clear();
    renderSidebar();
  };

  document.getElementById("btn-bulk-all").onclick = () => {
    for (const p of getFilteredPresets()) state.selectedIds.add(p.id);
    renderSidebar();
  };

  document.getElementById("btn-bulk-none").onclick = () => {
    state.selectedIds.clear();
    renderSidebar();
  };

  document.getElementById("btn-bulk-delete").onclick = async () => {
    const ids = Array.from(state.selectedIds);
    if (ids.length === 0) return;
    if (!confirm(`Delete ${ids.length} selected preset(s)?`)) return;
    await api("/api/presets/bulk-delete", { method: "POST", body: { ids } });
    state.selectedIds.clear();
    state.selectMode = false;
    toast(`Deleted ${ids.length} preset(s)`);
  };

  document.getElementById("btn-usb-push").onclick = async () => {
    const p = activePreset();
    if (!p) return;
    try {
      await api(`/api/usb/push/${p.id}`, { method: "POST", body: { full_push: true } });
      toast(`Pushed "${p.data.name}" live to GE200!`);
    } catch (e) {
      toast(`Push failed: ${e.message}`);
    }
  };

  document.getElementById("btn-usb-save-hw").onclick = async () => {
    const p = activePreset();
    if (!p) return;
    const slotStr = `P${String(p.slot).padStart(3, "0")}`;
    if (!confirm(`Permanently save "${p.data.name}" to GE200 hardware slot ${slotStr}?`)) return;
    try {
      await api(`/api/usb/save-to-hardware/${p.id}`, { method: "POST", body: { slot: p.slot } });
      toast(`Saved "${p.data.name}" to GE200 ${slotStr}!`);
    } catch (e) {
      toast(`Hardware save failed: ${e.message}`);
    }
  };

  document.getElementById("btn-sync-hw-irs").onclick = async () => {
    try {
      const res = await api("/api/usb/sync-ir-names", { method: "POST" });
      renderRigModal();
      toast(`Synced ${res.updated_slots.length} User IR slot(s) from GE200`);
    } catch (e) {
      toast(`IR sync failed: ${e.message}`);
    }
  };

  document.getElementById("btn-sync-hw-amps").onclick = async () => {
    try {
      const res = await api("/api/usb/sync-amp-names", { method: "POST" });
      renderRigModal();
      toast(`Synced ${res.updated_slots.length} User AMP slot(s) from GE200`);
    } catch (e) {
      toast(`AMP sync failed: ${e.message}`);
    }
  };

  // Keep EQ SVG curve 1:1 pixel-sharp on window / ultrawide monitor resize
  const eqWrapEl = document.getElementById("eq-visualizer-wrap");
  if (eqWrapEl && typeof ResizeObserver !== "undefined") {
    new ResizeObserver(() => {
      if (state.selectedBlock === "eq" && !eqWrapEl.classList.contains("hidden")) {
        const p = activePreset();
        if (p) {
          const eqBlk = p.data.blocks.eq;
          renderEqCurve(getModelDef("eq", eqBlk.model), eqBlk, p.data.eq_freqs);
        }
      }
    }).observe(eqWrapEl);
  }

  // Topbar Rig selectors
  document.getElementById("active-guitar-select").onchange = async (e) => {
    await api("/api/settings", { method: "PATCH", body: { active_guitar_profile_id: e.target.value } });
    toast("Active guitar profile updated for AI");
  };
  document.getElementById("active-output-select").onchange = async (e) => {
    await api("/api/settings", { method: "PATCH", body: { active_output_profile_id: e.target.value } });
    toast("Active output profile updated for AI");
  };

  // Platform-aware Undo/Redo tooltips (Ctrl+Z / Ctrl+Y on Windows/Linux, Cmd+Z / Cmd+Shift+Z on macOS)
  const isMac = /Mac|iPhone|iPad/i.test(navigator.platform || navigator.userAgent || "");
  document.getElementById("btn-undo").title = isMac ? "Undo (Cmd+Z)" : "Undo (Ctrl+Z)";
  document.getElementById("btn-redo").title = isMac ? "Redo (Cmd+Shift+Z)" : "Redo (Ctrl+Y / Ctrl+Shift+Z)";

  // Undo / Redo
  document.getElementById("btn-undo").onclick = async () => {
    const p = activePreset();
    if (p) await api(`/api/presets/${p.id}/undo`, { method: "POST" });
  };
  document.getElementById("btn-redo").onclick = async () => {
    const p = activePreset();
    if (p) await api(`/api/presets/${p.id}/redo`, { method: "POST" });
  };

  // Searchable Model Picker events
  document.getElementById("editor-model-trigger").onclick = () => {
    if (modelPickerOpen) closeModelPicker();
    else openModelPicker();
  };
  document.getElementById("model-picker-search").oninput = (e) => {
    modelPickerHighlightIdx = 0;
    renderModelPickerList(e.target.value);
  };
  document.getElementById("model-picker-search").onkeydown = (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (modelPickerFiltered.length > 0) {
        modelPickerHighlightIdx = (modelPickerHighlightIdx + 1) % modelPickerFiltered.length;
        renderModelPickerList(e.target.value);
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (modelPickerFiltered.length > 0) {
        modelPickerHighlightIdx = (modelPickerHighlightIdx - 1 + modelPickerFiltered.length) % modelPickerFiltered.length;
        renderModelPickerList(e.target.value);
      }
    } else if (e.key === "Enter") {
      e.preventDefault();
      const chosen = modelPickerFiltered[modelPickerHighlightIdx];
      if (chosen) selectModelFromPicker(chosen.id);
    } else if (e.key === "Escape") {
      e.preventDefault();
      closeModelPicker();
      document.getElementById("editor-model-trigger")?.focus();
    }
  };
  document.addEventListener("pointerdown", (e) => {
    if (modelPickerOpen && !document.getElementById("model-picker-wrap")?.contains(e.target)) {
      closeModelPicker();
    }
  });

  // Keyboard Undo/Redo (Ctrl+Z, Ctrl+Shift+Z, Ctrl+Y) & Escape to close modals/popovers
  window.addEventListener("keydown", async (e) => {
    if (e.key === "Escape") {
      if (modelPickerOpen) {
        closeModelPicker();
        return;
      }
      const rigModal = document.getElementById("rig-modal");
      const bankModal = document.getElementById("bank-modal");
      const hadModal = (rigModal && !rigModal.classList.contains("hidden")) || (bankModal && !bankModal.classList.contains("hidden"));
      rigModal?.classList.add("hidden");
      bankModal?.classList.add("hidden");
      if (!hadModal && chatController?.isOpen()) {
        chatController.setOpen(false);
      }
      return;
    }
    const keyLower = e.key.toLowerCase();
    if ((e.metaKey || e.ctrlKey) && (keyLower === "z" || keyLower === "y")) {
      if (["INPUT", "TEXTAREA"].includes(document.activeElement?.tagName)) return;
      e.preventDefault();
      const p = activePreset();
      if (!p) return;
      if (keyLower === "y" || e.shiftKey) await api(`/api/presets/${p.id}/redo`, { method: "POST" });
      else await api(`/api/presets/${p.id}/undo`, { method: "POST" });
    }
  });

  // A/B Compare
  document.getElementById("btn-ab-save-a").onclick = async () => {
    const p = activePreset();
    if (!p) return;
    await api(`/api/presets/${p.id}/ab/A/save`, { method: "POST" });
    toast("Stored snapshot A");
  };
  document.getElementById("btn-ab-save-b").onclick = async () => {
    const p = activePreset();
    if (!p) return;
    await api(`/api/presets/${p.id}/ab/B/save`, { method: "POST" });
    toast("Stored snapshot B");
  };
  document.getElementById("btn-ab-load-a").onclick = async () => {
    const p = activePreset();
    if (!p) return;
    await api(`/api/presets/${p.id}/ab/A/recall`, { method: "POST" });
    toast("Recalled snapshot A");
  };
  document.getElementById("btn-ab-load-b").onclick = async () => {
    const p = activePreset();
    if (!p) return;
    await api(`/api/presets/${p.id}/ab/B/recall`, { method: "POST" });
    toast("Recalled snapshot B");
  };

  // Import / Export .mo
  const fileInput = document.getElementById("file-import-mo");
  document.getElementById("btn-import-mo").onclick = () => fileInput.click();
  fileInput.onchange = () => {
    importMoFiles(fileInput.files);
    fileInput.value = "";
  };

  document.getElementById("btn-export-mo").onclick = async () => {
    const p = activePreset();
    if (!p) return;
    await api(`/api/presets/${p.id}/export-to-disk`, { method: "POST" });
    window.location.href = `/api/presets/${p.id}/export.mo`;
    toast(`Exported P${String(p.slot).padStart(3, "0")}-${p.data.name}.mo`);
  };

  // Collapsible Preset Library sidebar (persisted in localStorage)
  const workspaceEl = document.querySelector(".workspace");
  const sidebarToggleBtn = document.getElementById("btn-sidebar-toggle");
  const applySidebarCollapsed = (collapsed) => {
    workspaceEl?.classList.toggle("sidebar-collapsed", collapsed);
    if (sidebarToggleBtn) {
      sidebarToggleBtn.classList.toggle("is-collapsed", collapsed);
      sidebarToggleBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
      sidebarToggleBtn.title = collapsed ? "Show Preset Library" : "Hide Preset Library";
    }
    try {
      localStorage.setItem("ai_mooer_sidebar_collapsed", collapsed ? "1" : "0");
    } catch {}
  };
  applySidebarCollapsed(localStorage.getItem("ai_mooer_sidebar_collapsed") === "1");
  if (sidebarToggleBtn) {
    sidebarToggleBtn.onclick = () => {
      applySidebarCollapsed(!workspaceEl?.classList.contains("sidebar-collapsed"));
    };
  }

  // Collapsible bottom cards (Performance & Metadata/AI Notes)
  const collapseMap = {
    perf: { cardId: "card-perf", key: "ai_mooer_perf_collapsed" },
    notes: { cardId: "card-notes", key: "ai_mooer_notes_collapsed" },
  };
  document.querySelectorAll(".card-collapse-btn").forEach((btn) => {
    const cfg = collapseMap[btn.dataset.collapseTarget];
    const card = cfg ? document.getElementById(cfg.cardId) : null;
    if (!card) return;
    const applyCollapsed = (collapsed) => {
      card.classList.toggle("is-collapsed", collapsed);
      btn.setAttribute("aria-expanded", collapsed ? "false" : "true");
      try {
        localStorage.setItem(cfg.key, collapsed ? "1" : "0");
      } catch {}
    };
    applyCollapsed(localStorage.getItem(cfg.key) === "1");
    btn.onclick = () => applyCollapsed(!card.classList.contains("is-collapsed"));
  });

  // Whole-sidebar drag-and-drop overlay (only triggered when dragging external files)
  const sidebarEl = document.getElementById("preset-sidebar");
  const dropOverlay = document.getElementById("sidebar-drop-overlay");
  if (sidebarEl && dropOverlay) {
    let fileDragDepth = 0;
    const isFileDrag = (e) => Array.from(e.dataTransfer?.types || []).includes("Files");
    sidebarEl.addEventListener("dragenter", (e) => {
      if (!isFileDrag(e)) return;
      e.preventDefault();
      fileDragDepth += 1;
      dropOverlay.classList.remove("hidden");
    });
    sidebarEl.addEventListener("dragover", (e) => {
      if (!isFileDrag(e)) return;
      e.preventDefault();
    });
    sidebarEl.addEventListener("dragleave", (e) => {
      if (!isFileDrag(e)) return;
      fileDragDepth = Math.max(0, fileDragDepth - 1);
      if (fileDragDepth === 0) dropOverlay.classList.add("hidden");
    });
    sidebarEl.addEventListener("drop", (e) => {
      if (!isFileDrag(e)) return;
      e.preventDefault();
      fileDragDepth = 0;
      dropOverlay.classList.add("hidden");
      if (e.dataTransfer?.files?.length) importMoFiles(e.dataTransfer.files);
    });
  }

  // Library search & new/dup/del
  document.getElementById("library-search").oninput = (e) => {
    state.searchQuery = e.target.value;
    renderSidebar();
  };

  document.getElementById("btn-new-preset").onclick = async () => {
    const usedSlots = new Set(state.presets.map((p) => p.slot));
    let nextSlot = 151;
    while (usedSlots.has(nextSlot) && nextSlot < 200) nextSlot++;
    await api("/api/presets", { method: "POST", body: { name: "NEW TONE", slot: nextSlot } });
    toast(`Created preset at slot P${String(nextSlot).padStart(3, "0")}`);
  };

  document.getElementById("btn-dup-preset").onclick = async () => {
    const p = activePreset();
    if (!p) return;
    await api(`/api/presets/${p.id}/duplicate`, { method: "POST", body: {} });
    toast("Preset duplicated");
  };

  document.getElementById("btn-del-preset").onclick = async () => {
    const p = activePreset();
    if (!p) return;
    if (!confirm(`Delete preset "${p.data.name}"?`)) return;
    await api(`/api/presets/${p.id}`, { method: "DELETE" });
    toast("Preset deleted");
  };

  // Patch Strip inputs
  document.getElementById("preset-slot").onchange = (e) => {
    const slot = Math.max(1, Math.min(200, Number(e.target.value) || 151));
    patchActivePreset({ slot }, true);
  };
  document.getElementById("preset-name").onchange = (e) => {
    const name = e.target.value.trim().toUpperCase().slice(0, 14) || "UNTITLED";
    patchActivePreset({ data: { name } }, true);
  };
  let volUndoPending = true;
  const volSlider = document.getElementById("preset-vol-slider");
  volSlider.addEventListener("pointerdown", () => {
    volUndoPending = true;
  });
  volSlider.oninput = (e) => {
    const v = Number(e.target.value);
    document.getElementById("preset-vol-val").textContent = v;
    const shouldRecord = volUndoPending;
    volUndoPending = false;
    patchActivePreset({ data: { preset_vol: v } }, false, shouldRecord);
  };
  volSlider.onchange = (e) => {
    const v = Number(e.target.value);
    const shouldRecord = volUndoPending;
    volUndoPending = true;
    patchActivePreset({ data: { preset_vol: v } }, true, shouldRecord);
  };
  document.getElementById("preset-bpm").onchange = (e) => {
    const bpm = Math.max(40, Math.min(260, Number(e.target.value) || 120));
    patchActivePreset({ data: { bpm } }, true);
  };
  document.getElementById("btn-tap-tempo").onclick = () => {
    const now = performance.now();
    const taps = state.tapTimestamps.filter((t) => now - t < 2500);
    taps.push(now);
    state.tapTimestamps = taps.slice(-5);
    if (state.tapTimestamps.length >= 2) {
      let sum = 0;
      for (let i = 1; i < state.tapTimestamps.length; i++) {
        sum += state.tapTimestamps[i] - state.tapTimestamps[i - 1];
      }
      const avgMs = sum / (state.tapTimestamps.length - 1);
      const bpm = Math.max(40, Math.min(260, Math.round(60000 / avgMs)));
      document.getElementById("preset-bpm").value = bpm;
      patchActivePreset({ data: { bpm } }, true);
    }
  };
  document.getElementById("toggle-auto-export").onchange = async (e) => {
    await api("/api/settings", { method: "PATCH", body: { auto_export_mo: e.target.checked } });
  };

  // Metadata fields
  const bindMeta = (id, key, transform = (v) => v) => {
    document.getElementById(id).onchange = (e) => {
      patchActivePreset({ [key]: transform(e.target.value) }, true);
    };
  };
  bindMeta("meta-artist", "artist", (v) => v.trim());
  bindMeta("meta-song", "song", (v) => v.trim());
  bindMeta("meta-section", "section");
  bindMeta("meta-song-set", "song_set", (v) => v.trim());
  bindMeta("meta-tags", "tags", (v) => v.split(",").map((t) => t.trim()).filter(Boolean));
  bindMeta("meta-ai-notes", "ai_notes");

  // GE200 Bank Browser Modal
  const bankModal = document.getElementById("bank-modal");
  document.getElementById("btn-hw-bank-modal").onclick = async () => {
    bankModal.classList.remove("hidden");
    await loadHwBank();
    document.getElementById("bank-search")?.focus();
  };
  document.getElementById("btn-close-bank-modal").onclick = () => bankModal.classList.add("hidden");
  bankModal.onclick = (e) => {
    if (e.target === bankModal) bankModal.classList.add("hidden");
  };
  document.getElementById("bank-search").oninput = (e) => {
    state.hwBank.query = e.target.value;
    renderBankModal();
  };
  document.querySelectorAll("#bank-filter-group .seg-btn").forEach((btn) => {
    btn.onclick = () => {
      state.hwBank.filter = btn.dataset.filter || "all";
      renderBankModal();
    };
  });
  document.getElementById("btn-bank-import-selected").onclick = async () => {
    const slots = Array.from(state.hwBank.selectedSlots).sort((a, b) => a - b);
    if (!slots.length) return;
    try {
      const res = await api("/api/usb/bank/import", { method: "POST", body: { slots } });
      state.hwBank.selectedSlots.clear();
      toast(`Imported ${res.count} preset(s) from GE200 memory`);
      await loadHwBank();
    } catch (e) {
      toast(`Batch import failed: ${e.message}`);
    }
  };
  document.getElementById("btn-bank-backup-used").onclick = () => {
    window.location.href = "/api/usb/bank/backup.zip?only_used=true";
    toast("Downloading GE200 Used Presets Backup (.zip)…");
  };
  document.getElementById("btn-bank-backup-all").onclick = () => {
    window.location.href = "/api/usb/bank/backup.zip?only_used=false";
    toast("Downloading Full GE200 200-Slot Backup (.zip)…");
  };

  // Rig Modal
  const modal = document.getElementById("rig-modal");
  document.getElementById("btn-rig-modal").onclick = () => {
    renderRigModal();
    modal.classList.remove("hidden");
  };
  document.getElementById("btn-close-rig-modal").onclick = () => modal.classList.add("hidden");
  modal.onclick = (e) => {
    if (e.target === modal) modal.classList.add("hidden");
  };

  document.querySelectorAll(".modal-tab").forEach((tab) => {
    tab.onclick = () => {
      document.querySelectorAll(".modal-tab").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      tab.classList.add("active");
      document.getElementById(`tab-${tab.dataset.tab}`).classList.add("active");
    };
  });

  document.getElementById("form-add-guitar").onsubmit = async (e) => {
    e.preventDefault();
    const name = document.getElementById("new-gtr-name").value.trim();
    const pickups = document.getElementById("new-gtr-pickups").value.trim();
    const tuning = document.getElementById("new-gtr-tuning").value.trim();
    const scale_notes = document.getElementById("new-gtr-notes").value.trim();
    const id = "gtr-" + Date.now().toString(36);
    await api("/api/profiles/guitar", { method: "POST", body: { id, name, pickups, tuning, scale_notes } });
    e.target.reset();
    renderRigModal();
    toast(`Added guitar profile: ${name}`);
  };

  document.getElementById("form-add-output").onsubmit = async (e) => {
    e.preventDefault();
    const name = document.getElementById("new-out-name").value.trim();
    const mode = document.getElementById("new-out-mode").value;
    const cab_sim_enabled = document.getElementById("new-out-cab").checked;
    const notes = document.getElementById("new-out-notes").value.trim();
    const id = "out-" + Date.now().toString(36);
    await api("/api/profiles/output", { method: "POST", body: { id, name, mode, cab_sim_enabled, notes } });
    e.target.reset();
    renderRigModal();
    toast(`Added output profile: ${name}`);
  };
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// ---------------------------------------------------------------------------
// Boot
// ---------------------------------------------------------------------------
async function init() {
  wireEvents();
  chatController = initChat({ api, toast });
  const [catalog, initialState] = await Promise.all([api("/api/catalog"), api("/api/state")]);
  state.catalog = catalog;
  applyServerState(initialState);
  connectWebSocket();
}

init().catch((err) => {
  console.error(err);
  toast(`Failed to boot Studio UI: ${err.message}`);
});
