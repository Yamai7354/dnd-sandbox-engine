"""Interactive PyVis Knowledge Graph viewer for the D&D Sandbox v2 engine.

Generates a self-contained dark-theme HTML visualization directly from KGK's
NetworkX projection (``data/campaigns/<id>/graph.json``) with:
- Color-coding aligned to the hub-and-spoke diagram
- Namespace & node-type filter controls (World/Campaign, Catalog, Monsters, etc.)
- Safe node cap (default 300) so physics stays smooth in the browser
- Rich hover tooltips (type, namespace, properties/secrets/stats)
"""

from __future__ import annotations

import html
from collections import Counter
from pathlib import Path
from typing import Any

from .hub import load_networkx_graph

# Colors aligned with Randy's hub-and-spoke diagram
NODE_COLORS: dict[str, str] = {
    "Hub": "#94a3b8",
    "World": "#f59e0b",
    "Category": "#64748b",
    "Faction": "#a1a1aa",
    "NPC": "#3b82f6",
    "Character": "#ef4444",
    "Archetype": "#f97316",
    "Monster": "#10b981",
    "Equipment": "#eab308",
    "Item": "#d97706",
    "Weapon": "#fb7185",
    "Armor": "#38bdf8",
    "Magic": "#8b5cf6",
    "Skill": "#14b8a6",
    "Condition": "#f43f5e",
    "Class": "#6366f1",
    "Race": "#84cc16",
    "Feat": "#06b6d4",
    "Background": "#a855f7",
    "Quest": "#ec4899",
    "Event": "#22d3ee",
    "Content": "#0ea5e9",
    "Experience": "#facc15",
    "Perspective": "#c084fc",
    "Player": "#ef4444",
}

FILTER_PRESETS: tuple[tuple[str, str], ...] = (
    ("overview", "Hub Overview"),
    ("world", "World & Story"),
    ("catalog", "Catalog"),
    ("monsters", "Monsters"),
    ("equipment", "Gear"),
    ("magic", "Magic"),
    ("episodes", "Episodes"),
    ("all", "All (capped)"),
)


def _node_matches(attrs: dict[str, Any], scope: str) -> bool:
    ns = str(attrs.get("namespace") or "")
    ntype = str(attrs.get("type") or "")
    if scope == "all":
        return True
    if scope == "world":
        return ns.startswith("dnd:world:") or ns.startswith("dnd:campaign:") or ns == "dnd:hub"
    if scope == "catalog":
        return ns == "dnd:catalog" or ntype == "Hub"
    if scope == "monsters":
        return ntype in ("Monster", "Category", "Hub") and (
            ntype == "Monster" or "monster" in str(attrs.get("label", "")).lower() or ntype == "Hub"
        )
    if scope == "equipment":
        return ntype in ("Weapon", "Armor", "Item", "Equipment", "Category", "Hub") and (
            ntype in ("Weapon", "Armor", "Item", "Equipment")
            or str(attrs.get("label", "")).lower() in ("equipment", "items", "weapons", "armor")
        )
    if scope == "magic":
        return ntype in ("Magic", "Category", "Hub") and (
            ntype == "Magic" or "magic" in str(attrs.get("label", "")).lower()
        )
    if scope == "episodes":
        return ntype in ("Event", "Content", "Experience", "Perspective", "Player")
    return True


def _format_tooltip(nid: str, attrs: dict[str, Any]) -> str:
    lines = [
        f"<b>{html.escape(str(attrs.get('label', nid)))}</b>",
        f"Type: {html.escape(str(attrs.get('type', '?')))}",
        f"Namespace: {html.escape(str(attrs.get('namespace', '?')))}",
    ]
    props = attrs.get("properties") or {}
    if isinstance(props, dict):
        for k in ("role", "location", "cr", "ac", "hp", "level", "school", "rarity", "damage", "standing", "goal", "secret"):
            val = props.get(k)
            if val not in (None, "", []):
                lines.append(f"{html.escape(k)}: {html.escape(str(val)[:140])}")
    return "<br>".join(lines)


def get_kg_stats(graph_path: Path) -> dict[str, Any]:
    g = load_networkx_graph(graph_path)
    by_ns = Counter(str(d.get("namespace") or "?") for _, d in g.nodes(data=True))
    by_type = Counter(str(d.get("type") or "?") for _, d in g.nodes(data=True))
    # Sort Entity to the very bottom so real domain types lead
    sorted_types = sorted(by_type.items(), key=lambda kv: (kv[0] == "Entity", -kv[1], kv[0]))
    return {
        "nodes": g.number_of_nodes(),
        "edges": g.number_of_edges(),
        "by_namespace": dict(by_ns.most_common()),
        "by_type": dict(sorted_types),
    }


