const API_BASE = "/api/v1";

const state = {
  history: [],
};

function getSessionId() {
  return document.getElementById("session-id").value.trim() || "default";
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = String(text ?? "");
  return div.innerHTML;
}

function renderMarkdown(raw) {
  let html = escapeHtml(raw || "");
  const codeBlocks = [];

  // Extract fenced code blocks before inline/line formatting so code stays intact
  html = html.replace(/```([\s\S]*?)```/g, (_m, code) => {
    const idx = codeBlocks.length;
    codeBlocks.push(`<pre><code>${code.trim()}</code></pre>`);
    return `\u0000CODEBLOCK_${idx}\u0000`;
  });

  // Inline code
  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
  // Bold & italic (avoid matching path wildcards like /agent/*)
  html = html.replace(/\*\*([^*\n]+?)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/(^|[\s(])\*([^*\s][^*\n]*?)\*(?=$|[\s.,:;!?)])/g, "$1<em>$2</em>");

  const lines = html.split(/\r?\n/);
  const out = [];
  let inList = false;

  for (const line of lines) {
    const trimmed = line.trim();
    if (trimmed.startsWith("\u0000CODEBLOCK_")) {
      if (inList) { out.push("</ul>"); inList = false; }
      out.push(trimmed);
    } else if (trimmed.startsWith("### ")) {
      if (inList) { out.push("</ul>"); inList = false; }
      out.push(`<h3>${trimmed.slice(4)}</h3>`);
    } else if (trimmed.startsWith("## ")) {
      if (inList) { out.push("</ul>"); inList = false; }
      out.push(`<h3>${trimmed.slice(3)}</h3>`);
    } else if (trimmed.startsWith("- ")) {
      if (!inList) { out.push("<ul>"); inList = true; }
      out.push(`<li>${trimmed.slice(2)}</li>`);
    } else {
      if (inList) { out.push("</ul>"); inList = false; }
      if (trimmed) out.push(`<p>${line}</p>`);
    }
  }
  if (inList) out.push("</ul>");

  let rendered = out.join("");
  codeBlocks.forEach((block, idx) => {
    rendered = rendered.replace(`\u0000CODEBLOCK_${idx}\u0000`, block);
  });
  return rendered;
}

async function fetchJson(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      if (errBody && errBody.detail) detail = `${detail}: ${errBody.detail}`;
    } catch {
      // Ignore non-JSON error body
    }
    throw new Error(detail);
  }
  return res.json();
}

function renderEmptyChatState() {
  const feed = document.getElementById("chat-feed");
  feed.innerHTML = `
    <div class="empty-state">
      <h3>Welcome to AgentProject</h3>
      <p>Ask about your uploaded notes, project architecture, or general topics:</p>
      <div class="chip-row">
        <button class="chip" data-prompt="What is AgentProject and how does the agent pipeline work?">Explain AgentProject pipeline</button>
        <button class="chip" data-prompt="How does SSE streaming work?">How does streaming work?</button>
        <button class="chip" data-prompt="What REST API endpoints are available?">List API endpoints</button>
      </div>
    </div>`;
  feed.querySelectorAll(".chip[data-prompt]").forEach((btn) => {
    btn.addEventListener("click", () => sendPrompt(btn.dataset.prompt));
  });
}

function appendMessage(role, content, asMarkdown = false) {
  const feed = document.getElementById("chat-feed");
  const empty = feed.querySelector(".empty-state");
  if (empty) empty.remove();

  const el = document.createElement("div");
  el.className = `msg ${role === "user" ? "msg-user" : "msg-agent"}`;
  el.innerHTML = `<div class="msg-meta"><span>${role === "user" ? "You" : "Agent"}</span></div><div class="msg-body"></div>`;
  const bodyEl = el.querySelector(".msg-body");
  if (asMarkdown && role !== "user") {
    bodyEl.innerHTML = renderMarkdown(content);
  } else {
    bodyEl.textContent = content;
  }
  feed.appendChild(el);
  feed.scrollTop = feed.scrollHeight;
  return el;
}

