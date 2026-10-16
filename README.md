# Freight Forwarder — Forwarding Desk

A local, event-driven freight-consolidation demo: independent shipper chats, tool-using LangGraph enquiry agents, an intelligent allocation orchestrator, and a shared PostgreSQL world. The existing three-page UI is connected to Django Ninja rather than maintaining a browser-only freight ledger.

Quotes, reservations, and bookings are separate. A quote never holds space. A reservation uses current allocation policy and holds space for five simulated minutes. Customer acceptance converts that hold into a booking.

## Requirements

- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- Node.js 20.19+ or 22.12+ and npm
- Running PostgreSQL and a database account that can create the application database; a test database creation privilege is needed for Django tests
- An OpenAI API key, or a Responses-API-compatible endpoint supporting function tools

## Setup

From this directory:

```sh
# Once, if this database does not already exist:
createdb --template=template0 freight_forwarder

# Preserve an existing .env, including a key you already supplied.
test -f .env || cp .env.example .env
```

Set `OPENAI_API_KEY` in the project-root `.env`. `DATABASE_URL` defaults to `postgresql:///freight_forwarder` (local peer authentication). The default agent model is `gpt-5.4` with `LLM_REASONING_EFFORT=low`; both are configurable. The native LangChain integration uses the Responses API with provider-side response storage disabled and encrypted reasoning preserved in local checkpoints. Optional `OPENAI_BASE_URL` must support that API. Set `LLM_REASONING_EFFORT=` empty if the selected model does not support reasoning effort. Do not commit the real `.env`.

```sh
make setup
make dev
```

`make setup` installs locked backend/frontend dependencies, applies migrations, and creates seed data only if no world exists. `make dev` starts the ASGI API, agent worker, and Vite frontend. Ctrl-C stops the processes it started. Stop old processes occupying ports 8000 or 5467 first.

- UI: http://127.0.0.1:5467/
- API documentation: http://127.0.0.1:8000/api/docs
- World snapshot: http://127.0.0.1:8000/api/state

For separate terminals, run these commands from the indicated directories:

```sh
# backend/
uv run uvicorn config.asgi:application --host 127.0.0.1 --port 8000
uv run python manage.py run_agents

# frontend/
npm run dev -- --port 5467 --strictPort
```

### Local Arize Phoenix tracing

Docker Engine and Docker Compose are required to run the local collector:

```sh
make phoenix-up
```

Open **http://localhost:6006**. Phoenix and its OTLP HTTP collector share port
6006; the gRPC collector is on 4317. Both bind only to localhost. Phoenix stores
traces in a persistent Docker volume under `/mnt/data` and disables Phoenix's own
telemetry. `make phoenix-down` stops the server but preserves trace data; do not
run `docker compose -f compose.phoenix.yml down --volumes` unless discarding it.

Set `PHOENIX_COLLECTOR_ENDPOINT` in the ignored root `.env` to
`http://127.0.0.1:6006/v1/traces` to enable tracing. Leave it empty (the
default) to disable export. Restart the agent worker or `make dev` after changing
the setting; the worker reads it at startup.

The worker instruments LangChain/LangGraph using Arize's maintained OpenInference
LangChain instrumentor and exports OTLP spans to Phoenix. Each inquiry and
orchestrator turn is grouped by the existing run-scoped agent-session ID; spans
include model calls, graph/runnable activity and session metadata. Phoenix is
local; OpenAI still receives the model requests.

Traces contain customer messages, model prompts/responses, tool inputs/results,
and internal allocation context. This is sensitive application data; keep the
collector local and do not expose its ports publicly. Tracing is best-effort if
Phoenix is stopped; start it before `make dev` to retain traces.

```sh
make phoenix-status
make phoenix-logs
make phoenix-down  # Stop Phoenix; keep its trace database.
make phoenix-up
```

### Phoenix MCP

Phoenix MCP is optional. OMP's project `.omp/mcp.json` is local configuration
and is not committed. Merge this server entry into that file to enable it:

