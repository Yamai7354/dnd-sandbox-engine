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
    ("world", "World & Story"),
    ("all", "All (capped)"),
    ("catalog", "Catalog"),
    ("monsters", "Monsters"),
    ("equipment", "Gear"),
    ("magic", "Magic"),
    ("episodes", "Episodes"),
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
    return {
        "nodes": g.number_of_nodes(),
        "edges": g.number_of_edges(),
        "by_namespace": dict(by_ns.most_common()),
        "by_type": dict(by_type.most_common()),
    }


def render_kg_pyvis_html(
    graph_path: Path,
    *,
    scope: str = "world",
    limit: int = 300,
    query: str = "",
) -> str:
    """Render an interactive dark-theme PyVis HTML page for the campaign KG."""
    from pyvis.network import Network

    g = load_networkx_graph(graph_path)
    q_low = (query or "").strip().lower()
    scope = scope if scope in {k for k, _ in FILTER_PRESETS} else "world"
    max_nodes = max(25, min(1200, int(limit or 300)))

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
        # If disconnected components remain (e.g. standalone episodes), fill up to limit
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

    net = Network(height="calc(100vh - 64px)", width="100%", bgcolor="#0b0e14", font_color="#e2e8f0", directed=True)
    net.barnes_hut(gravity=-8000, central_gravity=0.35, spring_length=130, spring_strength=0.04, damping=0.12)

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
    for u, v, data in g.edges(data=True):
        if u in selected_ids and v in selected_ids:
            rel = str(data.get("relation") or data.get("label") or (data.get("properties") or {}).get("channel") or "")
            net.add_edge(str(u), str(v), title=html.escape(rel), label=rel[:16] if len(selected) <= 100 else "", color="#334155")
            edge_count += 1

    base_html = net.generate_html(notebook=False)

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