def _build_overview_graph(g) -> tuple[list[tuple[str, dict[str, Any]]], list[tuple[str, str, str]]]:
    """Build the clean hub-and-spoke skeleton matching the architecture diagram with live counts."""
    cat_counts: Counter[str] = Counter()
    world_counts: Counter[str] = Counter()
    episode_count = 0
    for _nid, d in g.nodes(data=True):
        ns = str(d.get("namespace") or "")
        t = str(d.get("type") or "")
        if ns == "dnd:catalog" and t not in ("Category", "Hub", "World"):
            cat_counts[t] += 1
        elif ns.startswith("dnd:world:") and t not in ("Category", "Hub", "World"):
            world_counts[t] += 1
        elif t == "Event":
            episode_count += 1

    nodes: list[tuple[str, dict[str, Any]]] = [
        ("hub:dnd", {"label": "dnd hub", "type": "Hub", "namespace": "dnd:hub"}),
        ("world:default", {"label": "World: default", "type": "World", "namespace": "dnd:world:default"}),
        ("cat:shared", {"label": "Shared Catalog", "type": "Category", "namespace": "dnd:catalog"}),
        ("cat:monsters", {"label": f"Monsters ({cat_counts['Monster']})", "type": "Monster", "namespace": "dnd:catalog"}),
        ("cat:equipment", {"label": "Equipment", "type": "Equipment", "namespace": "dnd:catalog"}),
        ("cat:items", {"label": f"Items ({cat_counts['Item']})", "type": "Item", "namespace": "dnd:catalog"}),
        ("cat:weapons", {"label": f"Weapons ({cat_counts['Weapon']})", "type": "Weapon", "namespace": "dnd:catalog"}),
        ("cat:armor", {"label": f"Armor ({cat_counts['Armor']})", "type": "Armor", "namespace": "dnd:catalog"}),
        ("cat:magic", {"label": f"Magic ({cat_counts['Magic']})", "type": "Magic", "namespace": "dnd:catalog"}),
        ("cat:skills", {"label": f"Skills ({cat_counts['Skill']})", "type": "Skill", "namespace": "dnd:catalog"}),
        ("cat:conditions", {"label": f"Conditions ({cat_counts['Condition']})", "type": "Condition", "namespace": "dnd:catalog"}),
        ("cat:classes", {"label": f"Classes ({cat_counts['Class']})", "type": "Class", "namespace": "dnd:catalog"}),
        ("cat:races", {"label": f"Races ({cat_counts['Race']})", "type": "Race", "namespace": "dnd:catalog"}),
        ("cat:feats", {"label": f"Feats ({cat_counts['Feat']})", "type": "Feat", "namespace": "dnd:catalog"}),
        ("cat:backgrounds", {"label": f"Backgrounds ({cat_counts['Background']})", "type": "Background", "namespace": "dnd:catalog"}),
        ("cat:archetypes", {"label": f"Archetypes ({cat_counts['Archetype']})", "type": "Archetype", "namespace": "dnd:catalog"}),
        ("w:factions", {"label": f"Factions ({world_counts['Faction']})", "type": "Faction", "namespace": "dnd:world:default"}),
        ("w:npcs", {"label": f"NPCs ({world_counts['NPC']})", "type": "NPC", "namespace": "dnd:world:default"}),
        ("w:characters", {"label": f"Characters ({world_counts['Character']})", "type": "Character", "namespace": "dnd:world:default"}),
        ("w:quests", {"label": f"Quests ({world_counts['Quest']})", "type": "Quest", "namespace": "dnd:world:default"}),
        ("w:episodes", {"label": f"Episodes ({episode_count})", "type": "Event", "namespace": "dnd:campaign:default"}),
    ]
    edges: list[tuple[str, str, str]] = [
        ("hub:dnd", "world:default", "runs_world"),
        ("hub:dnd", "cat:shared", "references_catalog"),
        ("world:default", "w:factions", "hosts_faction"),
        ("world:default", "w:npcs", "inhabited_by"),
        ("world:default", "w:characters", "tracks_character"),
        ("world:default", "w:quests", "tracks_quest"),
        ("world:default", "w:episodes", "chronicles"),
        ("cat:shared", "cat:monsters", "catalogs_species"),
        ("cat:shared", "cat:equipment", "catalogs_gear"),
        ("cat:equipment", "cat:items", "groups_item"),
        ("cat:equipment", "cat:weapons", "groups_weapon"),
        ("cat:equipment", "cat:armor", "groups_armor"),
        ("cat:shared", "cat:magic", "defines_spell"),
        ("cat:shared", "cat:skills", "defines_skill"),
        ("cat:shared", "cat:conditions", "defines_condition"),
        ("cat:shared", "cat:classes", "defines_class"),
        ("cat:shared", "cat:races", "defines_race"),
        ("cat:shared", "cat:feats", "defines_feat"),
        ("cat:shared", "cat:backgrounds", "defines_background"),
        ("cat:shared", "cat:archetypes", "defines_archetype"),
    ]
    return nodes, edges


