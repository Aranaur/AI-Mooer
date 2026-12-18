/* AI-Mooer GE200 Studio — Local CLI AI Chat Panel (Claude Code & Antigravity CLI, SSE) */

const STORAGE_KEYS = {
  open: "ai_mooer_chat_open",
  provider: "ai_mooer_chat_provider",
  models: "ai_mooer_chat_models",
  sessionId: "ai_mooer_chat_session_id",
};

const FALLBACK_PROVIDERS = {
  claude: {
    id: "claude",
    label: "Claude",
    available: false,
    version: "",
    models: [
      { id: "default", label: "Default" },
      { id: "sonnet", label: "Sonnet" },
      { id: "opus", label: "Opus" },
      { id: "haiku", label: "Haiku" },
    ],
  },
  antigravity: {
    id: "antigravity",
    label: "Antigravity",
    available: false,
    version: "",
    models: [
      { id: "default", label: "Default" },
      { id: "gemini-4-neon-medium", label: "Gemini 4 Neon (Medium)" },
      { id: "gemini-4-neon-high", label: "Gemini 4 Neon (High)" },
      { id: "gemini-4-carbon-medium", label: "Gemini 4 Carbon (Medium)" },
      { id: "gemini-4-hydrogen-medium", label: "Gemini 4 Hydrogen (Medium)" },
    ],
  },
};

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderInlineMarkdown(escapedLine) {
  const codeTokens = [];
  let out = escapedLine.replace(/`([^`]+)`/g, (_m, code) => {
    const idx = codeTokens.length;
    codeTokens.push(`<code>${code}</code>`);
    return `\u0000CODE${idx}\u0000`;
  });

  // Safe markdown links [text](https://...)
  out = out.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_m, label, url) => {
    return `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`;
  });
  out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  out = out.replace(/(^|[\s(])\*([^*]+)\*(?=[\s).,!?:;]|$)/g, "$1<em>$2</em>");

  out = out.replace(/\u0000CODE(\d+)\u0000/g, (_m, i) => codeTokens[Number(i)] || "");
  return out;
}

export function renderMarkdown(rawText) {
  const text = String(rawText ?? "").replace(/\r\n/g, "\n");
  if (!text.trim()) return "";

  // Extract fenced code blocks before line parsing
  const blocks = [];
  const withPlaceholders = text.replace(/```([a-zA-Z0-9_-]*)\n?([\s\S]*?)```/g, (_m, _lang, code) => {
    const idx = blocks.length;
    blocks.push(`<pre class="chat-code-block"><code>${escapeHtml(code.replace(/\n$/, ""))}</code></pre>`);
    return `\n\u0000BLOCK${idx}\u0000\n`;
  });

  const lines = withPlaceholders.split("\n");
  const html = [];
  let listTag = null;
  let para = [];

  const flushPara = () => {
    if (para.length > 0) {
      html.push(`<p>${para.map((l) => renderInlineMarkdown(escapeHtml(l))).join("<br />")}</p>`);
      para = [];
    }
  };
  const closeList = () => {
    if (listTag) {
      html.push(`</${listTag}>`);
      listTag = null;
    }
  };

  for (const line of lines) {
    const trimmed = line.trim();
    const blockMatch = trimmed.match(/^\u0000BLOCK(\d+)\u0000$/);
    if (blockMatch) {
      flushPara();
      closeList();
      html.push(blocks[Number(blockMatch[1])] || "");
      continue;
    }
    if (!trimmed) {
      flushPara();
      closeList();
      continue;
    }
    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      flushPara();
      closeList();
      const level = Math.min(4, headingMatch[1].length + 2);
      html.push(`<h${level}>${renderInlineMarkdown(escapeHtml(headingMatch[2]))}</h${level}>`);
      continue;
    }
    if (/^---+$/.test(trimmed)) {
      flushPara();
      closeList();
      html.push("<hr />");
      continue;
    }
    const ulMatch = trimmed.match(/^[-*•]\s+(.+)$/);
    if (ulMatch) {
      flushPara();
      if (listTag !== "ul") {
        closeList();
        listTag = "ul";
        html.push("<ul>");
      }
      html.push(`<li>${renderInlineMarkdown(escapeHtml(ulMatch[1]))}</li>`);
      continue;
    }
    const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
    if (olMatch) {
      flushPara();
      if (listTag !== "ol") {
        closeList();
        listTag = "ol";
        html.push("<ol>");
      }
      html.push(`<li>${renderInlineMarkdown(escapeHtml(olMatch[1]))}</li>`);
      continue;
    }
    closeList();
    para.push(line);
  }
  flushPara();
  closeList();
  return html.join("");
}

function readStoredModels() {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEYS.models) || "{}");
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

export function initChat({ api, toast }) {
  const workspace = document.querySelector(".workspace");
  const appShell = document.getElementById("app");
  const panel = document.getElementById("ai-chat-panel");
  const backdrop = document.getElementById("chat-drawer-backdrop");
  const toggleBtn = document.getElementById("btn-ai-chat-toggle");
  const closeBtn = document.getElementById("btn-chat-close");
  const sessionSelect = document.getElementById("chat-session-select");
  const newBtn = document.getElementById("btn-chat-new");
  const deleteBtn = document.getElementById("btn-chat-delete");
  const providerBtns = Array.from(document.querySelectorAll(".chat-provider-btn"));
  const modelSelect = document.getElementById("chat-model-select");
  const statusHint = document.getElementById("chat-provider-hint");
  const messagesEl = document.getElementById("chat-messages");
  const form = document.getElementById("chat-form");
  const input = document.getElementById("chat-input");
  const sendBtn = document.getElementById("btn-chat-send");
  const stopBtn = document.getElementById("btn-chat-stop");

  if (!panel || !toggleBtn) {
    return { isOpen: () => false, setOpen: () => {}, toggle: () => {} };
  }

  const rawStoredProvider = localStorage.getItem(STORAGE_KEYS.provider) || "claude";
  const initialProvider = rawStoredProvider === "gemini" ? "antigravity" : FALLBACK_PROVIDERS[rawStoredProvider] ? rawStoredProvider : "claude";

  const chat = {
    open: localStorage.getItem(STORAGE_KEYS.open) === "1",
    booted: false,
    providers: structuredClone(FALLBACK_PROVIDERS),
    provider: initialProvider,
    modelsByProvider: readStoredModels(),
    sessions: [],
    activeSessionId: localStorage.getItem(STORAGE_KEYS.sessionId) || null,
    messages: [],
    streaming: false,
    abortController: null,
  };

  function selectedModelFor(providerId) {
    const p = chat.providers[providerId] || FALLBACK_PROVIDERS[providerId];
    const saved = chat.modelsByProvider[providerId];
    if (saved && p?.models?.some((m) => m.id === saved)) return saved;
    return p?.models?.[0]?.id || "default";
  }

  function persistPrefs() {
    localStorage.setItem(STORAGE_KEYS.open, chat.open ? "1" : "0");
    localStorage.setItem(STORAGE_KEYS.provider, chat.provider);
    localStorage.setItem(STORAGE_KEYS.models, JSON.stringify(chat.modelsByProvider));
    if (chat.activeSessionId) {
      localStorage.setItem(STORAGE_KEYS.sessionId, chat.activeSessionId);
    } else {
      localStorage.removeItem(STORAGE_KEYS.sessionId);
    }
  }

  function scrollToBottom(force = false) {
    const gap = messagesEl.scrollHeight - messagesEl.scrollTop - messagesEl.clientHeight;
    if (force || gap < 90) {
      messagesEl.scrollTop = messagesEl.scrollHeight;
    }
  }

  function renderProvidersAndModels() {
    for (const btn of providerBtns) {
      const pid = btn.dataset.provider;
      const info = chat.providers[pid] || FALLBACK_PROVIDERS[pid];
      btn.classList.toggle("active", pid === chat.provider);
      btn.classList.toggle("is-available", !!info?.available);
      btn.classList.toggle("is-missing", !info?.available);
      btn.title = info?.available
        ? `${info.label} CLI ready${info.version ? ` (${info.version})` : ""}`
        : `${info?.label || pid} CLI not found on PATH`;
    }

    const active = chat.providers[chat.provider] || FALLBACK_PROVIDERS.claude;
    const curModel = selectedModelFor(chat.provider);
    modelSelect.innerHTML = (active.models || [])
      .map((m) => `<option value="${escapeHtml(m.id)}" ${m.id === curModel ? "selected" : ""}>${escapeHtml(m.label)}</option>`)
      .join("");

    if (!active.available) {
      const envName = chat.provider === "antigravity" ? "AI_MOOER_AGY_BIN" : "AI_MOOER_CLAUDE_BIN";
      statusHint.textContent = `${active.label} CLI not found — install it or set ${envName}.`;
      statusHint.classList.remove("hidden");
    } else {
      statusHint.textContent = "";
      statusHint.classList.add("hidden");
    }

    toggleBtn.classList.toggle("active", chat.open);
    toggleBtn.setAttribute("aria-expanded", chat.open ? "true" : "false");
    const anyAvailable = Object.values(chat.providers).some((p) => p?.available);
    toggleBtn.classList.toggle("has-cli", anyAvailable);
  }

  function renderSessionSelect() {
    if (chat.sessions.length === 0) {
      sessionSelect.innerHTML = `<option value="">New Chat</option>`;
      sessionSelect.disabled = false;
      deleteBtn.disabled = true;
      return;
    }
    sessionSelect.innerHTML = chat.sessions
      .map(
        (s) =>
          `<option value="${escapeHtml(s.id)}" ${s.id === chat.activeSessionId ? "selected" : ""}>${escapeHtml(s.title || "New Chat")}</option>`
      )
      .join("");
    if (!chat.activeSessionId) {
      sessionSelect.insertAdjacentHTML("afterbegin", `<option value="" selected>New Chat</option>`);
    }
    deleteBtn.disabled = !chat.activeSessionId || chat.streaming;
  }

  function renderToolSummaryHtml(tools, isStreamingMsg) {
    if (!tools || tools.length === 0) return "";
    const running = tools.filter((t) => t.status === "running").length;
    const failed = tools.filter((t) => t.status === "error").length;
    const lastLabel = tools[tools.length - 1]?.label || "tool";
    let summary = `${tools.length} tool${tools.length === 1 ? "" : "s"} used`;
    if (running > 0) {
      summary = `Running ${escapeHtml(lastLabel)}… (${tools.length})`;
    } else if (failed > 0) {
      summary = `${tools.length} tool${tools.length === 1 ? "" : "s"} (${failed} error${failed === 1 ? "" : "s"})`;
    }
    const pills = tools
      .map((t) => {
        const icon = t.status === "running" ? "…" : t.status === "error" ? "✕" : "✓";
        return `<span class="chat-tool-pill is-${escapeHtml(t.status || "done")}">${escapeHtml(t.label || t.name)} ${icon}</span>`;
      })
      .join("");
    return `<details class="chat-tools-group"${isStreamingMsg && running > 0 ? " open" : ""}>
      <summary>${summary}</summary>
      <div class="chat-tools-list">${pills}</div>
    </details>`;
  }

  function buildMessageHtml(msg, isStreamingMsg = false) {
    if (msg.role === "user") {
      return `<div class="chat-msg chat-msg-user" data-msg-id="${escapeHtml(msg.id)}">
        <div class="chat-bubble chat-bubble-user">${escapeHtml(msg.content).replace(/\n/g, "<br />")}</div>
      </div>`;
    }

    const providerLabel = (chat.providers[msg.provider]?.label || msg.provider || "AI").toUpperCase();
    const modelTag = msg.model && msg.model !== "default" && msg.model !== "auto" ? ` • ${msg.model}` : "";
    const toolsHtml = renderToolSummaryHtml(msg.tools, isStreamingMsg);
    const bodyHtml = msg.content
      ? `<div class="chat-md">${renderMarkdown(msg.content)}</div>`
      : isStreamingMsg
        ? `<div class="chat-thinking">Thinking…</div>`
        : "";
    const errorHtml = msg.error
      ? `<div class="chat-error-box">
          <div class="chat-error-text">${renderInlineMarkdown(escapeHtml(msg.error))}</div>
          ${
            msg.raw_log
              ? `<details class="chat-raw-log"><summary>Raw log</summary><pre>${escapeHtml(msg.raw_log)}</pre></details>`
              : ""
          }
        </div>`
      : "";

    return `<div class="chat-msg chat-msg-assistant" data-msg-id="${escapeHtml(msg.id)}">
      <div class="chat-msg-meta">${escapeHtml(providerLabel + modelTag)}</div>
      <div class="chat-bubble chat-bubble-assistant">
        ${toolsHtml}
        ${bodyHtml}
        ${errorHtml}
      </div>
    </div>`;
  }

  function renderMessages(forceScroll = false) {
    if (chat.messages.length === 0) {
      messagesEl.innerHTML = `<div class="chat-empty">
        <p class="chat-empty-title">AI Tone Engineer</p>
        <p class="chat-empty-sub">Ask for any song or artist tone, or request live tweaks to the active preset. Changes sync to Studio and GE200 RAM automatically; flash saves stay manual.</p>
      </div>`;
      return;
    }
    messagesEl.innerHTML = chat.messages
      .map((m, idx) => buildMessageHtml(m, chat.streaming && idx === chat.messages.length - 1))
      .join("");
    scrollToBottom(forceScroll);
  }

  function renderComposerState() {
    sendBtn.classList.toggle("hidden", chat.streaming);
    stopBtn.classList.toggle("hidden", !chat.streaming);
    input.disabled = chat.streaming;
    sessionSelect.disabled = chat.streaming;
    newBtn.disabled = chat.streaming;
    deleteBtn.disabled = !chat.activeSessionId || chat.streaming;
    modelSelect.disabled = chat.streaming;
    for (const btn of providerBtns) btn.disabled = chat.streaming;
  }

  function updateStreamingBubble(msg) {
    const node = messagesEl.querySelector(`.chat-msg[data-msg-id="${CSS.escape(msg.id)}"]`);
    if (!node) {
      renderMessages(false);
      return;
    }
    // Preserve whether user toggled the tools drawer while streaming
    const wasToolsOpen = node.querySelector(".chat-tools-group")?.open;
    const temp = document.createElement("div");
    temp.innerHTML = buildMessageHtml(msg, true);
    const nextNode = temp.firstElementChild;
    if (wasToolsOpen !== undefined) {
      const nextDetails = nextNode.querySelector(".chat-tools-group");
      if (nextDetails) nextDetails.open = wasToolsOpen;
    }
    node.replaceWith(nextNode);
    scrollToBottom(false);
  }

  async function refreshStatus() {
    try {
      const res = await api("/api/chat/status");
      if (res?.providers) {
        chat.providers = res.providers;
        if (!chat.providers[chat.provider] || (!chat.providers[chat.provider]?.available && res.default_provider && chat.providers[res.default_provider]?.available)) {
          chat.provider = res.default_provider || "claude";
        }
      }
      renderProvidersAndModels();
    } catch (err) {
      console.warn("Chat status check failed:", err);
    }
  }

  async function refreshSessions() {
    try {
      const list = await api("/api/chat/sessions");
      chat.sessions = Array.isArray(list) ? list : [];
      if (chat.activeSessionId && !chat.sessions.some((s) => s.id === chat.activeSessionId)) {
        chat.activeSessionId = chat.sessions[0]?.id || null;
      }
      renderSessionSelect();
    } catch (err) {
      console.warn("Chat sessions load failed:", err);
    }
  }

  async function loadSession(sessionId) {
    chat.activeSessionId = sessionId || null;
    persistPrefs();
    if (!sessionId) {
      chat.messages = [];
      renderSessionSelect();
      renderMessages(true);
      return;
    }
    try {
      const data = await api(`/api/chat/sessions/${encodeURIComponent(sessionId)}`);
      chat.messages = Array.isArray(data.messages) ? data.messages : [];
      renderSessionSelect();
      renderMessages(true);
    } catch (err) {
      toast(`Failed to load chat: ${err.message}`);
    }
  }

  async function ensureBooted() {
    await refreshStatus();
    if (!chat.booted) {
      chat.booted = true;
      await refreshSessions();
      if (chat.activeSessionId) {
        await loadSession(chat.activeSessionId);
      } else {
        renderMessages(true);
      }
    }
  }

  function applyOpenState() {
    panel.classList.toggle("hidden", !chat.open);
    backdrop?.classList.toggle("hidden", !chat.open);
    workspace?.classList.toggle("chat-open", chat.open);
    appShell?.classList.toggle("chat-open", chat.open);
    renderProvidersAndModels();
    persistPrefs();
  }

  function setOpen(nextOpen) {
    chat.open = !!nextOpen;
    applyOpenState();
    if (chat.open) {
      ensureBooted().catch(() => {});
      setTimeout(() => input.focus(), 40);
    }
  }

  function toggle() {
    setOpen(!chat.open);
  }

  async function sendMessage(text) {
    const content = text.trim();
    if (!content || chat.streaming) return;

    const provider = chat.provider;
    const model = selectedModelFor(provider);
    chat.modelsByProvider[provider] = model;
    persistPrefs();

    chat.streaming = true;
    renderComposerState();

    try {
      if (!chat.activeSessionId) {
        const created = await api("/api/chat/sessions", {
          method: "POST",
          body: { provider, model },
        });
        chat.activeSessionId = created.id;
        persistPrefs();
        await refreshSessions();
      }
    } catch (err) {
      chat.streaming = false;
      renderComposerState();
      toast(`Could not create chat: ${err.message}`);
      return;
    }

    const sessionId = chat.activeSessionId;
    const tempUser = {
      id: `tmp-u-${Date.now()}`,
      role: "user",
      content,
      provider,
      model,
    };
    const tempAsst = {
      id: `tmp-a-${Date.now()}`,
      role: "assistant",
      content: "",
      provider,
      model,
      tools: [],
      error: "",
      raw_log: "",
    };
    chat.messages.push(tempUser, tempAsst);
    input.value = "";
    autoResizeInput();
    renderMessages(true);

    const ac = new AbortController();
    chat.abortController = ac;

    try {
      const res = await fetch(`/api/chat/sessions/${encodeURIComponent(sessionId)}/messages`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify({ content, provider, model }),
        signal: ac.signal,
      });

      if (!res.ok || !res.body) {
        const errText = await res.text();
        let detail = errText;
        try {
          detail = JSON.parse(errText).detail || errText;
        } catch {}
        tempAsst.error = detail || `HTTP ${res.status}`;
        tempAsst.raw_log = errText;
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";

      const handleEvent = (evName, dataStr) => {
        let payload = {};
        try {
          payload = dataStr ? JSON.parse(dataStr) : {};
        } catch {
          return;
        }
        if (evName === "user_message" && payload.message) {
          tempUser.id = payload.message.id;
        } else if (evName === "delta" && payload.text) {
          tempAsst.content += payload.text;
          updateStreamingBubble(tempAsst);
        } else if (evName === "tool_start") {
          tempAsst.tools.push({
            id: payload.id || `t-${tempAsst.tools.length}`,
            name: payload.name || "tool",
            label: payload.label || payload.name || "tool",
            status: "running",
          });
          updateStreamingBubble(tempAsst);
        } else if (evName === "tool_end") {
          const found = tempAsst.tools.find((t) => t.id === payload.id);
          if (found) found.status = payload.status || "done";
          updateStreamingBubble(tempAsst);
        } else if (evName === "done" && payload.message) {
          Object.assign(tempAsst, payload.message);
        } else if (evName === "stopped") {
          if (payload.message) Object.assign(tempAsst, payload.message);
          else tempAsst.error = "Stopped by user.";
        } else if (evName === "error") {
          if (payload.message) {
            Object.assign(tempAsst, payload.message);
          } else {
            tempAsst.error = payload.error || "CLI request failed.";
            tempAsst.raw_log = payload.raw_log || "";
          }
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
        let sep;
        while ((sep = buffer.indexOf("\n\n")) !== -1) {
          const rawFrame = buffer.slice(0, sep);
          buffer = buffer.slice(sep + 2);
          let evName = "message";
          const dataLines = [];
          for (const line of rawFrame.split("\n")) {
            if (line.startsWith("event:")) evName = line.slice(6).trim();
            else if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
          }
          if (dataLines.length > 0) handleEvent(evName, dataLines.join("\n"));
        }
      }
    } catch (err) {
      if (err.name !== "AbortError") {
        tempAsst.error = `Stream error: ${err.message}`;
      } else if (!tempAsst.error && !tempAsst.content) {
        tempAsst.error = "Stopped by user.";
      }
    } finally {
      chat.abortController = null;
      chat.streaming = false;
      renderComposerState();
      renderMessages(false);
      await refreshSessions();
      input.focus();
    }
  }

  async function stopStreaming() {
    if (!chat.streaming || !chat.activeSessionId) return;
    stopBtn.disabled = true;
    try {
      await api(`/api/chat/sessions/${encodeURIComponent(chat.activeSessionId)}/stop`, { method: "POST" });
    } catch (err) {
      chat.abortController?.abort();
      console.warn("Stop chat failed:", err);
    } finally {
      stopBtn.disabled = false;
    }
  }

  function autoResizeInput() {
    input.style.height = "auto";
    input.style.height = `${Math.min(160, Math.max(46, input.scrollHeight))}px`;
  }

  toggleBtn.onclick = () => toggle();
  closeBtn.onclick = () => setOpen(false);
  backdrop?.addEventListener("click", () => setOpen(false));

  for (const btn of providerBtns) {
    btn.onclick = () => {
      if (chat.streaming) return;
      chat.provider = btn.dataset.provider;
      persistPrefs();
      renderProvidersAndModels();
    };
  }

  modelSelect.onchange = () => {
    chat.modelsByProvider[chat.provider] = modelSelect.value;
    persistPrefs();
  };

  sessionSelect.onchange = () => {
    if (chat.streaming) return;
    loadSession(sessionSelect.value || null);
  };

  newBtn.onclick = () => {
    if (chat.streaming) return;
    loadSession(null);
    input.focus();
  };

  deleteBtn.onclick = async () => {
    if (!chat.activeSessionId || chat.streaming) return;
    const targetId = chat.activeSessionId;
    try {
      await api(`/api/chat/sessions/${encodeURIComponent(targetId)}`, { method: "DELETE" });
      chat.activeSessionId = null;
      await refreshSessions();
      await loadSession(chat.sessions[0]?.id || null);
    } catch (err) {
      toast(`Delete failed: ${err.message}`);
    }
  };

  form.onsubmit = (e) => {
    e.preventDefault();
    sendMessage(input.value);
  };

  input.addEventListener("input", autoResizeInput);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      sendMessage(input.value);
    }
  });

  stopBtn.onclick = () => stopStreaming();

  // Keyboard shortcut: Cmd/Ctrl + K toggles AI Chat
  window.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === "k") {
      e.preventDefault();
      toggle();
    }
  });

  // Restore saved panel open state on boot
  applyOpenState();
  if (chat.open) {
    ensureBooted().catch(() => {});
  } else {
    refreshStatus().catch(() => {});
  }

  return {
    isOpen: () => chat.open,
    setOpen,
    toggle,
  };
}
