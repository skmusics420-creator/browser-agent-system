# Browser Agent System — Master Guide

*Your own AI browser worker. It lives on your Mac, drives your Chrome,
and takes jobs in plain words. Yours outright: no subscription, no
account watching over it, nothing to rent.*

Repo: https://github.com/skmusics420-creator/browser-agent-system
Runs at: http://localhost:8000 (the panel, on your Mac only)

---

## 1. What it is, in plain words

You type a website and a job in your own words — *"go to this page and
save the main picture"* — and the system opens the site in Chrome by
itself, does the job, and brings back the result as cards: what it read,
screenshots it took, files it downloaded. Like a small robot secretary
for the web, except you own the robot.

## 2. The three parts

| Part | What it is | Where it lives |
|---|---|---|
| **The Panel** (the face) | The chat-style page you type into and read results from | `server/` — runs at http://localhost:8000 |
| **The Engine** (the hands) | The program that actually drives Chrome: opens pages, clicks, types, scrolls, screenshots, downloads | `engine/agent.py` |
| **The Brain** (the mind) | The AI that turns your words into the engine's step-by-step plan | `engine/planner.py` + your chosen brain (below) |

The engine talks to **your real installed Google Chrome** over the
Chrome DevTools Protocol (CDP) — the same control channel Chrome
itself offers for automation. It does **not** use Playwright and
downloads **no browser of its own** (that was v1's design, and it is
why v1 failed on your Mac — see §10).

The Chrome it drives uses a **dedicated profile** (the
`chrome-profile/` folder), separate from your everyday Chrome. Any
site you log into *inside that profile* stays logged in for the agent.
First-time logins, passwords, codes and CAPTCHAs are always yours to
do by hand — by design.

## 3. How one job flows

1. You type a **website** and a **job** in the panel and press Run.
2. If the **brain is ON**, the planner sends your words to the brain,
   which replies with a step plan (a JSON list — one planning call per
   job).
3. If the **brain is OFF**, the system uses a fixed plan instead:
   open the page → read it → screenshot it.
4. The engine starts Chrome, carries out the steps one by one, and
   records everything.
5. The panel shows a **result card**: status, the page text it read,
   every screenshot, and every downloaded file with its size.
6. Everything is also saved on disk under `runs/<run-id>/` — a full
   log plus the screenshots and downloads — so results survive after
   the panel closes.

## 4. What the engine can do (its step vocabulary)

| Step | What it does |
|---|---|
| `goto` | Open a web address |
| `click` | Click a button/link — by page selector **or by its visible text** |
| `type` | Type text into a field |
| `press` | Press a key (Enter, Tab, Escape, …) |
| `wait` | Pause, or wait until something appears on the page |
| `scroll` | Scroll the page |
| `extract` | Read the page: title, address and full visible text |
| `screenshot` | Take a picture of the page |
| `download` | Save a picture or file from the page (by pointing at it, or by direct address) |
| `back` / `reload` | Browser back button / refresh |

The brain composes these steps into plans. Anything outside this
vocabulary — paying, logging in for the first time, solving a
CAPTCHA — the system will not do; it stops and the run shows where.

## 5. The brain — two options

### Option A (default, recommended): the local brain
- **What:** Qwen2.5-3B-Instruct, an open-source model, running on your
  Mac via **llama.cpp** (the standard open-source model engine,
  installed through your conda/miniforge into its own environment
  called `agent-brain`).
- **Cost:** $0, forever. **Accounts/keys:** none. **Limits:** none.
  **Privacy:** total — it listens only on your own machine
  (`127.0.0.1:8090`) and works with the internet unplugged.
- **Size:** the model file is about 2 GB, downloaded once, the first
  time you start the brain.
- **Trade-off (honest):** it thinks slower and is less sharp than a
  giant cloud model. A job can take a minute to plan. Simple, clear
  jobs suit it best.
- **Why not Ollama?** The popular one-click local-AI tool now requires
  macOS 14; your Air runs macOS 11.7 (Big Sur), so llama.cpp via conda
  is the route that fits your machine.

### Option B: a cloud brain (Google Gemini)
- Faster and smarter. In `.env`, comment out the Option A lines and
  uncomment the Option B lines, pasting **your own** free-tier key
  from https://aistudio.google.com.
- The catch you spotted yourself: it is a **freemium tier with daily
  limits** (recent tests show the free Flash allowance down to roughly
  20 requests/day), and free-tier prompts may be used by Google to
  improve its models outside the EEA.
- Any other OpenAI-compatible provider works the same way — the brain
  socket is standard, nothing is locked to Google.

**Why Muse's own brain can't be plugged in:** no AI's abilities come
as a key file that can be copied out. A cloud key is a personal
account; Muse's access belongs to Muse's service. That is why the
system takes either a local model (Option A) or a key in your name
(Option B).

## 6. Commands cheat sheet

