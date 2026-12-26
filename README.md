# ResearchPilot — AI-Powered Agentic Research Assistant

ResearchPilot is a full-stack agentic AI research assistant. You give it a research task; an LLM (Groq, OpenAI-compatible tool calling) **decides for itself** whether to search the web, run a calculation, analyse a block of text, combine several tools, or simply answer directly. It observes each tool result, decides what to do next, and writes a Markdown report with clickable sources. Every step is recorded as a real execution event and shown live in a dark "agent console" next to the report.

- **Backend:** Python, FastAPI, LangGraph, LangChain (`langchain-groq`), Pydantic, SQLAlchemy + SQLite
- **Frontend:** React 19, Vite, TypeScript, Tailwind CSS v4, Lucide icons, `react-markdown` + `remark-gfm`

---

## Verification status (read this first)

This project was built and verified in an environment **without real Groq or Tavily API keys**. To keep this document factual:

| What | Status |
| --- | --- |
| Backend automated tests (`pytest`, 134 tests, external services mocked — no API keys or network needed) | **Passing** |
| Frontend lint (`npm run lint`, oxlint) | **Passing**, zero warnings |
| Frontend production build (`npm run build`, `tsc -b && vite build`) | **Passing** |
| API running with **no keys** (health reports `degraded`; a research request fails gracefully with a setup message) | **Verified** |
| Browser UI flow against the real FastAPI app **and real LangGraph graph**, driven by a scripted LLM and a fake Tavily client (ad-hoc Playwright smoke run, harness not part of this repo) | **Passed** — calculator, multi-search research with sources and a Markdown table, text analysis, live polling, history open/delete, empty/idle states, 390 px and 820 px overflow checks |
| **Live** Groq LLM call and **live** Tavily search with real keys | **Not executed** — no credentials were available. The code paths are implemented and covered by mocked/scripted tests, but they have not been run against the real services here. |

