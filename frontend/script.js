// frontend/script.js
const BASE = "http://127.0.0.1:5000";

/* ---------- helpers ---------- */
const $ = (id) => document.getElementById(id);
const setText = (id, msg) => {
  const el = $(id);
  if (el) el.textContent = msg || "";
};
// const emailOK = (v) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v);
const emailOK = (v) => {
  v = v.trim().toLowerCase();
  return /^[a-zA-Z0-9._%+-]+@gmail\.com$/.test(v);
};

const usernameOK = (v) => /^[A-Za-z0-9_]{3,32}$/.test(v);

/* Move focus to next input on Enter (without submitting) */
function chainFocus(...ids) {
  ids.forEach((id, i) => {
    const el = $(id);
    if (!el) return;
    el.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        const next = $(ids[i + 1]);
        if (next) next.focus();
      }
    });
  });
}

/* Store & load current user info (for feedback autofill) */
function saveUserLocal(user) {
  localStorage.setItem("user_id", user.id);
  localStorage.setItem("username", user.username || "");
  if (user.email) localStorage.setItem("email", user.email);
}
function currentUser() {
  return {
    id: localStorage.getItem("user_id"),
    username: localStorage.getItem("username"),
    email: localStorage.getItem("email"),
  };
}

/* ---------- Save last prediction (store prob & input id) ---------- */
function saveLastPrediction(predictedLabel, inputId, probability = null) {
  localStorage.setItem("last_pred_label", predictedLabel || "");
  if (inputId) localStorage.setItem("last_input_id", inputId);
  if (probability !== null && probability !== undefined) {
    localStorage.setItem("last_probability", Number(probability).toString());
  }
}
function lastPrediction() {
  return {
    label: localStorage.getItem("last_pred_label"),
    input_id: localStorage.getItem("last_input_id"),
    probability: (() => {
      const v = localStorage.getItem("last_probability");
      return v ? Number(v) : null;
    })(),
  };
}

/* ---------- UI helper: update visualization ---------- */
function updateStressViz(prob, label) {
  const wrap = document.getElementById("viz_wrap");
  const bar = document.getElementById("stress_bar");
  const pct = document.getElementById("stress_pct");
  const lbl = document.getElementById("stress_label");
  const emoji = document.getElementById("stress_emoji");
  const result = document.getElementById("result");
  if (!wrap || !bar || !pct || !lbl || !emoji || !result) return;

  wrap.style.display = "block"; // show

  if (prob === null || prob === undefined || isNaN(prob)) {
    lbl.textContent = label || "Unknown";
    pct.textContent = "";
    bar.style.width = "0%";
    bar.style.background = "linear-gradient(90deg,#6c63ff,#ff6363)";
    emoji.textContent =
      label && label.toLowerCase().includes("stressed") ? "😟" : "🙂";
    result.textContent = "";
    return;
  }

  const score = Math.round(prob * 100);
  pct.textContent = `${score}%`;
  lbl.textContent = label || (score > 60 ? "Stressed" : "Not Stressed");

  let bg;
  if (score <= 35) {
    bg = "linear-gradient(90deg,#6bef8a,#1fa65a)"; // green
    emoji.textContent = "😊";
  } else if (score <= 65) {
    bg = "linear-gradient(90deg,#ffd56b,#ff8a00)"; // amber
    emoji.textContent = "😐";
  } else {
    bg = "linear-gradient(90deg,#ff6b6b,#ff3b3b)"; // red
    emoji.textContent = "😟";
  }

  bar.style.background = bg;
  requestAnimationFrame(() => {
    bar.style.width = `${score}%`;
  });
  result.textContent = `Confidence ≈ ${prob.toFixed(2)} (${score}%)`;
}

/* Try to resolve email via admin list if we only know user_id (admin routes require user_id) */
async function resolveEmailIfMissing() {
  const user = currentUser();
  if (user.email || !user.id) return;
  try {
    const res = await fetch(`${BASE}/admin/users?user_id=${user.id}`);
    if (!res.ok) return;
    const all = await res.json();
    const me = all.find((u) => String(u.id) === String(user.id));
    if (me && me.email) localStorage.setItem("email", me.email);
  } catch {}
}

