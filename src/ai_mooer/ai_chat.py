"""Local CLI-backed AI Chat adapters (Claude Code & Antigravity CLI) and persistent ChatStore.

Spawns unmodified official CLI binaries installed and authenticated by the user
on their own machine. Never reads, extracts, or stores OAuth tokens or cookies.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator

log = logging.getLogger("ai_mooer.chat")

MCP_SERVER_NAME = "ai-mooer-ge200"

# All MCP tools exposed by ai_mooer.mcp_server EXCEPT save_to_ge200_slot (flash writes stay manual).
ALLOWED_MCP_TOOLS: tuple[str, ...] = (
    "get_rig_context",
    "search_ge200_gear",
    "get_ge200_catalog",
    "list_presets",
    "list_hw_presets",
    "get_active_preset",
    "create_tone_preset",
    "tweak_active_preset",
    "export_preset_mo",
    "usb_status",
    "usb_connect",
    "usb_disconnect",
    "pull_from_ge200",
    "push_to_ge200",
)
BLOCKED_MCP_TOOLS: tuple[str, ...] = ("save_to_ge200_slot",)

CLAUDE_MODELS: tuple[dict[str, str], ...] = (
    {"id": "default", "label": "Default"},
    {"id": "sonnet", "label": "Sonnet"},
    {"id": "opus", "label": "Opus"},
    {"id": "haiku", "label": "Haiku"},
)

AGY_MODELS: tuple[dict[str, str], ...] = (
    {"id": "default", "label": "Default"},
    {"id": "gemini-4-neon-medium", "label": "Gemini 4 Neon (Medium)"},
    {"id": "gemini-4-neon-high", "label": "Gemini 4 Neon (High)"},
    {"id": "gemini-4-carbon-medium", "label": "Gemini 4 Carbon (Medium)"},
    {"id": "gemini-4-hydrogen-medium", "label": "Gemini 4 Hydrogen (Medium)"},
)

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")

STREAM_LINE_LIMIT = 4 * 1024 * 1024  # 4 MB for large MCP catalog/preset JSON events
MAX_RAW_LOG_CHARS = 12_000
MAX_HANDOFF_MESSAGES = 16
MAX_HANDOFF_CHARS_PER_MSG = 1_200

_CHAT_SYSTEM_ADDENDUM = """

## Embedded Studio Chat Rules
- You are running inside the AI-Mooer Studio browser chat via the user's local CLI.
- Always respond in the **same language** the user writes in (e.g., Ukrainian when the user writes in Ukrainian, English when English).
- `save_to_ge200_slot` is intentionally disabled for safety. When the user asks to save a preset permanently to their GE200 flash memory, confirm the preset is ready in the library/live RAM and instruct them to click **Save to GE200 Slot** in the Studio toolbar.
- Do not ask to run shell commands or edit files on disk; rely strictly on the GE200 MCP tools and web search.
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _trim_raw_log(lines: list[str], limit: int = MAX_RAW_LOG_CHARS) -> str:
    text = "\n".join(lines).strip()
    if len(text) <= limit:
        return text
    return "...(truncated)...\n" + text[-limit:]


def pretty_tool_label(raw_name: str) -> str:
    """Strip verbose MCP prefixes for compact UI tool-call badges."""
    name = str(raw_name or "").strip()
    for prefix in (
        f"mcp__{MCP_SERVER_NAME}__",
        f"mcp_{MCP_SERVER_NAME}_",
        f"{MCP_SERVER_NAME}__",
        f"{MCP_SERVER_NAME}/",
    ):
        if name.startswith(prefix):
            return name[len(prefix) :]
    return name


def load_tone_engineer_prompt(root_dir: Path) -> str:
    """Load `.agents/skills/ge200-tone-engineer/SKILL.md` (without YAML frontmatter)."""
    skill_path = root_dir / ".agents" / "skills" / "ge200-tone-engineer" / "SKILL.md"
    body = ""
    if skill_path.exists():
        try:
            raw = skill_path.read_text(encoding="utf-8")
            if raw.startswith("---"):
                parts = raw.split("---", 2)
                body = parts[2].strip() if len(parts) == 3 else raw.strip()
            else:
                body = raw.strip()
        except Exception as exc:
            log.warning("Failed to read SKILL.md: %s", exc)
    if not body:
        body = (
            "You are an expert guitar tone engineer for Mooer GE200 (V2.0.3 / V2.0.4). "
            "Always call get_rig_context() first, verify exact model IDs via get_ge200_catalog/search_ge200_gear, "
            "and use create_tone_preset/tweak_active_preset to update the Studio UI."
        )
    return body + _CHAT_SYSTEM_ADDENDUM


