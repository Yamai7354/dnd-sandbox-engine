"""World-specific template inheritance, pinned snapshots, and isolated instances (DND-065).

Design guarantees:
- Catalog templates are read-only origins. World templates inherit allowed properties
  and store an immutable snapshot pinned to ``origin_catalog_version``.
- Editing the catalog later NEVER mutates existing saved worlds.
- Runtime instances (e.g., two Ashwood Spears or two worlds with the same display name)
  are always isolated by ``(world_id, instance_id)``.
- Private/world-local templates are never promoted to a personal or shared library
  unless explicitly requested via ``promote_to_personal_library()``.
"""

from __future__ import annotations

import hashlib
import time
from typing import Any, Literal

from pydantic import BaseModel, Field

from .catalog_db import CatalogDB
from .session_store import scoped_get, scoped_set

_WORLD_TEMPLATES_KEY = "world_template_snapshots"
_CONTENT_INSTANCES_KEY = "world_content_instances"
_PERSONAL_LIBRARY_KEY = "personal_template_library"


def _scoped_hash(prefix: str, *parts: str) -> str:
    raw = "|".join([prefix, *parts])
    return f"{prefix}-{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:12].upper()}"


class WorldTemplateRecord(BaseModel):
    """Immutable versioned template snapshot scoped to a single world."""

    world_template_id: str
    world_id: str
    node_type: str
    category: str
    label: str
    version: int = 1
    origin_catalog_id: str | None = None
    origin_catalog_version: int | None = None
    is_local_original: bool = False
    visibility: Literal["world_local", "personal_library"] = "world_local"
    base_properties: dict[str, Any] = Field(default_factory=dict)
    overrides: dict[str, Any] = Field(default_factory=dict)
    effective_properties: dict[str, Any] = Field(default_factory=dict)
    source_provenance: str = "catalog_inherited"
    created_at: float = Field(default_factory=time.time)


class ContentInstance(BaseModel):
    """Mutable physical/runtime instance referencing a pinned ``WorldTemplateRecord``."""

    instance_id: str
    world_id: str
    world_template_id: str
    label: str
    owner_id: str = ""
    location_id: str = ""
    condition: str = "intact"
    state: dict[str, Any] = Field(default_factory=dict)
    provenance: str = "genesis"
    created_at: float = Field(default_factory=time.time)


def specialize_catalog_template(
    catalog_db: CatalogDB,
    catalog_id: str,
    *,
    world_id: str,
    overrides: dict[str, Any] | None = None,
    label_override: str | None = None,
    allowed_override_keys: set[str] | None = None,
) -> WorldTemplateRecord:
    """Create an immutable pinned world template inheriting from a ``CatalogDB`` entry."""
    origin = catalog_db.get(catalog_id)
    if origin is None:
        raise KeyError(f"Catalog template '{catalog_id}' not found.")
    raw_overrides = dict(overrides or {})
    if allowed_override_keys is not None:
        disallowed = sorted(set(raw_overrides.keys()) - allowed_override_keys)
        if disallowed:
            raise ValueError(f"Disallowed template override keys: {', '.join(disallowed)}")
    base_props = dict(origin.get("properties") or {})
    effective = dict(base_props)
    effective.update(raw_overrides)
    final_label = str(label_override or origin["label"])
    wtid = _scoped_hash("WTPL", world_id, catalog_id, final_label, str(origin.get("template_version", 1)))
    return WorldTemplateRecord(
        world_template_id=wtid,
        world_id=world_id,
        node_type=origin["node_type"],
        category=origin["category"],
        label=final_label,
        version=1,
        origin_catalog_id=origin["catalog_id"],
        origin_catalog_version=int(origin.get("template_version") or 1),
        is_local_original=False,
        visibility="world_local",
        base_properties=base_props,
        overrides=raw_overrides,
        effective_properties=effective,
        source_provenance=f"catalog:{origin['catalog_id']}@v{origin.get('template_version', 1)}",
    )


def create_local_template(
    *,
    world_id: str,
    node_type: str,
    category: str,
    label: str,
    properties: dict[str, Any] | None = None,
    source_provenance: str = "world_original",
) -> WorldTemplateRecord:
    """Create an original world-local template with zero automatic global promotion."""
    wtid = _scoped_hash("WTPL", world_id, "local", node_type, label)
    props = dict(properties or {})
    return WorldTemplateRecord(
        world_template_id=wtid,
        world_id=world_id,
        node_type=node_type,
        category=category,
        label=label,
        version=1,
        origin_catalog_id=None,
        origin_catalog_version=None,
        is_local_original=True,
        visibility="world_local",
        base_properties=props,
        overrides={},
        effective_properties=props,
        source_provenance=source_provenance,
    )


