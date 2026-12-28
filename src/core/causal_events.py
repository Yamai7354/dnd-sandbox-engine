"""Branch-scoped causal event ledger for NOESIS gameplay, not a second simulator."""
from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field
from .living_world import WorldEvent
from .session_store import scoped_get, scoped_set

_KEY = "causal_event_ledger"


class CausalEvent(BaseModel):
    event: WorldEvent
    branch: int
    revision: int
    depth: int = 0
    parents: list[str] = Field(default_factory=list)
    pulse: bool = False
    status: Literal["pending", "delivered", "shadow", "suppressed"] = "pending"
    batch_id: str = ""
    recipients: dict[str, list[str]] = Field(default_factory=dict)
    reason: str = ""


def load_events(db, cid, wid):
    return [CausalEvent.model_validate(row) for row in scoped_get(db,cid,wid,_KEY,[]) or []]


def save_events(db,cid,wid,rows,*,commit=False):
    # Pending evidence is never evicted; delivered identities retained for dedupe
    # and causal parent depths through the lifetime of the local world.
    scoped_set(db,cid,wid,_KEY,[row.model_dump(mode="json") for row in rows],commit=commit)


def stage_events(db,cid,wid,*,branch,revision,events,parents=(),pulse=False):
    """Called within the transaction that commits the originating event."""
    rows=load_events(db,cid,wid)
    known={r.event.event_id:r for r in rows if r.branch==branch}
    depth=max((known[p].depth+1 for p in parents if p in known),default=1 if parents else 0)
    added=[]
    for event in events:
        event=WorldEvent.model_validate(event)
        if event.status!="resolved":
            raise ValueError("Unresolved event cannot enter causal ledger")
        if event.event_id in known:
            prior=known[event.event_id]
            if prior.event.model_dump(exclude={"branch_generation"})!=event.model_dump(exclude={"branch_generation"}):
                raise ValueError(f"Conflicting causal event identity: {event.event_id}")
            continue
        row=CausalEvent(event=event,branch=branch,revision=revision,depth=depth,parents=list(parents),pulse=pulse)
        rows.append(row); known[event.event_id]=row; added.append(row)
    if added:
        save_events(db,cid,wid,rows)
    return added


def pending_events(db,cid,wid,branch):
    return [r for r in load_events(db,cid,wid) if r.branch==branch and r.status=="pending"]


def finish_events(db,cid,wid,branch,delivered):
    updates={r.event.event_id:r for r in delivered}
    rows=load_events(db,cid,wid)
    save_events(db,cid,wid,[updates.get(r.event.event_id,r) if r.branch==branch else r for r in rows])


def suppress_pending(db,cid,wid,branch,batch_id,reason):
    rows=pending_events(db,cid,wid,branch)
    for row in rows:
        row.status="suppressed"; row.batch_id=batch_id; row.reason=reason
    finish_events(db,cid,wid,branch,rows)
    return len(rows)


def snapshot(db,cid,wid,branch):
    rows=load_events(db,cid,wid)
    counts={}
    items=[]
    for row in rows:
        status="superseded" if row.branch!=branch and row.status=="pending" else row.status
        if row.branch==branch:
            counts[status]=counts.get(status,0)+1
        items.append({"event_id":row.event.event_id,"title":row.event.title,"kind":row.event.kind,
                      "source":row.event.source,"world_time":row.event.resolved_at,"discoverable":row.event.discoverable,
                      "branch":row.branch,"revision":row.revision,"depth":row.depth,"parents":row.parents,
                      "pulse":row.pulse,"status":status,"batch_id":row.batch_id,"recipients":row.recipients,"reason":row.reason})
    recent={(r["branch"],r["event_id"]) for r in items[-100:]}
    return {"counts":counts,"events":list(reversed([r for r in items if r["status"]=="pending" or (r["branch"],r["event_id"]) in recent]))}
