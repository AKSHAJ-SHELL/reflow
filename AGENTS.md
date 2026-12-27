# AGENTS.md: operating manual for coding agents

You are working on **reflow**, an open-source AI PCB design agent. The verifier is done; the harness is being built. The author hand-writes everything that can be *plausibly wrong*; you build plumbing that fails *loudly*.

## Read order (every session)

1. `PROGRESS.md`: last 3 entries and anything under **Blocked**
2. `docs/00-overview.md`: assumptions and non-negotiables
3. `TASKS.md`: pick **one** task you own (Owner = AGENT or AGENT→HUMAN)
4. `docs/04-contracts.md` and the docs for your task's stage
5. `docs/agents/`: workflow and rules below

## Golden rules

1. **Never touch OWNER=HUMAN code:** `reflow/rules/`, `reflow/harness/` core (loop, termination, feedback conversion), resolver validity logic (P-02), learn-mode selection (L-01), `fixtures/`, `expected.toml` files, `reflow/netlist.py`, `reflow/violation.py`. Not even a typo fix. Write it in PROGRESS.md instead.
2. **One task ID at a time.** Failing test first. Done = the task's acceptance test passes and `pytest -q` is green.
3. **Contracts are law.** Data crossing a stage boundary is a type from `reflow/contracts.py`. Changing one needs a `DECISIONS.md` proposal the human accepts.
4. **Never weaken a test.** Not a skip, not a looser assert, not a deleted fixture.
5. **The AI never picks a part number.** No code path may let model output become an MPN/LCSC id unless it came from the resolver or `Spec.named_parts`.
6. **Never hide a failed run.** Never claim "AI-designed" or "routed" without the verify + DRC report.
7. **Prompts live in `prompts/*.md`, config in `reflow.toml`/env.** No hardcoded model ids, keys or paths.
8. **Stuck after 3 attempts → stop.** Write it under **Blocked** in `PROGRESS.md`.
9. **Log every session** in `PROGRESS.md` (append-only).

## Manual

| File | Topic |
|---|---|
| [docs/agents/01-workflow.md](docs/agents/01-workflow.md) | One task at a time, failing test first |
| [docs/agents/02-definition-of-done.md](docs/agents/02-definition-of-done.md) | When a task is actually done |
| [docs/agents/03-coding-standards.md](docs/agents/03-coding-standards.md) | Style, prompts as files, config |
| [docs/agents/04-testing-rules.md](docs/agents/04-testing-rules.md) | Fixtures, never weaken a test |
| [docs/agents/05-hand-vs-agent-code.md](docs/agents/05-hand-vs-agent-code.md) | Who writes what, and why |
| [docs/agents/06-integrity.md](docs/agents/06-integrity.md) | Honesty rules for outputs and claims |
| [docs/agents/07-when-stuck.md](docs/agents/07-when-stuck.md) | Stop rules |
| [docs/agents/08-dependencies.md](docs/agents/08-dependencies.md) | Verify, license, pin |
| [docs/agents/09-handoff.md](docs/agents/09-handoff.md) | End-of-session handoff |

## publik API
- Base URL: https://publikhq.com/api/v1 (OpenAI Chat Completions, Responses, Anthropic Messages)
- Models: publik-fast, publik-balanced, publik-smart or a vendor/model name from GET /models; never a bare model name
- Sign in with publik: the publik module's gate runs at start-up, before the first screen; it also sends usage telemetry. The sign-in runs inside the app (embed_url), never in a browser
- Key: per-install `pk_` from POST /installs, stored at the publik credential path; env PUBLIK_API_KEY / PUBLIK_API_BASE_URL override
- App token: publik-app-token.txt (public by design, committed) or PUBLIK_APP_TOKEN
- 402: show error.message; Get a plan shows error.plan_embed_url (else error.embed_url) inside the app; error.top_up_url only for a command-line app or when neither is there
- Show use: GET /wallet used_percent or prepaid_remaining_percent, never money
- Never print or log a key
- Docs: https://publikhq.com/llms.txt, https://publikhq.com/developers, https://publikhq.com/skills/api.md
- In reflow: the module is `reflow/publik.py` (copy publik's page again to update it); the gate is `reflow.cli:run`, which `pyproject.toml` and `python -m reflow` start, and `reflow.tui.app.run` calls it too; nothing skips it but `reflow bug` and help text that argparse prints; `REFLOW_PROVIDER=publik` is `reflow/publik_model.py` (task Z-04). The app token is `reflow/publik-app-token.txt`, beside the module, and ships in the wheel as package data. reflow is a command-line app, so its sign-in opens the browser.
- Bug button (task Z-05, https://publikhq.com/skills/bug-button.md): `reflow/publik_report.py` holds what a report has and sends it, for `reflow bug`, the TUI form (`reflow/tui/report.py`) and the web pages (`web/src/publik-report.js` is publik's module, copied; it posts to `/publik-report` on the local server). Tests never send to publikhq.com: a report goes to people
