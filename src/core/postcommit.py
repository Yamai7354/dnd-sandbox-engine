"""Durable, scoped postcommit work ledger. No gameplay effects are applied here."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from typing import Any, Literal

from pydantic import BaseModel, Field

from .session_store import scoped_get, scoped_set

_KEY = "postcommit_jobs"
TERMINAL = {"completed", "skipped", "superseded"}


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


class PostcommitJob(BaseModel):
    job_id: str
    event_id: str
    branch: int
    revision: int
    world_time: int
    kind: Literal["admission", "memory_projection", "governance", "kg_projection"]
    depends_on: list[str] = Field(default_factory=list)
    payload: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] = Field(default_factory=dict)
    status: Literal["pending", "running", "completed", "failed", "skipped", "superseded", "blocked"] = "pending"
    attempts: int = 0
    error: str = ""
    updated_at: str = Field(default_factory=timestamp)


def load_jobs(db, cid, wid) -> list[PostcommitJob]:
    return [PostcommitJob.model_validate(j) for j in scoped_get(db, cid, wid, _KEY, []) or []]


def save_jobs(db, cid, wid, jobs, *, commit=True):
    # Retain all unfinished jobs; only trim old terminal audit history.
    terminal = [j for j in jobs if j.status in TERMINAL]
    keep = {j.job_id for j in terminal[-500:]} | {dep for j in jobs if j.status not in TERMINAL for dep in j.depends_on}
    scoped_set(db, cid, wid, _KEY, [j.model_dump() for j in jobs if j.status not in TERMINAL or j.job_id in keep], commit=commit)


def put_job(db, cid, wid, job, *, commit=True):
    jobs = load_jobs(db, cid, wid)
    for i, old in enumerate(jobs):
        if old.job_id == job.job_id:
            jobs[i] = job
            break
    else:
        jobs.append(job)
    job.updated_at = timestamp()
    save_jobs(db, cid, wid, jobs, commit=commit)


def enqueue(db, cid, wid, *, event_id, branch, revision, world_time, governance=None, admission=None):
    """Stage all work in the caller's canonical transaction. Never commits."""
    jobs = load_jobs(db, cid, wid)
    existing = {j.job_id: j for j in jobs}
    created = []
    def add(kind, payload, deps=()):
        jid = sha256(f"{cid}:{wid}:{branch}:{event_id}:{kind}".encode()).hexdigest()[:32]
        job = existing.get(jid)
        if job is None:
            job = PostcommitJob(job_id=jid, event_id=event_id, branch=branch, revision=revision,
                                world_time=world_time, kind=kind, payload=payload, depends_on=list(deps))
            jobs.append(job)
        created.append(job)
        return jid
    if admission is not None:
        aid = add("admission", admission)
        add("memory_projection", {"turn_id": admission["turn_id"]}, (aid,))
    if governance is not None:
        gid = add("governance", governance)
        add("kg_projection", {}, (gid,))
    save_jobs(db, cid, wid, jobs, commit=False)
    return created


def snapshot(db, cid, wid, branch):
    jobs = load_jobs(db, cid, wid)
    rows = []
    counts = {}
    for job in jobs:
        status = "superseded" if job.branch != branch and job.status not in TERMINAL else job.status
        if job.branch == branch:
            counts[status] = counts.get(status, 0) + 1
        rows.append({**job.model_dump(exclude={"payload", "result"}), "status": status,
                     "outcome": {k: job.result[k] for k in ("indexed", "vector_status", "projected", "failed", "reason", "promote", "proposals_committed", "proposals_rejected", "causal_events", "consequence_events") if k in job.result}})
    recent = {r["job_id"] for r in rows[-100:]}
    return {"counts": counts, "jobs": list(reversed([r for r in rows if r["job_id"] in recent or r["status"] not in TERMINAL]))}