/* ---------- small helpers to clear autofill-prone inputs ---------- */
function clearLoginInputs() {
  const f = document.getElementById("login_form");
  if (!f) return;
  try {
    f.reset();
  } catch {}
  // some browsers autofill after load; clear again shortly after
  setTimeout(() => {
    const u = document.getElementById("username_or_email");
    const p = document.getElementById("login_password");
    if (u) u.value = "";
    if (p) p.value = "";
  }, 50);
}
function clearRegisterInputs() {
  const f = document.getElementById("register_form");
  if (!f) return;
  try {
    f.reset();
  } catch {}
  setTimeout(() => {
    const u = document.getElementById("username");
    const e = document.getElementById("email");
    const p = document.getElementById("password");
    if (u) u.value = "";
    if (e) e.value = "";
    if (p) p.value = "";
  }, 50);
}

/* ---------- REGISTER ---------- */
async function doRegister() {
  const username = $("username")?.value.trim();
  const email = $("email")?.value.trim();
  const password = $("password")?.value.trim();

  setText("reg_err", "");

  if (!username || !email || !password)
    return setText("reg_err", "All fields are required.");
  if (!usernameOK(username))
    return setText(
      "reg_err",
      "Username: 3–32 chars, letters/numbers/underscore only."
    );
  if (!emailOK(email))
    return setText(
      "reg_err",
      "Please enter a valid email (e.g., name@example.com)."
    );
  if (password.length < 6)
    return setText("reg_err", "Password must be at least 6 characters.");

  try {
    const res = await fetch(`${BASE}/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, email, password }),
    });
    const data = await res.json();
    if (!res.ok)
      return setText("reg_err", data.error || "Registration failed.");
    alert("Registration successful! Please login.");
    window.location.href = "login.html";
  } catch {
    setText("reg_err", "Server not reachable. Is backend running?");
  }
}

/* ---------- LOGIN (email OR username) ---------- */
async function doLogin() {
  const key = $("username_or_email")?.value.trim();
  const password = $("login_password")?.value.trim();

  setText("login_err", "");

  if (!key || !password)
    return setText("login_err", "Both fields are required.");

  const payload = { username_or_email: key, password };

  try {
    const res = await fetch(`${BASE}/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok)
      return setText("login_err", data.error || "Invalid credentials.");

    // Save user details — backend should return 'email'
    saveUserLocal({
      id: data.user_id,
      username: data.username,
      email: data.email || key || "",
    });

    // store admin flag
    localStorage.setItem("is_admin", data.is_admin ? "true" : "false");

    alert("Login successful!");

    // Redirect based on role
    if (data.is_admin) window.location.href = "admin.html";
    else window.location.href = "predict.html";
  } catch {
    setText("login_err", "Server not reachable. Is backend running?");
  }
}

/* ---------- PREDICT ---------- */
async function doPredict() {
  const text = $("text")?.value.trim();
  const uid = localStorage.getItem("user_id");

  setText("pred_err", "");
  const wrap = document.getElementById("viz_wrap");
  if (wrap) wrap.style.display = "none";

  if (!text) return setText("pred_err", "Enter some text to analyze.");

  try {
    const res = await fetch(`${BASE}/predict`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: uid, text }),
    });
    const data = await res.json();
    if (!res.ok) return setText("pred_err", data.error || "Prediction failed.");

    const prob =
      data.probability !== undefined && data.probability !== null
        ? Number(data.probability)
        : null;
    updateStressViz(prob, data.prediction);

    // refresh history (also captures last_input_id)
    await loadHistory(true);

    // store last prediction + probability
    saveLastPrediction(
      data.prediction,
      localStorage.getItem("last_input_id"),
      prob
    );
  } catch (err) {
    console.error(err);
    setText("pred_err", "Server not reachable.");
  }
}

