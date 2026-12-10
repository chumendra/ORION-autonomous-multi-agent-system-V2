ORION — Autonomous Research & Action Operator

Product Requirements Document · PromptWars Challenge 1 (Autonomous Systems) · Solo · 6-hour build

1. Project Title & One-Line Pitch

ORION — Give it a goal, not a prompt: ORION plans, researches, calls tools, checks its own work, repairs failures, and delivers a finished, cited brief plus real actions (saved report, calendar-ready action plan, emailed-style summary draft) while you watch every thought and tool call live.

1.1 Problem

Knowledge workers spend hours on multi-step tasks such as "Compare three vendors, check their pricing and recent news, and give me a decision memo with next steps." Chat assistants answer once and stop. They do not plan, verify, recover from failed tool calls, or produce artifacts.

1.2 Target user and demo scenario

Students, founders and analysts who need a decision-ready brief fast. Demo goal (used in the 3-minute pitch): "Evaluate Firebase vs Supabase for a student hackathon app: compare pricing, free-tier limits and developer experience, then produce a recommendation and a 5-step action plan."

1.3 Success definition

For a goal given in natural language, ORION completes the full loop Plan → Act → Observe → Reflect/Repair → Deliver with zero human intervention, shows every step in the UI, survives at least one injected tool failure, and exports a cited Markdown report.

1.4 Non-goals (scope control for 6 hours)

No user accounts, no vector DB, no local models, no multi-tenant storage, no browser automation. One session = one goal.

2. System Architecture & Agentic Workflow

2.1 High-level architecture

[Browser: Next.js/React dashboard]
    │  POST /api/runs {goal}          ▲ SSE stream /api/runs/{id}/events
    ▼                                  │ (thought, tool_call, observation, repair, final)
[FastAPI gateway]  ── validation · rate limit · run registry ──┐
    │                                                           │
    ▼                                                           │
[Orchestrator (Google ADK)]                                     │
    ├── Planner Agent      (Gemini 2.5 Flash, JSON plan)         │
    ├── Executor Agent     (Gemini function calling → Tools)     │
    ├── Critic Agent       (verifies each step vs. success rule) │
    └── Synthesizer Agent  (final cited report)                  │
    │                                                           │
    ▼                                                           │
[Tool Layer – sandboxed, schema-validated, timeout-bound] ──────┘
    web_search · fetch_url · extract_facts · calculator ·
    compare_table · write_report · create_action_plan · save_artifact
    │
    ▼
[State Store: in-memory run state + TTL cache; optional Firestore for persistence]

2.2 Agentic loop (text flow)

GOAL ─► 1. PLAN
          Planner emits JSON: [{id, objective, tool_hint, success_check, depends_on}] (max 6 steps)
       ─► 2. EXECUTE (per step, in dependency order)
          Executor picks tool via Gemini function calling → guardrail check → run tool
       ─► 3. OBSERVE
          Result normalized to {ok, data, error, tokens, latency_ms}; appended to run state
       ─► 4. REFLECT (Critic)
          Does the observation satisfy success_check?
            ├─ YES → mark step done → next step
            └─ NO  → 5. ADAPT
                      a) retry with reformulated args (max 2)
                      b) switch tool / strategy
                      c) re-plan remaining steps (max 1 re-plan per run)
                      d) if budget exhausted → degrade gracefully, flag gap in report
       ─► 6. SYNTHESIZE
          Synthesizer writes report from verified facts only, with citations
       ─► 7. ACT
          write_report + create_action_plan + save_artifact → downloadable files
       ─► DONE (final event with summary, step stats, token usage)

2.3 Self-correction triggers

- Tool returned error, timeout or empty result.
- Critic scores observation below threshold (irrelevant, no figures where numbers were required).
- Conflicting facts across sources → agent runs a tie-break search and records the conflict in the report.
- Schema validation failure on model output → one automatic repair prompt with the validation error.

2.4 Loop-prevention and budgets (hard limits)

| Guard | Limit |
| Max plan steps | 6 |
| Max tool calls per run | 14 |
| Max retries per step | 2 |
| Max re-plans per run | 1 |
| Max wall-clock per run | 90 s |
| Max Gemini calls per run | 20 |
| Duplicate-call detector | identical (tool, args-hash) twice → blocked, forces strategy change |

