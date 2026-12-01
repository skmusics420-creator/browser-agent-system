#!/usr/bin/env python3
"""Optional AI planner: turns a plain-English goal into engine steps.

Works with any OpenAI-compatible chat API. Configure via environment:
  MODEL_API_KEY   (required to enable the planner)
  MODEL_API_BASE  default https://api.openai.com/v1
  MODEL_NAME      default gpt-4o-mini

Without a key, plan() returns None and the caller falls back to a
basic visit-and-read plan. Muse's own keys cannot be used here —
this key must belong to the system's owner.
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


def planner_enabled():
    return bool(os.environ.get("MODEL_API_KEY"))


def plan(goal, start_url=""):
    if not planner_enabled():
        return None
    base = os.environ.get("MODEL_API_BASE", "https://api.openai.com/v1").rstrip("/")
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
    req = urllib.request.Request(
        base + "/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + os.environ["MODEL_API_KEY"],
        },
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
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