def instantiate_template(
    template: WorldTemplateRecord,
    *,
    instance_suffix: str,
    owner_id: str = "",
    location_id: str = "",
    condition: str = "intact",
    state: dict[str, Any] | None = None,
    provenance: str = "genesis",
) -> ContentInstance:
    """Create an isolated runtime instance bound to ``(world_id, world_template_id)``."""
    iid = _scoped_hash("INST", template.world_id, template.world_template_id, instance_suffix)
    return ContentInstance(
        instance_id=iid,
        world_id=template.world_id,
        world_template_id=template.world_template_id,
        label=template.label,
        owner_id=owner_id,
        location_id=location_id,
        condition=condition,
        state=dict(state or {}),
        provenance=provenance,
    )


def load_world_templates(db, campaign_id: str, world_id: str) -> dict[str, WorldTemplateRecord]:
    raw = scoped_get(db, campaign_id, world_id, _WORLD_TEMPLATES_KEY, {}) or {}
    out: dict[str, WorldTemplateRecord] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            try:
                out[k] = WorldTemplateRecord.model_validate(v)
            except Exception:
                continue
    return out


def save_world_template(db, campaign_id: str, world_id: str, tpl: WorldTemplateRecord, *, commit: bool = True) -> None:
    if tpl.world_id != world_id:
        raise ValueError(f"Template world_id '{tpl.world_id}' does not match target '{world_id}'.")
    existing = scoped_get(db, campaign_id, world_id, _WORLD_TEMPLATES_KEY, {}) or {}
    existing[tpl.world_template_id] = tpl.model_dump()
    scoped_set(db, campaign_id, world_id, _WORLD_TEMPLATES_KEY, existing, commit=commit)


def load_content_instances(db, campaign_id: str, world_id: str) -> dict[str, ContentInstance]:
    raw = scoped_get(db, campaign_id, world_id, _CONTENT_INSTANCES_KEY, {}) or {}
    out: dict[str, ContentInstance] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            try:
                out[k] = ContentInstance.model_validate(v)
            except Exception:
                continue
    return out


def save_content_instance(db, campaign_id: str, world_id: str, inst: ContentInstance, *, commit: bool = True) -> None:
    if inst.world_id != world_id:
        raise ValueError(f"Instance world_id '{inst.world_id}' does not match target '{world_id}'.")
    existing = scoped_get(db, campaign_id, world_id, _CONTENT_INSTANCES_KEY, {}) or {}
    existing[inst.instance_id] = inst.model_dump()
    scoped_set(db, campaign_id, world_id, _CONTENT_INSTANCES_KEY, existing, commit=commit)


def promote_to_personal_library(
    db,
    campaign_id: str,
    world_id: str,
    world_template_id: str,
    *,
    explicit_consent: bool = False,
) -> WorldTemplateRecord:
    """Explicitly copy a world-local template into the campaign's personal reusable library.

    Refuses promotion unless ``explicit_consent=True``. Never touches global ``catalog.db``.
    """
    if not explicit_consent:
        raise PermissionError("Explicit consent is required to promote a local template to the personal library.")
    templates = load_world_templates(db, campaign_id, world_id)
    tpl = templates.get(world_template_id)
    if tpl is None:
        raise KeyError(f"World template '{world_template_id}' not found in '{campaign_id}/{world_id}'.")
    promoted = tpl.model_copy(update={"visibility": "personal_library"})
    lib = scoped_get(db, campaign_id, "__personal_library__", _PERSONAL_LIBRARY_KEY, {}) or {}
    lib[promoted.world_template_id] = promoted.model_dump()
    scoped_set(db, campaign_id, "__personal_library__", _PERSONAL_LIBRARY_KEY, lib, commit=True)
    return promoted


def list_personal_library(db, campaign_id: str) -> list[WorldTemplateRecord]:
    lib = scoped_get(db, campaign_id, "__personal_library__", _PERSONAL_LIBRARY_KEY, {}) or {}
    out: list[WorldTemplateRecord] = []
    if isinstance(lib, dict):
        for v in lib.values():
            try:
                out.append(WorldTemplateRecord.model_validate(v))
            except Exception:
                continue
    return out
