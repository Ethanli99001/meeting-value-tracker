"""
AI feature: ask Google Gemini (free tier) to judge whether a meeting was worth holding.

The model reads the meeting details + raw notes and returns JSON with:
  score (0-100), verdict, summary, reasons, decisions, action_items, tips, could_be_async

The API key stays on the server (read from .env); the browser never sees it.
If no key is configured, a simple rule-based fallback is used so the app can still be tried,
and the result is clearly labeled "rule-based fallback" instead of an AI model name.
"""
import json
import os
import re
import time

import requests

API_BASE = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_URL = API_BASE + "/models/{model}:generateContent"

VERDICTS = ("Worth it", "Could be improved", "Not worth it")

# Model picked automatically when the configured one is not available to this key (see pick_model).
_auto_model = None


class AIError(Exception):
    pass


def api_key():
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    return "" if key.startswith("your-") else key


def model_name():
    if _auto_model:
        return _auto_model
    return os.environ.get("GEMINI_MODEL", "").strip() or "gemini-3.1-flash-lite"


def list_models():
    """Ask Google which models this API key can use for text generation."""
    names, page = [], ""
    while True:
        resp = requests.get(
            API_BASE + "/models",
            headers={"x-goog-api-key": api_key()},
            params={"pageSize": 1000, **({"pageToken": page} if page else {})},
            timeout=30,
        )
        if not resp.ok:
            raise AIError(f"Could not list Gemini models (HTTP {resp.status_code}). Check GEMINI_API_KEY in .env.")
        data = resp.json()
        for m in data.get("models", []):
            if "generateContent" in m.get("supportedGenerationMethods", []):
                names.append(m["name"].removeprefix("models/"))
        page = data.get("nextPageToken")
        if not page:
            return names


def pick_model(names):
    """Choose a fast, cheap text model: newest 'flash' model, avoiding special-purpose variants."""
    skip = ("image", "tts", "audio", "live", "embedding", "vision", "thinking", "exp")
    flash = [n for n in names if "flash" in n and not any(s in n for s in skip)]
    if not flash:
        return None

    def rank(n):
        version = [int(x) for x in re.findall(r"\d+", n.split("flash")[0])] or [0]
        return ("preview" not in n, "lite" not in n, version)

    return max(flash, key=rank)


def mode():
    return "gemini" if api_key() else "fallback"


def verdict_for(score):
    return VERDICTS[0] if score >= 70 else VERDICTS[1] if score >= 45 else VERDICTS[2]


PROMPT = """You are a strict meeting-efficiency coach. Decide whether this meeting was worth holding.

Judge on: a clear goal, an agenda sent beforehand, concrete decisions made, action items with an owner
and a due date, whether every attendee was needed, a reasonable length for the topic, and whether the
same result could have been reached with a message or a shared document instead.

Read the raw notes carefully and extract the decisions and action items that actually appear in them.
Do not invent decisions or owners that are not in the notes. If the notes are in another language,
keep extracted decisions/tasks in that language but write the rest in English.

Meeting details:
- Title: {title}
- Date: {date}
- Duration: {duration_min} minutes
- Attendees: {attendees} (of whom {needed} were really needed)
- Estimated people cost: {cost}
- Stated goal: {goal}
- Agenda sent beforehand: {had_agenda}

Raw notes:
\"\"\"
{notes}
\"\"\"

Reply with JSON only, matching exactly this shape:
{{
  "score": integer 0-100,
  "summary": "one sentence on what the meeting achieved",
  "reasons": ["up to 3 short reasons for the score"],
  "decisions": ["each decision found in the notes"],
  "action_items": [{{"task": "...", "owner": "name or empty string", "due": "date or empty string"}}],
  "tips": ["up to 3 concrete suggestions to make the next meeting better"],
  "could_be_async": true or false
}}"""


