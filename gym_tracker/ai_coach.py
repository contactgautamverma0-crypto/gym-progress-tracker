"""The AI coach: ask questions about your own training and get answers from Claude.

The page sends Claude a summary of the logged-in person's lifts (the same
numbers the other pages show) with their question, and shows the answer.
Nothing is sent until they ask, and only their own lifts are included: never
their username, email, bodyweight or height, or anyone else's training.

The coach needs an Anthropic API key, read from the ANTHROPIC_API_KEY
environment variable (or the AI_API_KEY config value). Without one the page
explains how to turn it on, and the rest of the tracker works as before.
Each account can ask a limited number of questions a day, so one person
can't run up the bill for everyone.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from datetime import date
from typing import List, Optional, Sequence

import requests
from flask import Blueprint, current_app, g, render_template, request

from . import db
from .accounts import require_login
from .context import get_db, today
from .formatting import date_long
from .lifts import Lift, load_lifts, totals_for

bp = Blueprint("coach", __name__)
bp.before_request(require_login)

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 900
TIMEOUT = 60  # seconds
DAILY_LIMIT = 20  # questions per account per day
MAX_QUESTION_LENGTH = 500
SESSIONS_PER_LIFT = 6  # recent workouts of each lift sent with the question
MAX_LIFTS = 25

# One tap asks a common question.
PRESETS = (
    (
        "plan",
        "Plan my next workout",
        "Plan my next workout from my recent training: which lifts, and the weight, sets and reps for each.",
    ),
    (
        "review",
        "Review my last month",
        "Review my last month of training. What's going well, what isn't, and what should I change?",
    ),
    (
        "stuck",
        "Why am I stuck?",
        "Which of my lifts have stalled, why might that be, and how do I get them moving again?",
    ),
    (
        "balance",
        "Am I missing anything?",
        "Looking at the lifts I do, which muscle groups or movements am I neglecting, and what would you add?",
    ),
)

SYSTEM_PROMPT = "\n".join(
    [
        "You are the AI coach inside Gym Progress Tracker, a strength training log.",
        "You get a summary of one person's logged lifts and their question.",
        "Answer as a knowledgeable, encouraging strength coach.",
        "",
        "- Ground every answer in their numbers: name the lifts, weights, reps and dates you're basing it on.",
        '- Weights are in kilograms. "Est. max" is the Epley estimated one-rep max.',
        "  For barbell lifts the weight includes the 20 kg bar; for dumbbells it is one dumbbell.",
        "- The tracker's own next-workout advice is included.",
        "  Agree with it unless you have a clear reason not to, and say why if you differ.",
        "- If they have little or no data, say so and give sensible beginner guidance.",
        "- Be safe: progress gradually, and for pain or injury tell them to see a professional, not a diagnosis.",
        "- Stay on training, recovery and nutrition. Politely decline anything else.",
        '- Write plain text for a phone screen: short paragraphs, and lines starting with "- " for lists.',
        "  No markdown headings, bold or tables. Keep it under 250 words.",
    ]
)


class CoachError(Exception):
    """The coach couldn't answer. The message is safe to show."""


@dataclass(frozen=True)
class Answer:
    question: str
    text: str

    @property
    def blocks(self) -> List[tuple]:
        """The answer as ("p", text) paragraphs and ("ul", [items]) lists, for the template."""
        blocks: List[tuple] = []
        for line in self.text.replace("\r\n", "\n").split("\n"):
            line = line.strip()
            if not line:
                blocks.append(("gap", ""))
                continue
            if line[:2] in ("- ", "* ", "• "):
                item = line[2:].strip()
                if blocks and blocks[-1][0] == "ul":
                    blocks[-1][1].append(item)
                else:
                    blocks.append(("ul", [item]))
            elif blocks and blocks[-1][0] == "p":
                blocks[-1] = ("p", blocks[-1][1] + " " + line)
            else:
                blocks.append(("p", line))
        return [block for block in blocks if block[0] != "gap"]


def api_key() -> Optional[str]:
    key = current_app.config.get("AI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY") or ""
    return key.strip() or None


def model() -> str:
    return current_app.config.get("AI_MODEL") or os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL


