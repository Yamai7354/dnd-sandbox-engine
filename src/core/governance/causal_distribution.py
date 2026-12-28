"""Deliver resolved evidence with situated recipients; never select a second batch."""
from __future__ import annotations
from ..causal_events import pending_events, finish_events
from ..ecology import creature_context
from ..architecture_observer import observe
from .contracts import AgentRole
from .cognition import (load_cognition_profiles, save_cognition_profiles, migrate_npc_to_profile,
    perceive_event, adapt_from_experience, compute_actor_pressure, assign_tier)


def visible_to(actor,event):
    return bool(event.discoverable and (actor.npc_id in event.affected_entities or
        (event.location and actor.location and event.location.casefold()==actor.location.casefold())))


def faction_relevant(fac,actors,event):
    targets={x.casefold() for x in event.affected_entities}
    direct=bool(targets & {fac.faction_id.casefold(),fac.name.casefold(),*(op.op_id.casefold() for op in fac.operations)})
    if direct:
        # An organization may receive its own explicitly addressed private operation.
        return True
    return event.discoverable and any(a.status=="active" and a.faction.casefold() in {fac.faction_id.casefold(),fac.name.casefold()}
                                     and visible_to(a,event) for a in actors)


def story_worthy(event):
    if not event.discoverable or event.source in ("world_wait","world_tick","rest","travel"):
        return False
    if event.kind in ("scheduled","clock_consequence","faction_action","quest_transition"):
        return True
    if event.source=="ecology":
        return "scarcity" in event.title.casefold()
    if event.kind=="player_action":
        return bool(event.interaction_kind) or any(word in (event.title+" "+event.detail).casefold() for word in
            ("missing","stolen","sabotage","attack","clue","beacon","manifest","wreck","threat","ambush","secret","cipher","victory","defeat","flee","quest"))
    return False


def priority(row, actor_id=""):
    # Strong situated evidence wins over routine observations or the activity pulse.
    event=row.event
    return (0 if row.pulse else 1, int(story_worthy(event)), int(actor_id in event.affected_entities),
            int(bool(event.interaction_kind)), event.resolved_at or 0, event.event_id)