def resolve_cli_binary(name: str, env_var: str) -> str | None:
    """Locate an installed CLI binary across macOS, Linux, and Windows standard paths."""
    override = os.environ.get(env_var, "").strip()
    if override:
        p = Path(override).expanduser()
        if p.is_file():
            return str(p)
        found = shutil.which(override)
        if found:
            return found

    found = shutil.which(name)
    if found:
        return found

    home = Path.home()
    candidates: list[Path] = []
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        localappdata = os.environ.get("LOCALAPPDATA")
        for suffix in (".exe", ".cmd", ".bat"):
            if appdata:
                candidates.append(Path(appdata) / "npm" / f"{name}{suffix}")
            candidates.append(home / ".local" / "bin" / f"{name}{suffix}")
            if localappdata:
                candidates.append(Path(localappdata) / "Programs" / name / f"{name}{suffix}")
                candidates.append(Path(localappdata) / "Programs" / "Antigravity" / f"{name}{suffix}")
                candidates.append(Path(localappdata) / "Antigravity" / f"{name}{suffix}")
    else:
        candidates.extend(
            [
                home / ".local" / "bin" / name,
                home / ".local" / "node" / "bin" / name,
                Path("/opt/homebrew/bin") / name,
                Path("/usr/local/bin") / name,
            ]
        )
        nvm_root = home / ".nvm" / "versions" / "node"
        if nvm_root.is_dir():
            for node_dir in sorted(nvm_root.iterdir(), reverse=True):
                candidates.append(node_dir / "bin" / name)

    for cand in candidates:
        try:
            if cand.is_file() and (sys.platform == "win32" or os.access(cand, os.X_OK)):
                return str(cand)
        except OSError:
            continue
    return None


def _build_child_env(binary: str, studio_url: str, root_dir: Path) -> dict[str, str]:
    """Build subprocess environment ensuring the binary's directory (and node) are on PATH."""
    env = os.environ.copy()
    bin_dirs = [str(Path(binary).resolve().parent), str(Path(binary).parent)]
    current_path = env.get("PATH", "")
    path_parts = [p for p in current_path.split(os.pathsep) if p]
    for d in reversed(bin_dirs):
        if d and d not in path_parts:
            path_parts.insert(0, d)
    env["PATH"] = os.pathsep.join(path_parts)
    env["AI_MOOER_URL"] = studio_url
    env["AI_MOOER_ROOT"] = str(root_dir)
    # Disable ANSI color codes where honored
    env.setdefault("NO_COLOR", "1")
    return env


def _wrap_windows_shim(argv: list[str]) -> list[str]:
    if sys.platform == "win32" and argv and argv[0].lower().endswith((".cmd", ".bat")):
        return ["cmd.exe", "/c", *argv]
    return argv


async def _terminate_process_tree(proc: asyncio.subprocess.Process) -> None:
    if proc.returncode is not None:
        return
    try:
        if sys.platform == "win32":
            killer = await asyncio.create_subprocess_exec(
                "taskkill",
                "/PID",
                str(proc.pid),
                "/T",
                "/F",
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            await killer.wait()
        else:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                await asyncio.wait_for(proc.wait(), timeout=1.5)
                return
            except asyncio.TimeoutError:
                os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        return
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    try:
        await asyncio.wait_for(proc.wait(), timeout=1.5)
    except Exception:
        pass


def build_handoff_prompt(prior_messages: list[dict[str, Any]], user_text: str) -> str:
    """Format compact transcript context when starting a fresh CLI session or switching providers."""
    relevant = [
        m for m in prior_messages if m.get("role") in ("user", "assistant") and str(m.get("content", "")).strip()
    ]
    if not relevant:
        return user_text
    recent = relevant[-MAX_HANDOFF_MESSAGES:]
    lines = ["[Previous conversation transcript for context]"]
    for msg in recent:
        role_label = "User" if msg["role"] == "user" else f"Assistant ({msg.get('provider', 'ai')})"
        body = str(msg.get("content", "")).strip()
        if len(body) > MAX_HANDOFF_CHARS_PER_MSG:
            body = body[:MAX_HANDOFF_CHARS_PER_MSG] + "…"
        lines.append(f"{role_label}: {body}")
    lines.append("[End of transcript]\n")
    lines.append(f"User: {user_text}")
    return "\n".join(lines)


def _friendly_cli_error(provider_id: str, exit_code: int | None, raw_error: str) -> str:
    lower = raw_error.lower()
    if provider_id == "claude" and any(
        tok in lower for tok in ("authentication_failed", "not logged in", "please run /login", "oauth", "401")
    ):
        return "Claude CLI is not signed in (or session expired). Open a terminal, run `claude`, and complete `/login`."
    if provider_id == "antigravity" and any(
        tok in lower
        for tok in ("not logged in", "not signed in", "unauthenticated", "authenticate", "sign in", "please log in", "401")
    ):
        return "Antigravity CLI is not signed in. Open a terminal and run `agy` once to sign in."
    if any(tok in lower for tok in ("rate limit", "quota", "429", "resource_exhausted", "overloaded")):
        return f"{provider_id.title()} CLI reported a rate/quota limit. Wait a moment or switch providers."
    lines = [ln.strip() for ln in raw_error.splitlines() if ln.strip()]
    cleaned = next(
        (ln for ln in lines if any(k in ln.lower() for k in ("critical error", "fatal:", "error:", "failed:"))),
        lines[-1] if lines else "",
    )
    if cleaned and len(cleaned) <= 280:
        return cleaned
    if cleaned:
        return cleaned[:277] + "…"
    return f"{provider_id.title()} CLI exited with code {exit_code}. Open Raw log for details."


@dataclass
class ParseState:
    session_id: str | None = None
    resolved_model: str | None = None
    saw_stream_deltas: bool = False
    emitted_any_text: bool = False
    needs_turn_break: bool = False
    seen_tool_ids: set[str] = field(default_factory=set)
    error_message: str | None = None
    raw_lines: list[str] = field(default_factory=list)
    tool_counter: int = 0


class CliChatProvider(ABC):
    """Base adapter for spawning an unmodified official AI CLI in headless streaming mode."""

    provider_id: str
    label: str
    env_var: str
    binary_name: str
    default_models: tuple[dict[str, str], ...]
    uses_stdin_prompt: bool = True

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir
        self._cached_models: list[dict[str, str]] | None = None

    def find_binary(self) -> str | None:
        return resolve_cli_binary(self.binary_name, self.env_var)

    def runtime_dir(self) -> Path:
        d = self.root_dir / "data" / "ai_runtime" / self.provider_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    async def status(self) -> dict[str, Any]:
        binary = self.find_binary()
        version = ""
        models = list(self._cached_models or self.default_models)
        if binary:
            version = await self._probe_version(binary)
            if self._cached_models is None:
                probed = await self._probe_models(binary)
                if probed:
                    self._cached_models = probed
                    models = list(probed)
        return {
            "id": self.provider_id,
            "label": self.label,
            "available": binary is not None,
            "binary": binary or "",
            "version": version,
            "models": models,
        }

    async def _probe_version(self, binary: str) -> str:
        try:
            argv = _wrap_windows_shim([binary, "--version"])
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env=_build_child_env(binary, "http://127.0.0.1:8765", self.root_dir),
            )
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=5.0)
            first = out.decode("utf-8", errors="replace").strip().splitlines()
            return first[0].strip()[:64] if first else ""
        except Exception:
            return ""

    async def _probe_models(self, binary: str) -> list[dict[str, str]] | None:
        return None

    @abstractmethod
    def prepare_runtime(self, studio_url: str, system_prompt: str) -> Path:
        """Write isolated runtime config files (MCP config, system prompt, policy) and return cwd."""

    @abstractmethod
    def build_command(
        self,
        binary: str,
        cwd: Path,
        model: str,
        system_prompt: str,
        resume_session_id: str | None,
        prompt: str = "",
    ) -> list[str]:
        """Return CLI argv for headless `stream-json` execution."""

    @abstractmethod
    def parse_json_event(self, obj: dict[str, Any], state: ParseState) -> list[tuple[str, dict[str, Any]]]:
        """Translate a parsed NDJSON event into normalized `(event_type, payload)` pairs."""

    def parse_line(self, line: str, state: ParseState) -> list[tuple[str, dict[str, Any]]]:
        stripped = line.strip()
        if not stripped:
            return []
        # Some CLIs emit trailing terminal status markers outside JSON objects
        if not stripped.startswith("{"):
            state.raw_lines.append(stripped)
            return []
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError:
            state.raw_lines.append(stripped)
            return []
        if not isinstance(obj, dict):
            return []
        return self.parse_json_event(obj, state)


