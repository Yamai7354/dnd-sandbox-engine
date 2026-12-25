"""
MapEngine — world map management for the D&D sandbox.

Neo4j labels:  :MapLocation  :DungeonRoom  :Threat
Relationships: MAP_CONNECTS  HAS_ROOM  ROOM_CONNECTS  HAS_THREAT

Square-grid absolute coordinates (x, y).  One unit ≈ one travel-day.
Dungeon layouts are generated procedurally (snake-path); LLM descriptions
are added separately by LocationGenerator.

Vault sync writes dnd_vault/Locations/<Name>.md on discovery or visit,
making every explored location available as RAG context for future DM calls.
"""

import uuid
import random
import json
from typing import Optional


# ── helpers ──────────────────────────────────────────────────────────────────

def _list_to_json(val) -> str:
    """Neo4j stores list-typed properties natively but we keep them as JSON
    strings to avoid Bolt serialisation edge-cases with mixed types."""
    if isinstance(val, list):
        return json.dumps(val)
    if isinstance(val, str):
        return val   # already serialised
    return "[]"


def _json_to_list(val) -> list:
    if isinstance(val, list):
        return val
    try:
        result = json.loads(val or "[]")
        return result if isinstance(result, list) else []
    except Exception:
        return []


# ── engine ────────────────────────────────────────────────────────────────────

