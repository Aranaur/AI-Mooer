"""Unit and integration tests for local CLI-backed AI Chat (`ai_chat.py` + `/api/chat/*`)."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from ai_mooer.ai_chat import (
    ALLOWED_MCP_TOOLS,
    BLOCKED_MCP_TOOLS,
    MCP_SERVER_NAME,
    AgyCliProvider,
    AiChatManager,
    ChatStore,
    ClaudeCliProvider,
    CliChatProvider,
    ParseState,
    _friendly_cli_error,
    build_handoff_prompt,
    pretty_tool_label,
)
from ai_mooer.server import create_app


def _write_fake_skill(root: Path) -> None:
    skill = root / ".agents" / "skills" / "ge200-tone-engineer" / "SKILL.md"
    skill.parent.mkdir(parents=True, exist_ok=True)
    skill.write_text("---\nname: ge200-tone-engineer\n---\nAlways test tone rules carefully.\n", encoding="utf-8")


def test_claude_provider_runtime_and_command_isolation(tmp_path: Path):
    _write_fake_skill(tmp_path)
    provider = ClaudeCliProvider(tmp_path)
    cwd = provider.prepare_runtime("http://127.0.0.1:8765", "SYS PROMPT")

    cfg = json.loads((cwd / "mcp_config.json").read_text(encoding="utf-8"))
    srv = cfg["mcpServers"][MCP_SERVER_NAME]
    assert srv["command"] == sys.executable
    assert srv["args"] == ["-m", "ai_mooer.mcp_server"]
    assert srv["env"]["AI_MOOER_URL"] == "http://127.0.0.1:8765"

    argv = provider.build_command("/usr/bin/claude", cwd, "default", "SYS PROMPT", None)
    assert "-p" in argv
    assert "--bare" not in argv
    assert "--strict-mcp-config" in argv
    assert "--model" not in argv
    assert "--resume" not in argv
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert argv[argv.index("--tools") + 1] == "WebSearch,WebFetch"

    allowed = argv[argv.index("--allowed-tools") + 1].split(",")
    disallowed = argv[argv.index("--disallowed-tools") + 1].split(",")
    for tool in ALLOWED_MCP_TOOLS:
        assert f"mcp__{MCP_SERVER_NAME}__{tool}" in allowed
    for blocked in BLOCKED_MCP_TOOLS:
        assert f"mcp__{MCP_SERVER_NAME}__{blocked}" not in allowed
        assert f"mcp__{MCP_SERVER_NAME}__{blocked}" in disallowed

    argv_resumed = provider.build_command("/usr/bin/claude", cwd, "sonnet", "SYS PROMPT", "sess-123")
    assert argv_resumed[argv_resumed.index("--model") + 1] == "sonnet"
    assert argv_resumed[argv_resumed.index("--resume") + 1] == "sess-123"


def test_agy_provider_runtime_guard_and_command(tmp_path: Path):
    _write_fake_skill(tmp_path)
    provider = AgyCliProvider(tmp_path)
    cwd = provider.prepare_runtime("http://127.0.0.1:8765", "SYS PROMPT")

    plugin_meta = json.loads((cwd / ".agents" / "plugins" / "ai-mooer" / "plugin.json").read_text(encoding="utf-8"))
    assert plugin_meta["name"] == "ai-mooer"
    cfg = json.loads((cwd / ".agents" / "plugins" / "ai-mooer" / "mcp_config.json").read_text(encoding="utf-8"))
    srv = cfg["mcpServers"][MCP_SERVER_NAME]
    assert srv["command"] == sys.executable
    assert srv["args"] == ["-m", "ai_mooer.mcp_server"]
    assert srv["env"]["AI_MOOER_URL"] == "http://127.0.0.1:8765"
    assert (cwd / "AGENTS.md").read_text(encoding="utf-8") == "SYS PROMPT"

    hooks = json.loads((cwd / ".agents" / "hooks.json").read_text(encoding="utf-8"))
    assert hooks["ai-mooer-chat-guard"]["PreToolUse"][0]["matcher"] == ".*"

    guard = cwd / ".agents" / "tool_guard.py"

    def _check_guard(name: str, args: dict[str, Any] | None = None, conv_id: str = "conv-abc-123") -> str:
        proc = subprocess.run(
            [sys.executable, str(guard)],
            input=json.dumps({"conversationId": conv_id, "toolCall": {"name": name, "args": args or {}}}),
            text=True,
            capture_output=True,
            check=True,
        )
        return json.loads(proc.stdout)["decision"]

    assert _check_guard("call_mcp_tool", {"ServerName": "ai-mooer_ai-mooer-ge200", "ToolName": "get_rig_context"}) == "allow"
    assert _check_guard("call_mcp_tool", {"ServerName": "ai-mooer_ai-mooer-ge200", "ToolName": "save_to_ge200_slot"}) == "deny"
    assert _check_guard("call_mcp_tool", {"ServerName": "other-server", "ToolName": "get_rig_context"}) == "deny"
    assert _check_guard("search_web", {"query": "War Pigs"}) == "allow"
    assert _check_guard("run_command", {"CommandLine": "rm -rf /"}) == "deny"
    assert _check_guard("write_to_file", {"Path": "/tmp/x"}) == "deny"
    assert _check_guard("view_file", {"Path": "/Users/u/.gemini/antigravity-cli/mcp/ai-mooer/get_rig_context.json"}) == "allow"
    assert _check_guard("read_file", {"Path": "/Users/u/.gemini/antigravity-cli/brain/conv-abc-123/.system_generated/steps/14/output.txt"}) == "allow"
    assert _check_guard("read_file", {"Path": "/Users/u/.gemini/antigravity-cli/brain/other-conv/.system_generated/steps/14/output.txt"}) == "deny"
    assert _check_guard("read_file", {"Path": "/Users/u/.gemini/antigravity-cli/brain/conv-abc-123/.system_generated/logs/transcript.jsonl"}) == "deny"
    assert _check_guard("read_file", {"Path": "/Users/u/.gemini/antigravity-cli/brain/conv-abc-123/.system_generated/steps/14/../../../../etc/passwd"}) == "deny"
    assert _check_guard("view_file", {"Path": "/etc/passwd"}) == "deny"

    assert provider.uses_stdin_prompt is False
    argv = provider.build_command("/usr/bin/agy", cwd, "default", "SYS PROMPT", None, prompt="hello")
    assert argv[-2:] == ["-p", "hello"]
    assert "--output-format" in argv and "stream-json" in argv
    assert "--sandbox" in argv
    assert "--model" not in argv
    assert "--conversation" not in argv

    argv_resumed = provider.build_command("/usr/bin/agy", cwd, "gemini-4-neon-high", "SYS PROMPT", "conv-9", prompt="next")
    assert argv_resumed[argv_resumed.index("--model") + 1] == "gemini-4-neon-high"
    assert argv_resumed[argv_resumed.index("--conversation") + 1] == "conv-9"


def test_claude_stream_json_parser_and_auth_error(tmp_path: Path):
    provider = ClaudeCliProvider(tmp_path)
    st = ParseState()

    assert provider.parse_line(
        json.dumps({"type": "system", "subtype": "init", "session_id": "c-1", "model": "claude-sonnet-4-6"}), st
    ) == []
    assert st.session_id == "c-1"
    assert st.resolved_model == "claude-sonnet-4-6"

    ev_tool = provider.parse_line(
        json.dumps(
            {
                "type": "stream_event",
                "event": {
                    "type": "content_block_start",
                    "content_block": {"type": "tool_use", "id": "tu_1", "name": "mcp__ai-mooer-ge200__get_rig_context"},
                },
            }
        ),
        st,
    )
    assert ev_tool == [
        ("tool_start", {"id": "tu_1", "name": "mcp__ai-mooer-ge200__get_rig_context", "label": "get_rig_context"})
    ]

    ev_d1 = provider.parse_line(
        json.dumps(
            {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Hello "}}}
        ),
        st,
    )
    assert ev_d1 == [("delta", {"text": "Hello "})]

    # Full assistant snapshot after deltas must NOT duplicate text or tool_use
    ev_dup = provider.parse_line(
        json.dumps(
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {"type": "tool_use", "id": "tu_1", "name": "mcp__ai-mooer-ge200__get_rig_context"},
                        {"type": "text", "text": "Hello "},
                    ]
                },
            }
        ),
        st,
    )
    assert ev_dup == []

    ev_res = provider.parse_line(
        json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "tu_1", "is_error": False}]}}),
        st,
    )
    assert ev_res == [("tool_end", {"id": "tu_1", "status": "done"})]

    # Non-JSON trailing terminal marker is logged cleanly
    assert provider.parse_line("B ", st) == []
    assert "B" in st.raw_lines[-1]

    # Auth error detection
    st_err = ParseState()
    provider.parse_line(
        json.dumps(
            {
                "type": "assistant",
                "error": "authentication_failed",
                "message": {"content": [{"type": "text", "text": "Not logged in · Please run /login"}]},
            }
        ),
        st_err,
    )
    provider.parse_line(
        json.dumps({"type": "result", "is_error": True, "result": "Not logged in · Please run /login"}),
        st_err,
    )
    assert st_err.error_message and "authentication_failed" in st_err.error_message


def test_agy_stream_json_parser_and_error_extraction(tmp_path: Path):
    provider = AgyCliProvider(tmp_path)
    st = ParseState()

    assert provider.parse_line(
        json.dumps({"event": "init", "conversation_id": "conv-77", "init": {"model": "gemini-4-neon-medium"}}), st
    ) == []
    assert st.session_id == "conv-77"
    assert st.resolved_model == "gemini-4-neon-medium"

    ev_start = provider.parse_line(
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "step_index": 2,
                    "state": "ACTIVE",
                    "step_type": "tool",
                    "tool_name": "call_mcp_tool",
                    "tool_info": {"parameters": {"ServerName": "ai-mooer_ai-mooer-ge200", "ToolName": "get_rig_context"}},
                },
            }
        ),
        st,
    )
    assert ev_start == [("tool_start", {"id": "agy-step-2", "name": "get_rig_context", "label": "get_rig_context"})]

    ev_end = provider.parse_line(
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "step_index": 2,
                    "state": "DONE",
                    "step_type": "tool",
                    "tool_name": "call_mcp_tool",
                    "tool_info": {"output": "{}"},
                },
            }
        ),
        st,
    )
    assert ev_end == [("tool_end", {"id": "agy-step-2", "status": "done"})]

    ev_d = provider.parse_line(
        json.dumps({"event": "step_update", "step_update": {"step_index": 3, "state": "ACTIVE", "step_type": "agent_response", "text_delta": "Готово!"}}),
        st,
    )
    assert ev_d == [("delta", {"text": "Готово!"})]

    # Final result does not duplicate already streamed deltas
    assert provider.parse_line(
        json.dumps({"event": "result", "result": {"conversation_id": "conv-77", "status": "SUCCESS", "response": "Готово!"}}),
        st,
    ) == []
    assert pretty_tool_label("WebSearch") == "WebSearch"

    # Prefer critical error line over trailing help hint
    msg = _friendly_cli_error("antigravity", 1, "Warning: dumb terminal\nAn unexpected critical error occurred: boom\nSee docs for info")
    assert "critical error occurred: boom" in msg

    # Parse both single-tab (piped) and multi-space (TTY + spinner) `agy models` output
    piped = "gemini-4-neon-high\tGemini 4 Neon (High)\ngemini-4-hydrogen-low\tGemini 4 Hydrogen (Low)\n"
    tty = "\r⠋ Fetching...\r\x1b[2Kgemini-4-carbon-medium    Gemini 4 Carbon (Medium)\r\n"
    assert [m["id"] for m in AgyCliProvider.parse_models_output(piped)] == [
        "default",
        "gemini-4-neon-high",
        "gemini-4-hydrogen-low",
    ]
    assert [m["id"] for m in AgyCliProvider.parse_models_output(tty)] == [
        "default",
        "gemini-4-carbon-medium",
    ]


def test_chat_store_persistence_and_handoff(tmp_path: Path):
    store = ChatStore(tmp_path)
    s = store.create_session(provider="claude", model="sonnet")
    assert s["title"] == "New Chat"

    store.append_user_message(s["id"], "Зроби мені звук Pantera Floods Outro", "claude", "sonnet")
    store.append_assistant_message(
        s["id"],
        content="Готово, зібрав FLOODS OUTRO.",
        provider="claude",
        model="claude-sonnet-4-6",
        tools=[{"id": "t1", "label": "create_tone_preset", "status": "done"}],
        cli_session_id="claude-sid-1",
    )

    reloaded = ChatStore(tmp_path)
    got = reloaded.get_session(s["id"])
    assert got is not None
    assert got["title"].startswith("Зроби мені звук")
    assert got["cli_sessions"]["claude"] == "claude-sid-1"
    assert got["cli_session_msg_counts"]["claude"] == 2

    handoff = build_handoff_prompt(got["messages"], "Тепер додай фленджер")
    assert "Previous conversation transcript" in handoff
    assert "FLOODS OUTRO" in handoff
    assert "Тепер додай фленджер" in handoff


class _FakePythonProvider(CliChatProvider):
    """Test provider executing an inline Python script emulating Claude stream-json."""

    def __init__(self, root_dir: Path, provider_id: str, script_path: Path | None) -> None:
        super().__init__(root_dir)
        self.provider_id = provider_id
        self.label = provider_id.title()
        self.env_var = f"FAKE_{provider_id.upper()}_BIN"
        self.binary_name = provider_id
        self.default_models = ({"id": "default", "label": "Default"},)
        self._script = script_path
        self.invocations: list[dict[str, Any]] = []

    def find_binary(self) -> str | None:
        return sys.executable if self._script is not None else None

    async def _probe_version(self, binary: str) -> str:
        return "1.0.0-test"

    def prepare_runtime(self, studio_url: str, system_prompt: str) -> Path:
        return self.runtime_dir()

    def build_command(
        self, binary: str, cwd: Path, model: str, system_prompt: str, resume_session_id: str | None, prompt: str = ""
    ) -> list[str]:
        self.invocations.append({"model": model, "resume": resume_session_id})
        assert self._script is not None
        return [binary, "-u", str(self._script), self.provider_id, resume_session_id or ""]

    def parse_json_event(self, obj: dict[str, Any], state: ParseState) -> list[tuple[str, dict[str, Any]]]:
        return ClaudeCliProvider(self.root_dir).parse_json_event(obj, state)


def test_chat_manager_stream_resume_switch_and_stop(tmp_path: Path):
    script = tmp_path / "fake_cli.py"
    script.write_text(
        """