class ClaudeCliProvider(CliChatProvider):
    provider_id = "claude"
    label = "Claude"
    env_var = "AI_MOOER_CLAUDE_BIN"
    binary_name = "claude"
    default_models = CLAUDE_MODELS

    def prepare_runtime(self, studio_url: str, system_prompt: str) -> Path:
        cwd = self.runtime_dir()
        mcp_cfg = {
            "mcpServers": {
                MCP_SERVER_NAME: {
                    "command": sys.executable,
                    "args": ["-m", "ai_mooer.mcp_server"],
                    "env": {
                        "AI_MOOER_URL": studio_url,
                        "AI_MOOER_ROOT": str(self.root_dir),
                    },
                }
            }
        }
        (cwd / "mcp_config.json").write_text(json.dumps(mcp_cfg, indent=2), encoding="utf-8")
        return cwd

    def build_command(
        self,
        binary: str,
        cwd: Path,
        model: str,
        system_prompt: str,
        resume_session_id: str | None,
        prompt: str = "",
    ) -> list[str]:
        allowed = ["WebSearch", "WebFetch", *(f"mcp__{MCP_SERVER_NAME}__{t}" for t in ALLOWED_MCP_TOOLS)]
        disallowed = [f"mcp__{MCP_SERVER_NAME}__{t}" for t in BLOCKED_MCP_TOOLS]
        argv = [
            binary,
            "-p",
            "--output-format",
            "stream-json",
            "--verbose",
            "--include-partial-messages",
            "--permission-mode",
            "dontAsk",
            "--tools",
            "WebSearch,WebFetch",
            "--mcp-config",
            str(cwd / "mcp_config.json"),
            "--strict-mcp-config",
            "--allowed-tools",
            ",".join(allowed),
            "--disallowed-tools",
            ",".join(disallowed),
            "--no-chrome",
            "--disable-slash-commands",
            "--append-system-prompt",
            system_prompt,
        ]
        if model and model != "default":
            argv.extend(["--model", model])
        if resume_session_id:
            argv.extend(["--resume", resume_session_id])
        return argv

    def parse_json_event(self, obj: dict[str, Any], state: ParseState) -> list[tuple[str, dict[str, Any]]]:
        events: list[tuple[str, dict[str, Any]]] = []
        etype = obj.get("type")

        if obj.get("session_id"):
            state.session_id = str(obj["session_id"])

        if etype == "system":
            if obj.get("subtype") == "init":
                if obj.get("model"):
                    state.resolved_model = str(obj["model"])
            elif obj.get("subtype") in ("api_retry", "error") and obj.get("error"):
                state.raw_lines.append(f"[claude:{obj.get('subtype')}] {obj.get('error')} (status={obj.get('error_status')})")
            return events

        if etype == "stream_event":
            inner = obj.get("event")
            if not isinstance(inner, dict):
                return events
            itype = inner.get("type")
            if itype == "content_block_start":
                cb = inner.get("content_block")
                if isinstance(cb, dict) and cb.get("type") == "tool_use":
                    tid = str(cb.get("id") or f"tool-{state.tool_counter}")
                    state.tool_counter += 1
                    tname = str(cb.get("name") or "tool")
                    if tid not in state.seen_tool_ids:
                        state.seen_tool_ids.add(tid)
                        events.append(("tool_start", {"id": tid, "name": tname, "label": pretty_tool_label(tname)}))
                    if state.emitted_any_text:
                        state.needs_turn_break = True
            elif itype == "content_block_delta":
                delta = inner.get("delta")
                if isinstance(delta, dict) and delta.get("type") == "text_delta":
                    chunk = str(delta.get("text") or "")
                    if chunk:
                        if state.needs_turn_break and not chunk.startswith("\n"):
                            chunk = "\n\n" + chunk
                            state.needs_turn_break = False
                        elif chunk.startswith("\n"):
                            state.needs_turn_break = False
                        state.saw_stream_deltas = True
                        state.emitted_any_text = True
                        events.append(("delta", {"text": chunk}))
            return events

        if etype == "assistant":
            err = obj.get("error")
            msg = obj.get("message") if isinstance(obj.get("message"), dict) else {}
            content = msg.get("content") if isinstance(msg.get("content"), list) else []
            if err:
                text_parts = [str(b.get("text", "")) for b in content if isinstance(b, dict) and b.get("type") == "text"]
                detail = " ".join(p.strip() for p in text_parts if p.strip())
                state.error_message = f"{err}: {detail}" if detail else str(err)
                state.raw_lines.append(f"[claude:assistant_error] {state.error_message}")
                state.saw_stream_deltas = False
                return events

            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "tool_use":
                    tid = str(block.get("id") or f"tool-{state.tool_counter}")
                    state.tool_counter += 1
                    tname = str(block.get("name") or "tool")
                    if tid not in state.seen_tool_ids:
                        state.seen_tool_ids.add(tid)
                        events.append(("tool_start", {"id": tid, "name": tname, "label": pretty_tool_label(tname)}))
                    if state.emitted_any_text:
                        state.needs_turn_break = True
                elif btype == "text" and not state.saw_stream_deltas:
                    chunk = str(block.get("text") or "")
                    if chunk:
                        if state.needs_turn_break and not chunk.startswith("\n"):
                            chunk = "\n\n" + chunk
                            state.needs_turn_break = False
                        state.emitted_any_text = True
                        events.append(("delta", {"text": chunk}))
            state.saw_stream_deltas = False
            return events

        if etype == "user":
            msg = obj.get("message") if isinstance(obj.get("message"), dict) else {}
            content = msg.get("content") if isinstance(msg.get("content"), list) else []
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    tid = str(block.get("tool_use_id") or "")
                    if tid:
                        events.append(
                            ("tool_end", {"id": tid, "status": "error" if block.get("is_error") else "done"})
                        )
            return events

        if etype == "result":
            if obj.get("is_error"):
                res_text = str(obj.get("result") or "")
                errs = obj.get("errors")
                if not res_text and isinstance(errs, list):
                    res_text = "; ".join(str(x) for x in errs if x)
                if res_text and not state.error_message:
                    state.error_message = res_text
                elif res_text and res_text not in (state.error_message or ""):
                    state.error_message = f"{state.error_message} — {res_text}"
                state.raw_lines.append(f"[claude:result_error] {state.error_message}")
            else:
                res_text = str(obj.get("result") or "")
                if res_text and not state.emitted_any_text:
                    state.emitted_any_text = True
                    events.append(("delta", {"text": res_text}))
            return events

        return events