class MapEngine:
    """Manages the world map graph."""

    _DANGER_LABELS = ["", "Safe", "Low", "Dangerous", "Deadly", "Catastrophic"]

    def __init__(self, neo_driver, vault):
        self.neo   = neo_driver
        self.vault = vault
        self._ensure_constraints()

    # ── schema ────────────────────────────────────────────────────────────────

    def _ensure_constraints(self):
        if self.neo is None:
            return
        stmts = [
            "CREATE CONSTRAINT map_location_id IF NOT EXISTS "
            "FOR (n:MapLocation) REQUIRE n.id IS UNIQUE",
            "CREATE CONSTRAINT dungeon_room_id IF NOT EXISTS "
            "FOR (n:DungeonRoom) REQUIRE n.id IS UNIQUE",
            "CREATE CONSTRAINT threat_id IF NOT EXISTS "
            "FOR (n:Threat) REQUIRE n.id IS UNIQUE",
        ]
        with self.neo.session() as s:
            for stmt in stmts:
                try:
                    s.run(stmt)
                except Exception as e:
                    print(f"[MapEngine] constraint: {e}")

    # ── location CRUD ─────────────────────────────────────────────────────────

    def create_location(self, data: dict) -> dict:
        loc_id = data.get("id") or f"LOC-{uuid.uuid4().hex[:8].upper()}"
        props = {
            "name":             data.get("name", "Unknown"),
            "kind":             data.get("kind", "wilderness"),
            "x":                int(data.get("x", 0)),
            "y":                int(data.get("y", 0)),
            "region":           data.get("region", ""),
            "description":      data.get("description", ""),
            "atmosphere":       data.get("atmosphere", ""),
            "danger_level":     int(data.get("danger_level", 1)),
            "discovered":       bool(data.get("discovered", False)),
            "visited":          bool(data.get("visited", False)),
            "accessible":       bool(data.get("accessible", True)),
            "access_condition": data.get("access_condition") or "",
            "notable_features": _list_to_json(data.get("notable_features", [])),
            "rumors":           _list_to_json(data.get("rumors", [])),
        }
        with self.neo.session() as s:
            s.run("MERGE (l:MapLocation {id:$id}) SET l += $p", id=loc_id, p=props)
        result = {**props, "id": loc_id}
        result["notable_features"] = _json_to_list(props["notable_features"])
        result["rumors"]           = _json_to_list(props["rumors"])
        return result

    def get_location(self, location_id: str) -> Optional[dict]:
        with self.neo.session() as s:
            r = s.run("MATCH (l:MapLocation {id:$id}) RETURN l", id=location_id).single()
            if not r:
                return None
            d = dict(r["l"])
            d["notable_features"] = _json_to_list(d.get("notable_features", "[]"))
            d["rumors"]           = _json_to_list(d.get("rumors", "[]"))
            return d

    def _deserialise(self, row_list) -> list:
        out = []
        for d in row_list:
            d["notable_features"] = _json_to_list(d.get("notable_features", "[]"))
            d["rumors"]           = _json_to_list(d.get("rumors", "[]"))
            out.append(d)
        return out

    def get_all_locations(self) -> list:
        with self.neo.session() as s:
            rows = [dict(r["l"]) for r in s.run("MATCH (l:MapLocation) RETURN l").data()]
        return self._deserialise(rows)

    def get_discovered_locations(self) -> list:
        with self.neo.session() as s:
            rows = [dict(r["l"]) for r in
                    s.run("MATCH (l:MapLocation) WHERE l.discovered=true RETURN l").data()]
        return self._deserialise(rows)

    def get_map_data(self) -> dict:
        """Full map payload for the frontend (all locations + connections)."""
        locs = self.get_all_locations()
        with self.neo.session() as s:
            conn_rows = s.run("""
                MATCH (a:MapLocation)-[r:MAP_CONNECTS]->(b:MapLocation)
                RETURN a.id AS from_id, b.id AS to_id,
                       r.travel_days AS travel_days, r.path_type AS path_type
            """).data()
        return {"locations": locs, "connections": [dict(r) for r in conn_rows]}

    def find_location_by_name(self, name: str) -> Optional[dict]:
        with self.neo.session() as s:
            r = s.run(
                "MATCH (l:MapLocation) WHERE toLower(l.name)=toLower($n) RETURN l LIMIT 1",
                n=name,
            ).single()
            if not r:
                return None
            d = dict(r["l"])
            d["notable_features"] = _json_to_list(d.get("notable_features", "[]"))
            d["rumors"]           = _json_to_list(d.get("rumors", "[]"))
            return d

    def mark_discovered(self, location_id: str) -> None:
        with self.neo.session() as s:
            s.run("MATCH (l:MapLocation {id:$id}) SET l.discovered=true", id=location_id)
        self.sync_location_to_vault(location_id)

    def mark_visited(self, location_id: str) -> None:
        with self.neo.session() as s:
            s.run(
                "MATCH (l:MapLocation {id:$id}) SET l.visited=true, l.discovered=true",
                id=location_id,
            )
        self.sync_location_to_vault(location_id)

    def set_accessible(self, location_id: str, accessible: bool, condition: str = "") -> None:
        with self.neo.session() as s:
            s.run(
                "MATCH (l:MapLocation {id:$id}) SET l.accessible=$acc, l.access_condition=$cond",
                id=location_id, acc=accessible, cond=condition or "",
            )

    def update_location(self, location_id: str, props: dict) -> None:
        safe = {k: v for k, v in props.items() if k != "id"}
        with self.neo.session() as s:
            s.run("MATCH (l:MapLocation {id:$id}) SET l += $p", id=location_id, p=safe)

    # ── connections ───────────────────────────────────────────────────────────

    def connect_locations(self, from_id: str, to_id: str,
                          travel_days: float, path_type: str = "road") -> None:
        with self.neo.session() as s:
            s.run("""
                MATCH (a:MapLocation {id:$a}), (b:MapLocation {id:$b})
                MERGE (a)-[r:MAP_CONNECTS {path_type:$pt}]->(b)  SET r.travel_days=$d
                MERGE (b)-[r2:MAP_CONNECTS {path_type:$pt}]->(a) SET r2.travel_days=$d
            """, a=from_id, b=to_id, pt=path_type, d=float(travel_days))

    def get_travel_time(self, from_id: str, to_id: str) -> Optional[float]:
        with self.neo.session() as s:
            r = s.run("""
                MATCH p=shortestPath(
                  (a:MapLocation {id:$a})-[:MAP_CONNECTS*]-(b:MapLocation {id:$b})
                )
                RETURN reduce(t=0.0, rel IN relationships(p) | t + rel.travel_days) AS days
            """, a=from_id, b=to_id).single()
            return float(r["days"]) if r else None

    def get_adjacent_locations(self, location_id: str) -> list:
        """Returns directly connected locations with travel time."""
        with self.neo.session() as s:
            rows = s.run("""
                MATCH (a:MapLocation {id:$id})-[r:MAP_CONNECTS]->(b:MapLocation)
                RETURN b, r.travel_days AS travel_days, r.path_type AS path_type
            """, id=location_id).data()
        result = []
        for row in rows:
            d = dict(row["b"])
            d["notable_features"] = _json_to_list(d.get("notable_features", "[]"))
            d["rumors"]           = _json_to_list(d.get("rumors", "[]"))
            d["travel_days"]  = row["travel_days"]
            d["path_type"]    = row["path_type"]
            result.append(d)
        return result

    # ── dungeon rooms ─────────────────────────────────────────────────────────

    def generate_dungeon_rooms(self, dungeon_id: str,
                                floor_count: int = 1,
                                rooms_per_floor: int = 7) -> list:
        """
        Procedurally generates a snake-path dungeon layout in Neo4j.
        Structure: entrance → [middle shuffled] → treasure → boss
        Returns list of room dicts (descriptions are empty; fill via LocationGenerator).
        """
        all_rooms: list[dict] = []
        middle_pool = ["corridor", "chamber", "trap", "shrine", "corridor", "chamber"]

        for floor in range(1, floor_count + 1):
            n = rooms_per_floor
            middle = random.sample(middle_pool, max(0, n - 3))
            types  = ["entrance"] + middle + ["treasure", "boss"]

            positions = self._snake_positions(n)
            rooms: list[dict] = []
            for i, (rt, (rx, ry)) in enumerate(zip(types, positions)):
                rid = f"ROOM-{dungeon_id.replace('LOC-','')}-F{floor}-{i:02d}"
                rooms.append({
                    "id": rid, "dungeon_id": dungeon_id, "floor": floor,
                    "room_type": rt, "x": rx, "y": ry,
                    "cleared": False, "looted": False,
                    "has_treasure": rt == "treasure",
                    "has_trap":     rt == "trap",
                    "locked":       rt == "boss",
                    "description":  "",
                })

            with self.neo.session() as s:
                for room in rooms:
                    props = {k: v for k, v in room.items() if k != "id"}
                    s.run("MERGE (r:DungeonRoom {id:$id}) SET r += $p", id=room["id"], p=props)
                    s.run("""
                        MATCH (d:MapLocation {id:$did}), (r:DungeonRoom {id:$rid})
                        MERGE (d)-[:HAS_ROOM]->(r)
                    """, did=dungeon_id, rid=room["id"])
                # Sequential connections (bi-directional)
                for i in range(len(rooms) - 1):
                    s.run("""
                        MATCH (a:DungeonRoom {id:$a}), (b:DungeonRoom {id:$b})
                        MERGE (a)-[:ROOM_CONNECTS {door:'open'}]->(b)
                        MERGE (b)-[:ROOM_CONNECTS {door:'open'}]->(a)
                    """, a=rooms[i]["id"], b=rooms[i + 1]["id"])

            all_rooms.extend(rooms)
        return all_rooms

    @staticmethod
    def _snake_positions(count: int) -> list[tuple[int, int]]:
        """Snake layout: right × 3, down 1, reverse direction."""
        positions, x, y, dx = [], 0, 0, 1
        for i in range(count):
            positions.append((x, y))
            if i > 0 and i % 3 == 2:
                y  += 1
                dx *= -1
            else:
                x += dx
        return positions

    def get_dungeon_rooms(self, dungeon_id: str) -> list:
        with self.neo.session() as s:
            return [dict(r["r"]) for r in s.run("""
                MATCH (d:MapLocation {id:$id})-[:HAS_ROOM]->(r:DungeonRoom)
                RETURN r ORDER BY r.floor, r.y, r.x
            """, id=dungeon_id).data()]

    def get_room_connections(self, dungeon_id: str) -> list:
        with self.neo.session() as s:
            return [dict(r) for r in s.run("""
                MATCH (d:MapLocation {id:$did})-[:HAS_ROOM]->(a:DungeonRoom)
                      -[rc:ROOM_CONNECTS]->(b:DungeonRoom)
                RETURN a.id AS from_id, b.id AS to_id, rc.door AS door
            """, did=dungeon_id).data()]

    def update_room(self, room_id: str, props: dict) -> None:
        with self.neo.session() as s:
            s.run("MATCH (r:DungeonRoom {id:$id}) SET r += $p", id=room_id, p=props)

    def clear_room(self, room_id: str, looted: bool = False) -> None:
        self.update_room(room_id, {"cleared": True, "looted": looted})

    # ── threats ───────────────────────────────────────────────────────────────

    def create_threat(self, location_id: str, threat_data: dict,
                      room_id: Optional[str] = None) -> dict:
        tid   = f"THR-{uuid.uuid4().hex[:8].upper()}"
        props = {
            "name":         threat_data.get("name", "Unknown Threat"),
            "kind":         threat_data.get("kind", "patrol"),
            "strength":     int(threat_data.get("strength", 2)),
            "defeated":     False,
            "respawn_days": int(threat_data.get("respawn_days") or 0),
            "description":  threat_data.get("description", ""),
        }
        with self.neo.session() as s:
            s.run("MERGE (t:Threat {id:$id}) SET t += $p", id=tid, p=props)
            if room_id:
                s.run("""
                    MATCH (r:DungeonRoom {id:$aid}), (t:Threat {id:$tid})
                    MERGE (r)-[:HAS_THREAT]->(t)
                """, aid=room_id, tid=tid)
            else:
                s.run("""
                    MATCH (l:MapLocation {id:$aid}), (t:Threat {id:$tid})
                    MERGE (l)-[:HAS_THREAT]->(t)
                """, aid=location_id, tid=tid)
        return {"id": tid, **props}

    def resolve_threat(self, threat_id: str) -> None:
        with self.neo.session() as s:
            s.run("MATCH (t:Threat {id:$id}) SET t.defeated=true", id=threat_id)

    def get_location_threats(self, location_id: str) -> list:
        with self.neo.session() as s:
            return [dict(r["t"]) for r in s.run("""
                MATCH (l:MapLocation {id:$id})-[:HAS_THREAT]->(t:Threat)
                WHERE t.defeated=false RETURN t
            """, id=location_id).data()]

    def get_all_active_threats(self) -> list:
        with self.neo.session() as s:
            rows = s.run("""
                MATCH (src)-[:HAS_THREAT]->(t:Threat)
                WHERE t.defeated=false
                OPTIONAL MATCH (loc:MapLocation)-[:HAS_ROOM|HAS_THREAT*1..2]->(t)
                WITH t,
                     coalesce(loc.name, src.name) AS loc_name,
                     coalesce(loc.id,   src.id)   AS loc_id
                RETURN t, loc_name, loc_id
            """).data()
        return [
            {**dict(r["t"]), "location_name": r["loc_name"], "location_id": r["loc_id"]}
            for r in rows
        ]

    # ── LLM context snapshot ──────────────────────────────────────────────────

    def build_map_snapshot(self, current_location_id: Optional[str] = None) -> str:
        """
        Compact world-map summary injected into every DM system prompt.
        Gives the LLM spatial awareness: where things are, danger levels,
        active threats, and which areas are still locked.
        """
        locs = self.get_discovered_locations()
        if not locs:
            return ""

        threats     = self.get_all_active_threats()
        threat_map: dict[str, list[str]] = {}
        for t in threats:
            threat_map.setdefault(t.get("location_id", ""), []).append(t["name"])

        lines = ["WORLD MAP (known locations):"]
        for loc in sorted(locs, key=lambda l: (l.get("y", 0), l.get("x", 0))):
            lid     = loc["id"]
            status  = "visited" if loc.get("visited") else "known"
            thr_str = (f", threats: {', '.join(threat_map[lid])}"
                       if lid in threat_map else "")
            lck_str = (f", LOCKED({loc.get('access_condition') or 'story progression'})"
                       if not loc.get("accessible", True) else "")
            here    = " ← HERE" if lid == current_location_id else ""
            lines.append(
                f"  {loc['name']} [{loc.get('kind','?')}, {status}, "
                f"({loc.get('x',0)},{loc.get('y',0)}), "
                f"danger:{loc.get('danger_level',1)}/5]"
                f"{thr_str}{lck_str}{here}"
            )

        if threats:
            lines.append(
                "Active threats: "
                + "; ".join(
                    f"{t['name']} at {t.get('location_name') or '?'}"
                    for t in threats[:6]
                )
            )
        return "\n".join(lines)

    # ── vault sync ────────────────────────────────────────────────────────────

    def sync_location_to_vault(self, location_id: str) -> None:
        """
        Writes/updates dnd_vault/Locations/<Name>.md.
        Triggered on discovery and on visit.  The file becomes RAG context
        for the DM engine on all future calls to that location.
        """
        loc = self.get_location(location_id)
        if not loc:
            return

        name     = loc.get("name", "Unknown")
        kind     = loc.get("kind", "wilderness").title()
        danger   = loc.get("danger_level", 1)
        d_label  = self._DANGER_LABELS[min(danger, 5)]
        desc     = loc.get("description") or "Not yet explored."
        atm      = loc.get("atmosphere", "")
        visited  = loc.get("visited", False)
        region   = loc.get("region", "")
        cond     = loc.get("access_condition", "")
        x, y     = loc.get("x", 0), loc.get("y", 0)

        threats  = self.get_location_threats(location_id)
        thr_md   = (
            "\n".join(f"- {t['name']} (strength {t['strength']}/5)" for t in threats)
            or "None known."
        )
        feats    = loc.get("notable_features", [])
        feat_md  = ("\n".join(f"- {f}" for f in feats) if feats else "Unknown.")
        rumors   = loc.get("rumors", [])
        rum_md   = "\n".join(f'- "{r}"' for r in rumors) if rumors else ""

        content = f"""# {name}

## Overview
- **Type:** {kind}
- **Region:** {region or "Unknown"}
- **Coordinates:** ({x}, {y})
- **Danger Level:** {danger}/5 — {d_label}
- **Status:** {"Visited" if visited else "Discovered (not yet entered)"}

## Description
{desc}
{f"{chr(10)}## Atmosphere{chr(10)}{atm}{chr(10)}" if atm else ""}
## Notable Features
{feat_md}

## Known Threats
{thr_md}
{f"{chr(10)}## Access Condition{chr(10)}{cond}{chr(10)}" if cond else ""}{f"{chr(10)}## Rumors{chr(10)}{rum_md}{chr(10)}" if rum_md else ""}
---
*Auto-synced by the world map engine. Edit freely in Obsidian — changes are read on the next DM call.*
"""
        safe = "".join(c for c in name if c.isalnum() or c in " _-").strip()
        self.vault.write_markdown(f"Locations/{safe}.md", content)
        print(f"[MapEngine] vault ← Locations/{safe}.md")
