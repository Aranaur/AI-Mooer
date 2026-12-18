# AI-Mooer — GE200 Tone Studio & Antigravity MCP

Modern dark studio UI, verified **Mooer GE200 (V2.0.3 / V2.0.4)** `.mo` binary codec, **bidirectional live USB HID driver (Windows & macOS)**, and **Antigravity IDE MCP Server** so you can design and tweak guitar tones using Antigravity with zero extra API keys.

## Features (Phase 1 & Phase 2 Live USB)
- **Bidirectional Live USB HID Control (Windows & macOS)**:
  - Connects directly to Mooer GE200 (`VID=0x0483`, `PID=0x5703`, Interface 3) over USB HID with real-time knob/block auto-sync (`0x90..0x99`, hardware-verified `[enabled, model, params...]`), full 512-byte live preset auditioning (`0x83`), pulling active tones off the pedal (`0x86`), hardware slot switching (`0x87`), and explicit saving to GE200 flash memory (`0xA8`).
  - **Follow GE200 (HW → UI)**: Physical knob turns, block toggles, and `VALUE` wheel / footswitch slot changes on the GE200 mirror live into Studio UI with TX-echo protection, wheel debounce, and a single reusable `LIVE` mirror slot (zero library spam).
  - **Auto-Sync Hardware User AMPs & User IRs**: Automatically reads all 10 User AMP / Tone Capture names (`0xE3`, model IDs `56–65`) and 10 User IR names (`0x85`, model IDs `27–36`) straight off the GE200 on connect, skipping `EMPTY` slots.
  - **Keep-Awake & Auto-Reconnect**: Prevents idle sleep during active USB sessions (`caffeinate` on macOS, `SetThreadExecutionState` on Windows) and auto-recovers after cable replug or 9V power cycle. *(Close official Mooer Studio before clicking **Connect USB**.)*
- **GE200 Hardware Memory Bank Browser (`P001–P200`) & 1-Click ZIP Backup**:
  - Browse all 200 synced hardware slots with instant search (slot, name, AMP, CAB, block), `All / Used / Empty` filters, active block indicators, single/batch import to your library, direct per-slot `.mo` download, and **1-click full or used-only `.zip` backup** (`presets/P###-NAME.mo` + `manifest.json`).
- **Verified GE200 V2.0.x `.mo` Codec**: Exact 2048-byte encoder/decoder with checksum, signal-chain order, 9 blocks, Custom EQ frequencies, Delay A/B times, CTRL/TAP, EXP/EXP2, and hardware-verified CAB mic (`0..9`), center, distance, and power tube (`0..4`).
- **Complete Dual-Named Catalog**: All **55 Stock Amps + 10 User AMP slots (`56–65`)**, **26 Stock Cabs + 10 User IR slots (`27–36`)**, 20 DS/OD, 8 FX/COMP, 3 NS, 4 EQ, 20 MOD, 8 Delay, and 7 Reverb models with real-world prototypes, tags, and sonic descriptions.
- **Modern Dark Studio Web UI (English, Retina-Ready)**:
  - Drag-and-drop 9-block signal chain with quick bypass LEDs & CTRL badges
  - Searchable Model Picker combobox (filter by Mooer code, real brand/prototype, tags, or your custom User AMP/IR names with keyboard `↑/↓/Enter`)
  - Studio SVG rotary knobs with clean **1-step Undo/Redo** per drag or scroll burst (`Ctrl+Z` / `Ctrl+Y` on Windows, `Cmd+Z` / `Cmd+Shift+Z` on macOS), interactive EQ curve visualizer, BPM Tap Tempo & Delay sync
  - Live USB Hardware Bar (`Live Edits`, `Follow GE200`, `Auto-Audition`, `HW Slot`, `GE200 Memory (200)`, `Pull from GE200`, `Push Live`, `Save to GE200 Slot`)
  - Smart Preset Library with search, tags, bulk select/delete, AI engineering notes, A/B compare, drag-and-drop `.mo` import & auto-export
  - **Guitar Profiles**, **Output Profiles** (Headphones / Monitors / FRFR / Amp FX Return with CAB OFF), **10-Slot User AMP Registry**, and **10-Slot User IR Registry**
- **Antigravity MCP Integration**: Ask Antigravity for any song/artist tone or live tweak — it researches the real rig, checks your guitar/output/User AMP/User IR setup (`get_rig_context`), inspects free slots on your pedal (`list_hw_presets`), updates the open Studio UI **and your live GE200 over USB** in real time, and exports a ready-to-import `.mo` file.
- **Built-in Local CLI AI Chat (`Claude` & `Antigravity`, Personal Local Use)**: Collapsible right-hand **AI Chat** panel (`Cmd/Ctrl+K`, docked 3rd column on wide screens, overlay drawer on narrower screens) that spawns your own unmodified, already-installed official `claude` (Claude Code) or `agy` (Google Antigravity CLI, for Gemini 4 models) in headless `stream-json` mode connected to `ai-mooer-mcp`. No tokens, cookies, or API keys are stored. Each CLI runs in an isolated gitignored workspace (`data/ai_runtime/`) with shell/file tools and `save_to_ge200_slot` disabled (flash saves always stay manual). Chat history persists in `data/chats.json` with native session resume and automatic transcript handoff when switching between Claude and Antigravity.

## Quick Start

### 1. Install dependencies & run Studio UI
```bash
uv sync --extra dev
uv run ai-mooer-studio
```
Then open **http://127.0.0.1:8765** in your browser.

### 2. Connect Antigravity IDE (MCP Server)
Copy `.agents/plugins/ai-mooer/mcp_config.example.json` to `.agents/plugins/ai-mooer/mcp_config.json` and set absolute paths for your OS. Antigravity discovers workspace plugins automatically when this folder is open — verify it under **Additional Options (`...`) → MCP Servers**.

**macOS / Linux:**
```json
{
  "mcpServers": {
    "ai-mooer-ge200": {
      "command": "/path/to/AI-Mooer/.venv/bin/ai-mooer-mcp",
      "args": [],
      "env": {
        "AI_MOOER_ROOT": "/path/to/AI-Mooer",
        "AI_MOOER_URL": "http://127.0.0.1:8765"
      }
    }
  }
}
```

**Windows:**
```json
{
  "mcpServers": {
    "ai-mooer-ge200": {
      "command": "D:\\_GitHub\\AI-Mooer\\.venv\\Scripts\\ai-mooer-mcp.exe",
      "args": [],
      "env": {
        "AI_MOOER_ROOT": "D:\\_GitHub\\AI-Mooer",
        "AI_MOOER_URL": "http://127.0.0.1:8765"
      }
    }
  }
}
```

*(If you also want `ai-mooer-ge200` available globally in every Antigravity workspace, add the same block to `~/.gemini/config/mcp_config.json`.)*

### 3. Optional: In-Browser AI Chat via Local CLIs *(personal local use)*
Install and sign in once to the official CLI(s) you already use:
- **Claude Code:** `claude` (run `/login` inside `claude`)
- **Antigravity CLI (Gemini 4 Neon / Carbon / Hydrogen):** `agy` (run `agy` once to sign in with Google)

AI-Mooer auto-detects both binaries on macOS, Linux, and Windows (or set `AI_MOOER_CLAUDE_BIN` / `AI_MOOER_AGY_BIN` for custom paths). Click **AI Chat** in the top bar (or press `Cmd/Ctrl+K`) to open the drawer.

### 4. Run Tests
```bash
uv run pytest
```
