"""
RP-1/2: Faction reputation system.
reputation_with_player stored directly on Neo4j faction nodes (0–100, default 50).
"""
from typing import Dict, List, Optional, Any


def get_all_reputations(neo_driver) -> List[Dict[str, Any]]:
    """RP-1: Return all faction nodes with their reputation score."""
    query = """
    MATCH (n {entity_type: 'faction'})
    RETURN n.id AS id, n.name AS name,
           COALESCE(n.reputation_with_player, 50) AS reputation
    ORDER BY reputation DESC
    """
    with neo_driver.session() as session:
        result = session.run(query)
        return [dict(r) for r in result]


def update_reputation(neo_driver, faction_id: str, delta: int) -> Optional[Dict[str, Any]]:
    """RP-1: Adjust a faction's reputation by delta. Clamps to 0–100."""
    query = """
    MATCH (n {id: $faction_id})
    SET n.reputation_with_player = toInteger(
        CASE
            WHEN COALESCE(n.reputation_with_player, 50) + $delta > 100 THEN 100
            WHEN COALESCE(n.reputation_with_player, 50) + $delta < 0 THEN 0
            ELSE COALESCE(n.reputation_with_player, 50) + $delta
        END
    )
    RETURN n.id AS id, n.name AS name, n.reputation_with_player AS reputation
    """
    with neo_driver.session() as session:
        result = session.run(query, faction_id=faction_id, delta=delta)
        row = result.single()
        return dict(row) if row else None


def reputation_label(score: int) -> str:
    if score >= 80:
        return "Allied"
    if score >= 60:
        return "Friendly"
    if score >= 40:
        return "Neutral"
    if score >= 20:
        return "Unfriendly"
    return "Hostile"


def get_trade_modifier(reputations: List[Dict[str, Any]]) -> float:
    """
    RP-2: Return a price multiplier for trading based on best faction standing.
    Allied (80+): 0.90 (10% discount)
    Hostile (<20): 1.20 (20% markup)
    Otherwise: 1.0
    """
    if not reputations:
        return 1.0
    best = max(r["reputation"] for r in reputations)
    worst = min(r["reputation"] for r in reputations)
    if best >= 80:
        return 0.90
    if worst < 20:
        return 1.20
    return 1.0


def build_reputation_context(reputations: List[Dict[str, Any]]) -> str:
    """RP-2: Format faction standings for DM context injection."""
    if not reputations:
        return ""
    lines = [
        f"- {r['name']}: {reputation_label(r['reputation'])} ({r['reputation']}/100)"
        for r in reputations[:5]
    ]
    return "FACTION STANDINGS:\n" + "\n".join(lines)