def analyze_meeting(m):
    if not api_key():
        return _fallback(m)

    cost = m["attendees"] * m["duration_min"] / 60 * m["hourly_rate"]
    prompt = PROMPT.format(
        title=m["title"], date=m["date"] or "not given", duration_min=m["duration_min"],
        attendees=m["attendees"], needed=m["needed"], cost=f"${cost:,.0f}",
        goal=m["goal"] or "(none stated)", had_agenda="yes" if m["had_agenda"] else "no",
        notes=m["notes"][:12000],
    )
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
    }
    resp = _call(body)

    # 404 = the configured model does not exist (or this key cannot use it).
    # Ask Google which models are available, pick a Flash model, and retry once.
    if resp.status_code == 404:
        global _auto_model
        available = list_models()
        choice = pick_model(available)
        if not choice:
            raise AIError("Model not found and no Flash model is available to this key. "
                          "Run `python check_models.py` and set GEMINI_MODEL in .env.")
        print(f"[ai] Model '{model_name()}' not found; switching to '{choice}'.")
        _auto_model = choice
        resp = _call(body)

    if resp.status_code in (500, 503):
        raise AIError("Gemini is overloaded right now (HTTP 503). Try again in a minute, "
                      "or set GEMINI_MODEL=gemini-3.1-flash-lite in .env.")
    if resp.status_code == 429:
        raise AIError("Gemini free-tier rate limit reached. Wait a minute and try again.")
    if resp.status_code in (400, 401, 403):
        raise AIError(f"Gemini rejected the request (HTTP {resp.status_code}). Check GEMINI_API_KEY and GEMINI_MODEL in .env.")
    if not resp.ok:
        raise AIError(f"Gemini API error (HTTP {resp.status_code}).")

    try:
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, ValueError) as e:
        raise AIError("Gemini returned an empty or blocked response. Try again.") from e

    return _clean(_parse_json(text), source=model_name())


def _call(body, attempts=3):
    """POST to Gemini. 500/503 mean Google's servers are busy, so wait and retry a few times."""
    for i in range(attempts):
        try:
            resp = requests.post(
                GEMINI_URL.format(model=model_name()),
                headers={"x-goog-api-key": api_key(), "Content-Type": "application/json"},
                json=body, timeout=60,
            )
        except requests.Timeout as e:
            raise AIError(f"Gemini model '{model_name()}' did not answer within 60 seconds (it is probably "
                          "overloaded). Set GEMINI_MODEL=gemini-3.1-flash-lite in .env and try again.") from e
        except requests.RequestException as e:
            raise AIError(f"Could not reach the Gemini API: {e}") from e
        if resp.status_code not in (500, 503) or i == attempts - 1:
            return resp
        wait = 2 * (i + 1)
        print(f"[ai] Gemini is busy (HTTP {resp.status_code}); retrying in {wait}s...")
        time.sleep(wait)


def _parse_json(text):
    """Models sometimes wrap JSON in ```json fences; strip them before parsing."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
    raise AIError("The AI reply was not valid JSON. Click Re-analyze to try again.")


def _str_list(value, limit=10):
    if not isinstance(value, list):
        return []
    return [str(x).strip() for x in value if str(x).strip()][:limit]


def _clean(raw, source):
    """Never trust model output blindly: coerce every field to the type the database expects."""
    try:
        score = int(round(float(raw.get("score", 0))))
    except (TypeError, ValueError):
        score = 0
    score = max(0, min(100, score))

    actions = []
    for item in raw.get("action_items") or []:
        if isinstance(item, dict) and str(item.get("task", "")).strip():
            actions.append({
                "task": str(item.get("task", "")).strip(),
                "owner": str(item.get("owner") or "").strip(),
                "due": str(item.get("due") or "").strip(),
            })
        elif isinstance(item, str) and item.strip():
            actions.append({"task": item.strip(), "owner": "", "due": ""})

    return {
        "score": score,
        "verdict": verdict_for(score),  # verdict always matches the score
        "summary": str(raw.get("summary") or "").strip(),
        "reasons": _str_list(raw.get("reasons"), 3),
        "decisions": _str_list(raw.get("decisions")),
        "action_items": actions[:10],
        "tips": _str_list(raw.get("tips"), 3),
        "could_be_async": bool(raw.get("could_be_async")),
        "model": source,
    }


def _fallback(m):
    """Rule-based scoring used only when no API key is set (keeps the app usable for testing)."""
    lines = [l.strip(" -*\t") for l in m["notes"].splitlines() if l.strip()]
    decisions = [l for l in lines if re.match(r"(?i)^(decided|decision|agreed)\b", l)]
    actions = [{"task": l, "owner": "", "due": ""} for l in lines if re.match(r"(?i)^(todo|action|ai)\b[:\s]", l)]
    ratio = m["needed"] / m["attendees"] if m["attendees"] else 0
    length = 10 if m["duration_min"] <= 30 else 7 if m["duration_min"] <= 60 else 4 if m["duration_min"] <= 90 else 0
    score = (15 if m["goal"] else 0) + (10 if m["had_agenda"] else 0) \
        + min(len(decisions), 3) / 3 * 25 + min(len(actions), 3) / 3 * 25 + ratio * 15 + length
    return _clean({
        "score": score,
        "summary": "Rule-based estimate (no AI key configured).",
        "reasons": ["Set GEMINI_API_KEY in .env to get a real AI analysis."],
        "decisions": decisions,
        "action_items": actions,
        "tips": [],
        "could_be_async": False,
    }, source="rule-based fallback")
