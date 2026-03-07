async function postJson(url, payload) {
  const t = window.appI18n?.t || ((key) => key);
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

const loginForm = document.getElementById("login-form");
if (loginForm) {
  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const errorLabel = document.getElementById("error");
    errorLabel.textContent = "";
    try {
      await postJson("/api/auth/login", {
        email: document.getElementById("email").value.trim(),
        password: document.getElementById("password").value,
      });
      window.location.href = "/chat";
    } catch (error) {
      errorLabel.textContent = error.message;
    }
  });
}

const registerForm = document.getElementById("register-form");
if (registerForm) {
  registerForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const errorLabel = document.getElementById("error");
    errorLabel.textContent = "";
    try {
      await postJson("/api/auth/register", {
        username: document.getElementById("username").value.trim(),
        email: document.getElementById("email").value.trim(),
        password: document.getElementById("password").value,
        invitation_code: document
          .getElementById("invitation_code")
          .value.trim(),
      });
      window.location.href = "/chat";
    } catch (error) {
      errorLabel.textContent = error.message;
    }
  });
}