function attachSourcesAndSuggestions(agentEl, sources, suggestions, metaText) {
  if (metaText) {
    agentEl.querySelector(".msg-meta").innerHTML = metaText;
  }

  if (sources && sources.length > 0) {
    const box = document.createElement("div");
    box.className = "sources-box";
    box.innerHTML =
      `<span class="label">Sources:</span>` +
      sources
        .map(
          (s) =>
            `<div class="source-pill"><strong>${escapeHtml(s.title)}</strong> (<code>${escapeHtml(
              s.source
            )}</code>) — ${escapeHtml(s.snippet)}</div>`
        )
        .join("");
    agentEl.appendChild(box);
  }

  if (suggestions && suggestions.length > 0) {
    const row = document.createElement("div");
    row.className = "chip-row";
    row.style.marginTop = "10px";
    row.style.justifyContent = "flex-start";
    suggestions.forEach((text) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip";
      btn.textContent = text;
      btn.addEventListener("click", () => sendPrompt(text));
      row.appendChild(btn);
    });
    agentEl.appendChild(row);
  }
}

async function syncSessionHistory() {
  const sessionId = getSessionId();
  const feed = document.getElementById("chat-feed");
  state.history = [];
  feed.innerHTML = "";

  try {
    const records = await fetchJson(
      `${API_BASE}/agent/chats?session_id=${encodeURIComponent(sessionId)}`
    );
    if (!records.length) {
      renderEmptyChatState();
      return;
    }
    records.forEach((rec) => {
      appendMessage("user", rec.prompt);
      const agentEl = appendMessage("agent", rec.answer, true);
      agentEl.querySelector(".msg-meta").innerHTML = `<span>Agent</span><span>mode: ${escapeHtml(
        rec.mode
      )}</span>`;
      state.history.push(
        { role: "user", content: rec.prompt },
        { role: "assistant", content: rec.answer }
      );
    });
  } catch {
    renderEmptyChatState();
  }
}

