import json
import re
import time
import os
from typing import List, Dict, Any, Generator
from src.core.ollama_client import OllamaClient
from src.core.online_client import OnlineClient
from src.core.mcp_client import MCPClient
from src.core.emotion_state import get_emotion_state_manager
from src.core.memory_manager import get_memory_manager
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
        self.emotion_state_manager = get_emotion_state_manager()
        self.memory_manager = get_memory_manager()
        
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
        
        # [新增] 尝试恢复上次会话
        self.load_session()

    def chat(self, user_input: str) -> Generator[str, None, None]:
        self.history.append({"role": "user", "content": user_input})

        context_message = None
        try:
            state = self.emotion_state_manager.get_state()
            mood_desc = self.emotion_state_manager.mood_description()
            memory_context = self.memory_manager.build_context(
                user_input,
                mood_desc,
                state.last_mood_reason,
            )
            context_message = {"role": "system", "content": memory_context}
            self.history.insert(len(self.history) - 1, context_message)
        except Exception:
            context_message = None
        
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
                    self._post_process_interaction(user_input, content)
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
                self._post_process_interaction(user_input, full_content)
                break
        if context_message is not None:
            try:
                self.history.remove(context_message)
            except ValueError:
                pass

    def load_session(self) -> None:
        """加载最近的对话会话历史"""
        if self.config.memory.persist_directory:
             persist_dir = os.path.dirname(self.config.memory.persist_directory)
        else:
             persist_dir = "./data"
        
        session_file = os.path.join(persist_dir, "session_history.json")
        
        if not os.path.exists(session_file):
            return

        try:
            with open(session_file, "r", encoding="utf-8") as f:
                saved_history = json.load(f)
            
            # 过滤有效角色，防止坏数据
            valid_roles = ["user", "assistant", "tool"]
            loaded_msgs = [msg for msg in saved_history if msg.get("role") in valid_roles]
            
            # 限制加载条数（防止 Context 爆炸）
            if len(loaded_msgs) > 40:
                loaded_msgs = loaded_msgs[-40:]
            
            if loaded_msgs:
                print(f"[Agent] Loaded {len(loaded_msgs)} messages from previous session.")
                self.history.extend(loaded_msgs)
                
        except Exception as e:
            print(f"[Agent] Failed to load session history: {e}")

    def save_session(self) -> None:
        """保存当前会话历史"""
        if self.config.memory.persist_directory:
             persist_dir = os.path.dirname(self.config.memory.persist_directory)
        else:
             persist_dir = "./data"
             
        session_file = os.path.join(persist_dir, "session_history.json")
        
        try:
            # 只保存非 system 消息
            to_save = [msg for msg in self.history if msg.get("role") != "system"]
            
            # 限制保存条数（保留最近 100 条用于归档，加载时再截断）
            if len(to_save) > 100:
                to_save = to_save[-100:]
            
            os.makedirs(persist_dir, exist_ok=True)
            with open(session_file, "w", encoding="utf-8") as f:
                json.dump(to_save, f, ensure_ascii=False, indent=2)
                
        except Exception as e:
            print(f"[Agent] Failed to save session history: {e}")

    def _post_process_interaction(self, user_input: str, assistant_response: str) -> None:
        # [修改] 不再实时写入 ChromaDB (RAG)，只记录到 session_history
        # self.memory_manager.record_interaction(user_input, assistant_response)
        
        tags = re.findall(r"\[([A-Za-z]+)\]", assistant_response)
        for tag in tags:
            self.emotion_state_manager.update_from_tag(tag)
        
        # [新增] 实时保存会话状态
        self.save_session()

    def correct_asr(self, text: str) -> str:
        """
        使用 LLM 对 ASR 识别结果进行纠错。
        """
        if not text or len(text.strip()) == 0:
            return text
            
        print(f"[Agent] Correcting ASR text: {text}")

        system_prompt = (
            "你是一个语音识别纠错助手。用户的输入是语音识别结果，可能包含同音字错误或断句问题。"
            "请根据常识修正文本。如果文本看起来正确，直接返回原文本。"
            "只输出修正后的文本，不要包含任何解释、引号或额外内容。"
            "示例：\n"
            "输入：杀 -> 输出：是啊\n"
            "输入：你好太白 -> 输出：你好太白"
        )
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text}
        ]
        
        try:
            # 使用非流式调用以快速获取结果
            response = self.llm.chat_non_stream(messages)
            corrected = response.get("content", "").strip()
            
            # 简单的防幻觉：如果结果太长(可能是模型开始废话)或为空，回退到原文
            if not corrected:
                return text
                
            # 去除可能包含的引号
            if (corrected.startswith('"') and corrected.endswith('"')) or \
               (corrected.startswith("'") and corrected.endswith("'")):
                corrected = corrected[1:-1]
                
            print(f"[Agent] ASR Corrected: {text} -> {corrected}")
            return corrected
        except Exception as e:
            print(f"[Agent] ASR Correction failed: {e}")
            return text

    def consolidate_memories(self) -> str:
        """
        触发记忆整理：提取事实存入长期记忆，并清理旧会话。
        逻辑：
        1. 仅整理未归档的对话。
        2. 整理后，清除这些记录，仅保留最近 20 条作为上下文。
        """
        # 截断阈值
        KEEP_COUNT = 20
        
        # 1. 识别需要整理的记录
        # 我们假设 history 中除了 system prompt 外，都是未整理或需要保留的
        # 为了避免“重复整理”，我们只整理 [:-KEEP_COUNT] 的部分
        # 剩下的 KEEP_COUNT 条留给下一次作为上下文，同时也还没变成“长期记忆”
        
        system_prompt_msg = self.history[0] if self.history and self.history[0]["role"] == "system" else None
        user_assistant_msgs = [m for m in self.history if m.get("role") in ["user", "assistant"]]
        
        if len(user_assistant_msgs) <= KEEP_COUNT:
            return "对话积累不足，暂无需整理。"
            
        # 待整理部分：除了最后 KEEP_COUNT 条之外的所有
        to_consolidate = user_assistant_msgs[:-KEEP_COUNT]
        # 保留部分：最后 KEEP_COUNT 条
        to_keep = user_assistant_msgs[-KEEP_COUNT:]
        
        # 2. 执行整理
        result = self.memory_manager.consolidate_memories(to_consolidate, self.llm)
        
        # 3. 重建 History (清理旧记录)
        new_history = []
        if system_prompt_msg:
            new_history.append(system_prompt_msg)
        new_history.extend(to_keep)
        
        self.history = new_history
        self.save_session() # 覆盖保存，旧记录被剔除
        
        return f"{result} (已归档 {len(to_consolidate)} 条记录)"