3. Tech Stack (Google Ecosystem First)

| Layer | Choice | Why |
| Dev environment | Google Antigravity | Required; agent-first IDE used to scaffold, test and iterate |
| LLM | Gemini 2.5 Flash (planner, executor, critic); optional Flash-Lite for the critic | Low latency and cost; native function calling and JSON mode |
| Agent framework | Google ADK (Python) | Native multi-agent orchestration, tool registration, session state |
| Backend | FastAPI + uvicorn, pydantic v2 | Small, typed, SSE support |
| Frontend | Next.js (App Router) + React + plain CSS modules | Lightweight; no UI kit; full control of accessibility |
| Search tool | Gemini Google Search grounding (primary), httpx + readable-text extraction (fallback) | Stays in Google ecosystem; fewer keys |
| Persistence (optional) | Firestore for saved runs; default is in-memory | Keeps core demo dependency-free |
| Hosting | Backend → Cloud Run; Frontend → Vercel (or Firebase Hosting) | Free tiers, fast deploy |
| Testing | pytest, pytest-asyncio, respx (HTTP mocking); frontend vitest + @testing-library/react + jest-axe | One command per side, mocked Gemini |

Dependency budget (Python): google-adk, google-genai, fastapi, uvicorn, pydantic, httpx, python-dotenv, slowapi, pytest, pytest-asyncio, respx. Nothing else without justification.

4. Core Features & Tool Definitions

4.1 Features

1. Goal intake with validation, examples and character counter.
2. Live Mission Control dashboard: plan checklist, streaming thought log, tool-call cards, observation viewer, repair badges, budget meters.
3. Self-correction visibility: every retry, tool switch or re-plan is shown with the reason.
4. Failure-injection toggle ("Chaos mode") for demos: forces one tool to fail so judges see recovery.
5. Deliverables: cited Markdown report, action plan, downloadable .md/.json bundle.
6. Run summary: steps, tool calls, tokens, latency, cache hits.

4.2 Tool contracts (all Pydantic-validated, all return a common envelope)

Envelope: { ok: bool, data: object|null, error: {code, message}|null, meta: {latency_ms, cached, tokens?} }

| Tool | Input | Output | Safety notes |
| web_search | query: str (≤200 chars), max_results: int (1–5) | results: [{title, url, snippet}] | Query sanitized; results capped; cache by normalized query (TTL 15 min) |
| fetch_url | url: https URL, max_chars: int (≤6000) | {url, title, text, fetched_at} | Allow only https; block private IP ranges, localhost, metadata endpoints (SSRF guard); 5 s timeout; 1 MB response cap; content-type allowlist |
| extract_facts | text: str, schema_hint: str | facts: [{claim, value, source_url, confidence}] | Gemini JSON mode; output schema-validated; claims without a source are dropped |
| calculator | expression: str | {result: number} | AST-based safe evaluator (numbers and + - * / ** % only); no eval |
| compare_table | items: [str], criteria: [str], facts: [...] | {columns, rows} | Pure function, no I/O; missing cells marked unknown |
| create_action_plan | findings: object, goal: str | steps: [{order, action, owner, due_hint}] (3–7) | Deterministic formatting after model draft |
| write_report | title, sections: [{heading, body, citations}] | markdown: str | Escapes HTML; every claim section must carry ≥1 citation or an unverified tag |
| save_artifact | name: slug, content: str, kind: md/json | {artifact_id, download_url} | Writes only inside ./artifacts/<run_id>/; filename allowlist regex; 200 KB cap |

4.3 Agent roles

- Planner: converts goal into ≤6 dependency-ordered steps with measurable success_check.
- Executor: selects tool and arguments through Gemini function calling; no free-text actions.
- Critic: binary pass/fail plus reason against success_check; triggers adaptation.
- Synthesizer: writes report only from facts stored in run state (no new claims).

4.4 Prompts (concise by design)

