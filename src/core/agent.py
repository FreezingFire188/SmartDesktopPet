import json
import re
import time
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

    def _post_process_interaction(self, user_input: str, assistant_response: str) -> None:
        self.memory_manager.record_interaction(user_input, assistant_response)
        tags = re.findall(r"\[([A-Za-z]+)\]", assistant_response)
        for tag in tags:
            self.emotion_state_manager.update_from_tag(tag)
        # 移除自动日记生成，改为退出时统一生成
        # self._try_generate_daily_diary()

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

    def summarize_and_save_memories(self) -> str:
        """
        汇总当前会话的记忆并写入长期记忆。
        返回生成的日记内容。
        """
        # 1. 提取对话内容 (只保留 user 和 assistant)
        dialogue = []
        for msg in self.history:
            if msg["role"] in ["user", "assistant"]:
                dialogue.append(f"{msg['role']}: {msg['content']}")
        
        if not dialogue:
            print("No dialogue to summarize.")
            return ""

        dialogue_text = "\n".join(dialogue)
        
        # 2. 构建 Prompt
        prompt = (
            "请根据以下的对话记录，以第一人称（我）的口吻写一篇简短的日记（100字左右）。"
            "总结今天发生的事情、互动的关键点以及我的心情变化。"
            "不要包含对话的原文，而是提炼成叙事。"
            f"\n\n对话记录:\n{dialogue_text}"
        )
        
        print("Generating daily summary...")
        try:
            # 3. 调用 LLM
            # 使用临时 history 进行生成，不污染主 history
            temp_history = [{"role": "user", "content": prompt}]
            
            # 这里的 llm.chat 可能返回 generator，我们需要拼接
            # 无论 llm_client 类型如何，我们都尝试迭代
            response_chunks = self.llm.chat(temp_history)
            diary = ""
            for chunk in response_chunks:
                diary += chunk
            
            if diary:
                # 4. 存入记忆
                print(f"Saving diary: {diary[:50]}...")
                self.memory_manager.add_memory(
                    content=diary,
                    memory_type="diary",
                    subject="self"
                )
                return diary
        except Exception as e:
            print(f"Error generating summary: {e}")
        
        return ""

    def _try_generate_daily_diary(self) -> None:
        now_ts = time.time()
        if not self.emotion_state_manager.should_generate_daily_diary(now_ts):
            return
        local_struct = time.localtime(now_ts)
        start_struct = time.struct_time((
            local_struct.tm_year,
            local_struct.tm_mon,
            local_struct.tm_mday,
            0, 0, 0,
            local_struct.tm_wday,
            local_struct.tm_yday,
            local_struct.tm_isdst,
        ))
        start_ts = time.mktime(start_struct)
        end_ts = start_ts + 86399
        diary_text = self.memory_manager.build_daily_diary(start_ts, end_ts)
        if diary_text:
            self.memory_manager.add_memory(diary_text, "episode", "self")
            self.emotion_state_manager.mark_diary_generated(now_ts)
