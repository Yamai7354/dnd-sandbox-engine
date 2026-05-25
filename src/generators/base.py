from core.vault import VaultManager
from core.llm_client import ModelRouter
from core.world_state.manager import WorldStateManager

class BaseGenerator:
    """Base class for all discrete AI Generation Modules."""
    def __init__(self, vault: VaultManager, router: ModelRouter, state_manager: WorldStateManager = None):
        self.vault = vault
        self.router = router
        self.state_manager = state_manager

    async def generate(self, prompt: str, **kwargs):
        raise NotImplementedError("Generators must implement their own generation logic.")
    
    def save_to_vault(self, path: str, content: str):
        """Standardized interface so generators always output correctly."""
        # E.g. Add post-processing, validation, or websocket triggers here
        self.vault.write_markdown(path, content)