**One-time setup**
```bash
cd ~/Desktop/browser-agent-system
git pull                 # get the latest version
./setup-brain.sh         # install the local brain (one time)
cp .env.example .env     # create your settings file
```

**Every time you use it** (brain first, panel second)
```bash
./brain.sh               # start the local brain
./start.sh               # start the panel — leave this window open
```
Then open **http://localhost:8000** in the browser.

**Stopping**
- Panel: `Ctrl+C` in its Terminal window.
- Brain: `./brain.sh stop`

**Updating later**
```bash
git pull
```
then restart brain and panel.

## 7. Settings (`.env`)

| Line | Meaning |
|---|---|
| `MODEL_API_BASE` | Where the brain lives. `http://127.0.0.1:8090/v1` = the local brain on your Mac |
| `MODEL_NAME` | Which model plans your jobs (`qwen2.5-3b` locally) |
| `MODEL_API_KEY` | Cloud key — **leave empty for the local brain** |
| `PORT` | Panel port (8000) |
| `PANEL_USER` / `PANEL_PASSWORD` | Panel login. Set a real password before the panel is ever reachable beyond your own machine |

## 8. Files and folders

| Path | What it is |
|---|---|
| `server/app.py` | The panel server and its API |
| `server/static/index.html` | The panel page you see (chat-style, light, AI-Studio-like) |
| `engine/agent.py` | The engine — drives Chrome over CDP, stdlib-only WebSocket client, zero pip packages |
| `engine/planner.py` | The brain socket — turns your words into steps via any OpenAI-compatible model, local or cloud |
| `setup-brain.sh` | One-time local-brain installer (conda env + run check) |
| `brain.sh` | Starts/stops the local brain |
| `start.sh` | Starts the panel |
| `.env` / `.env.example` | Your settings / the template |
| `runs/<run-id>/` | Every job's log, screenshots and downloads |
| `chrome-profile/` | The agent's own Chrome profile (its logins live here) |
| `MAC-SETUP.md` | The short Mac setup card |
| `DEPLOY.md` | Notes for running it on a server instead of the Mac |

## 9. Honest limits

- **The local brain is a small brain.** It plans simple jobs well. Long,
  tricky, multi-site jobs may need your words split into smaller jobs,
  or the cloud brain.
- **Speed.** Local planning can take up to a minute. The browsing
  itself is normal Chrome speed.
- **One job at a time.** Runs queue in order; the brain serves one
  plan at a time.
- **It cannot create pictures or videos, or build websites — yet.**
  Those are separate skills that plug into the same design (each needs
  its own engine: an image model, a code-writing loop). Downloading
  pictures and files from pages **is** built in.
- **Some sites fight robots.** Heavy bot-walls may block the agent's
  Chrome. Your normal Chrome is unaffected.
- **First logins are yours.** Passwords, one-time codes, CAPTCHAs and
  anything payment-related stop at you — by design, not by failure.

## 10. Version history

| Version | What changed |
|---|---|
| **v1** (2026-11-23) | First build: Playwright engine + panel. Worked on the test machine, **failed on your Mac** — Playwright's bundled Chromium is built for newer macOS than Big Sur |
| **v2** (2026-12-01, commit `8aa685a`) | Engine rebuilt to drive **your installed Chrome** over CDP with a stdlib-only client. No downloads, no pip packages. **Proven on your Mac** the same day (demo job read ipoolgo.website end to end) |
| **v3** (2026-12-01, commit `83006ce`) | Chat-style panel with an "AI brain: ON/OFF" pill, the `download` step, and the brain socket pre-set for a free Gemini key |
| **v4** (2026-12-01, commit `36c73a2`) | **The local open-source brain** — planner works keyless against llama.cpp on your own machine; Gemini demoted to Option B |

## 11. Troubleshooting

| Problem | Fix |
|---|---|
| Panel won't open at localhost:8000 | Is `./start.sh` still running in its Terminal window? Start it again |
| Top bar says "AI brain: OFF" | The brain isn't set/started: run `./brain.sh`, check `.env` matches Option A, restart the panel |
| `./setup-brain.sh` says the brain "would not start" | Copy the whole Terminal window text to Muse — there is a fallback build route |
| Brain takes long to start the first time | Normal — it's downloading the ~2 GB model. Later starts are quick |
| "Port already in use" | Something (often an older run) holds the port: stop the brain (`./brain.sh stop`), Ctrl+C the panel, start again |
| A run fails on a login page | Log into that site once inside the agent's Chrome profile yourself, then re-run the job |

## 12. What it costs and who owns it

- **Money:** $0 to buy, $0 to run. Electricity only.
- **Ownership:** the code is in **your** GitHub repo, on **your** Mac.
  No company can switch it off, raise its price, or read its logs.
- **Data:** with the local brain, nothing about your jobs leaves the
  Mac. Screenshots and downloads sit in `runs/` under your control.

---

*Guide written for v4 (2026-12-01). If a future version changes how
something works, this file changes with it.*