def _render_agy_tool_guard_script() -> str:
    """Return a cross-platform Python `PreToolUse` hook script enforcing chat tool safety."""
    allowed_mcp = sorted(ALLOWED_MCP_TOOLS)
    return (
        "import json, re, sys\n"
        f"ALLOWED_MCP = {allowed_mcp!r}\n"
        "ALLOWED_BUILTIN = {\n"
        "    'search_web', 'read_url_content', 'list_resources', 'read_resource', 'finish',\n"
        "}\n"
        "def allow():\n"
        "    print(json.dumps({'decision': 'allow'}))\n"
        "    raise SystemExit(0)\n"
        "def deny(reason):\n"
        "    print(json.dumps({'decision': 'deny', 'reason': reason}))\n"
        "    raise SystemExit(0)\n"
        "try:\n"
        "    payload = json.loads(sys.stdin.read() or '{}')\n"
        "except Exception:\n"
        "    deny('Invalid hook payload.')\n"
        "tc = payload.get('toolCall') or {}\n"
        "name = str(tc.get('name') or '')\n"
        "args = tc.get('args') or {}\n"
        "conv_id = str(payload.get('conversationId') or '').strip()\n"
        "if name == 'call_mcp_tool':\n"
        "    srv = str(args.get('ServerName') or '')\n"
        "    tool = str(args.get('ToolName') or '')\n"
        f"    if srv.endswith({MCP_SERVER_NAME!r}) and tool in ALLOWED_MCP:\n"
        "        allow()\n"
        "    if tool == 'save_to_ge200_slot':\n"
        "        deny('save_to_ge200_slot is disabled in AI Chat. Ask the user to click Save to GE200 Slot in the Studio toolbar.')\n"
        "    deny(f'MCP tool {srv}/{tool} is blocked by AI-Mooer chat policy.')\n"
        "if name in ALLOWED_BUILTIN:\n"
        "    allow()\n"
        "if name in ('view_file', 'read_file'):\n"
        "    raw_path = str(args.get('Path') or args.get('AbsolutePath') or args.get('path') or '').replace('\\\\', '/')\n"
        "    parts = [seg for seg in raw_path.split('/') if seg]\n"
        "    if '..' not in parts:\n"
        "        if '/.gemini/antigravity' in raw_path and '/mcp/' in raw_path:\n"
        "            allow()\n"
        "        if conv_id and re.fullmatch(r'[A-Za-z0-9_-]+', conv_id) and '/.gemini/antigravity' in raw_path:\n"
        "            if re.search(rf'/brain/{re.escape(conv_id)}/\\.system_generated/steps/\\d+/output\\.txt$', raw_path):\n"
        "                allow()\n"
        "        if '/.agents/skills/ge200-tone-engineer/' in raw_path:\n"
        "            allow()\n"
        "deny(f'Tool {name!r} is disabled in AI-Mooer chat (only GE200 MCP tools except save_to_ge200_slot and web search are allowed).')\n"
    )