async function sendPrompt(prompt) {
  const input = document.getElementById("chat-input");
  const sendBtn = document.getElementById("send-btn");
  if (sendBtn.disabled) return;
  const useStream = true;
  const useSearch = true;
  const useWebSearch = true;
  const sessionId = getSessionId();

  appendMessage("user", prompt);
  input.value = "";
  sendBtn.disabled = true;

  const agentEl = appendMessage("agent", useStream ? "Connecting..." : "Thinking...");
  const bodyEl = agentEl.querySelector(".msg-body");

  const payload = {
    prompt,
    session_id: sessionId,
    use_search: useSearch,
    use_web_search: useWebSearch,
    history: state.history.slice(-8),
  };

  try {
    if (!useStream) {
      const data = await fetchJson(`${API_BASE}/agent/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      bodyEl.innerHTML = renderMarkdown(data.answer);
      attachSourcesAndSuggestions(
        agentEl,
        data.sources,
        data.suggestions,
        `<span>Agent</span><span>mode: ${escapeHtml(data.mode)}</span><span>model: ${escapeHtml(
          data.model
        )}</span>`
      );
      state.history.push(
        { role: "user", content: prompt },
        { role: "assistant", content: data.answer }
      );
    } else {
      const res = await fetch(`${API_BASE}/agent/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok || !res.body) {
        let detail = `HTTP ${res.status}`;
        try {
          const errBody = await res.json();
          if (errBody && errBody.detail) detail = `${detail}: ${errBody.detail}`;
        } catch {
          // Ignore parse error
        }
        throw new Error(detail);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let streamedText = "";
      let collectedSources = [];
      let currentEvent = "message";

      bodyEl.textContent = "";

      const processLine = (line) => {
        if (line === "") {
          currentEvent = "message";
          return;
        }
        if (line.startsWith("event:")) {
          currentEvent = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          const raw = line.slice(5).trim();
          if (!raw || currentEvent === "ping") return;
          let parsed;
          try {
            parsed = JSON.parse(raw);
          } catch {
            return;
          }
          if (currentEvent === "status") {
            agentEl.querySelector(".msg-meta").textContent = `Agent — ${parsed.stage}...`;
          } else if (currentEvent === "sources") {
            collectedSources = parsed.sources || [];
          } else if (currentEvent === "token") {
            streamedText += parsed.token;
            bodyEl.innerHTML = renderMarkdown(streamedText);
            const feed = document.getElementById("chat-feed");
            feed.scrollTop = feed.scrollHeight;
          } else if (currentEvent === "done") {
            bodyEl.innerHTML = renderMarkdown(parsed.answer || streamedText);
            attachSourcesAndSuggestions(
              agentEl,
              collectedSources,
              parsed.suggestions || [],
              `<span>Agent</span><span>mode: ${escapeHtml(
                parsed.mode
              )}</span><span>model: ${escapeHtml(parsed.model)}</span>`
            );
            state.history.push(
              { role: "user", content: prompt },
              { role: "assistant", content: parsed.answer || streamedText }
            );
          }
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) {
          buffer += decoder.decode();
          if (buffer.trim()) processLine(buffer.trim());
          break;
        }
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split(/\r?\n/);
        buffer = lines.pop() || "";
        lines.forEach(processLine);
      }
    }
  } catch (err) {
    bodyEl.textContent = `Request error: ${err.message}`;
  } finally {
    sendBtn.disabled = false;
    input.focus();
    const feed = document.getElementById("chat-feed");
    feed.scrollTop = feed.scrollHeight;
  }
}

async function loadKnowledge() {
  const listEl = document.getElementById("knowledge-list");
  try {
    const docs = await fetchJson(`${API_BASE}/knowledge`);
    if (!docs.length) {
      listEl.innerHTML = `<p class="muted">Knowledge base is empty. Add a note or upload a file above.</p>`;
      return;
    }
    listEl.innerHTML = docs
      .map(
        (doc) => `
      <div class="card">
        <div class="status-row">
          <div>
            <strong>${escapeHtml(doc.title)}</strong>
            <span class="mono muted">(${escapeHtml(doc.source)})</span>
          </div>
          <button class="btn-danger btn-sm delete-kb-btn" data-id="${doc.id}">Delete</button>
        </div>
        <p class="muted">${escapeHtml(doc.content)}</p>
      </div>`
      )
      .join("");

    listEl.querySelectorAll(".delete-kb-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await fetchJson(`${API_BASE}/knowledge/${btn.dataset.id}`, { method: "DELETE" });
          await loadKnowledge();
        } catch (err) {
          listEl.insertAdjacentHTML(
            "afterbegin",
            `<p class="muted">Delete failed: ${escapeHtml(err.message)}</p>`
          );
        }
      });
    });
  } catch (err) {
    listEl.innerHTML = `<p class="muted">Failed to load knowledge base: ${escapeHtml(err.message)}</p>`;
  }
}

async function runSearch(query) {
  const container = document.getElementById("search-results");
  const includeWeb = document.getElementById("toggle-search-web").checked;
  container.innerHTML = `<p class="muted">Searching...</p>`;
  try {
    const data = await fetchJson(
      `${API_BASE}/search?query=${encodeURIComponent(query)}&include_web=${includeWeb}`
    );
    if (!data.results.length) {
      container.innerHTML = `<p class="muted">No results matched "${escapeHtml(query)}".</p>`;
      return;
    }

    container.innerHTML = data.results
      .map(
        (hit) => `
      <div class="card">
        <div class="status-row">
          <strong>${escapeHtml(hit.title)}</strong>
          <span class="badge badge-ok">score ${hit.score}</span>
        </div>
        <p>${escapeHtml(hit.snippet)}</p>
        <span class="mono muted">${escapeHtml(hit.source)}</span>
      </div>`
      )
      .join("");
  } catch (err) {
    container.innerHTML = `<p class="muted">Search failed: ${escapeHtml(err.message)}</p>`;
  }
}

