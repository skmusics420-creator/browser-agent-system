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

## 4. (Optional) Plain-English jobs
Without this, the panel works in visit-and-read mode (fixed step lists).
To give it jobs in your own words ("go to this site and check…"), it needs
YOUR OWN AI key:

1. Copy the example settings: `cp .env.example .env`
2. Open `.env` in TextEdit and put your key after `MODEL_API_KEY=`
   (any OpenAI-compatible provider works; the example is set for OpenAI).

Also set a `PANEL_PASSWORD` in `.env` before ever sharing the panel
beyond this Mac.

## What it can do
Give it a website + a job in the panel. It opens Chrome, does the
steps, and reports back with the page text and screenshots
(saved under `runs/`). A human stays in the loop for codes, CAPTCHAs
and payments — it stops and shows you instead of guessing.