Commands, counts and numbers in this README are the results that were actually observed during the build. Anything not verified is labelled as such. See [Testing and verification](#testing-and-verification) and [Live demo](#live-demo-walkthrough).

---

## Table of contents

1. [Features](#features)
2. [Screenshots](#screenshots)
3. [Tech stack](#tech-stack)
4. [Architecture](#architecture)
5. [How the agent works](#how-the-agent-works)
6. [Tools](#tools)
7. [Execution events](#execution-events)
8. [Project structure](#project-structure)
9. [Getting started](#getting-started)
10. [Environment variables](#environment-variables)
11. [API reference](#api-reference)
12. [Database schema](#database-schema)
13. [Frontend notes](#frontend-notes)
14. [Testing and verification](#testing-and-verification)
15. [Live demo walkthrough](#live-demo-walkthrough)
16. [Design decisions and trade-offs](#design-decisions-and-trade-offs)
17. [Chatbot vs. RAG vs. agentic AI](#chatbot-vs-rag-vs-agentic-ai)
18. [How ResearchPilot demonstrates agentic behaviour](#how-researchpilot-demonstrates-agentic-behaviour)
19. [Limitations](#limitations)
20. [Future improvements](#future-improvements)

---

## Features

### Agentic core

- **Genuine LLM-driven tool selection.** The chat model receives the task plus three tool definitions bound via `bind_tools`. It chooses which tool(s) to call, with what arguments, whether to call more tools after seeing the results, and when to stop. Nothing is keyword-routed or hard-coded.
- **Explicit LangGraph state machine:** `START → analyze → agent → (tools ↔ agent | finalize) → END`.
- **Bounded autonomy:** at most `MAX_AGENT_ITERATIONS` tool executions per run (default 6). Calls requested beyond the limit are not executed; they are answered with a `SKIPPED` tool message so the conversation stays valid, then a dedicated `finalize` step asks the model for a best-effort synthesis from what was gathered, and a `limit_reached` event is shown to the user.
- **Three real tools:** Tavily web search, a safe AST-based calculator (no `eval`), and a fully local text analyser.
- **Resilient tool errors:** invalid arguments, missing API keys, or failed external calls become failed tool events and a `TOOL ERROR …` observation to the LLM, which can recover or explain the limitation. The run does not crash.
- **Honest answers by construction:** the system prompt forbids inventing URLs, numbers or sources; sources are stored separately from what the LLM wrote and come only from successful search results.

### Execution visibility without chain-of-thought

- The agent emits **user-facing execution events**: `analysis`, `decision`, `tool`, `limit_reached`, `final_answer`, `error`. Each has `event_id`, `type`, `message`, `tool_name`, `status`, `timestamp`, and optional `details` (tool label, summarized arguments, duration, etc.).
- Events are **upserted by `event_id`**: a step that starts as `running` is replaced in place by its `completed` or `failed` version. While a run is in progress, every event update is persisted to SQLite so pollers see progress as it happens.
- **No chain-of-thought exposure.** Events describe actions, arguments and results only. Think-tag blocks in model output are stripped from the final answer before it is stored or shown.
- The UI renders only these stored events — nothing is scripted or pre-filled.

### Backend

- REST API: `GET /api/health`, `POST /api/research` (synchronous default, or `?wait=false` for background execution + polling), `GET /api/history`, `GET /api/history/{id}`, `DELETE /api/history/{id}`.
- Configuration through `backend/.env` with safe defaults: the server starts without any keys and reports exactly what is configured through `/api/health`.
- Friendly, user-safe error messages for LLM failures (rate limit, invalid key, timeout, connection) and tool failures; stack traces are logged server-side only.
- CORS restricted to `FRONTEND_ORIGIN`; declared request bodies over `MAX_REQUEST_BYTES` are rejected with `413`.
- SQLite with WAL mode and a busy timeout so polling reads keep working while the background agent writes.
- Concise logging of runs, tools and failures (no secret values are logged).

### Frontend

- **Task composer** with character counter, `Ctrl/Cmd + Enter` shortcut, inline validation, one-click example tasks, and a button that switches to "Agent is working…" while a run is active.
- **Agent execution panel** (dark console) showing the real event timeline: message, step type, tool label, status (Pending / Running / Completed / Failed), duration, and a factual detail line built from stored tool arguments (e.g. `percent_change(450, 600)`, the search query, or a text preview). Footer summarizes tool calls against the limit, event count, source count, failed tools and limit-reached state.
- **Research report panel** with Markdown (GFM tables, links, lists, code), a **Sources** list of only the URLs returned by the search tool, and an **Execution summary** (tool calls, sources, steps, duration, tools used). Dedicated states for idle, queued/working (with skeleton), completed, failed, and loading.
- **Recent research history**: list with status, relative time and error text for failed runs; open an entry to revisit its full report and trace; delete an entry; refresh; loading, empty and error states.
- **Setup and health feedback:** header pill (`Agent ready`, `Limited mode`, `Setup required`, `Backend offline`), a configuration banner that distinguishes "API running" from "external services configured" without exposing keys, and a backend-unreachable banner with a retry button.
- **Polling** (`GET /api/history/{id}`) every 700 ms while a run is pending/running, with a non-blocking amber notice and 1.6 s retry on connection problems.
- Responsive layout verified at desktop (1440 px), tablet (820 px) and mobile (390 px) widths with no horizontal page overflow. Accessible labels, `aria-live` timeline, focus rings and semantic landmarks.

---

## Screenshots

No screenshots are committed to this repository, because none were captured from a **live** Groq + Tavily run (only mocked-LLM UI states were exercised during development). To add your own, save PNGs under `docs/screenshots/` after running the app with real keys and uncomment the matching lines below.

Suggested captures:

| File | What to capture |
| --- | --- |
| `docs/screenshots/01-dashboard.png` | Initial dashboard with idle panels and `Agent ready` pill |
| `docs/screenshots/02-running.png` | A run in progress: live timeline with a `Running` step and the working report panel |
| `docs/screenshots/03-web-research.png` | Completed comparison report with Markdown table, Sources and Execution summary |
| `docs/screenshots/04-history.png` | History sidebar with several saved runs, one opened |
| `docs/screenshots/05-mobile.png` | Mobile viewport (≈390 px wide) |

```markdown
<!-- Uncomment after adding the PNG files:
![Dashboard](docs/screenshots/01-dashboard.png)
![Run in progress](docs/screenshots/02-running.png)
![Web research report](docs/screenshots/03-web-research.png)
![History](docs/screenshots/04-history.png)
![Mobile](docs/screenshots/05-mobile.png)
-->
```

---

## Tech stack

| Layer | Technology | Notes |
| --- | --- | --- |
| API | FastAPI + Uvicorn | Sync route handlers run in FastAPI's threadpool; Swagger UI at `/docs` |
| Agent orchestration | LangGraph `StateGraph` | Explicit nodes, conditional edges and a compiled graph |
| LLM access | `langchain-groq` (`ChatGroq`) | OpenAI-compatible function calling via `bind_tools`; model configurable (`GROQ_MODEL`, default `openai/gpt-oss-120b`) |
| Tool schemas / validation | Pydantic v2 | Tool argument schemas become the JSON Schema shown to the LLM |
| Web search | `tavily-python` | Called only through the `web_search` tool; injectable client for tests |
| Persistence | SQLAlchemy 2 + SQLite | JSON columns for `execution_steps` and `sources`; WAL mode |
| Backend tests | Pytest + FastAPI `TestClient` | 134 tests, isolated SQLite file, external services mocked |
| Frontend | React 19 + Vite 8 + TypeScript | `VITE_API_BASE_URL` (default `/api`), Vite dev proxy to port 8000 |
| Styling | Tailwind CSS v4 (`@tailwindcss/vite`) | Custom `.report-markdown` styles instead of a typography plugin |
| Markdown | `react-markdown` + `remark-gfm` | Raw HTML is not rendered; unsafe link protocols are dropped by `react-markdown` defaults; links get `target="_blank"` + `rel="noopener noreferrer nofollow"` |
| Icons | `lucide-react` | |
| Lint | `oxlint` | |

Pinned backend versions are in [`backend/requirements.txt`](backend/requirements.txt). Frontend versions are in [`frontend/package.json`](frontend/package.json) with a lockfile.

---

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI["React UI<br/>composer · live console · report · history"]
        Hook["useResearch hook<br/>POST wait=false, then poll GET /api/history/:id"]
    end

    subgraph Backend["FastAPI backend"]
        API["REST routes /api/*"]
        Svc["research_service<br/>create record · persist live events · run job"]
        Graph["LangGraph StateGraph<br/>analyze → agent ⇄ tools → finalize"]
        Registry["Tool registry<br/>validation + dispatch"]
    end

    DB[("SQLite<br/>research_history")]
    Groq["Groq chat model<br/>tool calling"]
    Tavily["Tavily Search API"]

    UI --> Hook --> API
    API --> Svc
    API <--> DB
    Svc --> Graph
    Graph <-->|"messages + tool schemas"| Groq
    Graph --> Registry
    Registry -->|"web_search only"| Tavily
    Registry -->|"calculator, text_analyzer (local)"| Registry
    Graph -. "event callback: upsert event by event_id" .-> Svc
    Svc <--> DB
```

**Layers**

| Layer | Location | Responsibility |
| --- | --- | --- |
| API | `backend/app/api/routes.py`, `backend/app/main.py` | HTTP endpoints, validation via Pydantic schemas, CORS, request-size limit, safe error handler |
| Service | `backend/app/services/research_service.py` | Creates the `pending` record, runs the job, persists each live event, finalizes the record, serializes responses |
| Agent | `backend/app/agents/` | LangGraph nodes, state, prompts, `run_research_agent(...)` entry point and `build_chat_model(...)` |
| Tools | `backend/app/tools/` | Individual tool implementations, shared result/error types and the registry that produces LLM tool definitions and validates/dispatches calls |
| Persistence | `backend/app/database.py`, `backend/app/models/research.py` | Engine/session setup, SQLite pragmas, ORM model |
| Frontend | `frontend/src/` | API client, polling hook, presentational components |

### Request lifecycle (async mode used by the UI)

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant F as React frontend
    participant A as FastAPI
    participant D as SQLite
    participant J as Background job<br/>(research_service + LangGraph)
    participant G as Groq
    participant T as Tavily

    U->>F: Type task, click "Start research"
    F->>A: POST /api/research?wait=false {task}
    A->>D: INSERT research_history (status=pending)
    A-->>F: 202 Accepted + record {id, status: "pending"}
    A--)J: BackgroundTasks: run_research_job(id)
    J->>D: status = running
    loop Agent loop (at most MAX_AGENT_ITERATIONS tool executions)
        J->>G: messages + tool definitions (bind_tools)
        G-->>J: AIMessage with tool_calls, or final text
        alt Tool calls requested
            J->>T: web_search query (only if the LLM chose it)
            T-->>J: result titles / URLs / snippets
            J->>J: calculator or text_analyzer locally
            J-->>D: upsert event(s) running → completed/failed; append sources
        end
        F->>A: GET /api/history/{id} (first after 300 ms, then every 700 ms)
        A->>D: SELECT
        A-->>F: record with events so far + status
    end
    J->>D: final_answer, execution_steps, sources, status, completed_at
    F->>A: GET /api/history/{id} → terminal status
    F->>A: GET /api/history → list refreshed
```

In the default synchronous mode (`POST /api/research` without `wait=false`) the same job runs before the response is sent and the client receives `201` with the finished record (`completed` or `failed` — agent-level failures are stored in the record, not returned as 5xx).

**Why polling instead of SSE/WebSockets?** The agent emits a handful of coarse events per run (typically 5–10), so a 700 ms poll is cheap, survives proxies and server reloads without special headers, needs no long-lived connection handling in FastAPI, and makes every intermediate state durably inspectable in SQLite. Live event persistence was added specifically so polling shows genuine in-progress steps rather than only the final result.

---

## How the agent works

### The LangGraph workflow

```mermaid
flowchart LR
    START([START]) --> analyze
    analyze --> agent
    agent -- "tool_calls present" --> tools
    agent -- "no tool calls, or run already failed" --> finalize
    tools -- "limit_reached = false" --> agent
    tools -- "limit_reached = true, or failed" --> finalize
    finalize --> END([END])
```

| Node | What it does | Events |
| --- | --- | --- |
| `analyze` | Seeds the conversation with the system prompt and the user task, resets counters. | `analysis` |
| `agent` | Invokes the tool-bound chat model with the full message history. If the model returns tool calls, emits which tools were selected; otherwise marks that information gathering is done. If the model is not configured or errors, fails gracefully with a safe message. | `decision` (or `error`) |
| `tools` | For each requested tool call: validates arguments against the Pydantic schema, executes the tool, appends the result (or a `TOOL ERROR …` / `SKIPPED …` note) as a `ToolMessage`, updates state, and records the tool event. Multiple calls in one model turn are executed in order inside this single node. | `tool` |
| `finalize` | Normal completion: uses the last AI message text. Limit reached: emits `limit_reached`, then asks the model once more **without tools** to synthesise the best possible answer from gathered results. Empty answers become failures. | `final_answer`, optionally `limit_reached`, or `error` |

Conditional edges (`route_after_agent`, `route_after_tools`) implement the loop and its guard. `recursion_limit` is set generously (`max(25, 2 × limit + 12)`) because the loop is already bounded by the iteration counter.

### Loop-limit behaviour

- `iterations` counts **tool executions**, not LLM turns. The agent may run up to `MAX_AGENT_ITERATIONS` tools in total across as many turns (and multiple tools per turn) as it needs.
- When a turn requests more tool calls than the remaining budget, only the calls that fit are executed; the rest receive a `ToolMessage` beginning with `SKIPPED:` and are not counted or shown as tool events. `limit_reached` is set, routing goes straight to `finalize`.
- `finalize` then emits `limit_reached` ("Maximum of N tool executions reached. Preparing the final answer from the information gathered so far.") followed by `final_answer`, and instructs the model to answer only from existing results and to say what could not be gathered.

### Agent state (`AgentState`)

| Field | Type | Purpose |
| --- | --- | --- |
| `task` | `str` | Original user task |
| `messages` | `Annotated[list[AnyMessage], add_messages]` | System prompt, user task, AI decisions, tool observations |
| `status` | `str` | `pending` / `running` / `completed` / `failed` |
| `selected_tools` | `list[str]` | Tool names actually executed, in order |
| `tool_results` | `list[dict]` | Structured record of every tool execution (including failures) |
| `iterations` | `int` | Number of tool executions so far |
| `limit_reached` | `bool` | Set once the tool budget is exhausted |
| `final_answer` | `str \| None` | Markdown report |
| `error` | `str \| None` | User-safe error for unrecoverable failures |
| `sources` | `list[dict]` | Web sources returned by successful searches, deduplicated by URL |

### System prompt highlights

`backend/app/agents/prompts.py` instructs the model to: decide whether a tool is needed at all; search the web for current/external facts and cite only returned URLs; pass user-supplied text to `text_analyzer`; always use `calculator` for arithmetic and percentages; avoid repeated identical calls; never fabricate data when a tool fails or returns nothing; and format the final answer in Markdown with a title, headings, a compact table when comparing items, and a short "Method" note. The finalize instruction additionally tells the model it has no tools left and must not invent missing facts.

### Error handling

| Failure | Behaviour |
| --- | --- |
| `GROQ_API_KEY` missing | LLM is `None`; the `agent` node emits an `error` event ("The AI model is not configured…"), record is saved as `failed` with that message |
| Groq rate limit / invalid key / timeout / connection error | Mapped by `friendly_llm_error(...)` to a concise message (no stack traces); the pending step event is replaced in place by an `error` event |
| Model returns empty content, or empty final answer | `error` event, run marked `failed` |
| `TAVILY_API_KEY` missing | Web search tool fails with a clear configuration message; the LLM is told the search returned no data; the run can still complete and explain the limitation |
| Invalid / unknown / unsafe tool arguments | Validation happens before execution; the tool event is marked `failed` with a safe message and the LLM receives `TOOL ERROR …` |
| Unexpected exception in a tool or the graph | Logged server-side; safe message returned; run marked `failed` |

---

## Tools

All tools implement the same contract (`backend/app/tools/base.py`): validated Pydantic arguments → `ToolExecutionResult(output, summary, sources, metadata)` or a `ToolError` subclass carrying a user-safe message. `output` is handed to the LLM; `summary` is shown in the execution panel.

`backend/app/tools/registry.py` is the single source of truth. Each tool is exposed to the LLM as an OpenAI-style function definition generated from its argument schema's JSON Schema and bound with `ChatGroq.bind_tools(...)`. Every LLM-generated call is re-validated server-side with `model_validate` before dispatch — malformed or unexpected arguments never reach the tool implementation.

| Tool | What it does | Key guard rails |
| --- | --- | --- |
| `web_search` | Calls Tavily (`search_depth="basic"`) and returns numbered titles, URLs and snippets; the returned sources are stored on the research record and rendered in the report's Sources section. | Query 2–300 chars; `max_results` 1–5 (defaults to `MAX_SEARCH_RESULTS`); accepts only `http(s)` URLs; deduplicates; never fabricates results (empty list → "No results found."); Tavily errors are logged and replaced by a safe message; missing key → clear configuration error. |
| `calculator` | Parses the expression with `ast.parse(..., mode="eval")` and walks an explicit allow-list of node types. **`eval` is never used.** Supports `+ - * / // % **`, unary `+/-`, parentheses and `percent_change(old, new)`, `percent_of(percent, value)`, `round(value, digits)`, `abs(value)`, `sqrt(value)`. | Max 200 chars, 60 AST nodes, literal magnitude ≤ 1e15, exponent ≤ 100, result finite and ≤ 1e18; rejects names, attributes, subscripts, lambdas, comprehensions, keyword arguments and any function not on the list; division by zero, zero base for `percent_change`, negative `sqrt` become clear errors; results formatted to avoid floating-point noise (`33.333333`). |
| `text_analyzer` | Fully local extractive analysis — no external API. Returns word/sentence/character counts, up to 8 important terms (stop-word filtered) and up to 4 key sentences ranked by term frequency and restored to original order. | Text 10–20 000 chars; rejects text with no words; trims long sentences for display. |

The tool descriptions and the system prompt explicitly steer the model: search the web for external/current information, use the calculator for arithmetic instead of mental maths, pass the user's own text to `text_analyzer`, and never claim a tool produced data it did not return.

---

## Execution events

Each event stored in `execution_steps` (and returned by the API) has this shape:

```json
{
  "event_id": "evt_ab9669d283d8",
  "type": "tool",
  "message": "Result: 33.333333",
  "tool_name": "calculator",
  "status": "completed",
  "timestamp": "2026-12-26T15:31:29.348875Z",
  "details": {
    "tool_label": "Calculator",
    "arguments": { "expression": "percent_change(450, 600)" },
    "summary": "Result: 33.333333",
    "duration_ms": 22
  }
}
```

| `type` | Emitted by | Messages (examples) | Notes |
| --- | --- | --- | --- |
| `analysis` | `analyze` | `Request analyzed. Deciding which tools, if any, are needed.` | `details`: `task_length`, `max_tool_calls` |
| `decision` | `agent` | `Agent selected tool: Calculator.` · `Agent selected tools: Web Search, Calculator.` · `Information gathered. Preparing the final answer.` | Starts as `running` "Deciding the next step." and is replaced in place. `details.tools` lists the selected tool names. |
| `tool` | `tools` | Running: `Calculating percent_change(450, 600).` · `Searching the web for "…".` · `Analyzing the provided text locally.` Completed: `Result: 33.333333` · `Found 3 results.` · `No results found.` · `N words, N sentences, N key points extracted.` Failed: safe error message | One event per executed call, upserted from `running` to `completed`/`failed`. `details`: `tool_label`, `arguments` (strings longer than 160 chars are stored as `{preview, length}`), `summary`, `duration_ms`; failures add `error`. Very fast local tools often go from `running` to `completed` between two polls — the stored event then shows the completed form. |
| `limit_reached` | `finalize` | `Maximum of 6 tool executions reached. Preparing the final answer from the information gathered so far.` | Present only when the tool budget was exhausted |
| `final_answer` | `finalize` | `Final answer generated.` | Starts as `running` "Preparing your final report."; `details.answer_length` |
| `error` | `agent` / `finalize` | e.g. `The AI model is not configured. Add GROQ_API_KEY to backend/.env and restart the server.` | `status: "failed"`; also copied to the record's `error` field |

Event statuses are `pending`, `running`, `completed`, `failed`. `EventRecorder.emit` replaces events with the same `event_id`, both in the in-memory list and through the persistence callback, which is why the final array and live pollers never contain duplicates.

**No chain-of-thought:** events describe *what* the agent did (selected tools, arguments, results), never hidden reasoning. The frontend's detail line is built only from stored tool arguments.

---

## Project structure

```text
ResearchPilot-AI-Powered-Agentic-Research-Assistant/
├── .gitignore                     # venv, .env, *.db, node_modules, dist, caches
├── README.md
├── backend/
│   ├── .env.example               # documented configuration template (no secrets)
│   ├── pytest.ini
│   ├── requirements.txt           # pinned dependencies
│   ├── app/
│   │   ├── main.py                # FastAPI app factory, lifespan, CORS, size limit, safe 500 handler
│   │   ├── config.py              # pydantic-settings Settings + validation
│   │   ├── database.py            # engine, SQLite WAL pragmas, SessionLocal, init_db, get_db
│   │   ├── schemas.py             # Pydantic request/response/event/source schemas
│   │   ├── api/
│   │   │   └── routes.py          # /api/health, /api/research, /api/history[...]
│   │   ├── agents/
│   │   │   ├── state.py           # AgentState TypedDict
│   │   │   ├── prompts.py         # system prompt + finalize instruction
│   │   │   ├── graph.py           # EventRecorder, nodes, routing, build_research_graph
│   │   │   └── research_agent.py  # run_research_agent, AgentRunResult, build_chat_model
│   │   ├── services/
│   │   │   └── research_service.py# record creation, live event persistence, job runner, serializers
│   │   ├── models/
│   │   │   └── research.py        # ResearchHistory ORM model
│   │   ├── tools/
│   │   │   ├── base.py            # ToolError types, SourceItem, ToolExecutionResult
│   │   │   ├── registry.py        # tool specs, LLM definitions, validated execute_tool
│   │   │   ├── calculator.py      # safe AST calculator
│   │   │   ├── web_search.py      # Tavily search tool
│   │   │   └── text_analyzer.py   # local text analysis
│   │   └── utils/
│   │       └── logging.py         # logging setup
│   └── tests/
│       ├── conftest.py            # env setup before imports, isolated SQLite DB, fixtures
│       ├── test_calculator.py     # 71 tests
│       ├── test_tools.py          # 20 tests
│       ├── test_agent.py          # 20 tests (LangGraph with scripted LLM / fake search)
│       └── test_api.py            # 23 tests (REST API, polling, errors, history)
└── frontend/
    ├── .env.example               # VITE_API_BASE_URL=/api
    ├── .gitignore                 # (from Vite template)
    ├── .oxlintrc.json
    ├── index.html                 # title, meta, fonts, favicon
    ├── package.json / package-lock.json
    ├── vite.config.ts             # React + Tailwind plugins, /api proxy → http://localhost:8000
    ├── public/favicon.svg
    └── src/
        ├── main.tsx
        ├── App.tsx                # layout, composer locking, banners, workspace grid
        ├── index.css              # Tailwind v4 theme, backdrop, .report-markdown styles
        ├── types.ts               # API types + isRunActive helper
        ├── hooks/useResearch.ts   # health, history, active run, polling, actions
        ├── lib/api.ts             # fetch wrapper, ApiError, endpoint helpers
        ├── lib/format.ts          # time/duration/tool-label/detail formatting
        └── components/
            ├── Header.tsx         # brand + status pill + model chip
            ├── ConfigBanner.tsx   # setup / limited-mode / backend-offline banners
            ├── TaskComposer.tsx   # hero, textarea, submit, example chips
            ├── ExecutionPanel.tsx # dark live execution console
            ├── ResultPanel.tsx    # idle / working / failed / completed report + sources + summary
            ├── MarkdownReport.tsx # react-markdown + remark-gfm with safe links
            ├── HistoryPanel.tsx   # saved runs list, refresh, open, delete
            └── StatusBadge.tsx    # run status badge
```

Generated or local-only items (ignored by git): `.venv/`, `backend/.env`, `backend/*.db*`, `frontend/node_modules/`, `frontend/dist/`, caches.

---

## Getting started

### Prerequisites

- **Python 3.11 or newer** (built and tested on Python 3.13; code uses `X | None` unions)
- **Node.js `^20.19.0` or `>= 22.12.0`** (required by Vite 8; built with Node 24)
- npm
- A **Groq API key** (free tier available at <https://console.groq.com/keys>) — required for the agent to run
- A **Tavily API key** (free tier available at <https://app.tavily.com>) — optional; required only for the `web_search` tool

### 1. Backend

From the repository root:

```powershell
# Create and activate a virtual environment (Windows PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# macOS / Linux
# python3 -m venv .venv && source .venv/bin/activate

pip install -r backend\requirements.txt
```

Create your local configuration (never commit it):

```powershell
Copy-Item backend\.env.example backend\.env
# then edit backend/.env and set GROQ_API_KEY (and TAVILY_API_KEY for web search)
```

Run the API **from the `backend` directory** (the default SQLite URL is relative to the working directory):

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

With the virtual environment activated, `python -m uvicorn app.main:app --reload --port 8000` is equivalent.

- API base: <http://localhost:8000>
- Interactive docs: <http://localhost:8000/docs>
- Health check: <http://localhost:8000/api/health>

The server starts even without keys. In that case `/api/health` returns `status: "degraded"` with `llm.configured: false`, and research requests are stored as `failed` with a message explaining that `GROQ_API_KEY` is missing.

### 2. Frontend

In a second terminal, from the repository root:

```powershell
cd frontend
npm install
Copy-Item .env.example .env    # optional; the default VITE_API_BASE_URL=/api works out of the box
npm run dev
```

Open <http://localhost:5173>. In development the frontend calls `/api/*` and Vite proxies those requests to `http://localhost:8000` (see `vite.config.ts`), so no CORS setup is needed.

### 3. Production build (frontend)

```powershell
cd frontend
npm run lint
npm run build      # tsc -b && vite build → frontend/dist/
npm run preview    # serves the build locally
```

`frontend/dist/` contains static files. If you serve it from a different origin than the API, set `VITE_API_BASE_URL` to the full backend URL (e.g. `http://localhost:8000/api`) at build time, and make sure the frontend origin is listed in backend `FRONTEND_ORIGIN`. If you serve the build from the same origin as the API and proxy `/api` to the backend, the default `/api` base works unchanged.

---

## Environment variables

### Backend (`backend/.env`)

Copy from [`backend/.env.example`](backend/.env.example). Empty values are treated as "not configured"; invalid ranges fail fast at startup with a validation error.

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `GROQ_API_KEY` | Yes, for the agent to run | *(empty)* | Groq API key. Empty → `Setup required`; runs fail gracefully. Never returned by the API or written to logs. |
| `GROQ_MODEL` | No | `openai/gpt-oss-120b` | Any Groq-hosted tool-calling model |
| `GROQ_TIMEOUT_SECONDS` | No | `30` | Per-request timeout, 5–120 seconds |
| `GROQ_MAX_RETRIES` | No | `1` | SDK retries, 0–3 |
| `TAVILY_API_KEY` | No (required for `web_search`) | *(empty)* | Tavily API key. Without it, calculator, text analysis and direct answers still work, but web search fails with a clear message. |
| `MAX_SEARCH_RESULTS` | No | `4` | Default results per search when the model does not specify a count, 1–5 |
| `DATABASE_URL` | No | `sqlite:///./researchpilot.db` | SQLAlchemy URL. The default file is created relative to the directory the backend is started from (`backend/`). |
| `FRONTEND_ORIGIN` | No | `http://localhost:5173` | Comma-separated list of allowed browser origins for CORS |
| `MAX_AGENT_ITERATIONS` | No | `6` | Maximum tool executions per run, 1–12 |
| `MAX_REQUEST_BYTES` | No | `128000` | Maximum declared request body size; larger bodies get `413`, 1 000–1 000 000 |
| `LOG_LEVEL` | No | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR` |

### Frontend (`frontend/.env`)

Copy from [`frontend/.env.example`](frontend/.env.example).

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `VITE_API_BASE_URL` | No | `/api` | Base URL for API calls. `/api` uses the Vite dev proxy; use a full URL (e.g. `http://localhost:8000/api`) when the built frontend is served from another origin. |

**Secrets:** `.env` files are gitignored and no keys are committed. `/api/health` exposes only booleans, provider names, the model name and limits — never key values. The frontend never reads any API keys.

---

## API reference

Base path: `/api`. All responses are JSON (except `204`). Errors use `{"detail": "<message>"}` (FastAPI validation errors use its standard `detail` array).

### `GET /api/health`

Always returns `200` while the process is alive. Reflects configuration only — it does not call Groq or Tavily.

```json
{
  "status": "ok",
  "app": "ResearchPilot API",
  "version": "1.0.0",
  "llm": { "provider": "groq", "model": "openai/gpt-oss-120b", "configured": true, "timeout_seconds": 30.0 },
  "web_search": { "provider": "tavily", "configured": true, "max_results": 4 },
  "agent_operational": true,
  "max_agent_iterations": 6
}
```

`status` is `"ok"` only when **both** Groq and Tavily are configured; otherwise `"degraded"` (`agent_operational` is `true` when the LLM is configured, since search is optional).

### `POST /api/research`

Body: `{"task": "<3–8000 characters>"}`. Extra fields are rejected.

| Query param | Default | Behaviour |
| --- | --- | --- |
| `wait` | `true` | `true`: runs the agent before responding → `201` with the finished record. `false`: saves a `pending` record, schedules the job via FastAPI `BackgroundTasks`, and returns `202` immediately — poll `GET /api/history/{id}` for live events. |

```bash
# Synchronous
curl -X POST http://localhost:8000/api/research \
  -H "Content-Type: application/json" \
  -d '{"task": "Calculate the percentage increase from 450 to 600."}'

# Asynchronous (what the UI uses)
curl -X POST "http://localhost:8000/api/research?wait=false" \
  -H "Content-Type: application/json" \
  -d '{"task": "Calculate the percentage increase from 450 to 600."}'
```

Example completed record (`201`):

```json
{
  "id": 1,
  "user_task": "Calculate the percentage increase from 450 to 600.",
  "status": "completed",
  "final_answer": "## Percentage increase: 450 to 600\n\n…",
  "execution_steps": [
    { "event_id": "evt_…", "type": "analysis", "message": "Request analyzed. Deciding which tools, if any, are needed.", "tool_name": null, "status": "completed", "timestamp": "2026-…Z", "details": { "task_length": 50, "max_tool_calls": 6 } },
    { "event_id": "evt_…", "type": "decision", "message": "Agent selected tool: Calculator.", "tool_name": "calculator", "status": "completed", "timestamp": "2026-…Z", "details": { "tools": ["calculator"] } },
    { "event_id": "evt_…", "type": "tool", "message": "Result: 33.333333", "tool_name": "calculator", "status": "completed", "timestamp": "2026-…Z", "details": { "...": "..." } },
    { "event_id": "evt_…", "type": "decision", "message": "Information gathered. Preparing the final answer.", "tool_name": null, "status": "completed", "timestamp": "2026-…Z", "details": null },
    { "event_id": "evt_…", "type": "final_answer", "message": "Final answer generated.", "tool_name": null, "status": "completed", "timestamp": "2026-…Z", "details": { "answer_length": 331 } }
  ],
  "sources": [],
  "error": null,
  "created_at": "2026-…Z",
  "completed_at": "2026-…Z"
}
```

Agent-level failures (missing key, LLM error, empty answer) still return `201` in sync mode / are stored in the record in async mode, with `status: "failed"`, a user-safe `error`, and the trace up to the failure.

Possible error responses: `422` validation error (e.g. task shorter than 3 non-whitespace characters, extra fields, malformed JSON), `413` body larger than `MAX_REQUEST_BYTES`, `500` generic `"An unexpected server error occurred."` (details only in server logs).

### `GET /api/history`

Query: `limit` (1–100, default 25). Returns a JSON array of summaries, newest first:

```json
[
  { "id": 2, "user_task": "Research …", "status": "completed", "error": null, "created_at": "2026-…Z", "completed_at": "2026-…Z" }
]
```

### `GET /api/history/{id}`

Returns the full record (same shape as the `POST` response), including live `execution_steps` while `status` is `pending`/`running`. `404` → `{"detail": "Research entry not found."}`; non-positive/non-integer ids → `422`.

### `DELETE /api/history/{id}`

Deletes the record. Returns `204` with an empty body, or `404` if it does not exist.

### Other

- `GET /` (not under `/api`, hidden from docs) returns a small JSON pointer: app name, version, `/docs`, `/api/health`.
- `GET /docs` — Swagger UI; `GET /openapi.json` — OpenAPI schema.

---

## Database schema

Single table `research_history` (SQLAlchemy model `ResearchHistory`):

| Column | Type | Null | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | INTEGER | no | autoincrement | Primary key |
| `user_task` | TEXT | no | — | Task as submitted (trimmed) |
| `status` | VARCHAR(32) | no | `pending` | `pending` → `running` → `completed` / `failed` |
| `final_answer` | TEXT | yes | — | Markdown report |
| `execution_steps` | JSON | no | `[]` | Ordered list of event objects (see [Execution events](#execution-events)); updated via read-modify-write on each event |
| `sources` | JSON | no | `[]` | Web sources actually returned by `web_search`: `{title, url, snippet}` |
| `error` | TEXT | yes | — | User-safe failure message for failed runs |
| `created_at` | DATETIME | no | UTC now | Serialized with a `Z`/UTC offset |
| `completed_at` | DATETIME | yes | — | Set when the run reaches `completed` or `failed` |

SQLite details: the engine sets `PRAGMA journal_mode=WAL` and `PRAGMA busy_timeout=5000` on connect and uses `check_same_thread=False`, so the background worker can write while request handlers read. SQLite returns naive datetimes, so the service treats stored values as UTC when serializing. Tables are created at startup (`init_db()` in the lifespan). There is no users or sessions table: each row is a self-contained research run (see [Limitations](#limitations) for the single-user assumptions).

---

## Frontend notes

### State flow (`useResearch` hook)

- On mount: loads `/api/health` and `/api/history` in parallel; failures populate `healthError` / `historyError` and render banners instead of breaking the page.
- `startResearch(task)`: `POST /api/research?wait=false`; on success sets the returned record as `active`, refreshes history, and locks the composer while the run is `pending` or `running` so another submission cannot replace the run being displayed. On failure shows a dismissible alert with the server's message.
- **Polling:** while `active` is pending/running, first poll after 300 ms, then every 700 ms via `GET /api/history/{id}`. Terminal status stops polling and refreshes the history list. A failed poll shows an amber "Connection problem while refreshing progress. Retrying…" strip and retries every 1.6 s; the report panel keeps the last known state.
- `openResearch(id)` loads a saved record into both panels (skeleton while loading); `deleteResearch(id)` removes it from the list and clears the active panels if it was open.

### UI states

| Area | States |
| --- | --- |
| Header | Connecting… · Agent ready (both keys) · Limited mode (LLM only) · Setup required (no LLM key) · Backend offline |
| Banner | Backend unreachable (+ Retry) · Agent setup required (and/or web search unavailable) · none when fully configured |
| Composer | Idle · Busy ("Agent is working…", textarea + example chips disabled) · inline validation error (task < 3 chars) · action error alert for failed requests |
| Execution panel | Idle ("Waiting for a research task") · Starting… · live timeline with per-step status/type/duration/detail · poll-problem strip · footer counters (tool calls vs limit, events, sources, failed tools, limit reached) |
| Result panel | Empty ("Your research report will appear here") · loading skeleton (opening a saved run) · queued/working (latest event echoed) · failed (error card + partial trace) · completed (Markdown report, Sources, Execution summary) |
| History | Loading skeletons · empty ("No saved research yet") · error + Try again · list with open/delete, deleting spinner, refresh button |

### Rendering safety

- `react-markdown` escapes raw HTML (no `rehype-raw`) and applies its default URL transform, which drops unsafe protocols such as `javascript:`. External links open in a new tab with `rel="noopener noreferrer nofollow"`.
- Sources are rendered as plain anchors and only contain URLs that passed the backend's `http(s)` filter. React escapes all text content.
- Table cells in Markdown reports wrap in a horizontally scrollable container, so wide tables do not cause page-level overflow on mobile.

### Responsive layout

- Desktop (`xl` and up): two-column workspace — execution console + history on the left (5/12), report on the right (7/12).
- Tablet / mobile: single column; report first (with the live `latest event` line while running), then execution console and history. Verified with 0 px horizontal overflow at 390 px and 820 px widths during the ad-hoc browser run.

---

## Testing and verification

### Backend tests (134 passing)

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest
```

`tests/conftest.py` sets environment variables **before** importing the app: an isolated SQLite file under `tests/`, empty `GROQ_API_KEY` / `TAVILY_API_KEY`, and a fresh schema per test. The database file is removed at the end of the session. **No API keys or network access are needed.** External services are replaced by a scripted LLM (`ScriptedLLM` / `BoundScriptedLLM`) and a fake Tavily-shaped client (`FakeSearchClient`).

| File | Tests | What it covers |
| --- | --- | --- |
| `tests/test_calculator.py` | 71 | Arithmetic and helper functions (`percent_change`, `percent_of`, `round`, `abs`, `sqrt`), readable output and number formatting, division by zero, zero-base percentage change, invalid expressions, length/AST-node/magnitude/exponent limits, unsafe expressions (names, imports, attributes, calls such as `eval`/`open`, lambdas, comprehensions, keyword arguments), schema validation, registry dispatch and argument errors |
| `tests/test_tools.py` | 20 | Text analyser statistics, terms, key points and ordering, long-sentence trimming, empty/no-word input, schema; web search parsing, invalid/duplicate URL filtering, no fabrication on empty results, unexpected response shapes, safe error wrapping, missing key, query validation, schema, configured default result count; registry rejects unknown tools and invalid arguments and exposes three tool definitions |
| `tests/test_agent.py` | 20 | Full graph with scripted LLM: calculator selection, web search selection + deduplicated sources, direct answer without tools, multiple tools in one task, text analyser, search failure handled and agent continues, missing Tavily key still produces an answer, unsafe calculator arguments rejected safely, missing arguments rejected with validation errors, unknown tool rejected, max iterations stops the agent and synthesizes a final answer, extra calls in the same turn skipped, LLM failure → friendly error, final synthesis failure → failed run, missing Groq key → graceful failure, empty response → failure, think-tag blocks stripped from model output, error-mapping and content-extraction helpers, `EventRecorder` replaces events by id |
| `tests/test_api.py` | 23 | Health without keys, health with keys (no secrets leaked), root endpoint, request validation (short task, extra fields, non-string, missing body), malformed JSON, body-size limit (`413`), CORS headers for the configured origin, synchronous run → `201` with events/sources, asynchronous `202` + background execution + polling to completion, live events visible while a run is still running, persisted agent failure, missing Groq key → failed record, unexpected agent exception → failed record, history list/get/delete, `404` and invalid ids, history still usable afterwards |

Observed result on the final code: **134 passed** (`71 + 20 + 20 + 23`), about 19 s.

### Frontend checks

```powershell
cd frontend
npm run lint    # oxlint — passed with no warnings or errors
npm run build   # tsc -b && vite build — succeeded
```

Observed build output on the final code: 2 504 modules transformed; `dist/index.html` 1.08 kB (0.56 kB gzip), `dist/assets/index-*.css` 56.03 kB (9.89 kB gzip), `dist/assets/index-*.js` 437.53 kB (133.00 kB gzip). Hashed asset names change between builds.

### Other verification actually performed

- **No-key live backend:** started Uvicorn without keys → `GET /api/health` returned `degraded` with `configured: false`; `POST /api/research` returned `201` with `status: "failed"` and the message *"The AI model is not configured. Add GROQ_API_KEY to backend/.env and restart the server."*; `?wait=false` returned `202` with `pending` and polling showed the same failed state; history list/get/delete and the Vite `/api` proxy worked; the setup banner rendered in the browser.
- **Ad-hoc browser smoke run (not shipped in this repo):** the real FastAPI app and real LangGraph graph were started with a scripted LLM (≈0.6–0.7 s per call) and a fake Tavily client (≈1.1 s per search) under fake keys, and driven with headless Chrome via Playwright. 31 checks passed with no console errors or failed requests: idle/empty states, example-chip fill, busy button, working report state, live calculator decision, 5-step calculator trace with `Result: 33.333333`, `TOOL CALLS: 1 / 6`, completed report (33.33%), live web-search query, two searches deduplicated to 3 sources, clickable `https` source links with `target="_blank"` + `noopener`, Markdown table and bold rendered as HTML, text analyser event with real counts, three saved history entries, reopening an older report, deleting the active entry (list shrinks, panels reset to empty), and zero horizontal overflow at 390 px and 820 px.

### Not verified

- A real Groq API call (model `openai/gpt-oss-120b` or any other), real tool selection by that model, and real Tavily searches. No keys were available in the build environment. Until you run the [live demo](#live-demo-walkthrough) with your own keys, treat live-provider behaviour as unverified.

---

## Live demo walkthrough

Use these steps once you have real keys. Expected behaviour is what the design and mocked tests predict; actual wording and tool choices depend on the model.

1. **Configure:** put `GROQ_API_KEY` and `TAVILY_API_KEY` in `backend/.env`, start the backend and frontend as in [Getting started](#getting-started). The header should show **Agent ready** and no setup banner.
2. **Scenario 1 — Web research + report:** enter *"Research LangGraph and CrewAI, compare their main features and recommend which one is more suitable for a small AI project."* (or click **Compare frameworks**). Expected: the console shows "Agent selected tool: Web Search.", running and completed search events with the actual queries and result counts, then "Final answer generated."; the report contains a Markdown comparison table, a recommendation, clickable source links, a **Sources** section listing the real URLs returned by Tavily, and an **Execution summary** with tool calls, sources, steps and duration. If Tavily is not configured, the search tool event is marked failed and the report explains that web search was unavailable.
3. **Scenario 2 — Calculator:** click **Percentage increase** and start. Expected: a `decision` event selecting Calculator, a tool event with `Result: 33.333333` (showing `percent_change(450, 600)` underneath), and a report concluding **33.33%** with a brief method note. Fast local tools can finish between polls, so you may only see the completed tool event.
4. **Scenario 3 — Text analysis:** click **Analyze a paragraph** and start. Expected: a `text_analyzer` tool event showing the word/sentence/key-point counts computed from the example paragraph, then a report with the key points and statistics. No external call is made for the analysis itself.
5. **Scenario 4 — Multi-tool research:** click **Multi-tool research** (current AI API prices + percentage difference). Expected: the model searches the web (possibly several times), uses the calculator on prices it actually found, and reports results with sources — or explicitly says which prices it could not verify if search results lack them. The tool-call footer shows `n / 6`.
6. **Limit behaviour:** set `MAX_AGENT_ITERATIONS=1` in `backend/.env` and restart, then run Scenario 1 or 4. Expected: at most one tool executes; the execution panel footer shows a "Limit reached" marker and the timeline includes a `limit_reached` event, followed by a final answer that only uses what was gathered and says what could not be completed.
7. **Failure states:** temporarily clear `GROQ_API_KEY` and restart; the header shows **Setup required**, the banner explains what to add, and a run ends as failed with a clear error card. Stop the backend while the page is open and press Retry / refresh to see the offline banner.
8. **History:** after several runs, open an older entry from **Recent research** (its report, sources, summary and trace are restored from SQLite), then delete it; deleting the currently displayed entry clears both panels.
9. **Persistence:** restart the backend and reload the page; saved runs remain in history.

Troubleshooting: `401`/invalid key from Groq surfaces as "The AI model rejected the API key. Check GROQ_API_KEY in backend/.env."; rate limits as a wait-and-retry message; timeouts as a timeout message. Tavily problems appear as a failed `web_search` tool event without crashing the run. If port 8000 is busy, run Uvicorn on another port and point the frontend at it (the proxy target in `frontend/vite.config.ts`, or `VITE_API_BASE_URL`).

---

## Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| Explicit LangGraph `StateGraph` instead of a prebuilt agent executor or a hand-rolled loop | The control flow is visible in one file, testable with scripted LLMs, and makes the tool budget and skipped-call handling explicit | A little more code than `create_react_agent`; adding a tool means touching the registry and (if needed) the prompt |
| Custom JSON-Schema tool definitions + Pydantic validation in a registry, bound with `bind_tools` | Single source of truth for names, descriptions and schemas; LLM arguments are always re-validated; no hidden tool-execution magic; tools stay plain, unit-testable functions | Not using LangChain `@tool`/`StructuredTool` wrappers, so tools are not directly usable in other LangChain executors without adapting |
| Safe AST calculator instead of an expression library or `eval` | No code execution risk, explicit limits, predictable errors, no extra dependency | Limited function set by design |
| Polling with live event persistence instead of SSE/WebSockets | Simple, robust, works through any proxy, intermediate states survive reloads and are inspectable in SQLite; polling volume is tiny for ~10 events | Up to ~0.7 s UI latency; a very fast tool (calculator, text analyser) can transition from `running` to `completed` between polls |
| Event upsert by `event_id` | A step changes `running → completed/failed` in place; no duplicate rows and no ambiguity between in-memory trace and stored trace | Each update rewrites the JSON array for the record (fine at this scale) |
| FastAPI `BackgroundTasks` for async mode | Zero extra infrastructure; works with `uvicorn --reload`; ideal for a single-user local tool | Tasks run in the API process: no crash recovery (a killed process leaves a `running` record), no cross-process workers, and a sync SQLite write per event |
| SQLite + JSON columns for trace and sources | Zero-setup persistence, easy to inspect, WAL lets polls read while the agent writes | JSON columns are not queried relationally; writes rely on a 5 s SQLite busy timeout under concurrent access; not suited to multi-instance deployment |
| Agent-level failures stored in the record (`status: "failed"`, HTTP 201/202) rather than HTTP 5xx | The API call itself succeeded; the run has a durable, inspectable outcome and the UI can show the trace up to the failure | Clients must check `status`, not only HTTP codes (the frontend does) |
| LLM key required, Tavily key optional | Direct answers, calculations and text analysis work without search; the app degrades honestly instead of pretending | `/api/health` reports `degraded` whenever Tavily is missing, even though the agent is operational (`agent_operational: true` clarifies this) |
| Locking the composer while a run is active | The workspace shows one live run at a time; prevents an accidental second submission from replacing the run being watched | Cannot launch a second task in parallel from the UI; history entries can still be opened (switching the view) |
| Custom CSS for Markdown instead of `@tailwindcss/typography` | Avoided a moderate npm audit finding in a transitive dependency; full control over table/code/heading styles | A few dozen lines of hand-written CSS to maintain |
| No chain-of-thought in events or API responses | The UI presents factual actions, not private reasoning; also avoids depending on provider-specific reasoning formats | Debugging model decisions relies on tool choices and server logs rather than visible reasoning |

---

## Chatbot vs. RAG vs. agentic AI

| | Classic chatbot | RAG (retrieval-augmented generation) | Agentic AI (ResearchPilot) |
| --- | --- | --- | --- |
| Control flow | Fixed: prompt → answer | Fixed pipeline: retrieve top-k → stuff into prompt → answer | The LLM chooses actions in a loop: decide → act → observe → decide again |
| External data | None (training data only) | Pre-indexed corpus retrieved on every query | Tools invoked on demand — here live web search, plus a calculator and a local text analyser |
| Multi-step work | No | Usually single pass | Multiple dependent steps; results of one step inform the next; stops when it has enough |
| Sources | None | Retrieved chunks (often hidden) | URLs actually returned by the search tool, shown next to the report |
| Failure handling | Ends | Ends | Tool errors are fed back to the model, which can adapt, use another tool, or explain the gap |
| Autonomy guard rails | — | — | Iteration budget, schema-validated arguments, allow-listed calculator, no `eval`, explicit failure states |

A RAG system would answer "compare LangGraph and CrewAI" only from whatever was pre-indexed. ResearchPilot decides *whether* to search, may search more than once with different queries, can compute a percentage difference with a dedicated calculator instead of guessing arithmetic, can analyse text the user pasted without sending it to a search API, and exposes each of those steps as an auditable event.

---

## How ResearchPilot demonstrates agentic behaviour

- **Tool choice is the model's:** the graph has no intent classifier or keyword rules. The same `agent` node handles "Calculate …" (calculator), "Analyze this text …" (text analyser), "Research …" (web search, often several searches), and general questions (no tools — direct answer). Tests prove each path with a scripted LLM, and the live model is prompted, not forced.
- **Observation drives the next decision:** every tool result returns to the LLM as a `ToolMessage`, and the `tools → agent` edge loops until the model answers without tool calls or the budget is exhausted.
- **Multiple tools and parallel calls:** the model can request several tools in one turn (executed in order in `tools`) or chain them across turns — e.g. search for prices, then call the calculator on the numbers it actually found.
- **Bounded autonomy with graceful degradation:** the iteration limit is enforced structurally (skipped calls, `limit_reached` event, forced synthesis without tools), and tool failures (missing key, network error, bad arguments) are observations the model must handle honestly rather than crashes.
- **Auditability:** each decision, tool call (with arguments and duration) and result is stored as an event; the source list is derived from tool output, not from model text; hidden reasoning is stripped.

---

## Limitations

- **Live providers unverified here:** no real Groq or Tavily call was made during development (no keys). Model behaviour, latency, rate limits and Tavily result quality with real credentials are untested in this environment. The default model `openai/gpt-oss-120b` was chosen because it is a Groq-hosted tool-calling model — confirm it is available to your Groq account and change `GROQ_MODEL` if needed. Think-tag blocks in model output are stripped by a regex-based safeguard (complete think blocks and a leading orphan closing tag), which is not a guarantee against every reasoning format a provider might emit.
- **In-process background execution:** `?wait=false` uses FastAPI `BackgroundTasks` inside the single API process. If the process dies mid-run (crash, `--reload` restart, Ctrl+C), the record can remain `running` forever; there is no resume, queue, retry or cancellation endpoint. A single Uvicorn worker is assumed; SQLite is not suitable for multiple workers or hosts.
- **No crash recovery / stuck-run cleanup:** no startup job reconciles `pending`/`running` records.
- **Polling latency:** UI updates are up to ~0.7 s behind; very fast tools usually appear only in their completed state.
- **Last-write-wins on events:** each event update reads, modifies and writes the JSON list without optimistic locking. Fine for one run per record; overlapping writers for the same record are not expected.
- **Submission/report fidelity depends on the LLM:** the prompt forbids inventing URLs, numbers or facts and the UI only lists tool-returned sources, but nothing verifies that every sentence of the generated report is grounded in tool output. Treat reports as AI-generated drafts; the UI includes a reminder to verify critical facts.
- **Search quality and cost:** results are limited to what Tavily returns (default 4 per search, max 5); each search and each LLM turn has latency and API cost. Web search uses `search_depth="basic"`; no page fetching, crawling or PDF reading.
- **Calculator scope:** arithmetic, percentages and a few helpers only — no units, symbolic algebra, statistics or date maths. `percent_change` uses `abs(old)` in the denominator.
- **Text analyser scope:** English-centric stop-word list and a simple frequency-based extractive heuristic; it does not summarise abstractively or understand other languages well.
- **Input limits:** task 3–8 000 characters; request body limited by `MAX_REQUEST_BYTES` (default 128 000) using the declared `Content-Length` header only (chunked requests without that header are not measured). Text analyser accepts up to 20 000 characters per call.
- **No authentication, multi-tenancy, rate limiting or per-user isolation:** history is global to the deployment and anyone who can reach the API can read or delete it. Intended for local/single-user use or behind your own auth proxy.
- **No automated frontend test suite in the repo:** the frontend is covered here by lint, TypeScript build and an ad-hoc browser smoke run that was not shipped; there are no committed unit, component or E2E tests. Backend tests cover the API and graph thoroughly.
- **Frontend relies on external Google Fonts** in `index.html`; offline environments fall back to system fonts. Icons are bundled.
- **Prompt-injection exposure:** web snippets and user text are passed to the model as tool output/user messages; a malicious page could try to steer the model. The blast radius is limited (no shell/browser tools, validated calculator, iteration cap), but no dedicated injection defences are implemented.
- **History list cap:** the UI requests 25 entries (`limit` up to 100 via API); older entries remain in SQLite but are not paginated in the UI. History entries have no automatic retention/cleanup.
- **`.env` is read at startup** (`get_settings` is cached); change keys/limits and restart the backend.
- **Logging:** standard Python logging to the console; no request IDs, metrics or tracing integration.

---

## Future improvements

- **Live confirmation and model bake-off:** run the demo with real Groq + Tavily keys, tune the prompt/tool descriptions against the actual model, and record real screenshots and timings in this README.
- **Committed frontend tests:** Vitest + Testing Library component tests for the panels/hook and a Playwright E2E suite with a mock backend or recorded fixtures, run in CI alongside pytest, lint and build.
- **Streaming updates:** Server-Sent Events or WebSockets for sub-second updates (keeping polling as fallback), plus token streaming for the final report.
- **Durable execution:** move background runs to a real queue/worker (e.g. Celery/RQ/Arq with Redis) or enable LangGraph checkpointing so runs survive restarts, can be cancelled, and can resume after human approval.
- **Database migrations:** Alembic for schema evolution; switch to PostgreSQL + JSONB when moving beyond single-user local use; paginate history.
- **Structured citations:** have the model reference source indices and render inline citation chips linked to the Sources list; verify cited URLs are a subset of tool-returned URLs.
- **More tools:** page fetch/extraction for deeper research, a date/time tool, unit conversion, file/CSV analysis, code execution in a sandbox, or an arXiv/docs search — each added through the same registry with schema validation and tests.
- **Agent UX:** cancel/stop button, re-run, edit-and-resubmit, export report (Markdown/PDF), shareable run links, conversation follow-ups on an existing run.
- **Prompt-injection hardening:** clearly delimit untrusted tool content, strip instruction-like content from snippets, and add evaluation cases.
- **Observability and quotas:** structured JSON logs with request/run IDs, per-run timing metrics, token usage/cost tracking, rate limiting and simple API-key auth for shared deployments.
- **Accessibility and polish:** automated axe checks, reduced-motion support audit, keyboard navigation tests, light/dark report theme.

---

Built as a demonstration of end-to-end agentic engineering: an explicit LangGraph workflow, safe and validated tools, honest error handling, persisted execution traces, and a UI that shows what the agent actually did.