def _kg(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _sets_text(sets: Sequence) -> str:
    """Group identical sets: 100 kg x 5 x 3, 105 kg x 3."""
    groups: List[list] = []
    for s in sets:
        if groups and groups[-1][0] == (s.weight, s.reps):
            groups[-1][1] += 1
        else:
            groups.append([(s.weight, s.reps), 1])
    return ", ".join(
        f"{_kg(weight)} kg x {reps}" + (f" x {count} sets" if count > 1 else "") for (weight, reps), count in groups
    )


ADVICE_TEXT = {
    "repeat": "repeat {w} kg and aim for {r} reps",
    "add_weight": "add weight: {w} kg for {r} reps",
    "add_rep": "same weight, one more rep: {w} kg for {r} reps",
    "deload": "plateau, so lighten to {w} kg for {r} reps and build back up",
}


def training_summary(lifts: List[Lift], on: date) -> str:
    """Everything Claude is told about the person's training, as plain text."""
    if not lifts:
        return f"Today is {date_long(on)}. They haven't logged any sets yet."
    totals = totals_for(lifts, on)
    lines = [
        f"Today is {date_long(on)} ({on.isoformat()}).",
        f"Workouts logged: {totals.workouts}. This week: {totals.this_week}. "
        f"Day streak: {totals.day_streak} (best {totals.best_day_streak}). "
        f"Weekly streak: {totals.streak}. Personal records: {totals.records}.",
        "",
    ]
    for lift in lifts[:MAX_LIFTS]:
        stats = lift.stats
        best = stats.best_session.best_set
        trend = f"{stats.trend:+.1f} kg/week" if stats.trend is not None else "not enough data"
        advice = stats.advice
        lines.append(f"## {lift.exercise.name} ({lift.exercise.equipment})")
        lines.append(
            f"Workouts: {len(stats.sessions)}, from {stats.first.day.isoformat()} to {stats.latest.day.isoformat()}. "
            f"Best est. max: {_kg(round(stats.best_e1rm, 1))} kg "
            f"({_kg(best.weight)} kg x {best.reps} on {best.day.isoformat()}). "
            f"Trend: {trend}. Status: {stats.status}."
        )
        lines.append(
            "Tracker's advice for next time: "
            + ADVICE_TEXT[advice.kind].format(w=_kg(advice.weight), r=advice.reps)
            + "."
        )
        for session_, is_record in list(zip(stats.sessions, stats.records))[-SESSIONS_PER_LIFT:]:
            mark = " (record)" if is_record else ""
            lines.append(f"- {session_.day.isoformat()}: {_sets_text(session_.sets)}{mark}")
        lines.append("")
    if len(lifts) > MAX_LIFTS:
        lines.append(f"(And {len(lifts) - MAX_LIFTS} more lifts not trained recently.)")
    return "\n".join(lines).strip()


def ask_claude(question: str, summary: str, key: str, model_name: str) -> str:
    """Send one question to Claude and return the answer text."""
    try:
        response = requests.post(
            API_URL,
            headers={"x-api-key": key, "anthropic-version": API_VERSION, "content-type": "application/json"},
            json={
                "model": model_name,
                "max_tokens": MAX_TOKENS,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": f"My training log:\n\n{summary}\n\nMy question: {question}"}],
            },
            timeout=TIMEOUT,
        )
    except requests.RequestException as error:
        raise CoachError("The coach couldn't be reached. Check your internet connection and try again.") from error
    if response.status_code == 401:
        raise CoachError("The AI coach's API key was turned down. Check ANTHROPIC_API_KEY.")
    if response.status_code == 429:
        raise CoachError("The coach is busy right now. Try again in a minute.")
    if response.status_code != 200:
        raise CoachError("The coach couldn't answer just now. Try again in a minute.")
    try:
        data = response.json()
        text = "".join(part.get("text", "") for part in data["content"] if part.get("type") == "text").strip()
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise CoachError("The coach's answer couldn't be read. Try again.") from error
    if not text:
        raise CoachError("The coach didn't have an answer. Try asking another way.")
    return text


def _start_of_day() -> float:
    now = time.localtime()
    return time.mktime((now.tm_year, now.tm_mon, now.tm_mday, 0, 0, 0, 0, 0, -1))


@bp.route("/coach", methods=["GET", "POST"])
def coach():
    conn = get_db()
    key = api_key()
    used = db.coach_questions_since(conn, g.user.id, _start_of_day())
    answer: Optional[Answer] = None
    error: Optional[str] = None
    typed = ""
    status = 200

    if request.method == "POST":
        preset = dict((name, prompt) for name, _label, prompt in PRESETS).get(request.form.get("preset", ""))
        typed = request.form.get("question", "").strip()[: MAX_QUESTION_LENGTH * 2]
        question = preset or typed
        if not key:
            error = "The AI coach isn't turned on yet."
            status = 503
        elif not question:
            error = "Type a question, or tap one of the suggestions."
            status = 400
        elif len(question) > MAX_QUESTION_LENGTH:
            error = f"Keep your question under {MAX_QUESTION_LENGTH} characters."
            status = 400
        elif used >= DAILY_LIMIT:
            error = f"You've asked {DAILY_LIMIT} questions today, the daily limit. The coach will be back tomorrow."
            status = 429
        else:
            summary = training_summary(load_lifts(conn, g.user.id), today())
            db.record_coach_question(conn, g.user.id, time.time())
            used += 1
            try:
                answer = Answer(question, ask_claude(question, summary, key, model()))
                typed = ""
            except CoachError as exc:
                error = str(exc)
                status = 502

    return (
        render_template(
            "coach.html",
            page="coach",
            enabled=bool(key),
            presets=PRESETS,
            answer=answer,
            error=error,
            typed=typed,
            left=max(0, DAILY_LIMIT - used),
            daily_limit=DAILY_LIMIT,
            max_length=MAX_QUESTION_LENGTH,
            has_lifts=db.has_data(conn, g.user.id),
        ),
        status,
    )
