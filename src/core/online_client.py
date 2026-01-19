import requests
import json
from typing import Generator, List, Dict, Any

class OnlineClient:
    def __init__(self, base_url: str, api_key: str, model: str, options: Dict[str, Any] = None):
        self.base_url = base_url.rstrip('/')
        self.api_key = api_key
        self.model = model
        self.options = options or {}

    def _get_headers(self):
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    def chat(self, messages: List[Dict[str, str]], tools: List[Dict[str, Any]] = None) -> Generator[str, None, None]:
        """
        Stream chat response from Online API (OpenAI compatible).
        """
        url = f"{self.base_url}/chat/completions"
        
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            **self.options
        }
        
        if tools:
            payload["tools"] = tools
            payload["stream"] = False # Tool calling usually requires non-streaming or specific handling

        try:
            response = requests.post(url, json=payload, headers=self._get_headers(), stream=True)
            response.raise_for_status()
            
            for line in response.iter_lines():
                if line:
                    line = line.decode('utf-8')
                    if line.startswith("data: "):
                        line = line[6:]  # Remove "data: " prefix
                    
                    if line == "[DONE]":
                        break
                        
                    try:
                        body = json.loads(line)
                        if "choices" in body and len(body["choices"]) > 0:
                            delta = body["choices"][0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                yield content
                    except json.JSONDecodeError:
                        continue
                        
        except requests.exceptions.HTTPError as e:
            error_msg = f"HTTP Error {e.response.status_code}: {e.response.reason}"
            try:
                # Try to parse JSON error response
                error_body = e.response.json()
                if "error" in error_body:
                    error_msg += f"\nDetails: {json.dumps(error_body['error'], ensure_ascii=False)}"
                else:
                    error_msg += f"\nResponse: {e.response.text}"
            except:
                error_msg += f"\nResponse: {e.response.text}"
            yield f"Error connecting to Online API: {error_msg}"
        except Exception as e:
            yield f"Error connecting to Online API: {e}"

    def chat_non_stream(self, messages: List[Dict[str, str]], tools: List[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Non-streaming chat for tool calling scenarios.
        """
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            **self.options
        }
        if tools:
            payload["tools"] = tools

        try:
            response = requests.post(url, json=payload, headers=self._get_headers())
            response.raise_for_status()
            data = response.json()
            if "choices" in data and len(data["choices"]) > 0:
                return data["choices"][0]["message"]
            return {"role": "assistant", "content": ""}
        except Exception as e:
            return {"role": "assistant", "content": f"Error: {e}"}
