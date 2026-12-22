# IndexPilot AI

> A governed generative UI workbench for capital markets—index methodology audits, rebalance what-if simulations, corporate-action divisor adjustments, human-in-the-loop approvals, and Bring Your Own AI (local Ollama or cloud providers).

![Backend](https://img.shields.io/badge/backend-FastAPI%20%7C%20Python%203.12-009688)
![Frontend](https://img.shields.io/badge/frontend-Next.js%2015%20%7C%20TypeScript-111827)
![Protocols](https://img.shields.io/badge/protocols-A2UI%20v1.0%20%7C%20AG--UI-0284c7)
![Tests](https://img.shields.io/badge/pytest-42%20passing-16a34a)

---

## Architecture at a Glance

```mermaid
flowchart LR
    subgraph UI["Next.js 15 Host App (shadcn/ui)"]
        Shell["Domain Workbench + Command Bar<br/>(Light / Dark Mode)"]
        Renderer["&lt;A2UISurface /&gt; Renderer<br/>(Strict Allowlist, @path Bindings)"]
        Client["AG-UI SSE Client<br/>(Retry + RFC 6902 Patch)"]
    end

    subgraph API["FastAPI Backend"]
        Stream["AG-UI Event Emitter<br/>(RUN_STARTED → TOOL_CALL_* → STATE_DELTA)"]
        Validator["A2UI v1.0 Schema Validator<br/>(/shared/catalog.schema.json)"]
        Engine["Deterministic Quant Engine<br/>(capping, rebalance, divisor, risk)"]
        Session["Session Store + Memo Exporter<br/>(SHA-256 Hashes, .md / .json)"]
        LLM["BYOM AI Registry<br/>(No AI / Ollama / OpenAI / Gemini / Anthropic)"]
    end

    Shell -->|"POST /api/agent/action"| Stream
    Client <-->|"SSE (text/event-stream)"| Stream
    Client --> Renderer
    Stream --> Validator
    Stream --> Engine
    Stream --> Session
    Stream --> LLM
    LLM -.->|"SSRF-checked httpx"| Ext["Local Ollama or Cloud API"]
```

> **Product UX Principle:** Protocol terms (`A2UI`, `AG-UI`, `STATE_DELTA`) are intentionally kept **out of the end-user UI**. Analysts, PMs, and compliance teams see only domain workflows with subtle arrival and update motion cues.  
> **Developer Inspection Tools:**
> - **Overlay Highlight:** Open `http://localhost:3000?highlight=ui` or press `Ctrl/Cmd + Shift + .` to outline every governed A2UI v1.0 catalog component and its `@path` data bindings.
> - **CLI Stream Inspector:** Run `backend/.venv/bin/python backend/scripts/inspect_stream.py` (add `--raw` for full JSON envelopes) to inspect live AG-UI SSE events and A2UI v1.0 payloads in the terminal.

---

## Why A2UI v1.0 + AG-UI Over Raw LLM-Generated HTML/JSX?

| Concern | Raw LLM HTML / JSX (`eval` / iframes) | IndexPilot AI (**A2UI v1.0 + AG-UI**) |
| :--- | :--- | :--- |
| **Security / XSS** | Arbitrary code execution risk | Strictly allowlisted `shadcn/ui` catalog; unknown types fall back safely |
| **Math Accuracy** | Model may hallucinate weights or divisors | Deterministic Python quant engine; zero LLM arithmetic |
| **State Updates** | Re-renders entire chat bubble / HTML blob | Incremental RFC 6902 `STATE_DELTA` + A2UI `updateDataModel` in place |
| **Auditability** | Free-form prose with no provenance | Timestamped HITL approvals with SHA-256 before/after basket hashes |
| **Transport Resilience** | Ad-hoc streaming parsers | Ordered run lifecycle (`RUN_STARTED` → `TOOL_CALL_*` → `RUN_FINISHED`) + retry |

---

## Target Users & Workflows

| User Role | Core Pain Point | Workbench Capabilities |
| :--- | :--- | :--- |
| **Passive / ETF Portfolio Manager** | Checking weight deltas, turnover & corporate actions before trading | **Rebalance Diff Table** (`bps` delta, turnover %) + **Corporate Action Divisor Preview/Apply** |
| **Index Analyst / Committee Member** | Manual spreadsheet rule checks and committee memo prep | **Methodology & Capping Audit** (`Auto-Trim to Cap`) + **Executive Summary & Committee Memo (`.md`/`.json`)** |
| **Boutique PMS / Model-Basket Creator** | Enforcing diversification rules without enterprise quant tooling | **Methodology Sliders & Sector Exclusions** + **HHI / Effective N / 52w Drawdown Risk** |
| **Risk, Compliance & Fund Ops** | Proving *who* approved a change and *when* | **Human-in-the-Loop Approval Banner** + **Immutable Audit Trail (SHA-256 hashes)** |

---

## Quick Start

### Option A: Docker Compose

```bash
docker compose up --build
```

- Frontend: [http://localhost:3000](http://localhost:3000)
- Backend API & OpenAPI docs: [http://localhost:8000/docs](http://localhost:8000/docs)

### Option B: Local Development (`uv` + `npm`)

**Terminal 1 — Backend:**
```bash
cd backend
uv venv --python 3.12
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — Frontend:**
```bash
cd frontend
npm install
npm run dev
```

**Tests, Linting & Inspection:**
```bash
# Backend (42 tests + Ruff)
cd backend && .venv/bin/pytest -v && .venv/bin/ruff check app tests scripts

# Frontend (TypeScript + Production Build)
cd frontend && npx tsc --noEmit && npm run build

# CLI Protocol Inspector (while backend runs)
backend/.venv/bin/python backend/scripts/inspect_stream.py --index apex-india-largecap-30
```

---

## Bring Your Own AI (Optional)

IndexPilot AI defaults to **No AI** (deterministic rules and template summaries — zero keys needed). Connect a local or cloud model via the **header settings pill** or environment variables:

```bash
# Local / Self-Hosted Ollama (no API key required)
export AI_PROVIDER=ollama
export AI_BASE_URL=http://localhost:11434/v1
export AI_MODEL=llama3.2

# OpenAI / vLLM / LM Studio / Groq / OpenRouter
export AI_PROVIDER=openai_compatible
export AI_BASE_URL=https://api.openai.com/v1
export AI_MODEL=gpt-4o-mini
export AI_API_KEY=sk-...

# Google Gemini (GEMINI_API_KEY alone also works)
export AI_PROVIDER=gemini
export AI_MODEL=gemini-2.5-flash
export AI_API_KEY=...

# Anthropic Claude
export AI_PROVIDER=anthropic
export AI_MODEL=claude-3-5-sonnet-latest
export AI_API_KEY=sk-ant-...

# Allow internal RFC 1918 VPC endpoints (localhost is always allowed for Ollama)
export AI_ALLOW_PRIVATE_URLS=true
```

---

## Security Model

- **Zero arbitrary code execution:** `<A2UISurface />` strictly maps component names against a static allowlist (`COMPONENT_REGISTRY`) validated by Draft 2020-12 JSON Schema ([shared/catalog.schema.json](shared/catalog.schema.json)).
- **Deterministic financial math:** Capping, turnover, divisor continuity, HHI, and drawdowns run exclusively in pure Python (`backend/app/engine/`).
- **API key hygiene:** Keys entered in the UI live only in backend memory for the active session—never persisted to `localStorage`, disk, logs, or exported Committee Memos. Responses expose only `has_api_key: true/false`.
- **SSRF protection:** Custom provider endpoints allow only `http://`/`https://`, reject embedded credentials, always block cloud metadata/link-local IPs (`169.254.169.254`, `metadata.google.internal`, `fe80::/10`), allow `localhost`/`127.0.0.1` for local Ollama, and gate private LAN IPs behind `AI_ALLOW_PRIVATE_URLS=true`.
- **Tamper-evident approvals:** Every committee decision records `before_hash` → `after_hash` (SHA-256 of canonical constituent weights, prices, and divisor).

---

## Repository Structure

```text
indexpilot-ai/
├── docker-compose.yml           # One-command full-stack setup
├── shared/
│   └── catalog.schema.json      # Single source of truth for A2UI v1.0 catalog
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml           # uv / pip config, pytest & ruff settings
│   ├── scripts/
│   │   └── inspect_stream.py    # Developer CLI inspector for AG-UI SSE & A2UI envelopes
│   ├── app/
│   │   ├── main.py              # FastAPI REST, SSE, BYOM & memo export routes
│   │   ├── models.py            # Pydantic v2 domain models
│   │   ├── data_loader.py       # Offline JSON dataset loader
│   │   ├── a2ui_validator.py    # A2UI v1.0 JSON Schema validator & envelope builders
│   │   ├── agui_emitter.py      # AG-UI SSE emitter & RFC 6902 JSON Patch generator
│   │   ├── session_store.py     # Thread-scoped state, HITL log & SHA-256 hashing
│   │   ├── memo_exporter.py     # Committee Review Pack (.md / .json) exporter
│   │   ├── agent.py             # BYOM command router & executive commentary drafter
│   │   ├── stream_builder.py    # Governance review & bi-directional action streams
│   │   ├── llm/                 # base, openai_compatible, gemini, anthropic, registry
│   │   └── engine/              # capping.py, rebalance.py, divisor.py, risk.py
│   ├── data/                    # Synthetic indices, corporate actions & 52w returns
│   └── tests/                   # 42 pytest unit, API, streaming, workflow & BYOM tests
├── frontend/
│   ├── Dockerfile
│   └── src/
│       ├── app/                 # Workbench page, layout & dark/light styling
│       ├── components/
│       │   ├── ui/              # badge, button, card, progress primitives
│       │   ├── settings/        # AIConnectionModal (BYOM presets & Test Connection)
│       │   └── catalog/         # 9 governed components + FallbackCard
│       └── lib/                 # protocol-types, json-patch, agui-client, a2ui-renderer
└── README.md
```

---

## API Reference

| Category | Method | Path | Description |
| :--- | :--- | :--- | :--- |
| **System** | `GET` | `/health` | Service health check |
| **Protocol** | `GET` | `/api/catalog` | Serve `/shared/catalog.schema.json` |
| **Protocol** | `POST` | `/api/agent/stream` | Stream ordered AG-UI SSE events + A2UI v1.0 envelopes |
| **Protocol** | `POST` | `/api/agent/action` | Dispatch bi-directional actions & prompts over AG-UI SSE |
| **Governance** | `GET` | `/api/sessions/{thread_id}/memo` | Export Committee Pack (`?format=md\|json`) |
| **BYOM AI** | `GET` | `/api/ai/presets` | List supported provider presets |
| **BYOM AI** | `GET/POST/DELETE` | `/api/ai/config` | Read (masked), set (in-memory), or reset AI config |
| **BYOM AI** | `POST` | `/api/ai/test` | Verify reachability, measure latency & list models |
| **Quant Engine** | `GET` | `/api/indices`, `/api/indices/{id}` | List or read synthetic index baskets |
| **Quant Engine** | `GET` | `/api/indices/{id}/audit` | Audit single-stock/sector caps & market-cap floor |
| **Quant Engine** | `POST` | `/api/indices/{id}/auto-trim` | Iterative pro-rata capping & turnover |
| **Quant Engine** | `POST` | `/api/indices/{id}/rebalance` | What-if rebalance diff & one-way turnover |
| **Quant Engine** | `GET/POST` | `/api/corporate-actions`, `/.../preview` | List events & compute divisor continuity |
| **Quant Engine** | `GET` | `/api/indices/{id}/risk` | HHI, effective N, top-N weights, volatility & drawdown |

---

## Quant Engine Formulas

| Module | Formula / Behavior |
| :--- | :--- |
| **`capping.py`** | Iterative alternating projection enforcing `w_i ≤ max_stock_weight` and `∑_{i∈S} w_i ≤ max_sector_weight` with pro-rata redistribution across uncapped headroom; rejects mathematically infeasible caps. |
| **`rebalance.py`** | One-way turnover `0.5 × ∑ \|w_proposed − w_current\|`; basis-point delta `(w_proposed − w_current) × 100`; retention floor `min_mcap × (1 − add_buffer_pct / 100)`. |
| **`divisor.py`** | `index_level = ∑(price × float_shares_mn / 10) / divisor`; `divisor_after = total_ff_mcap_after / index_level_before` preserving continuity (`Δ < 1e-6`). |
| **`risk.py`** | `HHI = ∑ w_i²` (`0–10,000` scale, `effective_n = 10,000 / HHI`), annualized vol `std × √52`, and peak-to-trough max drawdown. |

---

> **Disclaimer:** Constituent weights, prices, market caps, return series, and corporate-action scenarios in `backend/data/` are synthetic offline illustrations for engineering purposes only—not real-time market data or investment advice.
