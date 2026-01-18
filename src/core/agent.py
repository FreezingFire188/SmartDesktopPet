import json
from typing import List, Dict, Any, Generator
from src.core.ollama_client import OllamaClient
from src.core.mcp_client import MCPClient
from src.config import config_manager

class Agent:
    def __init__(self):
        self.config = config_manager.get_config()
        self.ollama = OllamaClient(self.config.ollama.base_url, self.config.ollama.model)
        self.mcp_clients: List[MCPClient] = []
        self.tools_map = {} # tool_name -> (client, tool_def)
        self.history = [{"role": "system", "content": self.config.ollama.system_prompt}]
        
        # Initialize
        self.reload()

    def reload(self):
        # Close existing clients
        for client in self.mcp_clients:
            client.close()
        self.mcp_clients = []
        self.tools_map = {}
        # Reset history but keep system prompt
        self.history = [{"role": "system", "content": self.config.ollama.system_prompt}]
        
        # Load clients from config
        for server_conf in self.config.mcp_servers:
            client = MCPClient(server_conf.name, server_conf.command, server_conf.args, server_conf.env)
            client.connect()
            if client.connected:
                self.mcp_clients.append(client)
                # Discover tools
                try:
                    tools = client.list_tools()
                    for tool in tools:
                        self.tools_map[tool["name"]] = (client, tool)
                except Exception as e:
                    print(f"Error listing tools for {client.name}: {e}")

    def chat(self, user_input: str) -> Generator[str, None, None]:
        self.history.append({"role": "user", "content": user_input})
        
        # Prepare tools for Ollama
        ollama_tools = []
        for name, (_, tool_def) in self.tools_map.items():
            ollama_tools.append({
                "type": "function",
                "function": {
                    "name": tool_def["name"],
                    "description": tool_def.get("description", ""),
                    "parameters": tool_def.get("inputSchema", {})
                }
            })

        # Simplified ReAct / Tool-use loop
        max_turns = 5
        current_turn = 0
        
        while current_turn < max_turns:
            current_turn += 1
            
            # Call Ollama
            if ollama_tools:
                # Use non-stream for logic handling when tools are available
                response = self.ollama.chat_non_stream(self.history, tools=ollama_tools)
                content = response.get("content", "")
                tool_calls = response.get("tool_calls", [])
                
                if tool_calls:
                    # Execute tools
                    self.history.append(response) # Add assistant's tool_call message
                    
                    yield "正在调用工具..."
                    
                    for call in tool_calls:
                        func = call.get("function", {})
                        func_name = func.get("name")
                        args = func.get("arguments", {})
                        
                        if func_name in self.tools_map:
                            client, _ = self.tools_map[func_name]
                            yield f"执行 {func_name}..."
                            
                            try:
                                result = client.call_tool(func_name, args)
                                # MCP returns result structure, we extract content
                                content_list = result.get("content", [])
                                tool_result_text = ""
                                for item in content_list:
                                    if item.get("type") == "text":
                                        tool_result_text += item.get("text", "")
                                
                                if not tool_result_text:
                                    tool_result_text = json.dumps(result, ensure_ascii=False)
                                    
                            except Exception as e:
                                tool_result_text = f"Error: {str(e)}"
                                
                            self.history.append({
                                "role": "tool",
                                "content": tool_result_text,
                            })
                        else:
                            self.history.append({
                                "role": "tool",
                                "content": f"Error: Tool {func_name} not found"
                            })
                    # Loop back to send tool results to LLM
                    continue
                else:
                    # Final response (text only)
                    self.history.append({"role": "assistant", "content": content})
                    yield content
                    break
            else:
                # No tools, just stream normal chat
                full_content = ""
                for chunk in self.ollama.chat(self.history):
                    full_content += chunk
                    yield chunk
                self.history.append({"role": "assistant", "content": full_content})
                break