/* ---------- HISTORY ---------- */
async function loadHistory(captureLast = false) {
  const uid = localStorage.getItem("user_id");
  if (!uid) return;

  const tbody = $("hist");
  try {
    const res = await fetch(`${BASE}/history/${uid}`);
    const rows = await res.json();

    if (tbody) {
      tbody.innerHTML = rows
        .map(
          (r) =>
            `<tr><td>${r.input_id}</td><td>${r.predicted_label}</td><td>${
              r.confidence_score ?? ""
            }</td><td>${r.created_at}</td></tr>`
        )
        .join("");
    }

    if (captureLast && rows?.length) {
      const latest = rows[0];
      saveLastPrediction(
        latest.predicted_label,
        latest.input_id,
        latest.confidence_score ?? null
      );
    }
  } catch {
    if (tbody)
      tbody.innerHTML = `<tr><td colspan="4">Could not load history.</td></tr>`;
  }
}

/* ---------- FEEDBACK (auto-fill & submit) ---------- */
async function initFeedbackPage() {
  await resolveEmailIfMissing();

  const user = currentUser();
  const lp = lastPrediction();

  if ($("fb_user_id")) $("fb_user_id").value = user.id || "";
  if ($("fb_username")) $("fb_username").value = user.username || "";
  if ($("fb_email")) $("fb_email").value = user.email || "";
  if ($("fb_predicted")) $("fb_predicted").value = lp.label || "";

  chainFocus("fb_comments", "fb_submit");
}

async function sendFeedback() {
  setText("fb_err", "");

  const user_id = $("fb_user_id")?.value.trim();
  const email = $("fb_email")?.value.trim();
  const actual_label = $("fb_actual")?.value.trim();
  const comments = $("fb_comments")?.value.trim();
  const input_id = localStorage.getItem("last_input_id");

  if (!user_id) return setText("fb_err", "Missing user id (login again).");
  if (!input_id)
    return setText(
      "fb_err",
      "No recent prediction found. Please make a prediction first."
    );
  if (!actual_label)
    return setText(
      "fb_err",
      "Select your actual feeling (Stressed / Not Stressed)."
    );
  if (!comments) return setText("fb_err", "Please add a short comment.");
  if (!email) return setText("fb_err", "Email missing (login again).");

  try {
    const res = await fetch(`${BASE}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        user_id,
        input_id,
        actual_label,
        comments,
        email,
      }),
    });
    const data = await res.json();
    if (!res.ok)
      return setText("fb_err", data.error || "Could not save feedback.");

    alert("Thanks for your feedback! Redirecting to Home…");
    window.location.href = "index.html";
  } catch {
    setText("fb_err", "Server not reachable.");
  }
}

/* ---------- init helpers & logout ---------- */
function initRegisterPage() {
  clearRegisterInputs();
  chainFocus("username", "email", "password", "reg_btn");
}
function initLoginPage() {
  clearLoginInputs();
  chainFocus("username_or_email", "login_password", "login_btn");
}
function initPredictPage() {
  chainFocus("text", "pred_btn");
}

function doLogout() {
  localStorage.removeItem("user_id");
  localStorage.removeItem("username");
  localStorage.removeItem("email");
  localStorage.removeItem("is_admin");
  localStorage.removeItem("last_pred_label");
  localStorage.removeItem("last_input_id");
  localStorage.removeItem("last_probability");
  window.location.href = "login.html";
}

window.SMS = {
  doRegister,
  doLogin,
  doPredict,
  loadHistory,
  initRegisterPage,
  initLoginPage,
  initPredictPage,
  initFeedbackPage,
  sendFeedback,
};

/* ---------- toggle password visibility ---------- */
function togglePassword(id, el) {
  const input = document.getElementById(id);
  if (!input) return;
  if (input.type === "password") {
    input.type = "text";
    if (el) el.textContent = "🙈";
  } else {
    input.type = "password";
    if (el) el.textContent = "👁️";
  }
}

