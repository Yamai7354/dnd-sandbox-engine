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
    ) -> bool:
        """Upsert a turn/lore vector into the isolated ``dnd_*`` Qdrant collection."""
        if self._qdrant_store is None or not vector:
            return False
        try:
            from embeddings.store import EmbeddingRecord

            record = EmbeddingRecord(
                entity_id=entity_id,
                vector=vector,
                model=model,
                namespace=self.campaign_ns,
                kind="turn_memory",
                source="dnd_dm_v2",
                payload={"text": text, **(metadata or {})},
            )
            self._qdrant_store.upsert(record)
            return True
        except Exception as exc:
            print(f"[Qdrant] upsert skipped ({exc})")
            return False

    def search_semantic(self, query_vector: list[float], *, top_k: int = 8) -> list[str]:
        """Semantic search strictly scoped to this campaign's ``dnd:*`` namespaces."""
        if self._qdrant_store is None or not query_vector:
            return []
        try:
            hits = self._qdrant_store.search(
                query_vector,
                namespaces=self.visible_namespaces(),
                top_k=top_k,
            )
            snippets: list[str] = []
            for hit in hits:
                rec = getattr(hit, "record", hit)
                payload = getattr(rec, "payload", None) or {}
                txt = str(payload.get("text", "")).strip()
                if txt:
                    snippets.append(txt)
            return snippets
        except Exception as exc:
            print(f"[Qdrant] search skipped ({exc})")
            return []

    def save_networkx_graph(self) -> Path:
        return export_networkx_graph(self.build_networkx_graph(), self.graph_path)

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

    def record_lore(
        self,
        *,
        entry_id: str,
        title: str,
        content: str,
        category: str = "world",
        keywords: list[str] | None = None,
    ) -> None:
        """Persist a world lorebook entry into the ``dnd:world:*`` KGK namespace & NetworkX graph."""
        try:
            from models.entity import EntityCreate
            from models.relation import RelationCreate
            from models.statement import StatementCreate
            from provenance.models import ProvenanceRecord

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
        except Exception as exc:
            print(f"[KGK] record_lore skipped ({exc})")

    def recall_recent(self, *, limit: int = 12) -> list[str]:
        """Return compact text snippets from the campaign's KGK namespace for reranking."""
        try:
            all_stmts = getattr(self._kernel.store, "all_statements", None)
            if not callable(all_stmts):
                return []
            ns_set = set(self.visible_namespaces())
            matching = [s for s in all_stmts() if getattr(s, "namespace", None) in ns_set]
            snippets: list[str] = []
            for stmt in matching[-limit:]:
                props = getattr(stmt, "properties", None) or {}
                dm_sum = props.get("dm_summary")
                p_in = props.get("player_input")
                if dm_sum:
                    loc = f"[{props['location']}] " if props.get("location") else ""
                    snippets.append(f"{loc}{p_in} -> {dm_sum}" if p_in else f"{loc}{dm_sum}")
            return snippets
        except Exception as exc:
            print(f"[KGK] recall_recent skipped ({exc})")
            return []


class CampaignMemoryHub:
    """Trusted owner of a campaign-isolated KGK kernel + optional Qdrant store."""

    def __init__(
        self,
        campaign_id: str,
        *,
        data_root: Path | str | None = None,
        qdrant_url: str | None = None,
        collection_name: str | None = None,
        vector_size: int = DEFAULT_VECTOR_SIZE,
        use_memory_only: bool = False,
        actor: str = REGISTRATION_ACTOR,
    ) -> None:
        self.campaign_id = _slug(campaign_id)
        self.actor = actor
        self.collection_name = assert_safe_collection_name(
            collection_name or os.getenv("DND_QDRANT_COLLECTION", DEFAULT_QDRANT_COLLECTION)
        )
        self.vector_size = vector_size

        base_root = Path(data_root) if data_root is not None else Path(os.getenv("DND_DATA_DIR", "data"))
        self.campaign_dir = base_root / "campaigns" / self.campaign_id
        self.kgk_db_path = self.campaign_dir / "kgk.db"
        self.graph_path = self.campaign_dir / "graph.json"
        self.runtime_db_path = self.campaign_dir / "runtime.db"

        self._qdrant_store = None
        if not use_memory_only:
            self.campaign_dir.mkdir(parents=True, exist_ok=True)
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
        try:
            return KnowledgeGraphKernel(
                db_path=str(self.kgk_db_path),
                embedding_store=self._qdrant_store,
            )
        except TypeError:
            # Older KGK constructors take storage/event_log kwargs or bare in-memory init.
            try:
                from storage.sqlite.store import SQLiteEventStore

                event_store = SQLiteEventStore(str(self.kgk_db_path))
                return KnowledgeGraphKernel(
                    event_store=event_store,
                    embedding_store=self._qdrant_store,
                )
            except Exception as exc:
                print(f"[KGK] Persistent kernel init fell back to in-memory ({exc}).")
                return KnowledgeGraphKernel()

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

    def close(self) -> None:
        close_fn = getattr(self._kernel, "close", None)
        if callable(close_fn):
            close_fn()
