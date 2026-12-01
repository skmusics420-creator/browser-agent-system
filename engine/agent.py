#!/usr/bin/env python3
"""Browser engine: drives a real Chromium via Playwright.

A task is a list of steps (JSON). Each step is a dict with an "action":
  goto        {url}
  click       {selector} or {text}
  type        {selector, text}
  press       {key}                      e.g. "Enter"
  wait        {ms} or {selector}
  scroll      {pixels}                   default 600
  screenshot  {name}                     saved into the run folder
  extract     {selector?}                captures title, url, visible text
  reload      {}
  back        {}

run_task() returns a result dict and writes log.json + screenshots
into runs/<run_id>/.
"""
import json
import time
import traceback
import uuid
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent.parent
RUNS = BASE / "runs"


def _env_proxy():
    """Use HTTPS_PROXY/http_proxy env when present (some hosts route
    traffic through a proxy). On a normal server these are unset and
    the browser connects directly."""
    import os
    from urllib.parse import urlparse, unquote

    raw = (
        os.environ.get("HTTPS_PROXY")
        or os.environ.get("https_proxy")
        or os.environ.get("HTTP_PROXY")
        or os.environ.get("http_proxy")
        or ""
    ).strip()
    if not raw:
        return None
    u = urlparse(raw)
    cfg = {"server": f"{u.scheme}://{u.hostname}:{u.port or 80}"}
    if u.username:
        cfg["username"] = unquote(u.username)
    if u.password:
        cfg["password"] = unquote(u.password)
    bypass = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or ""
    if bypass:
        cfg["bypass"] = bypass.replace("[", "").replace("]", "")
    return cfg


def _step(page, step, run_dir, log):
    action = step.get("action")
    entry = {"action": action, "ok": True}

    if action == "goto":
        page.goto(step["url"], wait_until="domcontentloaded", timeout=45000)
        entry["url"] = page.url
    elif action == "click":
        if step.get("selector"):
            page.click(step["selector"], timeout=15000)
        else:
            page.get_by_text(step["text"]).first.click(timeout=15000)
    elif action == "type":
        page.fill(step["selector"], step["text"], timeout=15000)
    elif action == "press":
        page.keyboard.press(step.get("key", "Enter"))
    elif action == "wait":
        if step.get("selector"):
            page.wait_for_selector(step["selector"], timeout=20000)
        else:
            page.wait_for_timeout(int(step.get("ms", 1000)))
    elif action == "scroll":
        page.mouse.wheel(0, int(step.get("pixels", 600)))
        page.wait_for_timeout(400)
    elif action == "screenshot":
        name = step.get("name", f"shot-{len(log)}.png")
        path = run_dir / name
        page.screenshot(path=str(path), full_page=False)
        entry["screenshot"] = name
    elif action == "extract":
        data = {"title": page.title(), "url": page.url}
        if step.get("selector"):
            data["text"] = page.inner_text(step["selector"], timeout=15000)[:8000]
        else:
            data["text"] = page.inner_text("body")[:8000]
        entry["extract"] = data
    elif action == "reload":
        page.reload(wait_until="domcontentloaded", timeout=45000)
    elif action == "back":
        page.go_back(wait_until="domcontentloaded", timeout=45000)
    else:
        raise ValueError(f"Unknown action: {action}")

    log.append(entry)
    return entry


def run_task(task, run_id=None, headless=True):
    run_id = run_id or time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    run_dir = RUNS / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    result = {
        "run_id": run_id,
        "name": task.get("name", "unnamed task"),
        "goal": task.get("goal", ""),
        "status": "running",
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "log": [],
    }

    try:
        with sync_playwright() as p:
            launch_kwargs = {"headless": headless}
            proxy = _env_proxy()
            if proxy:
                launch_kwargs["proxy"] = proxy
            browser = p.chromium.launch(**launch_kwargs)
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            for step in task.get("steps", []):
                try:
                    _step(page, step, run_dir, result["log"])
                except Exception as e:
                    result["log"].append(
                        {"action": step.get("action"), "ok": False, "error": str(e)}
                    )
                    result["status"] = "failed"
                    break
            else:
                result["status"] = "done"
            try:
                page.screenshot(path=str(run_dir / "final.png"))
                result["final_screenshot"] = "final.png"
            except Exception:
                pass
            browser.close()
    except Exception:
        result["status"] = "failed"
        result["error"] = traceback.format_exc()

    result["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    (run_dir / "log.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    import sys

    task_file = Path(sys.argv[1])
    task = json.loads(task_file.read_text())
    print(json.dumps(run_task(task), indent=2))
