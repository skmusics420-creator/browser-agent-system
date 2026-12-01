#!/usr/bin/env python3
"""Optional AI planner: turns a plain-English goal into engine steps.

Works with any OpenAI-compatible chat API. Configure via environment:
  MODEL_API_KEY   the provider's key — YOUR OWN, created in your name.
                  Not needed for a LOCAL brain (see below).
  MODEL_API_BASE  default https://api.openai.com/v1
  MODEL_NAME      default gpt-4o-mini

LOCAL BRAIN (no account, no key, no limits): run an open-source model
on this same machine with llama.cpp (see setup-brain.sh) and set
  MODEL_API_BASE=http://127.0.0.1:8090/v1
  MODEL_NAME=qwen2.5-3b
  MODEL_API_KEY=            (leave empty)

Without a reachable model, plan() returns None and the caller falls
back to a basic visit-and-read plan. Muse's own keys cannot be used
here — a cloud key must belong to the system's owner.
"""
import json
import os
import urllib.request

SYSTEM = """You convert a browsing goal into steps for a browser engine.
Reply with ONLY a JSON array of steps. Allowed actions:
goto{url}, click{selector|text}, type{selector,text}, press{key},
wait{ms|selector}, scroll{pixels}, screenshot{name}, extract{selector?},
download{url|selector,name?} (saves a picture or file from the page).
Keep it under 12 steps. End with an extract step and a screenshot step."""


def _base():
    return os.environ.get("MODEL_API_BASE", "https://api.openai.com/v1").rstrip("/")


def _is_local(base):
    return "127.0.0.1" in base or "localhost" in base


def planner_enabled():
    # A cloud provider needs a key. A local brain (llama.cpp on this
    # machine) needs none — its address in the settings is enough.
    if os.environ.get("MODEL_API_KEY"):
        return True
    return _is_local(_base()) and "MODEL_API_BASE" in os.environ


def plan(goal, start_url=""):
    if not planner_enabled():
        return None
    base = _base()
    body = json.dumps(
        {
            "model": os.environ.get("MODEL_NAME", "gpt-4o-mini"),
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"Start URL: {start_url}\nGoal: {goal}"},
            ],
            "temperature": 0.2,
        }
    ).encode()
    headers = {"Content-Type": "application/json"}
    key = os.environ.get("MODEL_API_KEY", "")
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(
        base + "/chat/completions",
        data=body,
        headers=headers,
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read())
    text = data["choices"][0]["message"]["content"].strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    steps = json.loads(text)
    if not isinstance(steps, list):
        return None
    return steps


def fallback_plan(url):
    return [
        {"action": "goto", "url": url},
        {"action": "wait", "ms": 1500},
        {"action": "extract"},
        {"action": "screenshot", "name": "page.png"},
    ]
