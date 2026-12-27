"""Local artwork registry. Visual state is derived from player-safe world facts.

No provider calls, no filesystem paths from users, and no omniscient prompts.
Registry records are scoped to a world; only explicit library uploads are reusable.
"""
from __future__ import annotations

import hashlib
import io
import time
import uuid
from typing import Any, Literal

from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field

from .database import ArtworkBlob, ArtworkLibraryEntry
from .session_store import scoped_get, scoped_set
from .world_blueprint import WorldBlueprint, stable_id

Kind = Literal["location", "npc", "item", "creature", "hero", "faction"]
KINDS = {"location", "npc", "item", "creature", "hero", "faction"}
MAX_UPLOAD = 8 * 1024 * 1024
MAX_PIXELS = 16_000_000
ART_DIRECTIONS = {
    "fantasy": "cinematic grounded fantasy, textured natural materials",
    "scifi": "cinematic science fiction, believable industrial materials",
    "mystery": "atmospheric mystery, restrained color, realistic period detail",
    "survival": "grounded survival, worn practical materials, natural light",
}


class VisualProfile(BaseModel):
    entity_id: str
    kind: Kind
    name: str
    appearance: str
    art_direction: str
    aspect_ratio: str
    priority: int = 0

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.entity_id}"

    @property
    def prompt(self) -> str:
        framing = {"location": "wide environment concept art", "npc": "individual character portrait",
                   "hero": "individual character portrait", "item": "isolated inventory item on neutral background",
                   "creature": "full-body creature concept art", "faction": "original faction insignia"}[self.kind]
        return (f"Original game artwork for {self.name}. {self.appearance}. {self.art_direction}. "
                f"{framing}, aspect ratio {self.aspect_ratio}, no text, no watermark. "
                "Preserve the supplied visual reference if one exists.")


class ArtworkVersion(BaseModel):
    digest: str
    created_at: int = Field(default_factory=lambda: int(time.time()))
    source: Literal["manual", "library"]


class ArtworkRecord(BaseModel):
    profile: VisualProfile
    versions: list[ArtworkVersion] = Field(default_factory=list)

    @property
    def current(self) -> str | None:
        return self.versions[-1].digest if self.versions else None


def _norm(value: str) -> str:
    return value.strip().casefold()


def visual_profiles(view: dict[str, Any], raw_blueprint: dict | None, living: dict | None) -> list[VisualProfile]:
    """Join *already visible* entities to stable IDs, never expose private fields."""
    bp = WorldBlueprint.model_validate(raw_blueprint) if raw_blueprint else None
    wid = view["world_id"]
    direction = ART_DIRECTIONS.get(bp.laws.genre if bp else "fantasy", "cinematic original world art")
    if bp and bp.laws.tone:
        direction += f", {bp.laws.tone}"
    locs = {_norm(x.name): x.location_id for x in bp.locations} if bp else {}
    npcs = {_norm(x.name): x.actor_id for x in bp.actors} if bp else {}
    for a in (living or {}).get("npc_actors", []):
        if a.get("name") and a.get("npc_id"):
            npcs[_norm(a["name"])] = a["npc_id"]
    factions = {_norm(x.name): x.faction_id for x in bp.factions} if bp else {}
    profiles: list[VisualProfile] = []

    def add(kind: Kind, name: str, eid: str | None, appearance: str, ratio: str, priority: int = 0):
        if name:
            profiles.append(VisualProfile(entity_id=eid or stable_id(kind.upper(), wid, _norm(name)),
                                          kind=kind, name=name, appearance=appearance or name,
                                          art_direction=direction, aspect_ratio=ratio, priority=priority))

    for x in view.get("discovered_locations", []):
        add("location", x["name"], locs.get(_norm(x["name"])), x.get("description") or x.get("kind", "area"),
            "16:9", 100 if x.get("is_current") else 30)
    for x in view.get("visible_npcs", []):
        add("npc", x["name"], npcs.get(_norm(x["name"])), x.get("role") or "Character", "3:4",
            90 if _norm(x.get("location", "")) == _norm(view.get("current_location", "")) else 40)
    for x in view.get("visible_factions", []):
        add("faction", x["name"], factions.get(_norm(x["name"])), "Faction emblem", "1:1", 10)
    char = view.get("character") or {}
    if char.get("name"):
        add("hero", char["name"], char.get("character_id") or char.get("id"),
            "Player hero; " + str(char.get("race", "")) + " " + str(char.get("character_class", "")), "3:4", 100)
    for x in view.get("inventory", {}).get("items", []):
        add("item", x["name"], x.get("id"), str(x.get("item_category", "equipment")), "1:1", 60 if x.get("equipped") else 40)
    # Encounter systems may explicitly record a creature:<template_id> discovery fact.
    # Never enumerate undiscovered creature templates to a player.
    facts = {x.get("key", "").casefold() for x in view.get("discovered_facts", [])}
    if bp:
        for x in bp.creature_templates:
            if f"creature:{x.template_id}".casefold() in facts:
                add("creature", x.name, x.template_id, ", ".join(x.descriptive_traits), "3:4", 70)
    return sorted({p.key: p for p in profiles}.values(), key=lambda p: (-p.priority, p.kind, p.name))


