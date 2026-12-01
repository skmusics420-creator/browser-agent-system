# Deploy guide — GitHub → server → subdomain

Pipeline: **build → push to GitHub → deploy on the server → point a
subdomain at it** (e.g. `agent.ipoolgo.website`).

## 1. GitHub

Create a repo (e.g. `browser-agent-system`) and push this folder:

```bash
git init && git add . && git commit -m "Browser agent system v1"
git remote add origin https://github.com/<you>/browser-agent-system.git
git push -u origin main
```

`.venv/`, `runs/` and `.env` are gitignored — never commit your
`MODEL_API_KEY`.

## 2. Server options

### A. Oracle Cloud Always Free (free, if signup works)
ARM VM (VM.Standard.A1.Flex), Ubuntu 24.04. Then:

```bash
sudo apt update && sudo apt install -y python3-venv git google-chrome-stable
git clone https://github.com/<you>/browser-agent-system.git
cd browser-agent-system
python3 -m venv .venv
cp .env.example .env   # add MODEL_API_KEY if you want AI goals
./start.sh
```

No other install is needed: the engine drives the installed Chrome
over the DevTools Protocol and uses only the Python standard library.

Open port 8000 in the Oracle security list — or better, put the panel
behind a reverse proxy with a password (below).

### B. Hetzner VPS (~$4/mo)
Same steps as Oracle on any CX/CPX Ubuntu server. Simplest reliable
paid option.

### C. Your own Mac ($0)
Same steps in Terminal. Panel at `http://localhost:8000`. Works while
the Mac is on and online. Use a tool like Tailscale if you need to
reach it from your phone away from home.

### D. Render
Possible via Docker (panel + worker), but always-on browser work
needs a paid instance with enough memory. VPS routes above are
simpler for v1.

## 3. Subdomain

1. In Render/your server, note the server's public IP.
2. Where `ipoolgo.website` DNS is managed (registrar / Namecheap /
   Cloudflare), add a record:
   - Type `A`, host `agent`, value = server IP
   (or `CNAME` host `agent` → the host name your provider gives you).
3. Put a reverse proxy (Caddy is easiest — automatic HTTPS) in front:

```
agent.ipoolgo.website {
    reverse_proxy localhost:8000
}
```

4. **Add a password before going public** — set `PANEL_USER` and
   `PANEL_PASSWORD` in the server's `.env` and restart; the panel
   itself then asks for that login on every page. Caddy `basic_auth`
   or an IP restriction is a good second layer. The panel can drive
   a browser; treat it like an admin tool, not a public website.

## 4. Keeping it running

Use systemd so it restarts on reboot:

```ini
# /etc/systemd/system/browser-agent.service
[Unit]
Description=Browser Agent System
After=network.target

[Service]
WorkingDirectory=/home/ubuntu/browser-agent-system
ExecStart=/home/ubuntu/browser-agent-system/start.sh
Restart=always
User=ubuntu

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now browser-agent
```
