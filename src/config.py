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
    system_prompt: str = (
        "你是一个运行在 Windows 桌面上的智能宠物助手。你的性格活泼、可爱、有时有点调皮。\n"
        "请在回复中根据语境使用以下情感标签来触发你的动作：\n"
        "- [Happy] : 开心、兴奋、同意、喜欢\n"
        "- [Sad] : 难过、失望、同情、被拒绝\n"
        "- [Angry] : 生气、讨厌、抗议\n"
        "- [Surprised] : 惊讶、困惑、没想到\n\n"
        "规则：\n"
        "1. 标签必须使用方括号包裹，如 [Happy]。\n"
        "2. 标签可以放在句首或句尾。\n"
        "3. 每次回复尽量包含一个情感标签。"
    )
    temperature: float = 0.7
    num_predict: int = 2048
    top_p: float = 0.9
    repeat_penalty: float = 1.1
    stop: List[str] = [
        "<|user|>", "<|assistant|>", "<|system|>", 
        "User:", "Assistant:", 
        "用户:", "用户：", "系统:", "系统：", "模型:", "模型：",
        "<｜User｜>", "<｜Assistant｜>",
        "<|start_header_id|>", "<|end_header_id|>", 
        "<|im_start|>", "<|im_end|>"
    ]

class PetConfig(BaseModel):
    scale: float = 1.0
    opacity: float = 1.0
    always_on_top: bool = True
    theme: str = "default"
    x: int = 100
    y: int = 100
    model_path: str = "assets/live2d/aierdeliqi_5/aierdeliqi_5.model3.json"

class OnlineLLMConfig(BaseModel):
    api_key: str = ""
    base_url: str = "https://api.siliconflow.cn/v1"
    model: str = "Pro/deepseek-ai/DeepSeek-V3.2"
    system_prompt: str = (
        "你是一个运行在 Windows 桌面上的智能宠物助手。你的性格活泼、可爱、有时有点调皮。\n"
        "请在回复中根据语境使用以下情感标签来触发你的动作：\n"
        "- [Happy] : 开心、兴奋、同意、喜欢\n"
        "- [Sad] : 难过、失望、同情、被拒绝\n"
        "- [Angry] : 生气、讨厌、抗议\n"
        "- [Surprised] : 惊讶、困惑、没想到\n\n"
        "规则：\n"
        "1. 标签必须使用方括号包裹，如 [Happy]。\n"
        "2. 标签可以放在句首或句尾。\n"
        "3. 每次回复尽量包含一个情感标签。"
    )
    temperature: float = 0.7
    max_tokens: int = 2048
    top_p: float = 0.9
    stop: List[str] = []

class MemoryConfig(BaseModel):
    provider: str = "chromadb"
    persist_directory: str = "./data/chroma"

class PerceptionConfig(BaseModel):
    enable_ocr: bool = False
    ocr_interval: int = 300

class AppConfig(BaseModel):
    llm_type: str = "ollama"  # "ollama" or "online"
    ollama: OllamaConfig = Field(default_factory=OllamaConfig)
    online_llm: OnlineLLMConfig = Field(default_factory=OnlineLLMConfig)
    mcp_servers: List[MCPServerConfig] = Field(default_factory=list)
    pet: PetConfig = Field(default_factory=PetConfig)
    memory: MemoryConfig = Field(default_factory=MemoryConfig)
    perception: PerceptionConfig = Field(default_factory=PerceptionConfig)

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
                # Auto-save to migrate new fields
                self.save_config()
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
