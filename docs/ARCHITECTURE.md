# ORION Architecture & Prompt-to-Product Trace

## High-Level Flow

```
[Next.js Dashboard (WCAG 2.1 AA)]
   | POST /api/runs {goal, chaos_mode}    ^ SSE /api/runs/{id}/events
   v                                       | (plan, thought, tool_call, observation, repair, final, error)
[FastAPI Gateway] -- validation (422) · rate limit (429) · security headers · CORS allowlist
   |
   v
[Google ADK Orchestrator] (InMemorySessionService + LlmAgent roles)
   |-- Planner Agent      (Gemini 2.5 Flash, JSON <= 6 steps)
   |-- Executor Agent     (Gemini 2.5 Flash function calling -> allowlisted tools)
   |-- Critic Agent       (Gemini 2.5 Flash-Lite, binary pass/fail vs success_check)
   '-- Synthesizer Agent  (Gemini 2.5 Flash, cited brief + action plan + artifacts)
   |
   v
[Sandboxed Tool Layer] -- Pydantic schemas · timeout wrapper · TTL cache · Chaos mode
   web_search · fetch_url (SSRF guard) · extract_facts · calculator (AST)
   compare_table · create_action_plan · write_report (HTML escape) · save_artifact (path-safe)
```

## Prompt-to-Product Trace

| Requirement | Implementation | Verification Test |
|---|---|---|
| Multi-step dependency plan (<=6 steps) | `backend/app/agent/planner.py` | `tests/integration/test_happy_path.py` |
| Gemini function calling tool choice | `backend/app/agent/executor.py` | `tests/integration/test_happy_path.py` |
| Critic reflection & query reformulation | `backend/app/agent/critic.py` | `tests/integration/test_self_correction.py` |
| Single re-plan on step failure | `backend/app/agent/orchestrator.py` | `tests/integration/test_replan.py` |
| Loop prevention & hard budgets | `backend/app/security/guardrails.py` | `tests/integration/test_loop_prevention.py`, `test_budget_exhaustion.py` |
| Prompt-injection & SSRF defense | `backend/app/security/sanitize.py`, `url_guard.py` | `tests/integration/test_prompt_injection.py`, `tests/unit/test_url_guard.py` |
| Cited brief + downloadable artifacts | `backend/app/tools/report.py`, `artifacts.py` | `tests/unit/test_report.py`, `tests/unit/test_artifacts_paths.py` |
| Streaming SSE & uniform error JSON | `backend/app/api/routes.py`, `main.py` | `tests/integration/test_api_sse.py` |
| Accessible Mission Control UI | `frontend/app/page.tsx`, `components/*.tsx` | `frontend/__tests__/ThoughtLog.a11y.test.tsx`, `keyboard-nav.test.tsx` |