async function loadSettings() {
  const baseUrlInput = document.getElementById("setting-base-url");
  const modelInput = document.getElementById("setting-model");
  const hint = document.getElementById("masked-key-hint");

  try {
    const data = await fetchJson(`${API_BASE}/agent/settings`);
    baseUrlInput.value = data.openai_base_url || "";
    modelInput.value = data.openai_model || "gpt-4o-mini";
    hint.textContent = data.has_api_key ? `(configured: ${data.masked_api_key})` : "(not configured)";
  } catch {
    hint.textContent = "(unavailable)";
  }
}

async function loadInterface() {
  const container = document.getElementById("interface-content");
  try {
    const data = await fetchJson(`${API_BASE}/agent/interface`);
    const graphNodes = (data.graph?.nodes || [])
      .map((n) => `<code>${escapeHtml(n)}</code>`)
      .join(" &rarr; ");
    const rows = (data.endpoints || [])
      .map(
        (ep) => `
      <tr>
        <td><span class="badge">${escapeHtml(ep.method)}</span></td>
        <td><code>${escapeHtml(ep.path)}</code></td>
        <td>${escapeHtml(ep.description)}</td>
      </tr>`
      )
      .join("");

    container.innerHTML = `
      <div class="card">
        <h3>${escapeHtml(data.name)} (v${escapeHtml(data.version)})</h3>
        <p>${escapeHtml(data.purpose)}</p>
        <p class="muted">Agent Graph: ${graphNodes}</p>
      </div>
      <div class="card">
        <h3>Endpoints</h3>
        <table class="endpoint-table">
          <thead><tr><th>Method</th><th>Path</th><th>Description</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;
  } catch (err) {
    container.innerHTML = `<p class="muted">Failed to load interface metadata: ${escapeHtml(
      err.message
    )}</p>`;
  }
}

async function loadTelemetry() {
  const statsEl = document.getElementById("usage-stats");
  const listEl = document.getElementById("chat-history-list");
  const sessionId = getSessionId();

  try {
    const [usage, chats] = await Promise.all([
      fetchJson(`${API_BASE}/agent/usage`),
      fetchJson(`${API_BASE}/agent/chats?session_id=${encodeURIComponent(sessionId)}`),
    ]);

    const statItems = [
      ["Total Requests", usage.total_requests],
      ["Chat Requests", usage.chat_requests],
      ["Stream Requests", usage.stream_requests],
      ["Search Requests", usage.search_requests],
      ["Live LLM", usage.live_llm_requests],
      ["Local Knowledge", usage.fallback_requests],
    ];

    statsEl.innerHTML = statItems
      .map(
        ([label, val]) =>
          `<div class="stat-box"><div class="stat-value">${val}</div><div class="stat-label">${label}</div></div>`
      )
      .join("");

    if (!chats.length) {
      listEl.innerHTML = `<p class="muted">No saved chats for session "${escapeHtml(
        sessionId
      )}".</p>`;
      return;
    }

    listEl.innerHTML = chats
      .slice()
      .reverse()
      .map(
        (item) => `
      <div class="card">
        <div class="status-row">
          <strong>#${item.id} (${escapeHtml(item.session_id)})</strong>
          <span class="badge">${escapeHtml(item.mode)}</span>
        </div>
        <p><strong>Prompt:</strong> ${escapeHtml(item.prompt)}</p>
        <div class="muted msg-body">${renderMarkdown(item.answer)}</div>
      </div>`
      )
      .join("");
  } catch (err) {
    statsEl.innerHTML = "";
    listEl.innerHTML = `<p class="muted">Failed to load telemetry: ${escapeHtml(err.message)}</p>`;
  }
}

