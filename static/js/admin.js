const t = window.appI18n?.t || ((key) => key);

async function apiGet(url) {
  const response = await fetch(url);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || t("request_failed"));
  }
  return data;
}

async function apiPatch(url, payload) {
  const response = await fetch(url, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || t("request_failed"));
  }
  return data;
}

async function apiDelete(url) {
  const response = await fetch(url, { method: "DELETE" });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || t("request_failed"));
  }
  return data;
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

const errorLabel = document.getElementById("admin-error");
let me = null;

function setError(message) {
  errorLabel.textContent = message || "";
}

function renderStats(stats) {
  const statsGrid = document.getElementById("stats-grid");
  statsGrid.innerHTML = "";
  const cards = [
    [t("user_col"), stats.total_users],
    [t("status_col"), stats.blocked_users],
    [t("usage_col"), stats.messages_today],
    ["Cost ($)", stats.total_cost_today],
    ["Prompt Tokens", stats.total_prompt_tokens],
    ["Completion Tokens", stats.total_completion_tokens],
    [t("invites_title"), stats.active_invites],
  ];

  for (const [label, value] of cards) {
    const card = document.createElement("article");
    card.className = "stat-card";
    card.innerHTML = `<h3>${label}</h3><p>${value}</p>`;
    statsGrid.appendChild(card);
  }
}

function renderUsers(items) {
  const tbody = document.getElementById("users-body");
  tbody.innerHTML = "";

  for (const user of items) {
    const statusText = user.is_blocked ? t("user_blocked") : t("user_active");
    const blockText = user.is_blocked ? t("unblock_btn") : t("block_btn");

    const row = document.createElement("tr");
    row.innerHTML = `
      <td>${user.username}<br/><small>${user.email}</small></td>
      <td>
        <select class="role-select" data-id="${user.id}">
          <option value="user" ${user.role === "user" ? "selected" : ""}>user</option>
          <option value="admin" ${user.role === "admin" ? "selected" : ""}>admin</option>
        </select>
      </td>
      <td>${statusText}</td>
      <td>
        <input type="number" min="1" class="limit-input" data-id="${user.id}" value="${user.daily_limit}" />
        <small>${user.used_today}/${user.daily_limit}</small>
      </td>
      <td>
        <button class="toggle-block" data-id="${user.id}" data-state="${user.is_blocked}">${blockText}</button>
        <button class="save-user" data-id="${user.id}">${t("save_btn")}</button>
        <button class="reset-password" data-id="${user.id}">${t("change_password_btn")}</button>
        <button class="delete-user danger" data-id="${user.id}" ${me?.id === user.id ? "disabled" : ""}>${t("delete_user_btn")}</button>
      </td>
    `;
    tbody.appendChild(row);
  }

  document.querySelectorAll(".toggle-block").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        const userId = button.dataset.id;
        const currentState = button.dataset.state === "true";
        await apiPatch(`/api/admin/users/${userId}`, {
          is_blocked: !currentState,
        });
        await loadAll();
      } catch (error) {
        setError(error.message);
      }
    });
  });

  document.querySelectorAll(".save-user").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        const userId = button.dataset.id;
        const role = document.querySelector(
          `.role-select[data-id="${userId}"]`,
        ).value;
        const dailyLimit = Number(
          document.querySelector(`.limit-input[data-id="${userId}"]`).value,
        );
        await apiPatch(`/api/admin/users/${userId}`, {
          role,
          daily_limit: dailyLimit,
        });
        await loadAll();
      } catch (error) {
        setError(error.message);
      }
    });
  });

  document.querySelectorAll(".delete-user").forEach((button) => {
    button.addEventListener("click", async () => {
      if (button.disabled) {
        return;
      }
      if (!confirm(t("confirm_delete_user"))) {
        return;
      }
      try {
        await apiDelete(`/api/admin/users/${button.dataset.id}`);
        await loadAll();
      } catch (error) {
        setError(error.message);
      }
    });
  });

  document.querySelectorAll(".reset-password").forEach((button) => {
    button.addEventListener("click", async () => {
      const userId = button.dataset.id;
      const first = window.prompt(t("enter_new_password"), "");
      if (first === null) {
        return;
      }
      const second = window.prompt(t("confirm_new_password"), "");
      if (second === null) {
        return;
      }
      if (first !== second) {
        setError(t("password_mismatch"));
        return;
      }

      try {
        await apiPost(`/api/admin/users/${userId}/password`, {
          new_password: first,
        });
        setError("");
        alert(t("password_updated"));
      } catch (error) {
        setError(error.message);
      }
    });
  });
}

function renderInvites(items) {
  const tbody = document.getElementById("invites-body");
  tbody.innerHTML = "";
  for (const invite of items) {
    const status = invite.is_active ? t("invite_active") : t("invite_disabled");
    const row = document.createElement("tr");
    row.innerHTML = `
      <td>${invite.code}</td>
      <td>${invite.uses}/${invite.max_uses}</td>
      <td>${invite.expires_at ? new Date(invite.expires_at).toLocaleString() : "--"}</td>
      <td>${status}</td>
      <td>
        <button class="toggle-invite" data-id="${invite.id || invite._id}">${t("toggle_btn")}</button>
        <button class="delete-invite danger" data-id="${invite.id || invite._id}">${t("delete_btn")}</button>
      </td>
    `;
    tbody.appendChild(row);
  }

  document.querySelectorAll(".toggle-invite").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        await apiPatch(`/api/admin/invites/${button.dataset.id}/toggle`, {});
        await loadAll();
      } catch (error) {
        setError(error.message);
      }
    });
  });

  document.querySelectorAll(".delete-invite").forEach((button) => {
    button.addEventListener("click", async () => {
      if (!confirm(t("confirm_delete_invite"))) {
        return;
      }
      try {
        await apiDelete(`/api/admin/invites/${button.dataset.id}`);
        await loadAll();
      } catch (error) {
        setError(error.message);
      }
    });
  });
}

async function loadAll() {
  setError("");
  me = await apiGet("/api/auth/me");
  if (me.role !== "admin") {
    setError(t("cannot_access_admin"));
    window.location.href = "/chat";
    return;
  }

  const [stats, users, invites] = await Promise.all([
    apiGet("/api/admin/stats"),
    apiGet("/api/admin/users"),
    apiGet("/api/admin/invites"),
  ]);

  renderStats(stats);
  renderUsers(users.items);
  renderInvites(invites.items);
}

document
  .getElementById("invite-form")
  .addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const customCode = document.getElementById("invite_code").value.trim();
      await apiPost("/api/admin/invites", {
        max_uses: Number(document.getElementById("max_uses").value),
        expires_in_days: Number(
          document.getElementById("expires_in_days").value,
        ),
        code: customCode || null,
      });
      document.getElementById("invite_code").value = "";
      await loadAll();
    } catch (error) {
      setError(error.message);
    }
  });

document.getElementById("logout-btn").addEventListener("click", async () => {
  await fetch("/api/auth/logout", { method: "POST" });
  window.location.href = "/";
});

window.addEventListener("storage", (event) => {
  if (event.key === "app_lang") {
    loadAll().catch((error) => setError(error.message));
  }
});

document.addEventListener("click", (event) => {
  if (!event.target.closest("[data-lang-toggle]")) {
    return;
  }
  setTimeout(() => {
    loadAll().catch((error) => setError(error.message));
  }, 0);
});

loadAll().catch((error) => {
  setError(error.message);
});
