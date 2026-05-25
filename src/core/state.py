import json
from .vault import VaultManager

class GameState:
    def __init__(self, vault_manager: VaultManager):
        self.vault = vault_manager
        # We can store raw state in a dedicated json inside the vault, e.g. state.json
        # or we could use SQLite. For now, JSON dump ensures easy syncing if prefer plain files.
        self.state_file = ".state/game_state.json"
        self.data = self.load_state()

    def load_state(self):
        self.vault.ensure_dir(".state")
        content = self.vault.read_markdown(self.state_file)
        if content:
            try:
                return json.loads(content)
            except Exception:
                return {}
        return {}

    def save_state(self):
        self.vault.write_markdown(self.state_file, json.dumps(self.data, indent=2))

    def update_player(self, player_id: str, player_data: dict):
        if "players" not in self.data:
            self.data["players"] = {}
        self.data["players"][player_id] = player_data
        self.save_state()

    def get_player(self, player_id: str):
        return self.data.get("players", {}).get(player_id)