```json
{
  "mcpServers": {
    "phoenix": {
      "type": "http",
      "url": "http://127.0.0.1:6006/mcp"
    }
  }
}
```

Start Phoenix, then run `/mcp reload` in OMP and verify with `/mcp list` or
`/mcp test phoenix`. The unauthenticated endpoint exposes Phoenix operations;
keep it bound to localhost. Phoenix MCP tools can read and modify local trace
data, so treat trace content and results as sensitive and untrusted.

## Operate the demo

Use the [operator runbook](docs/demo-runbook.md) for copy-paste requests and exact UI steps for all seven scenarios.

For the full architecture story, open the [11-slide implementation walkthrough](docs/implementation-walkthrough.html) or its [PDF version](docs/implementation-walkthrough.pdf). It explains the records, agents, tools, shared-state communication, and a worked enquiry without a tech-stack deep dive.

Use Chats to greet, ask questions, or paste shipment requirements. Include origin and destination, volume, pickup zone, readiness, and latest delivery when known. Missing endpoints are clarified; the system does not assume a lane from its seed data. Deadlines and acceptance of an actual reservation also go through chat.

Use Events for confirmed booking cancellation, updated collection evidence/costs, schedule updates, and manual time advancement. Those change facts, not agent decisions. Dashboard shows the enquiries, actual progress, and booked/reserved/available capacity.

The clock is manual. Five real minutes do not expire a reservation; advancing the shared simulation clock does. A quote's price validity is distinct from a reservation's expiry.

Starting scenarios:

- **Competing enquiries:** 24 m³ already booked; introduce A and B before either gets a hold. The first enquiry's collection estimate starts provisional so the operator can introduce competing evidence before a reservation.
- **Capacity recovery:** 25 + 3 m³ booked; submit a 4 m³ enquiry, then cancel the 3 m³ booking.
- **Booking confirmed:** historical commitments show that advancing past a converted hold's old expiry does not release booked capacity.
- **Collection delay:** two departures; update C1's warehouse arrival after cutoff and let the agents consider C2 against the customer's delivery deadline.

Every fixture includes several lane records. C1 is Singapore→Rotterdam example data; C3 is Mumbai→Dubai; C4 is Shanghai→Hamburg. Collection-delay adds alternate C2 on C1's lane. These are seeded service availability, not fixed prompt defaults or an exhaustive geography restriction in the schema. A request outside current departure data receives an honest unavailable result.

Reset restores the selected starting dataset, clears the current run, and invalidates old agent work. It never auto-plays a customer conversation. Model calls use your configured API account; the UI shows configuration and worker errors rather than falling back to scripted behavior.

## Checks

```sh
make test
make build
```

Domain tests exercise persistence and business invariants. They are not proof of live model behavior. Actual API/model/browser verification is recorded separately in `docs/verification.md` when performed.

To exercise the five scenarios through the running API and real model, use a separate terminal:

```sh
cd backend
uv run python scripts/live_scenarios.py --allow-reset
# Or select one scenario:
uv run python scripts/live_scenarios.py --case 4 --allow-reset
```

This explicitly resets the demo between cases and makes billed model calls. It never supplies agent answers or writes allocation policy on behalf of the model.

## Layout

- `backend/freight/`: freight models, transactional tools, API, seeding, and domain tests
- `backend/orchestration/`: native LangGraph agents, checkpoints, event dispatch, and worker status
- `backend/config/`, `backend/core/`: application setup and shared model/error conventions
- `frontend/`: existing React/TypeScript UI connected to the API and live updates
- `docs/implementation-contract.md`: API and tool contract
- `docs/decisions.md`: framework and business-boundary decisions
- `docs/`: agreed world, UI, and scenario planning artifacts

This is a single-operator localhost demo, not a public multi-tenant production service. Real carrier procurement, customs, payments, and authentication are out of scope. Jev is not used.