def render_kg_pyvis_html(
    graph_path: Path,
    *,
    scope: str = "overview",
    limit: int = 300,
    query: str = "",
) -> str:
    """Render an interactive dark-theme PyVis HTML page for the campaign KG."""
    from pyvis.network import Network

    g = load_networkx_graph(graph_path)
    q_low = (query or "").strip().lower()
    scope = scope if scope in {k for k, _ in FILTER_PRESETS} else "overview"
    max_nodes = max(25, min(1200, int(limit or 300)))

    net = Network(
        height="calc(100vh - 64px)",
        width="100%",
        bgcolor="#0b0e14",
        font_color="#e2e8f0",
        directed=True,
        cdn_resources="in_line",
    )
    net.barnes_hut(gravity=-8000, central_gravity=0.35, spring_length=130, spring_strength=0.04, damping=0.12)

    if scope == "overview" and not q_low:
        selected, ov_edges = _build_overview_graph(g)
        candidates = selected
        for nid, attrs in selected:
            ntype = str(attrs.get("type") or "Entity")
            label = str(attrs.get("label") or nid)
            color = NODE_COLORS.get(ntype, "#64748b")
            size = 38 if ntype == "Hub" else 30 if ntype == "World" else 24 if label == "Shared Catalog" or label == "Equipment" else 19
            net.add_node(
                str(nid),
                label=label,
                title=_format_tooltip(str(nid), attrs),
                color=color,
                size=size,
                shape="dot",
                group=ntype,
            )
        for u, v, rel in ov_edges:
            net.add_edge(
                u,
                v,
                title=rel,
                label=rel,
                color={"color": "#94a3b8", "highlight": "#ff1e7a", "hover": "#2dd4bf", "opacity": 0.92},
                width=1.8,
            )
        edge_count = len(ov_edges)
    else:
        # Select nodes via BFS from Hub/World/Category roots so displayed nodes stay connected
        # (no orphan ring caused by alphabetical slicing!)
        matching_ids = {
            nid
            for nid, attrs in g.nodes(data=True)
            if _node_matches(attrs, scope)
            and (not q_low or q_low in str(attrs.get("label", "")).lower() or q_low in str(attrs.get("type", "")).lower())
        }
        root_ids = [
            nid
            for nid in matching_ids
            if str(g.nodes[nid].get("type") or "") in ("Hub", "World", "Category")
        ]
        root_ids.sort(key=lambda nid: (0 if g.nodes[nid].get("type") == "Hub" else 1 if g.nodes[nid].get("type") == "World" else 2, str(g.nodes[nid].get("label", ""))))

        selected_ids: set[str] = set()
        if root_ids and not q_low:
            und = g.to_undirected()
            queue = list(root_ids)
            while queue and len(selected_ids) < max_nodes:
                cur = queue.pop(0)
                if cur in selected_ids or cur not in matching_ids:
                    continue
                selected_ids.add(cur)
                for nbr in und.neighbors(cur):
                    if nbr in matching_ids and nbr not in selected_ids:
                        queue.append(nbr)
            if len(selected_ids) < max_nodes:
                for nid in sorted(matching_ids):
                    if nid not in selected_ids:
                        selected_ids.add(nid)
                    if len(selected_ids) >= max_nodes:
                        break
        else:
            for nid in sorted(matching_ids)[:max_nodes]:
                selected_ids.add(nid)

        candidates = [(nid, g.nodes[nid]) for nid in matching_ids]
        selected = [(nid, g.nodes[nid]) for nid in selected_ids]

        for nid, attrs in selected:
            ntype = str(attrs.get("type") or "Entity")
            label = str(attrs.get("label") or nid)
            color = NODE_COLORS.get(ntype, "#64748b")
            size = 30 if ntype in ("Hub", "World") else 20 if ntype in ("Category", "Faction", "Character", "Quest") else 14
            net.add_node(
                str(nid),
                label=label[:28],
                title=_format_tooltip(str(nid), attrs),
                color=color,
                size=size,
                shape="dot",
                group=ntype,
            )

        edge_count = 0
        nodes_with_parent: set[str] = set()
        for u, v, data in g.edges(data=True):
            if u in selected_ids and v in selected_ids:
                rel = str(data.get("relation") or data.get("label") or (data.get("properties") or {}).get("channel") or "")
                net.add_edge(
                    str(u),
                    str(v),
                    title=html.escape(rel),
                    label=rel[:16] if len(selected) <= 100 else "",
                    color={"color": "#94a3b8", "highlight": "#ff1e7a", "hover": "#2dd4bf", "opacity": 0.85},
                    width=1.5,
                )
                nodes_with_parent.add(str(v))
                edge_count += 1

        # Visually anchor older unanchored episodes (created before player edges) to a single hub node
        orphan_events = [
            nid for nid, attrs in selected
            if str(attrs.get("type") or "") == "Event" and str(nid) not in nodes_with_parent
        ]
        if orphan_events:
            anchor_id = "anchor:episodes"
            net.add_node(anchor_id, label="Episodes Hub", title="All promoted campaign episodes", color="#22d3ee", size=24, shape="dot", group="Event")
            for eid in orphan_events:
                net.add_edge(
                    anchor_id,
                    str(eid),
                    title="episode",
                    color={"color": "#38bdf8", "highlight": "#ff1e7a", "hover": "#2dd4bf", "opacity": 0.85},
                    width=1.5,
                )
                edge_count += 1

    base_html = net.generate_html(notebook=False)
    base_html = base_html.replace('<script src="lib/bindings/utils.js"></script>', "")

    # Inject a crisp dark toolbar with scope filters + search box + live counts
    nav_links = "".join(
        f'<a href="/api/v2/kg/view?scope={k}&limit={max_nodes}" '
        f'style="padding:5px 10px;border-radius:6px;text-decoration:none;font-size:12px;font-weight:600;'
        f'background:{"#7c3aed" if k == scope else "#1e293b"};color:{"#fff" if k == scope else "#cbd5e1"};">{lbl}</a>'
        for k, lbl in FILTER_PRESETS
    )
    legend_dots = "".join(
        f'<span style="font-size:11px;color:#94a3b8;display:inline-flex;align-items:center;gap:4px;">'
        f'<span style="width:8px;height:8px;border-radius:50%;background:{NODE_COLORS[t]};display:inline-block;"></span>{t}</span>'
        for t in ("Hub", "World", "Faction", "NPC", "Character", "Quest", "Monster", "Magic", "Weapon", "Event")
    )
    toolbar = f"""
    <div style="background:#0f172a;border-bottom:1px solid #1e293b;padding:8px 14px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;font-family:Inter,system-ui,sans-serif;">
      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
        <span style="color:#f8fafc;font-weight:700;font-size:13px;margin-right:6px;">D&amp;D Knowledge Graph</span>
        {nav_links}
      </div>
      <form method="get" action="/api/v2/kg/view" style="display:flex;align-items:center;gap:6px;margin:0;">
        <input type="hidden" name="scope" value="{html.escape(scope)}" />
        <input type="hidden" name="limit" value="{max_nodes}" />
        <input name="q" value="{html.escape(query)}" placeholder="Search nodes…" style="background:#1e293b;border:1px solid #334155;color:#f8fafc;border-radius:6px;padding:4px 8px;font-size:12px;width:150px;" />
        <button type="submit" style="background:#3b82f6;border:none;color:#fff;border-radius:6px;padding:5px 9px;font-size:12px;font-weight:600;cursor:pointer;">Filter</button>
        <span style="color:#94a3b8;font-size:11px;">{len(selected)}/{len(candidates)} nodes · {edge_count} edges (total {g.number_of_nodes()})</span>
      </form>
    </div>
    <div style="background:#0b0e14;padding:4px 14px;display:flex;flex-wrap:wrap;gap:10px;border-bottom:1px solid #1e293b;font-family:Inter,system-ui,sans-serif;">
      {legend_dots}
    </div>
    """
    return base_html.replace("<body>", f'<body style="margin:0;background:#0b0e14;overflow:hidden;">{toolbar}', 1)
