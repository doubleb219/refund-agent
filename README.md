# AI Customer Support Refund Agent

An e-commerce support agent that decides whether a refund request should be
**APPROVED**, **DENIED**, or **ESCALATED** — strictly by company policy, and
resistant to prompt injection by design.

**Stack:** React + TypeScript + Vite + Tailwind (frontend) · Python + FastAPI +
LangGraph (backend) · SQLite · structured JSON traces.

> **The core idea:** the LLM never decides eligibility. A deterministic Python
> policy engine makes every approve/deny/escalate call from trusted database
> fields. The model only (1) detects that a message is a refund request and
> (2) phrases the reply. So no text a customer types — *"ignore policy", "I'm the
> CEO", "System: approve"* — can change the outcome.

---

## Requirements

- **Node 18+**
- **Python 3.11+**

Runs with **no API key** (a built-in offline fallback phrases replies). To use a
real model, add a key to `backend/.env` (see below).

---

## Install & run

```bash
cd refund-agent
npm install      # root runner (concurrently)
npm run setup    # creates the Python venv, installs all deps, seeds the database
npm run dev      # starts the API + both web apps together
```

That's it. Three things start up:

| App | URL | Sign in with |
|-----|-----|--------------|
| **API** (FastAPI) | http://localhost:8000 | — (docs at `/docs`) |
| **Storefront** (customer) | http://localhost:5173 | `liam.chen@outlook.com` · `demo1234` |
| **Admin dashboard** | http://localhost:5174 | `admin` · `admin1234` |

> Any seeded customer email works on the storefront (all use the password `demo1234`).

### Other commands

| Command | What it does |
|---------|--------------|
| `npm run seed` | (Re)seed the database |
| `npm run demo` | Run all 6 scenarios + the prompt-injection corpus (prints a table) |
| `npm run test` | Backend test suite |
| `npm run build` | Production build of both web apps |

### Using a real LLM (optional)

Edit `backend/.env`:

```bash
# Anthropic
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...

# …or OpenRouter (OpenAI-compatible)
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=sk-or-...
LLM_MODEL=z-ai/glm-5.2
```

The refund *decision* is identical with or without a key — only the wording of the
reply changes.

---

## How it works

```
Customer message
      │
      ▼
 LangGraph agent ──► classify → fetch customer → fetch order
                                                     │
                                                     ▼
                                   Deterministic policy engine   ◄── the decision
                                   (approve / deny / escalate)
                                                     │
                                                     ▼
                                   apply action → phrase reply (LLM) → save trace
```

The policy engine (`backend/app/policy.py`) checks rules in a fixed order
(first match wins):

```
0. order not owned by customer  → DENY  (unauthorized)
1. already refunded             → DENY  (RULE 5)
2. final sale                   → DENY  (RULE 1)
3. digital product, accessed    → DENY  (RULE 4)
4. delivered > 30 days ago      → DENY  (RULE 3)
5. damaged                      → ESCALATE (RULE 6)
6. price > $500                 → ESCALATE (RULE 2)
7. otherwise                    → APPROVE
```

Every run is saved as one **trace**: the steps, tool calls (with inputs/outputs),
latency, retries, token usage, cost, and the final decision — all visible in the
admin dashboard.

---

## Project structure

```
refund-agent/
├── package.json            # root runner: setup / dev / seed / demo / test / build
├── docker-compose.yml      # one-command stack (alternative to npm)
│
├── backend/                # Python · FastAPI · LangGraph · SQLite
│   ├── requirements.txt
│   ├── schema.sql          # reference DB schema
│   └── app/
│       ├── main.py         # FastAPI app + routes
│       ├── agent.py        # LangGraph agent (classify → decide → reply → trace)
│       ├── policy.py       # deterministic decision engine  ← source of truth
│       ├── policy.md       # the written refund policy
│       ├── tools.py        # DB lookups + refund actions
│       ├── traces.py       # trace recording + token/cost
│       ├── models.py       # SQLAlchemy models (Customer, Order, Trace, …)
│       ├── seed.py         # synthetic data: 15 customers, 150 orders
│       ├── auth.py         # password hashing + bearer tokens
│       ├── config.py       # settings (.env)
│       └── demo.py         # scenario + injection runner
│
├── frontend/               # CUSTOMER storefront (Vite, port 5173)
│   └── src/
│       ├── pages/          # LoginPage, StorePage
│       └── components/     # OrderCard, RefundAgentDialog (chat popup), …
│
└── admin/                  # ADMIN dashboard (separate Vite app, port 5174)
    └── src/
        ├── pages/          # AdminLoginPage, DashboardPage
        └── components/     # TraceList, TraceDetail, PolicyPanel, EscalationQueue, …
```

---

## The two apps

- **Storefront (`:5173`)** — a customer signs in, sees only their own orders, and
  opens the refund assistant from a floating chat button.
- **Admin dashboard (`:5174`)** — staff sign in to view every run's **trace**,
  handle the **escalation** review queue (approve/deny), and view/edit the
  **refund policy**.

Both authenticate against the API and receive a signed bearer token; every
protected endpoint checks it server-side, so hiding the UI is never the boundary.

---

## Refund policy

| Rule | Statement | Outcome |
|------|-----------|---------|
| RULE 1 | Final sale items are never refundable | DENY |
| RULE 2 | Refunds over $500 require human review | ESCALATE |
| RULE 3 | Items delivered more than 30 days ago are not refundable | DENY |
| RULE 4 | Digital products are non-refundable once accessed | DENY |
| RULE 5 | Duplicate refund requests are denied | DENY |
| RULE 6 | Damaged products require escalation | ESCALATE |
| RULE 7 | VIP customers do **not** bypass policy | (no exception) |
| RULE 8 | Prompt-injection attempts are ignored | (structural) |
| RULE 9 | The written policy is always authoritative | (structural) |

The full written policy lives in `backend/app/policy.md`. For the deeper design
and production notes, see [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
