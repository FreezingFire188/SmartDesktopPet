import os
import re
import time
import uuid
from typing import Dict, List, Optional, Union, Any

# 设置 HuggingFace 镜像，解决国内连接超时问题
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

try:
    import chromadb
except ImportError:
    chromadb = None

try:
    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
except ImportError:
    SentenceTransformerEmbeddingFunction = None

from src.config import config_manager


class MemoryManager:
    def __init__(
        self,
        persist_directory: Optional[str] = None,
        embedding_function: Optional[object] = None,
        collection_name: str = "pet_memories",
    ):
        if chromadb is None:
            raise RuntimeError("chromadb 未安装")
        config = config_manager.get_config()
        persist_dir = persist_directory or config.memory.persist_directory
        self.persist_directory = os.path.abspath(persist_dir)
        os.makedirs(self.persist_directory, exist_ok=True)
        self.client = chromadb.PersistentClient(path=self.persist_directory)
        self.embedding_function = embedding_function or self._default_embedding_function()
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            embedding_function=self.embedding_function,
        )

    def _default_embedding_function(self) -> Optional[object]:
        if SentenceTransformerEmbeddingFunction is None:
            return None
        try:
            return SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")
        except Exception as e:
            print(f"Warning: 默认 Embedding 模型加载失败 (可能因网络问题): {e}")
            print("尝试使用 HF 镜像已在代码中配置 (HF_ENDPOINT=https://hf-mirror.com)")
            return None

    def add_memory(self, text: str, memory_type: str, subject: str, importance: int = 1) -> str:
        """
        添加新记忆。如果存在高度相似的记忆，则进行合并强化 (Upsert)。
        """
        now = time.time()
        
        # 1. Check for duplicates / similarity
        # 只有同类型、同主题的才尝试合并
        try:
            results = self.collection.query(
                query_texts=[text],
                n_results=1,
                where={"$and": [{"type": memory_type}, {"subject": subject}]},
                include=["metadatas", "distances", "documents"]
            )
            
            ids = results.get("ids", [[]])[0]
            dists = results.get("distances", [[]])[0]
            
            # 阈值判定：如果距离很近（例如 < 0.3），视为同一记忆的重复提及
            # L2 distance: 0 is identical.
            if ids and dists[0] < 0.3:
                existing_id = ids[0]
                meta = results.get("metadatas", [[]])[0][0]
                
                # Merge / Reinforce
                new_count = meta.get("access_count", 1) + 1
                # 提升重要性：每次重复提及，重要性微涨，上限 5
                old_imp = meta.get("importance", 1)
                new_imp = min(5, old_imp + (importance * 0.5)) 
                
                # 更新元数据
                meta["last_accessed"] = now
                meta["access_count"] = new_count
                meta["importance"] = new_imp
                
                self.collection.update(ids=[existing_id], metadatas=[meta])
                # 可选：如果新文本更长更详细，也可以更新 documents。这里暂时保持原文本。
                return existing_id
                
        except Exception as e:
            print(f"[Memory] Upsert check failed: {e}")

        # 2. Add new if not merged
        mem_id = str(uuid.uuid4())
        self.collection.add(
            documents=[text],
            ids=[mem_id],
            metadatas=[{
                "type": memory_type,
                "subject": subject,
                "created_at": now,
                "last_accessed": now,
                "access_count": 1,
                "importance": importance,
            }],
        )
        return mem_id

    def delete_memory(self, mem_id: str) -> None:
        self.collection.delete(ids=[mem_id])

    def delete_by_filter(
        self,
        subject: Optional[str] = None,
        memory_type: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> int:
        """
        按条件批量删除记忆。返回删除的数量（ChromaDB API不返回数量，此处可能只能尽力或先查询后删除）。
        注意：ChromaDB 的 delete 接受 where 参数。
        """
        where_clauses = self._build_where_clause(subject, memory_type, start_time, end_time)
        
        if not where_clauses:
            # 安全起见，不允许无条件全量删除，除非显式调用其他方法
            return 0
            
        # 先查询以获取ID（为了返回删除数量，也为了确认）
        # 但如果是海量数据，先查后删可能慢。ChromaDB delete 直接用 where 更快。
        # 这里为了返回值，我们先count一下？ChromaDB API 比较简单，直接 delete 即可。
        # 我们先只执行 delete。
        self.collection.delete(where=where_clauses)
        return -1 # 表示未知数量

    def retrieve_relevant_memories(
        self,
        query_text: str,
        limit: int = 5,
        subject: Optional[str] = None,
        memory_type: Optional[str] = None
    ) -> List[Dict[str, object]]:
        """
        混合检索：相似度 + 时间衰减 + 重要性 + 访问频率
        Score = Similarity * (1 + Importance/10) * RecencyFactor * FrequencyFactor
        """
        # 1. 扩大召回范围 (Retrieve top N candidates)
        candidate_limit = limit * 4
        where = self._build_where_clause(subject, memory_type, None, None)
        
        try:
            results = self.collection.query(
                query_texts=[query_text],
                n_results=candidate_limit,
                where=where,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as e:
            print(f"Memory query failed: {e}")
            return []

        ids = results.get("ids", [[]])[0]
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        dists = results.get("distances", [[]])[0]

        if not ids:
            return []

        scored_memories = []
        now = time.time()

        for mem_id, doc, meta, dist in zip(ids, docs, metas, dists):
            # Similarity (assuming L2 distance, smaller is better)
            # Convert to similarity score roughly 0-1
            # For L2, sim = 1 / (1 + dist)
            similarity = 1 / (1 + dist)
            
            # Metadata factors
            created_at = meta.get("created_at", now)
            last_accessed = meta.get("last_accessed", created_at)
            access_count = meta.get("access_count", 1)
            importance = meta.get("importance", 1)

            # 1. Recency Decay (Ebbinghaus-like)
            # 刚发生的事记得清楚，很久以前的容易忘
            # Days elapsed
            days_elapsed = (now - created_at) / 86400.0
            recency_score = 1 / (1 + 0.1 * days_elapsed) # 较平缓的衰减

            # 2. Importance Boost
            # 重要性 1-5，线性加成
            importance_score = 1 + (importance * 0.2)

            # 3. Frequency Boost (Reinforcement)
            # 访问次数多，记忆越牢固
            freq_score = 1 + (access_count * 0.05)  # 每次访问增加 5% 权重，上限控制一下?
            if freq_score > 2.0: freq_score = 2.0

            # Final Score
            final_score = similarity * recency_score * importance_score * freq_score
            
            scored_memories.append({
                "id": mem_id,
                "content": doc,
                "score": final_score,
                "meta": meta
            })

        # Sort by final score
        scored_memories.sort(key=lambda x: x["score"], reverse=True)
        
        # Select top K
        top_memories = scored_memories[:limit]
        
        # Reinforce memories (Update access stats)
        # 只有真正被选中的记忆才会被强化
        for mem in top_memories:
            new_count = mem["meta"].get("access_count", 0) + 1
            new_meta = mem["meta"].copy()
            new_meta["last_accessed"] = now
            new_meta["access_count"] = new_count
            self.collection.update(ids=[mem["id"]], metadatas=[new_meta])

        return [{
            "id": m["id"],
            "content": m["content"],
            "type": m["meta"].get("type", ""),
            "subject": m["meta"].get("subject", ""),
            "score": m["score"],
            "created_at": m["meta"].get("created_at", 0)
        } for m in top_memories]

    def query(
        self,
        query_text: str,
        limit: int = 5,
        subject: Optional[str] = None,
        memory_type: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> List[Dict[str, object]]:
        # 如果有时间限制，回退到普通查询，或者在 retrieve_relevant_memories 里加 filter
        # 为简单起见，这里直接调用 retrieve_relevant_memories 并忽略时间 filter (或者需要在那里加上)
        # 鉴于 build_context 主要是用 query，我们直接替换逻辑
        if start_time is None and end_time is None:
            return self.retrieve_relevant_memories(query_text, limit, subject, memory_type)
        
        # Legacy query for strict time filtering
        where = self._build_where_clause(subject, memory_type, start_time, end_time)
        result = self.collection.query(
            query_texts=[query_text],
            n_results=limit,
            where=where,
            include=["documents", "metadatas"],
        )
        ids = result.get("ids", [[]])[0]
        documents = result.get("documents", [[]])[0]
        metas = result.get("metadatas", [[]])[0]
        entries = []
        now = time.time()
        for mem_id, doc, meta in zip(ids, documents, metas):
            entries.append({
                "id": mem_id,
                "type": meta.get("type", ""),
                "subject": meta.get("subject", ""),
                "content": doc,
            })
            # Also reinforce here? Yes.
            meta["last_accessed"] = now
            meta["access_count"] = meta.get("access_count", 0) + 1
            self.collection.update(ids=[mem_id], metadatas=[meta])
        return entries

    def list_memories(
        self,
        limit: int = 200,
        subject: Optional[str] = None,
        memory_type: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> List[Dict[str, object]]:
        where = self._build_where_clause(subject, memory_type, start_time, end_time)
        # collection.get 支持 where 参数
        result = self.collection.get(
            where=where,
            limit=limit,
            include=["documents", "metadatas"]
        )
        ids = result.get("ids", [])
        documents = result.get("documents", [])
        metadatas = result.get("metadatas", [])
        entries = []
        for mem_id, doc, meta in zip(ids, documents, metadatas):
            entries.append({
                "id": mem_id,
                "type": meta.get("type", ""),
                "subject": meta.get("subject", ""),
                "content": doc,
                "created_at": meta.get("created_at", 0.0),
            })
        return entries

    def _build_where_clause(
        self,
        subject: Optional[str],
        memory_type: Optional[str],
        start_time: Optional[float],
        end_time: Optional[float]
    ) -> Optional[Dict[str, Any]]:
        conditions = []
        if subject:
            conditions.append({"subject": subject})
        if memory_type:
            conditions.append({"type": memory_type})
        if start_time is not None:
            conditions.append({"created_at": {"$gte": start_time}})
        if end_time is not None:
            conditions.append({"created_at": {"$lte": end_time}})
        
        if not conditions:
            return None
        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    def build_context(self, user_input: str, mood_description: str, mood_reason: str) -> str:
        # 使用新的检索机制
        # 检索与当前输入最相关的过往记忆
        relevant_memories = self.retrieve_relevant_memories(user_input, limit=5)
        
        mem_lines = []
        now = time.time()
        
        for m in relevant_memories:
            # 1. 计算时间描述
            created_at = m.get("created_at", 0)
            diff = now - created_at
            if diff < 60:
                time_str = "刚刚"
            elif diff < 3600:
                time_str = f"{int(diff/60)}分钟前"
            elif diff < 86400:
                time_str = f"{int(diff/3600)}小时前"
            elif diff < 604800:
                time_str = f"{int(diff/86400)}天前"
            else:
                time_str = "很久以前"
                
            # 2. 计算强度描述
            score = m.get("score", 0)
            if score > 0.8:
                intensity = "清晰"
            elif score > 0.5:
                intensity = "模糊"
            else:
                intensity = "遥远"
                
            mem_lines.append(f"[{intensity} | {time_str}] {m['content']}")
            
        mem_text = "\n".join(mem_lines)
        
        return (
            f"[Self State] 心情:{mood_description} 因为:{mood_reason}\n"
            f"[Relevant Memories]\n{mem_text}\n"
        )

    def record_interaction(self, user_input: str, assistant_response: str) -> None:
        """
        全量记录对话 (Episodic Memory)
        不再使用正则提取碎片，而是存储完整的对话轮次。
        """
        # 1. 构造情境记忆
        content = f"User: {user_input}\nAssistant: {assistant_response}"
        
        # 2. 简单启发式判定重要性 (TODO: 未来可接入 LLM Reflection)
        importance = 1
        if len(user_input) > 50 or "记住" in user_input or "重要" in user_input:
            importance = 3
        if "名字" in user_input or "喜欢" in user_input or "讨厌" in user_input:
            importance = 4
            
        # 3. 存储
        # subject 标记为 interaction，涵盖双方
        self.add_memory(content, "episode", "interaction", importance=importance)
        
        # 兼容旧逻辑：如果显式要求“记住”，额外存一条 Fact
        if "记住" in user_input:
             clean_s = user_input.replace("记住", "").strip()
             if clean_s:
                self.add_memory(clean_s, "explicit", "user", importance=5)

    def build_daily_diary(self, start_ts: float, end_ts: float) -> str:
        # Placeholder for removed diary logic, just in case called by legacy code
        return ""

    def extract_user_memories(self, text: str) -> List[Dict[str, str]]:
        sentences = self._split_sentences(text)
        memories: List[Dict[str, str]] = []
        for sent in sentences:
            s = sent.strip()
            if not s:
                continue
            
            # 1. 显式要求记住
            if "记住" in s:
                 clean_s = s.replace("记住", "").strip()
                 if clean_s:
                    memories.append({"type": "explicit", "content": clean_s})
            
            # 2. 偏好 (Preferences)
            if re.search(r"我(喜欢|爱|讨厌|不喜欢|想要|希望|不希望)", s):
                memories.append({"type": "preference", "content": s})
                
            # 3. 事实 (Facts) - 扩展正则
            # 匹配：我叫...，我是...，我的...是...，我在...
            if re.search(r"我(叫|姓|是)|我的|我在", s):
                # 排除一些常见的情绪表达，避免把“我是傻瓜”存进去（虽然这也算事实？）
                # 简单过滤短句可能不够，暂且信任用户输入
                memories.append({"type": "fact", "content": s})
                
        return memories

    def consolidate_memories(self, history: List[Dict[str, Any]], llm_client: Any) -> str:
        """
        记忆整理 (Phase 3 Consolidation)
        从对话历史中提取 Facts，存入长期记忆，并返回整理报告。
        """
        # 1. Filter valid dialogue
        dialogue = []
        for msg in history:
            if msg.get("role") in ["user", "assistant"]:
                content = msg.get("content", "")
                if content:
                    dialogue.append(f"{msg['role']}: {content}")
        
        if not dialogue:
            return "无对话记录，无需整理。"
            
        text_block = "\n".join(dialogue)
        
        # 2. Build Extraction Prompt
        prompt = (
            "你是一个记忆整理专家。请分析以下对话记录，提取出有价值的信息。\n"
            "请忽略寒暄、闲聊（如“你好”、“吃饭了吗”）。\n"
            "重点关注：\n"
            "1. 用户的个人信息（名字、职业、喜好、厌恶）。\n"
            "2. 用户经历的重要事件（发生了什么事）。\n"
            "3. 用户表达的观点或计划。\n\n"
            "输出格式要求：请直接输出多条事实，每条一行，不要包含其他解释。\n"
            "示例：\n"
            "用户喜欢吃苹果\n"
            "用户打算明天去爬山\n"
            "用户养了一只叫旺财的狗\n\n"
            f"对话记录:\n{text_block}"
        )
        
        # 3. Call LLM
        print("[Memory] Consolidating memories...")
        try:
            # Construct temp history for LLM call
            msgs = [{"role": "user", "content": prompt}]
            
            # Using chat_non_stream if available or iterate chat
            if hasattr(llm_client, "chat_non_stream"):
                resp = llm_client.chat_non_stream(msgs)
                raw_result = resp.get("content", "")
            else:
                raw_result = ""
                for chunk in llm_client.chat(msgs):
                    raw_result += chunk
                    
            # 4. Process Results
            lines = raw_result.strip().split('\n')
            added_count = 0
            merged_count = 0
            
            for line in lines:
                line = line.strip()
                # Simple filter: remove bullet points
                line = re.sub(r"^[\-\d\.]+\s*", "", line)
                
                if len(line) < 4: 
                    continue
                    
                # Determine type roughly
                mem_type = "fact"
                importance = 3
                if "喜欢" in line or "讨厌" in line or "爱" in line:
                    mem_type = "preference"
                    importance = 4
                
                # Upsert to Chroma
                # Note: add_memory now handles upsert/merge logic
                # We can try to detect if it returned the same ID (merged) or new (added)
                # But here we simplify.
                self.add_memory(line, mem_type, "user", importance)
                added_count += 1
                
            return f"整理完成。从 {len(dialogue)} 条对话中提取了 {added_count} 条长期记忆。"
            
        except Exception as e:
            print(f"[Memory] Consolidation failed: {e}")
            return f"整理失败: {str(e)}"

    def extract_self_memories(self, text: str) -> List[Dict[str, str]]:
        sentences = self._split_sentences(text)
        memories: List[Dict[str, str]] = []
        for sent in sentences:
            s = sent.strip()
            if not s:
                continue
            # 助手承诺或行为
            if re.search(r"我(会|答应|决定|记得|提醒|已经)", s):
                memories.append({"type": "episode", "content": s})
        return memories

    def _split_sentences(self, text: str) -> List[str]:
        normalized = re.sub(r"[\r\n]+", "。", text)
        parts = re.split(r"[。！？!?]", normalized)
        return [p.strip() for p in parts if p.strip()]


class NullMemoryManager:
    def add_memory(self, text: str, memory_type: str, subject: str, importance: int = 1) -> str:
        return ""

    def list_memories(
        self,
        limit: int = 200,
        subject: Optional[str] = None,
        memory_type: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> List[Dict[str, object]]:
        return []

    def delete_memory(self, mem_id: str) -> None:
        return

    def delete_by_filter(
        self,
        subject: Optional[str] = None,
        memory_type: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> int:
        return 0

    def query(
        self,
        query_text: str,
        limit: int = 5,
        subject: Optional[str] = None,
        memory_type: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> List[Dict[str, object]]:
        return []

    def build_context(self, user_input: str, mood_description: str, mood_reason: str) -> str:
        return ""

    def record_interaction(self, user_input: str, assistant_response: str) -> None:
        return

    def consolidate_memories(self, history: List[Dict[str, Any]], llm_client: Any) -> str:
        return "NullMemoryManager: Cannot consolidate."


_memory_manager: Optional[Union[MemoryManager, NullMemoryManager]] = None


def get_memory_manager() -> Union[MemoryManager, NullMemoryManager]:
    global _memory_manager
    if _memory_manager is None:
        try:
            _memory_manager = MemoryManager()
        except Exception as e:
            print(f"Error initializing MemoryManager: {e}")
            print("Falling back to NullMemoryManager")
            _memory_manager = NullMemoryManager()
    return _memory_manager