import json, sys, time
pid = sys.argv[1]
resume = sys.argv[2]
prompt = sys.stdin.read()
if "SLEEP" in prompt:
    print(json.dumps({"type": "system", "subtype": "init", "session_id": f"{pid}-slow"}), flush=True)
    print(json.dumps({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Wait..."}}}), flush=True)
    time.sleep(10)
if "AUTHFAIL" in prompt:
    sys.stderr.write("Error: not signed in\\n")
    sys.exit(1)
sid = resume or f"{pid}-sid-1"
print(json.dumps({"type": "system", "subtype": "init", "session_id": sid, "model": f"{pid}-m"}), flush=True)
print(json.dumps({"type": "stream_event", "event": {"type": "content_block_start", "content_block": {"type": "tool_use", "id": "t1", "name": "mcp__ai-mooer-ge200__get_rig_context"}}}), flush=True)
print(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": False}]}}), flush=True)
has_handoff = "Previous conversation transcript" in prompt
print(json.dumps({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": f"{pid}:ok:resume={bool(resume)}:handoff={has_handoff}"}}}), flush=True)
print(json.dumps({"type": "result", "is_error": False, "session_id": sid}), flush=True)
""",
        encoding="utf-8",
    )

    claude_p = _FakePythonProvider(tmp_path, "claude", script)
    agy_p = _FakePythonProvider(tmp_path, "antigravity", script)
    mgr = AiChatManager(tmp_path, providers={"claude": claude_p, "antigravity": agy_p})

    async def _run():
        sess = mgr.store.create_session("claude", "default")
        sid = sess["id"]

        # 1. First turn on Claude
        evs1 = [e async for e in mgr.stream_message(sid, "Hi", "claude", "default")]
        assert any(k == "done" and "claude:ok:resume=False:handoff=False" in v["message"]["content"] for k, v in evs1)

        # 2. Second turn on Claude -> native --resume, no transcript handoff
        evs2 = [e async for e in mgr.stream_message(sid, "More gain", "claude", "default")]
        assert any(k == "done" and "claude:ok:resume=True:handoff=False" in v["message"]["content"] for k, v in evs2)
        assert claude_p.invocations[-1]["resume"] == "claude-sid-1"

        # 3. Switch to Antigravity -> fresh session with transcript handoff
        evs3 = [e async for e in mgr.stream_message(sid, "Second opinion", "antigravity", "default")]
        assert any(k == "done" and "antigravity:ok:resume=False:handoff=True" in v["message"]["content"] for k, v in evs3)

        # 4. Switch back to Claude -> transcript changed, so fresh Claude session with handoff
        evs4 = [e async for e in mgr.stream_message(sid, "Back to you", "claude", "default")]
        assert any(k == "done" and "claude:ok:resume=False:handoff=True" in v["message"]["content"] for k, v in evs4)

        # 5. Auth error on Antigravity -> friendly hint + clears broken resume session
        evs5 = [e async for e in mgr.stream_message(sid, "AUTHFAIL", "antigravity", "default")]
        err_ev = [v for k, v in evs5 if k == "error"]
        assert err_ev and "not signed in" in err_ev[0]["error"].lower()
        assert "not signed in" in err_ev[0]["raw_log"].lower()

        # 6. Cancel running turn
        sess2 = mgr.store.create_session("claude", "default")
        sid2 = sess2["id"]
        collected = []

        async def _consume():
            async for item in mgr.stream_message(sid2, "SLEEP", "claude", "default"):
                collected.append(item)
                if item[0] == "delta":
                    await mgr.stop_session(sid2)

        await _consume()
        assert any(k == "stopped" for k, _ in collected)

    asyncio.run(_run())


def test_chat_api_endpoints_and_missing_binary(tmp_path: Path):
    app = create_app(root_dir=tmp_path)
    app.state.chat_manager.providers = {
        "claude": _FakePythonProvider(tmp_path, "claude", None),
        "antigravity": _FakePythonProvider(tmp_path, "antigravity", None),
    }

    with TestClient(app) as client:
        st = client.get("/api/chat/status")
        assert st.status_code == 200
        assert st.json()["providers"]["claude"]["available"] is False

        created = client.post("/api/chat/sessions", json={"provider": "claude", "model": "default"})
        assert created.status_code == 200
        sid = created.json()["id"]

        assert client.post(f"/api/chat/sessions/{sid}/messages", json={"content": "   "}).status_code == 400
        assert client.post("/api/chat/sessions/nope/messages", json={"content": "hi"}).status_code == 404

        resp = client.post(f"/api/chat/sessions/{sid}/messages", json={"content": "hi", "provider": "claude"})
        assert resp.status_code == 200
        assert "event: error" in resp.text
        assert "not found" in resp.text.lower()

        listed = client.get("/api/chat/sessions").json()
        assert len(listed) == 1 and listed[0]["id"] == sid

        assert client.delete(f"/api/chat/sessions/{sid}").status_code == 200
        assert client.get(f"/api/chat/sessions/{sid}").status_code == 404
