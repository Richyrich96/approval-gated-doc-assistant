# Approval-Gated Support & Onboarding Assistant

An AI assistant that answers staff and customer questions **from a company's own documents — with citations** — and, when asked to *take an action* (like emailing a customer), **stops and waits for a human to approve** before anything happens.

Built as a **portfolio demo** for a fictional company, *Lumina Coffee Co.* All data is **synthetic**. Runs **locally and free** on [Ollama](https://ollama.com) — no paid API, no cloud.

![Screenshot of the assistant answering a policy question and holding an email draft for approval](docs/screenshot.png)

---

## The problem

Every company has the same questions asked over and over — refund rules, PTO, shipping, security policy — and the answers already live in handbooks, FAQs, and policy docs. People still ping a human, or worse, guess. A plain chatbot can answer, but you can't trust it to *act* on its own (email a customer, issue a refund) without oversight.

## What it does

- **Answers from your documents, with citations.** Ask in plain language; it retrieves the relevant passages and answers, showing *which document* each answer came from — so a business owner can verify it, not just trust it.
- **Holds actions for human approval.** If you ask it to draft and send an email, it produces a **draft** and stops at an **approval gate**. Nothing is sent until a person clicks *Approve*. Approved sends are written to a local `outbox.log` (a **simulated** outbox — this demo never sends real email).
- **Stays grounded.** If the documents don't contain the answer, it says so instead of inventing one.

## How it works

```mermaid
flowchart LR
    Q["User question"] --> R["Retrieve top passages<br/>(local embeddings + cosine)"]
    R --> D{"Is it an<br/>action request?"}
    D -- "No (a question)" --> A["Generate answer<br/>+ citations"] --> U["Shown to user"]
    D -- "Yes (e.g. send email)" --> G["Generate a DRAFT"] --> H["⏸ Human-approval gate"]
    H -- "Approve" --> S["Record send → outbox.log"]
    H -- "Discard" --> X["Nothing happens"]

    subgraph docs["Company documents (synthetic)"]
      DB["handbook · refund policy · security · FAQ"]
    end
    DB -. "indexed once at startup" .-> R
```

1. **Index** — on the first question, every document in `docs/` is split into sections and embedded with a local model (then cached for the rest of the session).
2. **Retrieve** — a question is embedded and compared (cosine similarity) to find the most relevant sections.
3. **Answer or act** — questions get a grounded answer with citations; action requests get a draft.
4. **Approve** — the human-in-the-loop gate is the control: the AI proposes, a person decides.

## Why the approval gate matters (AI governance)

The gate is deliberate: it separates **read** (answering, always safe) from **write** (acting, needs a human). That's the difference between a helpful assistant and an automation you can actually put in front of real customers. The gate here is a UI confirmation for the demo — in production the same seam would call a real channel (email, ticketing, Slack) behind the same approval step.

## Tech

- **Python (standard library only)** — a small HTTP server; no framework, no third-party packages.
- **Ollama** for local, free embeddings and text generation.
- **Vanilla HTML/CSS/JS** front-end — no build step.
- Built **AI-assisted**, kept small and readable on purpose.

## Run it locally (free)

```bash
# 1. Install Ollama (free):     https://ollama.com/download
# 2. Pull a small model:
ollama pull llama3
# 3. Start the demo:
python3 app.py
# 4. Open http://localhost:8000
```

Try:
- *"What's the refund window for an opened bag?"* → a cited answer.
- *"Draft a reply to a customer approving a refund for a stale opened bag."* → a draft held for your approval.

## Project structure

```
approval-gated-doc-assistant/
├── app.py            # HTTP server: routing, the /ask + /approve endpoints, the approval gate
├── rag.py            # retrieval + generation over the docs (Ollama, stdlib only)
├── web/              # front-end (index.html, style.css, app.js)
├── docs/             # the synthetic knowledge base (fictional Lumina Coffee Co.)
└── requirements.txt  # (none — stdlib + Ollama)
```

## Note

This is a **demo with synthetic data**, built to show an approach: grounded answers with citations + a human-in-the-loop gate before any action. It is intentionally small, not a production system.
