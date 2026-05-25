import re
import random
from core.vault import VaultManager
from core.llm_client import ModelRouter

# Track placed locations so new ones don't stack on top of each other
_placed_positions: list = []


def _find_open_position(attempts: int = 10) -> tuple:
    """Pick a (x, y) percentage coordinate that doesn't overlap existing markers."""
    for _ in range(attempts):
        x = random.randint(10, 90)
        y = random.randint(10, 90)
        if all(abs(x - px) > 12 or abs(y - py) > 12 for px, py in _placed_positions):
            _placed_positions.append((x, y))
            return x, y
    # Fallback if no gap found
    x, y = random.randint(10, 90), random.randint(10, 90)
    _placed_positions.append((x, y))
    return x, y


class MapGenerator:
    def __init__(self, vault: VaultManager, router: ModelRouter):
        self.vault = vault
        self.router = router

    async def generate_location(self, name: str, location_type: str = "World") -> str:
        """Generates a new location, assigns map coordinates, and saves it to the vault."""
        prompt = (
            f"Generate a detailed D&D location description for a {location_type} named '{name}'. "
            "Include: a vivid description, 2-3 notable landmarks, general atmosphere, and any "
            "dangers or points of interest. Keep it concise but evocative."
        )

        description = await self.router.generate_text(prompt, task_type="story")

        map_x, map_y = _find_open_position()

        content = (
            f"---\ntype: {location_type}\nname: {name}\nstatus: generated\n"
            f"map_x: {map_x}\nmap_y: {map_y}\n---\n\n"
            f"# {name}\n\n{description}"
        )

        safe_name = re.sub(r"[^a-zA-Z0-9_\- ]", "", name)
        path = f"Map Generator/Locations/{location_type}/{safe_name}.md"
        self.vault.write_markdown(path, content)
        return path
