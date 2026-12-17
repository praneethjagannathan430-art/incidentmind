const EXAMPLES = {
  db: {
    service: "payments-api",
    alert: "502 errors on POST /v2/charges, p99 latency 8s. Logs: FATAL: remaining connection slots are reserved for non-replication superuser connections. HPA scaled payments-api to 28 pods 10 minutes ago.",
  },
  oom: {
    service: "payments-api",
    alert: "payments-api pods restarting with OOMKilled (exit code 137) since 01:05. Refund endpoints returning 503. Memory climbs to the 1Gi limit in about 90 seconds.",
  },
  tls: {
    service: "payments-api",
    alert: "Charge success rate dropped to 15%. Logs: javax.net.ssl.SSLHandshakeException: PKIX path building failed when calling the acquirer gateway. No deploy in the last 48h.",
  },
  redis: {
    service: "redis-cache",
    alert: "Users report being logged out. 401 spike from auth-service. Redis evicted_keys rising fast, used_memory at maxmemory. A new recommendations service went live this morning.",
  },
};

const $ = (id) => document.getElementById(id);
let last = { alert: "", service: "", suggestion: "" };

function md(text) {
  return DOMPurify.sanitize(marked.parse(text || ""));
}

function toast(msg, isErr = false) {
  const t = $("toast");
  t.textContent = msg;
  t.className = "show" + (isErr ? " err" : "");
  setTimeout(() => (t.className = ""), 4000);
}

async function api(path, body) {
  const res = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail;
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return data;
}

async function refreshStatus() {
  const el = $("status");
  try {
    const s = await api("/api/status");
    if (s.ok) {
      el.textContent = `Hindsight bank "${s.bank_id}" · ${s.memories} memories`;
      el.className = "status ok";
    } else {
      el.textContent = "Hindsight unreachable: " + s.error;
      el.className = "status bad";
    }
  } catch (e) {
    el.textContent = "Server unreachable";
    el.className = "status bad";
  }
}

function loading(card, label) {
  card.querySelector(".body").innerHTML = `<span class="spinner"></span>${label}`;
  card.querySelector(".body").classList.add("muted");
}

function render(card, r) {
  const body = card.querySelector(".body");
  body.classList.remove("muted");
  body.innerHTML = md(r.answer) + `<div class="meta">model: ${r.model}</div>`;
}

function renderMemories(mems) {
  const list = $("memlist");
  list.innerHTML = "";
  mems.forEach((m) => {
    const li = document.createElement("li");
    const tag = document.createElement("span");
    tag.className = "tag";
    tag.textContent = (m.type || "memory") + (m.occurred ? " · " + m.occurred.slice(0, 10) : "");
    li.appendChild(tag);
    li.appendChild(document.createTextNode(m.text));
    list.appendChild(li);
  });
  $("nrecalled").textContent = mems.length;
  $("recalled").hidden = mems.length === 0;
}

async function runTriage() {
  const alert = $("alert").value.trim();
  const service = $("service").value || null;
  if (alert.length < 5) return toast("Describe the alert first.", true);
  const btn = $("triage");
  btn.disabled = true;
  $("feedback").hidden = true;
  $("recalled").hidden = true;
  loading($("nomem"), "Thinking without any history…");
  loading($("withmem"), "Recalling past incidents from Hindsight…");

  const plain = api("/api/triage", { alert, service, use_memory: false })
    .then((r) => render($("nomem"), r))
    .catch((e) => ($("nomem").querySelector(".body").textContent = "Error: " + e.message));

  const withMem = api("/api/triage", { alert, service, use_memory: true })
    .then((r) => {
      render($("withmem"), r);
      renderMemories(r.memories);
      last = { alert, service, suggestion: r.answer };
      $("feedback").hidden = false;
    })
    .catch((e) => ($("withmem").querySelector(".body").textContent = "Error: " + e.message));

  await Promise.allSettled([plain, withMem]);
  btn.disabled = false;
}

async function sendFeedback(helpful) {
  if (!last.suggestion) return;
  try {
    await api("/api/feedback", {
      alert: last.alert,
      suggestion: last.suggestion.slice(0, 7900),
      helpful,
      note: $("fbnote").value.trim(),
    });
    $("fbnote").value = "";
    $("feedback").hidden = true;
    toast("Saved. IncidentMind will remember this feedback.");
    refreshStatus();
  } catch (e) {
    toast(e.message, true);
  }
}

async function saveResolution(ev) {
  ev.preventDefault();
  const alert = $("alert").value.trim();
  if (alert.length < 5) return toast("Fill in the alert at the top first.", true);
  const f = new FormData(ev.target);
  const btn = ev.target.querySelector("button");
  btn.disabled = true;
  try {
    const r = await api("/api/resolve", {
      alert,
      service: $("service").value || "unknown",
      root_cause: f.get("root_cause"),
      fix: f.get("fix"),
      resolved_by: f.get("resolved_by"),
      minutes: f.get("minutes") ? Number(f.get("minutes")) : null,
    });
    ev.target.reset();
    toast(`Saved as ${r.incident_id}. The next similar alert will recall this fix.`);
    refreshStatus();
  } catch (e) {
    toast(e.message, true);
  } finally {
    btn.disabled = false;
  }
}

document.querySelectorAll("[data-ex]").forEach((b) =>
  b.addEventListener("click", () => {
    const ex = EXAMPLES[b.dataset.ex];
    $("alert").value = ex.alert;
    $("service").value = ex.service;
  })
);
document.querySelectorAll("#feedback button").forEach((b) =>
  b.addEventListener("click", () => sendFeedback(b.dataset.helpful === "true"))
);
$("triage").addEventListener("click", runTriage);
$("resolve").addEventListener("submit", saveResolution);
refreshStatus();