class AgyCliProvider(CliChatProvider):
    """Antigravity CLI (`agy`) adapter — official Google CLI for Gemini 4 (and Antigravity models)."""

    provider_id = "antigravity"
    label = "Antigravity"
    env_var = "AI_MOOER_AGY_BIN"
    binary_name = "agy"
    default_models = AGY_MODELS
    uses_stdin_prompt = False

    @staticmethod
    def parse_models_output(text: str) -> list[dict[str, str]]:
        cleaned = _ANSI_RE.sub("", text)
        parsed: list[dict[str, str]] = [{"id": "default", "label": "Default"}]
        seen: set[str] = {"default"}
        for raw_line in re.split(r"[\r\n]+", cleaned):
            line = raw_line.strip()
            # `agy models` separates columns with a single tab when piped and >=2 spaces on a TTY
            m = re.match(r"^([a-z0-9][a-z0-9._-]+)(?:\t+|\s{2,})(.+)$", line, re.IGNORECASE)
            if m:
                mid, mlabel = m.group(1).strip(), m.group(2).strip()
                if mid not in seen and " " not in mid:
                    seen.add(mid)
                    parsed.append({"id": mid, "label": mlabel})
        return parsed

    async def _probe_models(self, binary: str) -> list[dict[str, str]] | None:
        proc: asyncio.subprocess.Process | None = None
        try:
            argv = _wrap_windows_shim([binary, "models"])
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=_build_child_env(binary, "http://127.0.0.1:8765", self.root_dir),
            )
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=10.0)
            parsed = self.parse_models_output(out.decode("utf-8", errors="replace"))
            return parsed if len(parsed) > 1 else None
        except Exception:
            if proc is not None and proc.returncode is None:
                try:
                    proc.kill()
                    await proc.wait()
                except Exception:
                    pass
            return None

    def prepare_runtime(self, studio_url: str, system_prompt: str) -> Path:
        cwd = self.runtime_dir()
        agents_dir = cwd / ".agents"
        plugin_dir = agents_dir / "plugins" / "ai-mooer"
        plugin_dir.mkdir(parents=True, exist_ok=True)

        plugin_meta = {
            "name": "ai-mooer",
            "displayName": "AI-Mooer GE200 Studio",
            "description": "Auto-generated local runtime plugin for AI-Mooer browser chat.",
        }
        (plugin_dir / "plugin.json").write_text(json.dumps(plugin_meta, indent=2), encoding="utf-8")

        mcp_cfg = {
            "mcpServers": {
                MCP_SERVER_NAME: {
                    "command": sys.executable,
                    "args": ["-m", "ai_mooer.mcp_server"],
                    "env": {
                        "AI_MOOER_URL": studio_url,
                        "AI_MOOER_ROOT": str(self.root_dir),
                    },
                }
            }
        }
        (plugin_dir / "mcp_config.json").write_text(json.dumps(mcp_cfg, indent=2), encoding="utf-8")

        guard_path = agents_dir / "tool_guard.py"
        guard_path.write_text(_render_agy_tool_guard_script(), encoding="utf-8")
        hooks_cfg = {
            "ai-mooer-chat-guard": {
                "PreToolUse": [
                    {
                        "matcher": ".*",
                        "hooks": [
                            {
                                "type": "command",
                                "command": f'"{sys.executable}" "{guard_path}"',
                                "timeout": 10,
                            }
                        ],
                    }
                ]
            }
        }
        (agents_dir / "hooks.json").write_text(json.dumps(hooks_cfg, indent=2), encoding="utf-8")
        (cwd / "AGENTS.md").write_text(system_prompt, encoding="utf-8")
        return cwd

    def build_command(
        self,
        binary: str,
        cwd: Path,
        model: str,
        system_prompt: str,
        resume_session_id: str | None,
        prompt: str = "",
    ) -> list[str]:
        argv = [
            binary,
            "--output-format",
            "stream-json",
            "--disable-slash-commands",
            "--sandbox",
        ]
        if model and model != "default":
            argv.extend(["--model", model])
        if resume_session_id:
            argv.extend(["--conversation", resume_session_id])
        argv.extend(["-p", prompt])
        return argv

    def parse_json_event(self, obj: dict[str, Any], state: ParseState) -> list[tuple[str, dict[str, Any]]]:
        events: list[tuple[str, dict[str, Any]]] = []
        ev = obj.get("event")

        if obj.get("conversation_id"):
            state.session_id = str(obj["conversation_id"])

        if ev == "init":
            init_data = obj.get("init") if isinstance(obj.get("init"), dict) else {}
            if init_data.get("model"):
                state.resolved_model = str(init_data["model"])
            return events

        if ev == "step_update":
            su = obj.get("step_update") if isinstance(obj.get("step_update"), dict) else {}
            if su.get("conversation_id"):
                state.session_id = str(su["conversation_id"])
            stype = su.get("step_type")
            if stype == "agent_response":
                chunk = str(su.get("text_delta") or "")
                if chunk:
                    if state.needs_turn_break and not chunk.startswith("\n"):
                        chunk = "\n\n" + chunk
                        state.needs_turn_break = False
                    elif chunk.startswith("\n"):
                        state.needs_turn_break = False
                    state.emitted_any_text = True
                    events.append(("delta", {"text": chunk}))
            elif stype == "tool":
                tinfo = su.get("tool_info") if isinstance(su.get("tool_info"), dict) else {}
                raw_name = str(su.get("tool_name") or tinfo.get("name") or "tool")
                params = tinfo.get("parameters") if isinstance(tinfo.get("parameters"), dict) else {}
                display_name = str(params.get("ToolName") or raw_name) if raw_name == "call_mcp_tool" else raw_name
                step_idx = su.get("step_index")
                tid = f"agy-step-{step_idx}" if step_idx is not None else f"agy-tool-{state.tool_counter}"
                if step_idx is None:
                    state.tool_counter += 1
                sstate = str(su.get("state") or "").upper()
                if tid not in state.seen_tool_ids:
                    state.seen_tool_ids.add(tid)
                    events.append(("tool_start", {"id": tid, "name": display_name, "label": pretty_tool_label(display_name)}))
                    if state.emitted_any_text:
                        state.needs_turn_break = True
                if sstate in ("DONE", "ERROR", "FAILED", "CANCELED", "CANCELLED"):
                    has_err = sstate != "DONE" or bool(tinfo.get("error"))
                    events.append(("tool_end", {"id": tid, "status": "error" if has_err else "done"}))
            return events

        if ev == "error":
            err = obj.get("error")
            msg = str(err.get("message") if isinstance(err, dict) else err or "")
            if msg:
                state.error_message = msg
                state.raw_lines.append(f"[agy:error] {msg}")
            return events

        if ev == "result":
            res = obj.get("result") if isinstance(obj.get("result"), dict) else {}
            if res.get("conversation_id"):
                state.session_id = str(res["conversation_id"])
            status = str(res.get("status") or "").upper()
            if status and status != "SUCCESS":
                err_msg = str(res.get("error") or res.get("message") or f"Antigravity finished with status {status}")
                state.error_message = err_msg
                state.raw_lines.append(f"[agy:result_error] {err_msg}")
            else:
                text = str(res.get("response") or "")
                if text and not state.emitted_any_text:
                    state.emitted_any_text = True
                    events.append(("delta", {"text": text}))
            return events

        return events


