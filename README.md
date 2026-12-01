# Browser Agent System

A standalone system with its own controllable browser — like the one Muse
uses — that you own and can host anywhere.

Give it a website and a job in the control panel. It opens a real Chromium
browser, carries out the steps, and reports back with page text and
screenshots.

## What's inside

| Part | File | What it does |
|---|---|---|
| Browser engine | `engine/agent.py` | Drives Chromium (Playwright). Runs step lists: goto, click, type, press, wait, scroll, screenshot, extract, reload, back. Writes `runs/<id>/log.json` + screenshots. |
| AI planner | `engine/planner.py` | Optional. Turns a plain-English goal into engine steps using any OpenAI-compatible model API. Needs your own `MODEL_API_KEY` (see `.env.example`). Without a key, the panel runs in visit-and-read mode. |
| Control panel | `server/app.py` + `server/static/index.html` | Web UI + API on port 8000. Start runs, watch status, view extracted text and screenshots. Standard library only. |
| Runs | `runs/` | One folder per run: `log.json`, screenshots. |

## Quick start (any machine)

```bash
python3 -m venv .venv
.venv/bin/pip install playwright
.venv/bin/playwright install chromium
cp .env.example .env        # optional: add MODEL_API_KEY to enable AI goals
./start.sh                  # panel on http://localhost:8000
```

Run a task without the panel:

```bash
.venv/bin/python engine/agent.py demo-task.json
```

## Verified

- Engine end-to-end test passed 2026-11-23: goto → wait → extract →
  screenshot all succeeded, panel API listed the run.
- Note: on the build machine, external websites were unreachable from
  Chromium because that sandbox forces traffic through a restricted
  egress proxy that rejects browser tunnels. On a normal server
  (Oracle / Hetzner / your own Mac) there is no such proxy and the
  engine connects directly. The engine also respects `HTTPS_PROXY`
  and `NO_PROXY` env vars when a proxy is legitimately configured.

## Safety shape

- The panel now has a **built-in login**: set `PANEL_USER` /
  `PANEL_PASSWORD` in `.env` (see `.env.example`) and every page and
  API call asks for them. The server prints a warning at startup
  when no password is set — never expose it publicly in that state.
  A reverse proxy password (Caddy `basic_auth`) or IP restriction is
  still a good second layer — see `DEPLOY.md`.
- The agent only does what a task tells it. Approvals for money,
  sending, and logins belong in the task design — a human stays in
  the loop for codes, CAPTCHAs and payments, exactly as planned.
