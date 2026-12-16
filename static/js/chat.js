let currentUser = null;
let currentSessionId = null;
const t = window.appI18n?.t || ((key) => key);

const chatMessagesElement = document.getElementById("chat-messages");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const creditInfo = document.getElementById("credit-info");
const adminLink = document.getElementById("admin-link");
const filesInput = document.getElementById("files-input");
const uploadStatus = document.getElementById("upload-status");
const filesLabel = document.getElementById("files-label");
const accountMenuBtn = document.getElementById("account-menu-btn");
const accountMenu = document.getElementById("account-menu");

function addMessage(role, text, options = {}) {
  const messageWrapper = document.createElement("article");
  messageWrapper.className = `message ${role}`;
  const roleLabel = role === "user" ? t("you_role") : t("assistant_role");
  const label = document.createElement("div");
  label.className = "message-role";
  label.textContent = roleLabel;
  const content = document.createElement("div");
  content.className = "message-content";
  content.dir = "auto";
  content.textContent = text;
  messageWrapper.append(label, content);
  chatMessagesElement.appendChild(messageWrapper);
  chatMessagesElement.scrollTop = chatMessagesElement.scrollHeight;
  return messageWrapper;
}

function ensureSingleSessionId(sessionId) {
  if (typeof sessionId === "string" && sessionId.trim()) {
    currentSessionId = sessionId;
  }
}

async function apiGet(url) {
  const response = await fetch(url);
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.detail || t("request_failed"));
  }
  return response.json();
}

async function apiPost(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || t("request_failed"));
  }
  return data;
}

async function ensureAuth() {
  try {
    currentUser = await apiGet("/api/auth/me");
    creditInfo.textContent = t("credits_label", {
      used: currentUser.used_today,
      limit: currentUser.daily_limit,
    });
    if (currentUser.role === "admin") {
      adminLink.classList.remove("hidden");
    }
  } catch (error) {
    window.location.href = "/";
  }
}

function updateFileLabel() {
  const count = filesInput?.files?.length || 0;
  if (!filesLabel) {
    return;
  }
  if (count === 0) {
    filesLabel.textContent = t("no_file_selected");
    return;
  }
  filesLabel.textContent = t("selected_files", { count });
}

function initAccountMenu() {
  if (!accountMenuBtn || !accountMenu) {
    return;
  }

  accountMenuBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    accountMenu.classList.toggle("hidden");
  });

  document.addEventListener("click", (event) => {
    if (
      !accountMenu.contains(event.target) &&
      event.target !== accountMenuBtn
    ) {
      accountMenu.classList.add("hidden");
    }
  });
}

async function refreshSessions() {
  const data = await apiGet("/api/chat/sessions");
  if (Array.isArray(data.items) && data.items.length) {
    const firstSession = data.items[0];
    ensureSingleSessionId(firstSession.id || firstSession._id);
  }
  if (currentSessionId) {
    await loadSession(currentSessionId);
  }
}

async function loadSession(sessionId) {
  currentSessionId = sessionId;
  const data = await apiGet(`/api/chat/sessions/${sessionId}/messages`);
  chatMessagesElement.innerHTML = "";
  for (const message of data.items) {
    addMessage(message.role, message.content);
  }
}

async function createNewSession() {
  const data = await apiPost("/api/chat/sessions/new", {});
  ensureSingleSessionId(data?.session?.id || data?.session?._id);
  if (currentSessionId) {
    await loadSession(currentSessionId);
  }
}

async function uploadFiles() {
  const files = filesInput.files;
  if (!files || !files.length) {
    return;
  }
  if (!currentSessionId) {
    await createNewSession();
  }
  uploadStatus.textContent = t("upload_in_progress");
  const formData = new FormData();
  formData.append("session_id", currentSessionId);
  for (const file of files) {
    formData.append("files", file);
  }

  const response = await fetch("/api/chat/upload", {
    method: "POST",
    body: formData,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    uploadStatus.textContent = data.detail || t("upload_failed");
    return;
  }
  const uploadedCount = Array.isArray(data.uploaded) ? data.uploaded.length : 0;
  const analyses = Array.isArray(data.analyses) ? data.analyses : [];

  if (analyses.length) {
    for (const item of analyses) {
      addMessage("user", t("image_uploaded_note", { name: item.file_name }), {
        raw: true,
      });
      addMessage("assistant", item.analysis || t("image_analysis_failed"));
    }
  }

  if (
    data.credits &&
    typeof data.credits.used === "number" &&
    typeof data.credits.limit === "number"
  ) {
    creditInfo.textContent = t("credits_label", {
      used: data.credits.used,
      limit: data.credits.limit,
    });
  }

  uploadStatus.textContent = t("upload_done", { count: uploadedCount });
  await refreshSessions();
}

async function streamMessage(userText) {
  if (!currentSessionId) {
    await createNewSession();
  }

  addMessage("user", userText, { raw: true });
  const assistantNode = addMessage("assistant", "");
  const contentNode = assistantNode.querySelector(".message-content");

  const response = await fetch("/api/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message: userText,
      session_id: currentSessionId,
      use_web_search: false,
    }),
  });

  if (!response.ok || !response.body) {
    const data = await response.json().catch(() => ({}));
    contentNode.textContent = data.detail || t("stream_error");
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let fullText = "";
  let streamFailed = false;

  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split("\n\n");
    buffer = events.pop() || "";

    for (const eventChunk of events) {
      if (!eventChunk.startsWith("data:")) {
        continue;
      }
      const jsonRaw = eventChunk.replace(/^data:\s*/, "").trim();
      let payload;
      try {
        payload = JSON.parse(jsonRaw);
      } catch {
        continue;
      }

      if (payload.type === "token") {
        fullText += payload.value;
        contentNode.textContent = fullText;
        chatMessagesElement.scrollTop = chatMessagesElement.scrollHeight;
      } else if (payload.type === "meta") {
        currentSessionId = payload.session_id || currentSessionId;
        creditInfo.textContent = t("credits_label", {
          used: payload.used,
          limit: payload.limit,
        });
      } else if (payload.type === "error") {
        streamFailed = true;
        contentNode.textContent = payload.message;
      }
    }
  }
  if (fullText && !streamFailed) await refreshSessions();
}

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = chatInput.value.trim();
  if (!text) {
    return;
  }
  const send = chatForm.querySelector("button[type=submit]");
  if (send.disabled) return;
  send.disabled = true;
  chatInput.value = "";
  try {
    await streamMessage(text);
  } catch (error) {
    addMessage("assistant", error.message || t("generic_error"), { raw: true });
  } finally {
    send.disabled = false;
  }
});

filesInput.addEventListener("change", async () => {
  updateFileLabel();
  try {
    await uploadFiles();
  } catch (error) {
    uploadStatus.textContent = error.message;
  }
});

document.getElementById("logout-btn").addEventListener("click", async () => {
  await fetch("/api/auth/logout", { method: "POST" });
  window.location.href = "/";
});

document.addEventListener("click", (event) => {
  if (!event.target.closest("[data-lang-toggle]")) {
    return;
  }
  if (currentUser) {
    creditInfo.textContent = t("credits_label", {
      used: currentUser.used_today,
      limit: currentUser.daily_limit,
    });
  }
  updateFileLabel();
});

(async function init() {
  initAccountMenu();
  updateFileLabel();
  await ensureAuth();
  await createNewSession();
})();
