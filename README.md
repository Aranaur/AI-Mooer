# AI-Mooer — GE200 Tone Studio & Antigravity MCP

Modern dark studio UI, verified **Mooer GE200 V2.0.3** `.mo` binary codec, and **Antigravity IDE MCP Server** so you can design and tweak guitar tones using your Gemini Pro subscription in Antigravity with zero extra API keys.

## Features (Phase 1 & Phase 2 Live USB)
- **Phase 2 Direct Live USB HID Control**: Connects directly to Mooer GE200 (`VID=0x0483`, `PID=0x5703`) over USB HID with real-time knob/block auto-sync (`0x90..0x99`), full 512-byte live preset auditioning (`0x83`), pulling active tones off the pedal (`0x86`), reading hardware User IR names (`0x85`), hardware slot switching (`0x87`), and explicit saving to GE200 flash memory (`0xA8`). *(Quit Mooer Studio with `Cmd+Q` before clicking **Connect USB**.)*
- **Verified GE200 V2.0.3 `.mo` Codec**: Exact 2048-byte encoder/decoder with checksum, signal-chain order, 9 blocks, Custom EQ frequencies, Delay A/B times, CTRL/TAP, EXP/EXP2, and CAB mic/center/distance/tube.
- **Complete Dual-Named Catalog**: All 55 Amps, 26 Stock Cabs + 10 User IR slots, 20 DS/OD, 8 FX/COMP, 3 NS, 4 EQ, 20 MOD, 8 Delay, and 7 Reverb models with real-world prototypes and sonic descriptions.
- **Modern Dark Studio Web UI (English, Retina-Ready)**:
  - Drag-and-drop 9-block signal chain with quick bypass LEDs & CTRL badges
  - Studio SVG rotary knobs, interactive EQ curve visualizer, BPM Tap Tempo & Delay sync
  - Live USB Hardware Bar (`Live Auto-Sync`, `HW Slot`, `Pull from GE200`, `Push Live`, `Save to GE200 Slot`)
  - Smart Preset Library with search, tags, AI engineering notes, Undo/Redo, A/B compare, drag-and-drop `.mo` import & auto-export
  - **Guitar Profiles**, **Output Profiles** (Headphones / Monitors / Amp FX Return with CAB OFF), and **10-Slot User IR Registry**
- **Antigravity MCP Integration**: Ask Antigravity for any song/artist tone or live tweak — it researches the real rig, checks your guitar/output/User IR setup, updates the open Studio UI **and your live GE200 over USB** in real time, and exports a ready-to-import `.mo` file.

## Quick Start

### 1. Install dependencies & run Studio UI
```bash
uv sync --extra dev
uv run ai-mooer-studio
```
Then open **http://127.0.0.1:8765** in your browser.

### 2. Connect Antigravity IDE (MCP Server)
Copy `.agents/plugins/ai-mooer/mcp_config.example.json` to `.agents/plugins/ai-mooer/mcp_config.json` and replace `/path/to/AI-Mooer` with the absolute path to your cloned repository. Antigravity discovers workspace plugins automatically when this folder is open — verify it under **Additional Options (`...`) → MCP Servers**.

If you also want `ai-mooer-ge200` available globally in every Antigravity workspace, copy the block below into `~/.gemini/config/mcp_config.json`:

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

### 3. Run Tests
```bash
uv run pytest
```
