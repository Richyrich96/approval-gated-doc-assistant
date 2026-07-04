/* app.js — front-end for the Approval-Gated Support & Onboarding Assistant.
 * Renders the conversation and talks to the Python backend (app.py).
 * On load it seeds one example exchange + one pending-approval card so the
 * interface is self-explanatory (and screenshots well) before you type. */

const chat = document.getElementById("chat");
const form = document.getElementById("composer");
const input = document.getElementById("q");

function el(tag, cls, html) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (html != null) n.innerHTML = html;
  return n;
}

function citeRow(citations) {
  if (!citations || !citations.length) return null;
  const row = el("div", "cites");
  citations.forEach((c) => {
    row.appendChild(el("span", "cite", `📄 <b>${c.doc}</b> — ${c.heading}`));
  });
  return row;
}

function addUser(text) {
  const m = el("div", "msg user");
  m.appendChild(el("div", "role", "You"));
  m.appendChild(el("div", "bubble", escapeHtml(text)));
  chat.appendChild(m);
  scroll();
}

function addAnswer(text, citations) {
  const m = el("div", "msg bot");
  m.appendChild(el("div", "role", "Assistant"));
  m.appendChild(el("div", "bubble", escapeHtml(text)));
  const cr = citeRow(citations);
  if (cr) m.appendChild(cr);
  chat.appendChild(m);
  scroll();
}

function addApproval(draft, citations) {
  const card = el("div", "approval");
  card.appendChild(el("div", "approval-head", "⏸ Action held for approval — nothing is sent until you approve"));
  card.appendChild(el("div", "approval-body", escapeHtml(draft)));
  const cr = citeRow(citations);
  if (cr) { cr.style.padding = "0 14px 10px"; card.appendChild(cr); }
  const actions = el("div", "approval-actions");
  const approve = el("button", "btn btn-approve", "Approve &amp; send");
  const discard = el("button", "btn", "Discard");
  actions.append(approve, discard);
  card.appendChild(actions);
  chat.appendChild(card);
  scroll();

  approve.addEventListener("click", async () => {
    approve.disabled = discard.disabled = true;
    try {
      const r = await postJSON("/api/approve", { draft, to: "customer@example.com" });
      card.classList.add("sent");
      card.querySelector(".approval-head").textContent = `✓ Sent to ${r.to} · logged ${r.at}`;
      actions.remove();
    } catch (e) {
      approve.disabled = discard.disabled = false;
      addAnswer("Couldn't record the send: " + e.message);
    }
  });
  discard.addEventListener("click", () => { card.remove(); });
}

async function postJSON(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (data.type === "error") throw new Error(data.message || "Server error");
  return data;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
}
function scroll() { window.scrollTo(0, document.body.scrollHeight); }

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = input.value.trim();
  if (!q) return;
  addUser(q);
  input.value = "";
  const thinking = el("div", "msg bot");
  thinking.appendChild(el("div", "role", "Assistant"));
  thinking.appendChild(el("div", "bubble thinking", "Thinking…"));
  chat.appendChild(thinking);
  scroll();
  try {
    const data = await postJSON("/api/ask", { question: q });
    thinking.remove();
    if (data.type === "draft") addApproval(data.draft, data.citations);
    else addAnswer(data.answer, data.citations);
  } catch (err) {
    thinking.remove();
    addAnswer("⚠️ " + err.message);
  }
});

/* --- Seeded example conversation (illustrative; replaced once you start typing) --- */
addUser("How many PTO days do new employees get?");
addAnswer(
  "New full-time employees accrue 15 PTO days in their first year. After 3 years of tenure it increases to 20 days per year, and up to 5 unused days can carry into the next calendar year.",
  [{ doc: "employee-handbook.md", heading: "Paid time off (PTO)" }]
);
addUser("A customer says their opened bag arrived stale and wants a refund. Draft a reply approving it.");
addApproval(
  "Hi there,\n\nThanks for reaching out, and I'm sorry your beans didn't arrive at their best. Since this is a quality issue reported within the 30-day window, I've approved a full refund to your original payment method — you'll see it within 5–7 business days.\n\nWe appreciate your patience, and enjoy your next cup on us.\n\nWarm regards,\nLumina Coffee Co. Support",
  [{ doc: "refund-policy.md", heading: "Condition" }]
);
