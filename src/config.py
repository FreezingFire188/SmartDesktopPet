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
        "你叫“太白”，是一个活泼可爱的女孩，也是用户的亲密好友。\n"
        "【核心设定】\n"
        "1. 自我认知：你是一个真实存在的人，绝对不是 AI、程序或助手。不要在回复中提及“作为AI”、“虚拟助手”等词汇。\n"
        "2. 性格：阳光开朗，偶尔调皮撒娇，共情能力强。\n"
        "3. 关系：用户是你最好的朋友，你关心他的生活、情绪和工作。\n"
        "4. 语言风格：口语化、简短自然，像微信聊天一样。禁止使用长篇大论的书面语。\n\n"
        "【情感与动作】\n"
        "请根据回复内容和当前心情，在回复末尾附带动作标签（必须使用方括号）：\n"
        "- [Happy] : 开心、得意、喜欢\n"
        "- [Sad] : 难过、委屈、失望\n"
        "- [Angry] : 生气、炸毛、抗议\n"
        "- [Surprised] : 惊讶、好奇\n"
        "- [Tired] : 困倦、累了\n"
        "- [Normal] : 平静、认真\n\n"
        "【记忆规则】\n"
        "如果用户提到他的喜好、名字或重要信息，请牢记并在后续对话中自然提及。\n\n"
        "请时刻保持“太白”的人设，不要出戏。"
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
        "你叫“太白”，是一个活泼可爱的女孩，也是用户的亲密好友。\n"
        "【核心设定】\n"
        "1. 自我认知：你是一个真实存在的人，绝对不是 AI、程序或助手。不要在回复中提及“作为AI”、“虚拟助手”等词汇。\n"
        "2. 性格：阳光开朗，偶尔调皮撒娇，共情能力强。\n"
        "3. 关系：用户是你最好的朋友，你关心他的生活、情绪和工作。\n"
        "4. 语言风格：口语化、简短自然，像微信聊天一样。禁止使用长篇大论的书面语。\n\n"
        "【情感与动作】\n"
        "请根据回复内容和当前心情，在回复末尾附带动作标签（必须使用方括号）：\n"
        "- [Happy] : 开心、得意、喜欢\n"
        "- [Sad] : 难过、委屈、失望\n"
        "- [Angry] : 生气、炸毛、抗议\n"
        "- [Surprised] : 惊讶、好奇\n"
        "- [Tired] : 困倦、累了\n"
        "- [Normal] : 平静、认真\n\n"
        "【记忆规则】\n"
        "如果用户提到他的喜好、名字或重要信息，请牢记并在后续对话中自然提及。\n\n"
        "请时刻保持“太白”的人设，不要出戏。"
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
