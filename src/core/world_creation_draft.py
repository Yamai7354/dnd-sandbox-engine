"""Persistent adaptive world-creation draft, lore import, and atomic review (DND-068–DND-071).

Guarantees:
- Drafts are versioned and scoped independently of any active gameplay save.
- Each decision records ``status`` (``defined`` | ``inherited`` | ``delegated`` |
  ``excluded`` | ``hidden`` | ``unresolved``) and ``origin`` provenance.
- Missing/unresolved required decisions block compilation; excluded sections never
  silently reappear.
- Imported lore Markdown/TXT is treated strictly as data (bounded UTF-8), never as
  executable instructions.
- Public review summary excludes ``hidden`` secrets; private author preview is
  returned separately.
- Atomic compile binds to the exact ``draft_hash`` / ``revision`` and never swaps
  an active save on failure.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import time
from typing import Any, Literal

from pydantic import BaseModel, Field

from .catalog_db import CatalogDB, QUESTION_TAXONOMY
from .fantasy_constraints import (
    GENRE_TEMPLATES,
    WorldConstraints,
    get_genre_template,
    validate_world_constraints,
)
from .session_store import scoped_get, scoped_set
from .world_compiler import compile_blueprint_to_session
from .world_genesis import run_staged_genesis

DecisionStatus = Literal["defined", "inherited", "delegated", "excluded", "hidden", "unresolved"]

_DRAFTS_KEY = "world_creation_drafts"
MAX_LORE_BYTES = 64_000


class CreationDecision(BaseModel):
    key: str
    value: Any = None
    status: DecisionStatus = "unresolved"
    origin: str = "system"  # e.g. "player", "template:heroic", "lore_import", "delegated"
    note: str = ""


class LoreFact(BaseModel):
    section: str
    fact_text: str
    provenance: str = "lore_import"
    conflict: str | None = None


class WorldCreationDraft(BaseModel):
    draft_id: str
    campaign_id: str
    revision: int = 1
    genre_template_id: str = "heroic"
    branch_mode: Literal["standard", "custom", "random", "unknown_variant"] = "standard"
    concept: str = ""
    style: str = ""
    seed: int = 2026
    profile: Literal["compact", "standard", "expansive"] = "standard"
    constraints: WorldConstraints = Field(default_factory=lambda: get_genre_template("heroic"))
    decisions: dict[str, CreationDecision] = Field(default_factory=dict)
    raw_lore_text: str = ""
    extracted_lore_facts: list[LoreFact] = Field(default_factory=list)
    updated_at: float = Field(default_factory=time.time)

    def draft_hash(self) -> str:
        payload = {
            "draft_id": self.draft_id,
            "revision": self.revision,
            "genre_template_id": self.genre_template_id,
            "branch_mode": self.branch_mode,
            "concept": self.concept,
            "style": self.style,
            "seed": self.seed,
            "profile": self.profile,
            "constraints": self.constraints.model_dump(),
            "decisions": {k: v.model_dump() for k, v in sorted(self.decisions.items())},
            "raw_lore_text": self.raw_lore_text,
            "lore_facts": [f.model_dump() for f in self.extracted_lore_facts],
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]

    def public_summary(self) -> dict[str, Any]:
        """Player-safe review summary omitting ``hidden`` decisions."""
        visible_decisions = {
            k: v.model_dump()
            for k, v in sorted(self.decisions.items())
            if v.status != "hidden"
        }
        hidden_count = sum(1 for v in self.decisions.values() if v.status == "hidden")
        unresolved_required = [
            k for k, v in sorted(self.decisions.items()) if v.status == "unresolved"
        ]
        check = validate_world_constraints(self.constraints, requested_text=f"{self.concept} {self.style}")
        return {
            "draft_id": self.draft_id,
            "revision": self.revision,
            "draft_hash": self.draft_hash(),
            "genre_template_id": self.genre_template_id,
            "branch_mode": self.branch_mode,
            "concept": self.concept,
            "style": self.style,
            "seed": self.seed,
            "profile": self.profile,
            "constraints": self.constraints.model_dump(),
            "decisions": visible_decisions,
            "hidden_secret_count": hidden_count,
            "unresolved_keys": unresolved_required,
            "validation": check,
            "can_compile": check["valid"] and len(unresolved_required) == 0 and bool(self.concept.strip()) and not any(f.conflict for f in self.extracted_lore_facts),
        }

    def author_preview(self) -> dict[str, Any]:
        """Explicitly separated private author preview including ``hidden`` decisions."""
        summary = self.public_summary()
        summary["hidden_decisions"] = {
            k: v.model_dump()
            for k, v in sorted(self.decisions.items())
            if v.status == "hidden"
        }
        summary["lore_facts"] = [f.model_dump() for f in self.extracted_lore_facts]
        return summary


def create_draft(
    *,
    campaign_id: str,
    draft_id: str | None = None,
    genre_template_id: str = "heroic",
    branch_mode: Literal["standard", "custom", "random", "unknown_variant"] = "standard",
    concept: str = "",
    style: str = "",
    seed: int = 2026,
) -> WorldCreationDraft:
    """Create a fresh versioned creation draft seeded from a genre template."""
    did = draft_id or f"DRF-{hashlib.sha256(f'{campaign_id}:{seed}:{time.time()}'.encode()).hexdigest()[:10].upper()}"
    if genre_template_id in GENRE_TEMPLATES:
        constraints = get_genre_template(genre_template_id)
    else:
        constraints = get_genre_template("heroic").model_copy(
            update={"template_id": "unknown_variant", "genre_label": genre_template_id}
        )
        branch_mode = "unknown_variant"

    decisions: dict[str, CreationDecision] = {
        "biome": CreationDecision(
            key="biome",
            value="Tidal Harbor" if genre_template_id == "exploration" else "Border Timberland",
            status="inherited" if branch_mode == "standard" else "unresolved",
            origin=f"template:{constraints.template_id}",
        ),
        "settlement": CreationDecision(
            key="settlement",
            value="Market Port" if genre_template_id in ("intrigue", "exploration") else "Watch Hamlet",
            status="inherited" if branch_mode == "standard" else "unresolved",
            origin=f"template:{constraints.template_id}",
        ),
        "factions": CreationDecision(
            key="factions",
            value="Trade Guild vs Shadow Brokers" if genre_template_id == "intrigue" else "Border Watch vs Shadow Brokers",
            status="inherited" if branch_mode == "standard" else "unresolved",
            origin=f"template:{constraints.template_id}",
        ),
        "magic_tradition": CreationDecision(
            key="magic_tradition",
            value=constraints.allowed_magic_traditions[0] if constraints.allowed_magic_traditions else None,
            status="inherited" if (branch_mode == "standard" and constraints.magic_level != "none") else ("excluded" if constraints.magic_level == "none" else "unresolved"),
            origin=f"template:{constraints.template_id}",
        ),
        "tone": CreationDecision(
            key="tone",
            value=style or constraints.tone,
            status="defined" if style else "inherited",
            origin="player" if style else f"template:{constraints.template_id}",
        ),
    }

    if branch_mode == "random":
        rng = random.Random(f"draft:{seed}")
        biomes = ["Tidal Harbor", "Fogbound Moor", "Highland Pass", "Border Timberland", "Sunken Fen"]
        settlements = ["Market Port", "Watch Hamlet", "Garrison Keep", "Cloister Town"]
        decisions["biome"] = CreationDecision(key="biome", value=rng.choice(biomes), status="delegated", origin="random_inspiration")
        decisions["settlement"] = CreationDecision(key="settlement", value=rng.choice(settlements), status="delegated", origin="random_inspiration")
        decisions["factions"] = CreationDecision(key="factions", value="Trade Guild vs Wilderness Keepers", status="delegated", origin="random_inspiration")
        decisions["magic_tradition"] = CreationDecision(
            key="magic_tradition",
            value=constraints.allowed_magic_traditions[0] if constraints.allowed_magic_traditions else None,
            status="delegated" if constraints.allowed_magic_traditions else "excluded",
            origin="random_inspiration",
        )
        if not concept:
            concept = f"A {constraints.genre_label} world centered on a {decisions['settlement'].value.lower()} in a {decisions['biome'].value.lower()}."

    return WorldCreationDraft(
        draft_id=did,
        campaign_id=campaign_id,
        genre_template_id=genre_template_id,
        branch_mode=branch_mode,
        concept=concept,
        style=style,
        seed=seed,
        constraints=constraints,
        decisions=decisions,
    )


def update_decision(
    draft: WorldCreationDraft,
    key: str,
    *,
    value: Any = None,
    status: DecisionStatus = "defined",
    origin: str = "player",
    note: str = "",
) -> WorldCreationDraft:
    """Update one typed decision and bump the draft revision."""
    updated = draft.model_copy(deep=True)
    updated.decisions[key] = CreationDecision(key=key, value=value, status=status, origin=origin, note=note)
    if key == "magic_tradition":
        if status == "excluded":
            updated.constraints.magic_level = "none"
            updated.constraints.allowed_magic_traditions = []
        elif value and status in ("defined", "inherited", "delegated"):
            updated.constraints.allowed_magic_traditions = [str(value)]
            if updated.constraints.magic_level == "none":
                updated.constraints.magic_level = "low"
    if key == "tone" and value and status in ("defined", "inherited", "delegated"):
        updated.constraints.tone = str(value)
    updated.revision += 1
    updated.updated_at = time.time()
    return updated


def derive_next_questions(
    draft: WorldCreationDraft,
    *,
    catalog_db: CatalogDB | None = None,
) -> list[dict[str, Any]]:
    """DND-069: catalog-driven adaptive question selection omitting answered/excluded categories."""
    excluded = {c.lower() for c in draft.constraints.excluded_categories}
    taxonomy = catalog_db.get_question_taxonomy() if catalog_db is not None else dict(QUESTION_TAXONOMY)
    questions: list[dict[str, Any]] = []
    key_to_type = {
        "biome": "Biome",
        "settlement": "Settlement",
        "factions": "FactionArchetype",
        "magic_tradition": "MagicTradition",
    }
    for key, ntype in key_to_type.items():
        dec = draft.decisions.get(key)
        if dec and dec.status in ("defined", "inherited", "delegated", "excluded", "hidden"):
            continue
        meta = taxonomy.get(ntype, {})
        if meta.get("category", "") in excluded:
            continue
        examples: list[str] = []
        if catalog_db is not None:
            examples = [r["label"] for r in catalog_db.search(node_type=ntype, limit=4)]
        questions.append(
            {
                "key": key,
                "node_type": ntype,
                "required": bool(meta.get("required_for_world", False)),
                "prompt": meta.get("prompt_hint") or f"Describe {key}.",
                "examples": examples,
                "allow_delegate": True,
                "allow_exclude": not bool(meta.get("required_for_world", False)),
            }
        )
    return questions


def import_lore_markdown(draft: WorldCreationDraft, markdown_text: str) -> dict[str, Any]:
    """DND-070: parse bounded UTF-8 Markdown/TXT lore as data with provenance and conflict report."""
    raw = (markdown_text or "").encode("utf-8")
    if len(raw) > MAX_LORE_BYTES:
        raise ValueError(f"Lore text exceeds {MAX_LORE_BYTES} byte limit.")
    text = raw.decode("utf-8", errors="replace")
    updated = draft.model_copy(deep=True)
    updated.raw_lore_text = text

    facts: list[LoreFact] = []
    current_section = "overview"
    section_hits: set[str] = set()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            current_section = re.sub(r"^#+\s*", "", stripped).strip().lower() or "overview"
            section_hits.add(current_section)
            continue
        # Treat text strictly as data; strip bullet markers only
        fact_line = re.sub(r"^[-*]\s+", "", stripped)
        if fact_line:
            conflict = None
            lower = fact_line.lower()
            if updated.constraints.magic_level == "none" and any(w in lower for w in ("wizard tower", "arcane guild", "spellcaster")):
                conflict = "Lore mentions active magic while constraints set magic_level='none'."
            facts.append(LoreFact(section=current_section, fact_text=fact_line[:400], provenance=f"lore:{current_section}", conflict=conflict))

    updated.extracted_lore_facts = facts
    updated.revision += 1
    updated.updated_at = time.time()

    coverage = {
        "has_biome": any("biome" in s or "geography" in s or "region" in s for s in section_hits),
        "has_settlement": any("town" in s or "city" in s or "settlement" in s or "harbor" in s for s in section_hits),
        "has_factions": any("faction" in s or "guild" in s or "power" in s for s in section_hits),
        "has_magic": any("magic" in s or "ritual" in s or "spell" in s for s in section_hits),
    }
    conflicts = [f.model_dump() for f in facts if f.conflict]
    return {
        "draft": updated,
        "fact_count": len(facts),
        "coverage": coverage,
        "conflicts": conflicts,
    }


def save_draft(db, campaign_id: str, draft: WorldCreationDraft, *, commit: bool = True) -> None:
    drafts = scoped_get(db, campaign_id, "__creation_drafts__", _DRAFTS_KEY, {}) or {}
    drafts[draft.draft_id] = draft.model_dump()
    scoped_set(db, campaign_id, "__creation_drafts__", _DRAFTS_KEY, drafts, commit=commit)


def load_draft(db, campaign_id: str, draft_id: str) -> WorldCreationDraft | None:
    drafts = scoped_get(db, campaign_id, "__creation_drafts__", _DRAFTS_KEY, {}) or {}
    raw = drafts.get(draft_id)
    return WorldCreationDraft.model_validate(raw) if isinstance(raw, dict) else None


def compile_approved_draft(
    db,
    draft: WorldCreationDraft,
    *,
    expected_draft_hash: str,
    catalog_db: CatalogDB | None = None,
    target_world_id: str | None = None,
) -> dict[str, Any]:
    """DND-071: atomically compile an approved draft only if hash matches and no blockers exist."""
    actual_hash = draft.draft_hash()
    if expected_draft_hash != actual_hash:
        raise ValueError(f"Draft hash mismatch: expected '{expected_draft_hash}', actual '{actual_hash}'.")
    summary = draft.public_summary()
    if not summary["can_compile"]:
        raise ValueError(
            f"Draft cannot compile: unresolved={summary['unresolved_keys']}, errors={summary['validation']['errors']}"
        )
    bp = build_approved_blueprint(draft, catalog_db=catalog_db, world_id=target_world_id)
    return compile_blueprint_to_session(
        db,
        bp,
        campaign_id=draft.campaign_id,
        world_id=target_world_id or bp.world_id,
        allow_overwrite=False,
    )


def build_approved_blueprint(draft: WorldCreationDraft, *, catalog_db=None, world_id=None):
    """Materialize reviewed deterministic choices into a playable blueprint."""
    if not draft.public_summary()["can_compile"]:
        raise ValueError("Draft has unresolved decisions or lore conflicts")
    constraints = draft.constraints.model_copy(deep=True)
    decisions = {k: d for k, d in draft.decisions.items() if d.status not in ("hidden", "excluded", "unresolved")}
    magic = draft.decisions.get("magic_tradition")
    if magic and magic.status == "excluded":
        constraints.magic_level = "none"
        constraints.allowed_magic_traditions = []
    elif magic and magic.value:
        constraints.allowed_magic_traditions = [str(magic.value)]
    tone = decisions.get("tone")
    if tone and tone.value:
        constraints.tone = str(tone.value)
    bp, _ = run_staged_genesis(concept=draft.concept, style=draft.style, seed=draft.seed,
                              profile=draft.profile, constraints=constraints, catalog_db=catalog_db)
    if world_id:
        bp.world_id = world_id
    region = next(l for l in bp.locations if l.tier == "region")
    start = next(l for l in bp.locations if l.location_id == bp.starting_location_id)
    replacements = {}
    for key, loc in [("biome", region), ("settlement", start)]:
        decision = decisions.get(key)
        if decision and decision.value:
            replacements[loc.name] = str(decision.value)
            loc.name = str(decision.value)
            loc.description = f"{loc.name} in {bp.name}."
    faction = decisions.get("factions")
    if faction and faction.value:
        names = str(faction.value).split(" vs ")
        for fac, name in zip(bp.factions, names):
            replacements[fac.name] = name.strip()
            fac.name = name.strip()
    for obj in [*bp.factions, *bp.actors, *bp.quests, *bp.populations]:
        for field in ("goal", "summary", "name"):
            val = getattr(obj, field, None)
            if isinstance(val, str):
                for old, new in replacements.items():
                    val = val.replace(old, new)
                setattr(obj, field, val)
    bp.metadata["creation_draft_hash"] = draft.draft_hash()
    bp.metadata["creation_decisions"] = {k: d.model_dump() for k, d in draft.decisions.items()}
    bp.metadata["lore_facts"] = [f.model_dump() for f in draft.extracted_lore_facts]
    return bp
