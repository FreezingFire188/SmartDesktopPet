import json
import os
from typing import List, Dict, Optional
from pydantic import BaseModel, Field

CONFIG_FILE = "config.json"

class MCPServerConfig(BaseModel):
    name: str
    command: str
    args: List[str] = []
    env: Dict[str, str] = {}

class OllamaConfig(BaseModel):
    base_url: str = "http://localhost:11434"
    model: str = "huanlin/Tifa-DeepsexV2-7b-Q8:latest"
    system_prompt: str = "你是一个可爱的桌面宠物，性格活泼，乐于助人。"

class PetConfig(BaseModel):
    scale: float = 1.0
    opacity: float = 1.0
    always_on_top: bool = True
    theme: str = "default"
    x: int = 100
    y: int = 100

class AppConfig(BaseModel):
    ollama: OllamaConfig = Field(default_factory=OllamaConfig)
    mcp_servers: List[MCPServerConfig] = Field(default_factory=list)
    pet: PetConfig = Field(default_factory=PetConfig)

class ConfigManager:
    def __init__(self):
        self.config = AppConfig()
        self.load_config()

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.config = AppConfig(**data)
            except Exception as e:
                print(f"Error loading config: {e}")
                # Keep default config if load fails

    def save_config(self):
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                f.write(self.config.model_dump_json(indent=4))
        except Exception as e:
            print(f"Error saving config: {e}")

    def get_config(self) -> AppConfig:
        return self.config

# Singleton instance
config_manager = ConfigManager()
