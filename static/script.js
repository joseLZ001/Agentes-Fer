const STORAGE_KEY = "fer_agentes_conversations_v1";

const agentSelect = document.getElementById("agent");
const newChatBtn = document.getElementById("new-chat");
const messages = document.getElementById("messages");
const form = document.getElementById("chat-form");
const input = document.getElementById("message");
const sendBtn = document.getElementById("send");

function createEmptyState() {
  return {
    previousResponseId: null,
    messages: [],
    loading: false,
  };
}

function loadConversations() {
  const initial = {
    agente1: createEmptyState(),
    agente2: createEmptyState(),
  };

  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return initial;
    const parsed = JSON.parse(raw);
    for (const agentKey of Object.keys(initial)) {
      if (parsed[agentKey]) {
        initial[agentKey] = {
          previousResponseId: parsed[agentKey].previousResponseId || null,
          messages: Array.isArray(parsed[agentKey].messages)
            ? parsed[agentKey].messages
            : [],
          loading: false,
        };
      }
    }
  } catch {
    // Si sessionStorage no está disponible o contiene JSON inválido, inicia limpio
  }
  return initial;
}

const conversations = loadConversations();

function getAgentState(agentKey) {
  if (!conversations[agentKey]) {
    conversations[agentKey] = createEmptyState();
  }
  return conversations[agentKey];
}

function saveConversations() {
  try {
    const serializable = {};
    for (const [agentKey, state] of Object.entries(conversations)) {
      serializable[agentKey] = {
        previousResponseId: state.previousResponseId,
        messages: state.messages,
      };
    }
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(serializable));
  } catch {
    // Ignorar errores de almacenamiento en modos restringidos del navegador
  }
}

function createMessageElement(text, type, meta = null) {
  const div = document.createElement("div");
  div.className = "msg " + type;

  if (meta && meta.liveInventory) {
    const badge = document.createElement("span");
    badge.className = "tool-badge";
    badge.textContent = "Inventario en tiempo real · Supabase";
    div.appendChild(badge);
  }

  const body = document.createElement("div");
  body.textContent = text;
  div.appendChild(body);
  return div;
}

function appendMessageElement(text, type, meta = null) {
  const div = createMessageElement(text, type, meta);
  messages.appendChild(div);
  messages.scrollTop = messages.scrollHeight;
  return div;
}

function syncControls(agentKey) {
  const state = getAgentState(agentKey);
  sendBtn.disabled = state.loading;
  newChatBtn.disabled = state.loading;
}

function renderMessages(agentKey) {
  const state = getAgentState(agentKey);
  messages.innerHTML = "";
  for (const item of state.messages) {
    appendMessageElement(item.text, item.type, item.meta || null);
  }
  if (state.loading) {
    const loadingText =
      agentKey === "agente1"
        ? "Consultando catálogo e inventario en tiempo real..."
        : "Consultando al agente...";
    appendMessageElement(loadingText, "bot loading-msg");
  }
  syncControls(agentKey);
}

// Al cambiar de agente se restaura su historial y contexto independiente
agentSelect.addEventListener("change", () => {
  renderMessages(agentSelect.value);
  input.focus();
});

newChatBtn.addEventListener("click", async () => {
  const targetAgent = agentSelect.value;
  const state = getAgentState(targetAgent);
  if (state.loading) return;

  const prevId = state.previousResponseId;
  state.previousResponseId = null;
  state.messages = [];
  saveConversations();

  if (agentSelect.value === targetAgent) {
    renderMessages(targetAgent);
    input.focus();
  }

  try {
    await fetch("/api/chat/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        agent: targetAgent,
        previous_response_id: prevId,
      }),
    });
  } catch {
    // El estado local del cliente ya quedó reiniciado incluso si falla la notificación
  }
});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;

  const targetAgent = agentSelect.value;
  const state = getAgentState(targetAgent);
  if (state.loading) return;

  state.messages.push({ text, type: "user" });
  state.loading = true;
  saveConversations();

  input.value = "";
  renderMessages(targetAgent);

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        agent: targetAgent,
        message: text,
        previous_response_id: state.previousResponseId,
      }),
    });
    const data = await res.json();

    if (!res.ok) {
      state.messages.push({
        text: data.detail || "Error al consultar el agente",
        type: "error",
      });
    } else {
      if (data.previous_response_id) {
        state.previousResponseId = data.previous_response_id;
      }
      const usedInventory =
        Array.isArray(data.used_tools) &&
        data.used_tools.includes("consultar_inventario_ferreyros");
      state.messages.push({
        text: data.reply,
        type: "bot",
        meta: usedInventory ? { liveInventory: true } : null,
      });
    }
  } catch {
    state.messages.push({
      text: "No se pudo conectar con el servidor",
      type: "error",
    });
  } finally {
    state.loading = false;
    saveConversations();
    if (agentSelect.value === targetAgent) {
      renderMessages(targetAgent);
      input.focus();
    }
  }
});

renderMessages(agentSelect.value);