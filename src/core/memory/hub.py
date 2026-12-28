"""Campaign memory factory — the ONE file in ``dnd`` allowed to hold a bare ``KnowledgeGraphKernel``.

Isolation guarantees so CRS stores are never touched or overwritten:
1. Qdrant collection defaults to ``dnd_kgk_768`` (768-d for google/embeddinggemma-2) and
   ``assert_safe_collection_name`` refuses ``kgk_*`` or ``ape*`` prefixes.
2. Each campaign gets its own directory under ``data/campaigns/<campaign_id>/`` with
   separate ``kgk.db`` (event log) and ``graph.json`` (NetworkX projection).
3. Every namespace is prefixed with ``dnd:`` (``dnd:world:*``, ``dnd:campaign:*``, ``dnd:npc:*``)
   and accessed through KGK's scoped handle.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import networkx as nx
from kgk import KnowledgeGraphKernel, Namespace

DEFAULT_QDRANT_COLLECTION = "dnd_kgk_768"
DEFAULT_VECTOR_SIZE = 768
REGISTRATION_ACTOR = "dnd-campaign-memory"
_FORBIDDEN_PREFIXES = ("kgk_", "ape_", "ape.", "char:", "world:")
_SAFE_ID_RE = re.compile(r"[^a-zA-Z0-9_-]+")


def _slug(raw: str) -> str:
    cleaned = _SAFE_ID_RE.sub("-", (raw or "default").strip()).strip("-").lower()
    return cleaned or "default"


def assert_safe_collection_name(name: str) -> str:
    """Fail loudly if a Qdrant collection name could collide with CRS/KGK stores."""
    normalized = (name or "").strip()
    if not normalized:
        raise ValueError("Qdrant collection name must not be empty.")
    low = normalized.lower()
    if any(low.startswith(prefix) for prefix in _FORBIDDEN_PREFIXES):
        raise ValueError(
            f"Refusing Qdrant collection '{normalized}': reserved for CRS/KGK stores. "
            f"Use a 'dnd_' prefixed collection such as '{DEFAULT_QDRANT_COLLECTION}'."
        )
    if not low.startswith("dnd_"):
        raise ValueError(
            f"Refusing Qdrant collection '{normalized}': D&D collections must start with 'dnd_'."
        )
    return normalized


def _project_kernel_to_networkx(kernel: KnowledgeGraphKernel, namespaces: list[str]) -> nx.MultiDiGraph:
    """Project entities and relations from the given KGK namespaces into a NetworkX graph."""
    g = nx.MultiDiGraph()
    ns_set = set(namespaces)

    for entity in kernel.store.all_entities():
        if ns_set and getattr(entity, "namespace", None) not in ns_set:
            continue
        attrs = entity.model_dump(mode="json") if hasattr(entity, "model_dump") else dict(entity.__dict__)
        g.add_node(entity.id, **attrs)

    all_stmts = getattr(kernel.store, "all_statements", None)
    if callable(all_stmts):
        for stmt in all_stmts():
            if ns_set and getattr(stmt, "namespace", None) not in ns_set:
                continue
            attrs = stmt.model_dump(mode="json") if hasattr(stmt, "model_dump") else dict(stmt.__dict__)
            g.add_edge(stmt.subject_id, stmt.object_id, key=stmt.id, **attrs)

    return g


def export_networkx_graph(graph: nx.MultiDiGraph, path: Path) -> Path:
    """Persist a NetworkX graph as node-link JSON (atomic write)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = nx.node_link_data(graph, edges="links")
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)
    return path


def load_networkx_graph(path: Path) -> nx.MultiDiGraph:
    """Load a NetworkX graph from node-link JSON, returning an empty graph if absent."""
    if not path.exists():
        return nx.MultiDiGraph()
    data = json.loads(path.read_text(encoding="utf-8"))
    return nx.node_link_graph(data, directed=True, multigraph=True, edges="links")


