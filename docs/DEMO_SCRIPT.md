# ORION 3-Minute Judge Demo Script

1. **0:00 — Problem & Goal Intake**: Click **Load Demo Goal: Firebase vs Supabase** (or type a custom 10–500 char goal). Enable **Chaos mode** to inject one tool failure. Click **Launch ORION**.
2. **0:30 — Structured Plan & Live SSE**: Point out the ordered execution plan appearing before execution starts, followed by live `thought` and `tool_call` disclosure cards streaming in the `aria-live` log.
3. **1:15 — Self-Correction in Action**: Highlight the injected failure badge, the Critic's rejection reason, the `Repair (retry_with_reformulation)` badge, and subsequent success on retry.
4. **2:00 — Cited Brief & Action Plan**: Review the synthesized Markdown brief with source citations (and `[unverified]` markers for any gap), the 5-step action plan, and download `orion-report.md` and `orion-bundle.json`.
5. **2:30 — Quality, Security & Accessibility**: Run `make test`, show `du -sh` under 10 MB, and demonstrate keyboard-only navigation (`Tab`, `Enter` to expand tool details, `Escape` to collapse).
6. **2:50 — Efficiency Telemetry**: Point to the footer meters showing total tokens, cache hits, tool calls (`<= 14`), Gemini calls (`<= 20`), and end-to-end latency (`<= 90 s`).
