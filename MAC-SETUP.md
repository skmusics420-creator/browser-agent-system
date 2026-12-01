# Browser Agent — Mac setup (one time, ~5 minutes)

The agent uses the **Google Chrome already installed on your Mac** —
there is nothing to download and nothing to install. (Older setup
versions used Playwright, whose downloaded browser refuses to run on
macOS 11 Big Sur. That is gone.)

## 1. Get the files
Open **Terminal** (press Cmd+Space, type `Terminal`, Enter) and paste:

```bash
cd ~/Desktop
git clone https://github.com/skmusics420-creator/browser-agent-system.git
cd browser-agent-system
```

Already have the folder from before? Just update it instead:

```bash
cd ~/Desktop/browser-agent-system
git pull
```

If the Mac says `git` is not found, it will offer to install the free
Command Line Tools — accept, wait for it to finish, then run the lines again.
(No GitHub password is needed: the project is public.)

## 2. One-time setup

```bash
python3 -m venv .venv
```

That is the whole setup. There are **no packages to install** — the
engine runs on the Python standard library and your installed Chrome.

If `python3` is not found: install Python free from https://www.python.org/downloads/
then run the line again.

## 3. Start it
```bash
./start.sh
```
Then open **http://localhost:8000** in Chrome.
To stop it: go back to Terminal and press **Ctrl+C**.

When a job runs, the agent opens its **own Chrome window profile**
(a separate `chrome-profile` folder inside the project). It never
touches your everyday Chrome profile, and it works even while your
own Chrome is open. Sites will ask for fresh logins inside the
agent's profile the first time — that is normal.

## 4. Give it a brain — the local one (no account, no key, no limits)
Without a brain, the panel works in visit-and-read mode (it opens the
page, reads it, screenshots it). The brain is what understands jobs in
your own words ("go to this site and save the main picture…").

The recommended brain is **an open-source model that runs on this Mac
itself** — free forever, no signup, no daily cap, works offline, and
your words never leave the machine. One-time setup, in Terminal
(where you see `(base)` at the prompt):

```bash
./setup-brain.sh
cp .env.example .env
```

Then, whenever you want the agent, start the brain first and the
panel second:

```bash
./brain.sh
./start.sh
```

The first `./brain.sh` downloads the model (about 2 GB, one time).
The panel's top bar will say **"AI brain: ON"**. Stop the brain with
`./brain.sh stop`.

Honest trade-off: a brain on your own Mac thinks **slower** than
Google's computers — a job can take a minute to plan. That is the
price of free, private and unlimited.

## 5. (Alternative) A cloud brain — Google Gemini
Faster and smarter, but it is a free *tier* with daily limits, and the
key must be **your own**: create it at https://aistudio.google.com
(**Get API key** → **Create API key**), then in `.env` follow the
"OPTION B" lines. Any other OpenAI-compatible provider works too.

Also set a `PANEL_PASSWORD` in `.env` before ever sharing the panel
beyond this Mac.

## What it can do
Give it a website + a job in the panel. It opens Chrome, does the
steps, and reports back with the page text and screenshots
(saved under `runs/`). A human stays in the loop for codes, CAPTCHAs
and payments — it stops and shows you instead of guessing.
