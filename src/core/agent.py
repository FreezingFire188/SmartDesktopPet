import json
from typing import List, Dict, Any, Generator
from src.core.ollama_client import OllamaClient
from src.core.online_client import OnlineClient
from src.core.mcp_client import MCPClient
from src.config import config_manager
from src.utils.text_filter import ThinkingFilter, StopSequenceFilter, remove_think_tag

class Agent:
    def __init__(self):
        self.config = config_manager.get_config()
        self.llm = None
        self.mcp_clients: List[MCPClient] = []
        self.tools_map = {} # tool_name -> (client, tool_def)
        self.history = []
        self.stop_words = []
        
        # Initialize
        self.reload()

    def reload(self):
        # Update LLM client with new config
        self.config = config_manager.get_config()
        
        if self.config.llm_type == "online":
            options = {
                "temperature": self.config.online_llm.temperature,
                "max_tokens": self.config.online_llm.max_tokens,
                "top_p": self.config.online_llm.top_p,
                "stop": self.config.online_llm.stop
            }
            self.llm = OnlineClient(
                self.config.online_llm.base_url,
                self.config.online_llm.api_key,
                self.config.online_llm.model,
                options=options
            )
            system_prompt = self.config.online_llm.system_prompt
            self.stop_words = self.config.online_llm.stop
        else: # Default to ollama
            options = {
                "temperature": self.config.ollama.temperature,
                "num_predict": self.config.ollama.num_predict,
                "top_p": self.config.ollama.top_p,
                "repeat_penalty": self.config.ollama.repeat_penalty,
                "stop": self.config.ollama.stop
            }
            self.llm = OllamaClient(
                self.config.ollama.base_url, 
                self.config.ollama.model,
                options=options
            )
            system_prompt = self.config.ollama.system_prompt
            self.stop_words = self.config.ollama.stop

        # Close existing clients
        for client in self.mcp_clients:
            client.close()
        self.mcp_clients = []
        self.tools_map = {}
        # Reset history but keep system prompt
        self.history = [{"role": "system", "content": system_prompt}]
        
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
        
        # Prepare tools for LLM
        llm_tools = []
        for name, (_, tool_def) in self.tools_map.items():
            llm_tools.append({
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
            
            # Call LLM
            if llm_tools:
                # Use non-stream for logic handling when tools are available
                response = self.llm.chat_non_stream(self.history, tools=llm_tools)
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
                        if isinstance(args, str):
                            try:
                                args = json.loads(args)
                            except:
                                pass
                        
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
                                "tool_call_id": call.get("id") # OpenAI needs tool_call_id
                            })
                        else:
                            self.history.append({
                                "role": "tool",
                                "content": f"Error: Tool {func_name} not found",
                                "tool_call_id": call.get("id")
                            })
                    # Loop back to send tool results to LLM
                    continue
                else:
                    # Final response (text only)
                    content = remove_think_tag(content)
                    # Double check for stop tokens in non-stream response
                    for stop in self.stop_words:
                        if stop in content:
                            content = content.split(stop)[0]
                    
                    self.history.append({"role": "assistant", "content": content})
                    yield content
                    break
            else:
                # No tools, just stream normal chat
                full_content = ""
                think_filter = ThinkingFilter()
                stop_filter = StopSequenceFilter(self.stop_words)
                
                for chunk in self.llm.chat(self.history):
                    filtered_chunk = think_filter.process(chunk)
                    if filtered_chunk:
                        # Pass through stop filter
                        final_chunk = stop_filter.process(filtered_chunk)
                        if final_chunk:
                            full_content += final_chunk
                            yield final_chunk
                
                # Flush thinking filter
                remaining = think_filter.flush()
                if remaining:
                    final_chunk = stop_filter.process(remaining)
                    if final_chunk:
                        full_content += final_chunk
                        yield final_chunk
                
                # Flush stop filter
                remaining_stop = stop_filter.flush()
                if remaining_stop:
                    full_content += remaining_stop
                    yield remaining_stop

                self.history.append({"role": "assistant", "content": full_content})
                break
