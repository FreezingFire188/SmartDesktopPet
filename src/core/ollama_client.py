import requests
import json
from typing import Generator, List, Dict, Any

class OllamaClient:
    def __init__(self, base_url: str, model: str):
        self.base_url = base_url.rstrip('/')
        self.model = model

    def chat(self, messages: List[Dict[str, str]], tools: List[Dict[str, Any]] = None) -> Generator[str, None, None]:
        """
        Stream chat response from Ollama.
        """
        url = f"{self.base_url}/api/chat"
        
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "options": {
                "num_predict": 2048, # Limit output length to prevent infinite loops
                "stop": [
                    "<|user|>", "<|assistant|>", "<|system|>", 
                    "User:", "Assistant:", 
                    "<｜User｜>", "<｜Assistant｜>", # Potential full-width variants
                    "<|start_header_id|>", "<|end_header_id|>", 
                    "<|im_start|>", "<|im_end|>"
                ],
                "temperature": 0.7, # Slightly reduce creativity to stay on track
                "repeat_penalty": 1.1 # Reduce repetition
            }
        }
        
        # Note: Not all Ollama models support tools in the API yet in a standard way compatible with all clients.
        # But for this implementation, we will assume we might inject tools into system prompt or use native if available.
        # For now, we will handle tool calling via the Agent logic (ReAct or similar) if the model doesn't support it natively.
        # However, newer versions of Ollama support 'tools' parameter.
        if tools:
            payload["tools"] = tools
            payload["stream"] = False # Tool calling usually requires non-streaming or specific handling

        try:
            response = requests.post(url, json=payload, stream=True)
            response.raise_for_status()
            
            for line in response.iter_lines():
                if line:
                    body = json.loads(line)
                    if "message" in body:
                        # Handle function calling response if present
                        if body.get("done"):
                            # Stream finished
                            break
                        
                        if body.get("done") is False:
                            content = body["message"].get("content", "")
                            if content:
                                yield content
        except Exception as e:
            yield f"Error connecting to Ollama: {e}"

    def chat_non_stream(self, messages: List[Dict[str, str]], tools: List[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Non-streaming chat for tool calling scenarios.
        """
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False
        }
        if tools:
            payload["tools"] = tools

        try:
            response = requests.post(url, json=payload)
            response.raise_for_status()
            return response.json()["message"]
        except Exception as e:
            return {"role": "assistant", "content": f"Error: {e}"}
