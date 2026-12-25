"""
NM-1/2/3: Per-NPC memory namespaces in MGL.
Each NPC gets their own namespace (npc_{id}) so conversation history
with the player is isolated and semantically retrievable per character.
"""
import uuid
import httpx
from typing import List, Optional

_PROJECT = "dnd_game"
_SESSION = "game_session_main"


async def create_npc_namespace(npc_id: str, mgl_url: str) -> bool:
    """NM-1: Ensure a namespace exists for this NPC. 409 = already exists, both are fine."""
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(
                f"{mgl_url}/namespaces",
                json={"id": f"npc_{npc_id}", "kind": "entity"},
                timeout=5,
            )
            return resp.status_code in (200, 201, 409)
        except Exception as e:
            print(f"NPC namespace create failed (non-critical): {e}")
            return False


async def ingest_npc_exchange(npc_id: str, user_text: str, dm_text: str, mgl_url: str) -> None:
    """NM-2: Ingest a player↔NPC exchange into the NPC's namespace (fire-and-forget)."""
    namespace = f"npc_{npc_id}"
    episode_id = str(uuid.uuid4())
    summary = (dm_text[:180].rsplit(" ", 1)[0] + "…") if len(dm_text) > 180 else dm_text
    async with httpx.AsyncClient() as client:
        try:
            await client.post(
                f"{mgl_url}/ingest/chat",
                json={
                    "namespace": namespace,
                    "project_id": _PROJECT,
                    "session_id": _SESSION,
                    "episode_id": episode_id,
                    "summary": summary,
                    "messages": [
                        {"role": "user", "content": user_text},
                        {"role": "assistant", "content": dm_text},
                    ],
                    "importance": 0.8,
                },
                timeout=10,
            )
        except Exception as e:
            print(f"NPC MGL ingest failed (non-critical): {e}")
            return
        try:
            # reflect_first=False for NPC exchanges — they're high-frequency and lower stakes.
            # Promotion still runs to extract facts. Enable reflection here if richer NPC
            # memory is needed, but expect ~30s added latency per NPC mentioned.
            await client.post(
                f"{mgl_url}/pipeline/episode",
                json={"namespace": namespace, "project_id": _PROJECT, "episode_id": episode_id, "reflect_first": False},
                timeout=45,
            )
        except Exception as e:
            print(f"NPC MGL pipeline failed (non-critical, episode stored): {e}")


async def retrieve_npc_memory(npc_id: str, query_text: str, mgl_url: str, limit: int = 3) -> List[str]:
    """NM-3: Retrieve semantic memory snippets for a specific NPC."""
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(
                f"{mgl_url}/retrieve",
                params={
                    "namespace": f"npc_{npc_id}",
                    "project_id": _PROJECT,  # scope to dnd_game — matches how exchanges are stored
                    "query_text": query_text,
                    "limit": limit,
                },
                timeout=5,
            )
            if resp.status_code == 200:
                return [r["memory_text"] for r in resp.json().get("results", []) if r.get("memory_text")]
        except Exception:
            pass
    return []
