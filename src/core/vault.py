import os
import glob
import time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

class VaultObserver(FileSystemEventHandler):
    def __init__(self, callback):
        self.callback = callback

    def on_modified(self, event):
        if event.is_directory or not event.src_path.endswith('.md'):
            return
        self.callback("modified", event.src_path)

    def on_created(self, event):
        if event.is_directory or not event.src_path.endswith('.md'):
            return
        self.callback("created", event.src_path)

class VaultManager:
    def __init__(self, vault_path: str):
        self.vault_path = vault_path
        self._observer = None
        
    def start_watching(self, sync_callback):
        """Starts a background thread to watch the Vault for markdown modifications natively made in Obsidian."""
        event_handler = VaultObserver(sync_callback)
        self._observer = Observer()
        self._observer.schedule(event_handler, self.vault_path, recursive=True)
        self._observer.start()
        print(f"Vault Manager is now watching {self.vault_path} for changes.")

    def stop_watching(self):
        if self._observer:
            self._observer.stop()
            self._observer.join()

    def get_full_path(self, relative_path: str) -> str:
        """Returns the full path given a relative path inside the vault."""
        return os.path.join(self.vault_path, relative_path)
    
    def ensure_dir(self, relative_path: str):
        """Ensures a directory exists inside the vault."""
        path = self.get_full_path(relative_path)
        os.makedirs(path, exist_ok=True)
        return path

    def write_markdown(self, relative_path: str, content: str):
        """Writes markdown content to a file. Used to generate character sheets, locations, etc."""
        path = self.get_full_path(relative_path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)

    def read_markdown(self, relative_path: str) -> str:
        """Reads markdown content from a file."""
        path = self.get_full_path(relative_path)
        if not os.path.exists(path):
            return ""
        with open(path, "r", encoding="utf-8") as f:
            return f.read()

    def load_world_context(self, targeted_subpath: str = "") -> str:
        """Aggregates context from the vault to feed the LLM. 
        Uses targeted subpath (like 'Locations/Riverwood') instead of reading the whole entire vault."""
        context = ""
        search_dir = self.get_full_path(targeted_subpath)
        
        if not os.path.exists(search_dir):
            return "No local context found."
            
        for root, _, files in os.walk(search_dir):
            for file in files:
                if file.endswith(".md"):
                    with open(os.path.join(root, file), "r", encoding="utf-8") as f:
                        # Extract basic info, cap the size to prevent token overflow
                        content_snippet = f.read()[:1000] 
                        context += f"--- Source: {file} ---\n{content_snippet}\n\n"
        return context

# Usage Example:
# vault = VaultManager(os.getenv("OBSIDIAN_VAULT_PATH", "e:\\ai\\dnd\\dnd"))
# vault.start_watching(lambda event_type, path: print(f"Vault Object {event_type}: {path}"))
