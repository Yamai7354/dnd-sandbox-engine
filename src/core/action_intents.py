"""Resolve explicit player commands against the currently visible action affordances."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ActionIntent:
    status: str = "narrative"
    action: str = ""
    entity_id: str = ""
    target: str = ""
    message: str = ""


def _name(value: str) -> str:
    return re.sub(r"^(?:the|a|an)\s+", "", " ".join(value.casefold().split()))


_VERBS = (
    ("travel", r"travel to|go to|walk to|head to"),
    ("report", r"present evidence to|report to"),
    ("learn_recipe", r"learn recipe for|learn to craft|learn recipe"),
    ("talk", r"speak to|talk to|speak with|talk with"),
    ("inspect", r"inspect|examine|look at|read"),
    ("attack", r"attack|strike|fight"),
    ("distract", r"distract"),
    ("observe", r"observe"),
    ("rest", r"rest at|rest in|rest"),
    ("buy", r"buy|purchase"),
    ("craft", r"craft"),
)


def resolve_scene_intent(message: str, scene: dict | None) -> ActionIntent:
    if not scene or message.strip().endswith("?"):
        return ActionIntent()
    prose = re.sub(r"^(?:i\s+(?:want to\s+|will\s+)?|please\s+)", "", message.strip(), flags=re.I)
    prose = prose.rstrip(".!").strip()
    for action, verbs in _VERBS:
        match = re.fullmatch(rf"(?:{verbs})(?:\s+(.+))?", prose, flags=re.I)
        if not match:
            continue
        target = match.group(1) or ""
        candidates = []
        if action == "travel":
            candidates = [("", "travel", str(d)) for d in scene.get("destinations", [])]
        else:
            for entity in scene.get("entities", []):
                for affordance in entity.get("actions", []):
                    aid = affordance["id"]
                    if action == "buy" and aid.startswith("buy:"):
                        item = next((i for i in entity.get("listings", []) if i["id"] == aid[4:]), None)
                        if item:
                            candidates.append((entity["id"], aid, item["name"]))
                            candidates.append((entity["id"], aid, f'{item["name"]} from {entity["title"]}'))
                    elif aid == action:
                        candidates.append((entity["id"], aid, entity["title"]))
        matching = [c for c in candidates if not target or _name(c[2]) == _name(target)]
        unique = {(eid, aid): title for eid, aid, title in matching}
        # Destination IDs are absent: keep distinct travel names.
        if action == "travel":
            unique = {(title, aid): title for _, aid, title in matching}
        if len(unique) == 1:
            (eid, aid), title = next(iter(unique.items()))
            return ActionIntent("matched", aid, eid if action != "travel" else "", title)
        options = ", ".join(dict.fromkeys(t for _, _, t in candidates))
        return ActionIntent("clarify", action, message=(
            f"Which {action} target do you mean? Available: {options}." if len(unique) > 1
            else f"That {action} target is not available here." + (f" Available: {options}." if options else "")
        ))
    return ActionIntent()
