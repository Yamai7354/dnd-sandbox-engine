import os
from openai import AsyncOpenAI
import httpx

class ModelRouter:
    """Routes generation requests to specific hardware nodes and models based on task intent."""
    def __init__(self):
        self.desktop_url = os.getenv("LM_STUDIO_DESKTOP_URL", "http://100.125.58.22:5000/v1")
        self.macbook_url = os.getenv("LM_STUDIO_MACBOOK_URL", "http://192.168.1.107:1234/v1")
        self.comfyui_url = os.getenv("COMFYUI_DESKTOP_URL", "http://100.125.58.22:8188")
        
        self.desktop_client = AsyncOpenAI(base_url=self.desktop_url, api_key="lm-studio")
        self.macbook_client = AsyncOpenAI(base_url=self.macbook_url, api_key="lm-studio")

    async def generate_text(self, prompt: str, task_type: str = "story", system_prompt: str = "You are a D&D Assistant.") -> str:
        """
        Routes based on the Models.md spec:
        - `story`, `player_interaction`: Desktop (LLaMA 3 8B)
        - `villain`: Desktop (MoE model)
        - `memory`, `state_update`: MacBook (Mistral 7B Instruct)
        - `parsing`, `intent`: MacBook (Phi-3)
        - `rules`: MacBook (Phi-4)
        """
        
        # Default behavior relies on naming conventions that match the loaded models,
        # but LM Studio often ignores 'model' strings if only one is loaded. 
        # Using correct client porting handles the major hardware split.
        
        if task_type in ["story", "player_interaction", "villain"]:
            client = self.desktop_client
            temp = 0.8 if task_type == "story" else 1.0 # higher temp for villains
        else: # memory, parsing, rules
            client = self.macbook_client
            temp = 0.3 # stricter outputs for state/memory
            
        try:
            response = await client.chat.completions.create(
                model="local-model", # The API will automatically map this to the loaded model on target machine
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
                temperature=temp,
            )
            return response.choices[0].message.content
        except Exception as e:
            print(f"Error accessing LLM for task '{task_type}': {e}")
            raise RuntimeError(f"LLM generation failed for task '{task_type}': {e}") from e

    async def generate_text_stream(self, prompt: str, task_type: str = "story", system_prompt: str = "You are a D&D Assistant."):
        """
        Yields tokens for real-time streaming to the UI.
        """
        if task_type in ["story", "player_interaction", "villain"]:
            client = self.desktop_client
            temp = 0.8 if task_type == "story" else 1.0
        else:
            client = self.macbook_client
            temp = 0.3
            
        try:
            stream = await client.chat.completions.create(
                model="local-model",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
                temperature=temp,
                stream=True
            )
            async for chunk in stream:
                content = chunk.choices[0].delta.content
                if content is not None:
                    yield content
        except Exception as e:
            print(f"LLM Stream Error '{task_type}': {e}")
            yield f"Error: Failed to perform streamed {task_type} generation."

    async def generate_image(self, prompt: str, style: str = "base"):
        """Placeholder for ComfyUI Image generation on Desktop."""
        # Using HTTP request to ComfyUI API
        # This will be fully fleshed out in the ComfyUI generator class
        pass