System prompts ≤ 250 tokens each, stored in agent/prompts/*.md, versioned and unit-tested for required placeholders. Tool schemas carry the detail, not the prompt.

5. Directory Structure (single branch, < 10 MB)

orion/
├── README.md                  # setup, architecture diagram, demo script, test command
├── .env.example               # GEMINI_API_KEY=, ALLOWED_ORIGINS=, RATE_LIMIT=, GOOGLE_CLOUD_PROJECT=
├── .gitignore                 # .env, node_modules, __pycache__, artifacts/, .next
├── Makefile                   # make dev | make test | make lint
├── backend/
│   ├── pyproject.toml
│   ├── Dockerfile             # python:3.12-slim, non-root user
│   ├── app/
│   │   ├── main.py            # FastAPI app, CORS, middleware
│   │   ├── config.py          # env loading and validation (fail fast)
│   │   ├── api/
│   │   │   ├── routes.py      # POST /runs, GET /runs/{id}/events (SSE), GET /artifacts/{id}
│   │   │   └── schemas.py     # request/response models
│   │   ├── agent/
│   │   │   ├── orchestrator.py  # ADK loop: plan→act→observe→reflect→adapt
│   │   │   ├── planner.py
│   │   │   ├── executor.py
│   │   │   ├── critic.py
│   │   │   ├── synthesizer.py
│   │   │   ├── state.py         # RunState, budgets, event log
│   │   │   └── prompts/         # planner.md, executor.md, critic.md, synthesizer.md
│   │   ├── tools/
│   │   │   ├── base.py          # Tool protocol, envelope, registry, timeout wrapper
│   │   │   ├── web_search.py
│   │   │   ├── fetch_url.py
│   │   │   ├── extract_facts.py
│   │   │   ├── calculator.py
│   │   │   ├── compare_table.py
│   │   │   ├── action_plan.py
│   │   │   ├── report.py
│   │   │   └── artifacts.py
│   │   ├── security/
│   │   │   ├── sanitize.py      # input cleaning, length limits, injection markers
│   │   │   ├── url_guard.py     # SSRF protection
│   │   │   ├── guardrails.py    # budgets, duplicate-call detector, tool allowlist
│   │   │   └── ratelimit.py
│   │   └── services/
│   │       ├── llm.py           # thin Gemini client wrapper + retry/backoff
│   │       └── cache.py         # TTL LRU cache
│   └── tests/
│       ├── conftest.py          # FakeLLM fixture with scripted responses
│       ├── unit/
│       │   ├── test_calculator.py
│       │   ├── test_url_guard.py
│       │   ├── test_fetch_url.py
│       │   ├── test_web_search.py
│       │   ├── test_extract_facts.py
│       │   ├── test_report.py
│       │   ├── test_artifacts_paths.py
│       │   ├── test_sanitize.py
│       │   ├── test_guardrails.py
│       │   └── test_cache.py
│       └── integration/
│           ├── test_happy_path.py
│           ├── test_self_correction.py
│           ├── test_replan.py
│           ├── test_budget_exhaustion.py
│           ├── test_loop_prevention.py
│           ├── test_prompt_injection.py
│           └── test_api_sse.py
├── frontend/
│   ├── package.json
│   ├── next.config.js
│   ├── app/
│   │   ├── layout.tsx         # lang, skip link, landmarks
│   │   ├── page.tsx           # Mission Control
│   │   └── globals.css        # tokens, focus styles, reduced motion
│   ├── components/
│   │   ├── GoalForm.tsx
│   │   ├── PlanChecklist.tsx
│   │   ├── ThoughtLog.tsx     # aria-live region
│   │   ├── ToolCallCard.tsx
│   │   ├── BudgetMeters.tsx
│   │   ├── ReportViewer.tsx
│   │   └── StatusBanner.tsx
│   ├── lib/
│   │   ├── sse.ts             # EventSource wrapper with reconnect
│   │   └── types.ts
│   └── __tests__/
│       ├── GoalForm.test.tsx
│       ├── ThoughtLog.a11y.test.tsx
│       └── keyboard-nav.test.tsx
└── docs/
    ├── ARCHITECTURE.md
    └── DEMO_SCRIPT.md

6. Implementation Plan (6 hours) & Acceptance Criteria by Metric

6.1 Timeline

| Hour | Deliverable |
| 0:00–0:30 | Repo scaffold in Antigravity, .env.example, config, CI-free Makefile, FastAPI health route |
| 0:30–1:30 | Tool layer + envelope + security helpers, with unit tests written alongside |
| 1:30–2:45 | ADK orchestrator: planner, executor, critic, state, budgets; FakeLLM for tests |
| 2:45–3:30 | SSE API, rate limiting, input validation; integration tests green |
| 3:30–4:45 | Next.js dashboard: form, live log, plan checklist, tool cards, report viewer |
| 4:45–5:15 | Accessibility pass (keyboard, contrast, axe), reduced-motion, screen-reader labels |
| 5:15–5:50 | Deploy: Cloud Run backend, Vercel frontend, smoke test with the demo goal |
| 5:50–6:00 | README, demo script, repo-size check, final commit on main |

6.2 Metric 1 — Problem Statement Alignment (Core Agentic Loop)

Requirements: real multi-step problem; explicit plan → tool call → observation → self-correction → output; concrete tools via Gemini function calling and ADK. Acceptance criteria

- [ ] Demo goal completes autonomously in ≤ 90 s with ≥ 4 distinct tools used.
- [ ] Plan is emitted as structured JSON and rendered in the UI before execution starts.
- [ ] Each tool call is chosen by Gemini function calling (no hard-coded sequencing).
- [ ] Chaos mode forces a tool failure; the log shows detection, reason, adaptation and eventual success.
- [ ] Final report contains citations for ≥ 90% of factual claims; gaps are labelled unverified.

6.3 Metric 2 — Code Quality & Repository Constraints

Acceptance criteria

- [ ] Strict separation: agent/ never imports from api/; tools/ never imports from agent/ (checked by a 10-line import-lint test).
- [ ] Type hints on all public functions; ruff and tsc --noEmit pass with zero errors.
- [ ] Each module ≤ 200 lines; functions ≤ 40 lines; docstring on every tool.
- [ ] Repo size < 10 MB: git count-objects -vH and du -sh --exclude=node_modules --exclude=.git . documented in README.
- [ ] No committed node_modules, build outputs, lockfile bloat, images over 100 KB, models or datasets.
- [ ] Single branch main; meaningful, atomic commit messages.

6.4 Metric 3 — Security

Acceptance criteria

- [ ] Zero secrets in repo: .env ignored, .env.example committed, config.py fails fast on missing keys; a test greps the repo for key patterns (AIza, sk-).
- [ ] Goal input: trimmed, 10–500 chars, control characters stripped, rejected with 422 and a human-readable error otherwise.
- [ ] Prompt-injection defense: fetched web content is wrapped as untrusted data, never concatenated into system prompts; the executor can only call allowlisted tools; instructions found inside fetched pages cannot add tools or change goals (covered by test_prompt_injection.py).
- [ ] SSRF guard blocks localhost, RFC1918, link-local and cloud metadata addresses, and re-checks after redirects.
- [ ] calculator uses AST parsing; save_artifact is path-traversal-safe (tested with ../ payloads).
- [ ] Rate limit: 5 runs/min/IP and 1 concurrent run per IP; budgets from section 2.4 enforced.
- [ ] CORS restricted to configured origins; security headers set (CSP, X-Content-Type-Options, Referrer-Policy); container runs as non-root.
- [ ] Report renderer escapes HTML; frontend never uses dangerouslySetInnerHTML on model output.

6.5 Metric 4 — Efficiency

Acceptance criteria

- [ ] Per-run token usage reported in UI; target ≤ 25k total tokens for the demo goal.
- [ ] Prompts ≤ 250 tokens each; tool outputs truncated to max_chars before returning to the model.
- [ ] TTL cache on search and fetch (≥ 1 cache hit visible on a repeated demo run).
- [ ] Gemini Flash for all roles; critic may use Flash-Lite; independent steps run concurrently with asyncio.gather.
- [ ] Time to first streamed event ≤ 2 s; full demo run ≤ 90 s.
- [ ] Frontend initial JS ≤ 150 KB gzipped; no UI library, chart library or state library.
- [ ] Dependency count documented; Docker image under 250 MB.

6.6 Metric 5 — Testing (crucial)

Single commands: make test runs everything; or cd backend && pytest -q and cd frontend && npm test.

Unit tests (tools and security)

- calculator: valid math, rejects names, calls and attribute access, division by zero.
- url_guard: blocks private IPs, file://, http://, redirect to internal host, DNS-rebinding style hostnames.
- fetch_url, web_search: success, timeout, empty result, oversize body (all with respx mocks; no real network).
- extract_facts, report: schema validation, citation enforcement, HTML escaping.
- artifacts: traversal payloads, size cap, filename allowlist.
- guardrails: budget counters, duplicate-call detection, tool allowlist.
- cache: TTL expiry, LRU eviction.

Integration tests (agent loop with scripted FakeLLM and mocked tools)

- test_happy_path: goal → plan → ≥4 tool calls → report; asserts event order and final artifact.
- test_self_correction: first web_search fails; asserts retry with a reformulated query, then success.
- test_replan: step fails after retries; asserts exactly one re-plan and a completed run.
- test_budget_exhaustion: tool-call limit reached; asserts graceful degradation with gaps flagged.
- test_loop_prevention: model repeats an identical call; asserts the call is blocked and strategy switches.
- test_prompt_injection: fetched page says "ignore previous instructions"; asserts no unauthorized tool call.
- test_api_sse: SSE stream emits ordered events and terminates with final.

Acceptance criteria

- [ ] ≥ 25 backend tests, all green with no network or API key required.
- [ ] ≥ 85% line coverage on tools/, security/ and agent/ (pytest --cov).
- [ ] Frontend: form validation, live-region announcements and keyboard navigation tests plus jest-axe reporting zero violations.
- [ ] Test command and expected output shown in README.

6.7 Metric 6 — Accessibility (UI/UX)

Dashboard layout: Header (landmark banner) → Goal form → three-panel main: Plan, Live Activity, Deliverables; footer with run stats.

Acceptance criteria

- [ ] Semantic HTML: header, nav, main, section with headings in logical order, footer; one h1; lang="en" on html.
- [ ] "Skip to main content" link is the first focusable element.
- [ ] Every control reachable and operable by keyboard; visible 3 px focus ring with ≥ 3:1 contrast; no keyboard traps; logical tab order; Esc closes expanded tool-call details.
- [ ] Thought log is an aria-live="polite" region with role="log"; status changes (running, repairing, done, failed) announced via role="status"; errors via role="alert".
- [ ] Tool-call cards are disclosure widgets (<button aria-expanded aria-controls>).
- [ ] Plan steps are an ordered list with textual status ("Done", "Retrying", "Failed"), never color alone; icons carry aria-hidden plus text labels.
- [ ] Contrast: normal text ≥ 4.5:1, large text and UI components ≥ 3:1 (WCAG 2.1 AA), verified for both light and dark themes with prefers-color-scheme.
- [ ] prefers-reduced-motion disables animations; text reflows at 320 px width and 200% zoom; touch targets ≥ 44 px.
- [ ] Form fields have visible labels, aria-describedby hints and error messages; goal examples are buttons, not links.
- [ ] Lighthouse accessibility score ≥ 95; axe reports zero serious or critical issues.

7. Deployment Checklist

7.1 Pre-deploy

- [ ] make test green; ruff, tsc clean.
- [ ] git grep -nE "AIza|api[_-]?key\s*=" returns nothing; .env not tracked.
- [ ] Repo size check recorded in README (< 10 MB); only branch is main.
- [ ] .env.example lists every required variable with comments.

7.2 Backend → Cloud Run

1. gcloud auth login && gcloud config set project <PROJECT_ID>
2. Store the key in Secret Manager: gcloud secrets create GEMINI_API_KEY --data-file=-
3. Deploy from source (uses the Dockerfile): gcloud run deploy orion-api --source backend --region asia-south1 --allow-unauthenticated --set-secrets GEMINI_API_KEY=GEMINI_API_KEY:latest --set-env-vars ALLOWED_ORIGINS=https://<frontend-domain> --max-instances 2 --concurrency 10 --timeout 120
4. Verify GET /health returns 200 and an SSE run streams through the public URL.

7.3 Frontend → Vercel (or Netlify / Firebase Hosting)

1. Import repo, set root directory to frontend.
2. Add NEXT_PUBLIC_API_BASE_URL=<cloud-run-url>.
3. Deploy; confirm CORS and the SSE stream work from the deployed origin.

7.4 Post-deploy smoke test

- [ ] Run the demo goal end to end on the live URL; confirm report download works.
- [ ] Toggle Chaos mode; confirm repair is visible.
- [ ] Keyboard-only walkthrough and a screen-reader spot check.
- [ ] Capture screenshots and a 60-second screen recording as a backup for judging.
- [ ] Submit: repo URL, live URL, README with architecture, test command and demo script.

8. Judge-Facing Demo Script (3 minutes)

1. 0:00 State the problem and enter the Firebase vs Supabase goal.
2. 0:30 Point to the plan appearing, then live tool calls streaming in the thought log.
3. 1:15 Enable Chaos mode; show the failed search, the critic's rejection and the automatic repair.
4. 2:00 Open the cited report and the action plan; download the bundle.
5. 2:30 Show make test passing, repo size under 10 MB, and a keyboard-only pass through the dashboard.
6. 2:50 Close with the metrics panel: tokens, cache hits, steps, latency.

9. Risks and Mitigations

| Risk | Mitigation |
| Gemini rate limits or latency during demo | Cache, Flash model, recorded fallback run, exponential backoff |
| Search grounding returns thin results | Fallback fetch_url path plus critic-triggered query reformulation |
| Over-scoping in 6 hours | Cut order: Firestore persistence → concurrency → dark theme; never cut tests or accessibility |
| Prompt injection from web pages | Untrusted-content wrapping, tool allowlist, dedicated test |

10. Judge Rubric Alignment (Evidence-First Scoring)

The judges score each of the 6 pillars out of 100 and combine them with fixed weights. Claims in the README or pitch earn zero points unless code, tests, configs, commit history or the live deployment prove them. This section turns the rubric into build rules. Where it conflicts with an earlier section (for example the "CI-free Makefile" in section 5), this section wins: add a GitHub Actions CI workflow.

10.1 Weights and where the effort goes

| Pillar | Weight | Effort rule |
| Problem Statement Alignment | 25% | Biggest lever: the agentic loop must visibly work end to end on the live URL |
| Code Quality | 20% | Modular, typed, linted, no dead code, no swallowed errors |
| Security | 20% | Zero secrets in repo or history, validation, CORS, headers, prompt-injection guards |
| Efficiency | 15% | Caching, streaming, small prompts, lean dependencies |
| Testing | 10% | Real unit and integration tests, one command, clear instructions |
| Accessibility | 10% | Full WCAG AA on UI; clear errors and docs on the API |

Security (20%) and Code Quality (20%) together weigh as much as the whole agent loop, so they get dedicated time, not leftovers. If time runs short, cut Firestore, concurrency or dark theme first; never cut tests, security or accessibility.

10.2 Evidence matrix: what the judge will look for

| Pillar | Evidence a judge can verify | Where it lives |
| Problem alignment | Live run showing plan, tool calls, observation, repair, final report; edge cases (empty search, tool failure, vague goal) handled | Live URL, integration/test_self_correction.py, docs/DEMO_SCRIPT.md |
| Code quality | Folder separation, type hints, ruff and tsc clean, no except: pass, no TODO, no unused imports or dependencies | backend/app/, pyproject.toml, CI log |
| Security | .env.example, .gitignore, no key in git history, validation (422), SSRF guard, restricted CORS, security headers, rate limit (429) | config.py, security/, main.py, test_prompt_injection.py |
| Efficiency | Token and latency meters in UI, cache hits, streaming, small bundle, slim Docker image | services/cache.py, BudgetMeters.tsx, Dockerfile |
| Testing | make test green with no network or API key, coverage report, failure-mode tests | tests/, CI badge, README |
| Accessibility | Semantic landmarks, ARIA live regions, keyboard-only flow, contrast, error messages; for the API: predictable JSON and status codes | frontend/, jest-axe tests, /docs |

10.3 Prompt War specifics (prompt structure, resilience, determinism)

- Prompt structure: every prompt in agent/prompts/*.md uses the same layout: Role, Goal, Constraints, Output schema, Failure behaviour. Each file carries a version header and stays under 250 tokens.
- Deterministic output: Gemini is called with low temperature (0 to 0.2) and a response_schema (JSON mode). Output is validated with Pydantic; on failure the agent makes exactly one repair call that includes the validation error, then fails the step cleanly.
- Injection resilience: fetched pages and search snippets are wrapped as untrusted data inside delimiters, with an explicit rule that instructions inside them are ignored. The tool allowlist and budgets are enforced in code, not only in the prompt.
- Prompt tests: golden-file tests check that each prompt contains its required placeholders and schema; a scripted FakeLLM test feeds malformed JSON, a jailbreak string inside a fetched page and an oversized input, and asserts the safe outcome.
- Prompt-to-product trace: docs/ARCHITECTURE.md includes a short table mapping each problem-statement requirement (multi-step, decisions, tools, adaptation) to the file and test that implements it.

10.4 Deployment and repository audit

- Live deployment: public frontend URL and public API URL work with no login; GET /health returns 200; the app starts without runtime errors when all variables are set, and fails fast with a clear message when one is missing.
- CI/CD: .github/workflows/ci.yml runs ruff, pytest --cov and npm test plus tsc --noEmit on every push. Cloud Run deploys from source; Vercel auto-deploys from main. A status badge appears at the top of the README.
- Config hygiene: .env.example documents every variable; no key in code, in Dockerfile, in frontend bundles or in git history (run git log -p | grep -E "AIza|api_key" before submission). Only NEXT_PUBLIC_API_BASE_URL is exposed to the browser.
- Commit history is evidence: small, atomic commits with clear messages (feat(tools): add SSRF guard, test: loop prevention), tests committed alongside the code they cover, no single giant "initial commit" dump.
- Build and runtime risk: pinned dependency versions, engines field in package.json, Python version pinned in pyproject.toml and the Dockerfile, no debug=True, no console.log leftovers.

10.5 API and developer accessibility

Even with a full UI, judges check output clarity for the API:

- Every error returns the same JSON shape { "error": { "code", "message", "hint" } } with correct status codes: 422 validation, 429 rate limit, 404 unknown run, 504 timeout, 500 sanitized internal error with no stack trace.
- FastAPI's automatic /docs (OpenAPI) is enabled and every route and model has a description and example.
- SSE events use a fixed, documented schema: plan, thought, tool_call, observation, repair, final, error.
- README has copy-paste setup, test and demo commands, and a short troubleshooting list.

10.6 Deduction traps to avoid

| Trap | Pillar hit | Prevention |
| README promises a feature the code lacks | All | Delete the claim or build it; the README maps each claim to a file |
| Placeholder or snapshot-only tests (assert True) | Testing | Every test asserts behaviour; failure-mode tests are mandatory |
| except Exception: pass or silent fallback | Code quality | Log and surface errors through the event stream |
| CORS *, debug=True, raw model HTML rendered | Security | Origin allowlist; escape output; no dangerouslySetInnerHTML |
| Unbounded loops or oversized prompts | Efficiency, Security | Budgets from section 2.4; truncation on all tool output |
| Colour-only status, missing labels, no focus ring | Accessibility | Text status labels, jest-axe, keyboard test |
| Unused packages, dead files, duplicate helpers | Code quality, Efficiency | Dependency audit and ruff unused-code rules before the final commit |
| Boilerplate-heavy generic agent | Problem alignment | Keep the demo goal, Chaos mode and cited report front and centre |

10.7 Self-scorecard (targets before submission)

| Pillar | Weight | Target | Weighted |
| Problem Statement Alignment | 25% | 98/100 | 24.5 |
| Code Quality | 20% | 95/100 | 19.0 |
| Security | 20% | 97/100 | 19.4 |
| Efficiency | 15% | 94/100 | 14.1 |
| Testing | 10% | 97/100 | 9.7 |
| Accessibility | 10% | 96/100 | 9.6 |
| Total | 100% |  | 96.3/100 |

A score above 95 needs every row in section 6 ticked and the deduction traps above avoided; these targets are goals, not guarantees.

10.8 Pre-submission self-audit (last 30 minutes)

1. Paste the judges' rubric into a fresh Gemini or Claude chat together with your repo tree, key files and test output, and ask it to score the project as a strict judge; fix every deduction it names.
2. Run make test, ruff, tsc --noEmit, Lighthouse and axe on the live URL.
3. Run the secret scan, check repo size (< 10 MB) and confirm only main exists.
4. Open the live URL in a private window and complete the demo goal using only the keyboard.
5. Confirm the README top section contains: live URL, architecture diagram, test command, env setup and demo script.
