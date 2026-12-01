# Browser Agent System

A standalone system with its own controllable browser — like the one Muse
uses — that you own and can host anywhere.

Give it a website and a job in the control panel. It opens the Google
Chrome already installed on the machine, carries out the steps, and
reports back with page text, screenshots and downloaded files.

**v4:** the brain can now be **fully local and open-source** —
llama.cpp + a Qwen model running on the same machine
(`./setup-brain.sh`, `./brain.sh`): no account, no API key, no daily
limits, works offline. A cloud key (e.g. free-tier Gemini) remains an
option for speed. See `MAC-SETUP.md`.

**v3:** the panel is a clean chat-style page (ask at the top,
results as cards), the engine can **download pictures and files**
from pages, and the AI "brain" socket accepts any
OpenAI-compatible endpoint. With a brain connected, you type jobs in
plain words; without one, the agent visits, reads and screenshots.

## How the browser works (v2)

The engine drives **your installed Google Chrome** over the Chrome
DevTools Protocol (CDP), using only the Python standard library —
**nothing to download, no packages to install.**

v1 used Playwright, which downloads its own Chromium build. Those
builds refuse to run on older systems (on macOS 11 Big Sur they die
with a dyld "built for Mac OS X 13.5" error, and every pinned older
version failed the same way). The Chrome you already have installed
always runs on your machine, so v2 launches that Chrome with a
debugging port and drives it directly. It uses a dedicated profile
folder (`chrome-profile/`) so it never touches your everyday Chrome
profile or fights a window you already have open — sites will ask for
fresh logins inside the agent's profile, which is expected.

## What's inside

| Part | File | What it does |
|---|---|---|
| Browser engine | `engine/agent.py` | Drives the installed Chrome (CDP, stdlib only). Runs step lists: goto, click, type, press, wait, scroll, screenshot, download, extract, reload, back. Writes `runs/<id>/log.json` + screenshots + downloads. |
| AI planner | `engine/planner.py` | Optional. Turns a plain-English goal into engine steps using any OpenAI-compatible model API. Needs your own `MODEL_API_KEY` (see `.env.example`). Without a key, the panel runs in visit-and-read mode. |
| Control panel | `server/app.py` + `server/static/index.html` | Web UI + API on port 8000. Start runs, watch status, view extracted text and screenshots. Standard library only. |
| Runs | `runs/` | One folder per run: `log.json`, screenshots. |

## Quick start (any machine with Google Chrome installed)

```bash
python3 -m venv .venv
cp .env.example .env        # optional: add MODEL_API_KEY to enable AI goals
./start.sh                  # panel on http://localhost:8000
```

That's it — there is no install step. Set `CHROME_PATH` in `.env` only
if your Chrome lives somewhere unusual.

Run a task without the panel:

```bash
.venv/bin/python engine/agent.py demo-task.json
```

On a Mac, see `MAC-SETUP.md` for the exact paste-in steps.

## Verified

- v1 (Playwright) engine test passed 2026-11-23.
- v2 (CDP) engine test passed 2026-12-01: full step set — goto, type,
  click, press, scroll, extract, screenshot, back — against a local
  test page, driven through the installed-Chrome CDP path, and
  confirmed working on the owner's Mac the same day.
- v3 test passed 2026-12-01: download step (by element and by direct
  URL) saved byte-exact PNGs; new chat-style panel served a run
  end-to-end (status done, extract + screenshot over the panel API).
- Note: on the build machine, external websites were unreachable from
  the browser because that sandbox forces traffic through a restricted
  egress proxy. On a normal machine (your Mac, Oracle, Hetzner) there
  is no such proxy and the engine connects directly. The engine also
  respects `HTTPS_PROXY` and `NO_PROXY` env vars when a proxy is
  legitimately configured.

## Safety shape

- The panel has a **built-in login**: set `PANEL_USER` /
  `PANEL_PASSWORD` in `.env` (see `.env.example`) and every page and
  API call asks for them. The server prints a warning at startup
  when no password is set — never expose it publicly in that state.
  A reverse proxy password (Caddy `basic_auth`) or IP restriction is
  still a good second layer — see `DEPLOY.md`.
- The agent only does what a task tells it. Approvals for money,
  sending, and logins belong in the task design — a human stays in
  the loop for codes, CAPTCHAs and payments, exactly as planned.
