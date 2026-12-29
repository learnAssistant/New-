"""Durable typed assistant runs and a deliberately constrained workflow interpreter."""

import html
import time

from app.core.exceptions import AppError
from app.repositories.jobs import immediate
from app.services.assistant_store import read
from app.services.gateway import generate, settings
from app.services.trust import propose, rules


def route(db, text):
    corrected = read(db, "routing", text.strip().casefold()[:200])
    if corrected:
        return corrected, "Your previous routing correction"
    from app.services.assistant_store import records

    for item in records(db, "custom_assistant"):
        if any(k.casefold() in text.casefold() for k in item["data"]["keywords"] if k):
            return item["name"], "Custom assistant keyword"
    query = text.casefold()
    for name, keywords in (
        ("calendar", ("meeting", "calendar", "schedule", "appointment")),
        ("task", ("task", "todo", "remind", "deadline")),
        ("personal", ("my preference", "remember", "about me")),
    ):
        if any(word in query for word in keywords):
            return name, "Matched " + name + " request"
    return "general", "General conversation; no specialist matched"


def finish(worker, id, token, output):
    with worker.factory() as db, immediate(db):
        job = worker.owned(db, id, token)
        job.output, job.progress, job.state = output, 100, "succeeded"
        job.claim_token, job.updated_at = None, time.time()


def execute_run(worker, id, token, config, payload):
    kind = payload["kind"]
    text = payload["text"]
    if kind == "workflow":
        with worker.factory() as db:
            payload["simulate"] = payload["simulate"] or rules(db)["dry_run"]
        plan = payload["steps"]
        steps = []
        for index, step in enumerate(plan):
            with worker.factory() as db:
                worker.owned(db, id, token)
            action, value = step["kind"], step["value"]
            if action == "task":
                with worker.factory() as db:
                    item = propose(
                        db, value[:160], "", dry_run=payload["simulate"], name=f"run-{id}-{index}"
                    )
                result = f"Task proposal {item['state']}: {item['title']} (Approvals)"
            elif action == "repeat":
                result = "\n".join([value] * step["count"])
            elif action == "condition":
                result = (
                    value
                    if step["condition"].lower() in "\n".join(steps).lower()
                    else "Condition not met; skipped"
                )
            elif action == "approval":
                with worker.factory() as db:
                    item = propose(
                        db,
                        value[:160],
                        "Workflow gate (no data mutation)",
                        dry_run=payload["simulate"],
                        name=f"run-{id}-{index}",
                        gate=True,
                    )
                state = item["state"]
                if state == "pending" and item["expires_at"] < time.time():
                    state = "expired"
                result = f"Approval gate: {state}"
                if state not in ("approved", "preview"):
                    with worker.factory() as db, immediate(db):
                        job = worker.owned(db, id, token)
                        job.output = "\n\n".join(
                            f"Step {i + 1}: {s}" for i, s in enumerate([*steps, result])
                        )
                        job.state, job.claim_token, job.updated_at = "cancelled", None, time.time()
                        job.error = (
                            "Review the approval then retry to resume."
                            if state == "pending"
                            else "Approval denied or expired; remaining steps were not run."
                        )
                    return
            elif action == "subworkflow":
                result = "Nested steps expanded at enqueue time"
            else:
                result = value
            steps.append(result)
            worker.checkpoint(
                id,
                token,
                output="\n\n".join(f"Step {i + 1}: {s}" for i, s in enumerate(steps)),
                progress=min(99, (index + 1) * 100 // len(plan)),
            )
        finish(worker, id, token, "\n\n".join(f"Step {i + 1}: {s}" for i, s in enumerate(steps)))
        return
    worker.checkpoint(id, token, progress=15, output="Step 1: input validated.")
    with worker.factory() as db:
        model = settings(db)["default"]
    if model:

        def check():
            with worker.factory() as db:
                worker.owned(db, id, token)

        prompt = {
            "meeting": "Summarize this transcript, attribute statements, and identify action items with owners.",
            "presentation": "Prepare a concise slide outline, one slide per line.",
            "email": "Draft a reply only. Do not send anything.",
        }[kind]
        result = generate(
            worker.factory, config, id, "general", [("user", prompt + "\n\n" + text)], check=check
        )
    elif kind == "meeting":
        lines = text.splitlines()
        commitments = [
            line
            for line in lines
            if any(
                w in line.casefold()
                for w in ("will ", "action", "follow up", "by friday", "deadline")
            )
        ]
        result = (
            "Transcript (local extraction)\n"
            + "\n".join(lines[:40])
            + "\n\nPossible commitments:\n"
            + ("\n".join(commitments[:20]) or "None detected.")
        )
    elif kind == "presentation":
        result = text
    else:
        result = (
            "Local reply outline (review and edit before sending):\n\nHello,\n\nThank you for your message. Regarding:\n"
            + text
            + "\n\nI will review and follow up.\n\nRegards"
        )
    worker.checkpoint(
        id, token, progress=75, output="Step 2: draft prepared. Step 3: validating artifact."
    )
    if kind == "meeting":
        commitments = [
            line.strip()
            for line in text.splitlines()
            if any(
                word in line.casefold() for word in ("will ", "action:", "follow up", "deadline")
            )
        ][:10]
        for index, line in enumerate(commitments):
            with worker.factory() as db:
                worker.owned(db, id, token)
                item = propose(
                    db,
                    line[:160],
                    "Meeting follow-up candidate; review against the transcript.",
                    name=f"meeting-{id}-{index}",
                    dry_run=payload["simulate"],
                )
            result += f"\nTask proposal ({item['state']}): {item['title']}"
    if kind == "presentation":
        slides = [line.strip() for line in result.splitlines() if line.strip()][:30]
        result = '<!doctype html><html lang="en"><meta charset="utf-8"><title>Lumi presentation</title><style>body{margin:0;font:24px system-ui;color:#24243c;background:#edf0fa}section{box-sizing:border-box;margin:40px auto;padding:60px;max-width:960px;min-height:500px;background:white;border-top:12px solid #5552a3;page-break-after:always}h1{color:#35316c}p{white-space:pre-wrap}</style>'
        result += (
            "".join(
                f"<section><h1>Slide {i + 1}</h1><p>{html.escape(line)}</p></section>"
                for i, line in enumerate(slides)
            )
            + "</html>"
        )
    finish(worker, id, token, result)


def expand_workflow(db, steps, ancestors=()):
    result = []
    for step in steps:
        if step["kind"] == "subworkflow":
            name = step["value"]
            if name in ancestors or len(ancestors) >= 4:
                raise AppError("WORKFLOW_CYCLE", "Subworkflow cycle or nesting limit.", 422)
            sub = read(db, "workflow", name)
            if not sub:
                raise AppError("WORKFLOW_STEP", f"Unknown subworkflow: {name}", 422)
            result.extend(expand_workflow(db, sub["steps"], (*ancestors, name)))
        else:
            result.append(step)
        if len(result) > 60:
            raise AppError("WORKFLOW_SIZE", "Expanded workflow exceeds 60 steps.", 422)
    return result