function switchTab(tab) {
  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tab);
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${tab}`);
  });
  if (tab === "dashboard") loadDashboard();
  if (tab === "knowledge") loadKnowledge();
  if (tab === "settings") loadSettings();
  if (tab === "interface") loadInterface();
  if (tab === "telemetry") loadTelemetry();
}

async function loadDashboard() {
  const statsEl = document.getElementById("dashboard-stats");
  const docsEl = document.getElementById("dashboard-recent-docs");
  const chatsEl = document.getElementById("dashboard-recent-chats");
  const sessionId = getSessionId();

  try {
    const [usage, docs, chats, settingsData] = await Promise.all([
      fetchJson(`${API_BASE}/agent/usage`),
      fetchJson(`${API_BASE}/knowledge?limit=500`),
      fetchJson(`${API_BASE}/agent/chats?session_id=${encodeURIComponent(sessionId)}&limit=200`),
      fetchJson(`${API_BASE}/agent/settings`),
    ]);

    const modeLabel = settingsData.llm_mode === "live" ? "Live LLM" : "Local Knowledge";
    const items = [
      ["Knowledge Docs", docs.length],
      ["Session Chats", chats.length],
      ["Total Requests", usage.total_requests],
      ["LLM Mode", modeLabel],
    ];

    statsEl.innerHTML = items
      .map(
        ([label, val]) =>
          `<div class="stat-box"><div class="stat-value">${escapeHtml(val)}</div><div class="stat-label">${escapeHtml(label)}</div></div>`
      )
      .join("");

    docsEl.innerHTML = docs.length
      ? docs
          .slice(0, 4)
          .map(
            (d) =>
              `<div class="source-pill"><strong>${escapeHtml(d.title)}</strong> <span class="mono">(${escapeHtml(d.source)})</span></div>`
          )
          .join("")
      : `<p class="muted">No documents stored yet.</p>`;

    chatsEl.innerHTML = chats.length
      ? chats
          .slice(-4)
          .reverse()
          .map(
            (c) =>
              `<div class="source-pill"><strong>${escapeHtml(c.prompt)}</strong><br/><span class="muted">mode: ${escapeHtml(c.mode)}</span></div>`
          )
          .join("")
      : `<p class="muted">No chats yet in session "${escapeHtml(sessionId)}".</p>`;
  } catch (err) {
    statsEl.innerHTML = `<p class="muted">Failed to load dashboard: ${escapeHtml(err.message)}</p>`;
  }
}

function setupTabs() {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  document.querySelectorAll(".action-card[data-jump]").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.jump));
  });
}

document.addEventListener("DOMContentLoaded", () => {
  setupTabs();
  loadDashboard();
  syncSessionHistory();

  document.getElementById("refresh-dashboard-btn").addEventListener("click", loadDashboard);

  document.getElementById("session-id").addEventListener("change", () => {
    syncSessionHistory();
    if (document.getElementById("tab-dashboard").classList.contains("active")) {
      loadDashboard();
    }
    if (document.getElementById("tab-telemetry").classList.contains("active")) {
      loadTelemetry();
    }
  });

  document.getElementById("chat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const val = document.getElementById("chat-input").value.trim();
    if (val) sendPrompt(val);
  });

  document.querySelectorAll(".chip[data-prompt]").forEach((btn) => {
    btn.addEventListener("click", () => sendPrompt(btn.dataset.prompt));
  });

  document.getElementById("knowledge-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const title = document.getElementById("kb-title").value.trim();
    const source = document.getElementById("kb-source").value.trim() || "user-note";
    const content = document.getElementById("kb-content").value.trim();
    const kbStatus = document.getElementById("kb-status");
    if (!title || !content) return;
    try {
      await fetchJson(`${API_BASE}/knowledge`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title, source, content }),
      });
      document.getElementById("kb-title").value = "";
      document.getElementById("kb-content").value = "";
      kbStatus.textContent = "Saved to Knowledge Base!";
      await loadKnowledge();
    } catch (err) {
      kbStatus.textContent = `Save failed: ${err.message}`;
    }
  });

  document.getElementById("kb-file").addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      document.getElementById("kb-title").value = file.name;
      document.getElementById("kb-source").value = file.name;
      document.getElementById("kb-content").value = String(reader.result || "");
      document.getElementById("kb-status").textContent = `Loaded "${file.name}" — click Save to store.`;
    };
    reader.readAsText(file);
    e.target.value = "";
  });

  document.getElementById("refresh-knowledge-btn").addEventListener("click", loadKnowledge);

  document.getElementById("search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const val = document.getElementById("search-input").value.trim();
    if (val) runSearch(val);
  });

  document.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("setting-base-url").value = btn.dataset.url;
      document.getElementById("setting-model").value = btn.dataset.model;
      document.getElementById("settings-status").textContent = `Preset selected: ${btn.textContent}. Paste your API key (if required) and Save or Test.`;
    });
  });

  document.getElementById("settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const statusEl = document.getElementById("settings-status");
    statusEl.textContent = "Saving...";
    try {
      const payload = {
        openai_base_url: document.getElementById("setting-base-url").value.trim(),
        openai_model: document.getElementById("setting-model").value.trim(),
        openai_api_key: document.getElementById("setting-api-key").value.trim() || null,
        clear_api_key: false,
      };
      await fetchJson(`${API_BASE}/agent/settings`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      document.getElementById("setting-api-key").value = "";
      statusEl.textContent = "Saved!";
      await loadSettings();
    } catch (err) {
      statusEl.textContent = `Error: ${err.message}`;
    }
  });

  document.getElementById("test-connection-btn").addEventListener("click", async () => {
    const statusEl = document.getElementById("settings-status");
    statusEl.textContent = "Testing connection...";
    try {
      const apiKeyVal = document.getElementById("setting-api-key").value.trim();
      const baseUrlVal = document.getElementById("setting-base-url").value.trim();
      const modelVal = document.getElementById("setting-model").value.trim();
      if (apiKeyVal || baseUrlVal || modelVal) {
        await fetchJson(`${API_BASE}/agent/settings`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            openai_base_url: baseUrlVal,
            openai_model: modelVal || "gpt-4o-mini",
            openai_api_key: apiKeyVal || null,
            clear_api_key: false,
          }),
        });
        document.getElementById("setting-api-key").value = "";
        await loadSettings();
      }
      const res = await fetchJson(`${API_BASE}/agent/settings/test`, { method: "POST" });
      statusEl.textContent = res.ok ? `OK: ${res.detail}` : `Not connected: ${res.detail}`;
    } catch (err) {
      statusEl.textContent = `Test failed: ${err.message}`;
    }
  });

  document.getElementById("clear-key-btn").addEventListener("click", async () => {
    const statusEl = document.getElementById("settings-status");
    try {
      await fetchJson(`${API_BASE}/agent/settings`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          openai_base_url: document.getElementById("setting-base-url").value.trim(),
          openai_model: document.getElementById("setting-model").value.trim(),
          clear_api_key: true,
        }),
      });
      statusEl.textContent = "API key cleared.";
      await loadSettings();
    } catch (err) {
      statusEl.textContent = `Error: ${err.message}`;
    }
  });

  document.getElementById("refresh-interface-btn").addEventListener("click", loadInterface);
  document.getElementById("refresh-telemetry-btn").addEventListener("click", loadTelemetry);
  document.getElementById("clear-chats-btn").addEventListener("click", async () => {
    const sessionId = getSessionId();
    try {
      await fetchJson(`${API_BASE}/agent/chats?session_id=${encodeURIComponent(sessionId)}`, {
        method: "DELETE",
      });
      await syncSessionHistory();
      await loadTelemetry();
    } catch (err) {
      document.getElementById("chat-history-list").innerHTML =
        `<p class="muted">Failed to clear chats: ${escapeHtml(err.message)}</p>`;
    }
  });
  document.getElementById("clear-usage-btn").addEventListener("click", async () => {
    try {
      await fetchJson(`${API_BASE}/agent/usage`, { method: "DELETE" });
      await loadTelemetry();
    } catch (err) {
      document.getElementById("chat-history-list").innerHTML =
        `<p class="muted">Failed to reset usage: ${escapeHtml(err.message)}</p>`;
    }
  });
});