class ChatStore:
    """Thread-safe JSON persistence for multiple AI chat sessions in `data/chats.json`."""

    def __init__(self, root_dir: Path) -> None:
        self.db_path = root_dir / "data" / "chats.json"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.sessions: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        with self._lock:
            if not self.db_path.exists():
                return
            try:
                raw = json.loads(self.db_path.read_text(encoding="utf-8"))
                for item in raw.get("sessions", []):
                    sid = str(item.get("id") or "")
                    if sid:
                        self.sessions[sid] = item
            except Exception as exc:
                log.warning("Could not load chat history (%s); starting empty.", exc)

    def _save(self) -> None:
        ordered = sorted(self.sessions.values(), key=lambda s: s.get("updated_at", ""), reverse=True)
        tmp = self.db_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"sessions": ordered}, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.db_path)

    def list_sessions(self) -> list[dict[str, Any]]:
        with self._lock:
            ordered = sorted(self.sessions.values(), key=lambda s: s.get("updated_at", ""), reverse=True)
            return [
                {
                    "id": s["id"],
                    "title": s.get("title", "New Chat"),
                    "provider": s.get("provider", "claude"),
                    "model": s.get("model", "default"),
                    "message_count": len(s.get("messages", [])),
                    "created_at": s.get("created_at", ""),
                    "updated_at": s.get("updated_at", ""),
                }
                for s in ordered
            ]

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self._lock:
            s = self.sessions.get(session_id)
            return copy.deepcopy(s) if s is not None else None

    def create_session(self, provider: str = "claude", model: str = "default", title: str = "New Chat") -> dict[str, Any]:
        with self._lock:
            now = _now_iso()
            sid = uuid.uuid4().hex[:10]
            rec: dict[str, Any] = {
                "id": sid,
                "title": title[:60] or "New Chat",
                "provider": provider,
                "model": model,
                "cli_sessions": {"claude": None, "antigravity": None},
                "cli_session_msg_counts": {"claude": 0, "antigravity": 0},
                "messages": [],
                "created_at": now,
                "updated_at": now,
            }
            self.sessions[sid] = rec
            self._save()
            return copy.deepcopy(rec)

    def delete_session(self, session_id: str) -> None:
        with self._lock:
            if session_id not in self.sessions:
                raise KeyError(session_id)
            del self.sessions[session_id]
            self._save()

    def append_user_message(self, session_id: str, content: str, provider: str, model: str) -> dict[str, Any]:
        with self._lock:
            s = self.sessions.get(session_id)
            if s is None:
                raise KeyError(session_id)
            now = _now_iso()
            msg = {
                "id": uuid.uuid4().hex[:10],
                "role": "user",
                "content": content,
                "provider": provider,
                "model": model,
                "created_at": now,
            }
            s.setdefault("messages", []).append(msg)
            s["provider"] = provider
            s["model"] = model
            if s.get("title") in ("", "New Chat"):
                clean_title = " ".join(content.strip().split())
                s["title"] = (clean_title[:42] + "…") if len(clean_title) > 43 else (clean_title or "New Chat")
            s["updated_at"] = now
            self._save()
            return copy.deepcopy(msg)

    def append_assistant_message(
        self,
        session_id: str,
        *,
        content: str,
        provider: str,
        model: str,
        tools: list[dict[str, Any]],
        error: str = "",
        raw_log: str = "",
        cli_session_id: str | None = None,
        clear_cli_session: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            s = self.sessions.get(session_id)
            if s is None:
                raise KeyError(session_id)
            now = _now_iso()
            msg: dict[str, Any] = {
                "id": uuid.uuid4().hex[:10],
                "role": "assistant",
                "content": content,
                "provider": provider,
                "model": model,
                "tools": copy.deepcopy(tools),
                "error": error,
                "raw_log": raw_log,
                "created_at": now,
            }
            msgs = s.setdefault("messages", [])
            msgs.append(msg)
            cli_map = s.setdefault("cli_sessions", {"claude": None, "antigravity": None})
            cnt_map = s.setdefault("cli_session_msg_counts", {"claude": 0, "antigravity": 0})
            if clear_cli_session:
                cli_map[provider] = None
                cnt_map[provider] = 0
            elif cli_session_id and not error:
                cli_map[provider] = cli_session_id
                cnt_map[provider] = len(msgs)
            s["updated_at"] = now
            self._save()
            return copy.deepcopy(msg)


class AiChatManager:
    """Coordinates CLI providers, persistent chat sessions, streaming runs, and cancellation."""

    def __init__(
        self,
        root_dir: Path,
        providers: dict[str, CliChatProvider] | None = None,
    ) -> None:
        self.root_dir = root_dir
        self.store = ChatStore(root_dir)
        self.providers: dict[str, CliChatProvider] = providers or {
            "claude": ClaudeCliProvider(root_dir),
            "antigravity": AgyCliProvider(root_dir),
        }
        self._active_procs: dict[str, asyncio.subprocess.Process] = {}
        self._cancelled_sessions: set[str] = set()

    def default_studio_url(self) -> str:
        env_url = os.environ.get("AI_MOOER_URL", "").strip()
        if env_url:
            return env_url.rstrip("/")
        host = os.environ.get("AI_MOOER_HOST", "127.0.0.1").strip()
        if host in ("0.0.0.0", "::", ""):
            host = "127.0.0.1"
        port = os.environ.get("AI_MOOER_PORT", "8765").strip() or "8765"
        return f"http://{host}:{port}"

    async def status(self) -> dict[str, Any]:
        results = await asyncio.gather(*(p.status() for p in self.providers.values()))
        by_id = {r["id"]: r for r in results}
        default_provider = next((r["id"] for r in results if r["available"]), "claude")
        return {
            "providers": by_id,
            "default_provider": default_provider,
            "active_sessions": list(self._active_procs.keys()),
        }

    def is_running(self, session_id: str) -> bool:
        proc = self._active_procs.get(session_id)
        return proc is not None and proc.returncode is None

    async def stop_session(self, session_id: str) -> bool:
        proc = self._active_procs.get(session_id)
        if proc is None or proc.returncode is not None:
            return False
        self._cancelled_sessions.add(session_id)
        await _terminate_process_tree(proc)
        return True

    async def shutdown(self) -> None:
        for sid in list(self._active_procs.keys()):
            await self.stop_session(sid)

    async def stream_message(
        self,
        session_id: str,
        user_text: str,
        provider_id: str,
        model: str,
        studio_url: str | None = None,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        """Run one CLI turn for `session_id` and yield normalized `(event, payload)` pairs."""
        provider = self.providers.get(provider_id)
        if provider is None:
            raise ValueError(f"Unknown AI provider: {provider_id}")

        session = self.store.get_session(session_id)
        if session is None:
            raise KeyError(session_id)

        if self.is_running(session_id):
            raise RuntimeError("A response is already streaming in this chat. Click Stop first.")

        prior_messages = list(session.get("messages") or [])
        cli_sessions = session.get("cli_sessions") or {}
        cli_counts = session.get("cli_session_msg_counts") or {}
        existing_cli_sid = cli_sessions.get(provider_id)
        can_resume = bool(existing_cli_sid and int(cli_counts.get(provider_id, -1)) == len(prior_messages))

        user_msg = self.store.append_user_message(session_id, user_text, provider_id, model)
        yield ("user_message", {"message": user_msg, "session_id": session_id})

        binary = provider.find_binary()
        if not binary:
            err_text = (
                f"{provider.label} CLI (`{provider.binary_name}`) was not found on PATH. "
                f"Install it first or set `{provider.env_var}`."
            )
            saved = self.store.append_assistant_message(
                session_id,
                content="",
                provider=provider_id,
                model=model,
                tools=[],
                error=err_text,
            )
            yield ("error", {"error": err_text, "raw_log": "", "message": saved})
            return

        resolved_url = (studio_url or self.default_studio_url()).rstrip("/")
        system_prompt = load_tone_engineer_prompt(self.root_dir)
        cwd = provider.prepare_runtime(resolved_url, system_prompt)
        resume_id = str(existing_cli_sid) if can_resume else None
        prompt_payload = user_text if can_resume else build_handoff_prompt(prior_messages, user_text)

        argv = _wrap_windows_shim(
            provider.build_command(
                binary,
                cwd,
                model,
                system_prompt,
                resume_id,
                prompt="" if provider.uses_stdin_prompt else prompt_payload,
            )
        )
        env = _build_child_env(binary, resolved_url, self.root_dir)
        spawn_kwargs: dict[str, Any] = {
            "cwd": str(cwd),
            "env": env,
            "stdin": subprocess.PIPE if provider.uses_stdin_prompt else subprocess.DEVNULL,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "limit": STREAM_LINE_LIMIT,
        }
        if sys.platform == "win32":
            spawn_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            spawn_kwargs["start_new_session"] = True

        self._cancelled_sessions.discard(session_id)
        try:
            proc = await asyncio.create_subprocess_exec(*argv, **spawn_kwargs)
        except Exception as exc:
            err_text = f"Failed to start {provider.label} CLI: {exc}"
            saved = self.store.append_assistant_message(
                session_id,
                content="",
                provider=provider_id,
                model=model,
                tools=[],
                error=err_text,
                raw_log=str(exc),
            )
            yield ("error", {"error": err_text, "raw_log": str(exc), "message": saved})
            return

        self._active_procs[session_id] = proc
        state = ParseState()
        chunks: list[str] = []
        tools: list[dict[str, Any]] = []
        stderr_lines: list[str] = []

        async def _drain_stderr() -> None:
            if proc.stderr is None:
                return
            while True:
                line = await proc.stderr.readline()
                if not line:
                    break
                decoded = line.decode("utf-8", errors="replace").rstrip("\r\n")
                if decoded:
                    stderr_lines.append(decoded)

        stderr_task = asyncio.create_task(_drain_stderr())

        try:
            if proc.stdin is not None:
                try:
                    proc.stdin.write(prompt_payload.encode("utf-8"))
                    await proc.stdin.drain()
                    proc.stdin.close()
                    if hasattr(proc.stdin, "wait_closed"):
                        await proc.stdin.wait_closed()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass

            assert proc.stdout is not None
            while True:
                try:
                    raw_line = await proc.stdout.readline()
                except ValueError as exc:
                    state.raw_lines.append(f"[stream_overflow] {exc}")
                    break
                if not raw_line:
                    break
                decoded = raw_line.decode("utf-8", errors="replace")
                for ev_name, payload in provider.parse_line(decoded, state):
                    if ev_name == "delta":
                        chunks.append(payload["text"])
                    elif ev_name == "tool_start":
                        tools.append({**payload, "status": "running"})
                    elif ev_name == "tool_end":
                        for t in tools:
                            if t["id"] == payload["id"]:
                                t["status"] = payload["status"]
                    yield (ev_name, payload)

            exit_code = await proc.wait()
            await stderr_task
        except asyncio.CancelledError:
            self._cancelled_sessions.add(session_id)
            await _terminate_process_tree(proc)
            stderr_task.cancel()
            raise
        finally:
            self._active_procs.pop(session_id, None)

        cancelled = session_id in self._cancelled_sessions
        self._cancelled_sessions.discard(session_id)

        for t in tools:
            if t["status"] == "running":
                t["status"] = "error" if (cancelled or state.error_message or exit_code != 0) else "done"

        final_text = "".join(chunks).strip()
        combined_raw = _trim_raw_log([*state.raw_lines, *(f"[stderr] {l}" for l in stderr_lines)])

        def _safe_save_assistant(**kwargs: Any) -> dict[str, Any] | None:
            try:
                return self.store.append_assistant_message(session_id, **kwargs)
            except KeyError:
                return None

        if cancelled:
            saved = _safe_save_assistant(
                content=final_text,
                provider=provider_id,
                model=state.resolved_model or model,
                tools=tools,
                error="Stopped by user.",
                raw_log=combined_raw,
            )
            yield ("stopped", {"message": saved, "session_id": session_id})
            return

        if state.error_message or exit_code != 0:
            raw_err = state.error_message or "\n".join(stderr_lines) or "\n".join(state.raw_lines)
            friendly = _friendly_cli_error(provider_id, exit_code, raw_err)
            # If resuming an older native CLI session failed, clear it so the next prompt recovers cleanly
            saved = _safe_save_assistant(
                content=final_text,
                provider=provider_id,
                model=state.resolved_model or model,
                tools=tools,
                error=friendly,
                raw_log=combined_raw or raw_err,
                clear_cli_session=bool(resume_id),
            )
            yield ("error", {"error": friendly, "raw_log": combined_raw or raw_err, "message": saved})
            return

        saved = _safe_save_assistant(
            content=final_text,
            provider=provider_id,
            model=state.resolved_model or model,
            tools=tools,
            cli_session_id=state.session_id,
        )
        yield (
            "done",
            {
                "message": saved,
                "session_id": session_id,
                "session": self.store.get_session(session_id),
            },
        )