@dataclass
class CampaignMemoryScope:
    """Scoped KGK handles for a single campaign and its world."""

    campaign_id: str
    world_id: str
    campaign_ns: str
    world_ns: str
    campaign_scope: Any
    world_scope: Any
    graph_path: Path
    _kernel: KnowledgeGraphKernel
    _qdrant_store: Any = None
    last_error: str | None = None

    def npc_scope(self, npc_id: str, *, actor: str = REGISTRATION_ACTOR) -> Any:
        """Register (if needed) and return a scoped handle for an NPC inside this campaign."""
        npc_ns = f"dnd:npc:{_slug(self.campaign_id)}:{_slug(npc_id)}"
        if self._kernel.namespaces.get(npc_ns) is None:
            self._kernel.register_namespace(
                Namespace(
                    id=npc_ns,
                    parent_id=self.campaign_ns,
                    description=f"NPC memory for {npc_id} in campaign {self.campaign_id}",
                ),
                actor=actor,
            )
        return self._kernel.scope(npc_ns, actor=actor)

    def visible_namespaces(self, npc_id: str | None = None) -> list[str]:
        namespaces = [self.world_ns, self.campaign_ns]
        if npc_id:
            namespaces.append(f"dnd:npc:{_slug(self.campaign_id)}:{_slug(npc_id)}")
        return namespaces

    def build_networkx_graph(self) -> nx.MultiDiGraph:
        return _project_kernel_to_networkx(self._kernel, self.visible_namespaces())

    def upsert_vector(
        self,
        *,
        entity_id: str,
        vector: list[float],
        text: str,
        model: str = "google/embeddinggemma-2",
        metadata: dict[str, Any] | None = None,
        revision: int | None = None,
        is_current: bool = True,
    ) -> bool:
        """Upsert a turn/lore vector into the isolated ``dnd_*`` Qdrant collection."""
        if self._qdrant_store is None or not vector:
            self.last_error = "vector store unavailable" if self._qdrant_store is None else "empty vector"
            return False
        try:
            from embeddings.store import EmbeddingRecord

            payload = {
                "text": text,
                "campaign_id": self.campaign_id,
                "world_id": self.world_id,
                "is_current": is_current,
                **(metadata or {}),
            }
            if revision is not None:
                payload["revision"] = revision
            record = EmbeddingRecord(
                entity_id=entity_id,
                vector=vector,
                model=model,
                namespace=self.campaign_ns,
                kind="turn_memory",
                source="dnd_dm_v2",
                payload=payload,
            )
            self._qdrant_store.upsert(record)
            self.last_error = None
            return True
        except Exception as exc:
            self.last_error = f"Qdrant upsert failed: {exc}"
            print(f"[Qdrant] upsert skipped ({exc})")
            return False

    def search_semantic(
        self,
        query_vector: list[float],
        *,
        top_k: int = 8,
        retired_world_ids: set[str] | None = None,
        max_revision: int | None = None,
    ) -> list[str]:
        """Semantic search strictly scoped to this campaign's ``dnd:*`` namespaces.

        Filters out superseded perspectives (``is_current=False``), retired worlds,
        and vectors written after a restored ``max_revision``.
        """
        if self._qdrant_store is None or not query_vector:
            return []
        try:
            hits = self._qdrant_store.search(
                query_vector,
                namespaces=self.visible_namespaces(),
                top_k=max(top_k * 2, top_k),
            )
            retired = {w.lower() for w in (retired_world_ids or set())}
            snippets: list[str] = []
            for hit in hits:
                rec = getattr(hit, "record", hit)
                payload = getattr(rec, "payload", None) or {}
                if payload.get("is_current", True) is False:
                    continue
                hit_world = str(payload.get("world_id") or "").strip().lower()
                if hit_world and (hit_world in retired or (self.world_id and hit_world != self.world_id.lower())):
                    continue
                if max_revision is not None and payload.get("revision") is not None:
                    try:
                        if int(payload["revision"]) > max_revision:
                            continue
                    except (TypeError, ValueError):
                        continue
                txt = str(payload.get("text", "")).strip()
                if txt:
                    snippets.append(txt)
                    if len(snippets) >= top_k:
                        break
            return snippets
        except Exception as exc:
            self.last_error = f"Qdrant search failed: {exc}"
            print(f"[Qdrant] search skipped ({exc})")
            return []

    def save_networkx_graph(self) -> Path:
        # Always include dnd:hub and dnd:catalog so gameplay turns never overwrite them out of graph.json
        export_ns = list(dict.fromkeys(["dnd:hub", "dnd:catalog", *self.visible_namespaces()]))
        return export_networkx_graph(_project_kernel_to_networkx(self._kernel, export_ns), self.graph_path)

    def record_turn(
        self,
        *,
        player_id: str,
        player_input: str,
        dm_reply: str,
        intent: str = "roleplay",
        location: str = "",
    ) -> None:
        """Persist a compact turn event into the campaign's KGK namespace & NetworkX graph."""
        try:
            from models.entity import EntityCreate
            from models.relation import RelationCreate
            from models.statement import StatementCreate
            from provenance.models import ProvenanceRecord

            summary = " ".join((dm_reply or "").split())[:260]
            action = " ".join((player_input or "").split())[:140]
            if not summary and not action:
                return
            self.campaign_scope.ingest(
                StatementCreate(
                    subject=EntityCreate(
                        label=f"player:{_slug(player_id)}",
                        type="Player",
                        namespace=self.campaign_ns,
                    ),
                    relation=RelationCreate(
                        label=f"acted_{_slug(intent)}",
                        type="TurnEvent",
                        namespace=self.campaign_ns,
                    ),
                    object=EntityCreate(
                        label=(summary[:80] or action[:80]),
                        type="Event",
                        namespace=self.campaign_ns,
                    ),
                    namespace=self.campaign_ns,
                    provenance=ProvenanceRecord(source="narrator", extractor="dnd_dm_v2"),
                    properties={
                        "player_input": action,
                        "dm_summary": summary,
                        "intent": intent,
                        "location": location,
                    },
                )
            )
            self.save_networkx_graph()
        except Exception as exc:
            print(f"[KGK] record_turn skipped ({exc})")

    def _existing_episode_ids(self) -> set[str]:
        all_stmts = getattr(self._kernel.store, "all_statements", None)
        if not callable(all_stmts):
            return set()
        found: set[str] = set()
        for stmt in all_stmts():
            if getattr(stmt, "namespace", None) != self.campaign_ns:
                continue
            props = getattr(stmt, "properties", None) or {}
            eid = props.get("episode_id")
            if eid:
                found.add(str(eid))
        return found

    def record_episode(self, episode: Any, *, revision: int | None = None) -> bool:
        """Idempotently persist a promoted three-state ``MemoryEpisode`` into KGK + NetworkX."""
        try:
            from models.entity import EntityCreate
            from models.relation import RelationCreate
            from models.statement import StatementCreate
            from provenance.models import ProvenanceRecord

            if not getattr(episode, "channels", None):
                self.last_error = "episode has no channels"
                return False
            # An episode anchor is not proof that every channel survived a crash.
            all_stmts = getattr(self._kernel.store, "all_statements", None)
            existing = [getattr(st, "properties", {}) or {} for st in all_stmts()
                        if getattr(st, "namespace", None) == self.campaign_ns] if callable(all_stmts) else []
            existing = [props for props in existing if props.get("episode_id") == episode.episode_id]
            # Anchor the episode to the player (and location) so it's never a floating island
            ep_entity = EntityCreate(label=episode.episode_id, type="Event", namespace=self.campaign_ns)
            base_props = {"episode_id": episode.episode_id, "location": episode.location, "intent": episode.intent}
            if revision is not None:
                base_props["revision"] = revision
            if not any(not props.get("channel") for props in existing):
                self.campaign_scope.ingest(
                    StatementCreate(
                        subject=EntityCreate(label=f"player:{_slug(episode.player_id)}", type="Player", namespace=self.campaign_ns),
                        relation=RelationCreate(label="experienced", type="experienced", namespace=self.campaign_ns),
                        object=ep_entity,
                        namespace=self.campaign_ns,
                        provenance=ProvenanceRecord(source="narrator", source_id=episode.episode_id, extractor="dnd_three_state_admission"),
                        properties=base_props,
                    )
                )
            for rec in episode.channels:
                if any(p.get("record_id") == rec.record_id or (
                    not p.get("record_id") and p.get("channel") == rec.channel.value
                    and p.get("owner_id") == rec.owner_id and p.get("text") == rec.text
                ) for p in existing):
                    continue
                rec_props = rec.to_embedding_payload()
                rec_props["record_id"] = rec.record_id
                if revision is not None:
                    rec_props["revision"] = revision
                self.campaign_scope.ingest(
                    StatementCreate(
                        subject=EntityCreate(
                            label=episode.episode_id,
                            type="Event",
                            namespace=self.campaign_ns,
                        ),
                        relation=RelationCreate(
                            label=f"has_{rec.channel.value}",
                            type=f"episode_{rec.channel.value}",
                            namespace=self.campaign_ns,
                        ),
                        object=EntityCreate(
                            label=rec.text[:80],
                            type=rec.channel.value.title(),
                            namespace=self.campaign_ns,
                        ),
                        namespace=self.campaign_ns,
                        provenance=ProvenanceRecord(
                            source="narrator",
                            source_id=episode.episode_id,
                            extractor="dnd_three_state_admission",
                        ),
                        properties=rec_props,
                    )
                )
            self.save_networkx_graph()
            self.last_error = None
            return True
        except Exception as exc:
            self.last_error = f"KGK record_episode failed: {exc}"
            print(f"[KGK] record_episode skipped ({exc})")
            return False

    def record_lore(
        self,
        *,
        entry_id: str,
        title: str,
        content: str,
        category: str = "world",
        keywords: list[str] | None = None,
    ) -> bool:
        """Idempotently persist a world lorebook entry into the ``dnd:world:*`` KGK namespace & NetworkX graph."""
        try:
            from models.entity import EntityCreate
            from models.relation import RelationCreate
            from models.statement import StatementCreate
            from provenance.models import ProvenanceRecord

            all_stmts = getattr(self._kernel.store, "all_statements", None)
            if callable(all_stmts):
                for stmt in all_stmts():
                    if getattr(stmt, "namespace", None) == self.world_ns:
                        if str((getattr(stmt, "properties", None) or {}).get("entry_id") or "") == str(entry_id):
                            self.last_error = None
                            return True

            self.world_scope.ingest(
                StatementCreate(
                    subject=EntityCreate(label=f"world:{self.world_id}", type="World", namespace=self.world_ns),
                    relation=RelationCreate(label=f"has_{_slug(category)}", type="Lore", namespace=self.world_ns),
                    object=EntityCreate(label=title[:120], type=category.title(), namespace=self.world_ns),
                    namespace=self.world_ns,
                    provenance=ProvenanceRecord(source="seed", source_id=entry_id, extractor="dnd_lorebook"),
                    properties={
                        "entry_id": entry_id,
                        "title": title,
                        "content": content[:1200],
                        "category": category,
                        "keywords": list(keywords or []),
                    },
                )
            )
            self.save_networkx_graph()
            self.last_error = None
            return True
        except Exception as exc:
            self.last_error = f"KGK record_lore failed: {exc}"
            print(f"[KGK] record_lore skipped ({exc})")
            return False

    def recall_recent(self, *, limit: int = 12) -> list[str]:
        """Return compact text snippets from the campaign's KGK namespace for reranking.

        Includes both legacy ``record_turn`` rows and current three-state episode
        channel records (skipping superseded ``is_current=False`` perspectives).
        """
        try:
            all_stmts = getattr(self._kernel.store, "all_statements", None)
            if not callable(all_stmts):
                return []
            ns_set = set(self.visible_namespaces())
            matching = [s for s in all_stmts() if getattr(s, "namespace", None) in ns_set]
            snippets: list[str] = []
            for stmt in matching[-(limit * 3) :]:
                props = getattr(stmt, "properties", None) or {}
                if props.get("channel"):
                    if props.get("is_current", True) is False:
                        continue
                    txt = str(props.get("text", "")).strip()
                    if txt:
                        tag = str(props["channel"]).upper()
                        snippets.append(f"[{tag}] {txt}")
                    continue
                dm_sum = props.get("dm_summary")
                p_in = props.get("player_input")
                if dm_sum:
                    loc = f"[{props['location']}] " if props.get("location") else ""
                    snippets.append(f"{loc}{p_in} -> {dm_sum}" if p_in else f"{loc}{dm_sum}")
            return snippets[-limit:]
        except Exception as exc:
            print(f"[KGK] recall_recent skipped ({exc})")
            return []

    def recall_episodes_for_reflection(
        self,
        *,
        limit: int = 8,
        exclude_episode_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        """Group recent promoted three-state episodes + visited locations for DM reflection.

        Only ``is_current=True`` perspectives are surfaced as active meaning so
        superseded interpretations stay history without leaking into plans.
        """
        try:
            all_stmts = getattr(self._kernel.store, "all_statements", None)
            if not callable(all_stmts):
                return {"visited_locations": [], "episodes": []}
            ns_set = set(self.visible_namespaces())
            excluded = exclude_episode_ids or set()
            grouped: dict[str, dict[str, str]] = {}
            order: list[str] = []
            visited_locations: list[str] = []

            for stmt in all_stmts():
                if getattr(stmt, "namespace", None) not in ns_set:
                    continue
                props = getattr(stmt, "properties", None) or {}
                ep_id = str(props.get("episode_id") or "").strip()
                channel = str(props.get("channel") or "").strip().lower()
                if not ep_id or channel not in ("content", "experience", "perspective"):
                    continue
                if channel == "perspective" and props.get("is_current", True) is False:
                    continue
                loc = str(props.get("location") or "").strip()
                if loc and loc not in visited_locations:
                    visited_locations.append(loc)
                if ep_id in excluded:
                    continue
                if ep_id not in grouped:
                    grouped[ep_id] = {"episode_id": ep_id, "location": loc}
                    order.append(ep_id)
                elif loc and not grouped[ep_id].get("location"):
                    grouped[ep_id]["location"] = loc
                grouped[ep_id][channel] = str(props.get("text") or "").strip()

            recent_ids = order[-limit:] if limit > 0 else order
            return {
                "visited_locations": visited_locations[-10:],
                "episodes": [grouped[eid] for eid in recent_ids],
            }
        except Exception as exc:
            print(f"[KGK] recall_episodes_for_reflection skipped ({exc})")
            return {"visited_locations": [], "episodes": []}

    def recall_local_world_context(self, location: str, query: str = "") -> dict[str, list[str]]:
        """Pull ONLY locally relevant world entities from ``dnd:world:*`` in KGK.

        Avoids dumping off-screen NPCs or distant locations into every prompt:
        - ``location_lines``: the current location (plus its connected neighbors)
        - ``npc_lines``: NPCs located here OR explicitly mentioned in ``query``
        - ``faction_lines``: world factions (ready for ``:8804`` reranking)
        - ``quest_lines``: active quests (ready for ``:8804`` reranking)
        - ``lore_lines``: ``Lore`` entries stored in the world namespace
        """
        out: dict[str, list[str]] = {
            "location_lines": [],
            "npc_lines": [],
            "faction_lines": [],
            "quest_lines": [],
            "lore_lines": [],
        }
        try:
            all_stmts = getattr(self._kernel.store, "all_statements", None)
            if not callable(all_stmts):
                return out
            loc_low = (location or "").strip().lower()
            q_low = (query or "").strip().lower()
            seen_keys: set[str] = set()

            for stmt in reversed(list(all_stmts())):
                if getattr(stmt, "namespace", None) != self.world_ns:
                    continue
                props = getattr(stmt, "properties", None) or {}
                obj_key = str(props.get("object_key") or "").strip()
                if obj_key and obj_key in seen_keys:
                    continue

                if obj_key.startswith("loc:"):
                    name = str(props.get("name") or obj_key[4:].replace("-", " ").title())
                    if loc_low and name.lower() == loc_low:
                        seen_keys.add(obj_key)
                        conn = ", ".join(props.get("connected_to") or [])
                        desc = str(props.get("description") or "")[:200]
                        secret = str(props.get("secret") or "")[:180]
                        line = f"Here — {name}: {desc}"
                        if conn:
                            line += f" | Paths: {conn}"
                        if secret:
                            line += f" | [Secret: {secret}]"
                        out["location_lines"].append(line)
                elif obj_key.startswith("npc:"):
                    name = str(props.get("name") or "")
                    npc_loc = str(props.get("location") or "").strip().lower()
                    here = bool(loc_low and npc_loc == loc_low)
                    mentioned = bool(name and name.lower() in q_low) or bool(npc_loc and npc_loc in q_low)
                    if here or mentioned:
                        seen_keys.add(obj_key)
                        role = str(props.get("role") or "")
                        motive = str(props.get("motive") or "")
                        secret = str(props.get("secret") or "")
                        out["npc_lines"].append(
                            f"{name} ({role}, {props.get('location', '')}): motive={motive} | [Secret: {secret}]"
                        )
                elif obj_key.startswith("faction:"):
                    name = str(props.get("name") or "")
                    if not name:
                        continue
                    seen_keys.add(obj_key)
                    standing = props.get("standing", 0)
                    out["faction_lines"].append(
                        f"{name} (standing {standing}): goal={props.get('goal', '')} | "
                        f"if ignored={props.get('threat_if_ignored', '')} | [Secret: {props.get('secret', '')}]"
                    )
                elif obj_key.startswith("quest:"):
                    title = str(props.get("title") or "")
                    if not title:
                        continue
                    seen_keys.add(obj_key)
                    kind = str(props.get("kind") or "story").upper()
                    out["quest_lines"].append(
                        f"[{kind}] {title} ({props.get('status', 'active')}): "
                        f"{props.get('summary', '')} | stakes={props.get('stakes', '')}"
                    )
                elif props.get("entry_id") and props.get("content"):
                    title = str(props.get("title") or "")
                    seen_keys.add(str(props["entry_id"]))
                    out["lore_lines"].append(
                        f"[Lore/{props.get('category', 'world')}] {title}: {str(props['content'])[:300]}"
                    )
            return out
        except Exception as exc:
            print(f"[KGK] recall_local_world_context skipped ({exc})")
            return out


class CampaignMemoryHub:
    """Trusted owner of a campaign-isolated KGK kernel + optional Qdrant store."""

    def __init__(
        self,
        campaign_id: str,
        *,
        data_root: Path | str | None = None,
        qdrant_url: str | None = None,
        qdrant_store: Any = None,
        collection_name: str | None = None,
        vector_size: int = DEFAULT_VECTOR_SIZE,
        use_memory_only: bool = False,
        actor: str = REGISTRATION_ACTOR,
    ) -> None:
        from core.database import resolve_data_dir

        self.campaign_id = _slug(campaign_id)
        self.actor = actor
        self.collection_name = assert_safe_collection_name(
            collection_name or os.getenv("DND_QDRANT_COLLECTION", DEFAULT_QDRANT_COLLECTION)
        )
        self.vector_size = vector_size

        base_root = resolve_data_dir(data_root)
        self.campaign_dir = base_root / "campaigns" / self.campaign_id
        self.kgk_db_path = self.campaign_dir / "kgk.db"
        self.graph_path = self.campaign_dir / "graph.json"
        self.runtime_db_path = self.campaign_dir / "runtime.db"

        self._qdrant_store = qdrant_store
        if not use_memory_only:
            self.campaign_dir.mkdir(parents=True, exist_ok=True)
            if self._qdrant_store is None:
                resolved_qdrant_url = qdrant_url if qdrant_url is not None else os.getenv("QDRANT_URL", "")
                if resolved_qdrant_url:
                    self._qdrant_store = self._connect_qdrant(resolved_qdrant_url)
            self._kernel = self._build_persistent_kernel()
        else:
            self._kernel = KnowledgeGraphKernel()

    def _connect_qdrant(self, url: str) -> Any | None:
        try:
            from storage.qdrant.embedding_store import QdrantEmbeddingStore

            return QdrantEmbeddingStore(
                url=url,
                collection_name=self.collection_name,
                vector_size=self.vector_size,
            )
        except Exception as exc:
            print(f"[KGK] Qdrant unavailable at {url} ({exc}); continuing without vector store.")
            return None

    def _build_persistent_kernel(self) -> KnowledgeGraphKernel:
        import sqlite3
        from embeddings import InMemoryEmbeddingStore
        from storage.sqlite.event_store import SqliteEventStore
        from storage.sqlite.graph_store import SqliteGraphStore

        conn = sqlite3.connect(str(self.kgk_db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        event_store = SqliteEventStore(connection=conn)
        graph_store = SqliteGraphStore(connection=conn)
        emb_store = self._qdrant_store if self._qdrant_store is not None else InMemoryEmbeddingStore()
        return KnowledgeGraphKernel(
            events=event_store,
            store=graph_store,
            embeddings=emb_store,
        )

    def issue_campaign(self, world_id: str = "default") -> CampaignMemoryScope:
        """Register ``dnd:world:*`` and ``dnd:campaign:*`` namespaces and return scoped handles."""
        world_ns = f"dnd:world:{_slug(world_id)}"
        campaign_ns = f"dnd:campaign:{self.campaign_id}"

        if self._kernel.namespaces.get(world_ns) is None:
            self._kernel.register_namespace(
                Namespace(id=world_ns, description=f"D&D shared world {world_ns}"),
                actor=self.actor,
            )
        if self._kernel.namespaces.get(campaign_ns) is None:
            self._kernel.register_namespace(
                Namespace(
                    id=campaign_ns,
                    parent_id=world_ns,
                    description=f"D&D campaign {self.campaign_id}",
                ),
                actor=self.actor,
            )

        return CampaignMemoryScope(
            campaign_id=self.campaign_id,
            world_id=_slug(world_id),
            campaign_ns=campaign_ns,
            world_ns=world_ns,
            campaign_scope=self._kernel.scope(campaign_ns, actor=self.actor),
            world_scope=self._kernel.scope(world_ns, actor=self.actor),
            graph_path=self.graph_path,
            _kernel=self._kernel,
            _qdrant_store=self._qdrant_store,
        )

    def ensure_namespace(self, namespace_id: str, *, description: str = "", parent_id: str | None = None) -> Any:
        """Register a ``dnd:``-prefixed namespace if absent and return its scoped handle."""
        if not namespace_id.startswith("dnd:"):
            raise ValueError(f"Refusing namespace '{namespace_id}': must start with 'dnd:'.")
        if self._kernel.namespaces.get(namespace_id) is None:
            self._kernel.register_namespace(
                Namespace(id=namespace_id, parent_id=parent_id, description=description or namespace_id),
                actor=self.actor,
            )
        return self._kernel.scope(namespace_id, actor=self.actor)

    def existing_seed_keys(self) -> set[str]:
        """Return all ``seed_key`` values currently recorded in the kernel store."""
        all_stmts = getattr(self._kernel.store, "all_statements", None)
        if not callable(all_stmts):
            return set()
        keys: set[str] = set()
        for stmt in all_stmts():
            props = getattr(stmt, "properties", None) or {}
            sk = props.get("seed_key")
            if sk:
                keys.add(str(sk))
        return keys

    def ingest_contract_edges(
        self,
        edges: list[Any],
        *,
        export_namespaces: list[str] | None = None,
    ) -> tuple[int, int]:
        """Idempotently ingest validated ``KGEdgeContract`` items and export NetworkX once.

        Returns ``(inserted_count, skipped_count)``.
        """
        from models.entity import EntityCreate
        from models.relation import RelationCreate
        from models.statement import StatementCreate
        from provenance.models import ProvenanceRecord

        seen = self.existing_seed_keys()
        inserted = 0
        skipped = 0
        scopes: dict[str, Any] = {}

        for edge in edges:
            seed_key = f"{edge.namespace}|{edge.subject_key}|{edge.relation.value}|{edge.object_key}"
            if seed_key in seen:
                skipped += 1
                continue
            scope = scopes.get(edge.namespace)
            if scope is None:
                scope = self.ensure_namespace(edge.namespace, description=f"Seeded namespace {edge.namespace}")
                scopes[edge.namespace] = scope
            props = dict(edge.properties or {})
            props["seed_key"] = seed_key
            props["source_document"] = edge.source_document
            props["subject_key"] = edge.subject_key
            props["object_key"] = edge.object_key
            scope.ingest(
                StatementCreate(
                    subject=EntityCreate(
                        label=edge.subject_label,
                        type=edge.subject_type.value,
                        namespace=edge.namespace,
                    ),
                    relation=RelationCreate(
                        label=edge.relation.value,
                        type=edge.relation.value,
                        namespace=edge.namespace,
                    ),
                    object=EntityCreate(
                        label=edge.object_label,
                        type=edge.object_type.value,
                        namespace=edge.namespace,
                    ),
                    namespace=edge.namespace,
                    provenance=ProvenanceRecord(
                        source="seed",
                        source_id=edge.source_document,
                        extractor="dnd_seed_kg",
                    ),
                    properties=props,
                )
            )
            seen.add(seed_key)
            inserted += 1

        if export_namespaces is not None:
            preserve_ns = list(dict.fromkeys(["dnd:hub", "dnd:catalog", *export_namespaces]))
            graph = _project_kernel_to_networkx(self._kernel, preserve_ns)
            export_networkx_graph(graph, self.graph_path)
        return inserted, skipped

    def reset_campaign_and_world(self, world_id: str = "default") -> dict[str, int]:
        """Clear ``dnd:campaign:<id>`` and ``dnd:world:<id>`` while keeping ``dnd:catalog`` intact."""
        target_ns = (f"dnd:campaign:{self.campaign_id}", f"dnd:world:{_slug(world_id)}")
        removed = {"statements": 0, "entities": 0, "relations": 0}
        if not self.kgk_db_path.exists():
            return removed
        import sqlite3

        conn = sqlite3.connect(str(self.kgk_db_path), check_same_thread=False)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            placeholders = ",".join("?" for _ in target_ns)
            for table in ("statements", "entities", "relations"):
                cur = conn.execute(
                    f"DELETE FROM {table} WHERE namespace IN ({placeholders})",
                    target_ns,
                )
                removed[table] = int(cur.rowcount or 0)
            conn.commit()
        finally:
            conn.close()
        # Refresh NetworkX projection from remaining catalog/hub + empty campaign/world
        try:
            export_namespaces = ["dnd:hub", "dnd:catalog", *target_ns]
            graph = _project_kernel_to_networkx(self._kernel, export_namespaces)
            export_networkx_graph(graph, self.graph_path)
        except Exception as exc:
            print(f"[KGK] reset graph export skipped ({exc})")
        return removed

    def close(self) -> None:
        close_fn = getattr(self._kernel, "close", None)
        if callable(close_fn):
            close_fn()
