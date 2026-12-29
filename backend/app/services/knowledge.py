"""Bounded, local indexing and explainable hybrid retrieval across live folder grants."""

import hashlib
import math
import re
import time
from collections import Counter

from sqlalchemy import select

from app.core.exceptions import AppError
from app.models.assistant import KnowledgeDocument
from app.models.local import FolderGrant
from app.repositories.jobs import immediate
from app.services.files import FileService

SYNONYMS = {
    "budget": "cost expense price funding",
    "meeting": "call discussion conference",
    "task": "action work assignment",
    "deadline": "due date schedule",
    "client": "customer account",
    "revenue": "income sales",
    "staff": "team employees",
}


def tokens(text):
    words = re.findall(r"[^\W_]+", text.lower())
    return [w for w in words if len(w) > 1]


def vector(text):
    words = tokens(text)
    expanded = list(words)
    for word in words:
        for root, synonyms in SYNONYMS.items():
            terms = [root, *synonyms.split()]
            if word in terms:
                expanded.append(root)
    return Counter(expanded)


def cosine(a, b):
    denominator = math.sqrt(sum(v * v for v in a.values()) * sum(v * v for v in b.values()))
    return sum(v * b.get(k, 0) for k, v in a.items()) / denominator if denominator else 0


def passages(text, size=1000, overlap=150):
    return [(start, text[start : start + size]) for start in range(0, len(text), size - overlap)]


def index_folder(worker, id, token, config, grant_id, repair=False):
    changed = unchanged = failed = 0
    seen = set()
    folders = [""]
    while folders and len(seen) < 2000:
        relative = folders.pop()
        offset = 0
        while True:
            with worker.factory() as db:
                worker.owned(db, id, token)
                listing = FileService(db, config).listing(grant_id, relative, offset, 200)
            for entry in listing["items"]:
                path = "/".join(filter(None, [relative, entry["name"]]))
                if entry["kind"] == "folder":
                    if len(folders) < 2000:
                        folders.append(path)
                    continue
                if len(seen) >= 2000:
                    break
                seen.add(path)
                with worker.factory() as db:
                    worker.owned(db, id, token)
                    try:
                        content = FileService(db, config).preview(grant_id, path)["content"]
                    except AppError:
                        failed += 1
                        continue
                digest = hashlib.sha256(content.encode()).hexdigest()
                with worker.factory() as db, immediate(db):
                    worker.owned(db, id, token)
                    grant = db.get(FolderGrant, grant_id)
                    if not grant or not grant.active:
                        raise AppError("PATH_FORBIDDEN", "Folder access was revoked.", 403)
                    row = db.scalar(
                        select(KnowledgeDocument).where(
                            KnowledgeDocument.grant_id == grant_id, KnowledgeDocument.path == path
                        )
                    )
                    if row and row.digest == digest and not repair:
                        unchanged += 1
                    else:
                        if row is None:
                            row = KnowledgeDocument(
                                grant_id=grant_id,
                                path=path,
                                digest=digest,
                                content=content,
                                updated_at=time.time(),
                            )
                            db.add(row)
                        else:
                            row.digest, row.content, row.updated_at = digest, content, time.time()
                        changed += 1
                worker.checkpoint(
                    id,
                    token,
                    progress=min(95, len(seen)),
                    output=f"Updated {changed} · unchanged {unchanged} · skipped {failed}",
                )
            offset += len(listing["items"])
            if offset >= listing["total"] or len(seen) >= 2000:
                break
    # Only prune vanished entries when the traversal completed, not when stopped or bounded.
    with worker.factory() as db, immediate(db):
        job = worker.owned(db, id, token)
        if not folders and len(seen) < 2000:
            for row in db.scalars(
                select(KnowledgeDocument).where(KnowledgeDocument.grant_id == grant_id)
            ):
                if row.path not in seen:
                    db.delete(row)
        job.output = f"Index complete: {changed} updated, {unchanged} unchanged, {failed} skipped."
        if len(seen) >= 2000:
            job.output += " File limit reached; choose a narrower folder."
        job.state, job.progress, job.claim_token, job.updated_at = (
            "succeeded",
            100,
            None,
            time.time(),
        )


def retrieve(db, config, question, grant_id=None):
    terms = set(tokens(question))
    qvector = vector(question)
    filters = [FolderGrant.active.is_(True)]
    if grant_id is not None:
        filters.append(FolderGrant.id == grant_id)
    rows = db.scalars(
        select(KnowledgeDocument)
        .join(FolderGrant, FolderGrant.id == KnowledgeDocument.grant_id)
        .where(*filters)
        .limit(2000)
    )
    candidates = []
    for row in rows:
        # Recheck actual path and contents. Revoked, deleted and modified sources never leak.
        try:
            live = FileService(db, config).preview(row.grant_id, row.path)["content"]
        except AppError:
            continue
        if hashlib.sha256(live.encode()).hexdigest() != row.digest:
            continue
        for offset, passage in passages(row.content):
            lexical = len(terms.intersection(tokens(passage))) / max(1, len(terms))
            semantic = cosine(qvector, vector(passage))
            score = 0.65 * lexical + 0.35 * semantic
            if score >= 0.12:
                candidates.append(
                    {
                        "path": row.path,
                        "grant_id": row.grant_id,
                        "offset": offset,
                        "passage": passage,
                        "score": round(score, 4),
                        "keyword_score": round(lexical, 4),
                        "vector_score": round(semantic, 4),
                    }
                )
    candidates.sort(key=lambda x: x["score"], reverse=True)
    sources = []
    for candidate in candidates:
        if len(sources) == 6:
            break
        if not any(
            candidate["path"] == s["path"]
            and candidate["grant_id"] == s["grant_id"]
            and abs(candidate["offset"] - s["offset"]) < 1000
            for s in sources
        ):
            sources.append(candidate)
    numbers = {
        s["path"]: sorted(set(re.findall(r"(?:USD|INR|\$|₹)\s*[\d,.]+", s["passage"])))
        for s in sources
    }
    conflicting = [{"path": path, "values": values} for path, values in numbers.items() if values]
    contradiction = len(conflicting) > 1 and len({tuple(c["values"]) for c in conflicting}) > 1
    return {
        "found": bool(sources),
        "answer": (
            "Relevant source passages are shown below. Compare their claims before drawing a conclusion."
            if sources
            else "I could not find matching evidence in your current allowed, indexed files."
        ),
        "sources": sources,
        "possible_conflict": conflicting if contradiction else [],
        "method": "Keyword overlap + local synonym-expanded term-vector cosine, reranked by weighted score.",
    }