def deliver_pending(db,cid,wid,sim,rec,switches,dispatcher,*,batch_id,excluded_roles=frozenset(),
                    initial=True, fallback_event=None):
    """Atomic checkpoint caller owns commit. Return jobs; do not execute or select."""
    rows=pending_events(db,cid,wid,rec.branch_generation)
    profiles=load_cognition_profiles(db,cid,wid)
    samples=[]; claims=exposures=0
    subscriptions={r.event.event_id:[] for r in rows}
    for row in rows:
        row.batch_id=batch_id
        row.recipients={"actors":[],"factions":[],"quest":[],"story":[],"scheduled":[]}
        row.status="shadow" if switches.mode=="shadow" else "delivered"
        if row.depth>switches.max_causal_depth:
            row.reason="causal_depth_limit: evidence only"
        elif row.pulse:
            row.reason="activity pulse, not world evidence"
    eligible=[r for r in rows if r.depth<=switches.max_causal_depth]
    pulse=next((r for r in eligible if r.pulse and fallback_event and r.event.event_id in (fallback_event.event_id,f"pulse:{fallback_event.event_id}")),None)
    for actor in sim.npc_actors:
        kind=actor.role.split(":",1)[1] if actor.role.startswith("creature:") else "humanoid"
        if kind not in ("animal","intelligent_creature","humanoid"): kind="animal"
        if actor.npc_id not in profiles: profiles[actor.npc_id]=migrate_npc_to_profile(actor,kind=kind)
        prof=profiles[actor.npc_id]
        if actor.role.startswith("creature:"): prof.kind=kind
        if actor.status!="active" and not (actor.creature_state=="retreated" and any(actor.npc_id in r.event.affected_entities for r in rows)):
            continue
        ecological=creature_context(sim,actor) if actor.species_id else None
        if actor.species_id and ecological is None: continue
        if ecological and initial:
            prof.needs["resources"]=ecological["hunger"]
            prof.needs["safety"]=max(1-ecological["hp_ratio"],prof.needs.get("safety",0)*0.8)
        observed=[]
        for row in rows:
            ev=row.event
            if row.pulse: continue
            if switches.use_subjective_knowledge:
                if not visible_to(actor,ev): continue
                row.recipients["actors"].append(actor.npc_id)
                observed.append(row)
                if ev.event_id in prof.experience_refs: continue
                if ecological and ev.interaction_kind=="attack" and actor.npc_id in ev.affected_entities:
                    prof.needs["safety"]=max(0.9,prof.needs["safety"])
                    adapt_from_experience(prof,target_id="player",disposition_delta=-0.25,routine="avoid_player")
                if perceive_event(prof,actor.location,ev,world_time=ev.resolved_at if ev.resolved_at is not None else sim.world_time):
                    claims+=1
            else:
                if not ev.discoverable: continue
                # Preserve deliberate ablation (public evidence without locality), never private agent intentions.
                exposures+=1; observed.append(row); row.recipients["actors"].append(actor.npc_id)
        pressure=compute_actor_pressure(prof,has_new_evidence=bool(observed))
        prof.tier=assign_tier(pressure,active_threshold=switches.active_pressure_threshold,
                              prominent_threshold=switches.prominent_pressure_threshold,adaptive=switches.use_adaptive_activation)
        samples.append({"actor_id":actor.npc_id,"pressure":pressure,"tier":prof.tier,"new_evidence":bool(observed),
                        "needs":dict(prof.needs),"mechanical_ability":dict(prof.mechanical_ability),
                        "belief_count":len(prof.beliefs.claims),"experience_count":len(prof.experience_refs),"routine_count":len(prof.learned_routines)})
        if initial and actor.status=="active" and switches.effective_mode("actor")!="disabled" and AgentRole.ACTOR not in excluded_roles:
            choice=max((r for r in observed if r in eligible),key=lambda r:priority(r,actor.npc_id),default=pulse)
            if choice: subscriptions[choice.event.event_id].append((actor.npc_id,AgentRole.ACTOR,pressure))
    if switches.use_domain_coordination:
        for fac in sim.faction_states:
            relevant=[r for r in rows if not r.pulse and faction_relevant(fac,sim.npc_actors,r.event)]
            for row in relevant: row.recipients["factions"].append(fac.faction_id)
            if switches.effective_mode("faction")=="disabled" or AgentRole.FACTION in excluded_roles: continue
            choices=[r for r in relevant if r in eligible and (initial or story_worthy(r.event))]
            choice=max(choices,key=lambda r:priority(r,fac.faction_id),default=pulse if initial else None)
            if choice: subscriptions[choice.event.event_id].append((fac.faction_id,AgentRole.FACTION,0.7))
        for row in eligible:
            ev=row.event
            if row.pulse: continue
            worthy=story_worthy(ev)
            quest_match=ev.discoverable and ev.kind=="player_action" and ev.source!="travel" and any(
                q.status=="offered" and (q.quest_id in ev.affected_entities or bool(set(q.related_entities)&set(ev.affected_entities))
                    or q.title.casefold() in (ev.title+" "+ev.detail).casefold()) for q in sim.quest_records)
            if worthy and switches.effective_mode("story")!="disabled":
                subscriptions[ev.event_id].append(("story_mgr",AgentRole.STORY,0.85)); row.recipients["story"].append("story_mgr")
            if (worthy or quest_match) and switches.effective_mode("quest")!="disabled" and ev.kind!="quest_transition":
                subscriptions[ev.event_id].append(("quest_mgr",AgentRole.QUEST,0.85)); row.recipients["quest"].append("quest_mgr")
    from .scheduler import load_jobs
    enqueued=[]
    for row in rows:
        subs=subscriptions[row.event.event_id]
        if row.pulse:
            already={(j.agent_id,j.role) for j in load_jobs(db,cid,wid)
                     if j.branch_generation==rec.branch_generation and j.status in ("pending","deferred","running")}
            subs=[(agent,role,pressure) for agent,role,pressure in subs if (agent,role) not in already]
        row.recipients["scheduled"]=[f"{role.value}:{agent}" for agent,role,_ in subs]
        if subs:
            enqueued.extend(dispatcher.enqueue_from_event(db,cid,wid,row.event,subscribers=subs,
                branch_generation=rec.branch_generation,causal_depth=row.depth,world_time=sim.world_time,commit=False))
        if not any(row.recipients.values()) and not row.reason: row.reason="no eligible recipients"
    if switches.mode!="shadow":
        save_cognition_profiles(db,cid,wid,profiles,commit=False)
    finish_events(db,cid,wid,rec.branch_generation,rows)
    observe("causal_distribution", events=len(rows), claims=claims, phase="initial" if initial else "consequences",
            routed=sum(bool(r.recipients["scheduled"]) for r in rows), event_ids=[r.event.event_id for r in rows])
    return profiles,samples,claims,exposures,enqueued,rows
