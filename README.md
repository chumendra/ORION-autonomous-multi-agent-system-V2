# ORION — Autonomous Research & Action Operator

[![CI](https://github.com/chumendra/ORION-autonomous-multi-agent-system-V2/actions/workflows/ci.yml/badge.svg)](https://github.com/chumendra/ORION-autonomous-multi-agent-system-V2/actions/workflows/ci.yml)

**Give ORION a goal, not a prompt.** ORION is an autonomous multi-agent research and action operator built on **Google ADK** and **Gemini 2.5 Flash** that plans a dependency-ordered research workflow, selects tools via Gemini function calling, verifies every observation with a Critic agent, recovers from failures through query reformulation or single-pass re-planning, and exports a cited Markdown brief, 3–7 step action plan, and downloadable JSON bundle over live Server-Sent Events (SSE).

- **Repository:** `https://github.com/chumendra/ORION-autonomous-multi-agent-system-V2.git`
- **Live Frontend URL:** `https://orionautonomousmultagentsystemv2.vercel.app/` (set Vercel **Root Directory** = `frontend` + `NEXT_PUBLIC_API_BASE_URL`)
- **Live API URL:** _Deploy `backend/` to Cloud Run (`asia-south1`) and set URL here_ (`/health`, `/docs`)

## Architecture

```
[Next.js Dashboard (WCAG 2.1 AA)]
   │ POST /api/runs {goal, chaos_mode}     ▲ SSE /api/runs/{id}/events
   ▼                                       │ (plan, thought, tool_call, observation, repair, final)
[FastAPI Gateway] ── 10-500 char validation (422) · rate limit (429) · CSP/CORS
   │
   ▼
[Google ADK Orchestrator] (InMemorySessionService + LlmAgent roles)
   ├── Planner     (Gemini 2.5 Flash, JSON <= 6 steps)
   ├── Executor    (Gemini 2.5 Flash function calling -> allowlisted tools)
   ├── Critic      (Gemini 2.5 Flash-Lite, binary pass/fail vs success_check)
   └── Synthesizer (Gemini 2.5 Flash, cited Markdown + action plan + artifacts)
   │
   ▼
[Tool Layer] web_search · fetch_url (SSRF guard) · extract_facts · calculator (AST)
             compare_table · create_action_plan · write_report · save_artifact
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the prompt-to-product trace table.

## Environment Variables

Copy `.env.example` to `.env` and fill in your values (never commit `.env`):

| Variable | Required | Description |
|---|---|---|
| `GEMINI_API_KEY` | Yes | Google AI Studio / Gemini API key |
| `ALLOWED_ORIGINS` | Yes | Comma-separated CORS origins (e.g. `http://localhost:3000`) |
| `RATE_LIMIT` | Yes | Per-IP `POST /api/runs` limit (default `5/minute`) |
| `GOOGLE_CLOUD_PROJECT` | No | GCP project ID for Cloud Run / Secret Manager |
| `ORION_MODEL` | No | Primary model (default `gemini-2.5-flash`) |
| `ORION_CRITIC_MODEL` | No | Critic model (default `gemini-2.5-flash-lite`) |
| `ARTIFACTS_DIR` | No | Output folder for downloads (default `./artifacts`) |
| `NEXT_PUBLIC_API_BASE_URL` | Frontend | Public API URL exposed to the browser |

## Quick Setup & Run

```bash
cp .env.example .env
# Add GEMINI_API_KEY in .env

# Backend (Python 3.12+)
cd backend && pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000

# Frontend (Node 20+)
cd frontend && npm install
npm run dev
```

## Verified Metrics & Dependencies

| Metric | Verified Value |
|---|---|
| Backend offline tests | `79 passed`, `94%` line coverage (`make test`) |
| Frontend offline tests | `5 passed` (3 files, `jest-axe` 0 violations, `110 kB` First Load JS) |
| Repo working tree size | `976 KB` (`du -sh --exclude=node_modules --exclude=.git .`) |
| Git object database | `242 KiB` (`git count-objects -vH`, single branch `main`) |

- **Dependency note:** `google-adk==2.16.0` is required by the Google ADK architecture mandate and pulls transitive telemetry/runtime packages (`opentelemetry-api`, `opentelemetry-sdk`, `graphviz`, `aiosqlite`, `authlib`).

## Testing (Offline, Zero API Key Required)

Run all backend unit/integration tests (79 tests, `FakeLLM` + `respx`) and frontend Vitest + `jest-axe` tests:

```bash
make test
```

Expected output:
- Backend: `79 passed` (`94%` total coverage; `>= 85%` across `tools/`, `security/`, and `agent/`), `ruff check app tests` clean.
- Frontend: `3 passed` test files (`5 passed` tests including `jest-axe` with 0 accessibility violations), `npx tsc --noEmit` clean.

## Demo Script (3 Minutes)

See [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md):
1. Click **Load Demo Goal: Firebase vs Supabase**, toggle **Chaos mode**, and click **Launch ORION**.
2. Watch the structured plan appear before execution, then live `thought` and `tool_call` cards stream in.
3. Observe the injected tool failure, Critic rejection, `Repair`, and recovery.
4. Inspect the cited Markdown brief, 5-step action plan, and download `.md` / `.json` artifacts.

## Deployment (Cloud Run + Vercel)

```bash
# Backend -> Cloud Run (asia-south1, non-root Dockerfile, max-instances 2)
gcloud secrets create GEMINI_API_KEY --data-file=-
gcloud run deploy orion-api --source backend --region asia-south1 \
  --allow-unauthenticated --set-secrets GEMINI_API_KEY=GEMINI_API_KEY:latest \
  --set-env-vars ALLOWED_ORIGINS=https://<frontend-domain> \
  --max-instances 2 --concurrency 10 --timeout 120
```

Frontend: import `frontend/` into Vercel, set `NEXT_PUBLIC_API_BASE_URL=<cloud-run-url>`, and deploy.

## Repository Size & Hygiene

- Single branch `main` only.
- Repo working tree (excluding `node_modules`, `.git`, `.next`): `< 1 MB` (`~780 KB`).
- Git object database (`git count-objects -vH`): `< 200 KB`.