def load_registry(db, cid: str, wid: str) -> dict[str, ArtworkRecord]:
    raw = scoped_get(db, cid, wid, "artwork_registry", {}) or {}
    return {key: ArtworkRecord.model_validate(value) for key, value in raw.items()}


def save_registry(db, cid: str, wid: str, records: dict[str, ArtworkRecord], *, commit: bool = True):
    scoped_set(db, cid, wid, "artwork_registry", {k: v.model_dump() for k, v in records.items()}, commit=commit)


def sync_registry(records: dict[str, ArtworkRecord], profiles: list[VisualProfile]) -> bool:
    changed = False
    for p in profiles:
        if p.key not in records:
            records[p.key] = ArtworkRecord(profile=p)
            changed = True
        elif records[p.key].profile != p:
            # Preserve the first appearance descriptor; changing location/priority does not reinvent an identity.
            old = records[p.key].profile
            updated = old.model_copy(update={"priority": p.priority})
            if updated != old:
                records[p.key].profile = updated
                changed = True
    return changed


def public_record(record: ArtworkRecord) -> dict:
    p = record.profile
    return {**p.model_dump(), "key": p.key, "prompt": p.prompt,
            "status": "ready" if record.current else "pending", "digest": record.current,
            "versions": [v.model_dump() for v in record.versions]}


def ingest_image(db, data: bytes) -> ArtworkBlob:
    """Decode and re-encode supported raster formats, discard metadata and unknown payloads."""
    if not data or len(data) > MAX_UPLOAD:
        raise ValueError("Image must be nonempty and at most 8 MiB.")
    try:
        with Image.open(io.BytesIO(data)) as src:
            if src.format not in {"PNG", "JPEG", "WEBP"} or getattr(src, "is_animated", False):
                raise ValueError("Use a static PNG, JPEG or WebP image.")
            if src.width * src.height > MAX_PIXELS or max(src.size) > 4096:
                raise ValueError("Image exceeds 4096 pixels per side or 16 megapixels.")
            src.load()
            src = ImageOps.exif_transpose(src)
            alpha = "A" in src.getbands() or "transparency" in src.info
            img = src.convert("RGBA" if alpha else "RGB")
            img.info.clear()
            buf = io.BytesIO()
            img.save(buf, format="PNG" if alpha else "JPEG", **({} if alpha else {"quality": 92}))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Invalid or unsupported image.") from exc
    content = buf.getvalue()
    if len(content) > 16 * 1024 * 1024:
        raise ValueError("Normalized image is too large.")
    digest = hashlib.sha256(content).hexdigest()
    existing = db.get(ArtworkBlob, digest)
    if existing:
        return existing
    blob = ArtworkBlob(digest=digest, media_type="image/png" if alpha else "image/jpeg",
                       width=img.width, height=img.height, content=content)
    db.add(blob)
    db.flush()
    return blob


def attach(record: ArtworkRecord, digest: str, source: Literal["manual", "library"]):
    if record.current != digest:
        record.versions.append(ArtworkVersion(digest=digest, source=source))


def library_entries(db, cid: str) -> list[dict]:
    rows = db.query(ArtworkLibraryEntry).filter_by(campaign_id=cid).order_by(ArtworkLibraryEntry.name).all()
    return [{"id": r.id, "name": r.name, "kind": r.kind, "digest": r.digest} for r in rows]


def add_library_entry(db, cid: str, name: str, kind: str, digest: str) -> dict:
    if kind not in KINDS or not name.strip() or len(name) > 120:
        raise ValueError("Provide a name (up to 120 characters) and a valid entity kind.")
    row = db.query(ArtworkLibraryEntry).filter_by(campaign_id=cid, name=name.strip(), kind=kind, digest=digest).first()
    if row is None:
        row = ArtworkLibraryEntry(id=uuid.uuid4().hex, campaign_id=cid, name=name.strip(), kind=kind, digest=digest)
        db.add(row)
        db.flush()
    return {"id": row.id, "name": row.name, "kind": row.kind, "digest": row.digest}
